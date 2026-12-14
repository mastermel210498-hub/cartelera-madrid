"""Cines Zoco Majadahonda — WordPress.

https://cineszocomajadahonda.org/cartelera/
  .resultado h3 a                    título ("Club kid V.O.S." → la versión la saca el pipeline)
  .resultado img                     cartel
  table.tabla-sesiones               1ª fila th "DO 6", "LU 7"… (día del mes); resto td con horas
                                     enlazadas a pillalas.com (compra)
https://cineszocomajadahonda.org/   carrusel de eventos especiales (coloquios, conciertos…)
  div[title="Título del evento"] a   título + ficha
  <b>▶ 10/12/2026 a las 20:00</b>    fecha y hora
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto, unidecode
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://cineszocomajadahonda.org"
CARTELERA = BASE + "/cartelera/"
_EV = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s+a\s+las\s+(\d{1,2}[:.]\d{2})", re.I)


def fecha_dia(dnum: int, hoy: date) -> date | None:
    """Día del mes sin mes ni año → la fecha más cercana desde hoy (cruce de mes)."""
    for k in range(0, 3):
        y, m = divmod(hoy.month - 1 + k, 12)
        try:
            d = date(hoy.year + y, m + 1, dnum)
        except ValueError:
            continue
        if d >= hoy - timedelta(days=3):
            return d
    return None


def parse_cartelera(html: str, cine: Cine, hoy: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for r in soup.select(".resultado"):
        a = r.select_one("h3 a")
        tabla = r.select_one("table.tabla-sesiones")
        if not a or not tabla:
            continue
        titulo = a.get_text(" ", strip=True)
        filas = tabla.select("tr")
        if not titulo or not filas:
            continue
        dias: list[date | None] = []
        for th in filas[0].select("th"):
            m = re.search(r"(\d{1,2})", th.get_text())
            dias.append(fecha_dia(int(m.group(1)), hoy) if m else None)
        img = r.select_one(".imagen-resultado img[src]") or r.select_one("img[src]")
        for fila in filas[1:]:
            for i, td in enumerate(fila.select("td")):
                if i >= len(dias) or dias[i] is None:
                    continue
                for h in td.select("a") or [td]:
                    hhmm = parse_hhmm(h.get_text())
                    if not hhmm or (titulo, dias[i], hhmm) in vistos:
                        continue
                    vistos.add((titulo, dias[i], hhmm))
                    out.append(Sesion(
                        cine_id=cine.id,
                        titulo=titulo,
                        inicio=combine(dias[i], hhmm),
                        url=h.get("href") or a.get("href"),
                        poster=img["src"] if img else None,
                    ))
    return out


def parse_eventos(html: str, cine: Cine) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for b in soup.find_all("b"):
        m = _EV.search(b.get_text(" ", strip=True))
        if not m:
            continue
        cab = b.find_previous("div", attrs={"title": "Título del evento"})
        if cab is None:
            continue
        titulo = cab.get_text(" ", strip=True)
        hhmm = parse_hhmm(m.group(4).replace(".", ":"))
        try:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
        if not titulo or not hhmm or (titulo, d, hhmm) in vistos:
            continue
        vistos.add((titulo, d, hhmm))
        a = cab.find("a", href=True)
        img = b.find_previous("img", alt=True)
        eventos = eventos_desde_texto(titulo)
        if "Sesión especial" not in eventos:
            eventos.append("Sesión especial")
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=combine(d, hhmm),
            eventos=eventos,
            url=a["href"] if a else BASE + "/",
            poster=img.get("src") if img and img["alt"].strip() == titulo else None,
        ))
    return out


def _clave(t: str) -> str:
    t = re.sub(r"\bV\.?O\.?S?\.?(?:E\.?)?\s*$", "", t.strip(), flags=re.I)
    return re.sub(r"\W+", " ", unidecode(t).lower()).strip()


def fusionar(cartelera: list[Sesion], eventos: list[Sesion]) -> list[Sesion]:
    """Un evento a la misma hora y con la misma película que una sesión de cartelera la etiqueta
    en vez de duplicarla (hay varias salas: la hora sola no basta)."""
    out = list(cartelera)
    for ev in eventos:
        m = re.search(r"«([^»]+)»", ev.titulo)
        peli = _clave(m.group(1) if m else ev.titulo)
        igual = [s for s in cartelera if s.inicio == ev.inicio and _clave(s.titulo) and _clave(s.titulo) in peli]
        if len(igual) == 1:
            s = igual[0]
            s.eventos = s.eventos + [e for e in ev.eventos if e not in s.eventos]
        else:
            out.append(ev)
    return out


class Zoco(Scraper):
    cadena = "Zoco"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        html = await ctx.fetch.get_text(CARTELERA)
        cartelera = parse_cartelera(html, cine, ctx.hoy)
        if not cartelera and "tabla-sesiones\"" not in html:
            # Desde el 13-dic el runner de GitHub recibe un 200 sin cartelera (filtro del hosting a
            # IPs de datacenter). Decirlo claro en el estado en vez de un "0 sesiones" mudo.
            m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
            raise RuntimeError(
                f"/cartelera/ sin tabla de sesiones ({len(html)} B, "
                f"title={(m.group(1).strip()[:80] if m else '?')!r}): ¿bloqueo por IP?")
        try:
            eventos = parse_eventos(await ctx.fetch.get_text(BASE + "/"), cine)
        except Exception as e:
            self.log.warning("eventos: %s", e)
            eventos = []
        res = [s for s in fusionar(cartelera, eventos) if ctx.en_rango(s.inicio.date())]
        self.log.info("%s: %d sesiones (%d eventos)", cine.nombre, len(res), len(eventos))
        return res
