import json

from cartelera import especiales as esp


def test_categoria():
    assert esp.categoria("Ópera y zarzuela") == "opera-ballet"
    assert esp.categoria("Sesión TETA (con bebés)") == "con-bebes"
    assert esp.categoria("Ciclo Wilder Cinema") == "ciclos"  # nombres de ciclo de cada cine
    assert esp.categorias(["Coloquio", "Animario 2026"]) == {"coloquios", "ciclos"}


def test_actualizar_guarda_y_poda(tmp_path):
    (tmp_path / "especiales.json").write_text(json.dumps([
        {"t": "2025-01-01T20:00", "c": "x", "p": "vieja", "n": "Vieja", "e": ["Coloquio"]},
        {"t": "2026-12-01T20:00", "c": "x", "p": "a", "n": "A", "e": ["Coloquio"]}]))
    ses = [{"t": "2026-12-22T19:00", "c": "y", "p": "b", "e": ["Ópera y zarzuela"]},
           {"t": "2026-12-22T21:00", "c": "y", "p": "c"},  # sin evento: no se guarda
           {"t": "2026-12-01T20:00", "c": "x", "p": "a", "e": ["Coloquio", "Presentación"]}]
    h = esp.actualizar(tmp_path, ses, {"b": "Tosca"}, "2026-12-21")
    assert [x["p"] for x in h] == ["a", "b"]
    assert h[0]["e"] == ["Coloquio", "Presentación"] and h[1]["n"] == "Tosca"


def test_tabla_y_resumen():
    cines = {"m": {"nombre": "MK2"}, "o": {"nombre": "Ocine"}}
    h = [{"t": f"2026-12-{d:02d}T16:00", "c": "m", "p": "x", "n": "Tosca", "e": ["Ópera y zarzuela"]} for d in (6, 13, 20)]
    h += [{"t": "2026-12-10T20:15", "c": "o", "p": "y", "n": "Rieu", "e": ["Concierto"]}]
    t = esp.tabla_cines(h, cines)
    assert t.index("MK2") < t.index("Ocine") and "domingos, hacia las 16:00<br><small>Última o próxima: 20 de diciembre" in t and "días variables" in t
    assert "Desde el 6 de diciembre hemos visto <strong>4 sesiones</strong>" in esp.resumen(h, "2026-12-21")
    assert "Tosca" in esp.titulos_recientes(h, "2026-12-21") and esp.titulos_recientes(h, "2026-12-01") == ""
    assert esp.indexable(h * 2, []) and not esp.indexable(h, [])


def test_jsonld_eventos():
    ev = esp.jsonld_eventos([{"t": "2027-07-01T20:00", "c": "m", "p": "x", "e": ["Concierto"],
                              "u": "https://cine/compra", "pr": 15.0}],
                            {"m": {"nombre": "MK2", "localidad": "Alcobendas", "lat": 40.5, "lon": -3.6}},
                            {"x": {"titulo": "Rieu"}}, "carteleramadrid.es")[0]
    assert ev["@type"] == "ScreeningEvent" and ev["startDate"] == "2027-07-01T20:00:00+02:00"  # verano
    assert ev["location"]["address"]["addressLocality"] == "Alcobendas"
    assert ev["offers"]["price"] == 15.0 and ev["name"] == "Rieu (Concierto)"
