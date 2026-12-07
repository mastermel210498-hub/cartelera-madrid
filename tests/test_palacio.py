"""Palacio de la Prensa (API JSON pública de Janto que usa su web)."""

import json
from datetime import datetime

from cartelera.chains import palacio
from cartelera.models import Cine

CINE = Cine(id="palacio-de-la-prensa", nombre="Palacio de la Prensa", cadena="Palacio de la Prensa")

_EVENTOS = json.dumps({"events": {
    "ClubKidVose": {"id": "ClubKidVose", "name": "(V.O.S.E.) CLUB KID", "type": {"text": "cine"},
                    "startDate": 1797195600, "endDate": 1797541200, "urlName": "vose-club-kid",
                    "image": "https://cdn.janto.es/club.jpg"},
    "RayGunnvose": {"id": "RayGunnvose", "name": "(V.O.S.E.) RAY GUNN", "type": {"text": "cine v.o.s.e."},
                    "startDate": 1797195600, "endDate": 1797541200, "urlName": "vose-ray-gunn"},
    "TheThing": {"id": "TheThing", "name": "La Cueva Show presenta: The Thing (La Cosa) (V.O.S.E.)",
                 "type": {"text": "pases especiales"}, "startDate": 1799348400, "endDate": 1799348400,
                 "urlName": "la-cueva-show"},
    "WinwUp": {"id": "WinwUp", "name": "Wine Up Comedy: una experiencia de vinos y risas",
               "type": {"text": "monÓlogos"}, "startDate": 1797161400, "endDate": 1797161400},
}})

_SESIONES = json.dumps({"numbered": 1, "sessions": {
    "0000000000455348": {"startSession": 1797195600, "duration": 121, "InfoEvSes1": "(V.O.S.E.) CLUB KID",
                         "InfoEvSes2": "", "InfoEvSes3": "", "desc3": "20261214000100", "info": "",
                         "description": [{"text": "<p>Sinopsis con coloquio que no cuenta</p>"}],
                         "venue": {"room": {"name": "Sala 3"}},
                         "image": "https://cdn.janto.es/ClubVose.jpg"},
    "0000000000455358": {"startSession": 1797454800, "duration": 121, "InfoEvSes1": "(V.O.S.E.) CLUB KID",
                         "InfoEvSes2": "Coloquio con el equipo", "venue": {"room": {"name": "Sala 1"}}},
}})


def test_palacio_eventos_solo_cine():
    evs = palacio.parse_eventos(_EVENTOS)
    assert [e["id"] for e in evs] == ["ClubKidVose", "RayGunnvose", "TheThing"]  # monólogos fuera
    assert evs[0]["url"] == "https://palaciodelaprensa.com/espectaculo/vose-club-kid/ClubKidVose"
    assert evs[0]["inicio"] == datetime(2026, 12, 13, 22, 0)  # epoch UTC → hora de Madrid


def test_palacio_sesiones():
    ev = palacio.parse_eventos(_EVENTOS)[0]
    ses = palacio.parse_sesiones(_SESIONES, CINE, ev)
    assert [(s.titulo, s.inicio, s.sala, s.version) for s in ses] == [
        ("(V.O.S.E.) CLUB KID", datetime(2026, 12, 13, 22, 0), "Sala 3", "VOSE"),
        ("(V.O.S.E.) CLUB KID", datetime(2026, 12, 16, 22, 0), "Sala 1", "VOSE"),
    ]
    assert ses[0].eventos == [] and ses[1].eventos == ["Coloquio"]  # la sinopsis no cuenta
    assert ses[0].duracion_min == 121 and ses[0].poster.endswith("ClubVose.jpg")
    assert ses[1].poster == "https://cdn.janto.es/club.jpg"  # cae al cartel del evento


def test_palacio_pase_especial():
    ev = [e for e in palacio.parse_eventos(_EVENTOS) if e["id"] == "TheThing"][0]
    txt = json.dumps({"sessions": {"1": {"startSession": 1799348400, "InfoEvSes1": ev["nombre"]}}})
    (s,) = palacio.parse_sesiones(txt, CINE, ev)
    assert set(s.eventos) == {"Presentación", "Sesión especial"} and s.version == "VOSE"


def test_palacio_puede_estar_vacia():
    assert palacio.Palacio.puede_estar_vacia is True


def test_palacio_scrape_con_navegador(monkeypatch):
    """Abre la portada y las fichas de la semana y lee lo que la página recibe de la API."""
    import asyncio
    from contextlib import asynccontextmanager
    from datetime import date, timedelta

    visitas = []

    class Resp:
        def __init__(self, url, cuerpo):
            self.url, self.status, self._c = url, 200, cuerpo

        async def text(self):
            return self._c

    class Page:
        def __init__(self):
            self._pred = None

        @asynccontextmanager
        async def expect_response(self, pred, timeout=None):
            class Info:
                pass
            info = Info()
            self._pred, self._info = pred, info
            yield info

        async def goto(self, url, **kw):
            visitas.append(url)
            api = (palacio.EVENTOS if url == palacio.WEB + "/" else
                   f"{palacio.API}/sessions/{url.rsplit('/', 1)[-1]}/short/01")
            assert self._pred(Resp(api, ""))
            self._info.value = asyncio.sleep(0, Resp(api, _EVENTOS if "/events/" in api else _SESIONES))

    class Fetch:
        @asynccontextmanager
        async def page(self, url=None):
            yield Page()

    class Ctx:
        fetch = Fetch()
        hoy = date(2026, 12, 12)

        def fechas(self):
            return [self.hoy + timedelta(days=i) for i in range(7)]

        def en_rango(self, d):
            return self.hoy <= d < self.hoy + timedelta(days=7)

    monkeypatch.setattr(palacio.Palacio, "cines", property(lambda self: [CINE]))
    ses = asyncio.run(palacio.Palacio().scrape(Ctx()))
    # portada + fichas de las películas de esa semana (The Thing es en enero: no se abre)
    assert visitas[0] == "https://palaciodelaprensa.com/"
    assert not any("TheThing" in v for v in visitas) and len(visitas) == 3
    assert {s.inicio.day for s in ses} == {13, 16}
