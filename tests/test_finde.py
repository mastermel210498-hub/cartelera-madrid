from cartelera import finde


def test_dias_finde():
    assert finde.dias_finde("2026-12-21") == ["2026-12-25", "2026-12-26", "2026-12-27"]  # lunes → próximo finde
    assert finde.dias_finde("2026-12-25") == ["2026-12-25", "2026-12-26", "2026-12-27"]  # viernes
    assert finde.dias_finde("2026-12-27") == ["2026-12-25", "2026-12-26", "2026-12-27"]  # domingo: el actual
    assert finde.rango(["2027-01-29", "2027-01-30", "2027-01-31"]) == "29 al 31 de enero"
    assert finde.rango(["2027-04-30", "2027-05-01", "2027-05-02"]) == "30 de abril al 2 de mayo"


def test_bloques():
    por_peli = {
        "a": {"2026-12-26": {"c1": [{"t": "2026-12-26T12:00", "v": "VOSE", "pr": 6.5}, {"t": "2026-12-26T20:00"}]}},
        "b": {"2026-12-27": {"c2": [{"t": "2026-12-27T18:00", "e": ["Coloquio"], "pr": 9.0}]}},
        "c": {"2026-12-22": {"c1": [{"t": "2026-12-22T18:00"}]}},  # entre semana: fuera
    }
    pelis = {k: {"titulo": k.upper()} for k in "abc"}
    cines = {"c1": {"nombre": "Uno"}, "c2": {"nombre": "Dos"}}
    b = finde.bloques("2026-12-21", ["2026-12-22", "2026-12-26", "2026-12-27"], por_peli, pelis, cines, {},
                      ["b"], lambda pid: pid == "a")
    assert b["n_pelis"] == 2 and b["n_pases"] == 3 and b["n_cines"] == 2 and b["n_estrenos"] == 1
    assert b["finde_top"].index(">A<") < b["finde_top"].index(">B<")
    assert "Uno" in b["finde_vose"] and "C<" not in b["finde_top"]
    assert ">A<" in b["finde_ninos"] and "domingo 18:00" in b["finde_especiales"]
    assert "6,50 €" in b["finde_baratos"] and "9 €" in b["finde_baratos"]
    assert finde.bloques("2026-12-21", ["2026-12-22"], por_peli, pelis, cines, {}, [], lambda p: False) == {}
