from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..cines import de_cadena
from ..fetch import Fetcher
from ..models import Cine, Sesion
from ..timeutil import today_madrid


@dataclass
class Ctx:
    fetch: Fetcher
    dias: int = 7
    hoy: date = field(default_factory=today_madrid)
    # Sesiones que se aceptan aunque caigan después de la semana: son preventa (pipeline las separa en
    # preventa.json). Los scrapers que recorren día a día siguen usando `fechas()` (solo la semana).
    horizonte: int = 30

    def fechas(self) -> list[date]:
        return [self.hoy + timedelta(days=i) for i in range(self.dias)]

    def en_rango(self, d: date) -> bool:
        return self.hoy <= d < self.hoy + timedelta(days=max(self.dias, self.horizonte))

    def en_semana(self, d: date) -> bool:
        return self.hoy <= d < self.hoy + timedelta(days=self.dias)

    def con_preventa(self, fechas: list[date], extra: int = 4) -> list[date]:
        """Para scrapers que hacen un clic por fecha: toda la semana y, de lo que venga después,
        solo las `extra` primeras fechas (basta para saber cuándo y dónde se estrena)."""
        semana = [d for d in fechas if self.en_semana(d)]
        despues = sorted(d for d in fechas if self.en_rango(d) and not self.en_semana(d))[:extra]
        return semana + despues


class Scraper(ABC):
    """Una cadena de cines. Implementa `scrape` y devuelve sesiones de todos sus cines."""

    cadena: str = ""
    usa_navegador: bool = False
    # True si una semana sin sesiones es normal (sala que alterna cine y teatro): no cuenta como fallo
    puede_estar_vacia: bool = False

    def __init__(self) -> None:
        self.log = logging.getLogger(f"cartelera.{self.cadena.lower()}")

    @property
    def cines(self) -> list[Cine]:
        return de_cadena(self.cadena)

    @abstractmethod
    async def scrape(self, ctx: Ctx) -> list[Sesion]: ...
