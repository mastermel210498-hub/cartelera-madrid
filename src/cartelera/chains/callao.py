"""Cines Callao — WordPress con Divi. La cartelera es texto libre por película.

https://cinescallao.es/cartelera-de-cine/
  .et_pb_column (una por película)
    .et_pb_text_inner              "ESTRENO", "Mayores de 16 años", "SÓLO VERSIÓN EN CASTELLANO", título,
                                   "Viernes 4/12 15:45, 18:00, 19:30 ______ Sábado 5/12 19:30 …"
    a[href] img[alt]               ficha y cartel
"""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

URL = "https://cinescallao.es/cartelera-de-cine/"
_DIAS = r"(?:Lunes|Martes|Mi[eé]rcoles|Jueves|Viernes|S[aá]bado|Domingo)"
_LINEA = re.compile(_DIAS + r"\s+(\d{1,2})/(\d{1,2})\s+([0-9:.,\sy]+)", re.I)
_ETIQUETA = re.compile(r"^(ESTRENO|PREESTRENO|Mayores de \d+ años|Todos los p[uú]blicos|No recomendada.*|"
                       r"S[OÓ]LO VERSI[OÓ]N.*|VERSI[OÓ]N ORIGINAL.*|V\.?O\.?S\.?E\.?|Comprar entradas)$", re.I)


def version_callao(textos: list[str]) -> str | None:
    t = " ".join(textos).upper()
    if "SUBTITULADA" in t or "V.O.S.E" in t or "VOSE" in t:
        return "VOSE"
    if "VERSIÓN ORIGINAL" in t or "VERSION ORIGINAL" in t:
        return "VO"
    if "CASTELLANO" in t:
        return "Castellano"
    return None


def parse_cartelera(html: str, cine: Cine, hoy: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for col in soup.select(".et_pb_column"):
        if col.select_one(".et_pb_column") or not col.select_one("img[alt]"):
            continue  # sólo columnas hoja con cartel
        textos = [t.get_text(" ", strip=True) for t in col.select(".et_pb_text_inner")]
        cuerpo = " ".join(textos)
        if not _LINEA.search(cuerpo):
            continue
        titulo = next((t for t in textos if t and not _ETIQUETA.match(t) and not _LINEA.search(t)), "")
        if not titulo:
            titulo = col.select_one("img[alt]")["alt"]
        version = version_callao([t for t in textos if _ETIQUETA.match(t)])
        # Etiquetas sueltas de la columna ("COLOQUIO CON EL DIRECTOR", "PREESTRENO"…), no la sinopsis
        eventos = eventos_desde_texto(*[t for t in textos if len(t) < 80 and not _LINEA.search(t)])
        ficha = col.select_one("a[href]")
        img = col.select_one("img[src]")
        for dnum, mnum, horas in _LINEA.findall(cuerpo):
            d = infer_year(int(dnum), int(mnum), hoy)
            for hm in re.findall(r"\d{1,2}[:.]\d{2}", horas):
                hhmm = parse_hhmm(hm.replace(".", ":"))
                if not hhmm or (titulo, d, hhmm) in vistos:
                    continue
                vistos.add((titulo, d, hhmm))
                out.append(Sesion(
                    cine_id=cine.id,
                    titulo=titulo,
                    inicio=combine(d, hhmm),
                    version=version,
                    eventos=eventos,
                    url=ficha["href"] if ficha else URL,
                    poster=img["src"] if img and img["src"].startswith("http") else None,
                ))
    return out


class Callao(Scraper):
    cadena = "Callao"
    # Su web a veces publica una cartelera vieja (dic-2026: fechas de mayo-junio): 0 pases válidos
    # en la semana es un aviso, no un fallo que ponga el run en rojo.
    puede_estar_vacia = True

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        html = await ctx.fetch.get_text(URL)
        res = [s for s in parse_cartelera(html, cine, ctx.hoy) if ctx.en_rango(s.inicio.date())]
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
