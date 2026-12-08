"""Cinesa — web SPA: se renderiza con Playwright la página pública de cada cine.

https://www.cinesa.es/cines/<cine>/
  li.v-showtime-picker-film-list__item          → una película
     h2.v-film-title__text, img (póster)
     a.v-showtime-button                       → un pase
        time[datetime]  (ISO en UTC, ¡muy limpio!)
        .v-showtime-button__screen-name        → "Sala 1"
        img[alt]  dentro de la lista de atributos → "Vose", "3D", "iSens"...
  button.v-date-picker-date__button             → selector de día

Precio: la propia página pide /api/omnia/v1/ticket-prices?businessDate=…&siteId=… para pintar la
cartelera; la respuesta trae la entrada de adulto de cada pase por showtimeId (el mismo que va en el
enlace de compra). No se hace ninguna petición extra: se leen las respuestas que recibe la página.
"""

from __future__ import annotations

import asyncio
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import limpiar_titulo
from ..timeutil import parse_iso
from .base import Ctx, Scraper

BASE = "https://www.cinesa.es"
FILM = "li.v-showtime-picker-film-list__item"
DATE_BTN = "button.v-date-picker-date__button"
# Días aún sin venta: la web los pinta con --inactive y no se pueden pulsar (timeouts de 15 s).
DATE_BTN_ACTIVO = f"{DATE_BTN}:not(.v-date-picker-date__button--inactive)"


def parse_pagina(html: str, cine: Cine) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    for li in soup.select(FILM):
        h = li.select_one(".v-film-title__text, h2")
        if not h:
            continue
        img = li.select_one(".v-showtime-picker-film-thumbnail img, img")
        for a in li.select("a.v-showtime-button"):
            t = a.select_one("time[datetime]")
            if not t:
                continue
            attrs = [i.get("alt") or i.get("title") or "" for i in a.select(".v-attribute-list img")]
            attrs += [x.get_text(strip=True) for x in a.select(".v-attribute-list__item")]
            extra = limpiar_titulo("X " + " ".join(f"({x})" for x in attrs if x))
            sala = a.select_one(".v-showtime-button__screen-name")
            out.append(
                Sesion(
                    cine_id=cine.id,
                    titulo=h.get_text(strip=True),
                    inicio=parse_iso(t["datetime"]),
                    version=extra.version,
                    formatos=extra.formatos,
                    sala=sala.get_text(strip=True).replace("Sala", "").strip() if sala else None,
                    url=urljoin(BASE, a.get("href", "")) if a.get("href") else cine.web,
                    poster=img.get("src") if img else None,
                )
            )
    return out


async def _rechazar_cookies(page) -> None:
    for sel in ("#onetrust-reject-all-handler", "button:has-text('Rechazar')"):
        try:
            await page.click(sel, timeout=4000)
            return
        except Exception:
            continue


# Ventana promocional de la web (aside.global-popup) que a veces tapa el selector de días.
_POPUP = "aside.global-popup"
_CERRAR_POPUP = (
    f"{_POPUP} button[aria-label*='errar']",
    f"{_POPUP} button[aria-label*='lose']",
    f"{_POPUP} .v-modal__close",
    f"{_POPUP} button:has-text('Cerrar')",
)


async def _cerrar_popup(page) -> None:
    """Cierra la ventana emergente si está abierta (Escape, botón de cerrar o, si no, la quita)."""
    try:
        if not await page.locator(_POPUP).first.is_visible(timeout=500):
            return
    except Exception:
        return
    try:
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(300)
        if not await page.locator(_POPUP).first.is_visible(timeout=300):
            return
    except Exception:
        pass
    for sel in _CERRAR_POPUP:
        try:
            await page.click(sel, timeout=1500)
            return
        except Exception:
            continue
    try:
        await page.evaluate(f"document.querySelectorAll('{_POPUP}').forEach(e => e.remove())")
    except Exception:
        pass


_PRECIOS_URL = "/api/omnia/v1/ticket-prices"
_SHOWTIME = re.compile(r"showtimeId=([\w-]+)")


def precios_de_respuesta(data) -> dict[str, float]:
    """{showtimeId: precio de la entrada de adulto} de una respuesta de ticket-prices."""
    out: dict[str, float] = {}
    if not isinstance(data, dict):
        return out
    for sid, tarifas in data.items():
        try:
            precio = float((tarifas or {}).get("adult", {}).get("price"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 < precio < 50:
            out[sid] = precio
    return out


def poner_precios(sesiones: list[Sesion], precios: dict[str, float]) -> None:
    for s in sesiones:
        m = _SHOWTIME.search(s.url or "")
        if m and m.group(1) in precios:
            s.precio = precios[m.group(1)]


class Cinesa(Scraper):
    cadena = "Cinesa"
    usa_navegador = True
    paralelos = 3

    async def _cine(self, ctx: Ctx, cine: Cine) -> list[Sesion]:
        res: list[Sesion] = []
        precios: dict[str, float] = {}
        lecturas: list[asyncio.Task] = []

        async def _leer(resp) -> None:
            try:
                precios.update(precios_de_respuesta(await resp.json()))
            except Exception:  # sin precio no pasa nada: la sesión sale igual
                pass

        async with ctx.fetch.page() as page:
            page.on("response", lambda r: lecturas.append(asyncio.ensure_future(_leer(r)))
                    if _PRECIOS_URL in r.url and r.ok else None)
            await page.goto(cine.web, wait_until="domcontentloaded", timeout=60_000)
            await _rechazar_cookies(page)
            await _cerrar_popup(page)
            for intento in (1, 2):
                try:
                    await page.wait_for_selector(DATE_BTN, timeout=45_000)
                    break
                except Exception:
                    if intento == 2:
                        self.log.warning("%s: no carga el selector de fechas", cine.nombre)
                        await ctx.fetch.dump_page(page, f"cinesa_{cine.id}_error")
                        return res
                    # A veces la página se queda a medio cargar (La Gavia, La Moraleja): se recarga una vez
                    self.log.info("%s: el selector de fechas no aparece, recargo", cine.nombre)
                    await page.reload(wait_until="domcontentloaded", timeout=60_000)
                    await _rechazar_cookies(page)
                    await _cerrar_popup(page)
            n = min(await page.locator(DATE_BTN_ACTIVO).count(), ctx.dias)
            for i in range(n):
                try:
                    if i:
                        await _cerrar_popup(page)
                        btn = page.locator(DATE_BTN_ACTIVO).nth(i)
                        try:
                            await btn.click(timeout=5_000)
                        except Exception:
                            # En algunos cines el carrusel de días queda tapado por el bloque de horarios
                            # o fuera de la pantalla (días 4-6): se centra el botón y se pulsa por JS.
                            await btn.evaluate("b => { b.scrollIntoView({block: 'center', inline: 'center'}); b.click(); }",
                                               timeout=10_000)  # si el botón ya no existe, no esperar 30 s
                    await page.wait_for_load_state("networkidle", timeout=20_000)
                    await page.wait_for_timeout(600)
                    html = await page.content()
                    res.extend(parse_pagina(html, cine))
                except Exception as e:
                    self.log.warning("%s día %d: %s", cine.nombre, i, e)
            await ctx.fetch.dump_page(page, f"cinesa_{cine.id}")
            if lecturas:
                await asyncio.gather(*lecturas, return_exceptions=True)
        poner_precios(res, precios)
        return res

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        sem = asyncio.Semaphore(self.paralelos)

        async def uno(c: Cine) -> list[Sesion]:
            async with sem:
                try:
                    return await self._cine(ctx, c)
                except Exception as e:
                    self.log.warning("%s: %s", c.nombre, e)
                    return []

        lotes = await asyncio.gather(*(uno(c) for c in self.cines))
        return [s for lote in lotes for s in lote if ctx.en_rango(s.inicio.date())]
