"""Guía mensual «Cine en Madrid en <mes>» (/guia/AAAA-MM/): contenido propio que sale solo cada mes.

Todo se escribe a partir de los datos que ya guardamos (nada inventado):
- ranking.json: pases por película y día (lo más programado, VOSE, nº de películas y sesiones).
- historico.json: primera vez que vimos cada película (estrenos del mes).
- preventa.json: películas que ya venden entradas para ese mes y aún no están en cartelera.
- especiales.json: sesiones especiales del mes por tipo y los ciclos con nombre.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from . import especiales as esp
from .ranking import del_mes, nombre_mes
from .textos import comunes

MIN_DIAS = 7  # un mes con menos días de datos no merece guía propia (indexable)
_TIPOS = {"opera-ballet": "ópera, ballet y conciertos", "ciclos": "ciclos y festivales",
          "coloquios": "coloquios, presentaciones y talleres", "con-bebes": "sesiones con bebés",
          "accesibles": "sesiones accesibles", "clasicos": "clásicos"}


def n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def datos_mes(mes: str, r: dict, hist: dict, preventa: dict, especiales: list[dict], hoy: str) -> dict:
    dias = sorted(d for d in r["dias"] if d.startswith(mes))
    pelis = del_mes(r, mes)
    total = sum(a["pases"] for a in pelis)
    vo = sum(a["vo"] for a in pelis)
    # Estrenos: primera vez vistas en este mes (y que no estaban ya en los días anteriores guardados)
    antes = {p for d, v in r["dias"].items() if d < mes for p in v}
    # Lo que ya estaba el primer día que guardamos datos no es un estreno: ya estaba en cartel
    inicio_datos = min(r["dias"]) if r["dias"] else None
    estrenos = [a for a in pelis if a["p"] not in antes and a["primero"] != inicio_datos
                and (hist.get(a["p"], {}).get("primera", a["primero"]) or "")[:7] == mes]
    # Ya a la venta para este mes y sin sesiones aún en la semana (preventa)
    en_cartel = {a["p"] for a in pelis}
    pv_tit = {p["id"]: p["titulo"] for p in preventa.get("peliculas", [])}
    pv = Counter(s["p"] for s in preventa.get("sesiones", []) if s["t"][:7] == mes and s["p"] not in en_cartel)
    proximos = [{"p": p, "titulo": pv_tit.get(p, p), "pases": k,
                 "primero": min(s["t"][:10] for s in preventa["sesiones"] if s["p"] == p and s["t"][:7] == mes)}
                for p, k in comunes(pv, 12)]
    proximos.sort(key=lambda x: (x["primero"], x["titulo"].lower()))
    esp_mes = [s for s in especiales if s["t"][:7] == mes]
    tipos = Counter(c for s in esp_mes for c in esp.categorias(s.get("e", [])))
    ciclos = Counter(x for s in esp_mes for x in s.get("e", [])
                     if esp.categoria(x) == "ciclos" and x.lower().startswith("ciclo "))
    return {
        "mes": mes, "nombre": nombre_mes(mes), "dias": len(dias), "desde": dias[0] if dias else None,
        "hasta": dias[-1] if dias else None, "en_curso": bool(dias) and dias[-1] >= hoy,
        "parcial": bool(dias) and dias[0] > f"{mes}-01",  # el mes en que empezamos a guardar datos
        "n_pelis": len(pelis), "pases": total, "vo": vo, "pct_vo": round(100 * vo / total) if total else 0,
        "top": pelis[:10], "top_vo": sorted((a for a in pelis if a["vo"]), key=lambda a: -a["vo"])[:5],
        "estrenos": sorted(estrenos, key=lambda a: -a["pases"])[:12], "proximos": proximos,
        "especiales": len(esp_mes), "tipos": [(_TIPOS.get(k, k), v) for k, v in comunes(tipos)],
        "ciclos": [(k[6:], v) for k, v in comunes(ciclos, 8)],
    }


def indexable(d: dict) -> bool:
    return d["dias"] >= MIN_DIAS and d["n_pelis"] >= 10


def titulo(d: dict) -> str:
    return f"Cine en Madrid en {d['nombre']}: estrenos, lo más visto y sesiones especiales | Cartelera Madrid"


def descripcion(d: dict) -> str:
    top = ", ".join(a["titulo"] for a in d["top"][:3])
    return (f"Guía de {d['nombre']} en los cines de Madrid: {d['n_pelis']} películas en {n(d['pases'])} sesiones. "
            f"Lo más programado ({top}), estrenos, VOSE y sesiones especiales.")


def fecha(iso: str) -> str:
    x = date.fromisoformat(iso)
    return f"{x.day} de {nombre_mes(iso[:7]).split(' de ')[0]}"
