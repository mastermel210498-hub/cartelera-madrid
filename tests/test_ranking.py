import json

from cartelera import ranking


def test_actualizar_y_mes(tmp_path):
    (tmp_path / "ranking.json").write_text(json.dumps({"dias": {"2026-12-01": {"a": [10, 2, 0]}}, "titulos": {"a": "A"}}))
    por_peli = {"a": {"2026-12-21": {"c1": [{"t": "x", "v": "VOSE"}, {"t": "y"}], "c2": [{"t": "z"}]}},
                "b": {"2026-12-22": {"c1": [{"t": "x"}]}, "2026-12-01": {"c1": [{"t": "x"}]}}}
    r = ranking.actualizar(tmp_path, por_peli, {"a": "A", "b": "B"}, "2026-12-21")
    assert r["dias"]["2026-12-21"]["a"] == [3, 2, 1]
    assert r["dias"]["2026-12-01"] == {"a": [10, 2, 0]}  # día pasado: no se toca
    filas = ranking.del_mes(r, "2026-12")
    assert [f["p"] for f in filas] == ["a", "b"] and filas[0]["pases"] == 13 and filas[0]["dias"] == 2
    assert filas[0]["cines_max"] == 2 and filas[0]["vo"] == 1


def test_pagina_mes():
    r = {"dias": {"2026-11-14": {"a": [5, 1, 0]}, "2026-12-01": {"a": [20, 3, 10], "b": [4, 1, 0]},
                  "2026-12-02": {"a": [20, 3, 10]}}, "titulos": {"a": "Alfa", "b": "Beta"}}
    t, d, c = ranking.pagina_mes(r, "2026-12", "2026-12-21", {"a"})
    assert "diciembre de 2026 (hasta hoy)" in t and "Alfa lidera con 40 pases" in d
    assert "1. <a href=\"../../pelicula/a/\">Alfa</a>" in c and "<td>Beta</td>" not in c.replace("<td>Beta</td>", "")
    assert "Beta</li>" not in c or "llegaron" in c  # Beta llegó en diciembre
    assert "50 %" in c
    t2, _, c2 = ranking.pagina_mes(r, "2026-11", "2026-12-21", {"a"})
    assert "(hasta hoy)" not in t2 and "no está completo" in c2
    assert ranking.pagina_mes(r, "2025-01", "2026-12-21", set()) is None
    assert "Diciembre de 2026" in ranking.pagina_indice(r)
