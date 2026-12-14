"""Cines Callao.

Fuente principal (dic-2026): su venta de entradas en ReservaEntradas, que siempre está al día.
La web propia (cinescallao.es, WordPress/Divi) a veces publica una cartelera vieja (dic-2026 mostraba
fechas de mayo-junio), así que solo se conserva su parser por si hay que volver a ella.

https://www.reservaentradas.com/cine/madrid/callao           enlaces a /sesiones/madrid/callao/<slug>/<id>/
https://www.reservaentradas.com/sesiones/madrid/callao/<slug>/<id>/
  `Sesiones = {"<id sesión>": {"item_name": "CLUB KID", "item_category4": "DIGITAL",
                               "item_category5": "Sala 2", "session_datetime": "2026-12-12T22:00"}, …};`
  meta og:image                                                cartel
  compra: /entrada/madrid/callao/<slug>/<id sesión>/?step=2

cinescallao.es/cartelera-de-cine/ (parse_cartelera, sin uso en el scrape)
  .et_pb_column (una por película) → .et_pb_text_inner: etiquetas, título y
  "Viernes 4/12 15:45, 18:00, 19:30 ______ Sábado 5/12 19:30 …"
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..normalize import eventos_desde_texto
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

URL = "https://cinescallao.es/cartelera-de-cine/"
RE_BASE = "https://www.reservaentradas.com"
RE_CINE = RE_BASE + "/cine/madrid/callao"
_FICHA_RE = re.compile(r"""href=["'](https://www\.reservaentradas\.com/sesiones/madrid/callao/([\w-]+)/(\d+))""")
_SESIONES_JS = re.compile(r"Sesiones\s*=\s*\{")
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


# ------------------------------------------------------------------ ReservaEntradas (fuente actual)
def fichas_re(html: str) -> list[tuple[str, str]]:
    """[(url de la ficha, slug)] sin repetir."""
    out: list[tuple[str, str]] = []
    for m in _FICHA_RE.finditer(html):
        par = (m.group(1) + "/", m.group(2))
        if par not in out:
            out.append(par)
    return out


def parse_ficha_re(html: str, cine: Cine, slug: str) -> list[Sesion]:
    m = _SESIONES_JS.search(html)
    if not m:
        return []
    try:
        datos, _ = json.JSONDecoder().raw_decode(html, m.end() - 1)
    except ValueError:
        return []
    og = BeautifulSoup(html, "lxml").select_one("meta[property='og:image']")
    poster = og.get("content") if og else None
    out: list[Sesion] = []
    for sid, s in (datos or {}).items():
        titulo = str(s.get("item_name") or "").strip()
        try:
            inicio = datetime.fromisoformat(str(s.get("session_datetime")))
        except ValueError:
            continue
        if not titulo:
            continue
        fmt = str(s.get("item_category4") or "")
        out.append(Sesion(
            cine_id=cine.id,
            titulo=titulo,
            inicio=inicio,
            version=version_callao([titulo, fmt]),
            formatos=["3D"] if re.search(r"\b3D\b", fmt, re.I) else [],
            eventos=eventos_desde_texto(titulo, fmt),
            sala=str(s.get("item_category5") or "").strip() or None,
            url=f"{RE_BASE}/entrada/madrid/callao/{slug}/{sid}/?step=2",
            poster=poster if poster and poster.startswith("http") else None,
        ))
    return out


# ------------------------------------------------------------------ web propia (respaldo)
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
    # Sala de una pantalla grande que también hace eventos: una semana sin cine es posible.
    puede_estar_vacia = True

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        (cine,) = self.cines
        lista = await ctx.fetch.get_text(RE_CINE)
        fichas = fichas_re(lista)
        if not fichas:
            # Página de mantenimiento (/fault/downtime) o respuesta rara: mejor error, así el pipeline
            # reutiliza los datos del run anterior en vez de dejar Callao vacío como "aviso".
            raise RuntimeError(f"ReservaEntradas sin películas para Callao ({len(lista)} bytes, ¿caída?)")
        res: list[Sesion] = []
        vistos: set[tuple] = set()
        for url, slug in fichas:
            try:
                html = await ctx.fetch.get_text(url)
            except Exception as e:  # una ficha caída no tumba la cadena
                self.log.warning("%s: %s", url, e)
                continue
            for s in parse_ficha_re(html, cine, slug):
                k = (s.titulo, s.inicio, s.sala)
                if k in vistos or not ctx.en_rango(s.inicio.date()):
                    continue
                vistos.add(k)
                res.append(s)
        self.log.info("%s: %d sesiones (%d fichas)", cine.nombre, len(res), len(fichas))
        return res
