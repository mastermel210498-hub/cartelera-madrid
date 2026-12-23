"""Generación de páginas estáticas para SEO/AdSense a partir de docs/data.

  docs/pelicula/<slug>/index.html   ficha con horarios por cine (7 días)
  docs/cine/<id>/index.html         cartelera del cine (7 días)
  docs/aviso-legal/ · privacidad/ · cookies/ · sobre/
  docs/sitemap.xml · robots.txt · ads.txt (si hay ADSENSE_CLIENT)

Configuración por variables de entorno (en GitHub: Settings → Secrets and variables →
Actions → Variables):
  SITIO_DOMINIO     carteleramadrid.es
  ADSENSE_CLIENT    ca-pub-XXXXXXXXXXXXXXXX   (vacío = sin anuncios)
  SITIO_TITULAR     nombre que aparece en el aviso legal
  SITIO_CONTACTO    email de contacto público
"""

from __future__ import annotations

import hashlib
import html
import re
import json
import os
import shutil
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

from .alias import cargar as cargar_alias, resolver
from .precios import APROX, BARATO, PROMOS, promos_de
from .guias import cines_por_zona, es_familiar, estrenos_destacados, markdown as md, proximos_festivos, tabla_cines_vose
from .guias import es_navidena, tabla_dias_navidad, tabla_infantil, tabla_pelis_navidad, tabla_rebajas
from .guias import cargar as cargar_guias
from . import carteles
from .textos import especiales_cine, tabla_semana_cine
from .textos import bloque_cercanos, descripcion_peli, intro_portada, resumen_cine, resumen_peli, resumen_zona

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

# Plantillas HTML (src/cartelera/plantillas/). Autoescape: lo que no venga marcado como Markup
# se escapa; los trozos de HTML que ya construye este módulo se pasan como Markup.
_JINJA = Environment(loader=PackageLoader("cartelera", "plantillas"), autoescape=select_autoescape(["html"]),
                     keep_trailing_newline=True, trim_blocks=False)


def plantilla(nombre: str):
    return _JINJA.get_template(nombre)

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def cfg() -> dict:
    # `or`: en Actions una variable no definida llega como cadena vacía, no como ausente
    return {
        "dominio": os.getenv("SITIO_DOMINIO") or "carteleramadrid.es",
        "adsense": (os.getenv("ADSENSE_CLIENT") or "").strip(),
        "titular": os.getenv("SITIO_TITULAR") or "[TITULAR]",
        "contacto": os.getenv("SITIO_CONTACTO") or "[EMAIL DE CONTACTO]",
        # GoatCounter (analítica sin cookies): el código de https://<código>.goatcounter.com
        "goatcounter": (os.getenv("GOATCOUNTER") or "").strip().lower(),
    }


def goatcounter_tag(c: dict) -> str:
    cod = c.get("goatcounter") or ""
    if not re.fullmatch(r"[a-z0-9-]{2,40}", cod):
        return ""
    return (f'<script data-goatcounter="https://{cod}.goatcounter.com/count" async '
            f'src="https://gc.zgo.at/count.js"></script>')


def fecha_larga(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month]}"


def seccion_dia(d: str, html_: str) -> str:
    """Bloque de horarios de un día, con ancla para saltar desde `dias_nav`."""
    return f'<section id="d-{d}"><h3>{e(fecha_larga(d)).capitalize()}</h3>{html_}</section>'


def dias_nav(dias_: list[str]) -> str:
    """Chips «Mar 22 · Mié 23…» que saltan a cada día (se quedan fijos arriba al hacer scroll)."""
    if len(dias_) < 2:
        return ""
    # Sin «Hoy/Mañana»: la página se genera unas horas antes de que se lea (y cruza medianoche)
    corto = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]

    def txt(d: str) -> str:
        x = date.fromisoformat(d)
        return f"{corto[x.weekday()]} {x.day}"
    chips = "".join(f'<a href="#d-{d}">{txt(d)}</a>' for d in dias_)
    return f'<nav class="dias-nav" aria-label="Ir a un día">{chips}</nav>'


def menu(raiz: str) -> str:
    """Menú corto en la cabecera de las páginas estáticas (en móvil se desliza en horizontal)."""
    items = [("", "Cartelera hoy"), ("cines/", "Cines"), ("vose/", "VOSE"), ("estrenos/", "Estrenos"),
             ("fin-de-semana/", "Este finde"), ("navidad/", "Navidad"), ("especiales/", "Especiales"),
             ("cine-barato/", "Cine barato"), ("proximos-estrenos/", "Próximamente")]
    return ('<nav class="menu" aria-label="Secciones">'
            + "".join(f'<a href="{raiz}{u}">{t}</a>' for u, t in items) + "</nav>")


# --------------------------------------------------------------------------- plantilla
def migas(c: dict, items: list[tuple[str, str]], raiz: str) -> tuple[str, dict]:
    """[(nombre, ruta)] → (HTML visible, JSON-LD BreadcrumbList)."""
    todos = [("Cartelera Madrid", "")] + items
    html_ = " › ".join(
        f'<a href="{raiz}{e(r)}">{e(n)}</a>' if i < len(todos) - 1 else f"<span>{e(n)}</span>"
        for i, (n, r) in enumerate(todos))
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": f"https://{c['dominio']}/{r}"}
        for i, (n, r) in enumerate(todos)]}
    return f'<nav class="migas" aria-label="Migas de pan">{html_}</nav>', ld


def eventos_ld(ses: list[tuple[dict, dict, dict]], c: dict, limite: int = 60) -> list[dict]:
    """(sesión, película, cine) → ScreeningEvent de schema.org (para resultados enriquecidos)."""
    out = []
    for s, p, cine in sorted(ses, key=lambda x: x[0]["t"])[:limite]:
        ev = {
            "@type": "ScreeningEvent",
            "name": p["titulo"],
            "startDate": datetime.fromisoformat(s["t"]).replace(tzinfo=ZoneInfo("Europe/Madrid")).isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {"@type": "MovieTheater", "name": cine["nombre"],
                         "address": {"@type": "PostalAddress",
                                     "addressLocality": cine.get("localidad") or "Madrid",
                                     "addressRegion": "Madrid", "addressCountry": "ES"}},
            "workPresented": {"@type": "Movie", "name": p["titulo"],
                              "url": f"https://{c['dominio']}/pelicula/{p['id']}/"},
        }
        if s.get("v") in ("VOSE", "VO"):
            ev["subtitleLanguage"] = "es"
        if str(s.get("u", "")).startswith("http"):
            ev["offers"] = {"@type": "Offer", "url": s["u"], "availability": "https://schema.org/InStock"}
            if s.get("pr") is not None and not s.get("pa"):  # solo precio oficial, nunca el aproximado
                ev["offers"].update(price=f"{s['pr']:.2f}", priceCurrency="EUR")
        ev["image"] = f"https://{c['dominio']}/cartel/{p['id']}.svg"  # cartel propio (carteles.py)
        out.append(ev)
    return out


def pagina(c: dict, titulo: str, descripcion: str, cuerpo: str, ruta: str,
           jsonld: dict | list | None = None, raiz: str = "../../", anuncios: bool = True,
           imagen: str | None = None, indexar: bool = True) -> str:
    """Página completa con la plantilla común (plantillas/base.html + pie.html)."""
    lds = jsonld if isinstance(jsonld, list) else ([jsonld] if jsonld else [])
    # sin cartel propio → imagen genérica del sitio (docs/og.png, 1200×630)
    if not (imagen and imagen.startswith("http")):
        imagen = f"https://{c['dominio']}/og.png"
    return plantilla("base.html").render(
        titulo=titulo, descripcion=descripcion, url=f"https://{c['dominio']}/{ruta}", indexar=indexar,
        imagen=imagen, raiz=raiz, adsense=c["adsense"] if anuncios else "",
        jsonld=[Markup(json.dumps(x, ensure_ascii=False)) for x in lds],
        iconos=Markup(iconos(raiz)), goatcounter=Markup(goatcounter_tag(c)), menu=Markup(menu(raiz)),
        cuerpo=Markup(cuerpo), zonas=Markup(zonas_links(raiz)), atribucion=Markup(atribucion_fichas()),
    )


def _fecha_corta(iso: str | None) -> str | None:
    if not iso:
        return None
    d = datetime.fromisoformat(iso)
    return f"{d.day} {MESES[d.month][:3]} {d:%H:%M}"


def filas_estado(idx: dict, sesiones_por_cadena: dict[str, int] | None = None) -> list[dict]:
    """Una fila por cadena: ok / fallo (desde cuándo) / enlace (no publicamos sus horarios)."""
    cines_cad: dict[str, list] = {}
    for x in idx["cines"]:
        cines_cad.setdefault(x["cadena"], []).append(x)
    filas = []
    for cad, lista in cines_cad.items():
        e_ = idx["estado"].get(cad)
        if e_ is None:
            if all(x.get("enlace") for x in lista):
                filas.append({"cadena": cad, "ncines": len(lista), "estado": "enlace", "sesiones": None, "datos": None})
            continue
        filas.append({
            "cadena": cad, "ncines": len(lista), "estado": "ok" if e_.get("ok") else "fallo",
            "desde": _fecha_corta(e_.get("fallo_desde")),
            "sesiones": (sesiones_por_cadena or {}).get(cad, e_.get("sesiones")),
            "datos": _fecha_corta(e_.get("ultimo_ok")) if e_.get("ok") is False else
                     (_fecha_corta(e_.get("ultimo_ok")) or _fecha_corta(idx.get("generado"))),
        })
    orden = {"fallo": 0, "ok": 1, "enlace": 2}
    return sorted(filas, key=lambda f: (orden[f["estado"]], f["cadena"].lower()))


def pagina_estado(c: dict, docs: Path, idx: dict) -> None:
    cad_de = {x["id"]: x["cadena"] for x in idx["cines"]}
    por_cad: dict[str, int] = {}
    for f in (docs / "data" / "dias").glob("*.json"):
        for s_ in json.loads(f.read_text("utf-8")):
            k = cad_de.get(s_["c"])
            if k:
                por_cad[k] = por_cad.get(k, 0) + 1
    cuerpo = plantilla("estado.html").render(
        filas=filas_estado(idx, por_cad), generado=_fecha_corta(idx.get("generado")) or "—", raiz="../")
    out = docs / "estado"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(
        pagina(c, "Estado de los datos · Cartelera Madrid",
               "Cuándo se actualizaron por última vez los horarios de cada cadena de cines de Madrid.",
               cuerpo, "estado/", raiz="../", anuncios=False, indexar=False), "utf-8")


def redirigir(out: Path, url: str, titulo: str) -> None:
    """Página mínima que manda a la URL buena (GitHub Pages no admite redirecciones 301)."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>{e(titulo)} | Cartelera Madrid</title>
<link rel="canonical" href="{e(url)}">
<meta name="robots" content="noindex, follow">
<meta http-equiv="refresh" content="0; url={e(url)}">
</head><body><p>Esta página se ha movido a <a href="{e(url)}">{e(titulo)}</a>.</p>
<script>location.replace({json.dumps(url)})</script></body></html>
""", "utf-8")


def iconos(raiz: str) -> str:
    """Favicon como archivos reales: Google no usa favicons en data: URI."""
    return (f'<link rel="icon" href="{raiz}favicon.ico" sizes="48x48">\n'
            f'<link rel="icon" href="{raiz}favicon.svg" type="image/svg+xml">\n'
            f'<link rel="apple-touch-icon" href="{raiz}apple-touch-icon.png">')


def pagina_404(c: dict) -> str:
    """docs/404.html: GitHub Pages la sirve para cualquier ruta inexistente (raíz absoluta "/")."""
    cuerpo = r"""<article class="card ficha"><div>
<h2>Esta página no existe (o ya no está en cartelera)</h2>
<p id="motivo">Puede que la película haya dejado de proyectarse o que el enlace esté mal escrito.</p>
<ul>
<li><a href="/">Ver la cartelera de hoy</a></li>
<li><a href="/estrenos/">Estrenos</a> · <a href="/vose/">Cine en VOSE</a> · <a href="/especiales/">Sesiones especiales</a> · <a href="/cine-barato/">Cine barato</a></li>
</ul>
<script>
(function(){var m=location.pathname.match(/^\/pelicula\/([^\/]+)/);if(!m)return;
var q=decodeURIComponent(m[1]).replace(/-/g," ");
document.getElementById("motivo").innerHTML='Esa película ya no está en cartelera en Madrid. <a href="/#q='+encodeURIComponent(q)+'">Buscar «'+q.replace(/[<>&"]/g,"")+'» en la cartelera</a>.';})();
</script>
</div></article>"""
    return pagina(c, "Página no encontrada · Cartelera Madrid", "Página no encontrada", cuerpo,
                  "404.html", raiz="/", anuncios=False, indexar=False)


def pie(raiz: str) -> str:
    return plantilla("pie.html").render(raiz=raiz, zonas=Markup(zonas_links(raiz)),
                                        atribucion=Markup(atribucion_fichas())).rstrip("\n")


def fuente_sobre() -> str:
    from .tmdb import fuente_fichas
    if fuente_fichas() == "wikidata":
        return '<a href="https://www.wikidata.org/" rel="noopener">Wikidata</a>'
    return '<a href="https://www.themoviedb.org/" rel="noopener">TMDB</a>'


def atribucion_fichas() -> str:
    """Pie: de dónde salen los datos de las fichas (TMDB o Wikidata, según FICHAS)."""
    from .tmdb import fuente_fichas
    if fuente_fichas() == "wikidata":
        return ('<p class="tmdb">Datos de las fichas: <a href="https://www.wikidata.org/" rel="noopener" '
                'target="_blank">Wikidata</a> (CC0).</p>')
    return ('<p class="tmdb">Datos de las fichas: <a href="https://www.themoviedb.org/" rel="noopener" target="_blank">TMDB</a>.\n'
            'Este producto usa la API de TMDB pero no está respaldado ni certificado por TMDB.</p>')


def otras_cadenas(idx: dict) -> list[tuple[str, str]]:
    return [(o["cadena"], o["web"]) for o in idx.get("otras_cadenas", [])]


def zonas_links(raiz: str) -> str:
    from .cines import ZONAS
    # «Madrid este» y no «Este»: Lighthouse marca «Este» como texto de enlace no descriptivo
    return " · ".join(f'<a href="{raiz}zona/{z}/">{e(zona_corta(z, corto))}</a>' for z, (corto, _f, _b) in ZONAS.items())


def zona_corta(z: str, corto: str) -> str:
    return corto if z == "henares" else f"Madrid {corto.lower()}"


def aprox_cine(cid: str) -> str:
    """Párrafo con el precio aproximado (no oficial) de un cine sin sesiones en la web."""
    ap = APROX.get(cid)
    if not ap:
        return ""
    return (f'\n<p>Entrada general: <span class="tag pr aprox">≈ {e(precio_txt(ap.precio))} aprox.</span> '
            f'<small class="muted">Precio aproximado, no oficial ({e(ap.fuente)}, consultado el '
            f'{e(ap.consultado)}). Confírmalo en su web.</small></p>')


_PARA = {"todos": "para todos", "socios": "con registro/socio", "colectivo": "colectivos"}


def promos_html(promos, h: str = "h3") -> str:
    """Lista de promociones con sus condiciones (no se pueden poner en cada sesión)."""
    if not promos:
        return ""
    lis = "".join(
        f'<li><strong>{e(p.texto)}</strong> <span class="tag {"r" if p.para == "todos" else ""}">'
        f'{e(_PARA[p.para])}</span><br><small class="muted">{e(p.condiciones)} · '
        f'<a href="{e(p.url)}" rel="noopener" target="_blank">ver condiciones ↗</a></small></li>'
        for p in sorted(promos, key=lambda p: (p.para != "todos", p.para)))
    return f'\n<{h}>Promociones y descuentos</{h}>\n<ul class="glosario">{lis}</ul>'


def precio_txt(x: float) -> str:
    return "Gratis" if x == 0 else f"{x:.2f}".replace(".", ",").replace(",00", "") + " €"


def proximos_paginas(c, docs, data, cines, tmdb, por_peli, hoy, noindex: set) -> list[str]:
    """Con preventa.json (sesiones a la venta más allá de la semana): la página /proximos-estrenos/ y una
    ficha para cada película que aún no tiene pases esta semana. Devuelve las URL indexables."""
    f = data / "preventa.json"
    if not f.exists():
        return []
    pre = json.loads(f.read_text("utf-8"))
    titulos = {p["id"]: p["titulo"] for p in pre.get("peliculas", [])}
    ses = [s for s in pre.get("sesiones", []) if s["p"] in titulos and s["p"] not in por_peli
           and s["c"] in cines and s["t"][:10] > hoy]
    if not ses:
        return []
    por_p: dict[str, list[dict]] = defaultdict(list)
    for s in ses:
        por_p[s["p"]].append(s)
    urls = []
    filas = []
    for pid, ss in sorted(por_p.items(), key=lambda kv: (min(x["t"] for x in kv[1]), titulos[kv[0]].lower())):
        ss.sort(key=lambda x: x["t"])
        primero = ss[0]["t"][:10]
        cines_p = sorted({x["c"] for x in ss}, key=lambda cid: cines[cid]["nombre"])
        t = tmdb.get(pid) or {}
        indexar = bool(t.get("id")) and len(ss) >= 3
        nav, bc = migas(c, [("Próximos estrenos", "proximos-estrenos/"), (titulos[pid], f"pelicula/{pid}/")], "../../")
        grupos = []
        for cid in cines_p:
            de_c = [x for x in ss if x["c"] == cid]
            dias_c = sorted({x["t"][:10] for x in de_c})[:2]
            grupos.append(f'<div class="grupo"><div class="quien"><a href="../../cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a>'
                          f'<small>{e(", ".join(fecha_larga(d) for d in dias_c))}</small></div>'
                          f'<div class="pases">{pases_html([x for x in de_c if x["t"][:10] in dias_c])}</div></div>')
        datos = " · ".join(x for x in [", ".join(t.get("director", [])[:1]) and f"De {', '.join(t['director'][:2])}",
                                       ", ".join(t.get("generos", [])[:2]),
                                       f"{t['duracion']} min" if t.get("duracion") else ""] if x)
        cuerpo = f"""{nav}<article class="card ficha"><div>
<h2>{e(titulos[pid])}: estreno y preventa en Madrid</h2>
<p class="meta">{e(datos)}</p>
<p>Todavía no se proyecta esta semana, pero ya hay entradas a la venta: el primer pase que hemos encontrado es el
<strong>{e(fecha_larga(primero))}</strong>, y {len(cines_p)} cine{"s" if len(cines_p) != 1 else ""} de Madrid
{"tienen" if len(cines_p) != 1 else "tiene"} sesiones en preventa ({len(ss)} pases publicados hasta ahora). Abajo, los
primeros pases de cada cine; cada hora enlaza a la compra.</p>
{"".join(grupos)}
<p>Cuando empiece a proyectarse, aquí tendrás todos los horarios de la semana. Más películas a punto de llegar en
<a href="../../proximos-estrenos/">próximos estrenos</a>.</p></div></article>"""
        out = docs / "pelicula" / pid
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, f"{titulos[pid]}: estreno y entradas en preventa en Madrid | Cartelera Madrid",
                   f"{titulos[pid]} en Madrid: estreno el {fecha_larga(primero)}, entradas ya a la venta en "
                   f"{len(cines_p)} cine{'s' if len(cines_p) != 1 else ''}. Primeros pases y enlace de compra.",
                   cuerpo, f"pelicula/{pid}/", [bc], anuncios=indexar, indexar=indexar), "utf-8")
        if indexar:
            urls.append(f"pelicula/{pid}/")
            noindex.discard(f"pelicula/{pid}/")
        else:
            noindex.add(f"pelicula/{pid}/")
        nombres = ", ".join(cines[x]["nombre"] for x in cines_p[:3]) + ("…" if len(cines_p) > 3 else "")
        filas.append(f'<tr><td><a href="../pelicula/{e(pid)}/">{e(titulos[pid])}</a><br><small>{e(nombres)}</small></td>'
                     f'<td>{e(fecha_larga(primero))}</td><td>{len(cines_p)}</td></tr>')
    cuerpo = f"""<article class="card ficha"><div><h2>Próximos estrenos de cine en Madrid</h2>
<p>Películas que todavía no se proyectan esta semana, pero cuyas entradas ya están a la venta en algún cine de
Madrid. La fecha es la del primer pase que hemos encontrado en la venta de los cines que seguimos: puede que
otros cines la estrenen antes o después. Se actualiza varias veces al día.</p>
<table class="datos-semana"><caption>Películas en preventa ({len(filas)})</caption><thead><tr><th>Película</th>
<th>Primer pase</th><th>Cines</th></tr></thead><tbody>{"".join(filas)}</tbody></table>
<p>Lo que ya se proyecta esta semana está en <a href="../estrenos/">estrenos de la semana</a>.</p></div></article>"""
    out = docs / "proximos-estrenos"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(
        pagina(c, "Próximos estrenos de cine en Madrid: entradas ya a la venta | Cartelera Madrid",
               f"{len(filas)} películas con entradas en preventa en cines de Madrid: fecha del primer pase, cines "
               f"y enlace de compra.", cuerpo, "proximos-estrenos/", raiz="../"), "utf-8")
    return ["proximos-estrenos/", *urls]


def ranking_paginas(c, docs, data, por_peli, pelis, hoy, existentes) -> list[str]:
    """/ranking/ y /ranking/AAAA-MM/ (ver ranking.py). Devuelve las URL para el sitemap."""
    from . import ranking
    r = ranking.actualizar(data, por_peli, {pid: p["titulo"] for pid, p in pelis.items()}, hoy)
    base = docs / "ranking"
    shutil.rmtree(base, ignore_errors=True)
    urls = []
    for mes in ranking.meses(r):
        res = ranking.pagina_mes(r, mes, hoy, existentes)
        if not res:
            continue
        titulo, desc, cuerpo = res
        nav, bc = migas(c, [("Ranking mensual", "ranking/"), (ranking.nombre_mes(mes).capitalize(), f"ranking/{mes}/")],
                        "../../")
        out = base / mes
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, titulo, desc, f'{nav}<article class="card ficha"><div>{cuerpo}</div></article>',
                   f"ranking/{mes}/", [bc], raiz="../../"), "utf-8")
        urls.append(f"ranking/{mes}/")
    if urls:
        (base / "index.html").write_text(
            pagina(c, "Ranking mensual de películas en los cines de Madrid | Cartelera Madrid",
                   "Las películas más programadas cada mes en los cines de Madrid: pases, cines, días en cartelera y "
                   "versión original.", f'<article class="card ficha"><div>{ranking.pagina_indice(r)}</div></article>',
                   "ranking/", raiz="../"), "utf-8")
        urls.insert(0, "ranking/")
    return urls


def guia_paginas(c, docs, data, hist, hoy, existentes) -> list[str]:
    """/guia/ y /guia/AAAA-MM/: guía mensual automática (ver guia.py). URL indexables para el sitemap."""
    from . import guia, ranking
    leer = lambda n, d: json.loads((data / n).read_text("utf-8")) if (data / n).exists() else d  # noqa: E731
    r = leer("ranking.json", {"dias": {}, "titulos": {}})
    pv, es = leer("preventa.json", {}), leer("especiales.json", [])
    base = docs / "guia"
    shutil.rmtree(base, ignore_errors=True)
    meses = [m for m in ranking.meses(r) if m <= hoy[:7]]
    datos = {m: guia.datos_mes(m, r, hist, pv, es, hoy) for m in meses}
    buenos = [m for m in meses if guia.indexable(datos[m])]
    urls = []

    def enlace(a: dict) -> Markup:
        t = e(a["titulo"])
        return Markup(f'<a href="../../pelicula/{e(a["p"])}/">{t}</a>' if a["p"] in existentes else t)

    for m in buenos:
        d = datos[m]
        cuerpo = plantilla("guia_mes.html").render(
            d=d, n=guia.n, fecha=guia.fecha, enlace=enlace, raiz="../../",
            otros=[(o, datos[o]["nombre"]) for o in buenos if o != m])
        nav, bc = migas(c, [("Guía del mes", "guia/"), (d["nombre"].capitalize(), f"guia/{m}/")], "../../")
        out = base / m
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, guia.titulo(d), guia.descripcion(d), f"{nav}{cuerpo}", f"guia/{m}/", [bc], raiz="../../"),
            "utf-8")
        urls.append(f"guia/{m}/")
    if buenos:  # /guia/ → la del mes en curso
        actual = buenos[0]
        redirigir(base, f"https://{c['dominio']}/guia/{actual}/", f"Cine en Madrid en {datos[actual]['nombre']}")
    return urls


def especiales_paginas(c, docs, data, dias, por_peli, pelis, cines, hoy, listado_tematico, guia,
                       esp_html, n_esp, tipos) -> list[str]:
    """/especiales/ (todas las de la semana + enlaces por tipo) y /especiales/<tipo>/ con el histórico
    propio de sesiones especiales (ver especiales.py). Devuelve las URL indexables para el sitemap."""
    from . import especiales as esp
    semana = [s for pd in por_peli.values() for d in pd.values() for ss in d.values() for s in ss]
    hist = esp.actualizar(data, semana, {pid: p["titulo"] for pid, p in pelis.items()}, hoy)
    urls, enlaces = [], []
    base = docs / "especiales"
    shutil.rmtree(base, ignore_errors=True)
    for cat, (corto, titulo, desc) in esp.CATEGORIAS.items():
        h = esp.de_categoria(hist, cat)
        prox = [s for s in semana if cat in esp.categorias(s.get("e"))]
        lista, n, _ = listado_tematico(lambda s, cat=cat: cat in esp.categorias(s.get("e")), "../../")
        indexar = esp.indexable(h, prox)
        if not h and not prox:
            continue
        nav, bc = migas(c, [("Sesiones especiales", "especiales/"), (corto, f"especiales/{cat}/")], "../../")
        cuerpo = f"""{nav}<article class="card ficha"><div><h2>{e(titulo.split(":")[0])}</h2>
<p>{f"Esta semana hay <strong>{n} sesi{'ones' if n != 1 else 'ón'}</strong> de este tipo en cines de Madrid." if n else
    "Esta semana no hemos encontrado sesiones de este tipo; abajo tienes qué cines las suelen programar."}</p>
{esp.resumen(h, hoy)}
{guia(f"especiales-{cat}", raiz="../../", saltar=False)}
<h3 id="horarios">Próximas sesiones</h3>
{lista or "<p>No hay sesiones publicadas para los próximos días.</p>"}
<h3>Qué cines lo programan</h3>
{esp.tabla_cines(h, cines)}
{f'<h3>Lo último que se ha programado</h3>{esp.titulos_recientes(h, hoy)}' if esp.titulos_recientes(h, hoy) else ""}
<p><a href="../">Todas las sesiones especiales de la semana</a></p></div></article>"""
        out = base / cat
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, f"{titulo} | Cartelera Madrid", desc, cuerpo, f"especiales/{cat}/",
                   [bc, *esp.jsonld_eventos(prox, cines, pelis, c["dominio"])], raiz="../../",
                   anuncios=indexar, indexar=indexar), "utf-8")
        if indexar:
            urls.append(f"especiales/{cat}/")
        enlaces.append(f'<li><a href="{cat}/"><strong>{e(corto)}</strong></a>: {n} esta semana · '
                       f'{(nv := len([x for x in h if x["t"][:10] < hoy]))} vista{"s" if nv != 1 else ""} desde que llevamos la cuenta</li>')
    semana_esp = [s for s in semana if s.get("e")]
    cuerpo = f"""<article class="card ficha"><div><h2>Sesiones especiales de cine en Madrid</h2>
<p>No todo es cartelera: esta semana hay <strong>{n_esp} sesiones especiales</strong> en cines de Madrid. Aquí las
reunimos todas: {e(", ".join(tipos)) or "—"}.</p>
<h3>Por tipo</h3><ul class="lista-cines">{"".join(enlaces)}</ul>
{guia("especiales", saltar=False)}
<ul class="glosario">
<li><strong>Sesión TETA (con bebés):</strong> pases pensados para ir con bebés, con luz tenue y volumen más bajo.</li>
<li><strong>Coloquio / Encuentro / Presentación:</strong> el equipo de la película o invitados hablan con el público antes o después del pase.</li>
<li><strong>Ciclo:</strong> programación temática del cine (retrospectivas, clásicos, cine de autor).</li>
<li><strong>Ópera, zarzuela y ballet:</strong> retransmisiones o grabaciones de grandes teatros en pantalla grande.</li>
</ul><h3 id="horarios">Todas las de esta semana</h3>{esp_html or "<p>No hay sesiones especiales estos días.</p>"}</div></article>"""
    base.mkdir(parents=True, exist_ok=True)
    (base / "index.html").write_text(
        pagina(c, "Sesiones especiales de cine en Madrid: coloquios, sesiones con bebés, ciclos, ópera y ballet",
               f"{n_esp} sesiones especiales esta semana en cines de Madrid: coloquios, sesiones TETA con bebés, "
               f"ciclos, ópera, ballet y más.", cuerpo, "especiales/",
               esp.jsonld_eventos(semana_esp, cines, pelis, c["dominio"]), raiz="../", anuncios=n_esp > 0), "utf-8")
    return ["especiales/", *urls]


def pases_html(ses: list[dict]) -> str:
    out = []
    for s in sorted(ses, key=lambda x: x["t"]):
        tags = f'<span class="tag v">{e(s["v"])}</span>' if s.get("v") else ""
        tags += "".join(f'<span class="tag e">{e(x)}</span>' for x in s.get("e", []))
        tags += "".join(f'<span class="tag">{e(x)}</span>' for x in s.get("f", []))
        if s.get("r"):
            tags += f'<span class="tag r">{e(s["r"])}</span>'
        if s.get("pr") is not None and s.get("pa"):
            tags += (f'<span class="tag pr aprox" title="Precio aproximado, no oficial">'
                     f'≈ {e(precio_txt(s["pr"]))} aprox.</span>')
        elif s.get("pr") is not None:
            tags += f'<span class="tag pr">{e(precio_txt(s["pr"]))}</span>'
        u = s.get("u") if str(s.get("u", "")).startswith("http") else None
        h = s["t"][11:16]
        out.append(f'<a class="pase" href="{e(u)}" rel="nofollow noopener" target="_blank">{h}{tags}</a>'
                   if u else f'<span class="pase">{h}{tags}</span>')
    return "".join(out)


PASES_MIN_INDEXAR = 3


def es_floja(por_dia: dict, t: dict | None) -> bool:
    """Ficha con poco contenido propio: menos de 3 pases en la semana (sesión suelta, evento,
    ciclo) o sin datos de TMDB (sin género, reparto ni descripción). AdSense las cuenta como
    «contenido de poco valor» (14-dic-2026): siguen publicadas para quien llega desde la
    portada, pero con noindex, fuera del sitemap y sin anuncios."""
    pases = sum(len(ss) for d in por_dia.values() for ss in d.values())
    return pases < PASES_MIN_INDEXAR or not (t or {}).get("id")


def titulo_peli(titulo: str, ncines: int, vose: bool, maximo: int = 62) -> str:
    """<title> de la ficha de película. Google corta hacia los 60 caracteres: se usa la variante
    más completa que cabe. Lleva «cartelera» porque es la búsqueda más común («wild horse nine
    cartelera», Search Console dic-2026) y Google resalta las palabras de la consulta."""
    n = f"{ncines} cine{'s' if ncines != 1 else ''}"
    for t in (f"{titulo}: cartelera y horarios en Madrid ({n}{', VOSE' if vose else ''})",
              f"{titulo}: cartelera y horarios en Madrid ({n})",
              f"{titulo}: cartelera y horarios en Madrid",
              f"{titulo}: cartelera en Madrid"):
        if len(t) <= maximo:
            return t
    return f"Cartelera {titulo} en Madrid"  # títulos muy largos: "Cartelera" delante, que no se corte


def _desde(desde: float | None) -> str:
    if desde is None:
        return ""
    return ", con pases gratis" if desde == 0 else f", desde {precio_txt(desde)}"


def desc_peli(titulo: str, director: str | None, pases_cine: dict[str, int], nombres: dict[str, str],
              nvose: int, desde: float | None = None, maximo: int = 158) -> str:
    """Meta description: datos concretos (pases, cines, VOSE, precio más barato oficial y los cines
    con más pases) en vez de una frase genérica. Se recorta quitando partes, de menos a más útil."""
    total, ncines = sum(pases_cine.values()), len(pases_cine)
    top = [nombres[c] for c, _ in sorted(pases_cine.items(), key=lambda kv: (-kv[1], nombres[kv[0]]))[:3]]
    # «Dónde ver … en Madrid» es otra búsqueda muy repetida (CTR del 11 % en El director)
    cab = (f"Dónde ver {titulo}{f' de {director}' if director else ''} en Madrid: {total} "
           f"pase{'s' if total != 1 else ''} esta semana en {ncines} cine{'s' if ncines != 1 else ''}")
    cab_corta = (f"Dónde ver {titulo} en Madrid: {total} pase{'s' if total != 1 else ''} esta semana en "
                 f"{ncines} cine{'s' if ncines != 1 else ''}")
    vose = f", {nvose} en VOSE" if nvose else ""
    pr = _desde(desde)
    lista = f" ({', '.join(top)}{'…' if ncines > 3 else ''})" if top else ""
    cola = ". Horarios de hoy y entradas."
    for d in (cab + vose + pr + lista + cola, cab + vose + pr + cola, cab_corta + vose + pr + cola,
              cab_corta + vose + cola, cab_corta + pr + cola, cab_corta + cola):
        if len(d) <= maximo:
            return d
    return (cab_corta + vose + cola)[: maximo - 1].rsplit(" ", 1)[0] + "…"


def titulo_cine(nombre: str, con_precio: bool, maximo: int = 62) -> str:
    for t in ((f"{nombre}: cartelera, horarios y precios | Cartelera Madrid",
               f"{nombre}: cartelera, horarios y precios") if con_precio else ()) + (
              f"{nombre}: cartelera y horarios hoy | Cartelera Madrid",
              f"{nombre}: cartelera y horarios hoy"):
        if len(t) <= maximo:
            return t
    return f"{nombre}: cartelera"


def desc_cine(nombre: str, loc: str, npel: int, precios: list[float], aprox: float | None,
              rebajas: list[str], maximo: int = 158) -> str:
    """Meta description de la ficha de un cine con sesiones: nº de películas, rango de precios
    oficiales (o el aproximado, marcado como tal) y la rebaja principal (día del espectador…)."""
    cab = f"Cartelera de {nombre} ({loc}) hoy: {npel} película{'s' if npel != 1 else ''}"
    if precios:
        lo, hi = min(precios), max(precios)
        pr = f", entradas de {precio_txt(lo)} a {precio_txt(hi)}" if hi > lo else f", entrada {precio_txt(lo)}"
        if lo == 0 and hi > 0:
            pr = f", entradas hasta {precio_txt(hi)} y pases gratis"
    elif aprox is not None:
        pr = f", entrada ≈ {precio_txt(aprox)} (aprox.)"
    else:
        pr = ""
    rb = f" ({', '.join(rebajas[:2])})" if rebajas else ""
    cola = ". Horarios de la semana y entradas."
    for d in (cab + pr + rb + cola, cab + pr + cola, cab + cola):
        if len(d) <= maximo:
            return d
    return (cab + cola)[: maximo - 1].rsplit(" ", 1)[0] + "…"


# --------------------------------------------------------------------------- generar
def generar(docs: Path) -> dict:
    c = cfg()
    data = docs / "data"
    idx = json.loads((data / "index.json").read_text("utf-8"))
    pelis = {p["id"]: p for p in idx["peliculas"]}
    cines = {x["id"]: x for x in idx["cines"]}
    hoy = date.today().isoformat()
    dias = [d for d in idx["dias"] if d >= hoy][:7] or idx["dias"][-7:]
    tmdb_f = data / "tmdb.json"
    tmdb = json.loads(tmdb_f.read_text("utf-8")) if tmdb_f.exists() else {}
    noindex: set[str] = set()
    # Carteles propios (no los de TMDB ni los de las cadenas: tienen derechos de autor)
    carteles.generar(docs, {pid: p["titulo"] for pid, p in pelis.items()}, tmdb)

    por_peli: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    por_cine: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for d in dias:
        f = data / "dias" / f"{d}.json"
        if not f.exists():
            continue
        for s in json.loads(f.read_text("utf-8")):
            if s["p"] in pelis and s["c"] in cines:
                por_peli[s["p"]][d][s["c"]].append(s)
                por_cine[s["c"]][d][s["p"]].append(s)

    for sub in ("pelicula", "cine", "zona", "estrenos"):
        shutil.rmtree(docs / sub, ignore_errors=True)
    urls = [""]

    # Todos los cines del registro (si una cadena falla un día, su página no desaparece)
    from .cines import CINES, ZONAS
    for x in CINES:
        if x.id not in cines:
            cines[x.id] = {**x.model_dump(exclude_none=True), "enlace": True}
        else:
            cines[x.id] = {**x.model_dump(exclude_none=True), **cines[x.id]}

    # ---- histórico: primera/última vez que vimos cada película (no perder URLs indexadas)
    hist_f = data / "historico.json"
    hist = json.loads(hist_f.read_text("utf-8")) if hist_f.exists() else {}
    meta = hist.pop("_meta", {"desde": hoy})
    for pid, porDia in por_peli.items():
        h = hist.setdefault(pid, {"primera": min(porDia)})
        h.update(titulo=pelis[pid]["titulo"], ultima=max(porDia, default=h.get("ultima", hoy)))
        h["primera"] = min(h["primera"], min(porDia))
        h.pop("poster", None)  # ya no se guardan carteles de terceros
    limite = (date.fromisoformat(hoy) - timedelta(days=60)).isoformat()
    hist = {k: v for k, v in hist.items() if v.get("ultima", hoy) >= limite}
    hist_f.write_text(json.dumps({"_meta": meta, **hist}, ensure_ascii=False, indent=0), "utf-8")

    # ---- películas
    for pid, porDia in por_peli.items():
        p = pelis[pid]
        floja = es_floja(porDia, tmdb.get(pid))
        ncines = len({cid for d in porDia.values() for cid in d})
        nvose = sum(1 for d in porDia.values() for ss in d.values() for x in ss if x.get("v") in ("VOSE", "VO"))
        _t = tmdb.get(pid) or {}
        pases_cine = Counter(cid for d in porDia.values() for cid, ss in d.items() for _ in ss)
        desde = min((x["pr"] for d in porDia.values() for ss in d.values() for x in ss
                     if x.get("pr") is not None and not x.get("pa")), default=None)
        desc = desc_peli(p["titulo"], (_t.get("director") or [None])[0], pases_cine,
                         {cid: cines[cid]["nombre"] for cid in pases_cine}, nvose, desde)
        bloques = []
        for d in dias:
            if d not in porDia:
                continue
            filas = "".join(
                f'<div class="grupo"><div class="quien"><a href="../../cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a>'
                f'<small>{e(cines[cid].get("localidad") or cines[cid]["cadena"])}</small></div>'
                f'<div class="pases">{pases_html(ss)}</div></div>'
                for cid, ss in sorted(porDia[d].items(), key=lambda kv: cines[kv[0]]["nombre"])
            )
            bloques.append(seccion_dia(d, filas))
        poster = (f'<img class="poster grande" src="../../cartel/{e(pid)}.svg" '
                  f'alt="Cartel de {e(p["titulo"])}" loading="lazy" onerror="this.remove()">')
        meta_txt = " · ".join(x for x in [f"{p['duracion']} min" if p.get("duracion") else "",
                                          f"{ncines} cine{'s' if ncines != 1 else ''} en Madrid",
                                          f"{nvose} sesi{'ones' if nvose != 1 else 'ón'} en VOSE" if nvose else ""] if x)
        nav, bc = migas(c, [("Películas", ""), (p["titulo"], f"pelicula/{pid}/")], "../../")
        t = tmdb.get(pid) or {}
        info = ""
        if t.get("id"):
            datos = []
            if t.get("director"):
                datos.append(f"<dt>Dirección</dt><dd>{e(', '.join(t['director']))}</dd>")
            if t.get("reparto"):
                datos.append(f"<dt>Reparto</dt><dd>{e(', '.join(t['reparto']))}</dd>")
            if t.get("generos"):
                datos.append(f"<dt>Género</dt><dd>{e(', '.join(t['generos']))}</dd>")
            if t.get("estreno"):
                datos.append(f"<dt>Estreno</dt><dd>{e(t['estreno'][:4])}</dd>")
            if t.get("original") and t["original"].lower() != p["titulo"].lower():
                datos.append(f"<dt>Título original</dt><dd>{e(t['original'])}</dd>")
            if t.get("nota") and t.get("fuente") != "wikidata":
                datos.append(f'<dt>Nota TMDB</dt><dd>{t["nota"]}/10</dd>')
            texto = descripcion_peli(p["titulo"], t)
            sobre = f'<p class="sinopsis">{e(texto)}</p>' if texto else ""
            info = (f'{sobre}<dl class="datos">{"".join(datos)}</dl>'
                    f'<p class="fuente">Datos de la ficha: <a href="{e(t.get("url", ""))}" rel="noopener" target="_blank">{"Wikidata" if t.get("fuente") == "wikidata" else "TMDB"}</a></p>')
            if not meta_txt.startswith(str(t.get("duracion", "x"))) and t.get("duracion") and not p.get("duracion"):
                meta_txt = f"{t['duracion']} min · " + meta_txt
        cuerpo = f"""{nav}<article class="card ficha">{poster}<div>
<h2>{e(p['titulo'])}: horarios en cines de Madrid</h2><p class="meta">{e(meta_txt)}</p>
{dias_nav([d for d in dias if d in porDia])}
{info}
{resumen_peli(pid, porDia, cines, pelis, tmdb, por_peli)}
<h3 class="titulo-horarios">Dónde verla en Madrid</h3>
<p>Dónde ver <strong>{e(p['titulo'])}</strong> en Madrid hoy y esta semana. Pulsa una hora para ir a la compra de
entradas en la web del cine.</p>
{''.join(bloques)}
<p class="volver"><a href="../../#q={e(p['titulo'])}">Filtrar por hora, VOSE o cercanía en la cartelera interactiva →</a></p>
</div></article>"""
        evs = [(x, p, cines[cid]) for d in porDia.values() for cid, ss in d.items() for x in ss]
        movie = {"@context": "https://schema.org", "@type": "Movie", "name": p["titulo"],
                 "url": f"https://{c['dominio']}/pelicula/{pid}/"}
        movie["image"] = f"https://{c['dominio']}/cartel/{pid}.svg"
        if p.get("duracion") or t.get("duracion"):
            movie["duration"] = f"PT{p.get('duracion') or t['duracion']}M"
        if descripcion_peli(p["titulo"], t):
            movie["description"] = descripcion_peli(p["titulo"], t)
        if t.get("director"):
            movie["director"] = [{"@type": "Person", "name": n} for n in t["director"]]
        if t.get("reparto"):
            movie["actor"] = [{"@type": "Person", "name": n} for n in t["reparto"]]
        if t.get("generos"):
            movie["genre"] = t["generos"]
        if t.get("estreno"):
            movie["datePublished"] = t["estreno"]

        lista = {"@context": "https://schema.org", "@graph": eventos_ld(evs, c)}
        out = docs / "pelicula" / pid
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, titulo_peli(p["titulo"], ncines, bool(nvose)), desc, cuerpo,
                   f"pelicula/{pid}/", [movie, bc, lista], anuncios=not floja, indexar=not floja), "utf-8")
        if floja:  # pase suelto o sin ficha: la página sirve al usuario, pero ni Google ni anuncios
            noindex.add(f"pelicula/{pid}/")
        else:
            urls.append(f"pelicula/{pid}/")

    # Películas que ya no están en cartelera: la URL sigue viva 60 días (no perder posicionamiento)
    alias = cargar_alias(data)
    for pid, h in hist.items():
        if pid in por_peli:
            continue
        destino = resolver(pid, alias)
        if destino != pid:  # duplicado fusionado: la URL vieja lleva a la buena
            redirigir(docs / "pelicula" / pid, f"https://{c['dominio']}/pelicula/{destino}/",
                      pelis.get(destino, {}).get("titulo") or h["titulo"])
            noindex.add(f"pelicula/{pid}/")
            continue
        nav, bc = migas(c, [("Películas", ""), (h["titulo"], f"pelicula/{pid}/")], "../../")
        cuerpo = f"""{nav}<article class="card ficha"><div>
<h2>{e(h['titulo'])}</h2>
<p><strong>Ahora mismo no hay sesiones de {e(h['titulo'])} en los cines de Madrid que seguimos.</strong>
La vimos en cartelera por última vez el {e(fecha_larga(h['ultima']))}.</p>
<p>Puede que siga en alguna sala que no aparece aquí: consulta también
{" · ".join(f'<a href="{e(u)}" rel="noopener" target="_blank">{e(n)}</a>' for n, u in otras_cadenas(idx))}.</p>
<p>Mira <a href="../../">qué hay en cartelera hoy</a> o los <a href="../../estrenos/">estrenos de la semana</a>.</p>
</div></article>"""
        out = docs / "pelicula" / pid
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, f"{h['titulo']}: ya no está en cartelera en Madrid | Cartelera Madrid",
                   f"{h['titulo']} ya no tiene sesiones en los cines de Madrid. Última vez en cartelera: "
                   f"{fecha_larga(h['ultima'])}.", cuerpo, f"pelicula/{pid}/", [bc], anuncios=False,
                   indexar=False), "utf-8")
        noindex.add(f"pelicula/{pid}/")

    # ---- preventa: /proximos-estrenos/ y fichas de películas que aún no están en la semana
    urls += proximos_paginas(c, docs, data, cines, tmdb, por_peli, hoy, noindex)

    # ---- cines
    con_datos = {cid for cid in cines if por_cine.get(cid)}
    esp_f = data / "especiales.json"
    hist_esp = json.loads(esp_f.read_text("utf-8")) if esp_f.exists() else []
    for cid, cine in cines.items():
        porDia = por_cine.get(cid, {})
        zona = ZONAS.get(cine.get("zona", ""), ("", "Madrid", ""))[1]
        loc = cine.get("localidad") or "Madrid"
        nav, bc = migas(c, [(f"Cines en {zona}", f"zona/{cine.get('zona', '')}/"),
                            (cine["nombre"], f"cine/{cid}/")], "../../")
        web = cine.get("web", "")
        if cine.get("enlace") or not porDia:
            cuerpo = f"""{nav}<article class="card ficha"><div><h2>{e(cine['nombre'])}</h2>
<p class="meta">{e(cine['cadena'])} · {e(loc)}</p>
<p>Consulta la cartelera y los horarios de {e(cine['nombre'])} directamente en
<a href="{e(web)}" rel="noopener" target="_blank">la web de {e(cine['cadena'])} ↗</a>.</p>{aprox_cine(cid)}{promos_html(promos_de(cid, cine['cadena']))}
{especiales_cine(cid, cine["nombre"], hist_esp, hoy)}
{bloque_cercanos(cid, cines, "../../", con_datos)}
<p>Más cines: <a href="../../zona/{e(cine.get('zona', ''))}/">cines en {e(zona)}</a>.</p></div></article>"""
            desc = f"Cartelera y horarios de {cine['nombre']} ({cine['cadena']}) en {loc}."
            evs = []
        else:
            bloques = []
            for d in dias:
                if d not in porDia:
                    continue
                filas = "".join(
                    f'<div class="grupo"><div class="quien"><a href="../../pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a></div>'
                    f'<div class="pases">{pases_html(ss)}</div></div>'
                    for pid, ss in sorted(porDia[d].items(), key=lambda kv: pelis[kv[0]]["titulo"].lower())
                )
                bloques.append(seccion_dia(d, filas))
            npel = len({pid for d in porDia.values() for pid in d})
            todas = [x for d in porDia.values() for ss in d.values() for x in ss]
            exactos = [x["pr"] for x in todas if x.get("pr") is not None and not x.get("pa")]
            aproxs = [x["pr"] for x in todas if x.get("pr") is not None and x.get("pa")]
            rebajas = [r for r, _ in Counter(x["r"] for x in todas if x.get("r")).most_common()]
            desc = desc_cine(cine["nombre"], loc, npel, exactos, min(aproxs) if aproxs else None, rebajas)
            cuerpo = f"""{nav}<article class="card ficha"><div><h2>Cartelera de {e(cine['nombre'])}</h2>
<p class="meta">{e(cine['cadena'])} · {e(loc)} · {npel} películas · <a href="{e(web)}" rel="noopener" target="_blank">web del cine ↗</a></p>
{dias_nav([d for d in dias if d in porDia])}
{promos_html(promos_de(cid, cine['cadena']))}
{tabla_semana_cine(porDia)}
{''.join(bloques)}
{resumen_cine(cid, cine, porDia, por_peli, pelis, tmdb)}
{especiales_cine(cid, cine["nombre"], hist_esp, hoy)}
{bloque_cercanos(cid, cines, "../../", con_datos)}
<p>Más cines: <a href="../../zona/{e(cine.get('zona', ''))}/">cines en {e(zona)}</a>.</p></div></article>"""
            evs = [(x, pelis[pid], cine) for d in porDia.values() for pid, ss in d.items() for x in ss]
        teatro = {"@context": "https://schema.org", "@type": "MovieTheater", "name": cine["nombre"],
                  "url": f"https://{c['dominio']}/cine/{cid}/",
                  "address": {"@type": "PostalAddress", "addressLocality": loc,
                              "addressRegion": "Madrid", "addressCountry": "ES"}}
        if cine.get("lat"):
            teatro["geo"] = {"@type": "GeoCoordinates", "latitude": cine["lat"], "longitude": cine["lon"]}
        if web:
            teatro["sameAs"] = web
        lds = [teatro, bc] + ([{"@context": "https://schema.org", "@graph": eventos_ld(evs, c)}] if evs else [])
        out = docs / "cine" / cid
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, titulo_cine(cine["nombre"], any(x[0].get("pr") is not None for x in evs)), desc, cuerpo,
                   f"cine/{cid}/", lds, anuncios=bool(evs)), "utf-8")
        urls.append(f"cine/{cid}/")

    # ---- zonas
    for z, (_corto, nombre, barrios) in ZONAS.items():
        de_zona = sorted((x for x in cines.values() if x.get("zona") == z), key=lambda x: x["nombre"])
        if not de_zona:
            continue
        filas = []
        for x in de_zona:
            pd_ = por_cine.get(x["id"], {})
            hoy_d = dias[0] if dias else None
            pel_hoy = sorted({pelis[pid]["titulo"] for pid in pd_.get(hoy_d, {})}) if hoy_d else []
            if pel_hoy:
                extra = f"{len(pel_hoy)} películas hoy: " + ", ".join(e(t) for t in pel_hoy[:8]) + ("…" if len(pel_hoy) > 8 else "")
            else:
                extra = f'horarios en <a href="{e(x.get("web", ""))}" rel="noopener" target="_blank">su web ↗</a>'
            filas.append(f'<li><a href="../../cine/{e(x["id"])}/"><strong>{e(x["nombre"])}</strong></a> '
                         f'<small>({e(x.get("localidad", ""))} · {e(x["cadena"])})</small><br>{extra}</li>')
        nav, bc = migas(c, [(f"Cines en {nombre}", f"zona/{z}/")], "../../")
        cuerpo = f"""{nav}<article class="card ficha"><div>
<h2>Cines en {e(nombre)}: cartelera y horarios</h2>
<p>{len(de_zona)} cines en {e(nombre)}: {e(barrios)}. Entra en cada uno para ver sus horarios de hoy y de
esta semana, o usa la <a href="../../">cartelera interactiva</a> para ordenarlos por cercanía.</p>
<ul class="lista-cines">{''.join(filas)}</ul>
{resumen_zona(nombre, de_zona, por_cine, por_peli, pelis, lambda pid: es_familiar(pid, tmdb))}</div></article>"""
        lista = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": f"https://{c['dominio']}/cine/{x['id']}/",
             "name": x["nombre"]} for i, x in enumerate(de_zona)]}
        out = docs / "zona" / z
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, f"Cines en {nombre}: cartelera y horarios hoy | Cartelera Madrid",
                   f"Todos los cines en {nombre} ({barrios}): cartelera de hoy, horarios y sesiones en VOSE.",
                   cuerpo, f"zona/{z}/", [lista, bc]), "utf-8")
        urls.append(f"zona/{z}/")

    # ---- estrenos de la semana (películas vistas por primera vez en los últimos 7 días)
    hace7 = (date.fromisoformat(hoy) - timedelta(days=7)).isoformat()
    arranque = (date.fromisoformat(meta["desde"]) + timedelta(days=3)).isoformat()  # evitar "todo es estreno" al empezar
    # "estreno" = primera sesión vista en los últimos 7 días o más adelante esta semana
    nuevos = sorted((pid for pid, h in hist.items() if pid in por_peli and h["primera"] >= max(hace7, arranque)),
                    key=lambda pid: pelis[pid]["titulo"].lower())
    items = "".join(
        f'<li><a href="../pelicula/{e(pid)}/"><strong>{e(pelis[pid]["titulo"])}</strong></a> — en '
        f'{len({cid for d in por_peli[pid].values() for cid in d})} cines desde el {e(fecha_larga(hist[pid]["primera"]))}</li>'
        for pid in nuevos)
    guias = cargar_guias(docs.parent / "contenido")
    bloques_guia = {
        "tabla_cines_vose": tabla_cines_vose(por_cine, cines, ZONAS),
        "tabla_rebajas": tabla_rebajas(por_cine, cines),
        "estrenos_destacados": estrenos_destacados(nuevos, por_peli, pelis, tmdb),
        "cines_por_zona": cines_por_zona(cines, por_cine, ZONAS),
        "tabla_infantil": tabla_infantil(por_peli, pelis, tmdb),
        "proximos_festivos": proximos_festivos(hoy, dias),
        "dias_navidad": tabla_dias_navidad(hoy, por_peli),
        "pelis_navidad": tabla_pelis_navidad(por_peli, pelis),
    }

    def guia(ruta: str, raiz: str = "../", saltar: bool = True) -> str:
        if ruta not in guias:
            return ""
        txt = f'<section class="guia">{md(guias[ruta], bloques_guia, raiz)}</section>'
        if not saltar:
            return txt
        return (f'<p class="saltar"><a href="#horarios">Ir directamente a los horarios ↓</a></p>'
                f'{txt}<h3 id="horarios" class="titulo-horarios">Horarios</h3>')

    nav, bc = migas(c, [("Estrenos de la semana", "estrenos/")], "../")
    cuerpo = f"""{nav}<article class="card ficha"><div><h2>Estrenos de cine en Madrid esta semana</h2>
<p>Películas que llegan o han llegado esta semana a los cines de Madrid{f": {len(nuevos)} novedades" if nuevos else ""}.
Entra en cada una para ver dónde y a qué hora se proyecta.</p>
{guia("estrenos")}
{f'<ul class="lista-cines">{items}</ul>' if nuevos else '<p>Esta semana todavía no hemos detectado estrenos. Vuelve en unos días o mira <a href="../">la cartelera de hoy</a>.</p>'}
</div></article>"""
    out = docs / "estrenos"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(
        pagina(c, "Estrenos de cine en Madrid esta semana | Cartelera Madrid",
               f"Las películas que se estrenan esta semana en los cines de Madrid"
               f"{f' ({len(nuevos)})' if nuevos else ''}: dónde verlas, horarios y sesiones en VOSE.",
               cuerpo, "estrenos/", [bc], raiz="../", anuncios=bool(nuevos)), "utf-8")
    urls.append("estrenos/")

    # ---- páginas temáticas (contenido propio: agregación que ninguna cadena ofrece)
    def listado_tematico(filtro, raiz: str = "../") -> tuple[str, int, int]:
        bloques, n_ses, pel_set = [], 0, set()
        for d in dias:
            filas = []
            for pid in sorted(por_peli, key=lambda x: pelis[x]["titulo"].lower()):
                por_c = {cid: [s for s in ss if filtro(s)] for cid, ss in por_peli[pid].get(d, {}).items()}
                por_c = {k: v for k, v in por_c.items() if v}
                if not por_c:
                    continue
                pel_set.add(pid)
                n_ses += sum(len(v) for v in por_c.values())
                cines_txt = "".join(
                    f'<div class="grupo"><div class="quien"><a href="{raiz}cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a></div>'
                    f'<div class="pases">{pases_html(ss)}</div></div>'
                    for cid, ss in sorted(por_c.items(), key=lambda kv: cines[kv[0]]["nombre"]))
                filas.append(f'<h4><a href="{raiz}pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a></h4>{cines_txt}')
            if filas:
                bloques.append(seccion_dia(d, "".join(filas)))
        return "".join(bloques), n_ses, len(pel_set)

    vose_html, n_vose, p_vose = listado_tematico(lambda s: s.get("v") in ("VOSE", "VO"))
    esp_html, n_esp, p_esp = listado_tematico(lambda s: bool(s.get("e")))
    barato_html, n_barato, p_barato = listado_tematico(
        lambda s: s.get("pr") is not None and not s.get("pa") and s["pr"] <= BARATO)
    cines_con_precio = sorted({cines[cid]["nombre"] for d in por_peli.values() for dd in d.values()
                               for cid, ss in dd.items() if cid in cines and any("pr" in s and not s.get("pa") for s in ss)})
    tipos = sorted({t for d in por_peli.values() for dd in d.values() for ss in dd.values()
                    for s in ss for t in s.get("e", [])})
    tematicas = {
        "vose": (
            "Cine en VOSE en Madrid esta semana: horarios en versión original",
            f"{p_vose} películas y {n_vose} sesiones en versión original subtitulada en cines de Madrid esta semana.",
            f"""<h2>Cine en VOSE en Madrid esta semana</h2>
<p>Todas las sesiones en <strong>versión original subtitulada</strong> que hemos encontrado en los cines de Madrid
para los próximos días, agrupadas por día y película: {p_vose} películas y {n_vose} pases. Ideal si buscas ver una
película con su audio original sin tener que mirar cine por cine.</p>
<p>¿Prefieres filtrar por hora, por cine o por cercanía? Usa la <a href="../#vose=1">cartelera interactiva con el
filtro «Sólo VOSE/VO»</a>.</p>{guia("vose")}{vose_html or "<p>No hay sesiones en VOSE estos días.</p>"}""",
            n_vose > 0,
        ),
    }
    promos_cadenas = "".join(
        f'<h4>{e(k if k not in cines else cines[k]["nombre"])}</h4>' + promos_html(v, "h5").split("</h5>", 1)[1]
        for k, v in PROMOS.items())
    tematicas["cine-barato"] = (
        "Cine barato en Madrid: día del espectador y entradas a 6 € o menos",
        f"{n_barato} sesiones de cine a {precio_txt(BARATO)} o menos esta semana en Madrid: día del espectador, "
        f"primeras sesiones, miércoles al cine y pases gratis.",
        f"""<h2>Cine barato en Madrid esta semana</h2>
<p>Todas las sesiones con entrada general de <strong>{precio_txt(BARATO)} o menos</strong> que hemos encontrado:
{n_barato} pases de {p_barato} películas. Incluye días del espectador, primeras sesiones, «miércoles al cine» y
sesiones gratuitas.</p>
<p>El precio es el de la <strong>entrada general</strong> según la tarifa que publica cada cine (descuentos de
carnés, socios o mayores aparte). Tenemos en cuenta los festivos de Madrid, pero confírmalo siempre en la web del
cine antes de comprar. Cines con precio: {e(", ".join(cines_con_precio)) or "—"}. Yelmo, Kinépolis, Odeon y otras
cadenas no publican el precio fuera de la compra, así que aquí no aparecen sus sesiones: mira abajo sus promociones.</p>
<p>¿Quieres verlo por hora o cerca de ti? Usa la <a href="../#barato=1">cartelera con el filtro «Más baratas»</a>.</p>
{guia("cine-barato")}
{barato_html or "<p>No hay sesiones baratas estos días.</p>"}
<h3>Promociones de las cadenas</h3>
<p>Descuentos que no podemos poner sesión a sesión porque son sólo en taquilla, para socios (registro gratuito) o
para colectivos. Revisados a mano; confirma las condiciones en cada enlace.</p>{promos_cadenas}""",
        n_barato > 0,
    )
    infantil_html, n_inf, p_inf = listado_tematico(lambda s: es_familiar(s["p"], tmdb))
    tematicas["cine-infantil"] = (
        "Cine para niños en Madrid esta semana: películas familiares y horarios | Cartelera Madrid",
        f"{p_inf} películas de animación y para toda la familia en cines de Madrid esta semana ({n_inf} sesiones): "
        f"duración, pases de mañana y de fin de semana, y dónde verlas.",
        f"""<h2>Cine para niños y en familia en Madrid</h2>
<p>Las películas de <strong>animación y para toda la familia</strong> que se proyectan esta semana en los cines de
Madrid: {p_inf} películas y {n_inf} sesiones. Abajo tienes la tabla para elegir y, después, todos los horarios
por día.</p>
{guia("cine-infantil")}
{infantil_html or "<p>Esta semana no hay películas familiares en cartelera.</p>"}""",
        n_inf > 0,
    )
    from . import finde
    fb = finde.bloques(hoy, dias, por_peli, pelis, cines, tmdb, nuevos, lambda pid: es_familiar(pid, tmdb))
    if fb:
        r = finde.rango(fb["dias"])
        fest = (f' El {", ".join(fecha_larga(d) for d in fb["festivos"])} es festivo: mira en la '
                f'<a href="../festivos/">guía de festivos</a> cómo cambia el precio.' if fb["festivos"] else "")
        sec = lambda t, html_: f"<h3>{t}</h3>{html_}" if html_ else ""  # noqa: E731
        tematicas["fin-de-semana"] = (
            f"Qué ver en el cine este fin de semana en Madrid ({r}) | Cartelera Madrid",
            f"Cine en Madrid del {r}: {fb['n_pelis']} películas y {fb['n_pases']} pases en {fb['n_cines']} cines. "
            f"Lo más programado, estrenos, VOSE, planes con niños, sesiones especiales y lo más barato.",
            f"""<h2>Qué ver en el cine este fin de semana en Madrid</h2>
<p>Del <strong>{e(r)}</strong> hay <strong>{fb["n_pelis"]} películas</strong> y {fb["n_pases"]} pases en
{fb["n_cines"]} cines de Madrid{f", con {fb['n_estrenos']} estrenos" if fb["n_estrenos"] else ""}
{f" y {fb['n_especiales']} sesiones especiales" if fb["n_especiales"] else ""}.{fest}</p>
{guia("fin-de-semana", saltar=False)}
{sec("Lo más programado", fb["finde_top"])}
{sec("Estrenos que puedes ver este fin de semana", fb["finde_estrenos"])}
{sec("En versión original", fb["finde_vose"])}
{sec("Con niños", fb["finde_ninos"])}
{sec("Sesiones especiales", fb["finde_especiales"])}
{sec("Lo más barato", fb["finde_baratos"])}
<p>Para ver todos los horarios de un día, filtrarlos por hora o por cercanía, usa la
<a href="../#dia={fb["dias"][0]}">cartelera interactiva</a>.</p>""",
            True,
        )
    tematicas["festivos"] = (
        "Ir al cine en festivos en Madrid: horarios y precios | Cartelera Madrid",
        "Próximos festivos en Madrid y qué pasa con el precio del cine: qué cines cobran tarifa de fin de semana, "
        "dónde no vale el día del espectador y cómo ver los horarios de ese día.",
        f"""<h2>Ir al cine en festivos en Madrid</h2>
{guia("festivos", saltar=False) or bloques_guia["proximos_festivos"]}""",
        True,
    )
    navidad_html, n_nav, p_nav = listado_tematico(lambda s: es_navidena(pelis[s["p"]]["titulo"]))
    tematicas["navidad"] = (
        "Cine en Navidad y Reyes en Madrid: horarios y películas navideñas | Cartelera Madrid",
        "Qué cines abren en Nochebuena, Navidad, Nochevieja, Año Nuevo y Reyes en Madrid, a qué hora es el último "
        f"pase, cuánto cuesta la entrada esos días y {p_nav or 'las'} películas navideñas en cartelera.",
        f"""<h2>Cine en Navidad y Reyes en Madrid</h2>
{guia("navidad")}
{navidad_html or "<p>Esta semana no hay películas navideñas en cartelera.</p>"}""",
        True,
    )
    n_cines_datos = sum(1 for x in cines.values() if por_cine.get(x["id"]))
    tematicas["cines"] = (
        "Cines de Madrid por zona: cuáles hay, qué ponen y cómo elegir | Cartelera Madrid",
        f"Los {len(cines)} cines de Madrid y alrededores que seguimos, por zona: qué proyectan esta semana, "
        f"cuáles tienen versión original y cómo llegar.",
        f"""<h2>Cines de Madrid por zona</h2>
<p>Los {len(cines)} cines de Madrid y alrededores que seguimos ({n_cines_datos} con horarios esta semana),
agrupados por zona. Entra en cada uno para ver su cartelera, precios y cines cercanos.</p>
{guia("cines", saltar=False) or f'<section class="guia">{bloques_guia["cines_por_zona"]}</section>'}""",
        True,
    )
    urls += ranking_paginas(c, docs, data, por_peli, pelis, hoy, set(hist) | set(por_peli))
    urls += guia_paginas(c, docs, data, hist, hoy, set(hist) | set(por_peli))
    urls += especiales_paginas(c, docs, data, dias, por_peli, pelis, cines, hoy, listado_tematico, guia,
                               esp_html, n_esp, tipos)
    for ruta, (titulo, desc, cuerpo, con_ads) in tematicas.items():
        out = docs / ruta
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, titulo, desc, f'<article class="card ficha"><div>{cuerpo}</div></article>',
                   f"{ruta}/", raiz="../", anuncios=con_ads), "utf-8")
        urls.append(f"{ruta}/")

    # ---- portada prerenderizada: lo que ve Google (y quien no tenga JS) antes de que pinte la app
    hoy_d = dias[0] if dias else None
    if hoy_d:
        items = []
        for pid in sorted(por_peli, key=lambda x: -sum(len(v) for v in por_peli[x].get(hoy_d, {}).values())):
            dia = por_peli[pid].get(hoy_d)
            if not dia:
                continue
            ncin = len(dia)
            nses = sum(len(v) for v in dia.values())
            primeras = sorted({s["t"][11:16] for v in dia.values() for s in v})[:6]
            items.append(
                f'<li><a href="pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a> — {ncin} cine{"s" if ncin > 1 else ""}, '
                f'{nses} sesi{"ones" if nses != 1 else "ón"} ({", ".join(primeras)}…)</li>')
        pre = (f'<article class="card sin-poster prerender"><div><h2>Cartelera de Madrid para {e(fecha_larga(hoy_d))}</h2>'
               f'<p>{len(items)} películas en {len({cid for p in por_peli.values() for cid in p.get(hoy_d, {})})} cines. '
               f'Consulta también el <a href="vose/">cine en VOSE</a>, las <a href="especiales/">sesiones especiales</a> '
               f'y el <a href="cine-barato/">cine barato</a>.</p>'
               f'<ul class="lista-pre">{"".join(items)}</ul></div></article>')
        pids_hoy = [pid for pid in sorted(por_peli, key=lambda x: -sum(len(v) for v in por_peli[x].get(hoy_d, {}).values()))
                    if por_peli[pid].get(hoy_d)]  # mismo orden que la lista visible
        ld_home = [
            {"@context": "https://schema.org", "@type": "WebSite", "name": "Cartelera Madrid",
             "url": f"https://{c['dominio']}/", "inLanguage": "es-ES"},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": f"Películas en cines de Madrid el {fecha_larga(hoy_d)}",
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": pelis[pid]["titulo"],
                                  "url": f"https://{c['dominio']}/pelicula/{pid}/"}
                                 for i, pid in enumerate(pids_hoy)]},
        ]
        pre += "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>'
                       for x in ld_home)
        idx_html = docs / "index.html"
        if idx_html.exists():
            import re as _re
            t = idx_html.read_text("utf-8")
            t = _re.sub(r"<!--PRERENDER-->.*?<!--/PRERENDER-->", lambda m: f"<!--PRERENDER-->{pre}<!--/PRERENDER-->",
                        t, flags=_re.S)
            # AdSense en el HTML de la portada (Google verifica el sitio leyendo el <head>, no lo que mete app.js)
            t = _re.sub(r"\s*<!--ADSENSE-->.*?<!--/ADSENSE-->", "", t, flags=_re.S)
            if c["adsense"]:
                tag = (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
                       f'?client={e(c["adsense"])}" crossorigin="anonymous"></script>')
                t = t.replace("</head>", f"  <!--ADSENSE-->{tag}<!--/ADSENSE-->\n</head>", 1)
            # días y cadenas ya en el HTML (el JS los repinta igual): sin saltos de diseño al cargar (CLS)
            sem = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
            botones = "".join(
                f'<button class="dia" data-dia="{d}" aria-pressed="{"true" if i == 0 else "false"}"><small>'
                f'{"Hoy" if i == 0 else "Mañana" if i == 1 else sem[date.fromisoformat(d).weekday()]}</small>'
                f'<strong>{date.fromisoformat(d).day}</strong></button>' for i, d in enumerate(dias))
            t = _re.sub(r"<!--DIAS-->.*?<!--/DIAS-->", lambda m: f"<!--DIAS-->{botones}<!--/DIAS-->", t, flags=_re.S)
            cadenas = sorted({x["cadena"] for x in cines.values() if not x.get("enlace")})  # = CADENAS de app.js
            chips = "".join(f'<button class="chip" data-cadena="{e(x)}" aria-pressed="false">{e(x)}</button>' for x in cadenas)
            t = _re.sub(r"<!--CADENAS-->.*?<!--/CADENAS-->", lambda m: f"<!--CADENAS-->{chips}<!--/CADENAS-->", t, flags=_re.S)
            intro = intro_portada(por_peli, pelis, cines, tmdb, dias, BARATO)
            if "<!--INTRO-->" in t:
                t = _re.sub(r"<!--INTRO-->.*?<!--/INTRO-->", lambda m: f"<!--INTRO-->{intro}<!--/INTRO-->", t, flags=_re.S)
            idx_html.write_text(t, "utf-8")

    # ---- páginas fijas
    for ruta, (titulo, cuerpo) in paginas_fijas(c, cines, por_cine).items():
        out = docs / ruta
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(
            pagina(c, titulo, titulo, f'<article class="card ficha legal"><div>{cuerpo}</div></article>',
                   f"{ruta}/", raiz="../", anuncios=(ruta == "sobre"),
                   indexar=(ruta == "sobre")), "utf-8")
        if ruta == "sobre":
            urls.append(f"{ruta}/")

    # ---- /estado/: cuándo se actualizó cada cadena (noindex, sin anuncios)
    pagina_estado(c, docs, idx)

    # ---- 404 propia (GitHub Pages usa docs/404.html); fuera del sitemap y sin anuncios
    (docs / "404.html").write_text(pagina_404(c), "utf-8")

    # ---- sitemap, robots, ads.txt
    lastmod = idx.get("generado", datetime.now().isoformat())[:10]
    (docs / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>https://{c['dominio']}/{u}</loc><lastmod>{lastmod}</lastmod></url>\n" for u in urls)
        + "</urlset>\n", "utf-8")
    (docs / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: https://{c['dominio']}/sitemap.xml\n", "utf-8")
    ads = docs / "ads.txt"
    if c["adsense"]:
        pub = c["adsense"].removeprefix("ca-")
        ads.write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", "utf-8")
    elif ads.exists():
        ads.unlink()

    # La app lee la configuración de anuncios desde aquí
    (data / "sitio.json").write_text(json.dumps({"adsense": c["adsense"], "goatcounter": c["goatcounter"]}), "utf-8")
    versionar_assets(docs)
    return {"paginas": len(urls), "peliculas": len(por_peli), "cines": len(cines)}


ASSETS = ("app.js", "styles.css", "sitio.css")
_RE_ASSET = re.compile(r'((?:href|src)="(?:\.\./|\./)*)(' + "|".join(re.escape(a) for a in ASSETS)
                       + r')(?:\?v=[0-9a-f]+)?"')


def versionar_assets(docs: Path) -> int:
    """Pone `?v=<hash del contenido>` a app.js y a las hojas de estilo en todas las páginas.

    GitHub Pages sirve los estáticos con caché; sin esto, tras cambiar el JS o el CSS
    los visitantes siguen ejecutando la versión vieja un rato. Con el hash, la URL
    cambia solo cuando cambia el fichero. Devuelve cuántas páginas se han tocado."""
    ver = {a: hashlib.sha1((docs / a).read_bytes()).hexdigest()[:10]
           for a in ASSETS if (docs / a).exists()}
    tocadas = 0
    for f in docs.rglob("*.html"):
        t = f.read_text("utf-8")
        n = _RE_ASSET.sub(lambda m: f'{m[1]}{m[2]}?v={ver[m[2]]}"' if m[2] in ver else m[0], t)
        if n != t:
            f.write_text(n, "utf-8")
            tocadas += 1
    return tocadas


def paginas_fijas(c: dict, cines: dict | None = None, por_cine: dict | None = None) -> dict[str, tuple[str, str]]:
    t, m, dom = e(c["titular"]), e(c["contacto"]), e(c["dominio"])
    cines, por_cine = cines or {}, por_cine or {}
    gc = bool(goatcounter_tag(c))
    analitica_priv = ("<p><strong>Estadísticas de uso:</strong> contamos visitas y algunos clics (por ejemplo, "
                      "«ver más cines» o «cerca de mí») con GoatCounter, que no usa cookies ni guarda tu IP ni otros "
                      "datos personales; solo cifras agregadas para saber qué partes de la web se usan.</p>") if gc else ""
    analitica_cookies = ("<p>Para las estadísticas de uso usamos GoatCounter, que <strong>no instala cookies</strong> "
                         "ni guarda datos personales.</p>") if gc else ""
    con_datos = [x for x in cines.values() if por_cine.get(x["id"])]
    solo_enlace = sorted({x["cadena"] for x in cines.values() if not por_cine.get(x["id"])})
    cadenas = sorted({x["cadena"] for x in con_datos})
    cobertura = (f"<p>Ahora mismo seguimos <strong>{len(con_datos)} cines</strong> de Madrid y su área: "
                 f"{e(', '.join(cadenas))}. Los tienes todos, por zonas, en <a href=\"../cines/\">todos los cines</a>."
                 + (f" De {e(' y '.join(solo_enlace) if len(solo_enlace) < 3 else ', '.join(solo_enlace))} solo enlazamos "
                    f"a su web, porque no permiten que se lean sus horarios automáticamente." if solo_enlace else "")
                 + "</p>") if con_datos else ""
    return {
        "sobre": ("Sobre Cartelera Madrid", f"""
<h2>Sobre Cartelera Madrid</h2>
<p>Cartelera Madrid reúne en una sola página los horarios de los cines de Madrid para que encuentres
rápido dónde y cuándo ver una película: por película o por cine, en versión original (VOSE), por franja
horaria, por precio, cerca de ti o a medio camino entre dos personas.</p>
<p>Es un proyecto independiente de {t}. No pertenece a ningún cine, cadena ni distribuidora, no vende
entradas y no cobra por aparecer: cada sesión enlaza a la compra en la web oficial del cine.</p>
<h3>Qué cines incluye</h3>
{cobertura}
<h3>De dónde salen los datos</h3>
<ul>
<li><strong>Horarios:</strong> se leen de la información pública de cada cine varias veces al día. Pueden
cambiar sin aviso: confirma siempre en la web del cine antes de ir.</li>
<li><strong>Precios:</strong> cuando el cine publica la tarifa, mostramos el precio oficial de cada sesión
y las rebajas (día del espectador, matinales, primeras sesiones…). Cuando no la publica, damos un precio
aproximado y lo marcamos con «≈ aprox.» para que se vea que no es oficial.</li>
<li><strong>Fichas de las películas:</strong> el género, el reparto, la dirección y la duración vienen de
{fuente_sobre()}. Los textos de cada ficha («esta semana en
Madrid», dónde verla en VOSE, el pase más barato…) se escriben a partir de esos datos y de los horarios.</li>
<li><strong>Carteles:</strong> los diseña esta web para cada película (título, año, género y dirección).
No reproducimos carteles ni sinopsis de las distribuidoras.</li>
<li><strong>Duplicados:</strong> cuando dos cines llaman distinto a la misma película (reestrenos,
aniversarios, «VOSE» en el título…), se juntan en una sola ficha.</li>
</ul>
<h3>Guías</h3>
<p><a href="../vose/">Cine en versión original</a> · <a href="../cine-barato/">Cine barato en Madrid</a> ·
<a href="../estrenos/">Estrenos de la semana</a> · <a href="../especiales/">Sesiones especiales</a> ·
<a href="../cine-infantil/">Cine para niños</a> · <a href="../festivos/">Cine en festivos</a> · <a href="../fin-de-semana/">Este fin de semana</a> · <a href="../ranking/">Ranking mensual</a> · <a href="../navidad/">Cine en Navidad</a> ·
<a href="../cines/">Todos los cines</a></p>
<h3>Errores y contacto</h3>
<p>Si ves un horario o un precio que no cuadra con la web del cine, o echas en falta una sala, escribe a
<a href="mailto:{m}">{m}</a>.</p>"""),
        "aviso-legal": ("Aviso legal", f"""
<h2>Aviso legal</h2>
<p>En cumplimiento de la Ley 34/2002 de Servicios de la Sociedad de la Información y de Comercio
Electrónico (LSSI-CE) se informa:</p>
<ul><li>Titular: {t}</li><li>Contacto: <a href="mailto:{m}">{m}</a></li><li>Sitio web: {dom}</li></ul>
<p>Los horarios y títulos se muestran con fines informativos y pertenecen a sus respectivos titulares.
Los carteles y los textos de las fichas son de elaboración propia. Los horarios pueden contener errores o cambiar sin previo aviso; el titular no se hace
responsable de las decisiones tomadas en base a ellos. Los enlaces a webs de terceros no implican
relación ni responsabilidad sobre sus contenidos.</p>
<p>Si eres titular de algún contenido y deseas que se retire, escribe a <a href="mailto:{m}">{m}</a> y se
atenderá a la mayor brevedad.</p>"""),
        "privacidad": ("Política de privacidad", f"""
<h2>Política de privacidad</h2>
<p><strong>Responsable:</strong> {t} (<a href="mailto:{m}">{m}</a>).</p>
<p><strong>Datos que tratamos:</strong> esta web no tiene registro de usuarios ni formularios. Si usas
«cerca de mí» o «quedar a medio camino», tu ubicación se procesa sólo en tu navegador y no se envía a
ningún servidor. Si usas «cerca de mí», tu navegador guarda tu ubicación aproximada (redondeada a
~1 km) para ordenar los cines por cercanía en tu próxima visita; puedes borrarla en cualquier momento
pulsando «olvidar ubicación».</p>
<p><strong>Publicidad:</strong> esta web puede mostrar anuncios de Google AdSense. Google y sus socios
pueden usar cookies e identificadores para mostrar anuncios, personalizados o no según tu consentimiento,
y para medir su rendimiento. Más información en
<a href="https://policies.google.com/technologies/partner-sites" rel="noopener">cómo usa Google los datos</a>.
Puedes gestionar tu consentimiento en cualquier momento desde el enlace de preferencias de privacidad.</p>
{analitica_priv}
<p><strong>Alojamiento:</strong> la web se sirve desde GitHub Pages (GitHub, Inc.), que puede registrar la
IP de las visitas por motivos de seguridad.</p>
<p><strong>Derechos:</strong> puedes ejercer tus derechos de acceso, rectificación, supresión, oposición,
limitación y portabilidad escribiendo a <a href="mailto:{m}">{m}</a>, y reclamar ante la Agencia Española
de Protección de Datos (aepd.es).</p>"""),
        "cookies": ("Política de cookies", f"""
<h2>Política de cookies</h2>
<p>Esta web no usa cookies propias. Sólo si pulsas «cerca de mí», guarda en el almacenamiento local de tu
navegador tu ubicación aproximada para recordarla en la próxima visita (no se envía a ningún servidor y
se borra con «olvidar ubicación»). Usa cookies de terceros sólo si das tu consentimiento:</p>
<ul><li><strong>Google AdSense</strong> (publicidad): para mostrar y medir anuncios, personalizados o no.</li>
<li><strong>Mapa</strong> (OpenStreetMap/CARTO): carga teselas del mapa; no instala cookies de seguimiento.</li></ul>
{analitica_cookies}
<p>Al entrar se muestra un aviso de consentimiento (CMP certificada por Google) donde puedes aceptar,
rechazar o configurar las cookies. Puedes cambiar tu elección en cualquier momento desde el enlace de
preferencias del aviso, o borrar las cookies desde la configuración de tu navegador.</p>
<p>Contacto: <a href="mailto:{m}">{m}</a></p>"""),
    }
