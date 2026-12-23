from cartelera.guias import es_navidena, fechas_navidad, tabla_dias_navidad, tabla_pelis_navidad


def test_es_navidena():
    assert es_navidena("Scrooge y los fantasmas de la navidad")
    assert es_navidena("Domingo de clásicos: ¡Qué bello es vivir!")
    assert es_navidena("Turrón en apuros")
    assert not es_navidena("Dune: Parte tres")
    assert not es_navidena("Belenes")  # palabra completa


def test_fechas_navidad_temporada():
    assert fechas_navidad("2026-12-21")[0][0].isoformat() == "2026-12-24"
    assert fechas_navidad("2027-01-03")[-1][0].isoformat() == "2027-01-06"


def test_tabla_dias_navidad():
    por_peli = {"a": {"2026-12-24": {"c1": [{"t": "2026-12-24T11:00"}, {"t": "2026-12-24T18:55"}],
                                     "c2": [{"t": "2026-12-24T16:00"}]}}}
    t = tabla_dias_navidad("2026-12-21", por_peli)
    assert "Nochebuena<br><small>jueves 24 de diciembre · víspera de festivo</small>" in t
    assert 'href="../#dia=2026-12-24"' in t and "<td>2</td><td>3</td><td>11:00 – 18:55</td>" in t
    assert "miércoles 6 de enero · festivo</small></td><td colspan=\"3\">aún no publicados" in t
    assert "Nochebuena" not in tabla_dias_navidad("2026-12-26", por_peli)


def test_tabla_pelis_navidad():
    por_peli = {"s": {"2026-12-22": {"c1": [{"t": "2026-12-22T17:00", "v": "VOSE"}]}},
                "d": {"2026-12-22": {"c1": [{"t": "2026-12-22T17:00"}]}}}
    pelis = {"s": {"titulo": "Scrooge"}, "d": {"titulo": "Dune"}}
    t = tabla_pelis_navidad(por_peli, pelis)
    assert "Scrooge" in t and "Dune" not in t and "martes 22" in t
    assert tabla_pelis_navidad({"d": por_peli["d"]}, pelis) == ""


def test_pie_enlaces_de_zona_descriptivos():
    from cartelera.sitio import pie
    p = pie("../")
    assert '>Madrid este</a>' in p and '>Corredor del Henares</a>' in p and '>Este</a>' not in p


def test_portada_scripts_diferidos():
    from pathlib import Path
    h = Path("docs/index.html").read_text("utf-8")
    # Leaflet ya no va en la portada: app.js lo carga cuando el mapa entra en pantalla
    assert "leaflet" not in h and 'app.js?v=' in h and '" defer></script>\n</body>' in h
    js = Path("docs/app.js").read_text("utf-8")
    assert "IntersectionObserver" in js and "leaflet@1.9.4" in js
