"""Guías escritas a mano (contenido/*.md) con datos de la semana incrustados.

Cada archivo `contenido/<ruta>.md` se pinta como una sección «guía» en la página `<ruta>/`
(vose, cine-barato, estrenos) o como página propia (cines). Se escriben en un Markdown mínimo:

    ## Título            ### Subtítulo        párrafos separados por línea en blanco
    - elemento de lista  **negrita**          [texto](url)
    {{bloque}}           (en su propia línea: tabla o lista calculada con los datos)
    <!-- notas -->       (comentarios: no se publican)

Los bloques disponibles están en `BLOQUES` (abajo); si uno no existe, se deja fuera sin romper.
"""

from __future__ import annotations

import html
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"]
DIAS_SING = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def _inline(t: str, raiz: str) -> str:
    t = e(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])_(.+?)_(?!\w)", r"<em>\1</em>", t)

    def link(m):
        url = html.unescape(m.group(2))
        if url.startswith("/"):  # enlaces internos relativos a la raíz del sitio
            url = raiz + url.lstrip("/")
        ext = ' rel="noopener" target="_blank"' if url.startswith("http") else ""
        return f'<a href="{e(url)}"{ext}>{m.group(1)}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, t)


def markdown(texto: str, bloques: dict[str, str], raiz: str = "../") -> str:
    texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)
    out, parrafo, lista = [], [], []

    def cerrar():
        if parrafo:
            out.append(f"<p>{_inline(' '.join(parrafo), raiz)}</p>")
            parrafo.clear()
        if lista:
            out.append("<ul>" + "".join(f"<li>{_inline(x, raiz)}</li>" for x in lista) + "</ul>")
            lista.clear()

    for linea in texto.splitlines():
        s = linea.strip()
        if not s:
            cerrar()
        elif m := re.fullmatch(r"\{\{\s*([\w-]+)\s*\}\}", s):
            cerrar()
            out.append(bloques.get(m.group(1), ""))
        elif m := re.match(r"(#{2,4})\s+(.*)", s):
            cerrar()
            n = len(m.group(1)) + 1  # ## → h3 (el h2 es el título de la página)
            out.append(f"<h{n}>{_inline(m.group(2), raiz)}</h{n}>")
        elif s.startswith(("- ", "* ")):
            if parrafo:
                cerrar()
            lista.append(s[2:])
        else:
            if lista:
                cerrar()
            parrafo.append(s)
    cerrar()
    return "\n".join(out)


def cargar(carpeta: Path) -> dict[str, str]:
    """{ruta: texto} de contenido/*.md (ruta = nombre del archivo sin .md)."""
    if not carpeta.exists():
        return {}
    return {f.stem: f.read_text("utf-8") for f in sorted(carpeta.glob("*.md"))}


# --------------------------------------------------------------------------- bloques de datos
def _wd(t: str) -> int:
    return date.fromisoformat(t[:10]).weekday()


def _eur(x: float) -> str:
    return "gratis" if x == 0 else (f"{x:.2f}".replace(".", ",") if x % 1 else f"{x:.0f}") + " €"


def tabla_cines_vose(por_cine: dict, cines: dict, zonas: dict, raiz: str = "../") -> str:
    filas = []
    for cid, pd in por_cine.items():
        ses = [s for d in pd.values() for ss in d.values() for s in ss]
        vo = [s for s in ses if s.get("v") in ("VOSE", "VO")]
        if not vo:
            continue
        pel = {s["p"] for s in vo}
        filas.append((-len(vo), cines[cid]["nombre"], cid, len(vo), round(100 * len(vo) / len(ses)), len(pel),
                      zonas.get(cines[cid].get("zona"), ("",))[0]))
    if not filas:
        return ""
    filas.sort()
    tr = "".join(f'<tr><td><a href="{raiz}cine/{e(cid)}/">{e(n)}</a></td><td>{e(z)}</td><td>{nvo}</td>'
                 f'<td>{pct} %</td><td>{npel}</td></tr>' for _, n, cid, nvo, pct, npel, z in filas)
    return ('<table class="datos-semana"><caption>Cines con sesiones en versión original esta semana</caption>'
            '<thead><tr><th>Cine</th><th>Zona</th><th>Pases en VO</th><th>% del cine</th><th>Películas</th></tr></thead>'
            f"<tbody>{tr}</tbody></table>")


def tabla_rebajas(por_cine: dict, cines: dict, raiz: str = "../") -> str:
    filas = []
    for cid, pd in por_cine.items():
        ses = [s for d in pd.values() for ss in d.values() for s in ss
               if s.get("pr") is not None and not s.get("pa")]
        if not ses:
            continue
        minimo = min(s["pr"] for s in ses)
        reb: dict[str, set[int]] = defaultdict(set)
        precio_reb: dict[str, float] = {}
        for s in ses:
            if s.get("r"):
                reb[s["r"]].add(_wd(s["t"]))
                precio_reb[s["r"]] = min(precio_reb.get(s["r"], 99), s["pr"])
        txt = "; ".join(f"{r} ({', '.join(DIAS[d] for d in sorted(ds))}): {_eur(precio_reb[r])}"
                        for r, ds in sorted(reb.items(), key=lambda kv: precio_reb[kv[0]]))
        filas.append((minimo, cines[cid]["nombre"], cid, txt or "—"))
    if not filas:
        return ""
    filas.sort()
    tr = "".join(f'<tr><td><a href="{raiz}cine/{e(cid)}/">{e(n)}</a></td><td>{_eur(m)}</td><td>{e(t)}</td></tr>'
                 for m, n, cid, t in filas)
    return ('<table class="datos-semana"><caption>Entrada más barata y rebajas de cada cine esta semana '
            '(precios oficiales publicados)</caption><thead><tr><th>Cine</th><th>Desde</th>'
            f"<th>Rebajas y días</th></tr></thead><tbody>{tr}</tbody></table>")


def estrenos_destacados(nuevos: list[str], por_peli: dict, pelis: dict, tmdb: dict, raiz: str = "../") -> str:
    if not nuevos:
        return ""
    orden = sorted(nuevos, key=lambda p: -sum(len(ss) for d in por_peli[p].values() for ss in d.values()))
    items = []
    for pid in orden[:12]:
        t = tmdb.get(pid) or {}
        ncin = len({c for d in por_peli[pid].values() for c in d})
        vo = any(s.get("v") in ("VOSE", "VO") for d in por_peli[pid].values() for ss in d.values() for s in ss)
        datos = " · ".join(x for x in [", ".join(t.get("generos", [])[:2]),
                                        f"dirige {t['director'][0]}" if t.get("director") else "",
                                        f"{t['duracion']} min" if t.get("duracion") else "",
                                        f"en {ncin} cine{'s' if ncin > 1 else ''}", "con pases en VOSE" if vo else ""] if x)
        rep = t.get("reparto", [])[:3]
        sin = f"Con {', '.join(rep[:-1]) + ' y ' + rep[-1] if len(rep) > 1 else rep[0]}." if rep else ""
        items.append(f'<li><a href="{raiz}pelicula/{e(pid)}/"><strong>{e(pelis[pid]["titulo"])}</strong></a>'
                     f'<br><small class="muted">{e(datos)}</small>{f"<br>{e(sin)}" if sin else ""}</li>')
    return f'<ul class="estrenos-destacados">{"".join(items)}</ul>'


def cines_por_zona(cines: dict, por_cine: dict, zonas: dict, raiz: str = "../") -> str:
    out = []
    for z, (corto, _nombre, barrios) in zonas.items():
        de = sorted((x for x in cines.values() if x.get("zona") == z), key=lambda x: x["nombre"])
        if not de:
            continue
        lis = []
        for x in de:
            ses = [s for d in por_cine.get(x["id"], {}).values() for ss in d.values() for s in ss]
            if ses:
                npel = len({s["p"] for s in ses})
                nvo = sum(1 for s in ses if s.get("v") in ("VOSE", "VO"))
                extra = f"{npel} películas esta semana" + (f", {nvo} pases en VO" if nvo else "")
            else:
                extra = "horarios en su web"
            lis.append(f'<li><a href="{raiz}cine/{e(x["id"])}/">{e(x["nombre"])}</a> '
                       f'<small class="muted">{e(x["cadena"])} · {e(extra)}</small></li>')
        out.append(f'<h4><a href="{raiz}zona/{e(z)}/">{e(corto)}</a></h4><p class="muted">{e(barrios)}</p>'
                   f'<ul>{"".join(lis)}</ul>')
    return "".join(out)


def palabras(html_txt: str) -> int:
    return len(re.sub(r"<[^>]+>", " ", html_txt).split())


GENEROS_FAMILIA = {"Animación", "Familia"}


def es_familiar(pid: str, tmdb: dict) -> bool:
    """Película para ir con niños: TMDB la clasifica como animación o familiar."""
    return bool(set((tmdb.get(pid) or {}).get("generos", [])) & GENEROS_FAMILIA)


def tabla_infantil(por_peli: dict, pelis: dict, tmdb: dict, raiz: str = "../") -> str:
    """Películas familiares de la semana: género, duración, cines, pases de mañana y de fin de semana."""
    filas = []
    for pid, pd in por_peli.items():
        if not es_familiar(pid, tmdb):
            continue
        t = tmdb.get(pid) or {}
        ses = [(cid, s) for d in pd.values() for cid, ss in d.items() for s in ss]
        manana = [s for _, s in ses if s["t"][11:13] < "14"]
        finde = sorted(s["t"] for _, s in ses if _wd(s["t"]) >= 5)
        dur = t.get("duracion") or pelis[pid].get("duracion")
        filas.append((-len(ses), pelis[pid]["titulo"], pid, ", ".join(t.get("generos", [])[:2]),
                      f"{dur} min" if dur else "—", len({c for c, _ in ses}), len(ses), len(manana),
                      f"{DIAS_SING[_wd(finde[0])]} {finde[0][11:16]}" if finde else "—"))
    if not filas:
        return ""
    filas.sort()
    tr = "".join(f'<tr><td><a href="{raiz}pelicula/{e(pid)}/">{e(tit)}</a></td><td>{e(g)}</td><td>{e(d)}</td>'
                 f'<td>{nc}</td><td>{ns}</td><td>{nm}</td><td>{e(fs)}</td></tr>'
                 for _, tit, pid, g, d, nc, ns, nm, fs in filas)
    return ('<table class="datos-semana"><caption>Películas de animación y para toda la familia esta semana</caption>'
            '<thead><tr><th>Película</th><th>Género</th><th>Duración</th><th>Cines</th><th>Pases</th>'
            '<th>Antes de las 14 h</th><th>Primer pase del finde</th></tr></thead>'
            f"<tbody>{tr}</tbody></table>")


def proximos_festivos(desde: str, dias_cartelera: list[str], n: int = 10, raiz: str = "../") -> str:
    """Los próximos festivos de Madrid (nacionales, regionales y de Madrid capital) y si ya hay horarios."""
    from datetime import date as _date

    from .festivos import FESTIVOS_MADRID_CAPITAL, FESTIVOS_REGIONALES
    d0 = _date.fromisoformat(desde)
    capital = {d for s in FESTIVOS_MADRID_CAPITAL.values() for d in s}
    todos = sorted({d for s in FESTIVOS_REGIONALES.values() for d in s} | capital)
    prox = [d for d in todos if d >= d0][:n]
    if not prox:
        return ""
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
             "octubre", "noviembre", "diciembre"]
    tr = []
    for d in prox:
        iso = d.isoformat()
        ambito = "Solo Madrid capital" if d in capital else "Toda la Comunidad"
        horarios = (f'<a href="{raiz}#dia={iso}">ver la cartelera de ese día</a>' if iso in dias_cartelera
                    else "aún no publicados")
        tr.append(f"<tr><td>{DIAS_SING[d.weekday()]} {d.day} de {meses[d.month - 1]} de {d.year}</td>"
                  f"<td>{ambito}</td><td>{horarios}</td></tr>")
    return ('<table class="datos-semana"><caption>Próximos festivos en Madrid</caption>'
            '<thead><tr><th>Día</th><th>Ámbito</th><th>Horarios</th></tr></thead>'
            f'<tbody>{"".join(tr)}</tbody></table>')
