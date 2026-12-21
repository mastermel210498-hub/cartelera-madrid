"""Yelmo (cineyelmo.com, Cinépolis) — SPA Next.js, sólo la web pública renderizada.

https://cineyelmo.com/es?cinema=<slug>       portada con ese cine seleccionado (la URL pública)
  botón "Horarios"                            vista por horarios del cine
  .mf-schedules-date-item#date-item-N         chips de día: "Hoy 5 Dic", "Lunes 7 Dic", "15 Dic"
  .mf-locations-movie-card-horizontal[data-name]   película (img = cartel, "2h 1m" = duración)
    div#<slug> > .mf-schedules-schedule-section    pases de ese cine
      label "Sub esp" / "Español"             versión
      label "17:25"                           pase

No usa la API interna de Cinépolis: recorre la web como un usuario (un contexto limpio por cine).
"""

from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from ..models import Cine, Sesion
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

_MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
          "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
_FORMATOS = ("3D", "IMAX", "4DX", "ATMOS", "SCREENX", "ISENSE")


def slug(cine: Cine) -> str:
    """El slug de Yelmo va en la URL del cine: ...?cinema=<slug>."""
    return parse_qs(urlparse(cine.web or "").query).get("cinema", [""])[0]


def fecha_chip(texto: str, hoy: date) -> date | None:
    """'Lunes 7 Dic' / '15 Dic' → date (en diciembre, 'Ene' es del año siguiente)."""
    m = re.search(r"(\d{1,2})\s+([A-Za-zÁÉÍÓÚáéíóú]{3})", texto or "")
    if not m:
        return None
    mes = _MESES.get(m.group(2).lower()[:3])
    if not mes:
        return None
    anio = hoy.year + (1 if mes < hoy.month - 6 else 0)
    try:
        return date(anio, mes, int(m.group(1)))
    except ValueError:
        return None


def version_yelmo(etiqueta: str) -> tuple[str | None, list[str]]:
    t = (etiqueta or "").lower()
    if "sub" in t or "vose" in t:
        v = "VOSE"
    elif re.search(r"\bv\.?o\b|original", t):
        v = "VO"
    else:
        v = None  # "Español": doblada
    return v, [f for f in _FORMATOS if f.lower() in t]


def duracion(texto: str | None) -> int | None:
    m = re.match(r"(\d+)h(?:\s*(\d+)m)?", texto or "")
    return int(m.group(1)) * 60 + int(m.group(2) or 0) if m else None


# Devuelve una fila por pase: {titulo, poster, dur, cine, etiqueta, hora}
JS_EXTRAER = """() => {
  const out = [], vistos = new Set();  // cada tarjeta trae la sección dos veces (móvil/escritorio)
  for (const card of document.querySelectorAll('.mf-locations-movie-card-horizontal')) {
    const h2 = card.querySelector('h2');
    const titulo = card.getAttribute('data-name') || (h2 ? h2.textContent.trim() : '');
    const img = card.querySelector('img');
    const poster = img ? img.getAttribute('src') : null;
    let dur = null;
    for (const l of card.querySelectorAll('label, span')) {
      const t = l.children.length ? '' : l.textContent.trim();
      if (/^\\d+h( \\d+m)?$/.test(t)) { dur = t; break; }
    }
    for (const sec of card.querySelectorAll('.mf-schedules-schedule-section')) {
      const wrap = sec.closest('[id]');
      const cine = wrap ? wrap.id : null;
      let etq = [], tras = false;
      for (const l of sec.querySelectorAll('label, span')) {
        if (l.children.length) continue;
        const t = l.textContent.trim();
        if (!t) continue;
        if (/^\\d{1,2}:\\d{2}$/.test(t)) {
          const k = [titulo, cine, etq.join(' '), t].join('|');
          if (!vistos.has(k)) { vistos.add(k); out.push({titulo, poster, dur, cine, etiqueta: etq.join(' '), hora: t}); }
          tras = true;
        } else {
          if (tras) { etq = []; tras = false; }
          etq.push(t);
        }
      }
    }
  }
  return out;
}"""

JS_FIRMA = """() => [...document.querySelectorAll('.mf-schedules-schedule-section')]
  .map(e => e.innerText).join('|')"""


def a_sesiones(filas: list[dict], dia: date, cine: Cine) -> list[Sesion]:
    s_cine = slug(cine)
    out: list[Sesion] = []
    for f in filas:
        c = f.get("cine") or ""
        if c and c != s_cine and not c.startswith("location-movie"):
            continue  # pases de otro cine
        hhmm = parse_hhmm(f.get("hora", ""))
        if not hhmm or not (f.get("titulo") or "").strip():
            continue
        d = dia + timedelta(days=1) if hhmm[0] < 5 else dia  # 00:30 = madrugada del día siguiente
        version, formatos = version_yelmo(f.get("etiqueta", ""))
        poster = f.get("poster") or None
        out.append(Sesion(
            cine_id=cine.id,
            titulo=f["titulo"],
            inicio=combine(d, hhmm),
            version=version,
            formatos=formatos,
            url=cine.web,
            poster=poster if poster and poster.startswith("http") else None,
            duracion_min=duracion(f.get("dur")),
        ))
    return out


class Yelmo(Scraper):
    cadena = "Yelmo"
    usa_navegador = True

    async def _cine(self, ctx: Ctx, cine: Cine) -> list[Sesion]:
        res: list[Sesion] = []
        async with ctx.fetch.page(cine.web) as page:
            try:
                # Aviso de cookies (Cookiebot): sin responderlo la app no pinta. Se deniega lo opcional.
                try:
                    await page.click(
                        "#CybotCookiebotDialogBodyButtonDecline, #CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll",
                        timeout=15_000,
                    )
                except Exception:
                    pass
                await page.wait_for_function(
                    "() => [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Horarios')",
                    timeout=45_000,
                )
                await page.evaluate(
                    "() => [...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Horarios').click()"
                )
                await page.wait_for_selector(".mf-schedules-date-item", timeout=45_000)
                await page.wait_for_selector(".mf-schedules-schedule-section", timeout=45_000)
            except Exception as e:
                try:  # qué está viendo el navegador (redirección por país, aviso de cookies...)
                    visto = await page.evaluate(
                        "() => location.href + ' | botones: ' + [...document.querySelectorAll('button')]"
                        ".map(b => b.textContent.trim()).filter(Boolean).slice(0, 15).join(', ')"
                        " + ' | ' + document.body.innerText.replace(/\\s+/g, ' ').slice(-300)"
                    )
                except Exception:
                    visto = "?"
                self.log.warning("%s: no carga la vista de horarios (%s) — %s", cine.nombre, e, visto)
                await ctx.fetch.dump_page(page, f"yelmo_{cine.id}_error")
                return res

            chips = await page.eval_on_selector_all(
                ".mf-schedules-date-item", "els => els.map(e => [e.id, e.innerText])"
            )
            primero = True
            validas = set(ctx.con_preventa([d for _, t in chips if (d := fecha_chip(t, ctx.hoy))]))
            for chip_id, texto in chips:
                d = fecha_chip(texto, ctx.hoy)
                if not d or d not in validas:
                    continue
                try:
                    if not (primero and chip_id == "date-item-0"):  # "Hoy" ya viene marcado
                        antes = await page.evaluate(JS_FIRMA)
                        await page.evaluate("id => document.getElementById(id).click()", chip_id)
                        try:
                            await page.wait_for_function(
                                f"(prev) => ({JS_FIRMA})() !== prev", arg=antes, timeout=15_000
                            )
                        except Exception:
                            pass  # mismo contenido o día sin pases
                        await page.wait_for_timeout(800)
                    primero = False
                    res.extend(a_sesiones(await page.evaluate(JS_EXTRAER), d, cine))
                except Exception as e:
                    self.log.warning("%s / %s: %s", cine.nombre, texto, e)
        self.log.info("%s: %d pases", cine.nombre, len(res))
        return res

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        sem = asyncio.Semaphore(3)

        async def uno(c: Cine) -> list[Sesion]:
            async with sem:
                try:
                    return await self._cine(ctx, c)
                except Exception as e:
                    self.log.warning("%s: %s", c.nombre, e)
                    return []

        lotes = await asyncio.gather(*(uno(c) for c in self.cines))
        return [s for lote in lotes for s in lote]
