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


def test_ocine_tabla_por_cine_matinal_miercoles_y_visperas():
    x = "ocine-urban-xmadrid"
    s = [ses(x, "2026-12-09T12:00"),   # miércoles matinal: gana el más barato (miércoles 7,20)
         ses(x, "2026-12-09T18:00"),   # miércoles tarde
         ses(x, "2026-12-10T18:00"),   # jueves laborable
         ses(x, "2026-12-11T18:00"),   # viernes
         ses(x, "2026-12-12T12:00"),   # sábado matinal
         ses(x, "2026-12-24T18:00")]   # jueves víspera de Navidad
    aplicar(s)
    assert [(c["pr"], c.get("r")) for c in s] == [
        (7.20, "Miércoles (salvo estrenos)"), (7.20, "Miércoles (salvo estrenos)"), (9.40, None),
        (10.40, None), (7.90, "Matinal"), (10.40, None)]
    q = [ses("ocine-quadernillos", "2026-12-09T18:00"), ses("ocine-plaza-eboli", "2026-12-10T18:00"),
         ses("ocine-urban-caleido", "2026-12-13T12:00")]
    aplicar(q)
    assert [c["pr"] for c in q] == [5.50, 7.90, 8.70]


def test_ocine_lunes_a_390_quadernillos():
    from datetime import datetime

    from cartelera.chains.ocine import parse_lunes, poner_lunes
    from cartelera.models import Sesion
    texto = """Lunes a 3'90€ en Ocine Quadernillos
Películas disponibles el 14 de diciembre, PRÓXIMAMENTE
Películas y horarios para el lunes 7 de diciembre de 2026
Ratones al ataque
Género: infantil / apta
Una familia de ratones…
15:40h
Spider-Man: Brand New Day
(versión especial con contenido adicional)
Género: acción / 12 años
Han pasado cuatro años…
16:10h"""
    dia, pases = parse_lunes(texto)
    assert dia == date(2026, 12, 7)
    assert pases == [("Ratones al ataque", "15:40"), ("Spider-Man: Brand New Day", "16:10")]
    c = "ocine-quadernillos"
    ss = [Sesion(cine_id=c, titulo="Ratones al ataque: Operación Navidad", inicio=datetime(2026, 12, 7, 15, 40)),
          Sesion(cine_id=c, titulo="Ahora los suegros son ellos", inicio=datetime(2026, 12, 7, 15, 40)),
          Sesion(cine_id=c, titulo="SPIDER-MAN: BRAND NEW DAY", inicio=datetime(2026, 12, 7, 16, 10)),
          Sesion(cine_id=c, titulo="Ratones al ataque", inicio=datetime(2026, 12, 14, 15, 40))]
    assert poner_lunes(ss, dia, pases) == 2
    assert [s.precio for s in ss] == [3.90, None, 3.90, None]
    assert ss[0].rebaja == "Lunes a 3,90 €"


def test_promos_en_ficha_y_cine_barato():
    from cartelera.precios import promos_de
    from cartelera.sitio import promos_html
    p = promos_de("odeon-alcala-norte", "Odeon")
    assert any("5,50" in x.texto and "taquilla" in x.condiciones.lower() for x in p)
    h = promos_html(p)
    assert "Odeon Days" in h and "para todos" in h and "odeonmulticines.com/promotions" in h
    assert any("3,90" in x.texto for x in promos_de("ocine-quadernillos", "Ocine"))
    assert promos_html([]) == ""


def test_embajadores_tarifa_2026():
    c = "embajadores-rio"
    s = [ses(c, "2026-12-09T18:00"),   # miércoles
         ses(c, "2026-12-10T18:00"),   # jueves
         ses(c, "2026-12-07T18:00"),   # lunes festivo
         ses(c, "2026-12-12T11:00"),   # sábado matinal
         ses(c, "2026-12-12T16:00"),   # sábado primera de tarde (aunque hubo matinal)
         ses(c, "2026-12-12T20:00"),
         ses(c, "2026-12-13T16:00"),   # domingo primera
         ses(c, "2026-12-13T22:00"),   # domingo última
         ses(c, "2026-12-10T20:00", e=["Ópera"])]
    aplicar(s)
    assert [(x.get("pr"), x.get("r")) for x in s] == [
        (5.90, "Lunes y miércoles"), (7.50, None), (9.50, None), (7.50, "Matinal"), (7.50, "Primera sesión"),
        (9.50, None), (7.50, "Primera sesión"), (7.50, "Última sesión"), (None, None)]


def test_festivos_2027_bocm():
    assert es_festivo(date(2027, 3, 19)) and es_festivo(date(2027, 8, 16))
    assert not es_festivo(date(2027, 5, 3))  # el 2 de mayo (domingo) no se traslada
    assert es_vispera(date(2027, 3, 18))


def test_cine_senior_confirmados():
    from cartelera.precios import promos_de
    for cid, cad in [("renoir-retiro", "Renoir"), ("golem-madrid", "Golem"), ("mk2-cine-paz", "MK2"),
                     ("cinesa-proyecciones", "Cinesa"), ("yelmo-ideal", "Yelmo")]:
        assert any("2 €" in p.texto and "65" in p.texto for p in promos_de(cid, cad)), cid
    assert not any("2 €" in p.texto for p in promos_de("verdi-madrid", "Verdi"))


def test_mk2_paz_matinal_y_miercoles_sin_visperas():
    s = [ses("mk2-cine-paz", "2026-12-10T12:00"),   # jueves, matinal
         ses("mk2-cine-paz", "2026-12-10T16:00"),   # jueves tarde
         ses("mk2-cine-paz", "2026-12-16T18:00"),   # miércoles laborable
         ses("mk2-cine-paz", "2026-12-24T18:00"),   # jueves (víspera de Navidad): tarifa normal
         ses("mk2-cine-paz", "2026-12-30T18:00")]   # miércoles laborable
    aplicar(s)
    assert [(x["pr"], x.get("r")) for x in s] == [
        (8.00, "Matinal"), (10.90, None), (8.00, "Miércoles al cine"), (10.90, None), (8.00, "Miércoles al cine")]


def test_verificar_pagina_sin_precios_no_avisa():
    import asyncio

    from cartelera import precios

    class F:
        async def get_text(self, url):
            return "<html><title>Just a moment...</title></html>" if "zoco" in url else "8,00 € 10,90 €"

    out = asyncio.run(precios.verificar(F()))
    assert out["Zoco"]["ok"] is None and "bloqueo" in out["Zoco"]["error"]
    assert out["MK2"]["ok"] is True
