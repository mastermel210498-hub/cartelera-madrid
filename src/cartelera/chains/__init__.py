from .base import Ctx, Scraper
from .berlanga import Berlanga
from .callao import Callao
from .capitol import Capitol
from .cinesa import Cinesa
from .cineteca import Cineteca
from .circulo import Circulo
from .condeduque import CondeDuque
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
    "palacio": Palacio,  # Playwright: abre su web y lee lo que recibe la página
}

# Cadenas que bloquean el acceso automatizado (Cloudflare "you have been blocked" / 403
# desde nov-2026). No se scrapean: la web enlaza a sus horarios. Se reactivan quitándolas
# de aquí si dan permiso o un feed.
SOLO_ENLACE: dict[str, str] = {
    "Kinépolis": "https://kinepolis.es/",
    "Odeon": "https://odeonmulticines.com/",
}

ACTIVAS: dict[str, type[Scraper]] = {
    k: v for k, v in TODAS.items() if v.cadena not in SOLO_ENLACE
}

# Cadenas que se scrapean FUERA de GitHub Actions (bloquean la IP del runner, p. ej. Yelmo:
# CloudFront 403 a Azure/EE. UU., dic-2026; ver diagnostico-yelmo.yml). Un PC con IP española
# ejecuta scripts/yelmo_local.ps1 (`cartelera -c yelmo --solo-datos` + push de docs/data); los
# runs de Actions no las ejecutan y conservan sus datos previos.
# Berlanga y Verdi: desde Actions devuelven 0 pases (Verdi, timeouts de 60 s); en local salen bien
# (Berlanga 2, Verdi 82 en 1,7 s; 7-dic).
# Cinesa: Cloudflare bloquea al runner; desde una IP española sale bien (750 pases en 2 días, 7-dic)
# y su robots.txt lo permite (Allow: /). Kinépolis y Odeon dan 403 al cliente automático también
# desde una IP española (bloqueo por huella de bot, no por IP): siguen en SOLO_ENLACE.
# Zoco: desde el 13-dic el runner recibe un 200 sin cartelera ni eventos (hosting LiteSpeed); con
# navegador y desde España la web sale entera (14-dic).
# 21-dic-2026 («Probar cadenas locales»): Berlanga, Verdi y Zoco ya funcionan desde Actions; Cinesa y Yelmo
# siguen bloqueando las IP de centros de datos (0 sesiones).
SOLO_LOCAL: set[str] = {"yelmo", "cinesa"}
CADENAS_LOCALES: set[str] = {TODAS[k].cadena for k in SOLO_LOCAL}
# Las que desde Actions funcionan solo a ratos (21-dic: bien por la tarde, 0 sesiones y página «Un
# momento…» por la noche): se intentan en Actions y además el run local las vuelve a sacar de respaldo.
# Si fallan en Actions no marcan el run como fallido (se reutilizan los datos del run local).
RESPALDO_LOCAL: set[str] = {"berlanga", "verdi", "zoco"}
CADENAS_RESPALDO: set[str] = {TODAS[k].cadena for k in RESPALDO_LOCAL}

# Lo que ejecuta `cartelera` sin -c (es decir, Actions)
EN_ACTIONS: dict[str, type[Scraper]] = {
    k: v for k, v in ACTIVAS.items() if k not in SOLO_LOCAL
}

__all__ = ["ACTIVAS", "CADENAS_LOCALES", "Ctx", "EN_ACTIONS", "SOLO_ENLACE", "SOLO_LOCAL",
           "Scraper", "TODAS"]
