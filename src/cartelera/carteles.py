"""Carteles propios: un SVG por película, generado con los datos de la ficha (cartel tipográfico).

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


# ---------- cartel tipográfico (desde el 23-dic-2026) ----------
# Inspirado en los carteles de imprenta de los cines (y de toros) de Madrid: el título en mayúsculas
# a toda anchura, cada línea escalada hasta llenar la caja, en dos tintas sobre papel de color según
# el género, con filetes y la ficha en pequeño. Las letras son trazos (Anton, OFL, en fuentes/):
# el SVG no depende de ninguna fuente instalada y se ve igual en todas partes.

# género → (papel, tinta 1, tinta 2)
IMPRENTA = {
    "terror": ("#141012", "#e23a3a", "#efe6d8"),
    "suspense": ("#1d2a36", "#f2c14e", "#e9edf2"),
    "misterio": ("#231b3d", "#c9b6ff", "#f3eefc"),
    "crimen": ("#f1e8d2", "#151515", "#b3261e"),
    "acción": ("#f05a28", "#141414", "#fff3e0"),
    "bélica": ("#4a4d36", "#f1e3b8", "#1d1e15"),
    "western": ("#e9c27a", "#5a2410", "#1f140b"),
    "aventura": ("#0f5a52", "#ffd75e", "#f4f1e6"),
    "ciencia ficción": ("#0d1640", "#63e6ff", "#f3f6ff"),
    "fantasía": ("#4b1f6b", "#ffcff1", "#ffe9a8"),
    "animación": ("#ffcf3f", "#1f3fbf", "#e8392c"),
    "familia": ("#8fd6c9", "#16336b", "#e8392c"),
    "comedia": ("#ffd84a", "#d7261e", "#1d2d6b"),
    "romance": ("#f6d5d8", "#9c1636", "#2b1a20"),
    "música": ("#1c0f35", "#ffd166", "#ff6fae"),
    "documental": ("#e6e2d6", "#1e2b3a", "#b3261e"),
    "historia": ("#ead9b0", "#5b1a12", "#2b2116"),
    "drama": ("#efe7d6", "#7d1d24", "#1b1b1b"),
}
IMPRENTA_NEUTRO = ("#efe7d6", "#1b1b1b", "#b3261e")
_FUENTE = Path(__file__).with_name("fuentes") / "Anton-Regular.ttf"
_ANTON = None
CAJA_X, CAJA_W = 30, 340          # ancho útil del título
CAJA_Y0, CAJA_Y1 = 112, 468       # alto disponible para el título
CAP_MAX = 150                     # altura máxima de una línea (palabras cortas no se disparan)


def _anton():
    global _ANTON
    if _ANTON is None:
        from fontTools.ttLib import TTFont
        f = TTFont(str(_FUENTE))
        cmap = f.getBestCmap()
        gs = f.getGlyphSet()
        hmtx = f["hmtx"]
        cap = f["OS/2"].sCapHeight or 1434
        _ANTON = (cmap, gs, hmtx, cap, f["head"].unitsPerEm)
    return _ANTON


def _ancho(texto: str) -> int:
    cmap, gs, hmtx, cap, upm = _anton()
    return sum(hmtx[cmap.get(ord(ch), cmap.get(ord("?")))][0] for ch in texto)


def _trazo(texto: str, x: float, base_y: float, escala: float, tracking: float = 0) -> str:
    """Texto → un solo <path d> (y hacia abajo). escala = px por unidad de la fuente."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    cmap, gs, hmtx, cap, upm = _anton()
    pen = SVGPathPen(gs, ntos=lambda v: (f"{v:.1f}".rstrip("0").rstrip(".") or "0"))
    cx = 0.0
    for ch in texto:
        g = cmap.get(ord(ch), cmap.get(ord("?")))
        tp = TransformPen(pen, (escala, 0, 0, -escala, x + cx * escala, base_y))
        gs[g].draw(tp)
        cx += hmtx[g][0] + tracking
    return pen.getCommands()


def _cortes(palabras: list[str], k: int) -> list[list[str]]:
    """Todas las formas de partir las palabras en k líneas (en orden). Pocas palabras: va rápido."""
    if k == 1:
        return [[" ".join(palabras)]]
    out = []
    for i in range(1, len(palabras) - k + 2):
        for resto in _cortes(palabras[i:], k - 1):
            out.append([" ".join(palabras[:i])] + resto)
    return out


# Palabras que no deben quedarse solas en una línea ni cerrarla («EL» enorme, «SCROOGE Y LOS / …»)
_VACIAS = {"el", "la", "los", "las", "lo", "un", "una", "unos", "unas", "de", "del", "y", "e", "o", "a", "al",
           "en", "con", "por", "para", "su", "sus", "the", "of", "and", "an", "in", "on", "to", "le", "les",
           "et", "di", "da", "il"}


def _vacia(palabra: str) -> bool:
    return palabra.strip(":,.¡!¿?").lower() in _VACIAS


def _cabe(texto: str) -> bool:
    """¿Se puede escribir con Anton? (nombres en otros alfabetos: mejor no ponerlos que «??»)."""
    cmap = _anton()[0]
    return all(ord(ch) in cmap or ch == " " for ch in texto)


def _maqueta(titulo: str, ancho: float = CAJA_W, alto_caja: float = CAJA_Y1 - CAJA_Y0,
             cap_max: float = CAP_MAX, max_lineas: int = 6) -> list[tuple[str, float]]:
    """Elige cómo partir el título: líneas (texto, escala) que llenan el ancho y caben en el alto."""
    cmap, gs, hmtx, cap, upm = _anton()
    palabras = titulo.upper().split()[:14] or ["?"]
    mejor = None
    for k in range(1, min(len(palabras), max_lineas) + 1):
        for lineas in _cortes(palabras, k)[:400]:
            esc = [min(ancho / max(_ancho(ln), 1), cap_max / cap) for ln in lineas]
            alto = sum(e * cap for e in esc) + 12 * (k - 1)
            if alto > alto_caja:
                continue
            if k > 1 and any(all(_vacia(w) for w in ln.split()) for ln in lineas):
                continue  # una línea solo con «EL», «LA», «Y»…
            menor = min(e * cap for e in esc)
            # Que ninguna línea quede diminuta, y algo de contraste de tamaños (es la gracia del estilo)
            nota = menor * 1.0 + (max(esc) - min(esc)) * cap * 0.15 - k * 4
            nota -= 25 * sum(1 for ln in lineas[:-1] if _vacia(ln.split()[-1]))  # línea que acaba en «DE», «Y»…
            nota += 18 * sum(1 for ln in lineas[:-1] if ln.endswith(":"))  # «LA OVEJA SHAUN: / MISIÓN CALABAZA»
            if mejor is None or nota > mejor[0]:
                mejor = (nota, list(zip(lineas, esc)))
        if mejor and k >= 4:
            break
    if mejor is None:  # título larguísimo: una sola línea, lo que quepa
        e = ancho / max(_ancho(" ".join(palabras)), 1)
        return [(" ".join(palabras), e)]
    return mejor[1]


def svg(titulo: str, t: dict | None = None, clave: str | None = None) -> str:
    t = t or {}
    papel, tinta1, tinta2 = next((IMPRENTA[g.lower()] for g in (t.get("generos") or []) if g.lower() in IMPRENTA),
                                 IMPRENTA_NEUTRO)
    r = _rnd(clave or titulo)
    cmap, gs, hmtx, cap, upm = _anton()
    lineas = _maqueta(titulo.strip())
    alto = sum(e * cap for _, e in lineas) + 12 * (len(lineas) - 1)
    y = CAJA_Y0 + (CAJA_Y1 - CAJA_Y0 - alto) / 2
    empieza = r.randint(0, 1)
    tit = []
    for i, (ln, e) in enumerate(lineas):
        w = _ancho(ln) * e
        x = CAJA_X + (CAJA_W - w) / 2
        y += cap * e
        color = tinta1 if (i + empieza) % 2 == 0 else tinta2
        tit.append(f'<path fill="{color}" d="{_trazo(ln, x, y, e)}"/>')
        y += 12

    def linea_peq(texto: str, yb: float, px: float, color: str) -> str:
        texto = texto.upper()
        e = px / cap
        w = _ancho(texto) * e + 40 * e * max(len(texto) - 1, 0)
        if w > CAJA_W:
            e *= CAJA_W / w
            w = CAJA_W
        return f'<path fill="{color}" d="{_trazo(texto, 200 - w / 2, yb, e, tracking=40)}"/>'

    dirs = [d for d in (t.get("director") or []) if _cabe(d)]
    arriba = f"Un film de {' y '.join(dirs[:2])}" if dirs else "En los cines de Madrid"
    anio = (t.get("estreno") or "")[:4]
    gens = [g for g in (t.get("generos") or [])[:2] if _cabe(g)]
    abajo = " · ".join(x for x in [" y ".join(gens), anio if anio.isdigit() else "",
                                   f"{t['duracion']} min" if t.get("duracion") else ""] if x)
    adorno = r.choice(["doble", "puntos", "estrellas"])

    def filete(yf: float) -> str:
        if adorno == "doble":
            return (f'<rect x="{CAJA_X}" y="{yf}" width="{CAJA_W}" height="5" fill="{tinta2}"/>'
                    f'<rect x="{CAJA_X}" y="{yf + 9}" width="{CAJA_W}" height="1.5" fill="{tinta2}"/>')
        if adorno == "puntos":
            return "".join(f'<circle cx="{CAJA_X + 4 + i * 12.4:.1f}" cy="{yf + 4}" r="2.6" fill="{tinta2}"/>' for i in range(28))
        return (f'<rect x="{CAJA_X}" y="{yf + 3}" width="140" height="2" fill="{tinta2}"/>'
                f'<rect x="{CAJA_X + 200}" y="{yf + 3}" width="140" height="2" fill="{tinta2}"/>'
                f'<path fill="{tinta1}" d="M200 {yf - 6}l3.5 7 7.5 1-5.5 5 1.5 7.5-7-3.8-7 3.8 1.5-7.5-5.5-5 7.5-1z"/>')

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
            f'aria-label="Cartel de {_x(titulo)}">\n'
            f'<rect width="{W}" height="{H}" fill="{papel}"/>'
            f'<rect x="12" y="12" width="{W - 24}" height="{H - 24}" fill="none" stroke="{tinta2}" stroke-width="2"/>'
            f'{linea_peq(arriba, 70, 20, tinta2)}{filete(86)}'
            + "".join(tit) +
            f'{filete(496)}{linea_peq(abajo, 540, 17, tinta2)}'
            f'{linea_peq("carteleramadrid.es", 572, 11, tinta1)}'
            "\n</svg>\n")


def _estilo_imprenta(t: dict) -> tuple[str, str, str]:
    return next((IMPRENTA[g.lower()] for g in (t.get("generos") or []) if g.lower() in IMPRENTA), IMPRENTA_NEUTRO)


def png_compartir(titulo: str, t: dict | None = None, clave: str | None = None,
                  arriba: str | None = None, abajo: str = "carteleramadrid.es") -> bytes:
    """Imagen 1200×630 para compartir (og:image) con la misma composición que el cartel, en apaisado.
    Se dibuja con Pillow (redes sociales y WhatsApp no aceptan SVG)."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont
    t = t or {}
    Wc, Hc, M = 1200, 630, 70
    papel, tinta1, tinta2 = _estilo_imprenta(t)
    cmap, gs, hmtx, cap, upm = _anton()
    img = Image.new("RGB", (Wc, Hc), papel)
    d = ImageDraw.Draw(img)
    d.rectangle([22, 22, Wc - 23, Hc - 23], outline=tinta2, width=4)
    fuentes: dict[int, ImageFont.FreeTypeFont] = {}

    def letra(px: float) -> ImageFont.FreeTypeFont:
        k = max(8, round(px))
        if k not in fuentes:
            fuentes[k] = ImageFont.truetype(str(_FUENTE), k)
        return fuentes[k]

    def centrada(texto: str, y_base: float, cap_px: float, color: str, ancho_max: float = Wc - 2 * M) -> None:
        texto = texto.upper()
        e = cap_px / cap
        if _ancho(texto) * e > ancho_max:
            e = ancho_max / _ancho(texto)
        f = letra(e * upm)
        w = d.textlength(texto, font=f)
        d.text(((Wc - w) / 2, y_base), texto, font=f, fill=color, anchor="ls")

    def filete(y: int) -> None:
        d.rectangle([M, y, Wc - M, y + 6], fill=tinta2)
        d.rectangle([M, y + 12, Wc - M, y + 14], fill=tinta2)

    dirs = [x for x in (t.get("director") or []) if _cabe(x)]
    arriba = arriba or (f"Un film de {' y '.join(dirs[:2])}" if dirs else "En los cines de Madrid")
    centrada(arriba, 92, 30, tinta2)
    filete(112)
    lineas = _maqueta(titulo.strip(), ancho=Wc - 2 * M, alto_caja=330, cap_max=190, max_lineas=4)
    alto = sum(e * cap for _, e in lineas) + 16 * (len(lineas) - 1)
    y = 140 + (330 - alto) / 2
    r = _rnd(clave or titulo)
    empieza = r.randint(0, 1)
    for i, (ln, e) in enumerate(lineas):
        f = letra(e * upm)
        y += cap * e
        w = d.textlength(ln, font=f)
        d.text(((Wc - w) / 2, y), ln, font=f, fill=tinta1 if (i + empieza) % 2 == 0 else tinta2, anchor="ls")
        y += 16
    filete(492)
    centrada(abajo, 575, 34, tinta1)
    buf = BytesIO()
    img.save(buf, "PNG", optimize=False)
    return buf.getvalue()


def escribir_compartir(docs: Path, pid: str, titulo: str, t: dict | None, abajo: str) -> str:
    """docs/compartir/<pid>.png (solo se reescribe si cambia). Devuelve la ruta relativa."""
    f = docs / "compartir" / f"{pid}.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    datos = png_compartir(titulo, t, pid, abajo=abajo)
    if not f.exists() or f.read_bytes() != datos:
        f.write_bytes(datos)
    return f"compartir/{pid}.png"


def iconos_marca(docs: Path) -> None:
    """favicon.svg / favicon.ico / apple-touch-icon.png / og.png con la identidad (Anton + doble filete).
    Son ficheros fuente (están en git): se rehacen con `python -m cartelera.carteles docs`."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont
    fondo, tinta, papel = "#0b1120", "#f5b942", "#efe7d6"
    cmap, gs, hmtx, cap, upm = _anton()
    e = 34 / cap
    w = _ancho("CM") * e
    svg_ = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="{fondo}"/>'
            f'<path fill="{papel}" d="{_trazo("CM", 32 - w / 2, 42, e)}"/>'
            f'<rect x="10" y="48" width="44" height="3.5" fill="{tinta}"/><rect x="10" y="54" width="44" height="1.5" fill="{tinta}"/></svg>\n')
    (docs / "favicon.svg").write_text(svg_, "utf-8")

    def png(lado: int) -> Image.Image:
        k = lado / 64
        im = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, lado - 1, lado - 1], radius=round(12 * k), fill=fondo)
        f = ImageFont.truetype(str(_FUENTE), max(6, round(e * upm * k)))
        d.text((lado / 2 - d.textlength("CM", font=f) / 2, 42 * k), "CM", font=f, fill=papel, anchor="ls")
        d.rectangle([10 * k, 48 * k, 54 * k, 51.5 * k], fill=tinta)
        d.rectangle([10 * k, 54 * k, 54 * k, 55.5 * k], fill=tinta)
        return im

    png(180).save(docs / "apple-touch-icon.png")
    buf = BytesIO()
    png(256).save(buf, "ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    (docs / "favicon.ico").write_bytes(buf.getvalue())
    (docs / "og.png").write_bytes(png_compartir(
        "Cartelera Madrid", {}, "sitio", arriba="Horarios de todos los cines",
        abajo="Por película, por cine, en VOSE y cerca de ti · carteleramadrid.es"))


def escribir_fuente(docs: Path) -> Path:
    """docs/fuentes/anton.woff: Anton recortada a latín (logotipo y títulos de la web), servida desde
    el propio dominio (sin Google Fonts: nada de terceros). Solo se reescribe si cambia."""
    from io import BytesIO

    from fontTools import subset
    out = docs / "fuentes" / "anton.woff"
    out.parent.mkdir(parents=True, exist_ok=True)
    opciones = subset.Options()
    opciones.flavor = "woff"
    opciones.layout_features = ["kern", "liga"]
    f = subset.load_font(str(_FUENTE), opciones)
    sub = subset.Subsetter(opciones)
    sub.populate(unicodes=list(range(0x20, 0x7F)) + list(range(0xA0, 0x180)) + [0x2013, 0x2014, 0x2018, 0x2019,
                                                                                  0x201C, 0x201D, 0x2026, 0x20AC])
    sub.subset(f)
    buf = BytesIO()
    f.save(buf)
    datos = buf.getvalue()
    if not out.exists() or out.read_bytes() != datos:
        out.write_bytes(datos)
    return out


def generar(docs: Path, pelis: dict[str, str], tmdb: dict) -> int:
    """pelis: id → título. Escribe docs/cartel/<id>.svg (y borra los de películas que ya no están)."""
    escribir_fuente(docs)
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


if __name__ == "__main__":
    import sys
    iconos_marca(Path(sys.argv[1] if len(sys.argv) > 1 else "docs"))
