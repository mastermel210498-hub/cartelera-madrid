"""Ocine — la cartelera vive en la taquilla (SPA Vue) de cada cine.

https://tickets.<dominio>/?nocap=1#/SeleccioPelicula
   a[href^="#/DetallPelicula/<id>"] + h4.name           → películas
https://tickets.<dominio>/?nocap=1#/DetallPelicula/<id>
   select > option.date-option[value=YYYY-MM-DD]        → días con pases
   tr > td.sala-nom ("SALA 5") + button.btn-hora ("18:10")
"""

from __future__ import annotations

import asyncio
import re
from datetime import date
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import limpiar_titulo, slugify
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper


def taquilla(cine: Cine) -> str:
    host = urlparse(cine.web).netloc.removeprefix("www.")
    return f"https://tickets.{host}/?nocap=1#/"


def parse_lista(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    pelis: dict[str, dict] = {}
    for a in soup.select("a[href*='DetallPelicula/']"):
        m = re.search(r"DetallPelicula/(\d+)", a["href"])
        if not m or m.group(1) in pelis:
            continue
        h = a.select_one("h4") or a.find_previous("h4")
        card = a.find_parent(class_=re.compile("zitem")) or a.parent
        h = (card.select_one("h4.name") if card else None) or h
        if h and h.get_text(strip=True):
            pelis[m.group(1)] = {"id": m.group(1), "titulo": h.get_text(strip=True)}
    return list(pelis.values())


_FMT_HEAD = re.compile(r"^\s*(2D|3D|V\.?O\.?S\.?E\.?|VOSE|ATMOS|IMAX|4DX|URBAN|XL)\b", re.I)


def parse_detalle(html: str, cine: Cine, dia: date, titulo: str, url: str) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    h = soup.select_one("h1, h2, .titol, .titol-peli")
    titulo = titulo or (h.get_text(strip=True) if h else "")
    out: list[Sesion] = []
    for tr in soup.select("tr"):
        sala = tr.select_one(".sala-nom")
        if not sala:
            continue
        # Cabecera de formato ("2D", "3D", "VOSE"...) que precede a la tabla
        cab = tr.find_previous(string=_FMT_HEAD)
        extra = limpiar_titulo(f"X ({cab.strip()})") if cab else None
        for b in tr.select(".btn-hora, button"):
            hhmm = parse_hhmm(b.get_text())
            if not hhmm:
                continue
            out.append(
                Sesion(
                    cine_id=cine.id,
                    titulo=titulo,
                    inicio=combine(dia, hhmm),
                    version=extra.version if extra else None,
                    formatos=extra.formatos if extra else [],
                    sala=sala.get_text(strip=True).upper().replace("SALA", "").strip() or None,
                    url=url,
                )
            )
    return out


_MESES = {m: i for i, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
_LUNES_DIA = re.compile(r"horarios para el lunes (\d{1,2}) de (\w+) de (\d{4})", re.I)
_HORA_H = re.compile(r"^(\d{1,2}):(\d{2})\s*h?$")
LUNES_PRECIO = 3.90
LUNES_ETIQUETA = "Lunes a 3,90 €"


def parse_lunes(texto: str) -> tuple[date | None, list[tuple[str, str]]]:
    """Página «Lunes a 3'90€» de Quadernillos (texto visible): día y [(título, "HH:MM")].

    Cada película: título, «Género: …», sinopsis, «15:40h». El título es la línea antes de «Género:».
    """
    m = _LUNES_DIA.search(texto)
    dia = None
    if m and m.group(2).lower() in _MESES:
        dia = date(int(m.group(3)), _MESES[m.group(2).lower()], int(m.group(1)))
    lineas = [x.strip() for x in texto.splitlines() if x.strip()]
    out, titulo = [], None
    for i, ln in enumerate(lineas):
        if ln.lower().startswith("género:") and i:
            titulo = lineas[i - 1]
            if titulo.startswith("(") and i > 1:  # «(versión especial…)» debajo del título
                titulo = lineas[i - 2]
        elif titulo and (h := _HORA_H.match(ln)):
            out.append((titulo, f"{int(h.group(1)):02d}:{h.group(2)}"))
    return dia, out


def _clave(t: str) -> str:
    return slugify(limpiar_titulo(t).titulo)[:12]


def poner_lunes(sesiones: list[Sesion], dia: date, pases: list[tuple[str, str]]) -> int:
    """Precio exacto 3,90 € a los pases de la lista (mismo día, misma hora y título parecido)."""
    quiere = {(hhmm, _clave(t)) for t, hhmm in pases}
    n = 0
    for s in sesiones:
        if s.inicio.date() == dia and (s.inicio.strftime("%H:%M"), _clave(s.titulo)) in quiere:
            s.precio, s.rebaja = LUNES_PRECIO, LUNES_ETIQUETA
            n += 1
    return n


class Ocine(Scraper):
    cadena = "Ocine"
    usa_navegador = True

    async def _cine(self, ctx: Ctx, cine: Cine) -> list[Sesion]:
        base = taquilla(cine)
        res: list[Sesion] = []
        async with ctx.fetch.page(base + "SeleccioPelicula") as page:
            try:
                await page.wait_for_selector("a[href*='DetallPelicula/']", timeout=45_000)
            except Exception:
                self.log.warning("%s: no carga la cartelera", cine.nombre)
                await ctx.fetch.dump_page(page, f"ocine_{cine.id}_error")
                return res
            pelis = parse_lista(await page.content())
            self.log.info("%s: %d películas", cine.nombre, len(pelis))

            for p in pelis:
                url = f"{base}DetallPelicula/{p['id']}"
                try:
                    await page.goto(url, wait_until="domcontentloaded")
                    # La taquilla tarda: esperamos a que pinte fechas o diga que no hay pases
                    await page.wait_for_function(
                        """() => document.querySelectorAll('option.date-option').length > 0
                              || /No hay sesiones/i.test(document.body.innerText)""",
                        timeout=45_000,
                    )
                    await page.wait_for_timeout(500)
                    fechas = await page.eval_on_selector_all(
                        "option.date-option", "els => els.map(e => e.value)"
                    )
                    validas = set(ctx.con_preventa([date.fromisoformat(f[:10]) for f in fechas]))
                    for f in fechas:
                        d = date.fromisoformat(f[:10])
                        if d not in validas:
                            continue
                        await page.select_option("select:has(option.date-option)", f)
                        await page.wait_for_timeout(700)
                        res.extend(parse_detalle(await page.content(), cine, d, p["titulo"], url))
                except Exception as e:
                    self.log.warning("%s / %s: %s", cine.nombre, p["titulo"], e)
            if cine.id == "ocine-quadernillos":
                await self._lunes(page, cine, res)
        return res

    async def _lunes(self, page, cine: Cine, res: list[Sesion]) -> None:
        """Quadernillos publica cada semana qué pases del lunes cuestan 3,90 €."""
        url = cine.web.rstrip("/") + "/lunes-a-3-90"
        try:
            await page.goto(url, wait_until="domcontentloaded")
            await page.wait_for_function("() => /horarios para el lunes/i.test(document.body.innerText)",
                                         timeout=30_000)
            dia, pases = parse_lunes(await page.inner_text("body"))
        except Exception as e:
            self.log.warning("%s: no se pudo leer «Lunes a 3,90»: %s", cine.nombre, e)
            return
        if dia and pases:
            n = poner_lunes(res, dia, pases)
            self.log.info("%s: lunes %s a 3,90 € → %d/%d pases", cine.nombre, dia, n, len(pases))
            if n < len(pases):
                self.log.warning("%s: %d pases de «Lunes a 3,90» sin casar", cine.nombre, len(pases) - n)

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        async def uno(c: Cine) -> list[Sesion]:
            try:
                return await self._cine(ctx, c)
            except Exception as e:
                self.log.warning("%s: %s", c.nombre, e)
                return []

        lotes = await asyncio.gather(*(uno(c) for c in self.cines))
        return [s for lote in lotes for s in lote]
