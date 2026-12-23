"""CLI.

  cartelera                       # todas las cadenas, 7 días → docs/data
  cartelera -c odeon,mk2 -d 3     # sólo algunas cadenas / días
  cartelera --debug-html debug/   # guarda el HTML descargado (para arreglar selectores)
  cartelera --check               # falla (exit 1) si alguna cadena devuelve 0 sesiones
  cartelera -c yelmo --solo-datos # PC local: sólo docs/data (sin TMDB ni páginas)
  cartelera --git-pull            # git pull justo antes de escribir (no pisar otro run)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .chains import EN_ACTIONS, TODAS
from .pipeline import ejecutar, escribir

# `sitio` (plantillas Jinja2, Pillow, fontTools) se importa solo al generar páginas: los runs con
# --solo-datos (XOBAC) no lo necesitan y así no fallan si a su entorno le falta alguna dependencia.


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cartelera", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-c", "--cadenas", default=",".join(EN_ACTIONS),
                    help=f"lista separada por comas (por defecto: {','.join(EN_ACTIONS)})")
    ap.add_argument("-d", "--dias", type=int, default=7)
    ap.add_argument("-o", "--out", type=Path, default=Path("docs/data"))
    ap.add_argument("--debug-html", type=Path, default=None)
    ap.add_argument("--check", action="store_true",
                    help="exit 1 si alguna cadena falla (para que Actions avise)")
    ap.add_argument("--solo-datos", action="store_true",
                    help="sólo escribe los JSON de datos: sin TMDB ni páginas estáticas "
                         "(las páginas las genera Actions, que tiene ADSENSE_CLIENT y demás)")
    ap.add_argument("--git-pull", action="store_true",
                    help="git pull --rebase justo antes de escribir, para partir de lo último "
                         "publicado (Actions y el PC local escriben los mismos JSON)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S",
    )
    for ruidoso in ("httpx", "httpcore"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)

    cadenas = [c.strip().lower() for c in args.cadenas.split(",") if c.strip()]
    desconocidas = [c for c in cadenas if c not in TODAS]
    if desconocidas:
        ap.error(f"cadenas desconocidas: {desconocidas}")

    res = asyncio.run(ejecutar(cadenas, dias=args.dias, debug_dir=args.debug_html))
    if args.git_pull:
        _git_pull()
    previo = args.out / "index.json"
    tarifas_previas = (json.loads(previo.read_text("utf-8")).get("tarifas") if previo.exists() else None)
    index = escribir(res, args.out)
    if args.solo_datos and tarifas_previas and "tarifas" not in index:  # run local: conservar la última vigilancia
        index["tarifas"] = tarifas_previas
        (args.out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), "utf-8")
    if args.out.name == "data" and not args.solo_datos:  # Actions: ¿siguen las webs con los importes de las reglas?
        index["tarifas"] = asyncio.run(_verificar_tarifas())
        (args.out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), "utf-8")
    if args.out.name == "data" and not args.solo_datos:  # docs/data → TMDB + páginas de docs/
        from .tmdb import enriquecer

        print("tmdb:", enriquecer(args.out))
        from .sitio import generar
        print("páginas:", generar(args.out.parent))

    print(json.dumps(index["estado"], ensure_ascii=False, indent=1))
    total = sum(e["sesiones"] for e in index["estado"].values())
    print(f"\n{total} sesiones · {len(index['peliculas'])} películas · "
          f"{len(index['cines'])} cines · días {index['dias'][:1]}…{index['dias'][-1:]}")

    # --check solo falla (y GitHub manda el correo) si alguna cadena lleva caída más de
    # HORAS_AVISO: un 403 suelto o un timeout se arreglan solos en el siguiente run (y mientras
    # se reutilizan las sesiones previas). Cuenta también las que solo corren en local (Yelmo,
    # Cinesa): su estado llega aquí arrastrado del último run de XOBAC.
    if args.check:
        largas = caidas_largas(index["estado"])
        for cad, horas in largas:
            print(f"::error::{cad} lleva {horas:.0f} h sin datos nuevos (se muestran sesiones guardadas)")
        if largas:
            return 1
    return 0


HORAS_AVISO = 20


def caidas_largas(estado: dict, ahora: datetime | None = None, horas: float = HORAS_AVISO) -> list[tuple[str, float]]:
    """Cadenas que llevan más de `horas` fallando (según `fallo_desde`)."""
    from .timeutil import MADRID
    ahora = ahora or datetime.now(MADRID).replace(tzinfo=None)
    out = []
    for cad, e in estado.items():
        desde = e.get("fallo_desde")
        if e.get("ok") or not desde:
            continue
        h = (ahora - datetime.fromisoformat(desde)).total_seconds() / 3600
        if h >= horas:
            out.append((cad, h))
    return out


async def _verificar_tarifas() -> dict:
    from .fetch import Fetcher
    from .precios import verificar

    async with Fetcher() as fetch:
        return await verificar(fetch)


def _git_pull() -> None:
    """Trae lo último de main antes de escribir.

    `escribir` conserva los datos de las cadenas que no se ejecutan en esta pasada leyéndolos
    del disco. Si otro run (Actions o el PC local) ha publicado mientras se scrapeaba, sin este
    pull se reescribirían sus datos con la versión vieja.
    """
    log = logging.getLogger("cartelera")
    r = subprocess.run(["git", "pull", "--rebase", "--autostash"], capture_output=True, text=True)
    if r.returncode:
        log.warning("git pull falló (%s); escribo con los datos que hay", r.stderr.strip()[-300:])
    else:
        log.info("git pull: %s", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "ok")


if __name__ == "__main__":
    sys.exit(main())
