"""Texto propio de las páginas /zona/ (Search Console: «Rastreada: actualmente sin indexar»)."""

from cartelera.textos import resumen_zona


def _s(p, c, t, **kw):
    return {"p": p, "c": c, "t": t, **kw}


def test_resumen_zona_precio_vo_exclusivas():
    de_zona = [{"id": "a", "nombre": "Cine A", "cadena": "X"}, {"id": "b", "nombre": "Cine B", "cadena": "Y"}]
    ses = [_s("p1", "a", "2026-12-21T17:00", pr=5.5, r="Día del espectador"),
           _s("p1", "b", "2026-12-21T22:30", pr=9, v="VOSE"),
           _s("p2", "a", "2026-12-22T11:00", pr=7, pa=1)]
    por_cine = {}
    por_peli = {}
    for s in ses:
        por_cine.setdefault(s["c"], {}).setdefault(s["t"][:10], {}).setdefault(s["p"], []).append(s)
        por_peli.setdefault(s["p"], {}).setdefault(s["t"][:10], {}).setdefault(s["c"], []).append(s)
    por_peli["p2"]["2026-12-22"]["otro"] = []  # p2 también se ve fuera de la zona
    pelis = {"p1": {"titulo": "Uno"}, "p2": {"titulo": "Dos"}}
    h = resumen_zona("la zona sur de Madrid", de_zona, por_cine, por_peli, pelis, lambda p: p == "p2")
    assert "5,50 €" in h and "Cine A" in h            # la más barata: precio exacto, no el aproximado (7)
    assert "VO" in h and "Cine B (1)" in h
    assert "Solo en esta zona" in h and "Uno" in h.split("Solo en esta zona")[1]
    assert "Dos" not in h.split("Solo en esta zona")[1].split("</p>")[0]
    assert "Con niños" in h and "22:30" in h


def test_resumen_zona_vacia():
    assert resumen_zona("x", [{"id": "a", "nombre": "A", "cadena": "X"}], {}, {}, {}) == ""
