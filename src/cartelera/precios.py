"""Precio de cada sesión.

Dos fuentes, en este orden:
1. Exacto: lo publica la cadena en la propia sesión (Verdi: `offers.price` del JSON-LD;
   Conde Duque: sesiones gratuitas). Va en `Sesion.precio` / `Sesion.gratis`.
2. Tarifa: la cadena publica una tabla con reglas por día, hora y festivo. Las REGLAS están
   escritas a mano aquí abajo (son texto libre en cada web y cambian poco); los IMPORTES se
   vigilan en cada run (`verificar`): si la página de tarifas deja de mostrar alguno, se avisa.

Reglas conservadoras: si una sesión es especial (ópera, coloquio, sesión especial…) y la cadena
no publica precio para ese tipo de sesión, NO se pone precio (puede costar distinto).
Precio = entrada general para un adulto, sin carnés ni socios. Las cadenas que no publican
precio fuera de la compra (Yelmo, Kinépolis…) quedan sin precio (o con aproximado, abajo).

4. Promociones (`PROMOS`): descuentos de cadena que no se pueden poner en cada sesión (sólo
   en taquilla, para socios o colectivos). Se listan en la ficha del cine y en /cine-barato/.

3. Aproximado (`APROX`): cines que no publican precio fuera de la compra. Importe de referencia
   de la entrada general, mirado a mano en una fecha concreta. Se muestra como «≈ X € aprox.»,
   marcado como NO oficial; no cuenta para «Más baratas» ni /cine-barato/ y no lleva rebaja.

En la sesión compacta: "pr" precio en €, "px": 1 si es exacto (lo publica la sesión),
"pa": 1 si es aproximado (no oficial), "r": etiqueta de rebaja ("Día del espectador", "Gratis"…).
"""

from __future__ import annotations

import html
import logging
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .cines import POR_ID
from .festivos import calendario_conocido, es_festivo, es_vispera

log = logging.getLogger("cartelera.precios")

BARATO = 6.0  # € o menos: entra en /cine-barato/ y en el filtro «Más baratas»
L, M, X, J, V, S, D = range(7)


@dataclass
class Pase:
    dia: date            # día de cartelera (un pase de madrugada cuenta como del día anterior)
    minutos: int         # hora de inicio en minutos desde las 00:00
    festivo: bool
    vispera: bool
    primera: bool        # primera sesión de ese cine ese día
    ultima: bool         # última sesión de ese cine ese día
    formatos: list[str]
    eventos: list[str]

    @property
    def wd(self) -> int:
        return self.dia.weekday()


Regla = Callable[[Pase], "tuple[float, str | None] | None"]


def _renoir(p: Pase):
    # Precio web (pillalas.com, que es donde lleva el enlace de compra)
    if p.eventos:
        return None
    if p.festivo or p.wd in (V, S, D):
        return 9.70, None
    if p.wd in (L, X):
        return 5.40, "Día del espectador"
    return 8.40, None


def _golem(p: Pase):
    if p.eventos:
        return None
    if p.festivo or p.wd in (S, D):
        return (6.90, "Última sesión") if p.ultima else (9.50, None)
    if p.wd in (L, X):
        return 5.90, "Día del espectador"
    return (6.90, "Primera sesión") if p.primera else (8.30, None)


def _mk2_paz(p: Pase):
    # Pestaña «Precios» de cinepazmadrid.es (revisada 17-dic-2026): matinales antes de las 15:59 y
    # «Miércoles al cine» (no festivos ni vísperas) a 8 €; el resto, 10,90 €.
    if p.eventos:
        return None
    if p.minutos <= 15 * 60 + 59:
        return 8.00, "Matinal"
    if p.wd == X and not p.festivo and not p.vispera:
        return 8.00, "Miércoles al cine"
    return 10.90, None


def _callao(p: Pase):
    if p.eventos:
        return None
    if "3D" in p.formatos:
        return (7.50, "Miércoles") if p.wd == X and not p.festivo else (9.00, None)
    if p.festivo or p.wd in (V, S, D):
        return 8.00, None
    if p.wd == X:
        return 4.50, "Miércoles"
    return 7.50, None


def _zoco(p: Pase):
    if p.eventos:  # ópera, directores, infantiles… tienen tarifa propia que no podemos distinguir bien
        return None
    if p.festivo or p.wd in (V, S, D):
        return 9.00, None
    if p.wd == X:
        return 5.50, "Día del espectador"
    return 8.00, None


def _conde_duque(p: Pase):
    if p.eventos:
        return None
    laborable = p.wd <= V and not p.festivo
    if p.wd == X and laborable and not p.vispera:
        return 5.90, "Miércoles"
    if laborable and p.primera and p.minutos <= 17 * 60 + 30:
        return 7.90, "Primera sesión"
    return 10.80, None


_NO_EVENTO_GENERAL = re.compile(r"[óo]pera|ballet|piano|concierto|directo", re.I)


def _embajadores(p: Pase):
    """Embajadores y Embajadores Río (PDF «Tarifas Embajadores Madrid 2026»).

    L y X 5,90 · M y J 7,50 · V/S/D 9,50, con 7,50 en matinales (antes de 14 h), primeras sesiones de
    tarde (hasta 16:30) y últimas del domingo (desde 21:30) · festivos 9,50 · eventos 7,50 entre semana / 9,50 finde. Ópera (14 € directo,
    9 € diferido) y piano (12 €) no se distinguen bien → sin precio.
    """
    finde = p.festivo or p.wd in (V, S, D)
    if p.eventos:
        if any(_NO_EVENTO_GENERAL.search(x) for x in p.eventos):
            return None
        return (9.50, None) if finde else (7.50, None)
    if p.festivo and p.wd not in (V, S, D):
        return 9.50, None
    if p.wd in (V, S, D):
        if p.minutos < 14 * 60:
            return 7.50, "Matinal"
        if p.minutos <= 16 * 60 + 30:  # «primeras sesiones (16h)»: los primeros pases de tarde, en plural
            return 7.50, "Primera sesión"
        if p.wd == D and p.minutos >= 21 * 60 + 30:  # «últimas sesiones domingos (22h)»
            return 7.50, "Última sesión"
        return 9.50, None
    if p.wd in (L, X):
        return 5.90, "Lunes y miércoles"
    return 7.50, None


def _ocine(laborable: float, miercoles: float, finde: float, matinal: float) -> Regla:
    """Ocine: misma tabla en los 4 cines, distintos importes.

    «Viernes, vísperas y festivos» (sábado = víspera de domingo); «Matinales» = pases de mañana
    (en los datos todos empiezan antes de las 13:00 y los de tarde desde las 15:00: corte a las 14:00).
    El precio de miércoles NO vale para películas que se estrenan ese miércoles: no lo sabemos
    distinguir, así que se avisa en la etiqueta.
    """
    def regla(p: Pase):
        if p.eventos:
            return None
        alto = p.festivo or p.vispera or p.wd in (V, S, D)
        opciones = [(finde, None) if alto else (laborable, None)]
        if p.wd == X and not alto:
            opciones.append((miercoles, "Miércoles (salvo estrenos)"))
        if p.minutos < 14 * 60:
            opciones.append((matinal, "Matinal"))
        return min(opciones, key=lambda o: o[0])
    return regla


@dataclass
class Tarifa:
    regla: Regla
    cines: set[str]
    url: str              # página donde la cadena publica la tabla
    importes: set[float]  # importes que deben seguir apareciendo en esa página
    verificado: str       # fecha de la última revisión a mano de las reglas
    vigilar: bool = True  # False: la página es una SPA sin los importes en el HTML; se revisa a mano


TARIFAS: dict[str, Tarifa] = {
    "Renoir": Tarifa(_renoir, {"cines-princesa", "renoir-retiro", "renoir-plaza-de-espana"},
                     "https://www.cinesrenoir.com/precios/madrid/", {8.40, 9.70, 5.40}, "2026-12-07"),
    "Golem": Tarifa(_golem, {"golem-madrid"},
                    "https://www.golem.es/golem/golem-madrid", {8.30, 9.50, 5.90, 6.90}, "2026-12-07"),
    "MK2": Tarifa(_mk2_paz, {"mk2-cine-paz"},  # Palacio de Hielo no publica tabla
                  "https://www.cinepazmadrid.es/es/cartelera", {10.90, 8.00}, "2026-12-17"),
    "Callao": Tarifa(_callao, {"cines-callao"},
                     "https://cinescallao.es/", {8.00, 7.50, 4.50, 9.00}, "2026-12-07"),
    "Zoco": Tarifa(_zoco, {"zoco-majadahonda"},
                   "https://cineszocomajadahonda.org/precios-horarios/", {8.00, 5.50, 9.00}, "2026-12-17"),
    "Conde Duque": Tarifa(_conde_duque, {"conde-duque-morasol"},
                          "https://www.condeduquemorasol.com/index?pag=promociones",
                          {10.80, 5.90, 7.90}, "2026-12-07"),
    "Embajadores": Tarifa(_embajadores, {"embajadores", "embajadores-rio"},
                          "https://cinesembajadores.es/tarifas/",  # enlaza a un PDF (pdffiller) → a mano
                          {5.90, 7.50, 9.50}, "2026-12-07", vigilar=False),
    # Ocine: «Precios y promociones» de cada cine (SPA, los importes no están en el HTML → a mano).
    "Ocine X-Madrid": Tarifa(_ocine(9.40, 7.20, 10.40, 7.90), {"ocine-urban-xmadrid"},
                             "https://ocineurbanxmadrid.es/precios-y-promociones",
                             {9.40, 7.20, 10.40, 7.90}, "2026-12-07", vigilar=False),
    "Ocine Caleido": Tarifa(_ocine(11.70, 9.20, 12.70, 8.70), {"ocine-urban-caleido"},
                            "https://ocineurbancaleido.es/precios-y-promociones",
                            {11.70, 9.20, 12.70, 8.70}, "2026-12-07", vigilar=False),
    "Ocine Quadernillos": Tarifa(_ocine(8.90, 5.50, 9.30, 6.50), {"ocine-quadernillos"},
                                 "https://ocinequadernillos.es/precios-y-promociones",
                                 {8.90, 5.50, 9.30, 6.50}, "2026-12-07", vigilar=False),
    "Ocine Plaza Éboli": Tarifa(_ocine(7.90, 5.50, 8.80, 6.50), {"ocine-plaza-eboli"},
                                "https://ocineplazaeboli.es/precios-y-promociones",
                                {7.90, 5.50, 8.80, 6.50}, "2026-12-07", vigilar=False),
}
_POR_CINE: dict[str, Tarifa] = {cid: t for t in TARIFAS.values() for cid in t.cines}


@dataclass
class Aprox:
    precio: float
    fuente: str      # de dónde sale el importe
    consultado: str  # fecha en que se miró


# Por id de cine. Sólo importes que alguien ha visto de verdad; si no, mejor sin precio.
APROX: dict[str, Aprox] = {
    "mk2-palacio-de-hielo": Aprox(10.90, "tarifa general de MK2 Cine Paz (mismo grupo)", "2026-12-07"),
    "cine-estudio-cba": Aprox(5.50, "entrada general publicada en la web del Cine Estudio", "2026-12-07"),
    # Cines de sólo enlace (sin sesiones en la web): el aproximado sale en su ficha y en su tarjeta.
    "odeon-alcala-norte": Aprox(7.50, "tarifa web vista en la compra (martes 15-dic, 20:30)", "2026-12-07"),
    "kinepolis-ciudad-de-la-imagen": Aprox(12.20, "entrada Normal vista en la compra (festivo 8-dic)",
                                           "2026-12-07"),
    "capitol-gran-via": Aprox(8.70, "WEB NORMAL 2D vista en la compra (festivo 8-dic, incl. 0,45 € de gestión)",
                              "2026-12-07"),
    # Yelmo: entrada Adulto 12,40 € vista por MEL en la compra (7-dic). Fuera las salas Luxury/Premium
    # (Palafox Luxury, Luxury Lesìx, Premium Parque Corredor), que suelen ser más caras.
    **{cid: Aprox(12.40, "entrada Adulto vista en la compra de Yelmo", "2026-12-07") for cid in (
        "yelmo-ideal", "yelmo-la-vaguada", "yelmo-plaza-norte-2", "yelmo-plenilunio",
        "yelmo-rivas-h2o", "yelmo-islazul", "yelmo-tresaguas", "yelmo-planetocio")},
}


def _dia_cartelera(t: datetime) -> date:
    return (t - timedelta(days=1)).date() if t.hour < 6 else t.date()


def _minutos(t: datetime) -> int:
    m = t.hour * 60 + t.minute
    return m + 1440 if t.hour < 6 else m


def aplicar(compactas: list[dict]) -> None:
    """Rellena "pr"/"r" de las sesiones que no traen precio exacto y tienen tarifa publicada."""
    por_cine_dia: dict[tuple[str, date], list[int]] = defaultdict(list)
    for c in compactas:
        if c["c"] in _POR_CINE:
            t = datetime.fromisoformat(c["t"])
            por_cine_dia[(c["c"], _dia_cartelera(t))].append(_minutos(t))
    for c in compactas:
        if "pr" in c:
            if c.get("pa"):
                continue
            if c["pr"] <= BARATO and "r" not in c:
                c["r"] = "Gratis" if c["pr"] == 0 else "Precio reducido"
            continue
        tarifa = _POR_CINE.get(c["c"])
        if not tarifa:
            ap = APROX.get(c["c"])
            if ap and not c.get("e"):
                c["pr"], c["pa"] = ap.precio, 1
            continue
        t = datetime.fromisoformat(c["t"])
        d = _dia_cartelera(t)
        if not calendario_conocido(d):
            continue
        capital = (POR_ID[c["c"]].localidad or "").startswith("Madrid")
        mins = por_cine_dia[(c["c"], d)]
        m = _minutos(t)
        res = tarifa.regla(Pase(dia=d, minutos=m, festivo=es_festivo(d, capital), vispera=es_vispera(d, capital),
                                primera=m == min(mins), ultima=m == max(mins),
                                formatos=c.get("f", []), eventos=c.get("e", [])))
        if res:
            c["pr"] = res[0]
            if res[1]:
                c["r"] = res[1]


_NUM = re.compile(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*€")


def importes_en(texto: str) -> set[float]:
    texto = html.unescape(texto)  # Golem escribe el euro como &#8364;
    return {float(n.replace(",", ".")) for n in _NUM.findall(texto)}


async def verificar(fetch) -> dict[str, dict]:
    """Comprueba que cada página de tarifas sigue mostrando los importes de las reglas.

    Si falta alguno, la cadena ha cambiado precios: hay que revisar la regla a mano. Avisa en el
    log (el resumen del run de Actions convierte los WARNING en anotaciones).
    """
    out: dict[str, dict] = {}
    for cadena, tarifa in TARIFAS.items():
        if not tarifa.vigilar:
            out[cadena] = {"ok": None, "manual": True, "verificado": tarifa.verificado}
            continue
        try:
            texto = re.sub(r"<[^>]+>", " ", await fetch.get_text(tarifa.url))
        except Exception as e:  # la web caída no es un cambio de tarifas
            out[cadena] = {"ok": None, "error": repr(e)[:200]}
            continue
        vistos = importes_en(texto)
        if not vistos:  # ni un solo precio: página de bloqueo/captcha (Zoco y MK2 desde Actions), no un cambio
            out[cadena] = {"ok": None, "error": "la página llegó sin ningún precio (¿bloqueo?)",
                           "verificado": tarifa.verificado}
            log.info("Tarifas %s: la página llegó sin ningún precio, no se puede comprobar (%s)", cadena, tarifa.url)
            continue
        faltan = sorted(tarifa.importes - vistos)
        out[cadena] = {"ok": not faltan, "faltan": faltan, "verificado": tarifa.verificado}
        if faltan:
            log.warning("Tarifas %s: la web ya no muestra %s € (%s). Revisa la regla en precios.py",
                        cadena, ", ".join(f"{x:.2f}" for x in faltan), tarifa.url)
    return out


@dataclass
class Promo:
    texto: str        # qué es y cuánto cuesta
    condiciones: str  # quién / cuándo / dónde
    url: str
    para: str         # "todos" (cualquiera), "socios" (registro/club) o "colectivo" (+65, estudiantes…)


_SENIOR = "Programa Cine Sénior del Ministerio de Cultura, hasta jul-2027 o fin de la subvención"
# Por cadena (o por id de cine, para lo que sólo vale en un cine). Revisado a mano: 2026-12-07.
# Cine Sénior: sólo donde la web del propio cine lo anuncia (revisado 2026-12-09).
PROMOS: dict[str, list[Promo]] = {
    "Renoir": [
        Promo("Martes a 2 € para mayores de 65", _SENIOR + ". Con acreditación",
              "https://www.cinesrenoir.com/precios/madrid/", "colectivo"),
        Promo("Mayores de 65: primera sesión del viernes a 7 €", "Con acreditación; no festivos",
              "https://www.cinesrenoir.com/precios/madrid/", "colectivo"),
    ],
    "Golem": [
        Promo("Martes a 2 € para mayores de 65", _SENIOR,
              "https://www.golem.es/golem/ofertas/golem-madrid", "colectivo"),
        Promo("Mayores de 65: 7 €", "Resto de días", "https://www.golem.es/golem/golem-madrid", "colectivo"),
    ],
    "mk2-cine-paz": [
        Promo("Martes a 2 € para mayores de 65", "Con DNI (programa Cine Sénior)",
              "https://www.cinepazmadrid.es/es/promos", "colectivo"),
    ],
    "Odeon": [
        Promo("Odeon Days: miércoles a 5,50 €", "Sólo en taquilla. No festivos ni películas que se estrenan ese "
              "miércoles; no acumulable; 3D y suplementos aparte", "https://odeonmulticines.com/promotions", "todos"),
        Promo("Mayores de 65: 4 €", "De lunes a jueves", "https://odeonmulticines.com/promotions", "colectivo"),
    ],
    "Yelmo": [
        Promo("Miércoles movieyelmo: 6,90 €", "Hay que ser cliente movieyelmo (registro gratuito)",
              "https://cineyelmo.com/es", "socios"),
        Promo("Martes a 2 € para mayores de 65", _SENIOR, "https://cineyelmo.com/es", "colectivo"),
    ],
    "Cinesa": [
        Promo("Martes a 2 € para mayores de 65", _SENIOR, "https://www.cinesa.es/promociones/", "colectivo"),
        Promo("Lunes universitarios: 6 €", "Con carné universitario", "https://www.cinesa.es/promociones/",
              "colectivo"),
        Promo("1 € menos por entrada comprando online", "Web y app (ya incluido en el precio que mostramos)",
              "https://www.cinesa.es/promociones/", "todos"),
        Promo("Día del socio myCINESA: lunes, martes y jueves con descuento", "Socios myCINESA (registro "
              "gratuito); hasta el 10-dic-2026", "https://www.cinesa.es/promociones/", "socios"),
    ],
    "Kinépolis": [
        Promo("Martes a 2 € para mayores de 65", _SENIOR + ". No en IMAX, 4DX ni ScreenX",
              "https://kinepolis.es/content/martes-2eu-con-cine-senior/", "colectivo"),
    ],
    "mk2-palacio-de-hielo": [
        Promo("Martes a 2 € para mayores de 65", "Con DNI. No en preestrenos, coloquios ni 3D",
              "https://www.mk2palaciodehielo.es/es/promos", "colectivo"),
    ],
    "Embajadores": [
        Promo("Martes y jueves: 6,50 € con descuento", "Mayores de 65, menores de 12, carné joven, discapacidad "
              "o «vuelta al cine» (si has ido en los últimos 10 días: enseña la entrada anterior)",
              "https://cinesembajadores.es/tarifas/", "colectivo"),
        Promo("Mayores de 65: martes a 4 €", "Con DNI", "https://cinesembajadores.es/tarifas/", "colectivo"),
        Promo("Socios Embajadores: 6 € martes y jueves, 7,50 € fin de semana y festivos",
              "Acumulan puntos", "https://cinesembajadores.es/hazte-socio/", "socios"),
    ],
    "Ocine": [
        Promo("Tarjeta Fidelity: hasta 2 € menos por entrada", "Registro gratuito; importe según el cine",
              "https://ocineurbanxmadrid.es/fidelity/ventajas-fidelity", "socios"),
    ],
    "ocine-quadernillos": [
        Promo("Lunes a 3,90 €", "Selección de películas y horarios que el cine publica cada semana "
              "(los marcamos en la cartelera)", "https://ocinequadernillos.es/lunes-a-3-90", "todos"),
        Promo("Fidelity: todos los días 6,50 €", "Registro gratuito",
              "https://ocinequadernillos.es/precios-y-promociones", "socios"),
    ],
}


def promos_de(cine_id: str, cadena: str) -> list[Promo]:
    return PROMOS.get(cadena, []) + PROMOS.get(cine_id, [])
