"""Cine Estudio del Círculo de Bellas Artes — WordPress. Una ficha por película.

https://www.circulobellasartes.com/cine-estudio/            enlaces a /ciclos-cine/peliculas/<slug>/
https://www.circulobellasartes.com/ciclos-cine/peliculas/<slug>/
  meta[property=og:title]          "Club Kid - Círculo de Bellas Artes"
  meta[property=og:image]          imagen
  etiqueta suelta "VOSE"           versión
  table.cba_tabla_sesiones td      "Vie 04/12, 21:00"
"""

from __future__ import annotations

import asyncio
import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://www.circulobellasartes.com"
LISTA = BASE + "/cine-estudio/"
_SES = re.compile(r"(\d{1,2})/(\d{1,2})\s*,?\s*(\d{1,2}[:.]\d{2})")


def parse_lista(html: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    urls: list[str] = []
    for a in soup.select("a[href*='/ciclos-cine/peliculas/']"):
        u = urljoin(BASE, a["href"]).split("#")[0]
        if u not in urls:
            urls.append(u)
    return urls


def parse_ficha(html: str, cine: Cine, hoy: date, url: str) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    og = soup.select_one("meta[property='og:title']")
    titulo = re.sub(r"\s*[-–|]\s*C[ií]rculo de Bellas Artes.*$", "", og["content"]).strip() if og else ""
    if not titulo:
        h1 = soup.select("h1")
        titulo = h1[-1].get_text(" ", strip=True) if h1 else ""
    if not titulo:
        return []
    vose = any(t.get_text(strip=True).upper() in ("VOSE", "V.O.S.E.")
               for t in soup.find_all(True) if not t.find(True))  # etiqueta suelta "VOSE"
    img = soup.select_one("meta[property='og:image']")
    out: list[Sesion] = []
    for td in soup.select("table.cba_tabla_sesiones td"):
        m = _SES.search(td.get_text(" ", strip=True))
        fila = td.find_parent("tr")  # 2ª celda: "Precio reducido", "Con coloquio"…
        nota = fila.get_text(" ", strip=True) if fila else ""
        if not m:
            continue
        hhmm = parse_hhmm(m.group(3).replace(".", ":"))
        if not hhmm:
            continue
        d = infer_year(int(m.group(1)), int(m.group(2)), hoy)
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=combine(d, hhmm),
            version="VOSE" if vose else None,
            eventos=eventos_desde_texto(nota),
            url=url,
            poster=img["content"] if img and img.get("content", "").startswith("http") else None,
        ))
    return out


class Circulo(Scraper):
    cadena = "Círculo de Bellas Artes"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        urls = parse_lista(await ctx.fetch.get_text(LISTA))

        async def una(u: str) -> list[Sesion]:
            try:
                return parse_ficha(await ctx.fetch.get_text(u), cine, ctx.hoy, u)
            except Exception as e:
                self.log.warning("%s: %s", u, e)
                return []

        lotes = await asyncio.gather(*(una(u) for u in urls))
        vistos: set[tuple] = set()
        res: list[Sesion] = []
        for s in (s for lote in lotes for s in lote):
            if ctx.en_rango(s.inicio.date()) and (s.titulo, s.inicio) not in vistos:
                vistos.add((s.titulo, s.inicio))
                res.append(s)
        self.log.info("%s: %d películas, %d sesiones", cine.nombre, len(urls), len(res))
        return res
