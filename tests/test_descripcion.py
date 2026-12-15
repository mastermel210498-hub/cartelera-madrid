from cartelera.textos import descripcion_peli


def test_descripcion_con_datos():
    t = {"generos": ["Drama", "Historia"], "estreno": "2026-10-03", "director": ["Ana Ruiz"],
         "reparto": ["Luis Tosar", "Irene Escolar"], "duracion": 118, "original": "Otro título"}
    d = descripcion_peli("La casa", t, 2026)
    assert d == ("La casa es una película de drama e historia de 2026 (título original: Otro título). "
                 "La dirige Ana Ruiz y en el reparto están Luis Tosar e Irene Escolar. Dura 1 h 58 min.")


def test_reestreno_y_sin_datos():
    assert "que vuelve a los cines" in descripcion_peli("La tumba", {"estreno": "1988-04-16", "generos": ["Animación"]}, 2026)
    assert descripcion_peli("X", {}, 2026) == ""
    assert descripcion_peli("X", {"id": 1}, 2026) == ""


def test_nunca_usa_la_sinopsis():
    t = {"sinopsis": "TEXTO DE LA DISTRIBUIDORA", "generos": ["Comedia"], "estreno": "2026-01-01"}
    assert "DISTRIBUIDORA" not in descripcion_peli("Y", t, 2026)
