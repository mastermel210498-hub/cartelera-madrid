from datetime import date, datetime

from cartelera.chains.base import Ctx
from cartelera.chains.yelmo import peliculas_api, sesiones_api, titulo_de_slug, url_horarios
from cartelera.models import Cine

CINE = Cine(id="yelmo-ideal", nombre="Yelmo Ideal", cadena="Yelmo", direccion="", lat=0, lon=0,
            web="https://cineyelmo.com/es?cinema=ideal-madrid")

HORARIOS = {"data": {"billboardByCinema": {"dates": ["2026-12-23"], "schedules": [
    {"cinemaId": "x", "movieId": "dune-parte-tres", "dates": [{"date": "2026-12-23", "languages": [
        {"language": "SUBTITULADA", "displayLanguage": "Sub esp", "showtimes": [
            {"datetime": "2026-12-23T12:30:00", "format": {"name": "2D"}, "experience": None},
            {"datetime": "2026-12-24T00:15:00", "format": {"name": "IMAX"}, "experience": None}]},
        {"language": "ESPAÑOL", "displayLanguage": "Español", "showtimes": [
            {"datetime": "2026-12-23T17:00:00+01:00", "format": None, "experience": None}]}]},
        {"date": "2027-03-01", "languages": [{"language": "ESPAÑOL", "showtimes": [
            {"datetime": "2027-03-01T18:00:00"}]}]}]},
    {"movieId": "sin-ficha", "dates": [{"date": "2026-12-23", "languages": [
        {"language": "ESPAÑOL", "showtimes": [{"datetime": "2026-12-23T20:00:00"}]}]}]}]}}}

PELIS = [{"data": {"movies": {"edges": [{"node": {"id": "dune-parte-tres", "name": "Dune Parte Tres", "length": 120,
          "media": [{"resource": "https://img/x.jpg", "type": "poster"}]}}]}}}]


def test_sesiones_api():
    ctx = Ctx(fetch=None, hoy=date(2026, 12, 23))
    ss = sesiones_api(HORARIOS, peliculas_api(PELIS), CINE, ctx)
    assert len(ss) == 4  # la de marzo queda fuera del horizonte
    dune = [s for s in ss if s.titulo == "Dune Parte Tres"]
    assert [s.inicio for s in dune] == [datetime(2026, 12, 23, 12, 30), datetime(2026, 12, 24, 0, 15),
                                        datetime(2026, 12, 23, 17, 0)]
    assert dune[0].version == "VOSE" and dune[2].version is None and dune[1].formatos == ["IMAX"]
    assert dune[0].duracion_min == 120 and dune[0].poster == "https://img/x.jpg"
    assert any(s.titulo == "Sin ficha" for s in ss)
    assert dune[0].url == ("https://cineyelmo.com/es/horarios?movie=dune-parte-tres&cinema=ideal-madrid"
                           "&cinemas=ideal-madrid&selected=ideal-madrid&selectedCinema=ideal-madrid")


def test_url_y_slug():
    assert url_horarios(CINE) == "https://cineyelmo.com/es/horarios?cinemas=ideal-madrid&selectedCinema=ideal-madrid"
    assert titulo_de_slug("la-bola-negra") == "La bola negra"
