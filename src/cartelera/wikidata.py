"""Fichas de película desde Wikidata (CC0): plan B a TMDB.

Se activa con la variable `FICHAS=wikidata` (en GitHub: Settings → Variables → FICHAS). Con ella
`tmdb.enriquecer()` deja de llamar a TMDB y rellena docs/data/tmdb.json desde Wikidata, con el
mismo formato de ficha, así el resto del sitio (textos, carteles, guías, alias, noindex) no cambia.

Qué se pierde frente a TMDB: la nota de los usuarios y parte de la cobertura de estrenos recientes
(sobre todo españoles). El reparto sale en el orden en que está en Wikidata, no siempre por cartel.

Cómo se empareja cada película de cartelera:
1. Si su ficha antigua tiene id de TMDB → el elemento de Wikidata con ese id (P4947). Es exacto.
2. Si no → búsqueda del título restringida a películas y `elegir()` de tmdb.py (parecido del título
   y cercanía de la fecha). Para no colgar a un estreno la ficha de una homónima antigua, solo se
   aceptan películas de los últimos 3 años, salvo que la cartelera la marque como reestreno o
   aniversario, o lleve el año en el título.

API: www.wikidata.org/w/api.php (wbgetentities + búsqueda con `haswbstatement`), sin SPARQL.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import date

log = logging.getLogger("cartelera.wikidata")

API = "https://www.wikidata.org/w/api.php"
UA = "CarteleraMadrid/1.0 (https://carteleramadrid.es/sobre/)"
# película, largometraje, película de animación, documental, proyecto cinematográfico (estrenos)
CLASES_PELI = ("Q11424", "Q24869", "Q202866", "Q93204", "Q18011172")
MINUTO = "http://www.wikidata.org/entity/Q7727"
ANIOS_MAX = 2

# Emparejamientos a mano (slug de cartelera → elemento de Wikidata)
FORZADOS: dict[str, str] = {}

# Etiqueta en español del género en Wikidata → géneros con los nombres que ya usa la web (los de TMDB)
_GENEROS = [
    (r"animaci", "Animación"),
    (r"documental", "Documental"),
    (r"ciencia ficci|dist[oó]pic|superh[eé]roe", "Ciencia ficción"),
    (r"fant[aá]s", "Fantasía"),
    (r"terror|slasher|zombi|monstruo|horror", "Terror"),
    (r"comedia|c[oó]mic|humor|sat[ií]ric|buddy", "Comedia"),
    (r"acci[oó]n", "Acción"),
    (r"aventura", "Aventura"),
    (r"cr[ií]men|polic[ií]ac|atraco|g[aá]nster|noir|hood film", "Crimen"),
    (r"suspens|thriller|espionaje", "Suspense"),
    (r"misterio", "Misterio"),
    (r"rom[aá]ntic|romance", "Romance"),
    (r"hist[oó]ric|biogr[aá]fic|b[ií]blic", "Historia"),  # «épico» no: Dune o La Odisea no son históricas
    (r"b[eé]lic|guerra", "Bélica"),
    (r"musical|m[uú]sica", "Música"),
    (r"infantil|familiar", "Familia"),
    (r"w[eé]stern", "Western"),
    (r"drama", "Drama"),
]
_ORDEN = {g: i for i, (_, g) in enumerate(_GENEROS)}


def generos(etiquetas: list[str], maximo: int = 4) -> list[str]:
    """["drama policíaco", "cine de suspenso", "drama"] → ["Drama", "Crimen", "Suspense"]: primero
    los que más se repiten entre las etiquetas, a igualdad en el orden de la tabla."""
    n: Counter = Counter()
    for et in etiquetas:
        for patron, g in _GENEROS:
            if re.search(patron, et or "", re.I):
                n[g] += 1
    return sorted(n, key=lambda g: (-n[g], _ORDEN[g]))[:maximo]


# --------------------------------------------------------------------------- lectura de entidades
def _claims(ent: dict, prop: str) -> list:
    cs = [c for c in (ent.get("claims") or {}).get(prop, []) if c.get("rank") != "deprecated"]
    pref = [c for c in cs if c.get("rank") == "preferred"]
    return [c["mainsnak"]["datavalue"]["value"] for c in (pref or cs)
            if c.get("mainsnak", {}).get("snaktype") == "value" and "datavalue" in c["mainsnak"]]


def _ids(ent: dict, prop: str) -> list[str]:
    return [v["id"] for v in _claims(ent, prop) if isinstance(v, dict) and v.get("id")]


def _etiqueta(ent: dict | None) -> str | None:
    lab = (ent or {}).get("labels") or {}
    return (lab.get("es") or lab.get("en") or {}).get("value")


def estreno(ent: dict) -> str | None:
    """Primera fecha de publicación (P577) como AAAA-MM-DD; con precisión de año o mes, día 01."""
    fechas = []
    for v in _claims(ent, "P577"):
        m = re.match(r"\+(\d{4})-(\d\d)-(\d\d)", v.get("time", ""))
        if not m:
            continue
        a, mes, d = m.groups()
        prec = v.get("precision", 11)
        fechas.append(f"{a}-{mes if prec >= 10 and mes != '00' else '01'}-{d if prec >= 11 and d != '00' else '01'}")
    return min(fechas) if fechas else None


def duracion(ent: dict) -> int | None:
    for v in _claims(ent, "P2047"):
        if v.get("unit") == MINUTO:
            try:
                return int(float(v["amount"]))
            except (ValueError, KeyError):
                pass
    return None


def es_pelicula(ent: dict) -> bool:
    return bool(set(_ids(ent, "P31")) & set(CLASES_PELI)) or bool(_claims(ent, "P4947"))


def ficha(qid: str, ent: dict, nombres: dict[str, dict]) -> dict:
    """Entidad de Wikidata (+ entidades de géneros y personas) → ficha con las claves de tmdb.ficha()."""
    orig = next((v.get("text") for v in _claims(ent, "P1476") if isinstance(v, dict)), None)
    out = {
        "id": qid,
        "original": orig,
        "generos": generos([_etiqueta(nombres.get(g)) or "" for g in _ids(ent, "P136")]),
        "director": [x for x in (_etiqueta(nombres.get(q)) for q in _ids(ent, "P57")[:2]) if x],
        "reparto": [x for x in (_etiqueta(nombres.get(q)) for q in _ids(ent, "P161")[:6]) if x],
        "estreno": estreno(ent),
        "duracion": duracion(ent),
        "url": f"https://www.wikidata.org/wiki/{qid}",
        "fuente": "wikidata",
    }
    return {k: v for k, v in out.items() if v not in (None, [], "")}


# --------------------------------------------------------------------------- llamadas a la API
def _get(cliente, **params) -> dict:
    r = cliente.get(API, params={"format": "json", **params})
    r.raise_for_status()
    return r.json()


def entidades(cliente, qids: list[str], props: str = "labels|claims") -> dict[str, dict]:
    out: dict[str, dict] = {}
    qids = list(dict.fromkeys(q for q in qids if q))
    for i in range(0, len(qids), 50):
        d = _get(cliente, action="wbgetentities", ids="|".join(qids[i:i + 50]), props=props, languages="es|en")
        out.update({k: v for k, v in (d.get("entities") or {}).items() if "missing" not in v})
    return out


def buscar(cliente, texto: str, limite: int = 7) -> list[str]:
    """Búsqueda de texto completo en Wikidata (CirrusSearch) → ids de elementos."""
    d = _get(cliente, action="query", list="search", srsearch=texto, srlimit=limite, srprop="")
    return [x["title"] for x in (d.get("query") or {}).get("search", [])]


def por_tmdb(cliente, tmdb_id: int | str) -> str | None:
    ids = buscar(cliente, f"haswbstatement:P4947={tmdb_id}", 1)
    return ids[0] if ids else None


def buscar_nuevos(cliente, texto: str, limite: int = 7) -> list[str]:
    """Como buscar(), pero los elementos creados más recientemente primero: los estrenos del año
    salen ahí aunque por relevancia queden por debajo de homónimas antiguas («Hermanas»)."""
    d = _get(cliente, action="query", list="search", srsearch=texto, srlimit=limite, srprop="",
             srsort="create_timestamp_desc")
    return [x["title"] for x in (d.get("query") or {}).get("search", [])]


def candidatos(cliente, titulo: str) -> list[str]:
    filtro = "|".join(f"P31={c}" for c in CLASES_PELI)
    q = f"{titulo} haswbstatement:{filtro}"
    return list(dict.fromkeys(buscar(cliente, q) + buscar_nuevos(cliente, q)))


def _sin_coletilla(t: str) -> str:
    """«La invitación (película de 2026)» → «La invitación»."""
    return re.sub(r"\s*\((?:pel[ií]cula|film|pel·l[ií]cula)[^)]*\)\s*$", "", t or "", flags=re.I)


def elegir_wd(titulo_original: str, consulta: str, ents: dict[str, dict], hoy: date,
              anio_titulo: int | None, directores: dict[str, list[str]] | None = None) -> str | None:
    """El mejor candidato con elegir() de tmdb.py, descartando homónimos antiguos (ver docstring).
    `directores` = {qid: [nombres]} cuando ya sabemos quién la dirige (ficha vieja de TMDB): si el
    candidato tiene director en Wikidata y no coincide, se descarta («Los que se quedan» de 2026 no es
    la de Alexander Payne)."""
    from .tmdb import _norm, elegir
    reestreno = consulta.strip().lower() != (titulo_original or "").strip().lower()
    esperados = {_norm(d) for d in (directores or {}).get("_", [])}
    res = []
    for qid, ent in ents.items():
        if not es_pelicula(ent):
            continue
        suyos = {_norm(d) for d in (directores or {}).get(qid, [])}
        if esperados and suyos and not (esperados & suyos):
            continue
        f = estreno(ent) or ""
        if anio_titulo and f[:4] and abs(int(f[:4]) - anio_titulo) > 1:
            continue
        if not (reestreno or anio_titulo) and f[:4] and int(f[:4]) < hoy.year - ANIOS_MAX:
            continue
        labels = ent.get("labels") or {}
        titulos = [_sin_coletilla((labels.get(lg) or {}).get("value", "")) for lg in ("es", "en")]
        titulos += [v.get("text", "") for v in _claims(ent, "P1476") if isinstance(v, dict)]
        titulos = [t for t in titulos if t]
        for t in titulos or [""]:  # elegir() mira title y original_title: un candidato por cada título
            res.append({"id": qid, "title": t, "original_title": "", "release_date": f})
    mejor = elegir(consulta, res, hoy)
    return mejor["id"] if mejor else None


def completar(cache: dict, peliculas: list[dict], cliente, hoy: date | None = None) -> dict:
    """Rellena `cache` (el de tmdb.json) con fichas de Wikidata. Las fichas de TMDB que no se
    puedan pasar a Wikidata se quitan: con FICHAS=wikidata no se publica nada de TMDB."""
    from datetime import timedelta

    from .tmdb import anio, consulta
    hoy = hoy or date.today()
    nuevos = fallos = 0
    pend: dict[str, str] = {}  # slug → qid
    for p in peliculas:
        c = cache.get(p["id"]) or {}
        q = consulta(p["titulo"])
        forzado = FORZADOS.get(p["id"])
        if c.get("fuente") == "wikidata":
            if forzado and c.get("id") != forzado:
                pass
            elif c.get("id") or (c.get("no", "") > (hoy - timedelta(days=3)).isoformat() and c.get("q") == q):
                continue
        try:
            qid = forzado
            if not qid and isinstance(c.get("id"), int):  # ficha antigua de TMDB: su id lleva a Wikidata
                qid = por_tmdb(cliente, c["id"])
            if not qid:
                ids = candidatos(cliente, q)
                if ids:
                    ents = entidades(cliente, ids)
                    dirs = None
                    if c.get("director") and c.get("fuente") != "wikidata":  # lo sabemos por TMDB: a comprobar
                        refs = [d for e in ents.values() for d in _ids(e, "P57")]
                        noms = entidades(cliente, refs, "labels") if refs else {}
                        dirs = {"_": c["director"], **{k: [_etiqueta(noms.get(d)) or "" for d in _ids(e, "P57")]
                                                       for k, e in ents.items()}}
                    qid = elegir_wd(p["titulo"], q, ents, hoy, anio(p["titulo"]), dirs)
            if qid:
                pend[p["id"]] = qid
            else:
                cache[p["id"]] = {"no": hoy.isoformat(), "q": q, "fuente": "wikidata"}
        except Exception as e:  # Wikidata caído: lo que no se pueda, al siguiente run
            fallos += 1
            log.warning("Wikidata %s: %s", p["titulo"], e)
            if fallos > 10:
                break
    if pend:
        try:
            ents = entidades(cliente, list(pend.values()))
            refs = [x for e in ents.values() for prop in ("P136", "P57", "P161")
                    for x in (_ids(e, prop)[:6] if prop == "P161" else _ids(e, prop))]
            nombres = entidades(cliente, refs, "labels")
            for slug, qid in pend.items():
                if qid in ents:
                    cache[slug] = ficha(qid, ents[qid], nombres)
                    nuevos += 1
        except Exception as e:
            fallos += 1
            log.warning("Wikidata (detalles): %s", e)
    # Nada de TMDB publicado con FICHAS=wikidata: fichas viejas sin pasar → fuera
    for slug, c in list(cache.items()):
        if isinstance(c, dict) and c.get("fuente") != "wikidata" and slug not in pend:
            if isinstance(c.get("id"), int) or "no" in c:
                cache[slug] = {"no": hoy.isoformat(), "q": c.get("q", ""), "fuente": "wikidata"}
    return {"wd_nuevos": nuevos, "wd_fallos": fallos}


# --------------------------------------------------------------------------- prueba en seco
def probar(data_dir, cliente=None) -> str:
    """Empareja la cartelera actual con Wikidata SIN escribir nada y devuelve una tabla Markdown
    (la usa el workflow manual «Probar Wikidata»), para revisar el plan B antes de activarlo."""
    import copy
    import json
    from pathlib import Path

    data_dir = Path(data_dir)
    idx = json.loads((data_dir / "index.json").read_text("utf-8"))
    viejo = json.loads((data_dir / "tmdb.json").read_text("utf-8"))
    cache = copy.deepcopy(viejo)
    if cliente is None:
        import httpx
        cliente = httpx.Client(timeout=20, headers={"User-Agent": UA, "accept": "application/json"})
    r = completar(cache, idx["peliculas"], cliente)
    filas, con, antes = [], 0, 0
    for p in sorted(idx["peliculas"], key=lambda p: p["titulo"].lower()):
        n, v = cache.get(p["id"]) or {}, viejo.get(p["id"]) or {}
        antes += bool(v.get("id"))
        con += bool(n.get("id"))
        wd = (f'[{n["id"]}]({n["url"]}) {n.get("estreno", "")[:4]}' if n.get("id") else "—")
        filas.append(f'| {p["titulo"]} | {"sí" if v.get("id") else "—"} | {wd} | {", ".join(n.get("generos", []))} | '
                     f'{", ".join(n.get("director", []))} | {n.get("duracion") or ""} |')
    return (f"### Plan B Wikidata: {con} de {len(filas)} películas con ficha (con TMDB: {antes})\n\n"
            f"Fallos de red: {r['wd_fallos']}\n\n"
            "| Película | TMDB | Wikidata | Géneros | Dirección | Min |\n|---|---|---|---|---|---|\n" + "\n".join(filas))


if __name__ == "__main__":
    import sys
    print(probar(sys.argv[1] if len(sys.argv) > 1 else "docs/data"))
