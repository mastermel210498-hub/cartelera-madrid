"""Conde Duque Morasol, Zoco Majadahonda, Filmoteca (Doré) y el detector de eventos especiales."""

from datetime import date, datetime

from cartelera.chains import condeduque, filmoteca, zoco
from cartelera.models import Cine
from cartelera.normalize import eventos_desde_texto

HOY = date(2026, 12, 6)


def _cine(i: str) -> Cine:
    return Cine(id=i, nombre=i, cadena=i)


# --- detector común -------------------------------------------------------------------

def test_eventos_desde_texto():
    assert eventos_desde_texto("Ruega por nosotras + coloquio con la directora") == ["Coloquio"]
    assert eventos_desde_texto("CINE CLÁSICO. M. GUZMÁN presentan: «Esplendor en la hierba»") == ["Presentación"]
    assert "Taller" in eventos_desde_texto("TALLER DE ANÁLISIS FÍLMICO – CLÁSICOS AL DETALLE")
    assert eventos_desde_texto("Cata de vinos y proyección") == ["Cata / degustación"]
    assert eventos_desde_texto("Sesión TETA con bebés") == ["Sesión TETA (con bebés)"]
    assert eventos_desde_texto("SES.ESP. COSI FAN TUTTE. ÓPERA DIRECTO") == ["Sesión especial"]
    assert eventos_desde_texto("Dune: parte tres", None, "") == []
    # palabras que contienen las claves no cuentan
    assert eventos_desde_texto("Catalina la Grande", "Charlatanes") == []


# --- Conde Duque ----------------------------------------------------------------------

_S = ("addToJSON('s', {\"133-93094\":{\"Fecha\":\"07/12/2026\",\"Horatxt\":\"19:00\",\"SalaCompleto\":\" Sala 5\","
      "\"Formato\":\"(*6 VOSE)\",\"NombreEvento\":\"FATHERLAND\",\"InfoAdicional\":\"\",\"EtiquetaSala\":\"\"},"
      "\"133-93101\":{\"Fecha\":\"08/12/2026\",\"Horatxt\":\"16:35\",\"SalaCompleto\":\" Sala 2\","
      "\"Formato\":\"\",\"NombreEvento\":\"FATHERLAND\",\"InfoAdicional\":\"\",\"EtiquetaSala\":\"\"}})\n")
_ESP = ("addToJSON('s', {\"133-9\":{\"Fecha\":\"31/12/2026\",\"Horatxt\":\"11:15\",\"SalaCompleto\":\" Sala 1\","
        "\"Formato\":\"\",\"NombreEvento\":\"SES.ESP. CONCIERTO FIN DE AÑO . DIRECTO . FILARMONICA DE BERLÍN 2026\"}})\n")
_F = ("addToJSON('f', {\"1863\":{\"nombre\":\"SES.ESP. CONCIERTO FIN DE AÑO . DIRECTO . FILARMONICA DE BERLÍN 2026\","
      "\"img-v\":\"/obj/LCinesD_dat/eventos/x.jpg\",\"img-h\":\"\"}})\n")


def test_condeduque_ficha():
    html = (f"<html><script>\n{_S}</script><div class='img-ficha'><p><img src='https://www.condeduquemorasol.com/obj/a.jpg'/>"
            "</p></div><div class='info-durac'  >105</div></html>")
    ses = condeduque.parse_ficha(html, _cine("cd"), "https://www.condeduquemorasol.com/index?pag=ficha&evento=1")
    assert [(s.titulo, s.inicio, s.version, s.sala) for s in ses] == [
        ("FATHERLAND", datetime(2026, 12, 7, 19, 0), "VOSE", "Sala 5"),
        ("FATHERLAND", datetime(2026, 12, 8, 16, 35), None, "Sala 2"),
    ]
    assert ses[0].duracion_min == 105 and ses[0].poster.endswith("/obj/a.jpg")


def test_condeduque_cartelera_especiales_y_fichas():
    html = (f"<script>\n{_F}</script><script>\n{_ESP}</script>"
            "<a href='https://www.condeduquemorasol.com/index?pag=ficha&evento=1916'><img/></a>"
            "<a href='index?pag=ficha&amp;evento=1916'>x</a>")
    assert condeduque.fichas(html) == ["https://www.condeduquemorasol.com/index?pag=ficha&evento=1916"]
    (s,) = condeduque.parse_sesiones(html, _cine("cd"), carteles=condeduque.posters(html))
    assert s.titulo.startswith("CONCIERTO FIN DE AÑO")
    assert set(s.eventos) == {"Concierto", "Sesión especial"}
    assert s.poster == "https://www.condeduquemorasol.com/obj/LCinesD_dat/eventos/x.jpg"


# --- Zoco -----------------------------------------------------------------------------

_ZOCO = """<div class="resultados-busqueda"><div class="resultado"><div class="imagen-resultado">
<img src="https://cineszocomajadahonda.org/wp-content/uploads/club.jpg" /></div><div class="contenido-resultado">
<h3><a href="https://cineszocomajadahonda.org/club-kid-v-o-s/">Club kid V.O.S.</a></h3>Sinopsis con coloquio no cuenta.
<table class="tabla-sesiones"><tr><th>DO 6</th><th>LU 7</th><th>JU 10</th></tr>
<tr><td><a href="https://www.pillalas.com/pase/1/">22:15</a></td><td><a href="https://www.pillalas.com/pase/2/">22:15</a></td>
<td><a href="https://www.pillalas.com/pase/3/">20:00</a></td></tr><tr><td></td><td></td><td></td></tr></table></div></div>
<div class="resultado"><div class="contenido-resultado"><h3><a href="https://cineszocomajadahonda.org/el-milagro/">El milagro</a></h3>
<table class="tabla-sesiones"><tr><th>JU 10</th></tr><tr><td><a href="https://www.pillalas.com/pase/9/">20:00</a></td></tr></table>
</div></div></div>"""

_ZOCO_HOME = """<div title="Título del evento"><a href="https://cineszocomajadahonda.org/el-milagro-evento/">DIRECTORES EN EL ZOCO.
DAVID VARELA presenta: «El milagro»<br></a></div><div><p><b>▶ 10/12/2026 a las 20:00<br/></b>El viaje…</p></div>
<img alt="XIII ANIVERSARIO CZM. CONCIERTO + ÁGAPE (exclusivo para socios)" src="https://x/jazz.jpg"/>
<div title="Título del evento"><a href="https://cineszocomajadahonda.org/concierto/">XIII ANIVERSARIO CZM. CONCIERTO + ÁGAPE (exclusivo para socios)</a></div>
<p><b>▶ 13/12/2026  a las 20:30</b>El próximo 13…</p>"""


def test_zoco_cartelera():
    ses = zoco.parse_cartelera(_ZOCO, _cine("z"), HOY)
    club = [s for s in ses if s.titulo == "Club kid V.O.S."]
    assert [s.inicio for s in club] == [datetime(2026, 12, 6, 22, 15), datetime(2026, 12, 7, 22, 15),
                                        datetime(2026, 12, 10, 20, 0)]
    assert club[0].url == "https://www.pillalas.com/pase/1/" and club[0].poster.endswith("club.jpg")
    assert all(not s.eventos for s in ses)  # la sinopsis no etiqueta


def test_zoco_fecha_cruce_de_mes():
    assert zoco.fecha_dia(2, date(2026, 12, 30)) == date(2027, 1, 2)
    assert zoco.fecha_dia(29, date(2026, 12, 30)) == date(2026, 12, 29)


def test_zoco_eventos_y_fusion():
    ev = zoco.parse_eventos(_ZOCO_HOME, _cine("z"))
    assert [(e.inicio, set(e.eventos)) for e in ev] == [
        (datetime(2026, 12, 10, 20, 0), {"Presentación", "Sesión especial"}),
        (datetime(2026, 12, 13, 20, 30), {"Concierto", "Sesión especial"}),
    ]
    assert ev[1].poster == "https://x/jazz.jpg" and ev[0].poster is None
    todo = zoco.fusionar(zoco.parse_cartelera(_ZOCO, _cine("z"), HOY), ev)
    milagro = [s for s in todo if s.titulo == "El milagro"]
    assert len(milagro) == 1 and "Presentación" in milagro[0].eventos  # etiqueta, no duplica
    club10 = [s for s in todo if s.titulo == "Club kid V.O.S." and s.inicio.day == 10]
    assert club10[0].eventos == []  # misma hora, otra película: no se toca
    assert any(s.titulo.startswith("XIII ANIVERSARIO") for s in todo)  # evento sin película → sesión propia


# --- Filmoteca ------------------------------------------------------------------------

_FILMO = """<div class="col s12" data-fecha="2000-01-01"><div class="titulo">Abono 10 sesiones</div></div>
<div class="col s12" data-fecha="2026-12-09" data-dia="09"><div class="categoria row"><p>el presente en escena</p></div>
<div class="imagen"><a href="
   https://entradasfilmoteca.sacatuentrada.es/es/entradas/el-hombre-robado-09-dic/2026-12-09
 "><img class="lazy" alt="El hombre robado (2007)" src="no_image.jpg" data-src="https://cdn.tenemosplan.com/tiendas/0_1"/></a></div>
<h2 class="titulo font-bold">El hombre robado (2007)</h2><h3 class="subtitulo">Matías Piñeiro</h3>
<div class="descripcion"><strong>Fecha y Hora:</strong> Miércoles 9 de diciembre a las 17:30h (Sala 1. EL PRESENTE EN ESCENA)
<br><br>*Aunque las entradas aparezcan como agotadas… coloquio</div></div>
<div class="col s12" data-fecha="2026-12-10"><a href="https://entradasfilmoteca.sacatuentrada.es/es/productos/descripcion/tasio-10-dic">+ info</a><h2 class="titulo">Tasio (1984)</h2>
<div class="descripcion">Jueves 10 de diciembre a las 20:00h (Sala 2. Presentación a cargo de Montxo Armendáriz)</div></div>"""


def test_filmoteca():
    ses = filmoteca.parse_pagina(_FILMO, _cine("dore"))
    assert [(s.titulo, s.inicio, s.sala) for s in ses] == [
        ("El hombre robado", datetime(2026, 12, 9, 17, 30), "Sala 1"),
        ("Tasio", datetime(2026, 12, 10, 20, 0), "Sala 2"),
    ]
    assert ses[0].url.endswith("/el-hombre-robado-09-dic/2026-12-09") and ses[0].poster.endswith("0_1")
    assert ses[0].eventos == []  # el aviso de taquilla ("*Aunque…") no cuenta
    assert ses[1].eventos == ["Presentación"]
    assert ses[1].url.endswith("/productos/descripcion/tasio-10-dic")  # sin venta abierta: su ficha
