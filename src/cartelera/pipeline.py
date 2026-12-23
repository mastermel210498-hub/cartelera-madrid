"""Orquestación: ejecutar cadenas → unificar películas → escribir JSON para la web.

Salida (en `out_dir`, p.ej. docs/data/):
  index.json          cines, películas, días disponibles y estado de cada cadena
  dias/YYYY-MM-DD.json  sesiones de ese día (la web sólo carga el día que miras)

Si una cadena falla entera, se reutilizan sus sesiones futuras de la ejecución
anterior (marcadas en `estado`), para que un cambio en una web no deje la
cartelera vacía de golpe.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from .chains import ACTIVAS, CADENAS_LOCALES, SOLO_ENLACE, TODAS, Ctx
from .cines import CINES, POR_ID
from .fetch import Fetcher
from .models import Sesion
from .normalize import eventos_desde_texto, limpiar_titulo
from .precios import APROX
from .precios import aplicar as aplicar_precios
from .timeutil import MADRID

log = logging.getLogger("cartelera")


@dataclass
class Resultado:
    sesiones: list[Sesion] = field(default_factory=list)
    estado: dict[str, dict] = field(default_factory=dict)
    dias: int = 7  # lo que pase de aquí es preventa (preventa.json)


async def ejecutar(
    cadenas: list[str], dias: int = 7, debug_dir: Path | None = None, hoy: date | None = None
) -> Resultado:
    res = Resultado(dias=dias)
    async with Fetcher(debug_dir=debug_dir) as fetch:
        ctx = Ctx(fetch=fetch, dias=dias, **({"hoy": hoy} if hoy else {}))

        async def una(nombre: str) -> None:
            scraper = TODAS[nombre]()
            t0 = time.monotonic()
            try:
                ses = await scraper.scrape(ctx)
                res.sesiones.extend(ses)
                vacia_ok = not ses and scraper.puede_estar_vacia
                res.estado[scraper.cadena] = {"ok": bool(ses) or vacia_ok, "sesiones": len(ses)}
                if not ses:
                    res.estado[scraper.cadena]["aviso" if vacia_ok else "error"] = "0 sesiones"
            except Exception as e:  # una cadena rota no tumba las demás
                log.exception("%s falló", scraper.cadena)
                res.estado[scraper.cadena] = {"ok": False, "sesiones": 0, "error": repr(e)[:300]}
            res.estado[scraper.cadena]["segundos"] = round(time.monotonic() - t0, 1)
            log.info("%-10s %s", scraper.cadena, res.estado[scraper.cadena])

        await asyncio.gather(*(una(c) for c in cadenas))
    return res


# --------------------------------------------------------------------------- unificar
def _mejor_titulo(variantes: list[str]) -> str:
    """Prefiere la variante que no está TODA EN MAYÚSCULAS y es más frecuente."""
    def score(t: str) -> tuple[int, int, int]:
        letras = [c for c in t if c.isalpha()]
        mayus = sum(c.isupper() for c in letras) / max(len(letras), 1)
        return (mayus < 0.8, cnt[t], -len(t))

    cnt = Counter(variantes)
    return max(cnt, key=score)


def unificar(sesiones: list[Sesion]) -> tuple[list[dict], list[dict]]:
    """→ (peliculas, sesiones_compactas). Agrupa por slug del título limpio."""
    raw_titulos: dict[str, list[str]] = defaultdict(list)
    posters: dict[str, Counter] = defaultdict(Counter)
    duraciones: dict[str, Counter] = defaultdict(Counter)
    vistas: set[tuple] = set()
    compactas: list[dict] = []

    for s in sorted(sesiones, key=lambda s: (s.inicio, s.cine_id)):
        lt = limpiar_titulo(s.titulo)
        slug = lt.slug or "sin-titulo"
        raw_titulos[slug].append(lt.titulo)
        if s.poster:
            posters[slug][s.poster] += 1
        if s.duracion_min:
            duraciones[slug][s.duracion_min] += 1
        version = s.version or lt.version
        formatos = sorted(set(s.formatos) | set(lt.formatos))
        # Sesiones especiales: lo que dijo la cadena + lo que se ve en el título crudo (coloquio, cata…)
        eventos = sorted(set(s.eventos) | set(lt.eventos) | set(eventos_desde_texto(s.titulo)))
        clave = (s.cine_id, slug, s.inicio, version, s.sala, tuple(eventos))
        if clave in vistas:
            continue
        vistas.add(clave)
        c = {"p": slug, "c": s.cine_id, "t": s.inicio.strftime("%Y-%m-%dT%H:%M")}
        if version:
            c["v"] = version
        if formatos:
            c["f"] = formatos
        if eventos:
            c["e"] = eventos
        if s.sala:
            c["s"] = s.sala
        if s.url:
            c["u"] = s.url
        if s.gratis:
            c["pr"], c["px"], c["r"] = 0, 1, "Gratis"
        elif s.precio is not None:
            c["pr"], c["px"] = round(s.precio, 2), 1
            if s.rebaja:
                c["r"] = s.rebaja
        compactas.append(c)
    aplicar_precios(compactas)

    peliculas = []
    for slug, tits in raw_titulos.items():
        p = {"id": slug, "titulo": _mejor_titulo(tits)}
        # Sin cartel de la cadena: tiene derechos de autor (AdSense, 14-dic-2026); la web dibuja el suyo
        if duraciones[slug]:
            p["duracion"] = duraciones[slug].most_common(1)[0][0]
        peliculas.append(p)
    peliculas.sort(key=lambda p: p["titulo"].lower())
    return peliculas, compactas


# --------------------------------------------------------------------------- escribir
def _previas(out_dir: Path, cines_caidos: set[str], desde: datetime) -> list[dict]:
    """Sesiones futuras de la ejecución anterior para los cines cuya cadena ha fallado."""
    dias_dir = out_dir / "dias"
    if not cines_caidos or not dias_dir.exists():
        return []
    res = []
    lim = desde.strftime("%Y-%m-%dT%H:%M")
    for f in sorted(dias_dir.glob("*.json")):
        try:
            for s in json.loads(f.read_text(encoding="utf-8")):
                if s["c"] in cines_caidos and s["t"] >= lim:
                    res.append({**s, "prev": 1})
        except Exception:
            continue
    return res


def escribir(res: Resultado, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now(MADRID).replace(tzinfo=None)
    peliculas, sesiones = unificar(res.sesiones)

    # Cadenas activas que no se han ejecutado en esta pasada (run parcial, p. ej. `-c yelmo`):
    # se conservan sus sesiones y su estado anteriores para que la web no se quede sin ellas.
    old_idx = out_dir / "index.json"
    old_estado = (
        json.loads(old_idx.read_text("utf-8")).get("estado", {}) if old_idx.exists() else {}
    )
    no_ejecutadas = {cls.cadena for cls in ACTIVAS.values()} - set(res.estado)
    for cad in no_ejecutadas:
        if cad in old_estado:
            res.estado[cad] = {**old_estado[cad], "no_ejecutada": True}

    # Desde cuándo falla cada cadena (para avisar solo de caídas que duran, no de tropiezos)
    for cad, e in res.estado.items():
        if e.get("no_ejecutada"):
            continue  # arrastra el suyo
        if e.get("ok"):
            e.pop("fallo_desde", None)
            e["ultimo_ok"] = ahora.isoformat(timespec="minutes")
        else:
            e["fallo_desde"] = (old_estado.get(cad) or {}).get("fallo_desde") or ahora.isoformat(timespec="minutes")
            if (old_estado.get(cad) or {}).get("ultimo_ok"):
                e["ultimo_ok"] = old_estado[cad]["ultimo_ok"]

    # Reutilizar datos previos de cadenas caídas (y de las no ejecutadas)
    caidas = {cad for cad, e in res.estado.items() if not e.get("ok")} | no_ejecutadas
    cines_caidos = {c.id for c in CINES if c.cadena in caidas}
    previas = _previas(out_dir, cines_caidos, ahora)
    if previas:
        log.warning("Reutilizo %d sesiones previas de: %s", len(previas), ", ".join(caidas))
        sesiones += previas
        for cad in caidas & set(res.estado):
            res.estado[cad]["reutilizadas"] = sum(
                1 for s in previas if POR_ID[s["c"]].cadena == cad
            )
        # Asegurar que las películas de sesiones previas existen en el índice
        if old_idx.exists():
            old = {p["id"]: p for p in json.loads(old_idx.read_text("utf-8"))["peliculas"]}
            ids = {p["id"] for p in peliculas}
            for s in previas:
                if s["p"] not in ids and s["p"] in old:
                    peliculas.append(old[s["p"]])
                    ids.add(s["p"])

    # Películas duplicadas (mismo id de TMDB): slug canónico (ver alias.py)
    from .alias import aplicar, cargar
    peliculas, sesiones = aplicar(peliculas, sesiones, cargar(out_dir))

    # Preventa: lo que cae después de la semana va aparte (preventa.json), no a dias/ ni al índice
    corte = (ahora.date() + timedelta(days=res.dias)).isoformat()
    preventa = [s for s in sesiones if s["t"][:10] >= corte]
    sesiones = [s for s in sesiones if s["t"][:10] < corte]
    pre_f = out_dir / "preventa.json"
    if pre_f.exists() and cines_caidos:  # cadenas caídas o no ejecutadas: se conserva su preventa
        try:
            viejas = json.loads(pre_f.read_text("utf-8"))
            preventa += [s for s in viejas.get("sesiones", []) if s["c"] in cines_caidos and s["t"][:10] >= corte]
            ids_ = {p["id"] for p in peliculas}
            peliculas += [p for p in viejas.get("peliculas", []) if p["id"] not in ids_]
        except Exception:
            log.warning("preventa.json ilegible: se rehace")
    en_semana = {s["p"] for s in sesiones}
    solo_preventa = {s["p"] for s in preventa} - en_semana
    pelis_preventa = [p for p in peliculas if p["id"] in solo_preventa]
    peliculas = [p for p in peliculas if p["id"] in en_semana or p["id"] not in solo_preventa]
    preventa.sort(key=lambda s: (s["t"], s["c"], s["p"]))
    pre_f.write_text(json.dumps({"generado": ahora.isoformat(timespec="minutes"), "desde": corte,
                                 "sesiones": preventa, "peliculas": pelis_preventa},
                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    por_dia: dict[str, list[dict]] = defaultdict(list)
    for s in sesiones:
        por_dia[s["t"][:10]].append(s)

    dias_dir = out_dir / "dias"
    dias_dir.mkdir(exist_ok=True)
    for viejo in dias_dir.glob("*.json"):
        viejo.unlink()
    for dia, lista in por_dia.items():
        lista.sort(key=lambda s: (s["t"], s["c"], s["p"]))
        (dias_dir / f"{dia}.json").write_text(
            json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )

    usados = {s["c"] for s in sesiones}
    cines_out = [c.model_dump(exclude_none=True) for c in CINES if c.id in usados]
    # Cines de cadenas que no se scrapean (o que se scrapean en local y aún no tienen datos,
    # p. ej. si el PC lleva días apagado): aparecen en mapa/listado con enlace a su web
    cines_out += [
        {**c.model_dump(exclude_none=True), "enlace": True,
         **({"aprox": APROX[c.id].precio} if c.id in APROX else {})}
        for c in CINES
        if (c.cadena in SOLO_ENLACE or c.cadena in CADENAS_LOCALES) and c.id not in usados
    ]
    index = {
        "generado": ahora.isoformat(timespec="minutes"),
        "dias": sorted(por_dia),
        "estado": res.estado,
        "cines": cines_out,
        "otras_cadenas": [{"cadena": k, "web": v} for k, v in SOLO_ENLACE.items()],
        "peliculas": sorted(peliculas, key=lambda p: p["titulo"].lower()),
    }
    (out_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return index
