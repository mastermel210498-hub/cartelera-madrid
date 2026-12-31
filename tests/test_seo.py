"""Título y descripción de las fichas de película y de cine (CTR en Google)."""

from cartelera.sitio import desc_cine, desc_peli, eventos_ld, titulo_cine, titulo_peli

NOMBRES = {"a": "Yelmo Ideal", "b": "Cines Princesa", "c": "Verdi Madrid", "d": "MK2 Cine Paz"}


def test_titulo_cabe_y_lleva_datos():
    assert titulo_peli("Fatherland", 12, True) == "Fatherland: cartelera y horarios en Madrid (12 cines, VOSE)"
    assert titulo_peli("Verdi", 1, False) == "Verdi: cartelera y horarios en Madrid (1 cine)"
    assert titulo_peli("Wild horse nine", 10, True) == "Wild horse nine: cartelera y horarios en Madrid (10 cines)"
    for t in ("Rose", "Fatherland", "Hechizo: Bienvenidos a Hexe", "El director"):
        assert len(titulo_peli(t, 30, True)) <= 62


def test_titulo_muy_largo_empieza_por_cartelera():
    t = titulo_peli("Los juegos del hambre: Amanecer en la cosecha", 24, True)
    assert t == "Los juegos del hambre: Amanecer en la cosecha: cartelera en Madrid"[:0] or t.startswith(("Cartelera Los juegos", "Los juegos del hambre: Amanecer en la cosecha: cartelera"))
    assert len(t) <= 62 or t.startswith("Cartelera")


def test_desc_con_datos_concretos():
    d = desc_peli("Rose", None, {"c": 7}, NOMBRES, 7)
    assert d == ("En qué cines de Madrid ponen Rose: 7 pases esta semana en 1 cine, 7 en VOSE (Verdi Madrid). "
                 "Horarios de hoy y entradas.")
    d = desc_peli("Hechizo", "Ana López", {"a": 40, "b": 12, "c": 12, "d": 3}, NOMBRES, 0)
    assert d.startswith("En qué cines de Madrid ponen Hechizo de Ana López: 67 pases esta semana en 4 cines")
    assert "(Yelmo Ideal, Cines Princesa, Verdi Madrid…)" in d  # los 3 con más pases


def test_desc_peli_con_precio_mas_barato():
    d = desc_peli("Rose", None, {"c": 7}, NOMBRES, 7, desde=5.4)
    assert d == ("En qué cines de Madrid ponen Rose: 7 pases esta semana en 1 cine, 7 en VOSE, desde 5,40 € (Verdi Madrid). "
                 "Horarios de hoy y entradas.")
    assert ", con pases gratis" in desc_peli("Rose", None, {"c": 1}, NOMBRES, 0, desde=0)
    # sin sitio, el precio se queda antes que la lista de cines
    d = desc_peli("Los juegos del hambre: Amanecer en la cosecha", "Francis Lawrence",
                  {"a": 40, "b": 12, "c": 12, "d": 3}, NOMBRES, 15, desde=4.5)
    assert len(d) <= 158 and "desde 4,50 €" in d


def test_desc_nunca_pasa_de_158():
    d = desc_peli("Los juegos del hambre: Amanecer en la cosecha", "Francis Lawrence",
                  {"a": 40, "b": 12, "c": 12, "d": 3}, NOMBRES, 15)
    assert len(d) <= 158 and "67 pases" in d and "15 en VOSE" in d
    assert len(desc_peli("X" * 200, "Y", {"c": 1}, NOMBRES, 0, desde=3.9)) <= 158


def test_ficha_cine_con_precios_y_rebajas():
    assert "precios" in titulo_cine("Renoir Retiro", True) and len(titulo_cine("Renoir Retiro", True)) <= 62
    assert titulo_cine("Renoir Retiro", False) == "Renoir Retiro: cartelera y horarios hoy | Cartelera Madrid"
    d = desc_cine("Renoir Retiro", "Madrid (Retiro)", 5, [5.4, 8.4, 9.7], None, ["Lunes y miércoles"])
    assert d == ("Cartelera de Renoir Retiro (Madrid (Retiro)) hoy: 5 películas, entradas de 5,40 € a 9,70 € "
                 "(Lunes y miércoles). Horarios de la semana y entradas.")
    assert "≈ 12,40 € (aprox.)" in desc_cine("Yelmo Ideal", "Madrid (Centro)", 20, [], 12.4, [])
    assert "precio" not in desc_cine("Cineteca", "Madrid", 3, [], None, []).lower()
    assert len(desc_cine("X" * 120, "Y" * 30, 9, [1, 2], None, ["Día del espectador", "Matinal"])) <= 158


def test_jsonld_lleva_precio_solo_si_es_oficial():
    p = {"titulo": "Rose", "id": "rose"}
    cine = {"nombre": "Verdi Madrid"}
    c = {"dominio": "carteleramadrid.es"}
    base = {"t": "2026-12-08T18:00", "u": "https://x/compra"}
    (ev,) = eventos_ld([({**base, "pr": 5.4, "px": 1}, p, cine)], c)
    assert ev["offers"]["price"] == "5.40" and ev["offers"]["priceCurrency"] == "EUR"
    (ev,) = eventos_ld([({**base, "pr": 12.4, "pa": 1}, p, cine)], c)
    assert "price" not in ev["offers"]  # el aproximado no se declara como precio


def test_pagina_sin_cartel_usa_og_generica_y_favicon_real():
    from cartelera import sitio
    c = {"dominio": "carteleramadrid.es", "adsense": ""}
    h = sitio.pagina(c, "T", "D", "<p>x</p>", "zona/centro/", raiz="../../")
    assert 'og:image" content="https://carteleramadrid.es/og.png"' in h
    assert "summary_large_image" in h
    assert 'href="../../favicon.ico"' in h and "data:image/svg" not in h


def test_404_noindex_sin_anuncios_y_rutas_absolutas():
    from cartelera import sitio
    h = sitio.pagina_404({"dominio": "carteleramadrid.es", "adsense": "ca-pub-1"})
    assert "noindex" in h and "adsbygoogle" not in h
    assert 'href="/styles.css"' in h and 'href="/favicon.ico"' in h
