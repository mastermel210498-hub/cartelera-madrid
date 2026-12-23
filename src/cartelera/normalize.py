"""Limpieza de títulos: separar la película de la versión/formato.

Las cadenas meten "VOSE", "3D", "ATMOS", "(digital)"... dentro del título. Aquí lo
extraemos para que "WICKED PARTE II ATMOS VOSE" y "Wicked: Parte II" sean la
misma película (clave `slug`) con distintos atributos de sesión.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import unicodedata


def unidecode(s: str) -> str:
    """Quita tildes/diacríticos (á→a, ñ→n) sin dependencias externas."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")

# (regex, tipo, valor normalizado). El orden importa: lo más largo primero.
_TOKENS: list[tuple[str, str, str]] = [
    (r"\(\s*canciones\s+(?:en\s+)?(?:v\.?o\.?s\.?e\.?|versi[oó]n\s+original|ingl[eé]s)\s*\)",
     "formato", "Canciones en VO"),
    (r"v\.?\s?o\.?\s?s\.?\s?e\.?", "version", "VOSE"),
    (r"versi[oó]n\s+original\s+subtitulada", "version", "VOSE"),
    (r"versi[oó]n\s+original", "version", "VO"),
    (r"v\.?\s?o\.?\s?s\.?", "version", "VOSE"),
    (r"v\.o\.?", "version", "VO"),
    (r"vo", "version", "VO"),
    (r"castellano|espa[nñ]ol|doblada", "version", "Castellano"),
    (r"infinity\s+visi[oó]n", "formato", "Infinity Visión"),
    (r"dolby\s+atmos|atmos", "formato", "ATMOS"),
    (r"imax", "formato", "IMAX"),
    (r"4\s?dx", "formato", "4DX"),
    (r"screen\s?x", "formato", "ScreenX"),
    (r"3\s?d", "formato", "3D"),
    (r"2\s?d", "formato", None),  # ruido: se quita sin guardar
    (r"isens|i-sens", "formato", "iSens"),
    (r"laser(\s?ultra)?|l[aá]ser", "formato", "Láser"),
    (r"cinity", "formato", "CINITY"),
    (r"urban", "formato", "Urban"),
    (r"xl", "formato", "XL"),
    (r"sesi[oó]n\s+relajada", "formato", "Relajada"),
    (r"digital", "formato", None),
    (r"preestreno", "formato", "Preestreno"),
    (r"venta\s+anticipada|anticipada", "formato", None),
]

_TOKEN_RES = [
    (re.compile(rf"(?<![\w])(?:\(|\[)?\s*(?:{pat})\s*(?:\)|\])?(?![\w])", re.I), kind, val)
    for pat, kind, val in _TOKENS
]


@dataclass
class TituloLimpio:
    titulo: str
    slug: str
    version: str | None = None
    formatos: list[str] = field(default_factory=list)
    eventos: list[str] = field(default_factory=list)


# Sesiones especiales: se sacan del título para que "Sesión Teta: Wild Horse Nine" sea la
# misma película que "Wild Horse Nine", con la etiqueta del evento en la sesión.
_EVENTOS: list[tuple[re.Pattern, str | None]] = [
    (re.compile(r"^sesi[oó]n\s+teta\s*[:\-–]?\s*", re.I), "Sesión TETA (con bebés)"),
    (re.compile(r"^(?:sesi[oó]n\s+)?(?:con\s+)?beb[eé]s\s*[:\-–]\s*", re.I), "Con bebés"),
    (re.compile(r"\s*[-–+]\s*crochet\s*&\s*cine\s*$", re.I), "Crochet & Cine"),
    (re.compile(r"\s*(?:\+|[-–(]\s*)\s*(?:proyecci[oó]n\s+)?(?:con\s+)?coloquio[^)\]]*\)?\s*$", re.I),
     "Coloquio"),
    (re.compile(r"\s*(?:\+|[-–(]\s*)\s*encuentro\s+con[^)\]]*\)?\s*$", re.I), "Encuentro"),
    (re.compile(r"\s*(?:\+|[-–(]\s*)\s*presentaci[oó]n[^)\]]*\)?\s*$", re.I), "Presentación"),
    (re.compile(r"\s*(?:\+|[-–(]\s*)\s*q\s?&\s?a\)?\s*$", re.I), "Coloquio"),
]
# Etiquetas que NO tocan el título (el título ya lo dice), sólo marcan la sesión
_ETIQUETAS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bballet\b|royal ballet|bolshoi", re.I), "Ballet"),
    (re.compile(r"\b(?:[oó]pera\b|zarzuela|rigoletto|traviata|tosca|carmen \(|chenier|\(roh\))", re.I),
     "Ópera y zarzuela"),
    (re.compile(r"\b(?:festival|cutrecon|rompemadrid|abono)\b", re.I), "Festival"),
    (re.compile(r"\bcortometrajes?\b", re.I), "Cortometrajes"),
    (re.compile(r"\b(?:concierto|live (?:from|in)|world tour|in cinemas)\b", re.I), "Concierto"),
    (re.compile(r"\btaller\b", re.I), "Taller"),
    (re.compile(r"^cortos\b|\bsesi[oó]n de cortos\b", re.I), "Cortometrajes"),
    (re.compile(r"^domingos? de cl[aá]sicos\b|^cl[aá]sicos?\s*[:\-–]|\bcine cl[aá]sico\s*[:\-–]", re.I), "Clásicos"),
    (re.compile(r"^ciclo\b|^[^:]{3,30}\ben pantalla\s*:", re.I), "Ciclo"),
]
# Sesiones especiales en CUALQUIER texto propio de la sesión (título crudo, etiquetas de la cadena,
# notas de taquilla). Nunca en la sinopsis: una película sobre un taller no es un taller.
_ESPECIALES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bsesi[oó]n\s+teta\b", re.I), "Sesión TETA (con bebés)"),
    (re.compile(r"\bcon\s+beb[eé]s\b|\bsesi[oó]n\s+(?:para\s+)?beb[eé]s\b", re.I), "Con bebés"),
    (re.compile(r"\bcoloquio\b|\bcinef[oó]rum\b|\bq\s?&\s?a\b|\bmesa\s+redonda\b|\bdebat(?:e|azo)\b", re.I), "Coloquio"),
    (re.compile(r"\bcharla\b|\bconferencia\b|\bmaster\s?class\b|\bclase\s+magistral\b", re.I), "Charla"),
    (re.compile(r"\bpresentaci[oó]n\b|\bpresentad[ao]\s+por\b|\bpresenta(?:n)?\s*[:«\"]|\bcon\s+la\s+presencia\s+de\b",
                re.I), "Presentación"),
    (re.compile(r"\bencuentro\s+con\b", re.I), "Encuentro"),
    (re.compile(r"\btaller(?:es)?\b|\bworkshop\b", re.I), "Taller"),
    (re.compile(r"\bcata\b|\bdegustaci[oó]n\b|\bmaridaje\b", re.I), "Cata / degustación"),
    (re.compile(r"\bpreestreno\b|\bavant[- ]?premi[eè]re\b|\bpremi[eè]re\b", re.I), "Preestreno"),
    (re.compile(r"\bsesi[oó]n\s+relajada\b|\binclusiv[ao]\b|\baudiodescrip|\bsubt[ií]tulos?\s+para\s+sord|\blengua\s+de\s+signos\b",
                re.I), "Sesión accesible"),
    (re.compile(r"\bmarat[oó]n\b", re.I), "Maratón"),
    (re.compile(r"\bconcierto\b|\bm[uú]sica\s+en\s+directo\b|\bsing[- ]?along\b|\bkaraoke\b", re.I), "Concierto"),
    (re.compile(r"\bses\.?\s?esp\.?|\bsesi[oó]n\s+especial\b|\bpase\s+especial\b|\bevento\s+especial\b", re.I),
     "Sesión especial"),
]


def eventos_desde_texto(*textos: str | None) -> list[str]:
    """Etiquetas de sesión especial encontradas en los textos dados (sin tocar el título)."""
    t = " ".join(x for x in textos if x)
    out: list[str] = []
    for rx, etiqueta in _ESPECIALES:
        if rx.search(t) and etiqueta not in out:
            out.append(etiqueta)
    if "Sesión TETA (con bebés)" in out and "Con bebés" in out:
        out.remove("Con bebés")
    return out


_CICLO = re.compile(r"\s*\[([^\]]{3,40})\]\s*$")
_CICLOS_IGNORAR = {"renoir", "princesa", "verdi"}


def slugify(text: str) -> str:
    t = unidecode(text or "").lower()
    t = re.sub(r"[^a-z0-9]+", "-", t)
    return t.strip("-")


def _bonito(t: str) -> str:
    """TODO EN MAYÚSCULAS → Tipo frase (las cadenas que gritan, no las que no)."""
    letters = [c for c in t if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        t = t.lower()
        t = t[:1].upper() + t[1:]
        # Mayúscula tras ':' o '.'  ("Dune: parte tres" → "Dune: Parte tres")
        t = re.sub(r"([:.]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), t)
    return t


# Programas fijos de las salas que van delante del título: "F. Espectador: Cartas de estado",
# "Domingo de clásicos: Ladrón de bicicletas". Se quitan del título (la ficha es la de la película)
# y quedan como etiqueta de la sesión.
_PROGRAMAS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^domingos?\s+de\s+cl[aá]sicos\s*:\s*", re.I), "Clásicos"),
    (re.compile(r"^cl[aá]sicos\s+al\s+detalle\s*:\s*", re.I), "Clásicos"),
    (re.compile(r"^(?:f\.\s*espectador|cine\s+para\s+perdedores|palestina\s+en\s+pantalla"
                r"|universo\s+vill?[ae]n[eu]+ve|laca\s+y\s+palomitas)\s*:\s*", re.I), "Ciclo"),
]

# Ruido que algunas webs pegan al título: "ESTRENO ...", "... de Fulano 112 minutos No recomendada..."
_PREFIJOS = re.compile(r"^(?:estreno|preestreno|reestreno)\s+", re.I)
_COLA_FICHA = re.compile(
    r"\s+(?:de\s+[^()]+?\s+)?\d{2,3}\s*(?:min|minutos)\b.*$|\s+(?:no\s+recomendada|apta\s+para|tp)\b.*$",
    re.I,
)


def limpiar_titulo(raw: str) -> TituloLimpio:
    t = " ".join((raw or "").split())
    t = _COLA_FICHA.sub("", t)
    t = _PREFIJOS.sub("", t)
    eventos: list[str] = []
    for rx, etiqueta in _PROGRAMAS:
        m = rx.match(t)
        if m and t[m.end():].strip():
            t = t[m.end():].strip()
            eventos.append(etiqueta)
            break
    m = _CICLO.search(t)  # "El mal padre [PROYECTO VIRIDIANA]" → ciclo
    if m:
        nombre = m.group(1).strip()
        if nombre.lower() not in _CICLOS_IGNORAR:
            eventos.append("Ciclo " + nombre.title())
        t = t[: m.start()].strip()
    for rx, etiqueta in _EVENTOS:
        if rx.search(t):
            t = rx.sub("", t).strip()
            if etiqueta and etiqueta not in eventos:
                eventos.append(etiqueta)
    version: str | None = None
    formatos: list[str] = []

    # Quitar sufijos de cadena tipo "Ideal - Madrid" no aplican aquí; solo título.
    changed = True
    while changed:
        changed = False
        for rx, kind, val in _TOKEN_RES:
            m = rx.search(t)
            # Sólo tokens al final o entre paréntesis: "VO" en mitad del título
            # ("Voy a pasármelo bien") no debe tocarse.
            if not m:
                continue
            tail = t[m.end():].strip(" -–:·|,")
            in_parens = m.group(0).strip().startswith(("(", "["))
            # Prefijo de versión: "VOSE WICKED PARTE II" (pero no "VO" a secas).
            prefijo = m.start() == 0 and kind == "version" and val == "VOSE" and bool(tail)
            if tail and not in_parens and not prefijo and not _solo_tokens(tail):
                continue
            t = (t[: m.start()] + " " + t[m.end():]).strip()
            if kind == "version" and val and not version:
                version = val
            elif kind == "formato" and val and val not in formatos:
                formatos.append(val)
            changed = True

    t = re.sub(r"\(\s*\)|\[\s*\]", "", t)
    t = re.sub(r"\s*[-–:·|,]+\s*$", "", t).strip()
    t = " ".join(t.split())
    for rx, etiqueta in _ETIQUETAS:
        if rx.search(t) and etiqueta not in eventos:
            eventos.append(etiqueta)
    if not t:  # el "título" era sólo un token: mejor dejarlo como venía
        t = " ".join((raw or "").split())
    t = _bonito(t)
    return TituloLimpio(
        titulo=t, slug=slugify(t), version=version, formatos=formatos, eventos=eventos
    )


def _solo_tokens(s: str) -> bool:
    """¿El resto del título son sólo más tokens? ('ATMOS VOSE' → sí)."""
    rest = s
    for rx, _k, _v in _TOKEN_RES:
        rest = rx.sub(" ", rest)
    return not re.sub(r"[\s\-–:·|,()\[\]]+", "", rest)


def version_desde_texto(texto: str) -> str | None:
    """Detecta versión en textos sueltos ('Versión Original Subtitulada', 'English,es')."""
    t = unidecode(texto or "").lower()
    if re.search(r"version original (en )?(castellano|espanol)", t):
        return "Castellano"
    if re.search(r"\bv\.?o\.?s\.?e?\b|subtitulad|original subt", t):
        return "VOSE"
    if re.search(r"version original|\bv\.?o\.?\b", t):
        return "VO"
    if re.search(r"castellano|espanol|doblad", t):
        return "Castellano"
    return None
