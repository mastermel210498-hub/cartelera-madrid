"""Palacio de la Prensa (Callao) — web SPA de Janto. La propia web pide los datos a una API JSON
pública, sin claves ni sesión; se usan las mismas dos llamadas que hace el navegador:

https://apiw5.janto.es/v5/events/01?combinedsalesentities=20,99,105
  events.<id>: name, type.text ("cine", "cine v.o.s.e.", "pases especiales", "monÓlogos"…),
               startDate / endDate (epoch), urlName, image
https://apiw5.janto.es/v5/sessions/<id>/short/01
  sessions.<n>: startSession (epoch), duration, venue.room.name ("Sala 3"), InfoEvSes1-3, image

Sólo cine (también v.o.s.e. y pases especiales); monólogos, podcast, etc. fuera. La sala alterna
cine y espectáculos: semanas sin cine son normales (`puede_estar_vacia`).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import to_madrid
from .base import Ctx, Scraper

API = "https://apiw5.janto.es/v5"
EVENTOS = API + "/events/01?combinedsalesentities=20,99,105"
WEB = "https://palaciodelaprensa.com"
TIPOS_CINE = ("cine", "cine v.o.s.e.", "pases especiales")


def _fecha(epoch: int | float | None) -> datetime | None:
    if not epoch:
        return None
    return to_madrid(datetime.fromtimestamp(int(epoch), tz=timezone.utc))


def parse_eventos(texto: str) -> list[dict]:
    """Eventos de cine: [{id, nombre, tipo, inicio, fin, url, poster}]."""
    out: list[dict] = []
    for e in (json.loads(texto).get("events") or {}).values():
        tipo = ((e.get("type") or {}).get("text") or "").strip().lower()
        if tipo not in TIPOS_CINE or not e.get("id") or not e.get("name"):
            continue
        out.append({
            "id": e["id"],
            "nombre": e["name"].strip(),
            "tipo": tipo,
            "inicio": _fecha(e.get("startDate")),
            "fin": _fecha(e.get("endDate")),
            "url": f"{WEB}/espectaculo/{e.get('urlName') or e['id']}/{e['id']}",
            "poster": e.get("image") or None,
        })
    return out


def parse_sesiones(texto: str, cine: Cine, ev: dict) -> list[Sesion]:
    out: list[Sesion] = []
    for s in (json.loads(texto).get("sessions") or {}).values():
        inicio = _fecha(s.get("startSession"))
        if inicio is None:
            continue
        titulo = (s.get("InfoEvSes1") or "").strip() or ev["nombre"]
        notas = [s.get("InfoEvSes2"), s.get("InfoEvSes3"), s.get("info")]
        version = "VOSE" if ev["tipo"] == "cine v.o.s.e." or re.search(r"V\.?O\.?S\.?E", titulo, re.I) else None
        eventos = eventos_desde_texto(titulo, *[n for n in notas if n and not str(n).isdigit()])
        if ev["tipo"] == "pases especiales" and "Sesión especial" not in eventos:
            eventos.append("Sesión especial")
        sala = (((s.get("venue") or {}).get("room") or {}).get("name") or "").strip()
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=inicio,
            version=version,
            eventos=eventos,
            sala=sala or None,
            url=ev["url"],
            poster=s.get("image") or ev["poster"],
            duracion_min=s.get("duration") or None,
        ))
    return out


class Palacio(Scraper):
    cadena = "Palacio de la Prensa"
    puede_estar_vacia = True

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        eventos = parse_eventos(await ctx.fetch.get_text(EVENTOS))
        desde, hasta = ctx.fechas()[0], ctx.fechas()[-1]
        res: list[Sesion] = []
        for ev in eventos:
            # sólo los que caen en la semana: menos peticiones
            if ev["fin"] and ev["fin"].date() < desde or ev["inicio"] and ev["inicio"].date() > hasta:
                continue
            try:
                txt = await ctx.fetch.get_text(f"{API}/sessions/{ev['id']}/short/01")
            except Exception as e:
                self.log.warning("%s: %s", ev["id"], e)
                continue
            res += [s for s in parse_sesiones(txt, cine, ev) if ctx.en_rango(s.inicio.date())]
        self.log.info("%s: %d sesiones (%d títulos de cine)", cine.nombre, len(res), len(eventos))
        return res
