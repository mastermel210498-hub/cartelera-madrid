"""/ranking/ y /ranking/AAAA-MM/: las películas más programadas cada mes en los cines de Madrid.

Los horarios solo cubren 7 días, así que cada run guarda en docs/data/ranking.json un resumen por
día y película (pases, cines, pases en VO) de los días que tiene a la vista. Un día se sigue
actualizando mientras está en la ventana y se queda fijo cuando pasa. Con eso, cada mes deja una
página propia que no cambia una vez cerrado: un archivo que crece solo y que no tiene nadie más.

Formato: {"dias": {"2026-12-21": {"pelicula": [pases, cines, pases_vo]}}, "titulos": {"pelicula": "Título"}}
Arrancado el 21-dic-2026 con el historial de git (desde el 14-nov-2026).
"""

from __future__ import annotations

import html
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

DIAS_HISTORIAL = 800
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def nombre_mes(mes: str) -> str:
    a, m = mes.split("-")
    return f"{MESES[int(m) - 1]} de {a}"


def actualizar(data_dir: Path, por_peli: dict, titulos: dict[str, str], hoy: str) -> dict:
    """Guarda el resumen de los días a la vista (los que aún no han pasado se sobrescriben) y devuelve
    el histórico entero."""
    f = data_dir / "ranking.json"
    r = json.loads(f.read_text("utf-8")) if f.exists() else {"dias": {}, "titulos": {}}
    nuevos: dict[str, dict] = defaultdict(dict)
    for pid, pd in por_peli.items():
        for d, por_c in pd.items():
            ses = [s for ss in por_c.values() for s in ss]
            nuevos[d][pid] = [len(ses), len(por_c), sum(1 for s in ses if s.get("v") in ("VOSE", "VO"))]
    for d, v in nuevos.items():
        if d >= hoy or d not in r["dias"]:  # lo que ya pasó no se toca: se queda como estaba ese día
            r["dias"][d] = v
    limite = (date.fromisoformat(hoy) - timedelta(days=DIAS_HISTORIAL)).isoformat()
    r["dias"] = {d: v for d, v in sorted(r["dias"].items()) if d >= limite}
    vivos = {p for v in r["dias"].values() for p in v}
    r["titulos"] = {p: t for p, t in {**r["titulos"], **titulos}.items() if p in vivos}
    f.write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return r


def meses(r: dict) -> list[str]:
    return sorted({d[:7] for d in r["dias"]}, reverse=True)


def del_mes(r: dict, mes: str) -> list[dict]:
    """[{p, titulo, pases, cines_max, dias, vo}] del mes, de más a menos pases."""
    acc: dict[str, dict] = {}
    for d, v in r["dias"].items():
        if not d.startswith(mes):
            continue
        for p, (n, c, vo) in v.items():
            a = acc.setdefault(p, {"p": p, "titulo": r["titulos"].get(p, p), "pases": 0, "cines_max": 0,
                                   "dias": 0, "vo": 0, "primero": d})
            a["pases"] += n
            a["vo"] += vo
            a["dias"] += 1
            a["cines_max"] = max(a["cines_max"], c)
            a["primero"] = min(a["primero"], d)
    return sorted(acc.values(), key=lambda a: (-a["pases"], a["titulo"].lower()))


def _link(a: dict, existentes: set[str], raiz: str) -> str:
    return (f'<a href="{raiz}pelicula/{e(a["p"])}/">{e(a["titulo"])}</a>' if a["p"] in existentes
            else e(a["titulo"]))


def pagina_mes(r: dict, mes: str, hoy: str, existentes: set[str], raiz: str = "../../") -> tuple[str, str, str] | None:
    """(título, descripción, cuerpo) de /ranking/AAAA-MM/ o None si no hay datos."""
    filas = del_mes(r, mes)
    if not filas:
        return None
    dias = sorted(d for d in r["dias"] if d.startswith(mes))
    en_curso = mes == hoy[:7]
    nm = nombre_mes(mes)
    total = sum(a["pases"] for a in filas)
    top = filas[:25]
    tr = "".join(
        f'<tr><td>{i}. {_link(a, existentes, raiz)}</td><td>{a["pases"]}</td><td>{a["cines_max"]}</td>'
        f'<td>{a["dias"]}</td><td>{round(100 * a["vo"] / a["pases"]) if a["vo"] else 0} %</td></tr>'
        for i, a in enumerate(top, 1))
    tabla = ('<table class="datos-semana"><caption>Las 25 películas con más pases en los cines de Madrid que '
             'seguimos («cines»: máximo en un mismo día)</caption><thead><tr><th>Película</th><th>Pases</th>'
             f'<th>Cines</th><th>Días</th><th>VO</th></tr></thead><tbody>{tr}</tbody></table>')
    # Películas que se vieron por primera vez este mes (en todo el histórico, no solo en este mes)
    primera_vez: dict[str, str] = {}
    for d, v in r["dias"].items():
        for p in v:
            primera_vez.setdefault(p, d)
    nuevas = [a for a in filas if primera_vez.get(a["p"], "")[:7] == mes and primera_vez[a["p"]] > min(r["dias"])]
    estrenos = "".join(f"<li>{_link(a, existentes, raiz)} — {a['pases']} pases desde el "
                       f"{int(primera_vez[a['p']][8:])} de {MESES[int(mes[5:]) - 1]}</li>" for a in nuevas[:15])
    vo = sorted((a for a in filas if a["vo"] >= 10), key=lambda a: -a["vo"])[:10]
    vo_li = "".join(f"<li>{_link(a, existentes, raiz)} — {a['vo']} pases en VO</li>" for a in vo)
    largas = sorted((a for a in filas if a["dias"] == len(dias) and len(dias) >= 7), key=lambda a: -a["pases"])
    nota = (f"El mes aún no ha terminado: incluye los horarios ya publicados hasta el {int(dias[-1][8:])} de "
            f"{MESES[int(mes[5:]) - 1]} y se actualiza cada día." if en_curso else "Mes cerrado: estos datos ya no cambian.")
    inicio = min(r["dias"])
    aviso_inicio = (f" Empezamos a guardar estos datos el {int(inicio[8:])} de {MESES[int(inicio[5:7]) - 1]} "
                    f"de {inicio[:4]}, así que este mes no está completo." if inicio[:7] == mes and inicio[8:] != "01" else "")
    cuerpo = f"""<h2>Las películas más programadas en Madrid en {e(nm)}</h2>
<p>En {e(nm)} hemos contado <strong>{f"{total:,}".replace(",", ".")} pases</strong> de <strong>{len(filas)} películas</strong> en los cines de
Madrid que seguimos. La más programada fue <strong>{_link(filas[0], existentes, raiz)}</strong>, con {filas[0]["pases"]}
pases y hasta {filas[0]["cines_max"]} cines en un mismo día. {e(nota)}{e(aviso_inicio)}</p>
<p>«Pases» son las sesiones publicadas en los horarios de los cines; «días» cuenta en cuántos días del mes tuvo al
menos un pase. Es una medida de cuánto se programa cada película, no de cuánta gente la ve.</p>
{tabla}
{f'<h3>Películas que llegaron este mes</h3><ul class="estrenos-destacados">{estrenos}</ul>' if estrenos else ''}
{f'<h3>Las que más se pudieron ver en versión original</h3><ul class="recientes">{vo_li}</ul>' if vo_li else ''}
{f'<p><strong>Todo el mes en cartelera:</strong> {", ".join(_link(a, existentes, raiz) for a in largas[:10])}.</p>' if largas else ''}"""
    titulo = (f"Películas más programadas en los cines de Madrid en {nm}"
              + (" (hasta hoy)" if en_curso else "") + " | Cartelera Madrid")
    desc = (f"Ranking de {nm}: las {min(25, len(filas))} películas con más pases en los cines de Madrid, "
            f"en cuántos cines y días estuvieron y cuánto en versión original. {filas[0]['titulo']} lidera con "
            f"{filas[0]['pases']} pases.")
    return titulo, desc, cuerpo


def pagina_indice(r: dict, raiz: str = "../") -> str:
    lis = []
    for mes in meses(r):
        filas = del_mes(r, mes)
        if filas:
            lis.append(f'<li><a href="{mes}/"><strong>{e(nombre_mes(mes).capitalize())}</strong></a>: '
                       f'{len(filas)} películas · la más programada, {e(filas[0]["titulo"])}</li>')
    return f"""<h2>Ranking mensual de películas en los cines de Madrid</h2>
<p>Cada mes, las películas con más pases en los cines de Madrid que seguimos, en cuántos cines y días
estuvieron y cuánto se pudieron ver en versión original. Los meses cerrados ya no cambian.</p>
<ul class="lista-cines">{"".join(lis)}</ul>"""
