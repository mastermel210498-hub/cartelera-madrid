"""Registro de cines (sustituye a cines.txt). Coordenadas WGS84."""

from __future__ import annotations

from .models import Cine

_C = Cine

CINES: list[Cine] = [
    # Odeon
    _C(id="odeon-alcala-norte", nombre="Odeon Alcalá Norte", cadena="Odeon",
       lat=40.437118, lon=-3.638281, web="https://odeonmulticines.com/odeon-alcala-norte"),
    _C(id="odeon-sambil", nombre="Odeon Sambil", cadena="Odeon",
       lat=40.359829, lon=-3.776500, web="https://odeonmulticines.com/odeon-sambil"),
    _C(id="odeon-gran-plaza-2", nombre="Odeon Gran Plaza 2", cadena="Odeon",
       lat=40.491032, lon=-3.896931, web="https://odeonmulticines.com/odeon-gran-plaza-2"),
    _C(id="odeon-tres-cantos", nombre="Odeon Tres Cantos", cadena="Odeon",
       lat=40.599904, lon=-3.708621, web="https://odeonmulticines.com/odeon-tres-cantos"),
    # Renoir (Floridablanca es Barcelona → fuera)
    _C(id="cines-princesa", nombre="Cines Princesa", cadena="Renoir",
       lat=40.425082, lon=-3.712890, web="https://www.cinesrenoir.com/cine/cines-princesa/cartelera/"),
    _C(id="renoir-retiro", nombre="Renoir Retiro", cadena="Renoir",
       lat=40.420249, lon=-3.676168, web="https://www.cinesrenoir.com/cine/renoir-retiro/cartelera/"),
    _C(id="renoir-plaza-de-espana", nombre="Renoir Plaza de España", cadena="Renoir",
       lat=40.424559, lon=-3.713306,
       web="https://www.cinesrenoir.com/cine/renoir-plaza-de-espana/cartelera/"),
    # Kinépolis
    _C(id="kinepolis-ciudad-de-la-imagen", nombre="Kinépolis Ciudad de la Imagen",
       cadena="Kinépolis", lat=40.393971, lon=-3.796443,
       web="https://kinepolis.es/movies/overview/?complex=KMAD"),
    _C(id="kinepolis-diversia", nombre="Kinépolis Diversia", cadena="Kinépolis",
       lat=40.530245, lon=-3.639238, web="https://kinepolis.es/movies/overview/?complex=KALCO"),
    # MK2
    _C(id="mk2-palacio-de-hielo", nombre="MK2 Palacio de Hielo", cadena="MK2",
       lat=40.463319, lon=-3.635767, web="https://www.mk2palaciodehielo.es/es/cartelera"),
    _C(id="mk2-cine-paz", nombre="MK2 Cine Paz", cadena="MK2",
       lat=40.430995, lon=-3.702535, web="https://www.cinepazmadrid.es/es/cartelera"),
    # Verdi
    _C(id="verdi-madrid", nombre="Cines Verdi Madrid", cadena="Verdi",
       lat=40.436681, lon=-3.703229, web="https://madrid.cines-verdi.com/"),
    # Cinesa (id = slug de la URL /cines/<slug>/)
    _C(id="cinesa-equinoccio", nombre="Cinesa Equinoccio", cadena="Cinesa",
       lat=40.455019, lon=-3.873877, web="https://www.cinesa.es/cines/equinoccio/"),
    _C(id="cinesa-xanadu", nombre="Cinesa Xanadú", cadena="Cinesa",
       lat=40.300321, lon=-3.922880, web="https://www.cinesa.es/cines/xanadu/"),
    _C(id="cinesa-la-gavia", nombre="Cinesa La Gavia", cadena="Cinesa",
       lat=40.368221, lon=-3.596682, web="https://www.cinesa.es/cines/la-gavia/"),
    _C(id="cinesa-la-moraleja", nombre="Cinesa La Moraleja", cadena="Cinesa",
       lat=40.518697, lon=-3.654512, web="https://www.cinesa.es/cines/la-moraleja/"),
    _C(id="cinesa-las-rosas", nombre="Cinesa Las Rosas", cadena="Cinesa",
       lat=40.418772, lon=-3.619492, web="https://www.cinesa.es/cines/las-rosas/"),
    _C(id="cinesa-heron-city-las-rozas", nombre="Cinesa Heron City Las Rozas", cadena="Cinesa",
       lat=40.515969, lon=-3.895843, web="https://www.cinesa.es/cines/heron-city-las-rozas/"),
    _C(id="cinesa-plaza-loranca-2", nombre="Cinesa Plaza Loranca 2", cadena="Cinesa",
       lat=40.303019, lon=-3.831457, web="https://www.cinesa.es/cines/plaza-loranca-2/"),
    _C(id="cinesa-manoteras", nombre="Cinesa Manoteras", cadena="Cinesa",
       lat=40.486224, lon=-3.664562, web="https://www.cinesa.es/cines/manoteras/"),
    _C(id="cinesa-mendez-alvaro", nombre="Cinesa Méndez Álvaro", cadena="Cinesa",
       lat=40.397282, lon=-3.673513, web="https://www.cinesa.es/cines/mendez-alvaro/"),
    _C(id="cinesa-nassica", nombre="Cinesa Nassica", cadena="Cinesa",
       lat=40.273140, lon=-3.695161, web="https://www.cinesa.es/cines/nassica/"),
    _C(id="cinesa-oasiz", nombre="Cinesa Oasiz", cadena="Cinesa",
       lat=40.472344, lon=-3.440985, web="https://www.cinesa.es/cines/oasiz/"),
    _C(id="cinesa-parquesur", nombre="Cinesa Parquesur", cadena="Cinesa",
       lat=40.338975, lon=-3.731113, web="https://www.cinesa.es/cines/parquesur/"),
    _C(id="cinesa-proyecciones", nombre="Cinesa Proyecciones", cadena="Cinesa",
       lat=40.431616, lon=-3.702536, web="https://www.cinesa.es/cines/proyecciones/"),
    _C(id="cinesa-principe-pio", nombre="Cinesa Príncipe Pío", cadena="Cinesa",
       lat=40.423054, lon=-3.720391, web="https://www.cinesa.es/cines/principe-pio/"),
    # Ocine (la cartelera vive en la taquilla tickets.<dominio>)
    _C(id="ocine-urban-xmadrid", nombre="Ocine Urban X-Madrid (Alcorcón)", cadena="Ocine",
       lat=40.340216, lon=-3.846967, web="https://www.ocineurbanxmadrid.es/"),
    _C(id="ocine-urban-caleido", nombre="Ocine Urban Caleido", cadena="Ocine",
       lat=40.476970, lon=-3.687880, web="https://www.ocineurbancaleido.es/"),
    _C(id="ocine-quadernillos", nombre="Ocine Quadernillos (Alcalá)", cadena="Ocine",
       lat=40.506186, lon=-3.331516, web="https://www.ocinequadernillos.es/"),
    _C(id="ocine-plaza-eboli", nombre="Ocine Plaza Éboli (Pinto)", cadena="Ocine",
       lat=40.240284, lon=-3.689650, web="https://www.ocineplazaeboli.es/"),
    # Yelmo (Cinépolis): el slug de cineyelmo.com va en ?cinema= (lo usa chains/yelmo.py)
    _C(id="yelmo-ideal", nombre="Yelmo Ideal", cadena="Yelmo",
       lat=40.413661, lon=-3.703886, web="https://cineyelmo.com/es?cinema=ideal-madrid"),
    _C(id="yelmo-palafox-luxury", nombre="Yelmo Palafox Luxury", cadena="Yelmo",
       lat=40.430102, lon=-3.700900, web="https://cineyelmo.com/es?cinema=palafox-luxury-madrid"),
    _C(id="yelmo-la-vaguada", nombre="Yelmo La Vaguada", cadena="Yelmo",
       lat=40.479983, lon=-3.706610, web="https://cineyelmo.com/es?cinema=la-vaguada-madrid"),
    _C(id="yelmo-plaza-norte-2", nombre="Yelmo Plaza Norte 2 (S. S. de los Reyes)", cadena="Yelmo",
       lat=40.540994, lon=-3.613855, web="https://cineyelmo.com/es?cinema=cinepolis-plaza-norte-2"),
    _C(id="yelmo-plenilunio", nombre="Yelmo Plenilunio", cadena="Yelmo",
       lat=40.446903, lon=-3.586931, web="https://cineyelmo.com/es?cinema=plenilunio-madrid"),
    _C(id="yelmo-rivas-h2o", nombre="Yelmo Rivas H2O", cadena="Yelmo",
       lat=40.336738, lon=-3.526422, web="https://cineyelmo.com/es?cinema=rivas-h2o-madrid"),
    _C(id="yelmo-islazul", nombre="Yelmo Islazul", cadena="Yelmo",
       lat=40.364927, lon=-3.737860, web="https://cineyelmo.com/es?cinema=islazul-madrid"),
    _C(id="yelmo-tresaguas", nombre="Yelmo TresAguas (Alcorcón)", cadena="Yelmo",
       lat=40.358089, lon=-3.831647, web="https://cineyelmo.com/es?cinema=tresaguas-madrid"),
    _C(id="yelmo-parque-corredor", nombre="Yelmo Premium Parque Corredor (Torrejón)", cadena="Yelmo",
       lat=40.476257, lon=-3.480790, web="https://cineyelmo.com/es?cinema=premium-parque-corredor-madrid"),
    _C(id="yelmo-planetocio", nombre="Yelmo Planetocio (Collado Villalba)", cadena="Yelmo",
       lat=40.637214, lon=-4.016998, web="https://cineyelmo.com/es?cinema=planetocio-madrid"),
    _C(id="yelmo-luxury-lesix", nombre="Yelmo Luxury Lesìx (Aravaca)", cadena="Yelmo",
       lat=40.467947, lon=-3.815396, web="https://cineyelmo.com/es?cinema=lesix-luxury-cineyelmo"),
    # Salas independientes / VOSE
    _C(id="golem-madrid", nombre="Golem Madrid", cadena="Golem",
       lat=40.424617, lon=-3.713608, web="https://www.golem.es/golem/golem-madrid"),
    _C(id="embajadores", nombre="Cines Embajadores", cadena="Embajadores",
       lat=40.400646, lon=-3.698566, web="https://cinesembajadores.es/madrid/"),
    _C(id="embajadores-rio", nombre="Cines Embajadores Río", cadena="Embajadores",
       lat=40.400124, lon=-3.700620, web="https://cinesembajadores.es/madrid/"),
    _C(id="cineteca-madrid", nombre="Cineteca Madrid (Matadero)", cadena="Cineteca",
       lat=40.391538, lon=-3.696417, web="https://www.cinetecamadrid.com/programacion"),
]

# Zonas para las páginas /zona/<slug>/ (búsquedas tipo "cines en la zona sur de Madrid")
ZONAS: dict[str, tuple[str, str, str]] = {  # slug → (nombre corto, "cines en …", barrios)
    "centro": ("Centro", "el centro de Madrid", "Chamberí, Moncloa, Retiro, Arganzuela, Gran Vía y alrededores"),
    "norte": ("Norte", "la zona norte de Madrid", "Hortaleza, Fuencarral, Alcobendas, San Sebastián de los Reyes y Tres Cantos"),
    "este": ("Este", "la zona este de Madrid", "Ciudad Lineal, San Blas, Hortaleza este y Vallecas"),
    "oeste": ("Oeste", "la zona oeste de Madrid", "Pozuelo, Majadahonda, Las Rozas y alrededores"),
    "sur": ("Sur", "la zona sur de Madrid", "Alcorcón, Leganés, Getafe, Fuenlabrada, Pinto y Arroyomolinos"),
    "henares": ("Corredor del Henares", "el Corredor del Henares", "Alcalá de Henares, Torrejón de Ardoz y alrededores"),
}

# id → (zona, localidad)
_UBICACION: dict[str, tuple[str, str]] = {
    "odeon-alcala-norte": ("este", "Madrid (Ciudad Lineal)"),
    "odeon-sambil": ("sur", "Leganés"),
    "odeon-gran-plaza-2": ("oeste", "Majadahonda"),
    "odeon-tres-cantos": ("norte", "Tres Cantos"),
    "cines-princesa": ("centro", "Madrid (Moncloa-Aravaca)"),
    "renoir-retiro": ("centro", "Madrid (Retiro)"),
    "renoir-plaza-de-espana": ("centro", "Madrid (Moncloa-Aravaca)"),
    "kinepolis-ciudad-de-la-imagen": ("oeste", "Pozuelo de Alarcón"),
    "kinepolis-diversia": ("norte", "Alcobendas"),
    "mk2-palacio-de-hielo": ("este", "Madrid (Hortaleza)"),
    "mk2-cine-paz": ("centro", "Madrid (Chamberí)"),
    "verdi-madrid": ("centro", "Madrid (Chamberí)"),
    "cinesa-equinoccio": ("oeste", "Majadahonda"),
    "cinesa-xanadu": ("sur", "Arroyomolinos"),
    "cinesa-la-gavia": ("este", "Madrid (Villa de Vallecas)"),
    "cinesa-la-moraleja": ("norte", "Alcobendas"),
    "cinesa-las-rosas": ("este", "Madrid (San Blas-Canillejas)"),
    "cinesa-heron-city-las-rozas": ("oeste", "Las Rozas"),
    "cinesa-plaza-loranca-2": ("sur", "Fuenlabrada"),
    "cinesa-manoteras": ("norte", "Madrid (Hortaleza)"),
    "cinesa-mendez-alvaro": ("centro", "Madrid (Arganzuela)"),
    "cinesa-nassica": ("sur", "Getafe"),
    "cinesa-oasiz": ("henares", "Torrejón de Ardoz"),
    "cinesa-parquesur": ("sur", "Leganés"),
    "cinesa-proyecciones": ("centro", "Madrid (Chamberí)"),
    "cinesa-principe-pio": ("centro", "Madrid (Moncloa-Aravaca)"),
    "ocine-urban-xmadrid": ("sur", "Alcorcón"),
    "ocine-urban-caleido": ("norte", "Madrid (Fuencarral-El Pardo)"),
    "ocine-quadernillos": ("henares", "Alcalá de Henares"),
    "ocine-plaza-eboli": ("sur", "Pinto"),
    "yelmo-ideal": ("centro", "Madrid (Centro)"),
    "yelmo-palafox-luxury": ("centro", "Madrid (Chamberí)"),
    "yelmo-la-vaguada": ("norte", "Madrid (Fuencarral-El Pardo)"),
    "yelmo-plaza-norte-2": ("norte", "San Sebastián de los Reyes"),
    "yelmo-plenilunio": ("este", "Madrid (San Blas-Canillejas)"),
    "yelmo-rivas-h2o": ("este", "Rivas-Vaciamadrid"),
    "yelmo-islazul": ("sur", "Madrid (Carabanchel)"),
    "yelmo-tresaguas": ("sur", "Alcorcón"),
    "yelmo-parque-corredor": ("henares", "Torrejón de Ardoz"),
    "yelmo-planetocio": ("oeste", "Collado Villalba"),
    "yelmo-luxury-lesix": ("oeste", "Madrid (Moncloa-Aravaca)"),
    "golem-madrid": ("centro", "Madrid (Moncloa-Aravaca)"),
    "embajadores": ("centro", "Madrid (Arganzuela)"),
    "embajadores-rio": ("centro", "Madrid (Arganzuela)"),
    "cineteca-madrid": ("centro", "Madrid (Arganzuela)"),
}
for _c in CINES:
    _c.zona, _c.localidad = _UBICACION[_c.id]

POR_ID: dict[str, Cine] = {c.id: c for c in CINES}


def de_cadena(cadena: str) -> list[Cine]:
    return [c for c in CINES if c.cadena == cadena]
