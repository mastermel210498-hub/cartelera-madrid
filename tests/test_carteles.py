import re

from cartelera.carteles import CAJA_W, IMPRENTA, _ancho, _maqueta, generar, svg


def test_svg_determinista_escapado_y_sin_externos():
    t = {"generos": ["Terror"], "estreno": "2026-01-01", "director": ["A & B"], "duracion": 90}
    a = svg("Tom <y> Jerry", t, "x")
    assert a == svg("Tom <y> Jerry", t, "x")
    assert 'aria-label="Cartel de Tom &lt;y&gt; Jerry"' in a
    assert IMPRENTA["terror"][0] in a  # papel del género
    assert "http" not in a.replace("http://www.w3.org/2000/svg", "")  # nada externo (ni fuentes)
    assert "<text" not in a  # las letras van como trazos


def test_maqueta_llena_el_ancho_y_no_deja_articulos_solos():
    for titulo in ["Charlie el superperro", "La oveja Shaun: Misión calabaza", "El director",
                   "Adolescencia, sexo y muerte en Campamento Miasma y otras historias muy largas"]:
        lineas = _maqueta(titulo)
        for texto, escala in lineas:
            assert _ancho(texto) * escala <= CAJA_W + 0.5
            if len(lineas) > 1:
                assert texto.split()[0].lower() not in {"el", "la"} or len(texto.split()) > 1
    assert [ln for ln, _ in _maqueta("La oveja Shaun: Misión calabaza")][0].endswith(":")


def test_nombres_que_no_caben_en_la_fuente_se_omiten():
    s = svg("Hechizo", {"director": ["Jason Hand", "ส ส"]}, "h")
    assert s == svg("Hechizo", {"director": ["Jason Hand"]}, "h")


def test_generar_borra_los_viejos_y_escribe_la_fuente(tmp_path):
    n = generar(tmp_path, {"a": "Uno", "b": "Dos"}, {})
    assert n == 2 and (tmp_path / "cartel" / "a.svg").exists() and (tmp_path / "fuentes" / "anton.woff").exists()
    (tmp_path / "cartel" / "viejo.svg").write_text("x")
    generar(tmp_path, {"a": "Uno"}, {})
    assert not (tmp_path / "cartel" / "viejo.svg").exists() and not (tmp_path / "cartel" / "b.svg").exists()
    assert len(re.findall(r"<path", (tmp_path / "cartel" / "a.svg").read_text())) >= 3


def test_png_compartir():
    from io import BytesIO

    from PIL import Image

    from cartelera.carteles import png_compartir
    b = png_compartir("Dune: Parte tres", {"generos": ["Ciencia ficción"], "director": ["Denis Villeneuve"]}, "dune")
    assert b == png_compartir("Dune: Parte tres", {"generos": ["Ciencia ficción"], "director": ["Denis Villeneuve"]}, "dune")
    im = Image.open(BytesIO(b))
    assert im.size == (1200, 630) and im.getpixel((5, 5)) == (13, 22, 64)  # papel de ciencia ficción (#0d1640)
