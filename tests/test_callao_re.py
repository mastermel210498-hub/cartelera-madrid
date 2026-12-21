"""Cines Callao desde su venta de entradas (ReservaEntradas)."""

from datetime import datetime

from cartelera.chains import callao
from cartelera.models import Cine

CINE = Cine(id="cines-callao", nombre="Cines Callao", cadena="Callao")

_LISTA = """<a href="https://www.reservaentradas.com/sesiones/madrid/callao/club-kid/571/">Ver más</a>
<a href="https://www.reservaentradas.com/sesiones/madrid/callao/club-kid/571/">CLUB KID</a>
<a href="https://www.reservaentradas.com/sesiones/madrid/callao/vengadores-doomsday/567?proximamente=true&">x</a>"""

_FICHA = """<html><head><meta content="https://callao.reservaentradas.com/callao/obj/x.jpg" property="og:image" />
</head><body><script>
  Sesiones = {"26449":{"item_id":"571-callao-26449","item_name":"CLUB KID","item_category":"Cine",
  "item_category4":"DIGITAL","item_category5":"Sala 2","session_datetime":"2026-12-12T22:00","days_in_advance":1},
  "26450":{"item_name":"CLUB KID","item_category4":"DIGITAL 3D","item_category5":"Sala 1",
  "session_datetime":"2026-12-13T22:30"},"26451":{"item_name":"","session_datetime":"2026-12-13T10:00"}};
  if (x) {}
</script></body></html>"""


def test_fichas_re():
    assert callao.fichas_re(_LISTA) == [
        ("https://www.reservaentradas.com/sesiones/madrid/callao/club-kid/571/", "club-kid"),
        ("https://www.reservaentradas.com/sesiones/madrid/callao/vengadores-doomsday/567/", "vengadores-doomsday"),
    ]


def test_parse_ficha_re():
    ses = callao.parse_ficha_re(_FICHA, CINE, "club-kid")
    assert [(s.titulo, s.inicio, s.sala, s.formatos) for s in ses] == [
        ("CLUB KID", datetime(2026, 12, 12, 22, 0), "Sala 2", []),
        ("CLUB KID", datetime(2026, 12, 13, 22, 30), "Sala 1", ["3D"]),
    ]
    assert ses[0].url == "https://www.reservaentradas.com/entrada/madrid/callao/club-kid/26449/?step=2"
    assert ses[0].poster == "https://callao.reservaentradas.com/callao/obj/x.jpg"


def test_ficha_re_sin_sesiones():
    assert callao.parse_ficha_re("<html>sin datos</html>", CINE, "x") == []


def test_fichas_re_href_relativo_o_sin_www():
    html = ('<a href="/sesiones/madrid/callao/vengadores-doomsday/567/">x</a>'
            "<a href='https://reservaentradas.com/sesiones/madrid/callao/club-kid/571'>y</a>")
    assert callao.fichas_re(html) == [
        ("https://www.reservaentradas.com/sesiones/madrid/callao/vengadores-doomsday/567/", "vengadores-doomsday"),
        ("https://www.reservaentradas.com/sesiones/madrid/callao/club-kid/571/", "club-kid"),
    ]


def test_fichas_re_href_con_puerto_y_prefijo():
    # Así llega la lista a GitHub Actions desde el 16-dic-2026
    html = '<a href="http://www.reservaentradas.com:443/reservaentradas/sesiones/madrid/callao/ruega-por-nosotras/568/">x</a>'
    assert callao.fichas_re(html) == [
        ("https://www.reservaentradas.com/sesiones/madrid/callao/ruega-por-nosotras/568/", "ruega-por-nosotras"),
    ]


def test_resumen_html():
    r = callao.resumen_html("<html><head><title>CINES CALLAO</title></head><body><script>x</script>"
                            "<p>Menú</p><p>Sesiones</p><p>No hay sesiones disponibles</p></body></html>")
    assert r.startswith("«CINES CALLAO»: Sesiones") and "No hay sesiones" in r and "x" not in r.split("»")[1]
