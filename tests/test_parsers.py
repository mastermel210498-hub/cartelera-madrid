"""Tests de los parsers con HTML de ejemplo (calcado de las webs reales, nov-2026).

Si una web cambia, guarda su HTML con `cartelera --debug-html debug/`, copia el
fichero aquí y ajusta el parser hasta que el test vuelva a pasar.
"""

from datetime import date, datetime
from pathlib import Path

import pytest

from cartelera.chains import cinesa, kinepolis, mk2, ocine, odeon, renoir, verdi
from cartelera.cines import POR_ID

FX = Path(__file__).parent / "fixtures"


def html(name: str) -> str:
    return (FX / name).read_text(encoding="utf-8")


def test_odeon_listado():
    pelis = odeon.parse_listado(html("odeon_listado.html"), "https://odeonmulticines.com/x")
    assert [p["titulo"] for p in pelis] == ["HECHIZO: BIENVENIDOS A HEXE", "LA BOLA NEGRA"]
    assert pelis[0]["poster"].endswith("width=230")  # la mayor del srcset
    assert pelis[1]["url"].startswith("https://odeonmulticines.com/")


def test_odeon_ficha_jsonld():
    s = odeon.parse_ficha(html("odeon_ficha.html"), POR_ID["odeon-alcala-norte"], "poster.jpg")
    assert len(s) == 2
    assert s[0].inicio == datetime(2026, 11, 27, 16, 0)
    assert s[0].titulo == "HECHIZO: BIENVENIDOS A HEXE"
    assert s[0].duracion_min == 110
    assert s[0].formatos == ["Láser", "CINITY"]
    assert s[1].inicio.hour == 22


def test_verdi():
    pelis = verdi.parse_portada(html("verdi_portada.html"))
    assert {p["titulo"] for p in pelis} == {"Arriba Tutto", "Hamnet"}
    s = verdi.parse_eventos(html("verdi_portada.html"), POR_ID["verdi-madrid"])
    assert [x.version for x in s] == ["Castellano", "VOSE"]
    assert s[1].inicio == datetime(2026, 11, 14, 20, 15)


def test_verdi_ficha_real_con_referencias_id():
    # Ficha real (nov-2026): workPresented = {"@id": ...} sin nombre
    s = verdi.parse_eventos(html("verdi_ficha_real.html"), POR_ID["verdi-madrid"], None, "La bola negra")
    assert len(s) > 5
    assert {x.titulo for x in s} == {"La bola negra"}
    assert s[0].duracion_min == 159


def test_renoir_solo_bloque_escritorio():
    s = renoir.parse_dia(html("renoir_dia.html"), POR_ID["renoir-retiro"], date(2026, 11, 14))
    assert len(s) == 3  # no duplica el bloque md
    assert s[0].sala == "04" and s[0].duracion_min == 155
    assert s[0].version == "Castellano"  # "Versión Original Castellano" = peli española
    assert s[2].version == "VOSE" and s[2].inicio == datetime(2026, 11, 14, 22, 30)


def test_mk2_dias_y_poster():
    s = mk2.parse_cartelera(html("mk2_cartelera.html"), POR_ID["mk2-palacio-de-hielo"],
                            date(2026, 12, 20))
    assert len(s) == 4
    assert s[0].inicio == datetime(2026, 12, 20, 15, 45)
    assert s[0].poster == "https://www.mk2palaciodehielo.es/data/fotos/jpg004on.jpg"
    assert s[2].inicio.date() == date(2026, 12, 21)  # "Mañana"
    assert s[3].inicio.date() == date(2027, 1, 3)  # cruce de año


def test_kinepolis_filtra_madrid_y_convierte_utc():
    s = kinepolis.parse_programa(html("kinepolis.html"))
    assert {x.cine_id for x in s} == {"kinepolis-ciudad-de-la-imagen", "kinepolis-diversia"}
    imax = next(x for x in s if "IMAX" in x.formatos)
    assert imax.version == "VOSE" and imax.inicio == datetime(2026, 11, 14, 19, 0)
    d4 = next(x for x in s if x.cine_id == "kinepolis-diversia")
    assert set(d4.formatos) == {"3D", "4DX"} and d4.version == "Castellano"
    assert d4.poster == "https://cdn.kinepolis.es/ES/p.jpg"
    golfa = next(x for x in s if x.titulo == "Toni Pons")
    assert golfa.inicio == datetime(2026, 11, 15, 0, 30)  # 23:30 UTC → 00:30 Madrid


def test_cinesa():
    s = cinesa.parse_pagina(html("cinesa_cine.html"), POR_ID["cinesa-proyecciones"])
    assert len(s) == 2
    assert s[0].inicio == datetime(2026, 11, 14, 16, 0) and s[0].sala == "1"
    assert s[1].version == "VOSE"
    assert s[0].url == "https://www.cinesa.es/compra/butacas/?showtimeId=018-44427"


def test_ocine():
    pelis = ocine.parse_lista(html("ocine_lista.html"))
    assert pelis == [{"id": "10876", "titulo": "Clayface"}, {"id": "11084", "titulo": "La Bola Negra"}]
    s = ocine.parse_detalle(html("ocine_detalle.html"), POR_ID["ocine-urban-xmadrid"],
                            date(2026, 11, 14), "Clayface", "u")
    assert [(x.inicio.hour, x.sala, x.version) for x in s] == [
        (18, "5", None), (22, "5", None), (20, "2", "VOSE")
    ]
    assert ocine.taquilla(POR_ID["ocine-urban-xmadrid"]) == \
        "https://tickets.ocineurbanxmadrid.es/?nocap=1#/"


@pytest.mark.parametrize("raw,titulo,version,formatos", [
    ("WICKED PARTE II ATMOS VOSE", "Wicked parte ii", "VOSE", ["ATMOS"]),
    ("VOSE WICKED PARTE II", "Wicked parte ii", "VOSE", []),
    ("Avatar: Fuego y Ceniza (3D) (VOSE)", "Avatar: Fuego y Ceniza", "VOSE", ["3D"]),
    ("La bola negra (digital)", "La bola negra", None, []),
    ("Voy a pasármelo bien", "Voy a pasármelo bien", None, []),
    ("VOLVER", "Volver", None, []),
    ("Zootrópolis 2 - Sesión relajada", "Zootrópolis 2", None, ["Relajada"]),
    ("ESTRENO DRÁCULA de Luc Besson 129 minutos No recomendada para menores de 16 años",
     "Drácula", None, []),
    ("Bugonia de Yorgos Lanthimos 118 minutos No recomendada para menores de 16 años",
     "Bugonia", None, []),
    ("Wicked: Parte II (Canciones Ingles)", "Wicked: Parte II", None, ["Canciones en VO"]),
    ("El diablo viste de Prada 2", "El diablo viste de Prada 2", None, []),
])
def test_limpiar_titulo(raw, titulo, version, formatos):
    from cartelera.normalize import limpiar_titulo

    r = limpiar_titulo(raw)
    assert (r.titulo, r.version, r.formatos) == (titulo, version, formatos)


def test_unificar_agrupa_y_deduplica():
    from cartelera.models import Sesion
    from cartelera.pipeline import unificar

    t = datetime(2026, 11, 14, 18, 0)
    ses = [
        Sesion(cine_id="a", titulo="DUNE: PARTE TRES", inicio=t, poster="p1"),
        Sesion(cine_id="b", titulo="Dune: Parte tres", inicio=t),
        Sesion(cine_id="b", titulo="Dune: Parte tres", inicio=t),  # duplicada
        Sesion(cine_id="b", titulo="Dune Parte Tres VOSE", inicio=t),
    ]
    pelis, comp = unificar(ses)
    assert [p["id"] for p in pelis] == ["dune-parte-tres"]
    assert pelis[0]["titulo"] == "Dune: Parte tres" and "poster" not in pelis[0]  # sin carteles de terceros
    assert len(comp) == 3 and comp[-1]["v"] == "VOSE"


def test_solo_enlace_fuera_del_run_y_en_el_indice(tmp_path):
    from cartelera.chains import ACTIVAS, CADENAS_LOCALES, EN_ACTIONS, SOLO_ENLACE, SOLO_LOCAL
    from cartelera.pipeline import Resultado, escribir

    assert not {"kinepolis", "odeon"} & set(ACTIVAS)
    # Las cadenas que se scrapean en local (Yelmo, Cinesa...) no las ejecuta Actions
    assert {"yelmo", "cinesa"} <= SOLO_LOCAL and not SOLO_LOCAL & set(EN_ACTIONS)
    idx = escribir(Resultado(), tmp_path)
    enl = [c for c in idx["cines"] if c.get("enlace")]
    # Sin datos, los cines de cadenas locales también salen con enlace
    assert {c["cadena"] for c in enl} == set(SOLO_ENLACE) | CADENAS_LOCALES
    assert all(c.get("web") for c in enl)
    assert [o["cadena"] for o in idx["otras_cadenas"]] == list(SOLO_ENLACE)


@pytest.mark.parametrize("raw,titulo,eventos", [
    ("Sesión Teta: Wild Horse Nine", "Wild Horse Nine", ["Sesión TETA (con bebés)"]),
    ("EL MAL PADRE [PROYECTO VIRIDIANA]", "El mal padre", ["Ciclo Proyecto Viridiana"]),
    ("DERSU UZALA (EL CAZADOR) [WILDER CINEMA]", "Dersu uzala (el cazador)", ["Ciclo Wilder Cinema"]),
    ("Scrooge y los fantasmas de la navidad - Crochet & Cine", "Scrooge y los fantasmas de la navidad",
     ["Crochet & Cine"]),
    ("La bola negra + coloquio con el equipo", "La bola negra", ["Coloquio"]),
    ("Sirat (presentación con Oliver Laxe)", "Sirat", ["Presentación"]),
    ("CLÁSICOS AL DETALLE – TALLER [RENOIR]", "Clásicos al detalle – taller", ["Taller"]),
    ("Ballet El Cascanueces desde The Royal Ballet", "Ballet El Cascanueces desde The Royal Ballet",
     ["Ballet"]),
    ("Rigoletto (Festival Arena at St. Margarethen)", "Rigoletto (Festival Arena at St. Margarethen)",
     ["Ópera y zarzuela", "Festival"]),
    ("Encuentros en la tercera fase", "Encuentros en la tercera fase", []),
])
def test_eventos(raw, titulo, eventos):
    from cartelera.normalize import limpiar_titulo

    r = limpiar_titulo(raw)
    assert (r.titulo, r.eventos) == (titulo, eventos)


def test_evento_agrupa_con_la_peli_normal():
    from cartelera.models import Sesion
    from cartelera.pipeline import unificar

    t = datetime(2026, 11, 14, 12, 0)
    pelis, comp = unificar([
        Sesion(cine_id="verdi-madrid", titulo="Wild Horse Nine", inicio=t),
        Sesion(cine_id="verdi-madrid", titulo="Sesión Teta: Wild Horse Nine", inicio=t),
    ])
    assert [p["id"] for p in pelis] == ["wild-horse-nine"]
    assert comp[1]["e"] == ["Sesión TETA (con bebés)"]


def test_sitio_genera_paginas(tmp_path, monkeypatch):
    import json as _j

    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir
    from cartelera.sitio import generar

    monkeypatch.setenv("ADSENSE_CLIENT", "ca-pub-1234567890")
    hoy = date.today()
    r = Resultado(sesiones=[
        Sesion(cine_id="verdi-madrid", titulo="Sesión Teta: Wild Horse Nine",
               inicio=datetime(hoy.year, hoy.month, hoy.day, 23, 0), url="https://x/1"),
    ], estado={"Verdi": {"ok": True, "sesiones": 1}})
    escribir(r, tmp_path / "data")
    res = generar(tmp_path)
    assert res["peliculas"] == 1
    ficha = (tmp_path / "pelicula" / "wild-horse-nine" / "index.html").read_text()
    # 1 pase y sin TMDB → ficha floja: publicada, pero sin anuncios, noindex y fuera del sitemap
    assert "Wild Horse Nine" in ficha and "Sesión TETA" in ficha and "adsbygoogle" not in ficha
    assert 'content="noindex, follow"' in ficha
    assert (tmp_path / "cine" / "cinesa-proyecciones" / "index.html").exists()  # sólo-enlace
    assert "pub-1234567890, DIRECT" in (tmp_path / "ads.txt").read_text()
    assert "/pelicula/wild-horse-nine/" not in (tmp_path / "sitemap.xml").read_text()
    assert _j.loads((tmp_path / "data" / "sitio.json").read_text())["adsense"] == "ca-pub-1234567890"


def test_tematicas_prerender_y_sin_anuncios_en_legales(tmp_path, monkeypatch):
    import shutil as _sh

    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir
    from cartelera.sitio import generar

    monkeypatch.setenv("ADSENSE_CLIENT", "ca-pub-1")
    _sh.copy(Path(__file__).parent.parent / "docs" / "index.html", tmp_path / "index.html")
    h = date.today()
    r = Resultado(sesiones=[
        Sesion(cine_id="verdi-madrid", titulo="Hamnet", inicio=datetime(h.year, h.month, h.day, 23, 0),
               version="VOSE"),
        Sesion(cine_id="renoir-retiro", titulo="El mal padre + coloquio", inicio=datetime(h.year, h.month, h.day, 23, 30)),
    ], estado={})
    escribir(r, tmp_path / "data")
    generar(tmp_path)
    vose = (tmp_path / "vose" / "index.html").read_text()
    assert "Hamnet" in vose and "El mal padre" not in vose and "adsbygoogle" in vose
    esp = (tmp_path / "especiales" / "index.html").read_text()
    assert "El mal padre" in esp and "Coloquio" in esp
    assert "adsbygoogle" not in (tmp_path / "aviso-legal" / "index.html").read_text()
    assert "adsbygoogle" not in (tmp_path / "cine" / "cinesa-proyecciones" / "index.html").read_text()
    portada = (tmp_path / "index.html").read_text()
    assert 'href="pelicula/hamnet/"' in portada and "<!--/PRERENDER-->" in portada


def test_seo_zonas_historico_estrenos_y_eventos(tmp_path, monkeypatch):
    import json as _j
    import shutil as _sh
    from datetime import timedelta

    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir
    from cartelera.sitio import generar

    _sh.copy(Path(__file__).parent.parent / "docs" / "index.html", tmp_path / "index.html")
    h = date.today()
    ini = datetime(h.year, h.month, h.day, 23, 0)
    # histórico previo: una peli que ya no está, y arranque hace 10 días (para que haya "estrenos")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "historico.json").write_text(_j.dumps({
        "_meta": {"desde": (h - timedelta(days=10)).isoformat()},
        "vieja": {"titulo": "Peli Vieja", "primera": (h - timedelta(days=20)).isoformat(),
                  "ultima": (h - timedelta(days=5)).isoformat()},
        "hamnet": {"titulo": "Hamnet", "primera": (h - timedelta(days=30)).isoformat(),
                   "ultima": (h - timedelta(days=1)).isoformat()},
    }))
    r = Resultado(sesiones=[
        Sesion(cine_id="verdi-madrid", titulo="Hamnet", inicio=ini, version="VOSE", url="https://x/1"),
        Sesion(cine_id="renoir-retiro", titulo="Novedad", inicio=ini),
    ], estado={})
    escribir(r, tmp_path / "data")
    generar(tmp_path)

    centro = (tmp_path / "zona" / "centro" / "index.html").read_text()
    assert "Cines Verdi Madrid" in centro and "Cinesa Proyecciones" in centro  # también los de enlace
    vieja = (tmp_path / "pelicula" / "vieja" / "index.html").read_text()
    assert "ya no está en cartelera" in vieja and "adsbygoogle" not in vieja
    estrenos = (tmp_path / "estrenos" / "index.html").read_text()
    assert "Novedad" in estrenos and "Hamnet" not in estrenos
    ficha = (tmp_path / "pelicula" / "hamnet" / "index.html").read_text()
    assert '"@type": "ScreeningEvent"' in ficha and '"BreadcrumbList"' in ficha
    assert ("+01:00" in ficha) or ("+02:00" in ficha)
    assert "/pelicula/vieja/" not in (tmp_path / "sitemap.xml").read_text()  # noindex
    assert 'content="noindex, follow"' in vieja
    assert 'noindex' in (tmp_path / "aviso-legal" / "index.html").read_text()
    assert "/aviso-legal/" not in (tmp_path / "sitemap.xml").read_text()
    assert 'noindex' in ficha  # un solo pase: ficha floja
    portada = (tmp_path / "index.html").read_text()
    assert '"@type": "ItemList"' in portada
    assert "La cartelera de Madrid esta semana" in portada and "Cómo usar la cartelera" in portada
    assert '<button class="dia" data-dia="' in portada and 'aria-pressed="true"><small>Hoy</small>' in portada
    assert '<button class="chip" data-cadena="Verdi"' in portada  # días y cadenas prerenderizados (CLS)
    sobre = (tmp_path / "sobre" / "index.html").read_text()
    assert "proyecto independiente" in sobre and "No reproducimos carteles ni sinopsis" in sobre


def test_tmdb_eleccion_y_ficha_sin_tocar_carteles(tmp_path):
    import json as _j

    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir
    from cartelera.sitio import generar
    from cartelera.tmdb import elegir, enriquecer

    hoy = date(2026, 11, 16)
    res = [
        {"id": 1, "title": "Hamlet", "original_title": "Hamlet", "release_date": "1948-05-04", "popularity": 5},
        {"id": 2, "title": "Hamnet", "original_title": "Hamnet", "release_date": "2026-01-09", "popularity": 80},
        {"id": 3, "title": "Otra cosa", "original_title": "Nada", "release_date": "2026-01-09", "popularity": 900},
    ]
    assert elegir("HAMNET", res, hoy)["id"] == 2
    assert elegir("Película inexistente", res, hoy) is None

    class Resp:
        def __init__(self, j): self._j = j
        def raise_for_status(self): pass
        def json(self): return self._j

    class Cli:
        def get(self, url, params=None):
            if url == "/search/movie":
                return Resp({"results": res})
            return Resp({"id": 2, "title": "Hamnet", "original_title": "Hamnet", "overview": "Shakespeare y Agnes.",
                         "genres": [{"name": "Drama"}], "release_date": "2026-01-09", "runtime": 125,
                         "vote_average": 7.9, "vote_count": 500, "poster_path": "/p.jpg",
                         "credits": {"crew": [{"job": "Director", "name": "Chloé Zhao"}],
                                     "cast": [{"name": "Jessie Buckley", "order": 0}]}})

    h = date.today()
    r = Resultado(sesiones=[Sesion(cine_id="verdi-madrid", titulo="Hamnet", poster="https://cadena/p.jpg",
                                   inicio=datetime(h.year, h.month, h.day, 23, 0))], estado={})
    escribir(r, tmp_path / "data")
    out = enriquecer(tmp_path / "data", token="x", cliente=Cli())
    assert out["tmdb_con_ficha"] == 1
    idx = _j.loads((tmp_path / "data" / "index.json").read_text())
    assert "poster" not in idx["peliculas"][0]  # ni TMDB ni cadena
    generar(tmp_path)
    ficha = (tmp_path / "pelicula" / "hamnet" / "index.html").read_text()
    assert "Shakespeare y Agnes." not in ficha and "La dirige Chloé Zhao" in ficha and "Jessie Buckley" in ficha
    assert "image.tmdb.org" not in ficha and "cadena/p.jpg" not in ficha and "../../cartel/hamnet.svg" in ficha
    assert (tmp_path / "cartel" / "hamnet.svg").exists() and "no está respaldado ni certificado por TMDB" in ficha
    # sin token: no rompe nada
    assert enriquecer(tmp_path / "data", token="")["token"] is False


def test_yelmo_parsers():
    from datetime import date as _d

    from cartelera.chains.yelmo import a_sesiones, duracion, fecha_chip, slug, version_yelmo
    from cartelera.cines import POR_ID

    hoy = _d(2026, 12, 5)
    assert fecha_chip("Hoy\n5 Dic", hoy) == _d(2026, 12, 5)
    assert fecha_chip("Lunes 7 Dic", hoy) == _d(2026, 12, 7)
    assert fecha_chip("2 Ene", hoy) == _d(2027, 1, 2)
    assert fecha_chip("Fecha", hoy) is None
    assert version_yelmo("Sub esp") == ("VOSE", [])
    assert version_yelmo("Español")[0] is None
    assert duracion("2h 1m") == 121 and duracion("2h") == 120 and duracion(None) is None
    cine = POR_ID["yelmo-ideal"]
    assert slug(cine) == "ideal-madrid"
    filas = [
        {"titulo": "Desposados", "poster": "https://x/p.jpg", "dur": "2h", "cine": "ideal-madrid",
         "etiqueta": "Español", "hora": "17:25"},
        {"titulo": "Club Kid", "poster": None, "dur": "2h 1m", "cine": "ideal-madrid",
         "etiqueta": "Sub esp", "hora": "00:15"},
        {"titulo": "Otra", "poster": None, "dur": None, "cine": "plenilunio-madrid",
         "etiqueta": "Español", "hora": "18:00"},
    ]
    ses = a_sesiones(filas, hoy, cine)
    assert len(ses) == 2  # la de otro cine se descarta
    assert ses[0].version is None and ses[0].duracion_min == 120 and ses[0].inicio.hour == 17
    assert ses[0].poster == "https://x/p.jpg" and ses[0].cine_id == "yelmo-ideal"
    assert ses[1].version == "VOSE" and ses[1].inicio.date() == _d(2026, 12, 6)  # madrugada


def test_versiones_mk2_y_verdi():
    from cartelera.chains.verdi import _version

    assert _version("Inglés") == "VOSE" and _version("Español") == "Castellano" and _version("") is None
    html_mk2 = (
        '<div class="rotulo_dia" data-num="0">Hoy</div>'
        '<div class="contenedor_cines cines-0"><div class="horarios"><div class="peli"><b>Club kid</b></div>'
        '<div class="horas"><a class="btn" href="https://cine.entradas.com/x?mode=widget&language=VOSE">'
        '<span>VOSE</span>19:30</a><a class="btn" href="https://cine.entradas.com/y?mode=widget">21:00</a>'
        '</div></div></div>'
    )
    s = mk2.parse_cartelera(html_mk2, POR_ID["mk2-cine-paz"], date(2026, 12, 5))
    assert [(x.inicio.hour, x.version) for x in s] == [(19, "VOSE"), (21, None)]


def test_golem_embajadores_cineteca():
    from cartelera.chains import cineteca, embajadores, golem

    g = (
        '<table><tr><td bgcolor="#ffffff"><table><tr><td><a href="/golem/pelicula/Rose-(V.O.S.E.)" '
        'class="txtNegXXL m5"> Rose (V.O.S.E.) </a></td></tr></table>'
        '<img src="/golem/carteles/r.jpg" class="bordeCartel">'
        '<span class="horaXXXL">16:10</span><a href="/golem/urlcheck.php?idCine=8&perfCode=1" class="horaXXXL">22:15</a>'
        '</td></tr></table>'
    )
    s = golem.parse_dia(g, POR_ID["golem-madrid"], date(2026, 12, 6))
    assert [(x.inicio.hour, x.titulo) for x in s] == [(16, "Rose (V.O.S.E.)"), (22, "Rose (V.O.S.E.)")]
    assert s[1].url.startswith("https://www.golem.es/golem/urlcheck.php") and s[0].poster.endswith("/r.jpg")
    assert golem.url_dia(POR_ID["golem-madrid"], date(2026, 12, 6)).endswith("/golem-madrid/20261206")

    e = (
        '<li class="movie"><div class="poster"><img src="https://cinesembajadores.es/p.jpg"></div>'
        '<div class="info"><h2><a href="https://cinesembajadores.es/pelicula/x/">Hechizo (DOBLADA AL ESPAÑOL)</a></h2>'
        '<ul><li class="minutos">100 min.</li><li class="doblaje">V.E.</li></ul>'
        '<span data-recinto="Cines Embajadores" data-direccion="Gta." data-sala="Emb2" data-dia="06/12" data-hora="18:00">'
        '<a class="compraTicket" href="https://www.reservaentradas.com/entrada/1/">18:00</a></span>'
        '<span data-recinto="Cine Embajadores Río" data-direccion="Calle Ercilla, 53" data-sala="RIO 5" '
        'data-dia="06/12" data-hora="20:15"><a href="https://www.reservaentradas.com/entrada/2/">20:15</a></span>'
        '</div></li>'
    )
    cines = {c.id: c for c in (POR_ID["embajadores"], POR_ID["embajadores-rio"])}
    s = embajadores.parse_dia(e, cines, date(2026, 12, 5))
    assert [(x.cine_id, x.sala, x.inicio.hour) for x in s] == [("embajadores", "2", 18), ("embajadores-rio", "5", 20)]
    assert s[0].titulo == "Hechizo" and s[0].version == "Castellano" and s[0].duracion_min == 100
    assert embajadores.version_emb("V.O.S.E.") == "VOSE" and embajadores.version_emb("V.O.") == "VO"

    c = (
        '<div><div class="image-holder"><img src="/sites/x.jpg"></div><div class="content-wrap">'
        '<span class="fCategory"><a>FESTIVALES</a></span><h2 class="title"><a href="/programacion/sonata">Sonata</a></h2>'
        '<div class="field-name-field-duration"><span>(118\')</span></div>'
        '<div class="field field--name-field-dias-de-proyeccion field__items">'
        '<div><strong>Diciembre</strong>: Vie-4 (20:00), Sáb-5 (17:00 y 19:30)</div>'
        '<div><strong>Enero</strong>: Sáb-2 (18:00)</div></div></div></div>'
    )
    s = cineteca.parse_lista(c, POR_ID["cineteca-madrid"], date(2026, 12, 5))
    assert [(x.inicio.month, x.inicio.day, x.inicio.hour) for x in s] == [
        (12, 4, 20), (12, 5, 17), (12, 5, 19), (1, 2, 18)]
    assert s[-1].inicio.year == 2027 and s[0].eventos == ["Festivales"] and s[0].duracion_min == 118
    assert s[0].url == "https://www.cinetecamadrid.com/programacion/sonata"


def test_berlanga_circulo_callao():
    from cartelera.chains import berlanga, callao, circulo

    b = (
        '<div class="card"><img src="https://salaberlanga.com/p.jpg"><div class="categoria-sala-berlanga"><p>Cine</p></div>'
        '<h5 class="card-title"><a href="https://salaberlanga.com/actividad/india-song/"> India Song </a></h5>'
        '<p class="card-text-time">Marguerite Duras | 1975 | 120’</p>'
        '<p class="card-text-date"> 1 de Diciembre - 18:30h<br> 5 de Diciembre - 20:30h<br></p>'
        '<p class="card-text-comprar"><a href="https://compra/x">Entradas</a></p></div>'
        '<div class="card"><div class="categoria-sala-berlanga"><p>Música</p></div>'
        '<h5 class="card-title"><a href="/x">Concierto</a></h5><p class="card-text-date">5 de Diciembre - 21:00h</p></div>'
    )
    s = berlanga.parse_programa(b, POR_ID["sala-berlanga"], date(2026, 12, 1))
    assert [(x.titulo, x.inicio.day, x.inicio.hour) for x in s] == [("India Song", 1, 18), ("India Song", 5, 20)]
    assert s[0].duracion_min == 120 and s[0].url == "https://compra/x"

    lista = '<a href="/ciclos-cine/peliculas/club-kid/">x</a><a href="/ciclos-cine/peliculas/club-kid/#t">y</a>'
    assert circulo.parse_lista(lista) == ["https://www.circulobellasartes.com/ciclos-cine/peliculas/club-kid/"]
    f = (
        '<html><head><meta property="og:title" content="Club Kid - Círculo de Bellas Artes"></head><body>'
        '<span>VOSE</span><table class="cba_tabla_sesiones"><tr><td>Vie 04/12, 21:00</td><td></td></tr>'
        '<tr><td>Mié 09/12, 21:15</td><td>Precio reducido</td></tr></table></body></html>'
    )
    s = circulo.parse_ficha(f, POR_ID["cine-estudio-cba"], date(2026, 12, 3), "https://u")
    assert [(x.titulo, x.inicio.day, x.inicio.hour, x.version) for x in s] == [
        ("Club Kid", 4, 21, "VOSE"), ("Club Kid", 9, 21, "VOSE")]

    c = (
        '<div class="et_pb_column"><div class="et_pb_text_inner"><p>ESTRENO</p></div>'
        '<div class="et_pb_text_inner"><p>Mayores de 16 años</p></div>'
        '<div class="et_pb_text_inner"><p>SÓLO VERSIÓN EN CASTELLANO</p></div>'
        '<a href="https://cinescallao.es/club-kid/"><img src="https://cinescallao.es/c.jpg" alt="CLUB KID"></a>'
        '<div class="et_pb_text_inner"><p>Club Kid</p></div>'
        '<div class="et_pb_text_inner"><p>Viernes 4/12 15:45, 18:00 ______ Jueves 03/12 --- _____ Sábado 5/12 19:30</p></div>'
        '</div>'
    )
    s = callao.parse_cartelera(c, POR_ID["cines-callao"], date(2026, 12, 3))
    assert [(x.titulo, x.inicio.day, x.inicio.hour, x.inicio.minute) for x in s] == [
        ("Club Kid", 4, 15, 45), ("Club Kid", 4, 18, 0), ("Club Kid", 5, 19, 30)]
    assert s[0].version == "Castellano" and s[0].url == "https://cinescallao.es/club-kid/"


def test_run_parcial_conserva_las_demas_cadenas(tmp_path):
    """`-c yelmo` (o cualquier subconjunto) no debe vaciar la web de las cadenas no ejecutadas."""
    import json as _j
    from datetime import timedelta

    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir

    m = date.today() + timedelta(days=1)
    out = tmp_path / "data"
    escribir(Resultado(sesiones=[
        Sesion(cine_id="verdi-madrid", titulo="Hamnet", inicio=datetime(m.year, m.month, m.day, 20, 0)),
    ], estado={"Verdi": {"ok": True, "sesiones": 1}}), out)

    idx = escribir(Resultado(sesiones=[
        Sesion(cine_id="yelmo-ideal", titulo="Avatar", inicio=datetime(m.year, m.month, m.day, 18, 0)),
    ], estado={"Yelmo": {"ok": True, "sesiones": 1}}), out)

    dia = _j.loads((out / "dias" / f"{m.isoformat()}.json").read_text())
    assert {s["c"] for s in dia} == {"verdi-madrid", "yelmo-ideal"}
    assert idx["estado"]["Verdi"]["no_ejecutada"] and idx["estado"]["Verdi"]["ok"]
    assert {p["titulo"] for p in idx["peliculas"]} == {"Hamnet", "Avatar"}


def test_cli_check_ignora_no_ejecutadas_y_git_pull(tmp_path, monkeypatch):
    import json as _j

    from cartelera import cli
    from cartelera.pipeline import Resultado

    out = tmp_path / "data"
    out.mkdir()
    # Estado heredado: una cadena local que falló en su último run
    (out / "index.json").write_text(_j.dumps({"estado": {"Berlanga": {"ok": False, "sesiones": 0}},
                                              "peliculas": []}), encoding="utf-8")

    async def falso_ejecutar(cadenas, dias=7, debug_dir=None):
        return Resultado(estado={"Renoir": {"ok": True, "sesiones": 0}})

    llamadas = []
    monkeypatch.setattr(cli, "ejecutar", falso_ejecutar)
    monkeypatch.setattr(cli, "_git_pull", lambda: llamadas.append(1))
    assert cli.main(["-c", "renoir", "-o", str(out), "--solo-datos", "--check", "--git-pull"]) == 0
    assert llamadas == [1]
    estado = _j.loads((out / "index.json").read_text("utf-8"))["estado"]
    assert estado["Berlanga"]["no_ejecutada"] and not estado["Berlanga"]["ok"]


def test_preventa_va_aparte_y_se_conserva_si_la_cadena_cae(tmp_path):
    import json as _j
    from datetime import timedelta

    from cartelera.chains.base import Ctx
    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir

    hoy = date.today()
    m, lejos = hoy + timedelta(days=1), hoy + timedelta(days=12)
    out = tmp_path / "data"
    idx = escribir(Resultado(sesiones=[
        Sesion(cine_id="verdi-madrid", titulo="Hamnet", inicio=datetime(m.year, m.month, m.day, 20, 0)),
        Sesion(cine_id="verdi-madrid", titulo="Avatar 4", inicio=datetime(lejos.year, lejos.month, lejos.day, 18, 0)),
    ], estado={"Verdi": {"ok": True, "sesiones": 2}}), out)
    assert {p["titulo"] for p in idx["peliculas"]} == {"Hamnet"}  # la de preventa no está en el índice
    assert not (out / "dias" / f"{lejos.isoformat()}.json").exists()
    pre = _j.loads((out / "preventa.json").read_text())
    assert [s["p"] for s in pre["sesiones"]] == ["avatar-4"] and pre["peliculas"][0]["titulo"] == "Avatar 4"

    # Verdi cae en el siguiente run: su preventa se conserva
    escribir(Resultado(sesiones=[], estado={"Verdi": {"ok": False, "sesiones": 0}}), out)
    assert [s["p"] for s in _j.loads((out / "preventa.json").read_text())["sesiones"]] == ["avatar-4"]

    ctx = Ctx(fetch=None, hoy=hoy)
    fechas = [hoy + timedelta(days=i) for i in range(0, 20)]
    assert ctx.con_preventa(fechas) == fechas[:7] + fechas[7:11]
    assert ctx.en_rango(hoy + timedelta(days=29)) and not ctx.en_rango(hoy + timedelta(days=30))


def test_respaldo_local_no_falla_el_check():
    from cartelera.chains import CADENAS_RESPALDO, EN_ACTIONS, RESPALDO_LOCAL, SOLO_LOCAL
    assert RESPALDO_LOCAL <= set(EN_ACTIONS) and not RESPALDO_LOCAL & SOLO_LOCAL
    assert {"Verdi", "Zoco", "Berlanga"} <= CADENAS_RESPALDO
