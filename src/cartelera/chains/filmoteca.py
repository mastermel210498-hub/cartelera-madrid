"""Filmoteca Española (Cine Doré) — venta de entradas en sacatuentrada.es (HTML estático, paginado).

https://entradasfilmoteca.sacatuentrada.es/es/busqueda?&pagina=N
  [data-fecha="2026-12-09"]          una tarjeta por pase (2000-01-01 = abonos/bonos → fuera)
  .categoria p                       ciclo
  .titulo                            "El hombre robado (2007)" → se quita el año
  .descripcion                       "Miércoles 9 de diciembre a las 17:30h (Sala 1. CICLO…)"
                                     + avisos de taquilla ("*Aunque…") que no cuentan
  a[href*='/es/entradas/']           compra (solo cuando la venta está abierta)
  a[href*='/productos/descripcion/']  ficha de la sesión (siempre): enlace si aún no hay venta
  img[data-src]                      cartel
"""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, parse_hhmm
from .base import Ctx, Scraper

BASE = "https://entradasfilmoteca.sacatuentrada.es"
_HORA = re.compile(r"a\s+las\s+(\d{1,2}[:.]\d{2})\s*h?\s*(?:\(([^)]*)\))?", re.I)
_ANYO = re.compile(r"\s*\(\d{4}\)\s*$")
MAX_PAGINAS = 10


def url_pagina(n: int) -> str:
    return f"{BASE}/es/busqueda?&pagina={n}"


def parse_pagina(html: str, cine: Cine) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    for card in soup.select("[data-fecha]"):
        try:
            d = date.fromisoformat(card["data-fecha"].strip())
        except ValueError:
            continue
        t = card.select_one(".titulo")
        if d.year < 2001 or t is None:
            continue
        crudo = t.get_text(" ", strip=True)
        titulo = _ANYO.sub("", crudo).strip()
        desc_el = card.select_one(".descripcion")
        desc = (desc_el.get_text(" ", strip=True) if desc_el else "").split("*Aunque")[0]
        m = _HORA.search(desc)
        hhmm = parse_hhmm(m.group(1).replace(".", ":")) if m else None
        if not titulo or not hhmm:
            continue
        sala = m.group(2).split(".")[0].strip() if m.group(2) else None
        compra = (card.select_one("a[href*='/entradas/']")
                  or card.select_one("a[href*='/productos/descripcion/']"))
        img = card.select_one("img[data-src]")
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=combine(d, hhmm),
            eventos=eventos_desde_texto(crudo, desc),
            sala=sala or None,
            url=compra["href"].strip() if compra else BASE + "/",
            poster=img["data-src"].strip() if img else None,
        ))
    return out


class Filmoteca(Scraper):
    cadena = "Filmoteca Española"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        res: list[Sesion] = []
        vistos: set[tuple] = set()
        for n in range(1, MAX_PAGINAS + 1):
            pagina = parse_pagina(await ctx.fetch.get_text(url_pagina(n)), cine)
            if not pagina:
                break
            for s in pagina:
                k = (s.titulo, s.inicio)
                if k not in vistos and ctx.en_rango(s.inicio.date()):
                    vistos.add(k)
                    res.append(s)
            if min(s.inicio.date() for s in pagina) >= ctx.fechas()[-1]:
                break  # ya pasamos la semana
        self.log.info("%s: %d sesiones", cine.nombre, len(res))
        return res
