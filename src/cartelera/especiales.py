"""Sesiones especiales: histórico propio y páginas por tipo (/especiales/<tipo>/).

Los horarios solo cubren 7 días, así que una página «ópera en cines de Madrid» se quedaría vacía
muchas semanas. Por eso cada sesión especial que vemos se guarda en docs/data/especiales.json
(se conserva DIAS_HISTORIAL días): con eso cada página por tipo tiene, además de las próximas
sesiones, datos propios que no están en ninguna otra web — qué cines lo hacen, cada cuánto, qué
día de la semana y a qué hora suelen ser.

Cada sesión del histórico: {"t": "2026-12-21T19:30", "c": cine, "p": película, "n": título, "e": [etiquetas]}.
El histórico se arrancó el 21-dic-2026 con las sesiones especiales del historial de git (desde el 14-nov).
"""

from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from .textos import comunes

DIAS_HISTORIAL = 400
MIN_INDEXAR = 8  # sesiones en el histórico (o 3 próximas) para que la página de un tipo se indexe

# slug → (nombre corto, título de la página, descripción meta)
CATEGORIAS: dict[str, tuple[str, str, str]] = {
    "opera-ballet": (
        "Ópera, ballet y conciertos",
        "Ópera, ballet y conciertos en cines de Madrid: próximas sesiones",
        "Retransmisiones de ópera, zarzuela, ballet y conciertos en cines de Madrid: próximas sesiones, qué cines "
        "las programan, qué día suelen ser y a qué hora."),
    "ciclos": (
        "Ciclos, festivales y clásicos",
        "Ciclos de cine, festivales y clásicos en Madrid: próximas sesiones",
        "Ciclos, festivales, clásicos y cortometrajes en las salas de Madrid: próximas sesiones y qué cines los "
        "programan con más frecuencia."),
    "coloquios": (
        "Coloquios, presentaciones y actividades",
        "Cine con coloquio y presentaciones en Madrid: próximas sesiones",
        "Proyecciones con coloquio, presentaciones con el equipo, preestrenos, talleres y catas en cines de Madrid: "
        "próximas sesiones y cines que las organizan."),
    "con-bebes": (
        "Sesiones con bebés",
        "Cine con bebés en Madrid: sesiones TETA y para ir con bebés",
        "Sesiones de cine para ir con bebés (sesiones TETA) en Madrid: próximas fechas y cines que las hacen."),
    "accesibles": (
        "Sesiones accesibles",
        "Sesiones de cine accesibles en Madrid: relajadas, con audiodescripción o subtítulos",
        "Sesiones relajadas, con audiodescripción, subtítulos para personas sordas o lengua de signos en cines de "
        "Madrid: próximas fechas y cines."),
}
_FIJAS = {
    "Ópera y zarzuela": "opera-ballet", "Ballet": "opera-ballet", "Concierto": "opera-ballet",
    "Coloquio": "coloquios", "Presentación": "coloquios", "Encuentro": "coloquios", "Charla": "coloquios",
    "Preestreno": "coloquios", "Taller": "coloquios", "Cata / degustación": "coloquios",
    "Crochet & Cine": "coloquios",
    "Sesión TETA (con bebés)": "con-bebes", "Con bebés": "con-bebes",
    "Sesión accesible": "accesibles",
}
DIAS_SEM = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre"]


def categoria(etiqueta: str) -> str:
    """Etiqueta de sesión → slug de categoría. Lo que no es fijo (nombres de ciclo de cada cine,
    festivales, cortometrajes, maratones, «sesión especial») va a «ciclos»."""
    return _FIJAS.get(etiqueta, "ciclos")


def categorias(etiquetas: list[str]) -> set[str]:
    return {categoria(x) for x in etiquetas or []}


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


# --------------------------------------------------------------------------- histórico
def actualizar(data_dir: Path, sesiones: list[dict], titulos: dict[str, str], hoy: str) -> list[dict]:
    """Mete en especiales.json las sesiones con etiqueta de evento y devuelve el histórico entero.
    Clave: cine + película + hora (si una sesión cambia de etiquetas, se queda la última versión)."""
    f = data_dir / "especiales.json"
    hist = json.loads(f.read_text("utf-8")) if f.exists() else []
    por_clave = {(x["c"], x["p"], x["t"]): x for x in hist}
    for s in sesiones:
        if s.get("e"):
            por_clave[(s["c"], s["p"], s["t"])] = {"t": s["t"], "c": s["c"], "p": s["p"],
                                                    "n": titulos.get(s["p"], s["p"]), "e": list(s["e"])}
    limite = (date.fromisoformat(hoy) - timedelta(days=DIAS_HISTORIAL)).isoformat()
    hist = sorted((x for x in por_clave.values() if x["t"][:10] >= limite), key=lambda x: (x["t"], x["c"], x["p"]))
    f.write_text(json.dumps(hist, ensure_ascii=False, indent=0), "utf-8")
    return hist


def de_categoria(hist: list[dict], cat: str) -> list[dict]:
    return [x for x in hist if cat in categorias(x["e"])]


# --------------------------------------------------------------------------- bloques de datos
def _fecha(d: str) -> str:
    x = date.fromisoformat(d[:10])
    return f"{x.day} de {_MESES[x.month - 1]}"


def resumen(hist_cat: list[dict], hoy: str) -> str:
    """Una frase con lo que dice el histórico: cuántas sesiones, en cuántos cines, desde cuándo."""
    pasadas = [x for x in hist_cat if x["t"][:10] < hoy]
    if not pasadas:
        return ""
    cines = {x["c"] for x in pasadas}
    return (f"<p>Desde el {_fecha(pasadas[0]['t'])} hemos visto <strong>{len(pasadas)} sesiones</strong> de este "
            f"tipo en <strong>{len(cines)} cine{'s' if len(cines) != 1 else ''}</strong> de Madrid.</p>")


def tabla_cines(hist_cat: list[dict], cines: dict, raiz: str = "../../", maximo: int = 15) -> str:
    """Qué cines lo programan: sesiones vistas, última vez, días y hora habituales, ciclos más repetidos."""
    por_cine: dict[str, list[dict]] = defaultdict(list)
    for x in hist_cat:
        if x["c"] in cines:
            por_cine[x["c"]].append(x)
    if not por_cine:
        return ""
    filas = []
    for cid, xs in sorted(por_cine.items(), key=lambda kv: (-len(kv[1]), cines[kv[0]]["nombre"])):
        dias = Counter(date.fromisoformat(x["t"][:10]).weekday() for x in xs)
        habituales = [DIAS_SEM[d] for d, n in comunes(dias, 2) if n >= max(2, len(xs) // 4)]
        minutos = median(int(x["t"][11:13]) * 60 + int(x["t"][14:16]) for x in xs)
        hora = f"{int(minutos // 60):02d}:{int(minutos % 60) // 15 * 15:02d}"
        etiquetas = Counter(t for x in xs for t in x["e"])
        cuando = f'{", ".join(habituales) or "días variables"}, hacia las {hora}'
        filas.append(
            f'<tr><td><a href="{raiz}cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a><br>'
            f'<small>{e(", ".join(t for t, _ in comunes(etiquetas, 2)))}</small></td><td>{len(xs)}</td>'
            f'<td>{e(cuando)}<br><small>Última o próxima: {e(_fecha(max(x["t"] for x in xs)))}</small></td></tr>')
    return ('<table class="datos-semana"><caption>Cines que programan este tipo de sesiones (según lo que hemos '
            'visto en sus horarios)</caption><thead><tr><th>Cine y qué programa</th><th>Sesiones</th>'
            '<th>Cuándo suele ser</th></tr></thead>'
            f'<tbody>{"".join(filas[:maximo])}</tbody></table>')


def titulos_recientes(hist_cat: list[dict], hoy: str, n: int = 12) -> str:
    """Últimos títulos programados de este tipo (ya pasados): da idea de lo que suele haber."""
    vistos, out = set(), []
    for x in sorted((x for x in hist_cat if x["t"][:10] < hoy), key=lambda x: x["t"], reverse=True):
        if x["n"] in vistos:
            continue
        vistos.add(x["n"])
        out.append(f"<li>{e(x['n'])} <small>({e(_fecha(x['t']))})</small></li>")
        if len(out) >= n:
            break
    return f'<ul class="recientes">{"".join(out)}</ul>' if out else ""


def jsonld_eventos(proximas: list[dict], cines: dict, pelis: dict, dominio: str, maximo: int = 40) -> list[dict]:
    """ScreeningEvent de schema.org para las próximas sesiones especiales (sin direcciones inventadas:
    solo la localidad que ya tenemos de cada cine)."""
    out = []
    for s in sorted(proximas, key=lambda s: s["t"])[:maximo]:
        cine = cines.get(s["c"]) or {}
        lugar = {"@type": "MovieTheater", "name": cine.get("nombre", s["c"]),
                 "url": f"https://{dominio}/cine/{s['c']}/",
                 "address": {"@type": "PostalAddress", "addressLocality": cine.get("localidad") or "Madrid",
                             "addressRegion": "Madrid", "addressCountry": "ES"}}
        if cine.get("lat") and cine.get("lon"):
            lugar["geo"] = {"@type": "GeoCoordinates", "latitude": cine["lat"], "longitude": cine["lon"]}
        titulo = (pelis.get(s["p"]) or {}).get("titulo", s["p"])
        ev = {"@context": "https://schema.org", "@type": "ScreeningEvent",
              "name": f"{titulo} ({', '.join(s['e'])})", "startDate": _iso_madrid(s["t"]),
              "eventStatus": "https://schema.org/EventScheduled",
              "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
              "location": lugar, "workPresented": {"@type": "Movie", "name": titulo},
              "url": f"https://{dominio}/pelicula/{s['p']}/"}
        if s.get("v"):
            ev["videoFormat"] = s["v"]
        if str(s.get("u", "")).startswith("http"):
            oferta = {"@type": "Offer", "url": s["u"], "availability": "https://schema.org/InStock"}
            if s.get("pr") is not None and not s.get("pa"):
                oferta.update(price=s["pr"], priceCurrency="EUR")
            ev["offers"] = oferta
        out.append(ev)
    return out


def _iso_madrid(t: str) -> str:
    """'2026-12-21T19:30' → '2026-12-21T19:30:00+01:00' (horario de verano incluido)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.fromisoformat(t).replace(tzinfo=ZoneInfo("Europe/Madrid")).isoformat()


def indexable(hist_cat: list[dict], proximas: list[dict]) -> bool:
    return len(hist_cat) >= MIN_INDEXAR or len(proximas) >= 3
