"""Una página por festivo de Madrid: «¿abren los cines el 6 de enero?», con los horarios de ese día.

La página de Navidad ganó la búsqueda «cines abiertos el 25 de diciembre» (posición ~2), así que se
repite la idea para cada festivo con una URL fija que no cambia de un año a otro
(/festivos/reyes/, /festivos/semana-santa/…). Cuando el festivo está dentro de los días con horarios
publicados, la página dice qué cines abren, cuántos pases hay, a qué horas y desde qué precio; si no,
explica que aún no están publicados y va con noindex, fuera del sitemap y sin anuncios: vacías son casi
iguales entre sí (AdSense, «contenido de poco valor», 31-dic-2026). Navidad (25-dic) no tiene página aquí: ya la tiene /navidad/.
"""

from __future__ import annotations

import html
from datetime import date, timedelta

from .festivos import FESTIVOS_MADRID_CAPITAL, FESTIVOS_REGIONALES

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

# (mes, día) → (slug de la URL, nombre). El slug no lleva año: la URL sirve todos los años.
FIJOS: dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("ano-nuevo", "Año Nuevo"),
    (1, 6): ("reyes", "Reyes"),
    (3, 19): ("san-jose", "San José"),
    (5, 1): ("1-de-mayo", "el Día del Trabajo"),
    (5, 2): ("2-de-mayo", "el Dos de Mayo"),
    (5, 15): ("san-isidro", "San Isidro"),
    (8, 15): ("15-de-agosto", "la Asunción"),
    (10, 12): ("12-de-octubre", "la Fiesta Nacional"),
    (11, 1): ("todos-los-santos", "Todos los Santos"),
    (11, 9): ("almudena", "la Almudena"),
    (12, 6): ("constitucion", "el Día de la Constitución"),
    (12, 8): ("inmaculada", "la Inmaculada"),
    (12, 25): ("navidad", "Navidad"),
}
SEMANA_SANTA = ("semana-santa", "Semana Santa")
CON_PAGINA_PROPIA = {"navidad": "navidad/"}  # ya tiene su página: se enlaza a ella


def e(s: object) -> str:
    return html.escape(str(s), quote=True)


def pascua(y: int) -> date:
    """Domingo de Pascua (algoritmo anónimo gregoriano)."""
    a, b, c = y % 19, y // 100, y % 100
    d, ee = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * ee + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    return date(y, mes, (h + l_ - 7 * m + 114) % 31 + 1)


def identificar(d: date) -> tuple[str, str, bool] | None:
    """Festivo → (slug, nombre, es_traslado). Traslado = el lunes que sustituye a un festivo en domingo."""
    p = pascua(d.year)
    if d in (p - timedelta(days=3), p - timedelta(days=2)):
        return (*SEMANA_SANTA, False)
    if (d.month, d.day) in FIJOS:
        return (*FIJOS[(d.month, d.day)], False)
    ayer = d - timedelta(days=1)
    if d.weekday() == 0 and (ayer.month, ayer.day) in FIJOS:
        return (*FIJOS[(ayer.month, ayer.day)], True)
    return None


def todos_festivos() -> list[date]:
    return sorted({x for s in FESTIVOS_REGIONALES.values() for x in s}
                  | {x for s in FESTIVOS_MADRID_CAPITAL.values() for x in s})


def solo_capital(d: date) -> bool:
    return (d in FESTIVOS_MADRID_CAPITAL.get(d.year, set())
            and d not in FESTIVOS_REGIONALES.get(d.year, set()))


def proximos(hoy: date) -> dict[str, tuple[str, list[date], bool]]:
    """slug → (nombre, fechas de la próxima vez que cae, traslado). Semana Santa junta jueves y viernes."""
    out: dict[str, tuple[str, list[date], bool]] = {}
    for d in todos_festivos():
        if d < hoy:
            continue
        idf = identificar(d)
        if not idf:
            continue
        slug, nombre, tras = idf
        if slug not in out:
            out[slug] = (nombre, [d], tras)
        elif d - out[slug][1][-1] <= timedelta(days=4):  # mismo festivo de varios días
            out[slug][1].append(d)
    return out


def slugs() -> list[tuple[str, str]]:
    """Todas las páginas (siempre las mismas, aunque un año un festivo no caiga)."""
    vistos = [SEMANA_SANTA] + [v for v in FIJOS.values()]
    return [(s, n) for s, n in vistos if s not in CON_PAGINA_PROPIA]


def ruta(slug: str) -> str:
    return CON_PAGINA_PROPIA.get(slug, f"festivos/{slug}/")


def fecha_txt(d: date, con_anyo: bool = True) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}" + (f" de {d.year}" if con_anyo else "")


def fechas_cortas(fs: list[date]) -> str:
    """[25-mar, 26-mar] → «25 y 26 de marzo de 2027»."""
    if len({x.month for x in fs}) == 1:
        return f"{' y '.join(str(x.day) for x in fs)} de {MESES[fs[0].month - 1]} de {fs[-1].year}"
    return f"{' y '.join(f'{x.day} de {MESES[x.month - 1]}' for x in fs)} de {fs[-1].year}"


def resumen_dia(iso: str, por_peli: dict) -> dict[str, list[dict]]:
    """Sesiones de ese día agrupadas por cine."""
    por_cine: dict[str, list[dict]] = {}
    for pd in por_peli.values():
        for cid, ss in pd.get(iso, {}).items():
            por_cine.setdefault(cid, []).extend(ss)
    return por_cine


def _precio(ss: list[dict]) -> float | None:
    return min((s["pr"] for s in ss if s.get("pr") is not None and not s.get("pa")), default=None)


def _eur(x: float) -> str:
    return f"{x:.2f}".replace(".", ",").replace(",00", "") + "\u00a0€"


def pagina_festivo(slug: str, nombre: str, prox: tuple[str, list[date], bool] | None, por_peli: dict,
                   pelis: dict, cines: dict, otros: list[tuple[str, str, list[date]]],
                   raiz: str = "../../") -> tuple[str, str, str, bool]:
    """→ (título, descripción, cuerpo HTML, indexar). Solo se indexa si ya hay horarios de ese día."""
    if not prox:
        titulo = f"Cines abiertos en {nombre} en Madrid | Cartelera Madrid"
        desc = f"Qué cines abren en {nombre} en Madrid y sus horarios, cuando se publiquen."
        cuerpo = (f"<h2>¿Abren los cines en {e(nombre)}?</h2><p>Aún no tenemos la fecha del próximo festivo "
                  f"({e(nombre)}) en el calendario laboral de Madrid. Mira los "
                  f'<a href="{raiz}festivos/">próximos festivos</a>.</p>')
        return titulo, desc, cuerpo, False

    _, fechas, traslado = prox
    anyo = fechas[-1].year
    varios = len(fechas) > 1
    ambito = " (solo en Madrid capital)" if all(solo_capital(d) for d in fechas) else ""
    if varios:
        cuando = f"en {nombre}"
        h2 = f"¿Abren los cines en {e(nombre)}?"
        titulo = f"Cines abiertos en {nombre} en Madrid: horarios del {fechas_cortas(fechas)} | Cartelera Madrid"
    else:
        d0 = fechas[0]
        cuando = f"el {d0.day} de {MESES[d0.month - 1]}"
        h2 = f"¿Abren los cines el {d0.day} de {MESES[d0.month - 1]} ({e(nombre)})?"
        titulo = (f"Cines abiertos el {d0.day} de {MESES[d0.month - 1]} ({nombre.removeprefix('el ').removeprefix('la ')})"
                  f" en Madrid: horarios {anyo} | Cartelera Madrid")

    partes, n_cines_tot, n_pases_tot, publicados = [], set(), 0, []
    for d in fechas:
        iso = d.isoformat()
        por_cine = resumen_dia(iso, por_peli)
        etiqueta = fecha_txt(d)
        if not por_cine:
            partes.append(f"<h3>{e(etiqueta).capitalize()}</h3><p>Los horarios de este día <strong>aún no están "
                          "publicados</strong>. Los cines los publican unos días antes; esta página se actualiza "
                          "sola dos veces al día.</p>")
            continue
        publicados.append(d)
        n_cines_tot |= set(por_cine)
        n_pases = sum(len(v) for v in por_cine.values())
        n_pases_tot += n_pases
        horas = sorted(s["t"][11:16] for v in por_cine.values() for s in v)
        filas = []
        for cid, ss in sorted(por_cine.items(), key=lambda kv: (-len(kv[1]), cines[kv[0]]["nombre"])):
            hs = sorted(s["t"][11:16] for s in ss)
            pr = _precio(ss)
            filas.append(f'<tr><td><a href="{raiz}cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a></td>'
                         f"<td>{len(ss)}</td><td>{hs[0]} – {hs[-1]}</td><td>{_eur(pr) if pr is not None else '—'}</td></tr>")
        top: dict[str, int] = {}
        for pid, pd in por_peli.items():
            n = sum(len(v) for v in pd.get(iso, {}).values())
            if n:
                top[pid] = n
        pelis_top = sorted(top, key=lambda p: (-top[p], pelis[p]["titulo"]))[:10]
        lis = "".join(f'<li><a href="{raiz}pelicula/{e(p)}/">{e(pelis[p]["titulo"])}</a> — {top[p]} pases</li>'
                      for p in pelis_top)
        partes.append(
            f"<h3>{e(etiqueta).capitalize()}</h3>"
            f"<p><strong>Sí: {len(por_cine)} cines de Madrid tienen sesiones</strong> ({n_pases} pases), "
            f"desde las {horas[0]} hasta las {horas[-1]}. "
            f'<a href="{raiz}#dia={iso}">Ver la cartelera completa de ese día</a> para filtrar por hora o cercanía.</p>'
            f'<table class="datos-semana"><caption>Cines con sesiones el {e(fecha_txt(d, False))}</caption>'
            "<thead><tr><th>Cine</th><th>Pases</th><th>Horario</th><th>Desde</th></tr></thead>"
            f'<tbody>{"".join(filas)}</tbody></table>'
            f"<h4>Las películas con más pases ese día</h4><ul>{lis}</ul>")

    if publicados:
        desc = (f"Qué cines abren {cuando} ({fechas_cortas(fechas)}) en Madrid: {len(n_cines_tot)} cines y "
                f"{n_pases_tot} pases, horario del primer y último pase y precio más barato de cada cine.")
    else:
        desc = (f"¿Abren los cines {cuando} en Madrid? Horarios de {nombre} ({fechas_cortas(fechas)}) en cuanto "
                "los publiquen los cines, con el primer y último pase y el precio de cada cine.")
    intro = (f"<p>{'Los festivos' if varios else 'El festivo'} de {e(nombre)} {'son' if varios else 'es'} el "
             f"<strong>{e(' y el '.join(fecha_txt(d) for d in fechas))}</strong>{ambito}.")
    if traslado:
        intro += " Se pasa al lunes porque el día de la fiesta cae en domingo."
    intro += "</p>"
    precio = (f"<h3>¿Cuánto cuesta el cine en festivo?</h3><p>Muchos cines cobran los festivos la tarifa de fin de "
              f"semana, aunque caigan entre semana. En la tabla tienes la entrada más barata de cada cine ese día, "
              f'y en la <a href="{raiz}festivos/">guía de festivos</a> cómo cambia el precio en cada cadena. Si buscas '
              f'precio, mira también el <a href="{raiz}cine-barato/">cine barato</a> de esta semana.</p>')
    enlaces = "".join(
        f'<li><a href="{raiz}{ruta(s)}">{e(n[0].upper() + n[1:])}</a> — {e(fechas_cortas(fs))}</li>'
        for s, n, fs in otros if s != slug)
    mas = f"<h3>Otros festivos</h3><ul>{enlaces}</ul>" if enlaces else ""
    cuerpo = f"<h2>{h2}</h2>{intro}{''.join(partes)}{precio}{mas}"
    return titulo, desc, cuerpo, bool(publicados)
