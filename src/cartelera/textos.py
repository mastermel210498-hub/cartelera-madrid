"""Texto propio de las fichas, calculado con los datos de la semana.

Las fichas eran casi sólo horarios (70-160 palabras): Google las rastrea pero no las indexa y
AdSense las ve como contenido de poco valor. Aquí se redacta, para cada cine y cada película,
un resumen que no existe en ningún otro sitio: cuántas películas y pases hay, cuánto VOSE, a qué
horas, qué se ve sólo allí, qué cines quedan cerca, dónde es más barata… Todo sale de los datos;
nada se inventa (sin direcciones ni metro escritos a mano).
"""

from __future__ import annotations

import html
from collections import Counter
from math import asin, cos, radians, sin, sqrt

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def comunes(cnt, n: int | None = None) -> list:
    """Como Counter.most_common(n), pero con los empates siempre en el mismo orden (por clave):
    si no, el texto cambia de un run a otro sin que cambien los datos."""
    out = sorted(cnt.items(), key=lambda kv: (-kv[1], str(kv[0])))
    return out if n is None else out[:n]


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def km(a: dict, b: dict) -> float:
    la1, lo1, la2, lo2 = map(radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(h))


def km_txt(d: float) -> str:
    return f"{round(d * 1000, -1):.0f} m" if d < 1 else f"{d:.1f} km".replace(".", ",")


def lista(xs: list[str], y: str = "y") -> str:
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} {y} {xs[-1]}" if xs else ""


def plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def es_vo(s: dict) -> bool:
    return s.get("v") in ("VOSE", "VO")


def cercanos(cid: str, cines: dict[str, dict], n: int = 4, con_datos: set[str] | None = None) -> list[tuple[dict, float]]:
    yo = cines[cid]
    if yo.get("lat") is None:
        return []
    otros = [(x, km(yo, x)) for k, x in cines.items() if k != cid and x.get("lat") is not None]
    if con_datos is not None:  # primero los que tienen horarios
        otros.sort(key=lambda t: (t[0]["id"] not in con_datos, t[1]))
        otros = sorted(otros[: n * 3], key=lambda t: t[1])
    else:
        otros.sort(key=lambda t: t[1])
    return otros[:n]


def mapa_url(x: dict) -> str:
    return f"https://www.openstreetmap.org/?mlat={x['lat']}&mlon={x['lon']}#map=17/{x['lat']}/{x['lon']}"


def bloque_cercanos(cid: str, cines: dict[str, dict], raiz: str, con_datos: set[str]) -> str:
    cer = cercanos(cid, cines, 4, con_datos)
    if not cer:
        return ""
    lis = "".join(f'<li><a href="{raiz}cine/{e(x["id"])}/">{e(x["nombre"])}</a> <small class="muted">a {km_txt(d)}'
                  f'{" · solo enlace a su web" if x["id"] not in con_datos else ""}</small></li>' for x, d in cer)
    yo = cines[cid]
    return (f'<h3>Cines cerca de {e(yo["nombre"])}</h3><ul class="cercanos">{lis}</ul>'
            f'<p><a href="{e(mapa_url(yo))}" rel="noopener" target="_blank">Ver {e(yo["nombre"])} en el mapa ↗</a> '
            f'<small class="muted">(OpenStreetMap: cómo llegar en transporte público o andando)</small></p>')


def resumen_cine(cid: str, cine: dict, por_dia: dict[str, dict[str, list]], por_peli: dict,
                 pelis: dict[str, dict], tmdb: dict[str, dict], raiz: str = "../../") -> str:
    """Párrafos «Esta semana en …» para la ficha de un cine con sesiones."""
    ses = [s for d in por_dia.values() for ss in d.values() for s in ss]
    if not ses:
        return ""
    nom = e(cine["nombre"])
    pids = Counter(s["p"] for s in ses)
    npel, nses = len(pids), len(ses)
    nvo = sum(1 for s in ses if es_vo(s))
    ndias = len(por_dia)
    out = [f"<p>Esta semana <strong>{nom}</strong> proyecta {plural(npel, 'película', 'películas')} en "
           f"{plural(nses, 'sesión', 'sesiones')} repartidas en {plural(ndias, 'día', 'días')}."]
    if nvo == nses:
        out.append(" Todas las sesiones son en versión original (VO o VOSE), así que es una buena opción si buscas cine sin doblar.")
    elif nvo:
        pct = round(100 * nvo / nses)
        pel_vo = sorted({pelis[s["p"]]["titulo"] for s in ses if es_vo(s)})
        out.append(f" El {pct} % de los pases ({nvo}) son en versión original"
                   + (f": {e(lista(pel_vo[:4]))}{' y otras' if len(pel_vo) > 4 else ''}." if pel_vo else "."))
    else:
        out.append(" Esta semana no tiene sesiones en versión original: todas son en castellano.")
    out.append("</p>")

    horas = sorted(s["t"][11:16] for s in ses)
    primeras = Counter(min(s["t"][11:16] for ss in d.values() for s in ss) for d in por_dia.values())
    ultimas = Counter(max(s["t"][11:16] for ss in d.values() for s in ss) for d in por_dia.values())
    p = [f"<p>La primera sesión suele ser a las {comunes(primeras, 1)[0][0]} y la última a las "
         f"{comunes(ultimas, 1)[0][0]}"]
    if horas[0] < "13:00":
        p.append(f" (hay matinales desde las {horas[0]})")
    finde = sum(1 for d in por_dia for ss in por_dia[d].values() for _ in ss if _es_finde(d))
    if finde and ndias >= 5:
        p.append(f"; el fin de semana concentra {plural(finde, 'pase', 'pases')}")
    p.append(".")
    salas = {s.get("s") for s in ses if s.get("s")}
    if len(salas) > 1:
        p.append(f" Las sesiones se reparten en {len(salas)} salas.")
    eventos = Counter(ev for s in ses for ev in s.get("e", []))
    if eventos:
        p.append(f" Además hay {plural(sum(eventos.values()), 'sesión especial', 'sesiones especiales')} "
                 f"({e(lista([k.lower() for k, _ in comunes(eventos, 3)]))}); las tienes todas en "
                 f'<a href="{raiz}especiales/">sesiones especiales</a>.')
    p.append("</p>")
    out += p

    top = [pid for pid, _ in comunes(pids, 5)]
    lis = "".join(f'<li><a href="{raiz}pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a> '
                  f'<small class="muted">{plural(pids[pid], "pase", "pases")}</small></li>' for pid in top)
    out.append(f"<h3>Lo más programado en {nom}</h3><ol class=\"mas-programadas\">{lis}</ol>")

    solo = sorted(pelis[pid]["titulo"] for pid in pids
                  if {c for dd in por_peli.get(pid, {}).values() for c in dd} == {cid})
    if solo:
        out.append(f"<p><strong>Solo aquí</strong> (de los cines que seguimos en Madrid): "
                   f"{e(lista(solo[:8]))}{' y más' if len(solo) > 8 else ''}.</p>")
    gen = Counter(g for pid in pids for g in (tmdb.get(pid) or {}).get("generos", [])[:2])
    if len(gen) >= 2:
        out.append(f"<p>Por géneros, predominan {e(lista([g.lower() for g, _ in comunes(gen, 3)]))}.</p>")
    return f'<section class="resumen"><h3>Esta semana en {nom}</h3>{"".join(out)}</section>'


def _es_finde(iso: str) -> bool:
    from datetime import date
    return date.fromisoformat(iso).weekday() >= 5


def resumen_peli(pid: str, por_dia: dict[str, dict[str, list]], cines: dict[str, dict], pelis: dict[str, dict],
                 tmdb: dict[str, dict], por_peli: dict, raiz: str = "../../") -> str:
    """«En Madrid esta semana»: dónde hay más pases, VOSE, precios, horarios y películas parecidas."""
    ses = [(cid, s) for d in por_dia.values() for cid, ss in d.items() for s in ss]
    if not ses:
        return ""
    tit = e(pelis[pid]["titulo"])
    por_cine = Counter(cid for cid, _ in ses)
    ncin = len(por_cine)
    out = [f"<p>Esta semana hay {plural(len(ses), 'sesión', 'sesiones')} de <strong>{tit}</strong> en "
           f"{plural(ncin, 'cine', 'cines')} de Madrid"]
    if ncin > 1:
        top = [cines[c]["nombre"] for c, _ in comunes(por_cine, 3)]
        out.append(f"; donde más se proyecta es en {e(lista(top))}")
    out.append(".")
    vo_cines = sorted({cines[c]["nombre"] for c, s in ses if es_vo(s)})
    if vo_cines and len(vo_cines) == ncin:
        out.append(" Todas las sesiones son en versión original.")
    elif vo_cines:
        out.append(f" En versión original (VOSE/VO) la puedes ver en {e(lista(vo_cines[:5]))}"
                   f"{' y otros' if len(vo_cines) > 5 else ''}.")
    else:
        out.append(" Esta semana no hay pases en versión original.")
    out.append("</p>")

    horas = sorted(s["t"] for _, s in ses)
    temprano, tarde = horas[0], horas[-1]
    p = [f"<p>El pase más temprano es el {DIAS[_wd(temprano)]} a las {temprano[11:16]}"
         f" y el más tardío, el {DIAS[_wd(tarde)]} a las {tarde[11:16]}."]
    exactos = [(s["pr"], cid, s) for cid, s in ses if s.get("pr") is not None and not s.get("pa")]
    if exactos:
        pr, cid, s = min(exactos, key=lambda t: (t[0], t[2]["t"]))
        if pr == 0:
            p.append(f" Hay pases gratis en {e(cines[cid]['nombre'])}.")
        else:
            reb = f" ({e(s['r'])})" if s.get("r") else ""
            p.append(f" La entrada más barata con precio publicado es de {_eur(pr)} en {e(cines[cid]['nombre'])}{reb}.")
    zonas = Counter(cines[c].get("zona") for c in por_cine if cines[c].get("zona"))
    if len(zonas) > 1:
        p.append(f" Se puede ver en {plural(len(zonas), 'zona', 'zonas')} distintas de Madrid, así que es fácil encontrar un cine cerca.")
    p.append("</p>")
    out += p

    # Parecidas: mismas cosas de TMDB (género) que están en cartelera esta semana
    gens = set((tmdb.get(pid) or {}).get("generos", [])[:2])
    if gens:
        cands = []
        for otro in por_peli:
            if otro == pid:
                continue
            g2 = set((tmdb.get(otro) or {}).get("generos", []))
            comun = len(gens & g2)
            if comun:
                n = sum(len(ss) for d in por_peli[otro].values() for ss in d.values())
                cands.append((-comun, -n, pelis[otro]["titulo"], otro))
        cands.sort()
        if cands:
            lis = " · ".join(f'<a href="{raiz}pelicula/{e(o)}/">{e(t)}</a>' for _, _, t, o in cands[:6])
            out.append(f"<h3>Si te interesa {tit}, también en cartelera</h3>"
                       f"<p>Otras películas de {e(lista([g.lower() for g in sorted(gens)], 'o'))} en los cines de Madrid "
                       f"esta semana: {lis}.</p>")
    return f'<section class="resumen"><h3>{tit} en Madrid esta semana</h3>{"".join(out)}</section>'


def _duracion(m: int) -> str:
    h, mm = divmod(int(m), 60)
    return f"{h} h {mm} min" if h and mm else f"{h} h" if h else f"{mm} min"


def _y(siguiente: str) -> str:
    """«y» → «e» delante de palabra que empieza por sonido i (Isabel, Hiroshi, intriga)."""
    s = siguiente.strip().lower()
    return "e" if s.startswith(("i", "hi")) and not s.startswith(("hie", "hia", "hio")) else "y"


def descripcion_peli(titulo: str, t: dict, anio_actual: int | None = None) -> str:
    """Descripción propia de la película, sólo con datos (género, año, dirección, reparto,
    duración). Sustituye a la sinopsis de TMDB, que es texto de la distribuidora y no se puede
    copiar: AdSense lo marcó como material con derechos de autor (14-dic-2026)."""
    if not t:
        return ""
    from datetime import date
    anio_actual = anio_actual or date.today().year
    partes = []
    gens = [g.lower() for g in (t.get("generos") or [])[:3]]
    frase = f"{titulo} es una película"
    if gens:
        frase += f" de {lista(gens, _y(gens[-1]))}"
    anio = (t.get("estreno") or "")[:4]
    if anio.isdigit():
        frase += (f" de {anio} que vuelve a los cines" if int(anio) < anio_actual - 1
                  else f" de {anio}")
    if t.get("original") and t["original"].strip().lower() != titulo.strip().lower():
        frase += f" (título original: {t['original']})"
    partes.append(frase + ".")
    dirs = t.get("director") or []
    rep = (t.get("reparto") or [])[:4]
    if dirs and rep:
        partes.append(f"{'La dirige' if len(dirs) == 1 else 'La dirigen'} {lista(dirs, _y(dirs[-1]))}"
                      f" y en el reparto están {lista(rep, _y(rep[-1]))}.")
    elif dirs:
        partes.append(f"{'La dirige' if len(dirs) == 1 else 'La dirigen'} {lista(dirs)}.")
    elif rep:
        partes.append(f"En el reparto están {lista(rep, _y(rep[-1]))}.")
    if t.get("duracion"):
        partes.append(f"Dura {_duracion(t['duracion'])}.")
    return " ".join(partes) if len(partes) > 1 or gens or anio.isdigit() else ""


def _wd(t: str) -> int:
    from datetime import date
    return date.fromisoformat(t[:10]).weekday()


def _eur(x: float) -> str:
    return (f"{x:.2f}".replace(".", ",") if x % 1 else f"{x:.0f}") + " €"


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def _fecha(iso: str) -> str:
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def intro_portada(por_peli: dict, pelis: dict, cines: dict, tmdb: dict, dias: list[str],
                  barato: float = 6.0) -> str:
    """Texto propio de la portada (fuera de la app, siempre visible): la semana en cifras, lo más
    programado, lo más barato y cómo usar la cartelera. Todo sale de los datos."""
    ses = [(pid, cid, s) for pid, pd in por_peli.items() for d in pd.values() for cid, ss in d.items() for s in ss]
    if not ses or not dias:
        return ""
    ncines = len({cid for _, cid, _ in ses})
    vo = [(cid, s) for _, cid, s in ses if es_vo(s)]
    pct = round(100 * len(vo) / len(ses))
    out = ["<h2>La cartelera de Madrid esta semana</h2>",
           f"<p>Del {_fecha(dias[0])} al {_fecha(dias[-1])} hay {plural(len(ses), 'sesión', 'sesiones')} de "
           f"{plural(len(por_peli), 'película', 'películas')} en {plural(ncines, 'cine', 'cines')} de Madrid y alrededores."]
    if vo:
        out.append(f" El {pct} % son en versión original ({plural(len(vo), 'sesión', 'sesiones')} en "
                   f"{plural(len({c for c, _ in vo}), 'cine', 'cines')}): las tienes todas en la "
                   f'<a href="vose/">guía de cine en VOSE</a>.')
    out.append("</p>")
    top = comunes(Counter(pid for pid, _, _ in ses), 3)
    if top:
        items = []
        for pid, n in top:
            nc = len({cid for d in por_peli[pid].values() for cid in d})
            g = ((tmdb.get(pid) or {}).get("generos") or [""])[0].lower()
            items.append(f'<a href="pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a>'
                         f'{f" ({e(g)})" if g else ""}, con {plural(n, "pase", "pases")} en {plural(nc, "cine", "cines")}')
        out.append(f"<p>Las más programadas son {lista(items)}.")
    oficiales = [(s["pr"], cid, s) for _, cid, s in ses if s.get("pr") is not None and not s.get("pa")]
    baratas = [x for x in oficiales if x[0] <= barato]
    if baratas:
        pr, cid, s = min(baratas, key=lambda x: (x[0], x[2]["t"]))
        reb = f" ({e(s['r'])})" if s.get("r") else ""
        quien = "gratis" if pr == 0 else f"a {_eur(pr)}"
        out.append(f" Hay {plural(len(baratas), 'sesión', 'sesiones')} a {_eur(barato)} o menos con precio oficial; "
                   f"la más barata, {quien} en {e(cines[cid]['nombre'])}{reb}. Cuándo y dónde sale más barato el cine, "
                   f'en <a href="cine-barato/">cine barato en Madrid</a>.')
    esp = [s for _, _, s in ses if s.get("e")]
    if esp:
        out.append(f" Además hay {plural(len(esp), 'sesión especial', 'sesiones especiales')} (coloquios, "
                   f'preestrenos, maratones…) en <a href="especiales/">sesiones especiales</a>.')
    out.append("</p>")
    out.append(
        "<h3>Cómo usar la cartelera</h3>"
        "<p>Elige el día arriba y busca una película, o filtra por cine, cadena, versión original, precio o "
        "franja horaria. Con «Ordenar cines por cercanía» verás primero los cines más próximos a ti, y con "
        "«Quedar con alguien a medio camino» marcas dos puntos en el mapa y te propone los cines que quedan "
        "entre los dos. En la vista «Cines» tienes la programación completa de cada sala. Pulsa cualquier hora "
        "para ir a la compra de entradas en la web del cine.</p>"
        '<p><a href="estrenos/">Estrenos de la semana</a> · <a href="cine-infantil/">Cine para niños</a> · '
        '<a href="festivos/">Cine en festivos</a> · <a href="cines/">Todos los cines por zona</a> · '
        '<a href="sobre/">Sobre el proyecto</a></p>')
    return f'<section class="card intro">{"".join(out)}</section>'


def resumen_zona(nombre: str, de_zona: list[dict], por_cine: dict, por_peli: dict, pelis: dict[str, dict],
                 familiar=None, raiz: str = "../../") -> str:
    """Párrafos propios de una página /zona/: qué se proyecta, precios, VOSE, exclusivas, niños.

    Antes la página era sólo la lista de cines (Search Console: «Rastreada: actualmente sin
    indexar», 17-dic-2026). Todo sale de las sesiones de la semana; nada escrito a mano.
    """
    ids = {x["id"] for x in de_zona}
    nombres = {x["id"]: x["nombre"] for x in de_zona}
    ses = [s for cid in ids for d in por_cine.get(cid, {}).values() for ss in d.values() for s in ss]
    if not ses:
        return ""
    con = sorted({s["c"] for s in ses}, key=lambda c: nombres[c])
    pids = Counter(s["p"] for s in ses)
    cadenas = sorted({x["cadena"] for x in de_zona})
    zona = e(nombre)
    de_la = ("del " + zona[3:]) if zona.startswith("el ") else "de " + zona

    def varios(xs: list[str], n: int) -> str:  # "a, b, c y más" (sin dos "y" seguidas)
        return lista(xs) if len(xs) <= n else ", ".join(xs[:n]) + " y más"
    out = [f"<p>Esta semana los {plural(len(con), 'cine', 'cines')} con horarios {de_la} "
           f"proyectan {plural(len(pids), 'película', 'películas')} en {plural(len(ses), 'sesión', 'sesiones')}"
           + (f", de {e(lista(cadenas))}" if len(cadenas) > 1 else "") + ".</p>"]

    # Precios: sólo los exactos (los aproximados son tarifas generales de la cadena)
    exactos = [s for s in ses if s.get("pr") is not None and not s.get("pa")]
    if exactos:
        m = min(exactos, key=lambda s: (s["pr"], s["t"]))
        p = [f"<p>La entrada más barata de la zona esta semana cuesta <strong>{_eur(m['pr'])}</strong> en "
             f'<a href="{raiz}cine/{e(m["c"])}/">{e(nombres[m["c"]])}</a>, el {DIAS[_wd(m["t"])]}']
        por_dia = {}
        for s in exactos:
            por_dia.setdefault(_wd(s["t"]), []).append(s["pr"])
        if len(por_dia) >= 4:
            medio = {d: sorted(v)[len(v) // 2] for d, v in por_dia.items() if len(v) >= 3}
            if len(medio) >= 4:
                barato, caro = min(medio, key=lambda d: (medio[d], d)), max(medio, key=lambda d: (medio[d], -d if isinstance(d, int) else 0, str(d)))
                if medio[caro] - medio[barato] >= 0.5:
                    p.append(f". Por día, el {DIAS[barato]} es el más barato (precio típico {_eur(medio[barato])}) "
                             f"y el {DIAS[caro]} el más caro ({_eur(medio[caro])})")
        p.append(".")
        rebajas = Counter((s["c"], s["r"]) for s in exactos if s.get("r"))
        if rebajas:
            por_c: dict[str, list[str]] = {}
            for (c, r), _ in comunes(rebajas):
                por_c.setdefault(c, []).append(r.lower())
            p.append(" Descuentos: " + e("; ".join(f"{nombres[c]}, {lista(rs[:2])}"
                                                    for c, rs in list(por_c.items())[:3])) + ".")
        p.append(f' Más trucos para pagar menos en <a href="{raiz}cine-barato/">cine barato en Madrid</a>.</p>')
        out.append("".join(p))

    # Versión original
    vo = Counter(s["c"] for s in ses if es_vo(s))
    if vo:
        out.append(f"<p><strong>Versión original:</strong> {plural(sum(vo.values()), 'pase', 'pases')} en VO o VOSE, en "
                   + e(lista([f"{nombres[c]} ({n})" for c, n in comunes(vo)]) if len(vo) <= 5 else
                       ", ".join(f"{nombres[c]} ({n})" for c, n in comunes(vo, 5))
                       + f" y {plural(len(vo) - 5, 'cine', 'cines')} más") + ".</p>")
    else:
        out.append(f'<p><strong>Versión original:</strong> esta semana ningún cine de {zona} tiene sesiones en VO; '
                   f'las de toda la Comunidad están en <a href="{raiz}vose/">cine en VOSE</a>.</p>')

    # Horarios
    horas = sorted(s["t"][11:16] for s in ses)
    h = [f"<p>La primera sesión de la semana empieza a las {horas[0]} y la última a las {horas[-1]}"]
    tarde = Counter(s["c"] for s in ses if s["t"][11:16] >= "22:00")
    if tarde:
        h.append(f"; para ir de noche (a partir de las 22:00), {e(nombres[comunes(tarde, 1)[0][0]])} es el que más pases tiene")
    out.append("".join(h) + ".</p>")

    # Lo más programado y lo que sólo se ve aquí
    lis = "".join(f'<li><a href="{raiz}pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a> '
                  f'<small class="muted">{plural(n, "pase", "pases")}</small></li>' for pid, n in comunes(pids, 5))
    out.append(f'<h3>Lo más programado en {zona}</h3><ol class="mas-programadas">{lis}</ol>')
    solo = sorted(pelis[pid]["titulo"] for pid in pids
                  if {c for dd in por_peli.get(pid, {}).values() for c in dd} <= ids)
    if solo:
        out.append(f"<p><strong>Solo en esta zona</strong> (de los cines que seguimos): "
                   f"{e(varios(solo, 8))}.</p>")
    if familiar:
        fam = [pid for pid, _ in comunes(pids) if familiar(pid)]
        if fam:
            out.append(f"<p><strong>Con niños:</strong> {plural(len(fam), 'película familiar', 'películas familiares')} "
                       f"esta semana ({e(varios([pelis[p]['titulo'] for p in fam], 4))}). Horarios y duración en "
                       f'<a href="{raiz}cine-infantil/">cine para niños</a>.</p>')
    return f'<section class="resumen"><h3>Esta semana en {zona}</h3>{"".join(out)}</section>'


# --------------------------------------------------------------------------- ficha de cine: extras
_DIAS_CORTO = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def tabla_semana_cine(por_dia: dict[str, dict[str, list]]) -> str:
    """«La semana de un vistazo»: por día, pases, primera y última sesión y la entrada más barata
    (precio oficial, con la rebaja que la explica si la hay)."""
    filas = []
    for d in sorted(por_dia):
        ses = [s for ss in por_dia[d].values() for s in ss]
        if not ses:
            continue
        horas = sorted(s["t"][11:16] for s in ses)
        ofic = [s for s in ses if s.get("pr") is not None and not s.get("pa")]
        if ofic:
            m = min(ofic, key=lambda s: s["pr"])
            desde = _eur(m["pr"]) + (f' <small>({e(m["r"])})</small>' if m.get("r") else "")
        else:
            desde = "—"
        filas.append(f"<tr><td>{_DIAS_CORTO[_wd(d)]} {int(d[8:])}</td><td>{len(ses)}</td>"
                     f"<td>{horas[0]} – {horas[-1]}</td><td>{desde}</td></tr>")
    if len(filas) < 2:
        return ""
    return ('<table class="datos-semana"><caption>La semana de un vistazo (precio: entrada general oficial más '
            'barata del día)</caption><thead><tr><th>Día</th><th>Pases</th><th>Horario</th><th>Desde</th></tr>'
            f'</thead><tbody>{"".join(filas)}</tbody></table>')


def especiales_cine(cid: str, nombre: str, hist: list[dict], hoy: str, raiz: str = "../../") -> str:
    """Lo que dice nuestro histórico de sesiones especiales (especiales.json) sobre este cine."""
    from .especiales import CATEGORIAS, categorias
    xs = [x for x in hist if x["c"] == cid]
    pasadas = [x for x in xs if x["t"][:10] < hoy]
    if not pasadas:
        return ""
    cats = Counter(cat for x in xs for cat in categorias(x["e"]))
    enlaces = lista([f'<a href="{raiz}especiales/{c}/">{e(CATEGORIAS[c][0].lower())}</a> ({n})'
                     for c, n in comunes(cats)])
    etiquetas = Counter(t for x in xs for t in x["e"])
    recientes, vistos = [], set()
    for x in sorted(pasadas, key=lambda x: x["t"], reverse=True):
        if x["n"] not in vistos:
            vistos.add(x["n"])
            recientes.append(e(x["n"]))
        if len(recientes) == 4:
            break
    return (f'<h3>Sesiones especiales en {e(nombre)}</h3><p>Desde el {_fecha(pasadas[0]["t"][:10])} hemos visto '
            f'{plural(len(pasadas), "sesión especial", "sesiones especiales")} en {e(nombre)}: {enlaces}. '
            f'Lo que más programa: {e(lista([t for t, _ in comunes(etiquetas, 3)]))}. '
            f'Lo último: {lista(recientes)}.</p>')
