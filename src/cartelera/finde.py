"""/fin-de-semana/: «Qué ver en el cine este fin de semana en Madrid».

Se regenera en cada run con los horarios del próximo viernes, sábado y domingo (o del fin de semana en
curso si hoy ya es sábado o domingo). Todo sale de los datos: lo más programado, los estrenos, la VOSE,
lo familiar, las sesiones especiales y lo más barato. El texto fijo está en contenido/fin-de-semana.md.
"""

from __future__ import annotations

import html
from collections import Counter
from datetime import date, timedelta

from .textos import comunes

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def e(s: object) -> str:
    return html.escape(str(s or ""), quote=True)


def _precio(x: float) -> str:
    return "Gratis" if x == 0 else f"{x:.2f}".replace(".", ",").replace(",00", "") + " €"


def dias_finde(hoy: str) -> list[str]:
    """Viernes, sábado y domingo del próximo fin de semana (o del actual si ya es sábado o domingo)."""
    h = date.fromisoformat(hoy)
    viernes = h - timedelta(days=h.weekday() - 4) if h.weekday() >= 5 else h + timedelta(days=4 - h.weekday())
    return [(viernes + timedelta(days=i)).isoformat() for i in range(3)]


def rango(dias: list[str]) -> str:
    """['2026-12-25', …, '2026-12-27'] → '25 al 27 de diciembre' (o '30 de enero al 1 de febrero')."""
    a, b = date.fromisoformat(dias[0]), date.fromisoformat(dias[-1])
    if a.month == b.month:
        return f"{a.day} al {b.day} de {MESES[b.month - 1]}"
    return f"{a.day} de {MESES[a.month - 1]} al {b.day} de {MESES[b.month - 1]}"


def sesiones(por_peli: dict, dias: list[str]) -> list[tuple[str, str, dict]]:
    """[(película, cine, sesión)] de los días dados."""
    return [(pid, cid, s) for pid, pd in por_peli.items() for d in dias for cid, ss in pd.get(d, {}).items()
            for s in ss]


def _tabla(caption: str, cab: list[str], filas: list[str]) -> str:
    if not filas:
        return ""
    th = "".join(f"<th>{c}</th>" for c in cab)
    return (f'<table class="datos-semana"><caption>{caption}</caption><thead><tr>{th}</tr></thead>'
            f'<tbody>{"".join(filas)}</tbody></table>')


def bloques(hoy: str, disponibles: list[str], por_peli: dict, pelis: dict, cines: dict, tmdb: dict,
            nuevos: list[str], es_familiar, raiz: str = "../") -> dict:
    """Todo lo que va en la página. Devuelve {} si aún no hay horarios de ese fin de semana."""
    from .festivos import es_festivo
    dias = [d for d in dias_finde(hoy) if d in disponibles]
    if not dias:
        return {}
    ses = sesiones(por_peli, dias)
    if not ses:
        return {}
    link = lambda pid: f'<a href="{raiz}pelicula/{e(pid)}/">{e(pelis[pid]["titulo"])}</a>'  # noqa: E731
    pases = Counter(pid for pid, _, _ in ses)
    cines_de = {pid: {c for p, c, _ in ses if p == pid} for pid in pases}
    vose = Counter(pid for pid, _, s in ses if s.get("v") in ("VOSE", "VO"))

    top = [f'<tr><td>{link(pid)}<br><small>{e(", ".join((tmdb.get(pid) or {}).get("generos", [])[:2]))}</small></td>'
           f'<td>{len(cines_de[pid])}</td><td>{n}</td><td>{vose[pid] or "—"}</td></tr>'
           for pid, n in comunes(pases, 10)]
    estrenos = [pid for pid in nuevos if pid in pases]
    est = [f'<li>{link(pid)} — {len(cines_de[pid])} cine{"s" if len(cines_de[pid]) != 1 else ""}, '
           f'{pases[pid]} pases este fin de semana</li>' for pid in sorted(estrenos, key=lambda p: -pases[p])]
    vo = [f'<tr><td>{link(pid)}</td><td>{n}</td>'
          f'<td>{e(", ".join(sorted({cines[c]["nombre"] for p, c, s in ses if p == pid and s.get("v") in ("VOSE", "VO")})[:3]))}</td></tr>'
          for pid, n in comunes(vose, 8)]
    fam = Counter(pid for pid, _, s in ses if es_familiar(pid) and s["t"][11:13] < "14")
    ninos = [f'<tr><td>{link(pid)}</td><td>{n}</td><td>{len(cines_de[pid])}</td></tr>' for pid, n in comunes(fam, 8)]
    especiales = sorted(((s["t"], pid, cid, s) for pid, cid, s in ses if s.get("e")), key=lambda x: x[0])
    esp = [f'<li><strong>{DIAS[date.fromisoformat(t[:10]).weekday()]} {t[11:16]}</strong> · {link(pid)} en '
           f'<a href="{raiz}cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a> <small>({e(", ".join(s["e"]))})</small></li>'
           for t, pid, cid, s in especiales[:15]]
    baratos: dict[str, tuple[float, str]] = {}
    for _pid, cid, s in ses:
        if s.get("pr") is not None and not s.get("pa") and (cid not in baratos or s["pr"] < baratos[cid][0]):
            baratos[cid] = (s["pr"], s["t"])
    bar = [f'<tr><td><a href="{raiz}cine/{e(cid)}/">{e(cines[cid]["nombre"])}</a></td><td>{_precio(pr)}</td>'
           f'<td>{DIAS[date.fromisoformat(t[:10]).weekday()]} {t[11:16]}</td></tr>'
           for cid, (pr, t) in sorted(baratos.items(), key=lambda kv: (kv[1][0], cines[kv[0]]["nombre"]))[:8]]
    fest = [d for d in dias if es_festivo(date.fromisoformat(d))]
    return {
        "dias": dias, "n_pelis": len(pases), "n_pases": len(ses), "n_cines": len({c for _, c, _ in ses}),
        "festivos": fest, "n_estrenos": len(estrenos), "n_especiales": len(especiales),
        "finde_top": _tabla("Lo más programado este fin de semana", ["Película", "Cines", "Pases", "VOSE/VO"], top),
        "finde_estrenos": f'<ul class="estrenos-destacados">{"".join(est)}</ul>' if est else "",
        "finde_vose": _tabla("En versión original este fin de semana", ["Película", "Pases", "Dónde"], vo),
        "finde_ninos": _tabla("Para ir con niños: pases antes de las 14 h", ["Película", "Pases de mañana", "Cines"], ninos),
        "finde_especiales": f'<ul class="recientes">{"".join(esp)}</ul>' if esp else "",
        "finde_baratos": _tabla("La entrada más barata de cada cine este fin de semana (precio oficial)",
                                ["Cine", "Desde", "Cuándo"], bar),
    }
