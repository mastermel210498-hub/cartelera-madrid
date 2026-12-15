from cartelera.carteles import generar, svg


def test_svg_determinista_y_escapado():
    t = {"generos": ["Terror"], "estreno": "2026-01-01", "director": ["A & B"], "duracion": 90}
    a = svg("Tom <y> Jerry", t, "x")
    assert a == svg("Tom <y> Jerry", t, "x")
    assert "Tom &lt;y&gt; Jerry" in a and "A &amp; B" in a and "90 min" in a and "2026 · TERROR" in a
    assert "http" not in a.replace("http://www.w3.org/2000/svg", "")  # nada externo


def test_titulo_larguisimo_cabe(tmp_path):
    s = svg("Adolescencia, sexo y muerte en Campamento Miasma y otras historias muy largas", {})
    assert s.count("<text") >= 5
    n = generar(tmp_path, {"a": "Uno", "b": "Dos"}, {})
    assert n == 2 and (tmp_path / "cartel" / "a.svg").exists()
    (tmp_path / "cartel" / "viejo.svg").write_text("x")
    generar(tmp_path, {"a": "Uno"}, {})
    assert not (tmp_path / "cartel" / "viejo.svg").exists() and not (tmp_path / "cartel" / "b.svg").exists()
