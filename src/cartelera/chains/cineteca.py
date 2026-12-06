"""Cineteca Madrid (Matadero) — Drupal. Listado de actividades con sus días de proyección.

https://www.cinetecamadrid.com/programacion?to=today&page=N      (20 por página; vacía al final)
  h2.title a[href^="/programacion/"]       título (ficha)
  .fCategory                                sección: ESTRENOS, FESTIVALES, CICLOS…
  .field-name-field-duration                "(83')"
  .image-holder img                         imagen
  [class*=dias-de-proyeccion] > div         "<strong>Diciembre</strong>: Vie-4 (20:00), Sáb-5 (20:00)"
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto, unidecode
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://www.cinetecamadrid.com"
URL = BASE + "/programacion?to=today&page={n}"
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
         "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_DIA = re.compile(r"[A-Za-zÁÉÍÓÚáéíóú]{2,4}\.?-\s*(\d{1,2})\s*\(([^)]*)\)")


def parse_lista(html: str, cine: Cine, hoy: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    for a in soup.select("h2.title a[href^='/programacion/']"):
        c = a
        while c is not None and not (hasattr(c, "select_one") and c.select_one("[class*='dias-de-proyeccion']")):
            c = c.parent
        if c is None:
            continue
        titulo = a.get_text(" ", strip=True)
        sec = c.select_one(".fCategory")
        seccion = sec.get_text(" ", strip=True).capitalize() if sec else ""
        eventos = [seccion] if seccion and seccion.lower() != "estrenos" else []
        eventos += [e for e in eventos_desde_texto(titulo, seccion) if e not in eventos]
        dur = c.select_one(".field-name-field-duration")
        m = re.search(r"(\d{2,3})", dur.get_text()) if dur else None
        img = c.select_one(".image-holder img")
        for linea in c.select("[class*='dias-de-proyeccion'] div"):
            if linea.find("div"):
                continue  # sólo las líneas finales ("Diciembre: …")
            txt = linea.get_text(" ", strip=True)
            mm = re.match(r"\s*([A-Za-zÁÉÍÓÚáéíóú]+)\s*:", txt)
            mes = MESES.get(unidecode(mm.group(1)).lower()) if mm else None
            if not mes:
                continue
            for dnum, horas in _DIA.findall(txt):
                d = infer_year(int(dnum), mes, hoy)
                for hm in re.findall(r"\d{1,2}[:.]\d{2}", horas):
                    hhmm = parse_hhmm(hm.replace(".", ":"))
                    if not hhmm:
                        continue
                    out.append(Sesion(
                        cine_id=cine.id,
                        titulo=titulo,
                        inicio=combine(d, hhmm),
                        eventos=eventos,
                        url=urljoin(BASE, a["href"]),
                        poster=urljoin(BASE, img["src"]) if img and img.get("src") else None,
                        duracion_min=int(m.group(1)) if m else None,
                    ))
    return out


class Cineteca(Scraper):
    cadena = "Cineteca"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        res: list[Sesion] = []
        vistos: set[tuple] = set()
        for n in range(6):  # ~20 actividades por página; normalmente 3 páginas
            try:
                html = await ctx.fetch.get_text(URL.format(n=n))
            except Exception as e:
                self.log.warning("página %d: %s", n, e)
                break
            ses = parse_lista(html, cine, ctx.hoy)
            if not ses and "/programacion/" not in html:
                break
            nuevos = 0
            for s in ses:
                k = (s.titulo, s.inicio)
                if k in vistos or not ctx.en_rango(s.inicio.date()):
                    continue
                vistos.add(k)
                res.append(s)
                nuevos += 1
            if not ses:
                break
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
