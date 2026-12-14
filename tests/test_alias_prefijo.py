"""Duplicados donde una variante no tiene ficha de TMDB: se pega a la que sí la tiene por prefijo."""

from collections import Counter
from datetime import date

from cartelera.alias import detectar
from cartelera.normalize import limpiar_titulo


def test_variante_sin_tmdb_se_fusiona_por_prefijo():
    tmdb = {
        "oro-sin-ley": {"id": 1}, "oro-sin-ley-el-peso-de-la-libertad": {"no": "2026-12-14"},
        "vengadores-doomsday": {"id": 2}, "vengadores-doomsday-infinity-vision": {"no": "2026-12-14"},
        "up": {"id": 3}, "up-y-away-corto": {"no": "2026-12-14"},  # prefijo de 1 palabra: no
        "otra-peli": {"no": "2026-12-14"},
    }
    a = detectar(tmdb, Counter({"oro-sin-ley-el-peso-de-la-libertad": 4}), {}, {}, date(2026, 12, 14))
    assert {k: v["a"] for k, v in a.items()} == {
        "oro-sin-ley-el-peso-de-la-libertad": "oro-sin-ley",
        "vengadores-doomsday-infinity-vision": "vengadores-doomsday",
    }


def test_prefijo_que_ya_es_alias_va_al_canonico():
    tmdb = {"dune-parte-dos": {"id": 5}, "dune-parte-2": {"id": 5}, "dune-parte-2-imax-especial": {"no": "x"}}
    hist = {"dune-parte-dos": {"primera": "2026-01-01"}, "dune-parte-2": {"primera": "2026-02-01"}}
    a = detectar(tmdb, Counter(), hist, {}, date(2026, 12, 14))
    assert a["dune-parte-2-imax-especial"]["a"] == "dune-parte-dos"


def test_infinity_vision_es_formato():
    t = limpiar_titulo("Vengadores: Doomsday (Infinity Visión)")
    assert t.slug == "vengadores-doomsday" and t.formatos == ["Infinity Visión"]
