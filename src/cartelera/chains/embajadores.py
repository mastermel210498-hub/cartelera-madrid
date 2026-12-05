"""Cines Embajadores (Madrid: Embajadores y Embajadores Río) — WordPress, una página por día.

https://cinesembajadores.es/madrid/cartelera-del-dia/?dia=N&ciudad=madrid     (N = 0 hoy, 1 mañana…)
  li.movie
    .poster img                     cartel
    .info h2 a                      título ("Club Kid (VOSE)", "… (DOBLADA AL ESPAÑOL)")
    li.doblaje                      "V.O.S.E." / "V.E." / "V.O."
    li.minutos                      "126 min."
    span[data-recinto][data-sala][data-dia="06/12"][data-hora="18:00"] > a.compraTicket   pase
"""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from ..models import Cine, Sesion
from ..timeutil import combine, infer_year, parse_hhmm
from .base import Ctx, Scraper

URL = "https://cinesembajadores.es/madrid/cartelera-del-dia/?dia={n}&ciudad=madrid"
# Cola de versión en el título: se quita porque la versión ya va aparte
_COLA = re.compile(r"\s*\((?:DOBLADA[^)]*|VOS[EI]?|V\.\s?O\.\s?S\.\s?[EI]\.?|V\.?\s?O\.?|V\.?\s?E\.?)\)\s*$", re.I)


def recinto_a_id(recinto: str, direccion: str = "") -> str | None:
    t = f"{recinto} {direccion}".lower()
    if "río" in t or "rio" in t or "ercilla" in t:
        return "embajadores-rio"
    if "embajadores" in t:
        return "embajadores"
    return None


def version_emb(texto: str) -> str | None:
    t = (texto or "").upper().replace(" ", "")
    if "V.O.S" in t or t.startswith("VOS"):
        return "VOSE"
    if t in ("V.E.", "VE", "V.E"):
        return "Castellano"
    if t.startswith("V.O") or t == "VO":
        return "VO"
    return None


def parse_dia(html: str, cines: dict[str, Cine], hoy: date) -> list[Sesion]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Sesion] = []
    vistos: set[tuple] = set()
    for info in soup.select("div.info"):
        a = info.select_one("h2 a")
        if not a:
            continue
        crudo = a.get_text(" ", strip=True)
        titulo = _COLA.sub("", crudo).strip() or crudo
        dob = info.select_one("li.doblaje")
        version = version_emb(dob.get_text(strip=True) if dob else "") or (
            "VOSE" if re.search(r"\(\s*V\.?O\.?S", crudo, re.I) else None
        )
        mins = info.select_one("li.minutos")
        m = re.search(r"(\d{2,3})", mins.get_text()) if mins else None
        tarjeta = info.find_parent("li", class_="movie") or info.parent
        img = tarjeta.select_one(".poster img") if tarjeta else None
        for sp in info.select("span[data-hora][data-dia]"):
            cine = cines.get(recinto_a_id(sp.get("data-recinto", ""), sp.get("data-direccion", "")) or "")
            hhmm = parse_hhmm(sp.get("data-hora", ""))
            dm = re.match(r"\s*(\d{1,2})/(\d{1,2})", sp.get("data-dia", ""))
            if not cine or not hhmm or not dm:
                continue
            d = infer_year(int(dm.group(1)), int(dm.group(2)), hoy)
            sala = re.sub(r"(?i)^(emb|r[ií]o)\s*", "", sp.get("data-sala") or "").strip() or None
            clave = (cine.id, titulo, d, hhmm, sala)
            if clave in vistos:
                continue
            vistos.add(clave)
            compra = sp.select_one("a[href]")
            out.append(Sesion(
                cine_id=cine.id,
                titulo=titulo,
                inicio=combine(d, hhmm),
                version=version,
                sala=sala,
                url=compra["href"] if compra else a.get("href"),
                poster=img.get("src") if img and (img.get("src") or "").startswith("http") else None,
                duracion_min=int(m.group(1)) if m else None,
            ))
    return out


class Embajadores(Scraper):
    cadena = "Embajadores"
    usa_navegador = True  # sólo como plan B, ver _html

    def __init__(self) -> None:
        super().__init__()
        self._navegador = False

    async def _html(self, ctx: Ctx, url: str) -> str:
        """Su servidor no envía el certificado intermedio: httpx no puede verificar el HTTPS,
        pero Chromium completa la cadena (AIA) y lo verifica. No se desactiva ninguna verificación."""
        if not self._navegador:
            try:
                return await ctx.fetch.get_text(url)
            except Exception as e:
                if "CERTIFICATE_VERIFY_FAILED" not in str(e):
                    raise
                self.log.info("Embajadores: certificado incompleto en su servidor, uso el navegador")
                self._navegador = True
        async with ctx.fetch.page(url) as page:
            await page.wait_for_selector("div.info, footer", timeout=30_000)
            return await page.content()

    async def scrape(self, ctx: Ctx) -> list[Sesion]:
        cines = {c.id: c for c in self.cines}
        res: list[Sesion] = []
        for n in range(ctx.dias):
            try:
                html = await self._html(ctx, URL.format(n=n))
            except Exception as e:
                self.log.warning("día %d: %s", n, e)
                continue
            res.extend(s for s in parse_dia(html, cines, ctx.hoy) if ctx.en_rango(s.inicio.date()))
        self.log.info("Embajadores: %d sesiones", len(res))
        return res
