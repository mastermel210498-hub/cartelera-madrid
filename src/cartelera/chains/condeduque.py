"""Cines Conde Duque Morasol — web de reservaentradas: HTML con JSON embebido.

https://www.condeduquemorasol.com/index?pag=cartelera
  addToJSON('s', {...})              la próxima sesión de cada título, incluidas las especiales
                                     del carrusel (ópera, ballet, documental de arte, concierto…)
  addToJSON('f', {...})              fichas: nombre, img-v / img-h
  a[href*='pag=ficha&evento=N']      ficha de cada película en cartelera
https://www.condeduquemorasol.com/index?pag=ficha&evento=N
  addToJSON('s', {...})              todas las sesiones de esa película
  .info-durac                        duración (min)
  .img-ficha img                     cartel
Sesión: Fecha "06/12/2026", Horatxt "19:00", SalaCompleto " Sala 5", Formato "(VOSE)" / "(*6 VOSE)",
NombreEvento. "SES.ESP." delante del título → sesión especial.
"""

from __future__ import annotations

import html as htmllib
import json
import re
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://www.condeduquemorasol.com"
CARTELERA = BASE + "/index?pag=cartelera"
_JSON = re.compile(r"addToJSON\('(\w)',\s*(\{.*?\})\)\s*(?:\n|</script>)", re.S)
_SESESP = re.compile(r"^\s*SES\.?\s*ESP\.?\s*", re.I)


def bloques(html: str, tipo: str) -> dict:
    out: dict = {}
    for t, js in _JSON.findall(html):
        if t != tipo:
            continue
        try:
            out.update(json.loads(js))
        except ValueError:
            continue
    return out


def posters(html: str) -> dict[str, str]:
    """NOMBRE (mayúsculas) → URL del cartel, desde los bloques 'f'."""
    out: dict[str, str] = {}
    for f in bloques(html, "f").values():
        img = f.get("img-v") or f.get("img-h")
        if f.get("nombre") and img:
            out[f["nombre"].strip().upper()] = urljoin(BASE, img)
    return out


def fichas(html: str) -> list[str]:
    urls: list[str] = []
    for m in re.finditer(r"""href=['"]([^'"]*pag=ficha&(?:amp;)?evento=\d+)['"]""", html):
        u = urljoin(BASE, htmllib.unescape(m.group(1)))
        if u not in urls:
            urls.append(u)
    return urls


def _version(fmt: str | None) -> str | None:
    f = (fmt or "").upper()
    if "VOSE" in f or "V.O.S.E" in f:
        return "VOSE"
    if re.search(r"\bV\.?O\.?\b", f):
        return "VO"
    return None


def parse_sesiones(html: str, cine: Cine, url: str = CARTELERA, carteles: dict[str, str] | None = None,
                   poster: str | None = None, duracion: int | None = None) -> list[Sesion]:
    out: list[Sesion] = []
    for s in bloques(html, "s").values():
        nombre = (s.get("NombreEvento") or "").strip()
        try:
            d = datetime.strptime((s.get("Fecha") or s.get("FechaSesion") or "").strip(), "%d/%m/%Y").date()
        except ValueError:
            continue
        hhmm = parse_hhmm(s.get("Horatxt") or s.get("Hora") or "")
        if not nombre or not hhmm:
            continue
        titulo = _SESESP.sub("", nombre).strip(" .") or nombre
        eventos = eventos_desde_texto(nombre, s.get("InfoAdicional"), s.get("EtiquetaSala"))
        if _SESESP.match(nombre) and "Sesión especial" not in eventos:
            eventos.append("Sesión especial")
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=combine(d, hhmm),
            version=_version(s.get("Formato")),
            eventos=eventos,
            sala=(s.get("SalaCompleto") or "").strip() or None,
            url=url,
            poster=poster or (carteles or {}).get(nombre.upper()),
            duracion_min=duracion,
            gratis=str(s.get("Gratuita")) == "1",
        ))
    return out


def parse_ficha(html: str, cine: Cine, url: str, carteles: dict[str, str] | None = None) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    dur = soup.select_one(".info-durac")
    m = re.search(r"(\d{2,3})", dur.get_text()) if dur else None
    img = soup.select_one(".img-ficha img[src]")
    return parse_sesiones(html, cine, url=url, carteles=carteles,
                          poster=urljoin(BASE, img["src"]) if img else None,
                          duracion=int(m.group(1)) if m else None)


class CondeDuque(Scraper):
    cadena = "Conde Duque"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        html = await ctx.fetch.get_text(CARTELERA)
        carteles = posters(html)
        todas: list[Sesion] = []
        for u in fichas(html):
            try:
                todas += parse_ficha(await ctx.fetch.get_text(u), cine, u, carteles)
            except Exception as e:  # una ficha caída no tumba la cadena
                self.log.warning("%s: %s", u, e)
        todas += parse_sesiones(html, cine, carteles=carteles)  # especiales + respaldo
        res: list[Sesion] = []
        vistos: set[tuple] = set()
        for s in todas:
            k = (s.titulo, s.inicio, s.sala)
            if k in vistos or not ctx.en_rango(s.inicio.date()):
                continue
            vistos.add(k)
            res.append(s)
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
