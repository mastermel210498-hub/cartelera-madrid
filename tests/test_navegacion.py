from cartelera.sitio import dias_nav, menu, seccion_dia


def test_dias_nav_enlaza_a_las_secciones():
    h = dias_nav(["2026-12-22", "2026-12-23"])
    assert 'href="#d-2026-12-22"' in h and ">Mar 22<" in h and ">Mié 23<" in h
    assert dias_nav(["2026-12-22"]) == ""  # un solo día: no hace falta
    assert seccion_dia("2026-12-22", "x").startswith('<section id="d-2026-12-22">')


def test_menu_relativo_a_la_raiz():
    m = menu("../../")
    assert 'href="../../vose/"' in m and 'href="../../"' in m
