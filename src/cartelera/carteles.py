"""Carteles propios: un SVG por película, generado con los datos de la ficha.

Los carteles de TMDB y de las cadenas son de las distribuidoras, y AdSense rechazó el sitio
(14-dic-2026) por «material protegido por derechos de autor». Estos carteles se dibujan aquí:
fondo y motivo según el género, título, año, dirección y duración. Son deterministas (mismo
dato → mismo SVG), así que no ensucian el repo en cada run.

Más adelante, si una distribuidora da acceso a su material de prensa, su cartel oficial puede
ir en docs/cartel/<id>.oficial.* y tendrá preferencia (no implementado todavía).
"""

from __future__ import annotations

import hashlib
import html
import random
from pathlib import Path

W, H = 400, 600
FUENTE = "'Helvetica Neue',Helvetica,Arial,sans-serif"

# género (TMDB, es-ES) → (color de fondo arriba, abajo, acento, motivo)
PALETA = {
    "terror": ("#1a0b0e", "#3d0d12", "#e0303f", "luna"),
    "suspense": ("#0e1620", "#1f2f3d", "#e8b04a", "rayas"),
    "misterio": ("#141024", "#2c2350", "#b9a3ff", "bandas"),
    "crimen": ("#121212", "#2b2b2b", "#f2c230", "rayas"),
    "acción": ("#1b0f08", "#5a2310", "#ff7a2f", "rayas"),
    "bélica": ("#1a1c14", "#3d4129", "#c8b47a", "rayas"),
    "western": ("#2a1608", "#7a3e12", "#f0c27a", "sol"),
    "aventura": ("#0d2a2a", "#1f5b4f", "#f5d36b", "estrellas"),
    "ciencia ficción": ("#060b1f", "#16245a", "#5ee0ff", "estrellas"),
    "fantasía": ("#170b2a", "#4a1f6b", "#ffc6f2", "estrellas"),
    "animación": ("#ffcf4a", "#ff7a59", "#1d2a6b", "burbujas"),
    "familia": ("#7fd3c7", "#3c8dbc", "#fff4c2", "burbujas"),
    "comedia": ("#ffd34d", "#ff9a3c", "#2b1d4f", "burbujas"),
    "romance": ("#5a1030", "#c2416b", "#ffd3e0", "burbujas"),
    "música": ("#1a0d33", "#7b2cbf", "#ffd166", "ondas"),
    "documental": ("#e9e4d8", "#c9c0aa", "#1e2b3a", "bandas"),
    "historia": ("#2b2116", "#6b5434", "#efd9a7", "bandas"),
    "drama": ("#1c2433", "#3d4f6b", "#f2e6d0", "bandas"),
}
NEUTRO = ("#24314d", "#3b4f7a", "#ffd166", "bandas")


def _x(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def _rnd(clave: str) -> random.Random:
    return random.Random(int(hashlib.sha1(clave.encode("utf-8")).hexdigest()[:12], 16))


def estilo(generos: list[str]) -> tuple[str, str, str, str]:
    for g in generos or []:
        if g.lower() in PALETA:
            return PALETA[g.lower()]
    return NEUTRO


def _claro(hexcol: str) -> bool:
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 150


def _motivo(tipo: str, acento: str, r: random.Random) -> str:
    out = []
    if tipo == "rayas":
        ang = r.choice([-30, -20, 20, 30])
        for i in range(-6, 14):
            x = i * 46 + r.randint(-8, 8)
            w = r.choice([4, 10, 18])
            out.append(f'<rect x="{x}" y="-200" width="{w}" height="1000" fill="{acento}" opacity="{r.choice([.08, .12, .18])}" '
                       f'transform="rotate({ang} 200 300)"/>')
    elif tipo == "burbujas":
        for _ in range(14):
            cx, cy, rad = r.randint(0, W), r.randint(0, 360), r.randint(14, 90)
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="{acento}" opacity="{r.choice([.08, .12, .2])}"/>')
    elif tipo == "estrellas":
        for _ in range(70):
            cx, cy = r.randint(0, W), r.randint(0, 380)
            out.append(f'<circle cx="{cx}" cy="{cy}" r="{r.choice([.8, 1.2, 1.8, 2.6])}" fill="{acento}" opacity="{r.choice([.4, .7, 1])}"/>')
        cx, cy = r.randint(80, 320), r.randint(90, 220)
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r.randint(40, 70)}" fill="none" stroke="{acento}" stroke-width="2" opacity=".5"/>')
        out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{r.randint(100, 140)}" ry="{r.randint(14, 24)}" fill="none" '
                   f'stroke="{acento}" stroke-width="1.5" opacity=".35" transform="rotate({r.randint(-25, 25)} {cx} {cy})"/>')
    elif tipo == "luna":
        cx, cy = r.randint(120, 280), r.randint(110, 190)
        out.append(f'<circle cx="{cx}" cy="{cy}" r="88" fill="{acento}" opacity=".85"/>')
        out.append(f'<circle cx="{cx + r.choice([-34, 34])}" cy="{cy - 18}" r="80" fill="#1a0b0e"/>')
        for _ in range(9):
            x = r.randint(0, W)
            out.append(f'<rect x="{x}" y="{r.randint(300, 380)}" width="{r.randint(3, 8)}" height="{r.randint(60, 160)}" fill="#000" opacity=".5"/>')
    elif tipo == "sol":
        cx, cy = 200, r.randint(250, 300)
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r.randint(90, 120)}" fill="{acento}" opacity=".75"/>')
        for i in range(5):
            out.append(f'<rect x="0" y="{cy + 20 + i * 14}" width="{W}" height="6" fill="#2a1608" opacity=".55"/>')
    elif tipo == "ondas":
        for i in range(9):
            y0 = 60 + i * 36
            a = r.randint(14, 40)
            out.append(f'<path d="M0 {y0} C 100 {y0 - a}, 300 {y0 + a}, 400 {y0}" fill="none" stroke="{acento}" '
                       f'stroke-width="{r.choice([1.5, 3, 5])}" opacity="{r.choice([.2, .35, .5])}"/>')
    else:  # bandas
        y = r.randint(30, 80)
        while y < 380:
            h = r.randint(6, 48)
            out.append(f'<rect x="0" y="{y}" width="{W}" height="{h}" fill="{acento}" opacity="{r.choice([.06, .1, .16])}"/>')
            y += h + r.randint(10, 40)
        out.append(f'<rect x="{r.randint(30, 250)}" y="{r.randint(60, 200)}" width="120" height="120" fill="none" '
                   f'stroke="{acento}" stroke-width="2" opacity=".35"/>')
    return "".join(out)


def _lineas(titulo: str) -> tuple[list[str], int]:
    """Parte el título en líneas y elige el tamaño de letra para que quepa (ancho útil 340)."""
    palabras = titulo.split()
    for size in (64, 56, 48, 42, 36, 31, 27, 23, 20):
        porlinea = max(4, int(340 / (size * 0.56)))
        lineas, actual = [], ""
        for p in palabras:
            if len(p) > porlinea:
                break
            if not actual:
                actual = p
            elif len(actual) + 1 + len(p) <= porlinea:
                actual += " " + p
            else:
                lineas.append(actual)
                actual = p
        else:
            lineas.append(actual)
            if len(lineas) * size * 1.08 <= 230:
                return lineas, size
    # palabras larguísimas: cortar a lo bruto
    size = 20
    porlinea = int(340 / (size * 0.56))
    return [titulo[i:i + porlinea] for i in range(0, len(titulo), porlinea)][:8], size


def svg(titulo: str, t: dict | None = None, clave: str | None = None) -> str:
    t = t or {}
    arriba, abajo, acento, tipo = estilo(t.get("generos", []))
    r = _rnd(clave or titulo)
    texto = "#1a1a1a" if _claro(abajo) else "#ffffff"
    suave = "#333333" if _claro(abajo) else "#e6e6e6"
    lineas, size = _lineas(titulo.strip())
    alto = size * 1.08
    y0 = 560 - 92 - alto * (len(lineas) - 1)
    tit = "".join(f'<text x="30" y="{y0 + i * alto:.0f}" font-size="{size}" font-weight="800" '
                  f'fill="{texto}" letter-spacing="-0.5">{_x(l)}</text>' for i, l in enumerate(lineas))
    anio = (t.get("estreno") or "")[:4]
    gens = " · ".join(g.upper() for g in (t.get("generos") or [])[:2])
    sub = " · ".join(x for x in [anio if anio.isdigit() else "", gens] if x)
    dirs = t.get("director") or []
    linea_dir = f"Dirección: {', '.join(dirs[:2])}" if dirs else ""
    dur = f"{t['duracion']} min" if t.get("duracion") else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Cartel de {_x(titulo)}">
<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{arriba}"/><stop offset="1" stop-color="{abajo}"/></linearGradient>
<linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{abajo}" stop-opacity="0"/><stop offset=".55" stop-color="{abajo}" stop-opacity=".9"/><stop offset="1" stop-color="{abajo}"/></linearGradient>
<clipPath id="c"><rect width="{W}" height="{H}"/></clipPath></defs>
<g clip-path="url(#c)" font-family="{FUENTE}">
<rect width="{W}" height="{H}" fill="url(#g)"/>
{_motivo(tipo, acento, r)}
<rect y="300" width="{W}" height="300" fill="url(#s)"/>
<text x="30" y="44" font-size="13" font-weight="700" letter-spacing="3" fill="{suave}" opacity=".85">CARTELERA MADRID</text>
<rect x="30" y="{y0 - size - 14:.0f}" width="44" height="5" fill="{acento}"/>
{tit}
<text x="30" y="{y0 + alto * (len(lineas) - 1) + 34:.0f}" font-size="15" font-weight="700" letter-spacing="1.5" fill="{suave}">{_x(sub)}</text>
<text x="30" y="{y0 + alto * (len(lineas) - 1) + 58:.0f}" font-size="15" fill="{suave}">{_x(linea_dir)}</text>
<text x="370" y="580" font-size="13" text-anchor="end" fill="{suave}" opacity=".8">{_x(dur)}</text>
</g></svg>
"""


def generar(docs: Path, pelis: dict[str, str], tmdb: dict) -> int:
    """pelis: id → título. Escribe docs/cartel/<id>.svg (y borra los de películas que ya no están)."""
    out = docs / "cartel"
    out.mkdir(exist_ok=True)
    vivos = set()
    for pid, titulo in pelis.items():
        f = out / f"{pid}.svg"
        contenido = svg(titulo, tmdb.get(pid) or {}, pid)
        vivos.add(f.name)
        if not f.exists() or f.read_text("utf-8") != contenido:
            f.write_text(contenido, "utf-8")
    for f in out.glob("*.svg"):
        if f.name not in vivos:
            f.unlink()
    return len(vivos)
