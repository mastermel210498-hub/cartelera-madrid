"""Unificar películas duplicadas (mismo id de TMDB con slugs distintos).

Cada cadena escribe el título a su manera ("Dune: Parte dos" / "Dune Parte 2", "Wildwood" /
"Wildwood (El bosque salvaje)"), y cada variante acababa con su propia ficha. Google lo ve como
páginas casi iguales (contenido de poco valor). Aquí:

- `detectar()` agrupa por id de TMDB y elige un slug canónico por grupo.
- El mapa alias → canónico se guarda en docs/data/alias.json (se conserva 60 días, como el
  histórico, para que las URL viejas sigan redirigiendo).
- `aplicar()` reescribe las películas y las sesiones con el slug canónico. Se usa en cada
  escritura de datos (Actions y runs locales) y después de TMDB.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path


def cargar(data_dir: Path) -> dict[str, dict]:
    f = data_dir / "alias.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else {}


def guardar(data_dir: Path, alias: dict[str, dict], hoy: date | None = None) -> None:
    hoy = hoy or date.today()
    limite = (hoy - timedelta(days=60)).isoformat()
    alias = {k: v for k, v in alias.items() if v.get("visto", hoy.isoformat()) >= limite}
    (data_dir / "alias.json").write_text(json.dumps(alias, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")


def resolver(pid: str, alias: dict[str, dict]) -> str:
    """Sigue la cadena de alias (a → b → c) sin bucles."""
    vistos = set()
    while pid in alias and pid not in vistos:
        vistos.add(pid)
        pid = alias[pid]["a"]
    return pid


_COLA = re.compile(r"-(re|reestreno|re-estreno|reposicion|vose|vo|\d{1,2}-aniversario|(19|20)\d\d)$")


def detectar(tmdb: dict, sesiones_por_peli: Counter, historico: dict, alias: dict[str, dict],
             hoy: date | None = None) -> dict[str, dict]:
    """Recalcula el mapa: los slugs que comparten id de TMDB apuntan a uno canónico.

    Canónico, por orden: slug sin colas de cartelera ("-re", "-reestreno", "-20-aniversario",
    "-2026"…), el publicado antes (primera vez en el histórico), el de más sesiones y el más corto.
    Se recalcula entero en cada run (es determinista), así una mala elección se corrige sola;
    los alias de películas que ya no salen se conservan para que su URL siga redirigiendo."""
    hoy_s = (hoy or date.today()).isoformat()
    grupos: dict[int, list[str]] = defaultdict(list)
    for pid, t in tmdb.items():
        if t.get("id"):
            grupos[t["id"]].append(pid)
    nuevo: dict[str, dict] = {}
    for pids in grupos.values():
        if len(pids) < 2:
            continue

        def clave(p: str):
            return (bool(_COLA.search(p)), historico.get(p, {}).get("primera", "9999"),
                    -sesiones_por_peli.get(p, 0), len(p), p)

        canon = min(pids, key=clave)
        for p in pids:
            if p != canon:
                nuevo[p] = {"a": canon, "visto": alias.get(p, {}).get("visto", hoy_s)}
    # Respaldo para variantes sin ficha de TMDB: "oro-sin-ley-el-peso-de-la-libertad" o
    # "vengadores-doomsday-infinity-vision" → la película con ficha cuyo slug es su prefijo más largo.
    # El prefijo ha de tener 2+ palabras para no pegar títulos cortos ("up", "her") a otros.
    con_id = sorted((p for p, t in tmdb.items() if t.get("id")), key=len, reverse=True)
    for pid, t in tmdb.items():
        if t.get("id") or pid in nuevo:
            continue
        base = next((c for c in con_id if "-" in c and pid.startswith(c + "-")), None)
        # …y al revés, con el ciclo o el evento delante: "f-espectador-cartas-de-estado",
        # "cine-para-perdedores-club-kid", "domingo-de-clasicos-que-bello-es-vivir" → la película.
        # Aquí se pide algo más al sufijo (2+ palabras y 8+ letras) para no pegar "otra-la-casa".
        base = base or next((c for c in con_id if "-" in c and len(c) >= 8 and pid.endswith("-" + c)), None)
        if base:
            nuevo[pid] = {"a": resolver(base, nuevo), "visto": alias.get(pid, {}).get("visto", hoy_s)}
    for p, v in alias.items():  # alias viejos sin ficha de TMDB ya: se quedan (redirección)
        if p not in nuevo and not any(p in g for g in grupos.values() if len(g) > 1):
            nuevo[p] = v
    for p, v in nuevo.items():
        if sesiones_por_peli.get(p):
            v["visto"] = hoy_s
    # sin bucles: ningún canónico puede ser alias de otro
    return {p: v for p, v in nuevo.items() if resolver(p, nuevo) != p}


_COLA_TIT = re.compile(r"\(\s*re\s*\)|re-?estreno|aniversario|\bvose\b|\((19|20)\d\d\)\s*$", re.I)


def mejor_titulo(ts: list[str]) -> str:
    """De las variantes de una película fusionada: sin colas de cartelera, con mayúsculas bien
    puestas y, a igualdad, la más completa ("The Holiday (Vacaciones)" mejor que "The holiday")."""
    limpias = [t for t in ts if not _COLA_TIT.search(t)]
    if not limpias:  # todas con cola: se la quitamos
        limpias = [re.sub(r"\s*[-–]?\s*\(?\s*(re|re-?estreno|\d{1,2}\s*aniversario|vose)\s*\)?\s*$", "", t,
                          flags=re.I).strip() or t for t in ts]
    return max(limpias, key=lambda t: (sum(w[:1].isupper() for w in t.split()), len(t), t))


def aplicar(peliculas: list[dict], sesiones: list[dict], alias: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Reescribe `p` de las sesiones y fusiona las fichas de película con el slug canónico.
    Quita sesiones repetidas que la fusión deja duplicadas (mismo cine, hora, película y sala)."""
    if not alias:
        return peliculas, sesiones
    por_id: dict[str, dict] = {}
    titulos: dict[str, list[str]] = defaultdict(list)
    fusionadas: set[str] = set()
    for p in peliculas:
        cid = resolver(p["id"], alias)
        if cid not in por_id:
            por_id[cid] = {**p, "id": cid}
        else:
            base = por_id[cid]
            for k in ("poster", "duracion", "generos"):
                if p.get(k) and not base.get(k):
                    base[k] = p[k]
        titulos[cid].append(p["titulo"])
        if p["id"] != cid:
            fusionadas.add(cid)
    for cid, ts in titulos.items():
        if cid in fusionadas or len(set(ts)) > 1:
            por_id[cid]["titulo"] = mejor_titulo(ts)
    vistas, out = set(), []
    for s in sesiones:
        s = {**s, "p": resolver(s["p"], alias)}
        k = (s["p"], s["c"], s["t"], s.get("sala"), s.get("v"))
        if k in vistas:
            continue
        vistas.add(k)
        out.append(s)
    return sorted(por_id.values(), key=lambda p: p["titulo"].lower()), out


def aplicar_en_disco(data_dir: Path, alias: dict[str, dict]) -> int:
    """Aplica el mapa a docs/data/index.json y a docs/data/dias/*.json. Devuelve cuántas sesiones cambian."""
    idx_f = data_dir / "index.json"
    idx = json.loads(idx_f.read_text("utf-8"))
    cambios = 0
    pelis = idx["peliculas"]
    for f in sorted((data_dir / "dias").glob("*.json")):
        ses = json.loads(f.read_text("utf-8"))
        cambios += sum(1 for s in ses if s["p"] in alias)
        _, nuevas = aplicar([], ses, alias)
        nuevas.sort(key=lambda s: (s["t"], s["c"], s["p"]))
        f.write_text(json.dumps(nuevas, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    idx["peliculas"], _ = aplicar(pelis, [], alias)
    idx_f.write_text(json.dumps(idx, ensure_ascii=False, indent=1), "utf-8")
    return cambios
