"""Golem Madrid — HTML estático (tablas antiguas), una página por día.

https://www.golem.es/golem/golem-madrid/AAAAMMDD     (días sin programación → página sin horas)
  a.txtNegXXL[href*="/golem/pelicula/"]    título ("Rose (V.O.S.E.)" → la versión la saca el pipeline)
  img.bordeCartel                           cartel
  .horaXXXL                                 hora: <a> a urlcheck.php (compra) o <span> si ya no se vende
"""

from __future__ import annotations

from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://www.golem.es"


def url_dia(cine: Cine, d: date) -> str:
    return f"{(cine.web or '').rstrip('/')}/{d:%Y%m%d}"


def parse_dia(html: str, cine: Cine, dia: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for t in soup.select("a.txtNegXXL[href*='/golem/pelicula/']"):
        titulo = t.get_text(" ", strip=True)
        blk = t.find_parent("td", attrs={"bgcolor": "#ffffff"}) or t.find_parent("table")
        if not titulo or blk is None:
            continue
        img = blk.select_one("img.bordeCartel")
        ficha = urljoin(BASE, t.get("href", ""))
        for h in blk.select(".horaXXXL"):
            hhmm = parse_hhmm(h.get_text())
            if not hhmm or (titulo, hhmm) in vistos:
                continue
            vistos.add((titulo, hhmm))
            href = h.get("href") if h.name == "a" else None
            out.append(Sesion(
                cine_id=cine.id,
                titulo=titulo,
                inicio=combine(dia, hhmm),
                url=urljoin(BASE, href) if href else ficha,
                poster=urljoin(BASE, img["src"]) if img and img.get("src") else None,
            ))
    return out


class Golem(Scraper):
    cadena = "Golem"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        res: list[Sesion] = []
        for cine in self.cines:
            for d in ctx.fechas():
                try:
                    html = await ctx.fetch.get_text(url_dia(cine, d))
                except Exception as e:
                    self.log.warning("%s %s: %s", cine.nombre, d, e)
                    continue
                res.extend(parse_dia(html, cine, d))
            self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
