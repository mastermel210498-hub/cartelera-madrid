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
