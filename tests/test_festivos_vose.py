from datetime import date, datetime, timedelta

from cartelera.festivos_paginas import (
    fechas_cortas,
    identificar,
    pagina_festivo,
    pascua,
    proximos,
    ruta,
    slugs,
)


def test_pascua():
    assert pascua(2026) == date(2026, 4, 5)
    assert pascua(2027) == date(2027, 3, 28)


def test_identificar_fijos_traslados_y_semana_santa():
    assert identificar(date(2027, 1, 6))[:2] == ("reyes", "Reyes")
    assert identificar(date(2027, 3, 25))[0] == "semana-santa"
    assert identificar(date(2027, 3, 26))[0] == "semana-santa"
    assert identificar(date(2027, 8, 16)) == ("15-de-agosto", "la Asunción", True)  # 15-ago en domingo
    assert identificar(date(2026, 11, 2))[0] == "todos-los-santos"
    assert identificar(date(2027, 2, 10)) is None


def test_proximos_junta_semana_santa_y_salta_lo_pasado():
    p = proximos(date(2027, 1, 2))
    assert "ano-nuevo" not in p  # ya pasó; 2028 aún sin calendario
    assert p["reyes"][1] == [date(2027, 1, 6)]
    assert p["semana-santa"][1] == [date(2027, 3, 25), date(2027, 3, 26)]
    assert "2-de-mayo" not in p  # en 2027 cae en domingo y no se traslada


def test_fechas_cortas():
    assert fechas_cortas([date(2027, 3, 25), date(2027, 3, 26)]) == "25 y 26 de marzo de 2027"
    assert fechas_cortas([date(2027, 1, 6)]) == "6 de enero de 2027"


def test_navidad_enlaza_a_su_pagina():
    assert ruta("navidad") == "navidad/"
    assert "navidad" not in {s for s, _ in slugs()}


def test_pagina_festivo_con_y_sin_horarios():
    pelis = {"dune": {"titulo": "Dune"}}
    cines = {"verdi": {"nombre": "Verdi"}, "golem": {"nombre": "Golem"}}
    ses = lambda h, pr=None: {"t": f"2027-01-06T{h}", **({"pr": pr} if pr else {})}  # noqa: E731
    por_peli = {"dune": {"2027-01-06": {"verdi": [ses("17:00", 7.5), ses("22:30", 9)], "golem": [ses("19:00")]}}}
    prox = ("Reyes", [date(2027, 1, 6)], False)
    titulo, desc, cuerpo, indexar = pagina_festivo("reyes", "Reyes", prox, por_peli, pelis, cines, [])
    assert indexar and "6 de enero" in titulo and "2027" in titulo
    assert "2 cines" in desc and "3 pases" in desc
    assert "Sí: 2 cines" in cuerpo and "17:00 – 22:30" in cuerpo and "7,50\u00a0€" in cuerpo
    assert cuerpo.index("Verdi") < cuerpo.index("Golem")  # ordenado por nº de pases
    _, _, vacio, idx = pagina_festivo("reyes", "Reyes", prox, {}, pelis, cines, [])
    assert "aún no están publicados" in vacio
    assert idx is False  # sin horarios: noindex, fuera del sitemap y sin anuncios
    _, _, _, idx = pagina_festivo("2-de-mayo", "el Dos de Mayo", None, {}, pelis, cines, [])
    assert idx is False


def test_genera_festivos_y_vose(tmp_path, monkeypatch):
    from cartelera.models import Sesion
    from cartelera.pipeline import Resultado, escribir
    from cartelera.sitio import SOLO_CINES, generar

    hoy = date.today()
    ses = []
    for i in range(5):
        d = hoy + timedelta(days=i % 3)
        for cine in ("verdi-madrid", "cines-princesa"):
            ses.append(Sesion(cine_id=cine, titulo="Dune: Parte tres", version="VOSE",
                              inicio=datetime(d.year, d.month, d.day, 18 + i % 4, 0), url=f"https://x/{cine}{i}"))
        ses.append(Sesion(cine_id="verdi-madrid", titulo="Dune: Parte tres",
                          inicio=datetime(d.year, d.month, d.day, 12, i), url=f"https://x/d{i}"))
    escribir(Resultado(sesiones=ses, estado={"Verdi": {"ok": True, "sesiones": len(ses)}}), tmp_path / "data")
    import json

    (tmp_path / "data" / "tmdb.json").write_text(json.dumps({"dune-parte-tres": {
        "id": 1, "titulo": "Dune: Parte tres", "director": ["Denis Villeneuve"], "url": "https://x"}}))
    generar(tmp_path)
    vose = tmp_path / "pelicula" / "dune-parte-tres" / "vose" / "index.html"
    assert vose.exists()
    html = vose.read_text()
    assert "en VOSE en Madrid" in html and "10 pases en VOSE" in html and "x/d0" not in html
    assert "Dónde ver" not in html and SOLO_CINES in html
    assert 'href="vose/"' in (tmp_path / "pelicula" / "dune-parte-tres" / "index.html").read_text()
    sitemap = (tmp_path / "sitemap.xml").read_text()
    assert "/pelicula/dune-parte-tres/vose/" in sitemap
    con_pagina = {s for s, _ in slugs()}
    con_horarios = {(hoy + timedelta(days=i)).isoformat() for i in range(3)}
    for s, (_, fechas, _) in proximos(hoy).items():
        if s in con_pagina:
            hay = any(d.isoformat() in con_horarios for d in fechas)
            assert (f"/festivos/{s}/" in sitemap) is hay
            assert ("noindex" in (tmp_path / "festivos" / s / "index.html").read_text()) is not hay
    assert (tmp_path / "festivos" / "semana-santa" / "index.html").exists()
