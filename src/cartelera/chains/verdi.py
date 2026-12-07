"""Cines Verdi Madrid — JSON-LD.

Portada: ItemList de Movie (url + póster) + ScreeningEvent de HOY.
Ficha de cada película: ScreeningEvent de toda la semana.
"""

from __future__ import annotations

import asyncio
import re
import time

from .. import jsonld
from ..models import Cine, Sesion
from ..normalize import version_desde_texto
from ..timeutil import parse_iso
from .base import Ctx, Scraper


def _version(idioma: str) -> str | None:
    """Verdi proyecta todo en V.O.: si el idioma no es castellano ('Inglés', 'Francés'...), es VOSE.

    Antes publicaba 'Versión Original Subtitulada' / 'Versión Original Castellano'; desde
    dic-2026 pone sólo el idioma, que version_desde_texto no reconoce.
    """
    return version_desde_texto(idioma) or ("VOSE" if (idioma or "").strip() else None)


def parse_portada(html: str) -> list[dict]:
    pelis: dict[str, dict] = {}
    for lista in jsonld.de_tipo(html, "ItemList"):
        for it in lista.get("itemListElement", []):
            m = it.get("item", it) if isinstance(it, dict) else {}
            url = m.get("url") or m.get("@id")
            if url and m.get("name"):
                pelis[url] = {"titulo": m["name"], "url": url, "poster": jsonld.imagen(m)}
    return list(pelis.values())


def _precio(v) -> float | None:
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return x if 0 <= x < 100 else None


def parse_eventos(
    html: str, cine: Cine, poster: str | None = None, titulo: str | None = None
) -> list[Sesion]:
    idx = jsonld.indice_por_id(html)
    out = []
    for ev in jsonld.de_tipo(html, "ScreeningEvent"):
        if not ev.get("startDate"):
            continue
        # En las fichas, workPresented sólo trae {"@id": ...}: hay que resolverlo
        peli = jsonld.resolver(ev.get("workPresented") or {}, idx)
        if not (peli.get("name") or ev.get("name") or titulo):
            continue
        oferta = ev.get("offers") or {}
        if isinstance(oferta, list):
            oferta = oferta[0] if oferta else {}
        out.append(
            Sesion(
                cine_id=cine.id,
                titulo=peli.get("name") or ev.get("name") or titulo,
                inicio=parse_iso(ev["startDate"]),
                version=_version(ev.get("inLanguage") or peli.get("inLanguage") or ""),  # en fichas va en la sesión
                url=oferta.get("url") or peli.get("@id"),
                poster=poster or jsonld.imagen(peli),
                duracion_min=jsonld.duracion_min(peli.get("duration")),
                precio=_precio(oferta.get("price")),
            )
        )
    return out


class Verdi(Scraper):
    cadena = "Verdi"

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        # A veces la portada llega sin el ItemList (página intermedia/caché): reintentar antes de rendirse
        for intento in range(1, 4):
            # A partir del 2º intento, URL distinta para saltar cachés intermedias (CDN)
            url = cine.web if intento == 1 else f"{cine.web}{'&' if '?' in cine.web else '?'}_={int(time.time())}"
            portada = await ctx.fetch.get_text(url)
            pelis = parse_portada(portada)
            if pelis:
                break
            titulo = re.search(r"<title[^>]*>(.*?)</title>", portada, re.S | re.I)
            self.log.warning(
                "%s: portada sin películas (intento %d/3, %d bytes, título %r, ld+json: %d)",
                cine.nombre, intento, len(portada), (titulo.group(1).strip()[:80] if titulo else None),
                portada.count("application/ld+json"),
            )
            await asyncio.sleep(10 * intento)
        self.log.info("%s: %d películas", cine.nombre, len(pelis))

        async def ficha(p: dict) -> list[Sesion]:
            try:
                html = await ctx.fetch.get_text(p["url"])
                return parse_eventos(html, cine, p["poster"], p["titulo"])
            except Exception as e:
                self.log.warning("ficha %s: %s", p["url"], e)
                return []

        res = [s for lote in await asyncio.gather(*(ficha(p) for p in pelis)) for s in lote]
        if not res:  # plan B: al menos lo de hoy que viene en portada
            res = parse_eventos(portada, cine)
        return [s for s in res if ctx.en_rango(s.inicio.date())]
