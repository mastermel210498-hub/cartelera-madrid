"""Sala Berlanga (Fundación SGAE) — WordPress. Tarjetas de actividad con todas sus fechas.

https://salaberlanga.com/programacion-de-actividades
  .card
    .categoria-sala-berlanga p      "Cine" / "Artes escénicas" / "Música"  (sólo se toma Cine)
    h5.card-title a                 título (ficha)
    p.card-text-time                "Marguerite Duras | 1975 | 120’"
    p.card-text-date                "1 de Diciembre - 18:30h<br> 5 de Diciembre - 20:30h"
    .card-text-comprar a            compra
    img                             cartel
"""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto, unidecode
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

URL = "https://salaberlanga.com/programacion-de-actividades"
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
         "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_FECHA = re.compile(r"(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóú]+)\s*-\s*(\d{1,2}[:.;]\d{2})")


def parse_programa(html: str, cine: Cine, hoy: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for card in soup.select(".card"):
        cat = card.select_one(".categoria-sala-berlanga")
        if cat and "cine" not in cat.get_text(" ", strip=True).lower():
            continue
        a = card.select_one(".card-title a")
        fechas = card.select_one(".card-text-date")
        if not a or not fechas:
            continue
        titulo = a.get_text(" ", strip=True)
        meta = card.select_one(".card-text-time")
        dur = re.search(r"(\d{2,3})\s*[’'′]", meta.get_text()) if meta else None
        compra = card.select_one(".card-text-comprar a[href]")
        img = card.select_one("img[src]")
        # La tarjeta no lleva sinopsis: título, ficha técnica, fechas → "+ coloquio", "presentación"…
        eventos = eventos_desde_texto(titulo, meta.get_text(" ") if meta else "", fechas.get_text(" "))
        for dnum, mes_txt, hm in _FECHA.findall(fechas.get_text(" ")):
            mes = MESES.get(unidecode(mes_txt).lower())
            hhmm = parse_hhmm(hm.replace(";", ":").replace(".", ":"))
            if not mes or not hhmm:
                continue
            d = infer_year(int(dnum), mes, hoy)
            if (titulo, d, hhmm) in vistos:
                continue
            vistos.add((titulo, d, hhmm))
            out.append(Sesion(
                cine_id=cine.id,
                titulo=titulo,
                inicio=combine(d, hhmm),
                eventos=eventos,
                url=compra["href"] if compra else a.get("href"),
                poster=img["src"] if img and img["src"].startswith("http") else None,
                duracion_min=int(dur.group(1)) if dur else None,
            ))
    return out


class Berlanga(Scraper):
    cadena = "Berlanga"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        html = await ctx.fetch.get_text(URL)
        res = [s for s in parse_programa(html, cine, ctx.hoy) if ctx.en_rango(s.inicio.date())]
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
