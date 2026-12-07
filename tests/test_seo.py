"""Título y descripción de las fichas de película (CTR en Google)."""

from cartelera.sitio import desc_peli, titulo_peli

NOMBRES = {"a": "Yelmo Ideal", "b": "Cines Princesa", "c": "Verdi Madrid", "d": "MK2 Cine Paz"}


def test_titulo_cabe_y_lleva_datos():
    assert titulo_peli("Fatherland", 12, True) == "Fatherland: horarios hoy en 12 cines de Madrid (VOSE)"
    assert titulo_peli("Verdi", 1, False) == "Verdi: horarios hoy en 1 cine de Madrid | Cartelera Madrid"
    for t in ("Rose", "Fatherland", "Hechizo: Bienvenidos a Hexe", "El director"):
        assert len(titulo_peli(t, 30, True)) <= 62


def test_titulo_muy_largo_empieza_por_horarios():
    t = titulo_peli("Los juegos del hambre: Amanecer en la cosecha", 24, True)
    assert t.startswith("Horarios Los juegos del hambre")


def test_desc_con_datos_concretos():
    d = desc_peli("Rose", None, {"c": 7}, NOMBRES, 7)
    assert d == "Rose en Madrid: 7 pases esta semana en 1 cine, 7 en VOSE (Verdi Madrid). Horas, salas y entradas."
    d = desc_peli("Hechizo", "Ana López", {"a": 40, "b": 12, "c": 12, "d": 3}, NOMBRES, 0)
    assert d.startswith("Hechizo de Ana López en Madrid: 67 pases esta semana en 4 cines")
    assert "(Yelmo Ideal, Cines Princesa, Verdi Madrid…)" in d  # los 3 con más pases


def test_desc_nunca_pasa_de_158():
    d = desc_peli("Los juegos del hambre: Amanecer en la cosecha", "Francis Lawrence",
                  {"a": 40, "b": 12, "c": 12, "d": 3}, NOMBRES, 15)
    assert len(d) <= 158 and "67 pases" in d and "15 en VOSE" in d
    assert len(desc_peli("X" * 200, "Y", {"c": 1}, NOMBRES, 0)) <= 158
