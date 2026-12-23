from cartelera import guia

R = {"dias": {
    "2026-11-14": {"a": [10, 2, 4], "b": [5, 1, 0]},
    "2026-11-20": {"a": [8, 2, 2], "c": [6, 3, 6]},
    "2026-12-02": {"a": [4, 1, 0], "d": [9, 4, 1]},
}, "titulos": {"a": "Alfa", "b": "Beta", "c": "Gamma", "d": "Delta"}}


def test_estrenos_y_parcial():
    nov = guia.datos_mes("2026-11", R, {}, {}, [], "2026-12-23")
    assert nov["parcial"] and not nov["en_curso"]
    assert [a["p"] for a in nov["estrenos"]] == ["c"]  # a y b ya estaban el primer día con datos
    dic = guia.datos_mes("2026-12", R, {}, {"peliculas": [{"id": "e", "titulo": "Épsilon"}],
                         "sesiones": [{"p": "e", "t": "2026-12-30T18:00"}]}, [], "2026-12-01")
    assert dic["en_curso"] and [a["p"] for a in dic["estrenos"]] == ["d"]
    assert dic["proximos"][0]["titulo"] == "Épsilon" and dic["pases"] == 13 and dic["vo"] == 1
