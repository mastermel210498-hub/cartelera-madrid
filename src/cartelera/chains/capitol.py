"""Cine Capitol (Gran Vía) — HTML estático. robots.txt pide `Crawl-delay: 60`: se respeta
(una petición por minuto, sin reintentos rápidos). Son ~4 páginas → unos 3-4 min, en paralelo
con las demás cadenas.

https://www.capitolgranvia.com/es/cine/          enlaces a /es/cartelera/<slug>/
https://www.capitolgranvia.com/es/cartelera/<slug>/
  h1 / og:title                                   título
  og:image                                        cartel
  "Duración" 126 MIN. / "Idioma" ESPAÑOL          duración y versión
  #comprar-entradas .m-section[data-tabs=AAAAMMDD] a   horas "15:45 (2D)" → compra admit-one
"""

from __future__ import annotations

import asyncio
import re
from datetime import date, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://www.capitolgranvia.com"
LISTA = BASE + "/es/cine/"
CRAWL_DELAY = 60  # segundos, de su robots.txt


def parse_lista(html: str) -> list[str]:
    urls: list[str] = []
    for m in re.finditer(r"""href=["'](/es/cartelera/[\w-]+/)""", html):
        u = urljoin(BASE, m.group(1))
        if u not in urls:
            urls.append(u)
    return urls


def _dato(soup: BeautifulSoup, etiqueta: str) -> str:
    for sm in soup.find_all("small"):
        if sm.get_text(strip=True).lower() == etiqueta:
            sp = sm.find_next_sibling("span")
            return sp.get_text(" ", strip=True) if sp else ""
    return ""


def _version(idioma: str) -> str | None:
    t = idioma.upper()
    if "V.O.S" in t or "VOS" in t or "SUBTITUL" in t:
        return "VOSE"
    if "ORIGINAL" in t or re.search(r"\bV\.?O\.?\b", t):
        return "VO"
    if "ESPAÑOL" in t or "CASTELLANO" in t:
        return "Castellano"
    return None


def parse_ficha(html: str, cine: Cine, url: str) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.select_one("h1")
    og = soup.select_one("meta[property='og:title']")
    titulo = h1.get_text(" ", strip=True) if h1 else (og.get("content", "") if og else "")
    if not titulo:
        return []
    img = soup.select_one("meta[property='og:image']")
    dur = re.search(r"(\d{2,3})", _dato(soup, "duración"))
    version = _version(_dato(soup, "idioma"))
    out: list[Sesion] = []
    for sec in soup.select("#comprar-entradas [data-tabs]"):
        try:
            d: date = datetime.strptime(sec["data-tabs"].strip(), "%Y%m%d").date()
        except ValueError:
            continue
        for a in sec.select("a"):
            txt = a.get_text(" ", strip=True)
            hhmm = parse_hhmm(txt)
            if not hhmm:
                continue
            out.append(Sesion(
                cine_id=cine.id,
                titulo=titulo,
                inicio=combine(d, hhmm),
                version=version,
                formatos=["3D"] if re.search(r"\b3D\b", txt) else [],
                eventos=eventos_desde_texto(re.sub(r"\d{1,2}:\d{2}|\(\s*[23]D\s*\)", "", txt)),
                url=a.get("href") or url,
                poster=img.get("content") if img else None,
                duracion_min=int(dur.group(1)) if dur else None,
            ))
    return out


class Capitol(Scraper):
    cadena = "Capitol"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        html = await ctx.fetch.get_text(LISTA, retries=1)
        res: list[Sesion] = []
        for u in parse_lista(html):
            await asyncio.sleep(CRAWL_DELAY)
            try:
                ficha = await ctx.fetch.get_text(u, retries=1)
            except Exception as e:  # sin reintentos rápidos: si falla, se salta
                self.log.warning("%s: %s", u, e)
                continue
            res += [s for s in parse_ficha(ficha, cine, u) if ctx.en_rango(s.inicio.date())]
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
