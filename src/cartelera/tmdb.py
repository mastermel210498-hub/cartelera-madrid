"""Enriquecimiento de fichas con TMDB (The Movie Database).

Este producto usa la API de TMDB pero no está respaldado ni certificado por TMDB.

- Token en la variable de entorno TMDB_TOKEN (GitHub: Settings → Secrets → TMDB_TOKEN,
  el "API Read Access Token" v4, el largo que empieza por eyJ…).
- Caché en docs/data/tmdb.json: cada película se consulta una vez (y los "no encontrados"
  se reintentan pasados 3 días), así no repetimos llamadas en cada run.
- Sin token, no hace nada: la web funciona igual, sólo sin reparto/géneros.
- No se guarda la sinopsis (`overview`): es texto de la distribuidora con derechos de autor
  (AdSense lo marcó el 14-dic-2026). La descripción de la ficha se redacta con datos (textos.py).
- Plan B sin TMDB: variable FICHAS=wikidata (ver wikidata.py). Antes de activarlo, lanzar a mano el
  workflow «Probar Wikidata», que empareja la cartelera real sin tocar la web.
"""

from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path

log = logging.getLogger("cartelera.tmdb")

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/"


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in t).split())


def _sim(a: str, b: str) -> float:
    return SequenceMatcher(None, _norm(a), _norm(b)).ratio()


# Emparejamientos a mano cuando la búsqueda elige mal (slug → id de TMDB)
FORZADOS: dict[str, int] = {
    "la-tumba-de-las-luciernagas": 12477,  # la de Takahata (1988), no la serie de TV de 2005
    "dune-parte-1": 438631,
    "dune-parte-uno": 438631,
}

_COLAS = re.compile(
    r"\s*(?:[-–:·]\s*)?(?:\(\s*)?\b(?:re|re-?estreno|reposici[oó]n|v\.?o\.?s\.?e\.?|vose|v\.?o\.?|"
    r"versi[oó]n original(?: subtitulada)?|\d{1,2}[ºª]?\s*aniversario|(?<=\()(?:19|20)\d\d)(?:\s*\))?\s*$",
    re.I)


def consulta(titulo: str) -> str:
    """Título para buscar en TMDB sin las colas de cartelera: "(Re)", "Reestreno", "VOSE",
    "20 aniversario", "(2026)"… ("The Holiday (Vacaciones) - Reestreno" → "The Holiday (Vacaciones)")."""
    t = (titulo or "").strip()
    for _ in range(3):
        n = _COLAS.sub("", t).strip()
        if n == t or not n:
            break
        t = n
    return t


def anio(titulo: str) -> int | None:
    """Año entre paréntesis al final del título ("Primavera (2026)") → filtro de la búsqueda."""
    m = re.search(r"\((19|20)(\d\d)\)\s*$", titulo or "")
    return int(m.group(1) + m.group(2)) if m else None


def elegir(titulo: str, resultados: list[dict], hoy: date | None = None) -> dict | None:
    """Mejor candidato de /search/movie para un título de cartelera.

    Puntúa parecido del título (español u original) y cercanía de la fecha de estreno
    (lo normal es que esté en cines algo estrenado hace poco), con un plus por popularidad.
    Devuelve None si nada se parece lo suficiente.
    """
    hoy = hoy or date.today()
    mejor, mejor_p = None, 0.0
    for r in resultados[:10]:
        sim = max(_sim(titulo, r.get("title", "")), _sim(titulo, r.get("original_title", "")))
        if sim < 0.6:
            continue
        p = sim * 2
        fecha = r.get("release_date") or ""
        if len(fecha) >= 4:
            try:
                dias = abs((hoy - date.fromisoformat(fecha[:10])).days)
                p += 1.0 if dias < 200 else 0.5 if dias < 800 else 0.0  # reestrenos y clásicos: menos
            except ValueError:
                pass
        p += min((r.get("popularity") or 0) / 100, 0.5)
        if p > mejor_p:
            mejor, mejor_p = r, p
    return mejor


def ficha(det: dict) -> dict:
    """Detalle de TMDB (con credits) → lo que guardamos y mostramos."""
    cred = det.get("credits") or {}
    dirs = [c["name"] for c in cred.get("crew", []) if c.get("job") == "Director"]
    reparto = [c["name"] for c in sorted(cred.get("cast", []), key=lambda c: c.get("order", 99))[:6]]
    out = {
        "id": det["id"],
        "titulo": det.get("title"),
        "original": det.get("original_title"),
        "generos": [g["name"] for g in det.get("genres", [])],
        "director": dirs[:2],
        "reparto": reparto,
        "estreno": det.get("release_date") or None,
        "duracion": det.get("runtime") or None,
        "nota": round(det["vote_average"], 1) if det.get("vote_count", 0) >= 20 else None,
        "url": f"https://www.themoviedb.org/movie/{det['id']}",
    }
    return {k: v for k, v in out.items() if v not in (None, [], "")}


def fuente_fichas() -> str:
    """De dónde salen las fichas: "tmdb" (por defecto) o "wikidata" (variable FICHAS, ver wikidata.py)."""
    return "wikidata" if (os.getenv("FICHAS") or "").strip().lower() == "wikidata" else "tmdb"


def enriquecer(data_dir: Path, token: str | None = None, cliente=None, fuente: str | None = None,
               cliente_wd=None) -> dict:
    """Completa docs/data/tmdb.json para las películas de index.json y mete el póster de
    TMDB en index.json (la app lo usa). Devuelve un pequeño resumen."""
    fuente = fuente or fuente_fichas()
    token = "" if fuente == "wikidata" else (token or os.getenv("TMDB_TOKEN") or "")
    cache_f = data_dir / "tmdb.json"
    cache = json.loads(cache_f.read_text("utf-8")) if cache_f.exists() else {}
    for v in cache.values():  # fichas antiguas: fuera la sinopsis copiada de TMDB
        if isinstance(v, dict):
            for k in ("sinopsis", "poster", "fondo"):  # texto e imágenes de la distribuidora: fuera
                v.pop(k, None)
    idx_f = data_dir / "index.json"
    idx = json.loads(idx_f.read_text("utf-8"))
    hoy = date.today()
    nuevos = fallos = 0
    # Películas que solo tienen preventa (aún no en la semana): también se buscan, para su ficha
    pre_f = data_dir / "preventa.json"
    pre = json.loads(pre_f.read_text("utf-8")).get("peliculas", []) if pre_f.exists() else []
    a_buscar = idx["peliculas"] + [p for p in pre if p["id"] not in {x["id"] for x in idx["peliculas"]}]

    if token:
        if cliente is None:
            import httpx

            cliente = httpx.Client(
                base_url=API, timeout=20,
                headers={"Authorization": f"Bearer {token}", "accept": "application/json"},
            )
        for p in a_buscar:
            c = cache.get(p["id"])
            q = consulta(p["titulo"])
            forzado = FORZADOS.get(p["id"])
            if forzado:
                if c and c.get("id") == forzado:
                    continue
            elif c and (c.get("id") or c.get("no") and c["no"] > (hoy - timedelta(days=3)).isoformat()
                        and c.get("q", p["titulo"]) == q):  # consulta nueva (sin colas): reintentar ya
                continue
            try:
                if forzado:
                    cand = {"id": forzado}
                else:
                    params = {"query": q, "language": "es-ES", "region": "ES", "include_adult": "false"}
                    if anio(p["titulo"]):
                        params["year"] = anio(p["titulo"])
                    r = cliente.get("/search/movie", params=params)
                    r.raise_for_status()
                    cand = elegir(q, r.json().get("results", []), hoy)
                    if not cand and "year" in params:  # el año puede ser el del pase, no el del estreno
                        params.pop("year")
                        r = cliente.get("/search/movie", params=params)
                        r.raise_for_status()
                        cand = elegir(q, r.json().get("results", []), hoy)
                if not cand:
                    cache[p["id"]] = {"no": hoy.isoformat(), "q": q}
                    continue
                d = cliente.get(f"/movie/{cand['id']}", params={"language": "es-ES",
                                                                "append_to_response": "credits"})
                d.raise_for_status()
                cache[p["id"]] = ficha(d.json())
                nuevos += 1
            except Exception as e:  # TMDB caído: seguimos con lo que haya en caché
                fallos += 1
                log.warning("TMDB %s: %s", p["titulo"], e)
                if fallos > 10:
                    log.warning("Demasiados fallos de TMDB, lo dejo para el siguiente run")
                    break
    wd = {}
    if fuente == "wikidata":
        from . import wikidata
        if cliente_wd is None:
            import httpx

            cliente_wd = httpx.Client(timeout=20, headers={"User-Agent": wikidata.UA, "accept": "application/json"})
        wd = wikidata.completar(cache, a_buscar, cliente_wd, hoy)
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=0), "utf-8")

    # Duplicados: slugs con el mismo id de TMDB → uno canónico (alias.json) en índice y sesiones
    from collections import Counter

    from .alias import aplicar_en_disco, cargar, detectar, guardar
    ses_por_peli: Counter = Counter()
    for f in (data_dir / "dias").glob("*.json"):
        ses_por_peli.update(s["p"] for s in json.loads(f.read_text("utf-8")))
    hist_f = data_dir / "historico.json"
    hist = json.loads(hist_f.read_text("utf-8")) if hist_f.exists() else {}
    alias = detectar(cache, ses_por_peli, hist, cargar(data_dir), hoy)
    guardar(data_dir, alias, hoy)
    fusionadas = aplicar_en_disco(data_dir, alias) if alias else 0
    idx = json.loads(idx_f.read_text("utf-8"))

    # Título canónico y datos de TMDB en el índice (sin carteles: la web dibuja los suyos)
    canonicas = {v["a"] for v in alias.values()}
    for p in idx["peliculas"]:
        t = cache.get(p["id"]) or {}
        if p["id"] in canonicas and t.get("titulo"):  # película fusionada: título de TMDB (estable entre runs)
            p["titulo"] = t["titulo"]
        p.pop("poster", None)  # ni el de TMDB ni el de la cadena: la web usa carteles propios (carteles.py)
        if t.get("duracion") and not p.get("duracion"):
            p["duracion"] = t["duracion"]
        if t.get("generos"):
            p["generos"] = t["generos"][:3]
    idx_f.write_text(json.dumps(idx, ensure_ascii=False, indent=1), "utf-8")
    con = sum(1 for p in idx["peliculas"] if (cache.get(p["id"]) or {}).get("id"))
    return {"tmdb_nuevos": nuevos, "tmdb_con_ficha": con, "peliculas": len(idx["peliculas"]),
            "fallos": fallos, "token": bool(token), "fusionadas": fusionadas, "alias": len(alias),
            "fuente": fuente, **wd}
