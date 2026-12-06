from .base import Ctx, Scraper
from .berlanga import Berlanga
from .callao import Callao
from .capitol import Capitol
from .circulo import Circulo
from .condeduque import CondeDuque
from .cinesa import Cinesa
from .cineteca import Cineteca
from .embajadores import Embajadores
from .filmoteca import Filmoteca
from .golem import Golem
from .kinepolis import Kinepolis
from .mk2 import MK2
from .ocine import Ocine
from .odeon import Odeon
from .palacio import Palacio
from .renoir import Renoir
from .verdi import Verdi
from .yelmo import Yelmo
from .zoco import Zoco

# Yelmo: yelmocines.es redirige a cineyelmo.com (Cinépolis, nov-2026). SPA: se recorre la
# web pública con Playwright (?cinema=<slug> → pestaña Horarios → chips de día).
TODAS: dict[str, type[Scraper]] = {
    "odeon": Odeon,
    "verdi": Verdi,
    "renoir": Renoir,
    "mk2": MK2,
    "kinepolis": Kinepolis,
    "cinesa": Cinesa,
    "ocine": Ocine,
    "yelmo": Yelmo,
    "golem": Golem,
    "embajadores": Embajadores,
    "cineteca": Cineteca,
    "berlanga": Berlanga,
    "circulo": Circulo,
    "callao": Callao,
    "condeduque": CondeDuque,
    "zoco": Zoco,
    "filmoteca": Filmoteca,
    "capitol": Capitol,  # robots.txt: Crawl-delay 60 → una petición por minuto
}

# Cadenas que bloquean el acceso automatizado (Cloudflare "you have been blocked" / 403
# desde nov-2026). No se scrapean: la web enlaza a sus horarios. Se reactivan quitándolas
# de aquí si dan permiso o un feed.
SOLO_ENLACE: dict[str, str] = {
    "Cinesa": "https://www.cinesa.es/peliculas/",
    "Kinépolis": "https://kinepolis.es/",
    "Odeon": "https://odeonmulticines.com/",
    # Yelmo: el scraper (chains/yelmo.py) funciona en un navegador normal, pero desde GitHub
    # Actions la cartelera llega vacía (dic-2026). Se reactiva quitándolo de aquí.
    "Yelmo": "https://cineyelmo.com/es",
    # Palacio de la Prensa: chains/palacio.py lee la API JSON de Janto que usa su web; en el
    # navegador responde, pero desde Actions da HTTP 500 (dic-2026). Se reactiva quitándolo de aquí.
    "Palacio de la Prensa": "https://palaciodelaprensa.com/",
}

ACTIVAS: dict[str, type[Scraper]] = {
    k: v for k, v in TODAS.items() if v.cadena not in SOLO_ENLACE
}

# Cadenas que se scrapean FUERA de GitHub Actions (bloquean la IP del runner, p. ej. Yelmo:
# CloudFront 403 a Azure/EE. UU.). Un PC con IP española ejecuta `cartelera -c yelmo --solo-datos`
# y hace push de docs/data; los runs de Actions no las ejecutan y conservan sus datos previos.
SOLO_LOCAL: set[str] = {"yelmo"}
CADENAS_LOCALES: set[str] = {TODAS[k].cadena for k in SOLO_LOCAL}

# Lo que ejecuta `cartelera` sin -c (es decir, Actions)
EN_ACTIONS: dict[str, type[Scraper]] = {
    k: v for k, v in ACTIVAS.items() if k not in SOLO_LOCAL
}

__all__ = ["ACTIVAS", "CADENAS_LOCALES", "Ctx", "EN_ACTIONS", "SOLO_ENLACE", "SOLO_LOCAL",
           "Scraper", "TODAS"]
