from datetime import date

from cartelera.festivos import es_festivo, es_vispera
from cartelera.precios import BARATO, aplicar, importes_en


def ses(cine, t, **kw):
    return {"p": "x", "c": cine, "t": t, **kw}


def test_festivos_madrid():
    assert es_festivo(date(2026, 12, 7))  # traslado de la Constitución (domingo 6)
    assert es_festivo(date(2026, 12, 8))
    assert not es_festivo(date(2026, 12, 9))
    assert es_vispera(date(2026, 12, 24))
    assert es_festivo(date(2026, 11, 9)) and not es_festivo(date(2026, 11, 9), madrid_capital=False)


def test_renoir_dia_del_espectador_y_festivos():
    s = [ses("renoir-retiro", "2026-12-07T18:00"),   # lunes, pero festivo
         ses("renoir-retiro", "2026-12-09T18:00"),   # miércoles laborable
         ses("renoir-retiro", "2026-12-10T18:00"),   # jueves
         ses("renoir-retiro", "2026-12-12T18:00")]   # sábado
    aplicar(s)
    assert [x["pr"] for x in s] == [9.70, 5.40, 8.40, 9.70]
    assert s[1]["r"] == "Día del espectador" and "r" not in s[0]


def test_golem_primera_y_ultima_sesion():
    s = [ses("golem-madrid", "2026-12-10T16:00"), ses("golem-madrid", "2026-12-10T20:00"),  # jueves
         ses("golem-madrid", "2026-12-13T16:00"), ses("golem-madrid", "2026-12-13T22:15")]  # domingo
    aplicar(s)
    assert [(x["pr"], x.get("r")) for x in s] == [
        (6.90, "Primera sesión"), (8.30, None), (9.50, None), (6.90, "Última sesión")]


def test_conde_duque_miercoles_y_primera_hasta_las_1730():
    s = [ses("conde-duque-morasol", "2026-12-09T16:00"),  # miércoles laborable
         ses("conde-duque-morasol", "2026-12-10T16:00"),  # jueves, primera, antes de 17:30
         ses("conde-duque-morasol", "2026-12-10T20:00"),
         ses("conde-duque-morasol", "2026-12-11T18:00")]  # viernes, primera pero después de 17:30
    aplicar(s)
    assert [x["pr"] for x in s] == [5.90, 7.90, 10.80, 10.80]


def test_callao_3d_y_miercoles():
    s = [ses("cines-callao", "2026-12-09T18:00"), ses("cines-callao", "2026-12-09T20:00", f=["3D"]),
         ses("cines-callao", "2026-12-10T18:00"), ses("cines-callao", "2026-12-11T18:00")]
    aplicar(s)
    assert [x["pr"] for x in s] == [4.50, 7.50, 7.50, 8.00]


def test_sesiones_especiales_y_cadenas_sin_tabla_quedan_sin_precio():
    s = [ses("renoir-retiro", "2026-12-09T18:00", e=["Coloquio"]),
         ses("cinesa-proyecciones", "2026-12-09T18:00"),
         ses("yelmo-palafox-luxury", "2026-12-09T18:00")]
    aplicar(s)
    assert all("pr" not in x for x in s)


def test_precio_exacto_se_respeta_y_marca_rebaja():
    s = [ses("verdi-madrid", "2026-12-09T18:00", pr=5.40, px=1),
         ses("verdi-madrid", "2026-12-12T18:00", pr=7.50, px=1),
         ses("conde-duque-morasol", "2026-12-12T18:00", pr=0, px=1, r="Gratis")]
    aplicar(s)
    assert s[0]["pr"] == 5.40 and s[0]["r"] == "Precio reducido"
    assert "r" not in s[1]
    assert s[2]["r"] == "Gratis" and s[2]["pr"] <= BARATO


def test_importes_en_paginas_de_tarifas():
    assert importes_en("Día del espectador\tLunes y Miércoles\t5.50 €\t5.40 € *") == {5.50, 5.40}
    assert importes_en("Miércoles (No Festivos) | 4,50€ | 3D … | 9€ | Gafas 3D: 1,80€") == {4.50, 9.0, 1.80}
    assert importes_en("Día del espectador:</strong> (excepto festivo)  5,90 &#8364;<br />") == {5.90}


def test_unificar_lleva_precio_exacto_y_gratis():
    from datetime import datetime

    from cartelera.models import Sesion
    from cartelera.pipeline import unificar

    _, comp = unificar([
        Sesion(cine_id="verdi-madrid", titulo="Hamnet", inicio=datetime(2026, 12, 9, 18), precio=5.4),
        Sesion(cine_id="conde-duque-morasol", titulo="Concierto", inicio=datetime(2026, 12, 9, 19), gratis=True),
        Sesion(cine_id="golem-madrid", titulo="Rose", inicio=datetime(2026, 12, 9, 19)),
    ])
    por_cine = {c["c"]: c for c in comp}
    assert por_cine["verdi-madrid"]["pr"] == 5.4 and por_cine["verdi-madrid"]["px"] == 1
    assert por_cine["conde-duque-morasol"]["pr"] == 0 and por_cine["conde-duque-morasol"]["r"] == "Gratis"
    assert por_cine["golem-madrid"]["pr"] == 5.90 and "px" not in por_cine["golem-madrid"]


def test_cinesa_precio_desde_ticket_prices():
    from datetime import datetime

    from cartelera.chains.cinesa import poner_precios, precios_de_respuesta
    from cartelera.models import Sesion

    data = {"018-45318": {"adult": {"price": 15.4, "hoCode": "A1"}, "subscription": {"1": {"price": 0}}},
            "018-45353": {"adult": {"price": 13.9}}, "018-x": {"subscription": {}}}
    pr = precios_de_respuesta(data)
    assert pr == {"018-45318": 15.4, "018-45353": 13.9}
    s = [Sesion(cine_id="cinesa-proyecciones", titulo="X", inicio=datetime(2026, 12, 8, 16),
                url="https://www.cinesa.es/compra/butacas/?showtimeId=018-45353"),
         Sesion(cine_id="cinesa-proyecciones", titulo="X", inicio=datetime(2026, 12, 8, 18),
                url="https://www.cinesa.es/compra/butacas/?showtimeId=018-99999")]
    poner_precios(s, pr)
    assert [x.precio for x in s] == [13.9, None]


def test_precio_aproximado_no_oficial():
    s = [ses("mk2-palacio-de-hielo", "2026-12-09T18:00"),
         ses("mk2-palacio-de-hielo", "2026-12-09T20:00", e=["Coloquio"]),
         ses("cine-estudio-cba", "2026-12-09T18:00")]
    aplicar(s)
    assert s[0]["pr"] == 10.90 and s[0]["pa"] == 1 and "r" not in s[0]
    assert "pr" not in s[1]
    assert s[2]["pa"] == 1 and "r" not in s[2]  # aunque sea ≤ 6 €, no es rebaja oficial


def test_yelmo_aproximado_salvo_luxury():
    s = [ses("yelmo-ideal", "2026-12-09T18:00"), ses("yelmo-luxury-lesix", "2026-12-09T18:00")]
    aplicar(s)
    assert s[0]["pr"] == 12.40 and s[0]["pa"] == 1
    assert "pr" not in s[1]


def test_cines_solo_enlace_llevan_precio_aproximado(tmp_path):
    from cartelera.pipeline import Resultado, escribir

    idx = escribir(Resultado(), tmp_path)
    por_id = {c["id"]: c for c in idx["cines"]}
    assert por_id["odeon-alcala-norte"]["enlace"] and por_id["odeon-alcala-norte"]["aprox"] == 7.50
    assert por_id["kinepolis-ciudad-de-la-imagen"]["aprox"] == 12.20
    assert "aprox" not in por_id["odeon-sambil"]
