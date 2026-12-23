"""Yelmo (cineyelmo.com, Cinépolis) — SPA Next.js, sólo la web pública renderizada.

https://cineyelmo.com/es?cinema=<slug>       portada con ese cine seleccionado (la URL pública)
  botón "Horarios"                            vista por horarios del cine
  .mf-schedules-date-item#date-item-N         chips de día: "Hoy 5 Dic", "Lunes 7 Dic", "15 Dic"
  .mf-locations-movie-card-horizontal[data-name]   película (img = cartel, "2h 1m" = duración)
    div#<slug> > .mf-schedules-schedule-section    pases de ese cine
      label "Sub esp" / "Español"             versión
      label "17:25"                           pase

No usa la API interna de Cinépolis: recorre la web como un usuario (un contexto limpio por cine).

Desde el 22-dic-2026 `?cinema=` ya no elige el cine y la vista «Horarios» del cine se queda en
esqueleto (la web no la pinta aunque recibe los datos). Ahora se abre la página pública
`/es/horarios?cinemas=<slug>&selectedCinema=<slug>` y se lee la respuesta que la propia página recibe
(`…/billboards/graphql?op=schedules`, toda la cartelera del cine); los títulos salen de la respuesta
de películas que también pide la página. Si no llega, se intenta el recorrido antiguo por la web.
"""

from __future__ import annotations

import asyncio
import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from ..models import Cine, Sesion
from ..timeutil import combine, parse_hhmm, parse_iso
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


def url_horarios(cine: Cine) -> str:
    sl = slug(cine)
    return f"https://cineyelmo.com/es/horarios?cinemas={sl}&selectedCinema={sl}"


def url_pelicula(cine: Cine, movie_id: str) -> str:
    """Horarios de esa película en ese cine (la página que sí se pinta): a un clic de las butacas."""
    sl = slug(cine)
    return (f"https://cineyelmo.com/es/horarios?movie={movie_id}&cinema={sl}&cinemas={sl}"
            f"&selected={sl}&selectedCinema={sl}")


def titulo_de_slug(movie_id: str) -> str:
    """'dune-parte-tres' → 'Dune parte tres' (solo si la página no trajo el nombre)."""
    t = re.sub(r"[-_]+", " ", movie_id or "").strip()
    return t[:1].upper() + t[1:]


def peliculas_api(respuestas: list[dict]) -> dict[str, dict]:
    """movieId → {titulo, dur, poster} de cualquier respuesta con `movies.edges` o `movie`."""
    out: dict[str, dict] = {}

    def nodo(n: dict) -> None:
        if not isinstance(n, dict) or not n.get("id") or not n.get("name"):
            return
        poster = None
        for m in n.get("media") or []:
            r = (m or {}).get("resource") or ""
            if r.startswith("http") and (poster is None or "poster" in str(m.get("type", "")).lower()):
                poster = r
        out[str(n["id"])] = {"titulo": n["name"].strip(), "dur": n.get("length"), "poster": poster}

    for r in respuestas:
        d = (r or {}).get("data") or {}
        for e in ((d.get("movies") or {}).get("edges") or []):
            nodo((e or {}).get("node"))
        nodo(d.get("movie"))
    return out


def sesiones_api(data: dict, pelis: dict[str, dict], cine: Cine, ctx: Ctx) -> list[Sesion]:
    """Respuesta de billboardByCinema → sesiones (solo las de este cine y dentro del horizonte)."""
    bb = ((data or {}).get("data") or {}).get("billboardByCinema") or {}
    out: list[Sesion] = []
    for sch in bb.get("schedules") or []:
        mid = str(sch.get("movieId") or "")
        info = pelis.get(mid) or {}
        titulo = info.get("titulo") or titulo_de_slug(mid)
        if not titulo:
            continue
        for d in sch.get("dates") or []:
            for lang in d.get("languages") or []:
                etq = " ".join(filter(None, [lang.get("language"), lang.get("displayLanguage")]))
                for st in lang.get("showtimes") or []:
                    try:
                        inicio = parse_iso(st["datetime"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if not ctx.en_rango(inicio.date() if inicio.hour >= 5 else inicio.date() - timedelta(days=1)):
                        continue
                    extra = " ".join(filter(None, [((st.get("format") or {}).get("name")),
                                                   ((st.get("experience") or {}).get("name"))]))
                    version, formatos = version_yelmo(f"{etq} {extra}")
                    out.append(Sesion(
                        cine_id=cine.id, titulo=titulo, inicio=inicio, version=version, formatos=formatos,
                        url=url_pelicula(cine, mid) if mid else url_horarios(cine), poster=info.get("poster"),
                        duracion_min=info.get("dur") if isinstance(info.get("dur"), int) else None,
                    ))
    return out


class Yelmo(Scraper):
    cadena = "Yelmo"
    usa_navegador = True

    async def _cine_api(self, ctx: Ctx, cine: Cine) -> list[Sesion] | None:
        """Lee lo que la página de horarios del cine recibe de su API. None si no llega."""
        respuestas: list[dict] = []
        horarios: list[dict] = []
        llegado = asyncio.Event()
        con_pelis = asyncio.Event()
        async with ctx.fetch.page() as page:
            async def on_resp(resp) -> None:
                if "api-g.cinepolis.com" not in resp.url or "graphql" not in resp.url:
                    return
                try:
                    j = await resp.json()
                except Exception:
                    return
                if "op=schedules" in resp.url and ((j or {}).get("data") or {}).get("billboardByCinema"):
                    horarios.append(j)
                    llegado.set()
                else:
                    respuestas.append(j)
                    if peliculas_api([j]):
                        con_pelis.set()

            page.on("response", lambda r: asyncio.ensure_future(on_resp(r)))
            await page.goto(url_horarios(cine), wait_until="domcontentloaded", timeout=60_000)
            try:
                await page.click(
                    "#CybotCookiebotDialogBodyButtonDecline, #CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll",
                    timeout=10_000,
                )
            except Exception:
                pass
            try:
                await asyncio.wait_for(llegado.wait(), timeout=40)
            except asyncio.TimeoutError:
                self.log.warning("%s: no llega la respuesta de horarios de la API", cine.nombre)
                await ctx.fetch.dump_page(page, f"yelmo_{cine.id}_api")
                return None
            try:  # la de películas (títulos, carteles, duración) suele llegar justo después
                await asyncio.wait_for(con_pelis.wait(), timeout=15)
            except asyncio.TimeoutError:
                pass
        res = sesiones_api(horarios[-1], peliculas_api(respuestas), cine, ctx)
        sin_titulo = len({s.titulo for s in res if s.poster is None})
        self.log.info("%s: %d pases (API; %d títulos sin ficha de la web)", cine.nombre, len(res), sin_titulo)
        return res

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
                    res = await self._cine_api(ctx, c)
                    if res is not None:
                        return res
                    return await self._cine(ctx, c)  # recorrido antiguo por la web
                except Exception as e:
                    self.log.warning("%s: %s", c.nombre, e)
                    return []

        lotes = await asyncio.gather(*(uno(c) for c in self.cines))
        return [s for lote in lotes for s in lote]
