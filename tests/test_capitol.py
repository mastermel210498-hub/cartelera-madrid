"""Cine Capitol: parser de la ficha y respeto del Crawl-delay de su robots.txt."""

import asyncio
from datetime import date, datetime, timedelta

from cartelera.chains import capitol
from cartelera.models import Cine

CINE = Cine(id="capitol-gran-via", nombre="Cine Capitol", cadena="Capitol")

_LISTA = """<a href="/es/cine/">Cine</a><a href="/es/cartelera/club-kid/#comprar-entradas">x</a>
<a href="/es/cartelera/wildwood/#comprar-entradas">y</a><a href="/es/cartelera/club-kid/">z</a>"""

_FICHA = """<html><head><meta property="og:title" content="CLUB KID"/>
<meta property="og:image" content="https://www.capitolgranvia.com/content/thumbs/club-kid.jpg"/></head><body>
<h1>CLUB KID</h1><div><small>Duración</small><span>126 MIN.</span></div><div><small>Idioma</small>
<span>ESPAÑOL</span></div><section><p>Sinopsis con coloquio que no cuenta.</p></section>
<section class="mdl-comprar-entradas js-tabclick" id="comprar-entradas"><div class="m-tabs">
<div class="m-tab" data-tabs-go="20261207">Lun. 07/12</div></div><div class="m-sections">
<div class="m-section v-selected " data-tabs="20261207"><div class="m-buttons">
<a href="https://capitol.admit-one.eu/?p=tickets&perfCode=38909"><svg></svg><span>15:45  (2D)</span></a>
<a href="https://capitol.admit-one.eu/?p=tickets&perfCode=38910"><span>18:30  (2D)</span></a></div></div>
<div class="m-section" data-tabs="20261208"><div class="m-buttons">
<a href="https://capitol.admit-one.eu/?p=tickets&perfCode=38911"><span>21:15  (3D)</span></a></div></div>
</div></section></body></html>"""


def test_capitol_lista():
    assert capitol.parse_lista(_LISTA) == [
        "https://www.capitolgranvia.com/es/cartelera/club-kid/",
        "https://www.capitolgranvia.com/es/cartelera/wildwood/",
    ]


def test_capitol_ficha():
    ses = capitol.parse_ficha(_FICHA, CINE, "https://www.capitolgranvia.com/es/cartelera/club-kid/")
    assert [(s.titulo, s.inicio, s.formatos) for s in ses] == [
        ("CLUB KID", datetime(2026, 12, 7, 15, 45), []),
        ("CLUB KID", datetime(2026, 12, 7, 18, 30), []),
        ("CLUB KID", datetime(2026, 12, 8, 21, 15), ["3D"]),
    ]
    s = ses[0]
    assert s.version == "Castellano" and s.duracion_min == 126 and s.eventos == []
    assert s.url.endswith("perfCode=38909") and s.poster.endswith("club-kid.jpg")


def test_capitol_respeta_crawl_delay(monkeypatch):
    esperas, llamadas = [], []

    async def fake_sleep(s):
        esperas.append(s)

    class Fetch:
        async def get_text(self, url, retries=None):
            llamadas.append((url, retries))
            return _LISTA if url == capitol.LISTA else _FICHA

    class Ctx:
        fetch = Fetch()
        hoy = date(2026, 12, 6)

        def en_rango(self, d):
            return self.hoy <= d < self.hoy + timedelta(days=7)

    monkeypatch.setattr(capitol.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(capitol.Capitol, "cines", property(lambda self: [CINE]))
    ses = asyncio.run(capitol.Capitol().scrape(Ctx()))
    assert len(llamadas) == 3 and all(r == 1 for _, r in llamadas)  # sin reintentos rápidos
    assert esperas == [60, 60]  # un minuto antes de cada ficha
    assert len(ses) == 6
