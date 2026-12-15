from cartelera.sitio import es_floja
from cartelera.textos import intro_portada


def _dia(n):
    return {"2026-12-15": {"c1": [{"t": "2026-12-15T20:00", "v": "VOSE", "pr": 5.4}] * n}}


def test_ficha_floja():
    assert es_floja(_dia(2), {"id": 1})          # pocos pases
    assert es_floja(_dia(10), {})                # sin ficha de TMDB
    assert not es_floja(_dia(3), {"id": 1})


def test_intro_portada():
    por_peli = {"a": _dia(4), "b": _dia(1)}
    pelis = {"a": {"titulo": "Peli A"}, "b": {"titulo": "Peli B"}}
    cines = {"c1": {"nombre": "Cine Uno"}}
    html = intro_portada(por_peli, pelis, cines, {"a": {"generos": ["Drama"]}}, ["2026-12-15", "2026-12-21"], 6.0)
    assert "5 sesiones de 2 películas en 1 cine" in html
    assert "El 100 % son en versión original" in html
    assert "Peli A</a> (drama), con 4 pases en 1 cine" in html
    assert "la más barata, a 5,40 € en Cine Uno" in html
    assert intro_portada({}, {}, {}, {}, []) == ""


def test_goatcounter_solo_con_codigo_valido():
    from cartelera.sitio import goatcounter_tag
    assert goatcounter_tag({"goatcounter": ""}) == ""
    assert goatcounter_tag({"goatcounter": "mal código<script>"}) == ""
    assert 'data-goatcounter="https://carteleramadrid.goatcounter.com/count"' in goatcounter_tag({"goatcounter": "carteleramadrid"})


def test_bloques_infantil_y_festivos():
    from cartelera.guias import proximos_festivos, tabla_infantil
    por_peli = {"a": {"2026-12-19": {"c1": [{"t": "2026-12-19T12:00"}, {"t": "2026-12-19T17:00"}]}},
                "b": {"2026-12-19": {"c1": [{"t": "2026-12-19T20:00"}]}}}
    pelis = {"a": {"titulo": "Peli A"}, "b": {"titulo": "Peli B"}}
    tmdb = {"a": {"generos": ["Animación", "Aventura"], "duracion": 90}, "b": {"generos": ["Drama"]}}
    t = tabla_infantil(por_peli, pelis, tmdb)
    assert "Peli A" in t and "Peli B" not in t and "90 min" in t and "sábado 12:00" in t
    f = proximos_festivos("2026-12-20", ["2026-12-25"])
    assert "viernes 25 de diciembre de 2026" in f and 'href="../#dia=2026-12-25"' in f
    assert "viernes 1 de enero de 2027" in f and "aún no publicados" in f
