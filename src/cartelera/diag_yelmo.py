"""Diagnóstico de Yelmo desde GitHub Actions: qué ve el navegador y qué responde la red.

    python -m cartelera.diag_yelmo --cine ideal-madrid --out diag/

No escribe en docs/ ni toca los datos publicados. Deja en --out:
  resumen.md      pasos superados, URL final, errores HTTP/JS, peticiones candidatas a API
  red.jsonl       una línea por respuesta (status, tipo, url, content-type, bytes)
  consola.jsonl   errores de consola y de página
  api/*.json      cuerpos de las respuestas fetch/XHR que parecen traer horarios
  NN_<paso>.png   capturas por paso · final.html · trace.zip (abrir en trace.playwright.dev)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright

from .chains.yelmo import JS_EXTRAER
from .fetch import UA

PISTAS_API = re.compile(r"showtime|session|schedule|horario|funcion|cartelera|billboard", re.I)
HORA = re.compile(r'"\d{1,2}:\d{2}')


async def diagnosticar(slug: str, out: Path, bloquear: bool) -> int:
    out.mkdir(parents=True, exist_ok=True)
    (out / "api").mkdir(exist_ok=True)
    red = (out / "red.jsonl").open("w", encoding="utf-8")
    consola = (out / "consola.jsonl").open("w", encoding="utf-8")
    pasos: list[tuple[str, bool, str]] = []
    candidatas: list[str] = []
    errores_http: list[str] = []
    navegaciones: list[str] = []
    t0 = time.monotonic()

    async def on_response(r) -> None:
        req = r.request
        ct = (r.headers or {}).get("content-type", "")
        fila = {"t": round(time.monotonic() - t0, 2), "status": r.status,
                "tipo": req.resource_type, "metodo": req.method, "url": r.url, "ct": ct}
        if r.status >= 400:
            errores_http.append(f"{r.status} {req.resource_type} {r.url[:200]}")
        if req.resource_type in ("xhr", "fetch") and r.status < 400:
            try:
                cuerpo = await r.text()
            except Exception:
                cuerpo = ""
            fila["bytes"] = len(cuerpo)
            if "json" in ct or cuerpo[:1] in "{[":
                horas = len(HORA.findall(cuerpo))
                fila["horas"] = horas
                if horas or PISTAS_API.search(r.url):
                    n = len(candidatas)
                    u = urlparse(r.url)
                    nombre = re.sub(r"[^a-zA-Z0-9]+", "_", u.netloc + u.path)[-70:]
                    (out / "api" / f"{n:02d}_{nombre}.json").write_text(cuerpo, encoding="utf-8")
                    candidatas.append(f"{req.method} {r.url[:250]} → {len(cuerpo)} B, {horas} horas")
        red.write(json.dumps(fila, ensure_ascii=False) + "\n")

    def on_console(msg) -> None:
        if msg.type in ("error", "warning"):
            consola.write(json.dumps({"tipo": msg.type, "texto": msg.text[:1000]},
                                     ensure_ascii=False) + "\n")

    def on_pageerror(exc) -> None:
        consola.write(json.dumps({"tipo": "pageerror", "texto": str(exc)[:1000]},
                                 ensure_ascii=False) + "\n")

    def on_failed(req) -> None:
        red.write(json.dumps({"t": round(time.monotonic() - t0, 2), "status": "FAILED",
                              "tipo": req.resource_type, "url": req.url,
                              "error": req.failure}, ensure_ascii=False) + "\n")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        ctx = await browser.new_context(
            user_agent=UA, locale="es-ES", timezone_id="Europe/Madrid",
            viewport={"width": 1366, "height": 900},
        )
        await ctx.tracing.start(screenshots=True, snapshots=True, sources=False)
        if bloquear:  # igual que Fetcher.page()
            async def _block(route):
                if route.request.resource_type in ("image", "media", "font"):
                    await route.abort()
                else:
                    await route.continue_()
            await ctx.route("**/*", _block)

        page = await ctx.new_page()
        page.on("response", lambda r: asyncio.ensure_future(on_response(r)))
        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("requestfailed", on_failed)
        page.on("framenavigated",
                lambda f: navegaciones.append(f.url) if f == page.main_frame else None)

        n = 0

        async def paso(nombre: str, coro) -> bool:
            nonlocal n
            n += 1
            try:
                await coro
                ok, det = True, ""
            except Exception as e:
                ok, det = False, str(e).splitlines()[0][:200]
            pasos.append((nombre, ok, det))
            try:
                await page.screenshot(path=str(out / f"{n:02d}_{nombre}.png"), full_page=False)
            except Exception:
                pass
            return ok

        url = f"https://cineyelmo.com/es?cinema={slug}"
        await paso("goto", page.goto(url, wait_until="domcontentloaded", timeout=60_000))
        await paso("cookies", page.click(
            "#CybotCookiebotDialogBodyButtonDecline, "
            "#CybotCookiebotDialogBodyLevelButtonLevelOptinDeclineAll", timeout=15_000))
        ok = await paso("boton_horarios", page.wait_for_function(
            "() => [...document.querySelectorAll('button')]"
            ".some(b => b.textContent.trim() === 'Horarios')", timeout=45_000))
        if ok:
            await paso("click_horarios", page.evaluate(
                "() => [...document.querySelectorAll('button')]"
                ".find(b => b.textContent.trim() === 'Horarios').click()"))
            await paso("chips_dia", page.wait_for_selector(
                ".mf-schedules-date-item", state="visible", timeout=45_000))
            await paso("secciones_con_horas", page.wait_for_function(
                "() => [...document.querySelectorAll('.mf-schedules-schedule-section')]"
                ".some(s => /\\d{1,2}:\\d{2}/.test(s.innerText))", timeout=30_000))
        await page.wait_for_timeout(3_000)  # dejar terminar las últimas peticiones

        try:
            filas = await page.evaluate(JS_EXTRAER)
        except Exception:
            filas = []
        try:
            vista = await page.evaluate(
                "() => ({url: location.href, title: document.title,"
                " botones: [...document.querySelectorAll('button')].map(b => b.textContent.trim())"
                ".filter(Boolean).slice(0, 20),"
                " chips: [...document.querySelectorAll('.mf-schedules-date-item')]"
                ".map(e => e.innerText.replace(/\\s+/g, ' ')),"
                " texto: document.body.innerText.replace(/\\s+/g, ' ').slice(0, 600)})")
        except Exception as e:
            vista = {"error": str(e)}
        (out / "final.html").write_text(await page.content(), encoding="utf-8")
        await page.screenshot(path=str(out / "99_final.png"), full_page=True)
        await ctx.tracing.stop(path=str(out / "trace.zip"))
        await browser.close()

    red.close()
    consola.close()
    n_consola = sum(1 for _ in (out / "consola.jsonl").open(encoding="utf-8"))

    md = [f"## Diagnóstico Yelmo · `{slug}` · bloqueo de imágenes: {'sí' if bloquear else 'no'}",
          "", "| paso | ok | detalle |", "|---|---|---|"]
    md += [f"| {p} | {'✅' if ok else '❌'} | {d.replace('|', '/')} |" for p, ok, d in pasos]
    md += ["", f"**Pases extraídos con JS_EXTRAER:** {len(filas)}",
           f"**URL final:** {vista.get('url')}  ·  **title:** {vista.get('title')}",
           f"**Navegaciones del frame principal:** {' → '.join(navegaciones[:8])}",
           f"**Chips de día:** {vista.get('chips')}",
           f"**Botones:** {vista.get('botones')}",
           f"**Errores de consola/JS:** {n_consola} (ver consola.jsonl)",
           "", f"### Respuestas HTTP ≥ 400 ({len(errores_http)})", "```",
           *errores_http[:40], "```",
           "", f"### fetch/XHR candidatas a traer horarios ({len(candidatas)})", "```",
           *candidatas[:40], "```",
           "", "### Texto visible (inicio)", "```", str(vista.get("texto", ""))[:600], "```"]
    (out / "resumen.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0 if filas else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cine", default="ideal-madrid", help="slug de ?cinema=")
    ap.add_argument("--out", type=Path, default=Path("diag"))
    ap.add_argument("--bloquear", action="store_true",
                    help="bloquear imágenes/fuentes como hace Fetcher.page()")
    a = ap.parse_args()
    return asyncio.run(diagnosticar(a.cine, a.out, a.bloquear))


if __name__ == "__main__":
    raise SystemExit(main())
