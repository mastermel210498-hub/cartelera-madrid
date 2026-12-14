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


def detectar(tmdb: dict, sesiones_por_peli: Counter, historico: dict, alias: dict[str, dict],
             hoy: date | None = None) -> dict[str, dict]:
    """Añade a `alias` los slugs que comparten id de TMDB con otro. Canónico: el que ya estaba
    publicado antes (primera vez en el histórico), luego el de más sesiones, luego el más corto."""
    hoy_s = (hoy or date.today()).isoformat()
    grupos: dict[int, list[str]] = defaultdict(list)
    for pid, t in tmdb.items():
        if t.get("id") and pid not in alias:
            grupos[t["id"]].append(pid)
    for pids in grupos.values():
        if len(pids) < 2:
            continue

        def clave(p: str):
            return (historico.get(p, {}).get("primera", "9999"), -sesiones_por_peli.get(p, 0), len(p), p)

        canon = min(pids, key=clave)
        for p in pids:
            if p != canon:
                alias[p] = {"a": canon, "visto": hoy_s}
    for p, v in alias.items():  # refrescar los que siguen apareciendo
        if sesiones_por_peli.get(p):
            v["visto"] = hoy_s
    return alias


def aplicar(peliculas: list[dict], sesiones: list[dict], alias: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Reescribe `p` de las sesiones y fusiona las fichas de película con el slug canónico.
    Quita sesiones repetidas que la fusión deja duplicadas (mismo cine, hora, película y sala)."""
    if not alias:
        return peliculas, sesiones
    por_id: dict[str, dict] = {}
    for p in peliculas:
        cid = resolver(p["id"], alias)
        if cid not in por_id:
            por_id[cid] = {**p, "id": cid}
        else:
            base = por_id[cid]
            for k in ("poster", "duracion", "generos"):
                if p.get(k) and not base.get(k):
                    base[k] = p[k]
        if p["id"] == cid:  # el título de la ficha canónica manda
            por_id[cid]["titulo"] = p["titulo"]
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
