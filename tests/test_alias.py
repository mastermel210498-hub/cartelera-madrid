

def test_ciclo_delante_se_funde_con_la_pelicula():
    from collections import Counter

    from cartelera.alias import detectar
    tmdb = {"cartas-de-estado": {"id": 1}, "f-espectador-cartas-de-estado": {},
            "club-kid": {"id": 2}, "cine-para-perdedores-club-kid": {},
            "la-casa": {"id": 3}, "otra-la-casa": {}}
    a = detectar(tmdb, Counter(), {}, {})
    assert a["f-espectador-cartas-de-estado"]["a"] == "cartas-de-estado"
    assert a["cine-para-perdedores-club-kid"]["a"] == "club-kid"
    assert "otra-la-casa" not in a  # sufijo demasiado corto


def test_programa_delante_se_quita_del_titulo():
    from cartelera.normalize import limpiar_titulo
    t = limpiar_titulo("F. Espectador: Cartas de Estado")
    assert t.titulo == "Cartas de Estado" and "Ciclo" in t.eventos
    t = limpiar_titulo("Domingo de clásicos: Ladrón de bicicletas")
    assert t.titulo == "Ladrón de bicicletas" and "Clásicos" in t.eventos
    assert limpiar_titulo("Palestina en pantalla: No Other Land").titulo == "No Other Land"
    assert limpiar_titulo("Dune: Parte tres").titulo == "Dune: Parte tres"
