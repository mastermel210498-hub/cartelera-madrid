"""Plan B de fichas con Wikidata. Los datos de prueba son recortes de respuestas reales (21-dic-2026)."""
import json
from datetime import date

from cartelera import wikidata as wd

HOY = date(2026, 12, 21)
FILTRO = "|".join(f"P31={c}" for c in wd.CLASES_PELI)


def _v(x):
    return {"rank": "normal", "mainsnak": {"snaktype": "value", "datavalue": {"value": x}}}


def _item(q):
    return _v({"entity-type": "item", "id": q})


def _fecha(t, prec=11, rank="normal"):
    c = _v({"time": t, "precision": prec})
    c["rank"] = rank
    return c


def ent(es=None, en=None, p31=("Q11424",), fechas=(), dur=None, titulo=None, dirs=(), cast=(), gen=(), tmdb=None):
    labels = {k: {"language": k, "value": v} for k, v in (("es", es), ("en", en)) if v}
    cl = {"P31": [_item(q) for q in p31], "P577": [_fecha(*f) if isinstance(f, tuple) else _fecha(f) for f in fechas],
          "P57": [_item(q) for q in dirs], "P161": [_item(q) for q in cast], "P136": [_item(q) for q in gen]}
    if dur:
        cl["P2047"] = [_v({"amount": f"+{dur}", "unit": wd.MINUTO})]
    if titulo:
        cl["P1476"] = [_v({"text": titulo, "language": "es"})]
    if tmdb:
        cl["P4947"] = [_v(str(tmdb))]
    return {"labels": labels, "claims": {k: v for k, v in cl.items() if v}}


NOMBRES = {"Q1": "drama", "Q2": "cine de suspenso", "Q3": "drama policíaco", "Q4": "película de animación",
           "Q5": "cine familiar", "Q6": "cine de comedia", "Q10": "Dani de la Orden", "Q11": "Eduard Fernández",
           "Q12": "Actriz Dos"}
ENTS = {
    # El director (2026): llega por el id de TMDB
    "Q138940004": ent("El director", "The Editor", fechas=["+2026-11-27T00:00:00Z"], dur=101, titulo="El director",
                      dirs=["Q10"], cast=["Q11", "Q12"], gen=["Q1", "Q3", "Q2"], tmdb=1550356),
    # Hermanas: solo homónimas antiguas → ninguna
    "Q5740455": ent("Hermanas", fechas=["+2005-01-01T00:00:00Z"]),
    "Q7882062": ent("Un novio para dos hermanas", fechas=["+1966-01-01T00:00:00Z"]),
    # Oca (2025, solo con el año) entre resultados que no se parecen
    "Q304074": ent("En el nombre del padre", fechas=["+1993-01-01T00:00:00Z"]),
    "Q138661308": ent("Oca", fechas=[("+2025-00-00T00:00:00Z", 9)], titulo="Oca", gen=["Q6"]),
    # La invitación (película de 2026): la coletilla no cuenta
    "Q134083296": ent("La invitación (película de 2026)", "The Invite", fechas=["+2026-01-24T00:00:00Z"]),
    "Q21006784": ent("La invitación", fechas=["+1982-01-01T00:00:00Z"]),
    # Qué bello es vivir: clásico, se acepta porque la cartelera lo marca como reestreno
    "Q204191": ent("¡Qué bello es vivir!", "It's a Wonderful Life", fechas=["+1946-12-20T00:00:00Z"],
                   gen=["Q1", "Q5"]),
    # Un objeto que no es una película
    "Q66363250": ent("El director", p31=("Q7725634",), fechas=["+2019-01-01T00:00:00Z"]),
}
BUSQ = {
    "haswbstatement:P4947=1550356": ["Q138940004"],
    f"Hermanas haswbstatement:{FILTRO}": ["Q5740455", "Q7882062"],
    f"Oca haswbstatement:{FILTRO}": ["Q304074", "Q138661308"],
    f"La invitación haswbstatement:{FILTRO}": ["Q21006784", "Q134083296"],
    f"¡Qué bello es vivir! haswbstatement:{FILTRO}": ["Q204191"],
    f"Nada que ver haswbstatement:{FILTRO}": [],
}


NUEVOS: dict = {}  # búsquedas con srsort=create_timestamp_desc


class Resp:
    def __init__(self, d):
        self.d = d

    def raise_for_status(self):
        pass

    def json(self):
        return self.d


class Cliente:
    def __init__(self):
        self.llamadas = []

    def get(self, url, params):
        self.llamadas.append(params)
        if params["action"] == "query":
            fuente = NUEVOS if params.get("srsort") else BUSQ
            return Resp({"query": {"search": [{"title": q} for q in fuente.get(params["srsearch"], [])[:params["srlimit"]]]}})
        ids = params["ids"].split("|")
        if params["props"] == "labels":
            return Resp({"entities": {q: {"labels": {"es": {"value": NOMBRES[q]}}} if q in NOMBRES else {"missing": ""}
                                      for q in ids}})
        return Resp({"entities": {q: ENTS[q] for q in ids if q in ENTS}})


def test_generos():
    assert wd.generos(["drama policíaco", "cine de suspenso", "drama"]) == ["Drama", "Crimen", "Suspense"]
    assert wd.generos(["película de animación", "cine familiar", "cine de comedia"]) == ["Animación", "Comedia", "Familia"]
    assert wd.generos(["cine navideño", "neo-noir"]) == ["Crimen"]


def test_estreno_y_duracion():
    e = ENTS["Q138661308"]
    assert wd.estreno(e) == "2025-01-01" and wd.duracion(e) is None
    pref = ent(fechas=["+1999-05-05T00:00:00Z", ("+2010-12-03T00:00:00Z", 11, "preferred")])
    assert wd.estreno(pref) == "2010-12-03"
    assert wd.duracion(ENTS["Q138940004"]) == 101


def test_ficha():
    f = wd.ficha("Q138940004", ENTS["Q138940004"], {q: {"labels": {"es": {"value": v}}} for q, v in NOMBRES.items()})
    assert f == {"id": "Q138940004", "original": "El director", "generos": ["Drama", "Crimen", "Suspense"],
                 "director": ["Dani de la Orden"], "reparto": ["Eduard Fernández", "Actriz Dos"],
                 "estreno": "2026-11-27", "duracion": 101, "url": "https://www.wikidata.org/wiki/Q138940004",
                 "fuente": "wikidata"}


def test_completar():
    cache = {
        "el-director": {"id": 1550356, "titulo": "El director", "generos": ["Drama"], "nota": 7.1},  # de TMDB
        "hermanas": {"id": 1498915, "generos": ["Drama"]},  # de TMDB, sin elemento en Wikidata
        "vieja": {"id": 12, "generos": ["Drama"]},  # de TMDB y ya fuera de cartelera
    }
    BUSQ["haswbstatement:P4947=1498915"] = []
    pelis = [{"id": "el-director", "titulo": "El director"}, {"id": "hermanas", "titulo": "Hermanas"},
             {"id": "oca", "titulo": "Oca"}, {"id": "la-invitacion", "titulo": "La invitación"},
             {"id": "que-bello", "titulo": "¡Qué bello es vivir! (Reestreno)"},
             {"id": "nada", "titulo": "Nada que ver"}]
    r = wd.completar(cache, pelis, Cliente(), HOY)
    assert cache["el-director"]["id"] == "Q138940004" and "nota" not in cache["el-director"]
    assert cache["el-director"]["director"] == ["Dani de la Orden"]
    assert cache["hermanas"] == {"no": "2026-12-21", "q": "Hermanas", "fuente": "wikidata"}  # sin la de 2005
    assert cache["oca"]["id"] == "Q138661308" and cache["oca"]["generos"] == ["Comedia"]
    assert cache["la-invitacion"]["id"] == "Q134083296"
    assert cache["que-bello"]["id"] == "Q204191"
    assert cache["nada"]["fuente"] == "wikidata" and "id" not in cache["nada"]
    assert cache["vieja"] == {"no": "2026-12-21", "q": "", "fuente": "wikidata"}  # nada de TMDB publicado
    assert r == {"wd_nuevos": 4, "wd_fallos": 0}
    assert not any(isinstance(v, dict) and isinstance(v.get("id"), int) for v in cache.values())

    # Segundo run: lo que ya es de Wikidata no se vuelve a pedir
    c2 = Cliente()
    wd.completar(cache, pelis, c2, HOY)
    assert c2.llamadas == []


def test_enriquecer_con_wikidata(tmp_path):
    from cartelera.tmdb import enriquecer
    (tmp_path / "dias").mkdir()
    (tmp_path / "dias" / "2026-12-21.json").write_text(json.dumps([{"p": "oca", "c": "x", "t": "2026-12-21T18:00"}]))
    (tmp_path / "index.json").write_text(json.dumps({"peliculas": [{"id": "oca", "titulo": "Oca"}]}))
    (tmp_path / "tmdb.json").write_text(json.dumps({"oca": {"id": 1300610, "generos": ["Drama"]}}))
    BUSQ["haswbstatement:P4947=1300610"] = ["Q138661308"]
    r = enriquecer(tmp_path, token="no-se-usa", fuente="wikidata", cliente_wd=Cliente())
    assert r["fuente"] == "wikidata" and r["tmdb_con_ficha"] == 1 and r["token"] is False
    t = json.loads((tmp_path / "tmdb.json").read_text())
    assert t["oca"]["id"] == "Q138661308"
    assert json.loads((tmp_path / "index.json").read_text())["peliculas"][0]["generos"] == ["Comedia"]


def test_atribucion(monkeypatch):
    from cartelera.sitio import atribucion_fichas
    monkeypatch.setenv("FICHAS", "wikidata")
    assert "Wikidata" in atribucion_fichas() and "TMDB" not in atribucion_fichas()
    monkeypatch.delenv("FICHAS")
    assert "TMDB" in atribucion_fichas()


def test_probar_no_escribe(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps({"peliculas": [{"id": "oca", "titulo": "Oca"}]}))
    (tmp_path / "tmdb.json").write_text(json.dumps({"oca": {"id": 1300610}}))
    BUSQ["haswbstatement:P4947=1300610"] = ["Q138661308"]
    md = wd.probar(tmp_path, Cliente())
    assert "1 de 1 películas con ficha (con TMDB: 1)" in md and "Q138661308" in md and "| Comedia |" in md
    assert json.loads((tmp_path / "tmdb.json").read_text()) == {"oca": {"id": 1300610}}


def test_recientes_y_director():
    # «Hermanas» de 2026 solo sale ordenando por recientes; «Los que se quedan» de Payne (2025 aquí,
    # dentro de la ventana) no vale porque la ficha de TMDB dice otro director
    ENTS["Q141005281"] = ent("Hermanas", fechas=[("+2026-00-00T00:00:00Z", 9)], gen=["Q1"])
    ENTS["Q112114745"] = ent("Los que se quedan", "The Holdovers", fechas=["+2025-11-10T00:00:00Z"], dirs=["Q20"])
    NOMBRES["Q20"] = "Alexander Payne"
    NUEVOS[f"Hermanas haswbstatement:{FILTRO}"] = ["Q141005281"]
    BUSQ[f"Los que se quedan haswbstatement:{FILTRO}"] = ["Q112114745"]
    BUSQ["haswbstatement:P4947=1556887"] = []
    BUSQ["haswbstatement:P4947=1719517"] = []
    cache = {"hermanas": {"id": 1556887, "director": ["Ione Hernández"]},
             "los-que-se-quedan": {"id": 1719517, "director": ["Aldo M. V. Gallardo"]}}
    wd.completar(cache, [{"id": "hermanas", "titulo": "Hermanas"},
                         {"id": "los-que-se-quedan", "titulo": "Los que se quedan"}], Cliente(), HOY)
    assert cache["hermanas"]["id"] == "Q141005281"  # sin director en Wikidata: no se puede comprobar, vale
    assert "id" not in cache["los-que-se-quedan"]


def test_epico_no_es_historia():
    assert wd.generos(["cine épico", "cine de ciencia ficción"]) == ["Ciencia ficción"]
