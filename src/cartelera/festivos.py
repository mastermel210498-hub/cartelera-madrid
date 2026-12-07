"""Festivos que afectan a las tarifas de los cines (día del espectador, precio de fin de semana…).

Nacionales + Comunidad de Madrid + locales de Madrid capital. Los locales de otros municipios
(Majadahonda, Alcorcón…) no están: en esos cines un festivo local puede no aplicarse.

Fuentes: calendario laboral del BOE y BOCM. Cuando un festivo cae en domingo, la Comunidad de
Madrid suele trasladarlo al lunes: 2-nov-2026 y 7-dic-2026 confirmados por las tarifas de Verdi
(cobra precio de festivo el lunes 7-dic-2026). Revisar cada año con el BOCM.
"""

from __future__ import annotations

from datetime import date, timedelta

FESTIVOS_REGIONALES: dict[int, set[date]] = {
    2026: {
        date(2026, 1, 1), date(2026, 1, 6),
        date(2026, 4, 2), date(2026, 4, 3),      # Jueves y Viernes Santo
        date(2026, 5, 1), date(2026, 5, 2),
        date(2026, 8, 15), date(2026, 10, 12),
        date(2026, 11, 2),                        # traslado de Todos los Santos (domingo)
        date(2026, 12, 7),                        # traslado de la Constitución (domingo)
        date(2026, 12, 8), date(2026, 12, 25),
    },
    2027: {
        date(2027, 1, 1), date(2027, 1, 6),
        date(2027, 3, 25), date(2027, 3, 26),    # Jueves y Viernes Santo
        date(2027, 5, 1), date(2027, 8, 15), date(2027, 10, 12),
        date(2027, 11, 1), date(2027, 12, 6), date(2027, 12, 8), date(2027, 12, 25),
        # Pendiente de confirmar en el BOCM: traslados del 2 de mayo (domingo) y del 15 de agosto (domingo)
    },
}

# Madrid capital: San Isidro y la Almudena
FESTIVOS_MADRID_CAPITAL: dict[int, set[date]] = {
    2026: {date(2026, 5, 15), date(2026, 11, 9)},
    2027: {date(2027, 5, 15), date(2027, 11, 9)},
}


def es_festivo(d: date, madrid_capital: bool = True) -> bool:
    if d in FESTIVOS_REGIONALES.get(d.year, set()):
        return True
    return madrid_capital and d in FESTIVOS_MADRID_CAPITAL.get(d.year, set())


def es_vispera(d: date, madrid_capital: bool = True) -> bool:
    return es_festivo(d + timedelta(days=1), madrid_capital)


def calendario_conocido(d: date) -> bool:
    """¿Tenemos los festivos de ese año? Si no, no se calculan tarifas que dependan de ellos."""
    return d.year in FESTIVOS_REGIONALES
