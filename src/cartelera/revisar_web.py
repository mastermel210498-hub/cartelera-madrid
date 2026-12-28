"""Revisión visual de la web generada antes de publicarla (la corre Actions antes del despliegue).

    python -m cartelera.revisar_web docs

Sirve docs/ en local y abre las páginas clave con Chromium (Playwright) en móvil (390 px) y en
escritorio (1280 px). Falla (código 1) si alguna página:
- no responde 200 o lanza un error de JavaScript,
- se sale de la pantalla en horizontal (scroll lateral),
- tiene una tabla de datos más ancha que su caja,
- o, en la portada, no pinta ninguna película.
Las peticiones a otros dominios (anuncios, analítica, mapas) se bloquean: solo se mira lo nuestro.
"""

from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from datetime import date
from pathlib import Path

ANCHOS = {"móvil": 390, "escritorio": 1280}
JS_REVISAR = """() => {
  const W = document.documentElement.clientWidth, sw = document.documentElement.scrollWidth;
  const tablas = [...document.querySelectorAll('.datos-semana table')]
    .filter(t => t.scrollWidth > t.parentElement.clientWidth + 2).length;
  return {desborde: sw > W + 1 ? sw - W : 0, tablas, pelis: document.querySelectorAll('.card.peli').length};
}"""


def paginas(docs: Path) -> list[str]:
    """Rutas a revisar: fijas + la película y el cine con más sesiones + la guía más reciente."""
    rutas = ["/", "/estado/", "/vose/", "/cine-barato/", "/especiales/", "/fin-de-semana/", "/navidad/",
             "/ranking/", "/cines/", "/estrenos/"]
    idx = json.loads((docs / "data" / "index.json").read_text("utf-8"))
    cuenta_p: dict[str, int] = {}
    cuenta_c: dict[str, int] = {}
    for f in sorted((docs / "data" / "dias").glob("*.json"))[:2]:
        for s in json.loads(f.read_text("utf-8")):
            cuenta_p[s["p"]] = cuenta_p.get(s["p"], 0) + 1
            cuenta_c[s["c"]] = cuenta_c.get(s["c"], 0) + 1
    if cuenta_p:
        rutas.append(f"/pelicula/{max(cuenta_p, key=cuenta_p.get)}/")
    if cuenta_c:
        rutas.append(f"/cine/{max(cuenta_c, key=cuenta_c.get)}/")
    vose = sorted(docs.glob("pelicula/*/vose/index.html"))
    if vose:
        rutas.append("/" + vose[0].parent.relative_to(docs).as_posix() + "/")
    # el festivo más cercano (la página con tabla de cines, si ya hay horarios)
    from .festivos_paginas import proximos, slugs
    con_pagina = {s for s, _ in slugs()}
    prox = sorted((v[1][0], k) for k, v in proximos(date.today()).items() if k in con_pagina)
    if prox:
        rutas.append(f"/festivos/{prox[0][1]}/")
    guias = sorted(p.name for p in (docs / "guia").glob("20*") if p.is_dir())
    if guias:
        rutas.append(f"/guia/{guias[-1]}/")
    return [r for r in rutas if (docs / r.strip("/") / "index.html").exists() or r == "/"] if idx else rutas


def revisar(docs: Path) -> list[str]:
    from playwright.sync_api import sync_playwright

    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k) -> None:
            pass

    handler = functools.partial(Silencioso, directory=str(docs))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    fallos: list[str] = []
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            for nombre, ancho in ANCHOS.items():
                ctx = nav.new_context(viewport={"width": ancho, "height": 900}, is_mobile=ancho < 768,
                                      has_touch=ancho < 768)
                ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
                for ruta in paginas(docs):
                    pg = ctx.new_page()
                    errores: list[str] = []
                    pg.on("pageerror", lambda e, errores=errores: errores.append(str(e)))
                    resp = pg.goto(base + ruta, wait_until="load", timeout=30_000)
                    pg.wait_for_timeout(1200 if ruta == "/" else 300)
                    r = pg.evaluate(JS_REVISAR)
                    donde = f"{ruta} ({nombre})"
                    if not resp or resp.status != 200:
                        fallos.append(f"{donde}: HTTP {resp.status if resp else '?'}")
                    if errores:
                        fallos.append(f"{donde}: error de JavaScript: {errores[0][:200]}")
                    if r["desborde"]:
                        fallos.append(f"{donde}: se sale {r['desborde']} px por la derecha")
                    if r["tablas"]:
                        fallos.append(f"{donde}: {r['tablas']} tabla(s) más anchas que su caja")
                    if ruta == "/" and not r["pelis"]:
                        fallos.append(f"{donde}: la portada no pinta ninguna película")
                    pg.close()
                ctx.close()
            nav.close()
    finally:
        srv.shutdown()
    return fallos


def main(argv: list[str] | None = None) -> int:
    docs = Path((argv or sys.argv[1:] or ["docs"])[0])
    fallos = revisar(docs)
    for f in fallos:
        print(f"::error::Revisión visual: {f}")
    print(f"Revisión visual: {len(paginas(docs))} páginas × {len(ANCHOS)} anchos, {len(fallos)} fallos")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
