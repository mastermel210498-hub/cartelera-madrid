"""Duplicados por TMDB, consultas limpias y texto propio de las fichas (contenido de valor para Google/AdSense)."""

from collections import Counter
from datetime import date

from cartelera.alias import aplicar, detectar, resolver
from cartelera.textos import resumen_cine, resumen_peli
from cartelera.tmdb import FORZADOS, anio, consulta


def test_consulta_quita_colas_de_cartelera():
    assert consulta("The Holiday (Vacaciones) - Reestreno") == "The Holiday (Vacaciones)"
    assert consulta("Spider-Man: Brand New Day (Re)") == "Spider-Man: Brand New Day"
    assert consulta("The Holiday (Vacaciones) 20 aniversario") == "The Holiday (Vacaciones)"
    assert consulta("Amores perros (VOSE)") == "Amores perros"
    assert consulta("Primavera (2026)") == "Primavera" and anio("Primavera (2026)") == 2026
    # el año solo se quita entre paréntesis; títulos que son números se quedan
    assert consulta("Blade Runner 2049") == "Blade Runner 2049" and consulta("1917") == "1917"
    assert FORZADOS["la-tumba-de-las-luciernagas"] == 12477


def test_alias_mismo_tmdb_fusiona_y_conserva_la_url_mas_antigua():
    tmdb = {"wildwood": {"id": 7}, "wildwood-el-bosque-salvaje": {"id": 7}, "otra": {"id": 8}}
    hist = {"wildwood": {"primera": "2026-10-22"}, "wildwood-el-bosque-salvaje": {"primera": "2026-11-30"}}
    alias = detectar(tmdb, Counter({"wildwood-el-bosque-salvaje": 20, "wildwood": 3}), hist, {}, date(2026, 12, 14))
    assert alias == {"wildwood-el-bosque-salvaje": {"a": "wildwood", "visto": "2026-12-14"}}
    assert resolver("wildwood-el-bosque-salvaje", alias) == "wildwood"
    pel = [{"id": "wildwood", "titulo": "Wildwood"},
           {"id": "wildwood-el-bosque-salvaje", "titulo": "Wildwood (El bosque salvaje)", "poster": "x"}]
    ses = [{"p": "wildwood", "c": "a", "t": "2026-12-14T18:00"},
           {"p": "wildwood-el-bosque-salvaje", "c": "a", "t": "2026-12-14T18:00"},  # mismo pase: fuera
           {"p": "wildwood-el-bosque-salvaje", "c": "b", "t": "2026-12-14T20:00"}]
    p2, s2 = aplicar(pel, ses, alias)
    assert p2 == [{"id": "wildwood", "titulo": "Wildwood (El bosque salvaje)", "poster": "x"}]
    assert [(s["p"], s["c"]) for s in s2] == [("wildwood", "a"), ("wildwood", "b")]


def _datos():
    cines = {"a": {"id": "a", "nombre": "Cine A", "lat": 40.42, "lon": -3.70, "zona": "centro"},
             "b": {"id": "b", "nombre": "Cine B", "lat": 40.43, "lon": -3.70, "zona": "norte"}}
    pelis = {"x": {"titulo": "Peli X"}, "y": {"titulo": "Peli Y"}}
    tmdb = {"x": {"generos": ["Drama"]}, "y": {"generos": ["Drama", "Comedia"]}}
    por_cine = {"a": {"2026-12-14": {"x": [{"p": "x", "t": "2026-12-14T11:00", "v": "VOSE", "pr": 5.5, "px": 1,
                                            "r": "Matinal"},
                                           {"p": "x", "t": "2026-12-14T22:00", "v": "VOSE", "pr": 9}],
                                     "y": [{"p": "y", "t": "2026-12-14T18:00", "s": "2"}]}},
                "b": {"2026-12-15": {"x": [{"p": "x", "t": "2026-12-15T20:00"}]}}}
    por_peli = {"x": {"2026-12-14": {"a": por_cine["a"]["2026-12-14"]["x"]}, "2026-12-15": {"b": por_cine["b"]["2026-12-15"]["x"]}},
                "y": {"2026-12-14": {"a": por_cine["a"]["2026-12-14"]["y"]}}}
    return cines, pelis, tmdb, por_cine, por_peli


def test_resumen_cine_con_datos_de_la_semana():
    cines, pelis, tmdb, por_cine, por_peli = _datos()
    h = resumen_cine("a", cines["a"], por_cine["a"], por_peli, pelis, tmdb)
    assert "2 películas en 3 sesiones" in h and "67 % de los pases (2)" in h
    assert "matinales desde las 11:00" in h and "Solo aquí" in h and "Peli Y" in h


def test_resumen_peli_vose_precio_y_parecidas():
    cines, pelis, tmdb, por_cine, por_peli = _datos()
    h = resumen_peli("x", por_peli["x"], cines, pelis, tmdb, por_peli)
    assert "3 sesiones" in h and "2 cines" in h and "VOSE/VO) la puedes ver en Cine A" in h
    assert "5,50 € en Cine A (Matinal)" in h and "2 zonas" in h and 'pelicula/y/' in h


def test_alias_prefiere_slug_sin_cola_y_corrige_eleccion_vieja():
    tmdb = {k: {"id": 1581} for k in ("the-holiday", "the-holiday-vacaciones", "the-holiday-vacaciones-re",
                                      "the-holiday-vacaciones-reestreno", "the-holiday-vacaciones-20-aniversario")}
    hist = {k: {"primera": "2026-12-11"} for k in tmdb}
    malo = {"the-holiday": {"a": "the-holiday-vacaciones-re", "visto": "2026-12-14"},
            "vieja": {"a": "otra", "visto": "2026-12-01"}}
    ses = Counter({"the-holiday-vacaciones-re": 50, "the-holiday": 20, "the-holiday-vacaciones": 30})
    a = detectar(tmdb, ses, hist, malo, date(2026, 12, 14))
    assert {resolver(k, a) for k in tmdb} == {"the-holiday-vacaciones"}
    assert "the-holiday-vacaciones" not in a and a["vieja"]["a"] == "otra"


def test_mejor_titulo_de_las_variantes():
    from cartelera.alias import mejor_titulo
    assert mejor_titulo(["The holiday", "The Holiday (Vacaciones)(re)", "The Holiday (Vacaciones)",
                         "The Holiday (Vacaciones) (20 Aniversario)"]) == "The Holiday (Vacaciones)"
    assert mejor_titulo(["Primavera", "Primavera (2026)"]) == "Primavera"
    assert mejor_titulo(["The Holiday (Vacaciones)(re)"]) == "The Holiday (Vacaciones)"


def test_markdown_de_guias():
    from cartelera.guias import markdown
    h = markdown("<!-- nota -->\n## Título\n\nUn **párrafo** con [enlace](/vose/) y [fuera](https://x.es).\n\n"
                 "- uno\n- dos\n\n{{tabla}}\n\n{{no_existe}}\n", {"tabla": "<table></table>"}, "../")
    assert "nota" not in h and "<h3>Título</h3>" in h and "<strong>párrafo</strong>" in h
    assert 'href="../vose/"' in h and 'href="https://x.es" rel="noopener"' in h
    assert "<ul><li>uno</li><li>dos</li></ul>" in h and "<table></table>" in h and "{{" not in h


def test_guias_del_repo_usan_bloques_que_existen():
    import re
    from pathlib import Path
    usados = {m for f in Path("contenido").glob("*.md") for m in re.findall(r"\{\{\s*([\w-]+)\s*\}\}", re.sub(r"<!--.*?-->", "", f.read_text("utf-8"), flags=re.S))}
    assert usados <= {"tabla_cines_vose", "tabla_rebajas", "estrenos_destacados", "cines_por_zona",
                      "tabla_infantil", "proximos_festivos", "dias_navidad", "pelis_navidad"}
