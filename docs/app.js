/* Cartelera Madrid — web estática sin build.
 * Datos: data/index.json (cines, películas, días, estado) + data/dias/YYYY-MM-DD.json
 * Sesión compacta: {p: película, c: cine, t: "YYYY-MM-DDTHH:MM", v: versión, f: [formatos], s: sala, u: url, prev: 1,
 *                   pr: precio €, px: 1 si es exacto, pa: 1 si es aproximado (no oficial), r: rebaja}
 */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const DIAS_SEM = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];
const MAX_PASES_COLAPSADO = 12;
const CINES_VISIBLES = 3;   // cines por película antes del desplegable
const FILAS_PASES = 1;      // una sola fila de horas por cine en la vista de películas; lo que no cabe, tras «+N»
const BARATO = 6; // € (igual que precios.BARATO)

let diaElegido = false;  // el usuario ha elegido día (no saltar solo a mañana)
const st = {
  vista: "peliculas", dia: null, q: "", cine: "", cadenas: new Set(),
  vose: false, mis: false, barato: false, ocultarPasadas: true, desde: 10, hasta: 24, pos: null, evento: "", pronto: false,
  quedada: null, // {paso: "a"|"b"|"listo", a: {lat,lon}, b: {lat,lon}, radio: km}
};
// «Mis cines»: favoritos guardados solo en este navegador (sin cuentas ni cookies)
const CLAVE_FAVS = "cm_mis_cines";
const FAVS = new Set((() => { try { return JSON.parse(localStorage.getItem(CLAVE_FAVS) || "[]"); } catch { return []; } })());
const guardarFavs = () => { try { localStorage.setItem(CLAVE_FAVS, JSON.stringify([...FAVS])); } catch { /* modo privado */ } };
const btnFav = (cid) => `<button type="button" class="fav" data-fav="${esc(cid)}" aria-pressed="${FAVS.has(cid)}"
  title="${FAVS.has(cid) ? "Quitar de mis cines" : "Añadir a mis cines"}" aria-label="${FAVS.has(cid) ? "Quitar de mis cines" : "Añadir a mis cines"}">${FAVS.has(cid) ? "★" : "☆"}</button>`;
const favPrimero = (a, b) => (FAVS.has(b) ? 1 : 0) - (FAVS.has(a) ? 1 : 0);
let IDX = null, PELIS = new Map(), CINES = new Map(), CADENAS = [], ENLACES = [], OTRAS = [];
const cacheDias = new Map();
let mapa = null, capaMarcadores = null;

// ------------------------------------------------------------------ utilidades
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const urlSegura = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
const norm = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const hoyISO = () => {
  const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
};
const ahoraISO = () => {
  const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
};
const hora = (t) => t.slice(11, 16);
const minutos = (t) => +t.slice(11, 13) * 60 + +t.slice(14, 16);

function km(a, b) {
  const R = 6371, r = Math.PI / 180;
  const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const x = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
}

function etiquetaDia(iso) {
  const d = new Date(iso + "T12:00:00");
  const hoy = hoyISO();
  const man = new Date(hoy + "T12:00:00"); man.setDate(man.getDate() + 1);
  if (iso === hoy) return ["Hoy", d.getDate()];
  if (iso === man.toISOString().slice(0, 10)) return ["Mañana", d.getDate()];
  return [DIAS_SEM[d.getDay()], d.getDate()];
}

// ------------------------------------------------------------------ estado ↔ URL
function leerHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("vista")) st.vista = h.get("vista");
  if (h.get("dia")) { st.dia = h.get("dia"); diaElegido = st.dia !== hoyISO(); }
  st.q = h.get("q") || "";
  st.cine = h.get("cine") || "";
  st.cadenas = new Set((h.get("cadenas") || "").split(",").filter(Boolean));
  st.vose = h.get("vose") === "1";
  st.barato = h.get("barato") === "1";
  st.evento = h.get("evento") || "";
  st.pronto = h.get("pronto") === "1";
}
function escribirHash() {
  const h = new URLSearchParams();
  if (st.vista !== "peliculas") h.set("vista", st.vista);
  if (st.dia) h.set("dia", st.dia);
  if (st.q) h.set("q", st.q);
  if (st.cine) h.set("cine", st.cine);
  if (st.cadenas.size) h.set("cadenas", [...st.cadenas].join(","));
  if (st.vose) h.set("vose", "1");
  if (st.barato) h.set("barato", "1");
  if (st.evento) h.set("evento", st.evento);
  if (st.pronto) h.set("pronto", "1");
  history.replaceState(null, "", "#" + h.toString());
}

// ------------------------------------------------------------------ datos
async function cargarIndice() {
  const r = await fetch("data/index.json", { cache: "no-cache" });
  if (!r.ok) throw new Error("No hay data/index.json");
  IDX = await r.json();
  IDX.peliculas.forEach((p) => PELIS.set(p.id, p));
  IDX.cines.forEach((c) => CINES.set(c.id, c));
  CADENAS = [...new Set(IDX.cines.filter((c) => !c.enlace).map((c) => c.cadena))].sort();
  ENLACES = IDX.cines.filter((c) => c.enlace);
  OTRAS = IDX.otras_cadenas || [];
}
async function cargarDia(dia) {
  if (!cacheDias.has(dia)) {
    cacheDias.set(dia, fetch(`data/dias/${dia}.json`).then((r) => (r.ok ? r.json() : [])));
  }
  return cacheDias.get(dia);
}

// «Empieza en las próximas 2 h»: de ahora a ahora + 2 h (mismo formato que s.t, hora local)
const enDosHoras = () => {
  const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset() + 120);
  return d.toISOString().slice(0, 16);
};

function filtrar(sesiones) {
  const q = norm(st.q.trim());
  const ahora = ahoraISO();
  const limitePronto = st.pronto ? enDosHoras() : null;
  const dMin = st.desde * 60, hMax = st.hasta * 60;
  return sesiones.filter((s) => {
    const cine = CINES.get(s.c), peli = PELIS.get(s.p);
    if (!cine || !peli) return false;
    if (st.cine && s.c !== st.cine) return false;
    if (st.mis && FAVS.size && !FAVS.has(s.c)) return false;
    if (st.cadenas.size && !st.cadenas.has(cine.cadena)) return false;
    if (st.vose && !(s.v === "VOSE" || s.v === "VO")) return false;
    if (st.barato && !(s.pr != null && !s.pa && s.pr <= BARATO)) return false;
    if (st.evento === "*" && !(s.e && s.e.length)) return false;
    if (st.evento && st.evento !== "*" && !(s.e || []).includes(st.evento)) return false;
    if (quedadaLista() && !(cine.lat && (st.quedada.radio > 30 || puntuacion(cine) <= st.quedada.radio))) return false;
    if (st.ocultarPasadas && s.t < ahora) return false;
    if (limitePronto && (s.t < ahora || s.t > limitePronto)) return false;
    const m = minutos(s.t);
    // pases de madrugada (00:00–05:59) cuentan como "tarde" para el filtro horario
    const mm = m < 360 ? m + 1440 : m;
    if (mm < dMin || mm > hMax) return false;
    if (q && !norm(peli.titulo).includes(q)) return false;
    return true;
  });
}

// ------------------------------------------------------------------ pintar
const precioTxt = (x) => (x === 0 ? "Gratis" : `${x.toFixed(2).replace(".", ",").replace(",00", "")} €`);

// compacto = {habitual: precio más repetido del cine}: el precio va en la cabecera del cine
// y en el pase solo aparece si es más barato (rebaja), en verde.
function htmlPase(s, compacto = false) {
  const tags = [];
  const barato = compacto && s.pr != null && !s.pa && compacto.habitual != null && s.pr < compacto.habitual;
  if (s.v) tags.push(`<span class="tag v">${esc(s.v)}</span>`);
  if (compacto && (s.e || []).length) tags.push(`<span class="tag e">★</span>`);
  else (s.e || []).forEach((e) => tags.push(`<span class="tag e">${esc(e)}</span>`));
  (s.f || []).forEach((f) => tags.push(`<span class="tag">${esc(f)}</span>`));
  if (compacto) {
    if (barato) tags.push(`<span class="tag pr rebaja">${esc(precioTxt(s.pr))}</span>`);
  } else {
    if (s.r) tags.push(`<span class="tag r">${esc(s.r)}</span>`);
    if (s.pr != null) tags.push(s.pa ? `<span class="tag pr aprox">≈ ${esc(precioTxt(s.pr))} aprox.</span>`
      : `<span class="tag pr">${esc(precioTxt(s.pr))}</span>`);
  }
  const pasada = s.t < ahoraISO() ? " pasada" : "";
  const prev = s.prev ? " prev" : "";
  const title = [s.s ? `Sala ${s.s}` : "",
    compacto && s.r ? s.r : "",
    compacto && (s.e || []).length ? s.e.join(", ") : "",
    compacto && s.pr != null ? (s.pa ? `≈ ${precioTxt(s.pr)}` : precioTxt(s.pr)) : "",
    s.pr != null ? (s.px ? "precio publicado por el cine" : s.pa ? "precio aproximado, NO oficial: confírmalo en la web del cine"
      : "precio según la tarifa que publica el cine (entrada general)") : "",
    s.prev ? "dato de la ejecución anterior" : ""]
    .filter(Boolean).join(" · ");
  const u = urlSegura(s.u);
  const tag = u ? "a" : "span";
  const href = u ? ` href="${esc(u)}" target="_blank" rel="noopener"` : "";
  const reb = barato ? " rebaja" : "";
  return `<${tag} class="pase${pasada}${prev}${reb}"${href} title="${esc(title)}">${hora(s.t)}${tags.join("")}</${tag}>`;
}

// Precio de un cine para su cabecera: el más repetido (habitual) y el rango oficial.
function resumenPrecio(ses) {
  const of = ses.filter((x) => x.pr != null && !x.pa).map((x) => x.pr);
  const ap = ses.filter((x) => x.pr != null && x.pa).map((x) => x.pr);
  if (!of.length) {
    if (!ap.length) return { txt: "", habitual: null };
    return { txt: ` · <span class="precio-cine aprox" title="precio aproximado, NO oficial: confírmalo en la web del cine">≈ ${esc(precioTxt(Math.min(...ap)))} aprox.</span>`, habitual: null };
  }
  const n = new Map();
  of.forEach((x) => n.set(x, (n.get(x) || 0) + 1));
  const habitual = [...n.entries()].sort((a, b) => b[1] - a[1] || b[0] - a[0])[0][0];
  const mx = Math.max(...of);
  const txt = habitual === mx ? precioTxt(habitual) : `${precioTxt(habitual).replace(" €", "")}–${precioTxt(mx)}`;
  // Rebaja de todo el día (día del espectador…): el verde va en la cabecera, no en cada pase
  const r = ses.find((x) => x.pr === habitual && x.r)?.r;
  const tit = r ? `${r}: precio rebajado` : "precio de la entrada general según el cine; en verde, las horas más baratas";
  return { txt: ` · <span class="precio-cine${r ? " rebaja" : ""}" title="${esc(tit)}">${esc(txt)}${r ? ` · ${esc(r)}` : ""}</span>`, habitual };
}

function htmlPases(lista, max = MAX_PASES_COLAPSADO, compacto = false) {
  lista.sort((a, b) => a.t.localeCompare(b.t));
  const h = (s) => htmlPase(s, compacto);
  if (lista.length <= max) return lista.map(h).join("");
  const vis = lista.slice(0, max).map(h).join("");
  const resto = lista.slice(max).map(h).join("");
  return `${vis}<details class="mas"><summary>+${lista.length - max}</summary><div class="pases">${resto}</div></details>`;
}

const SOL = { lat: 40.4169, lon: -3.7035 }; // Puerta del Sol: orden por defecto sin ubicación
const quedadaLista = () => st.quedada && st.quedada.paso === "listo";
// Justo para los dos: lo que importa es lo que tiene que andar el que más lejos queda
const puntuacion = (c) => Math.max(km(st.quedada.a, c), km(st.quedada.b, c));

function ordenCines(ids) {
  return ids.sort((a, b) => {
    const A = CINES.get(a), B = CINES.get(b);
    if (favPrimero(a, b)) return favPrimero(a, b);
    if (quedadaLista() && A.lat && B.lat) return puntuacion(A) - puntuacion(B);
    if (st.pos && A.lat && B.lat) return km(st.pos, A) - km(st.pos, B);
    return A.nombre.localeCompare(B.nombre, "es");
  });
}
const distTxt = (c) => {
  if (!c.lat) return "";
  if (quedadaLista()) {
    const f = (p) => km(p, c).toFixed(1).replace(".", ",");
    return ` · ${f(st.quedada.a)} km tú / ${f(st.quedada.b)} km tu amigo/a`;
  }
  return st.pos ? ` · ${km(st.pos, c).toFixed(1).replace(".", ",")} km` : "";
};

function agrupar(lista, clave) {
  const m = new Map();
  for (const s of lista) {
    if (!m.has(s[clave])) m.set(s[clave], []);
    m.get(s[clave]).push(s);
  }
  return m;
}

function pintarPorPelicula(lista) {
  const porPeli = agrupar(lista, "p");
  const mejor = (pid) => Math.min(...porPeli.get(pid).map((s) => puntuacion(CINES.get(s.c))));
  const ids = [...porPeli.keys()].sort((a, b) =>
    (quedadaLista() ? mejor(a) - mejor(b) : 0)
    || porPeli.get(b).length - porPeli.get(a).length
    || PELIS.get(a).titulo.localeCompare(PELIS.get(b).titulo, "es"));
  // Con una sola película (búsqueda), todo desplegado
  const abierto = ids.length === 1 ? " open" : "";
  const fila = (cid, porCine) => {
    const c = CINES.get(cid), ses = porCine.get(cid);
    const pr = resumenPrecio(ses);
    return `<div class="grupo"><div class="quien">${btnFav(cid)}${esc(c.nombre)}<small>${esc(c.cadena)}${distTxt(c)}${pr.txt}</small></div>
      <div class="pases">${htmlPases(ses, Infinity, { habitual: pr.habitual })}</div></div>`;
  };
  return ids.map((pid) => {
    const p = PELIS.get(pid), ses = porPeli.get(pid);
    const porCine = agrupar(ses, "c");
    // Con ubicación o quedada: los más cercanos. Si no: los más céntricos (cercanía a Sol).
    const dSol = (cid) => (CINES.get(cid).lat ? km(SOL, CINES.get(cid)) : 999);
    const orden = (st.pos || quedadaLista()) ? ordenCines([...porCine.keys()])
      : [...porCine.keys()].sort((a, b) => favPrimero(a, b) || dSol(a) - dSol(b)
        || CINES.get(a).nombre.localeCompare(CINES.get(b).nombre, "es"));
    const vis = orden.slice(0, CINES_VISIBLES).map((cid) => fila(cid, porCine)).join("");
    const resto = orden.slice(CINES_VISIBLES);
    const mas = resto.length
      ? `<details class="mas-cines"${abierto}><summary>Ver ${resto.length} cine${resto.length > 1 ? "s" : ""} más</summary>
          ${resto.map((cid) => fila(cid, porCine)).join("")}</details>`
      : "";
    const poster = `cartel/${encodeURIComponent(pid)}.svg`; // cartel propio (carteles.py)
    const esp = ses.filter((s) => s.e && s.e.length).length;
    const meta = [p.duracion ? `${p.duracion} min` : "", `${porCine.size} cine${porCine.size > 1 ? "s" : ""}`,
      `${ses.length} pase${ses.length > 1 ? "s" : ""}`, esp ? `★ ${esp} especial${esp > 1 ? "es" : ""}` : ""]
      .filter(Boolean).join(" · ");
    return `<article class="card peli${poster ? "" : " sin-poster"}">
      ${poster ? `<img class="poster" loading="lazy" src="${esc(poster)}" alt="" onerror="this.closest('.card').classList.add('sin-poster');this.remove()">` : ""}
      <div class="cuerpo"><h2><a href="pelicula/${encodeURIComponent(pid)}/">${esc(p.titulo)}</a></h2><div class="meta">${meta}</div>${vis}${mas}</div></article>`;
  }).join("");
}

// Vista «Carteles»: rejilla para explorar; al pulsar uno, la vista de películas filtrada por ese título
function pintarCarteles(lista) {
  const porPeli = agrupar(lista, "p");
  const ahora = ahoraISO();
  const ids = [...porPeli.keys()].sort((a, b) => porPeli.get(b).length - porPeli.get(a).length
    || PELIS.get(a).titulo.localeCompare(PELIS.get(b).titulo, "es"));
  return `<div class="rejilla">${ids.map((pid) => {
    const p = PELIS.get(pid), ses = porPeli.get(pid);
    const ncin = new Set(ses.map((s) => s.c)).size;
    const prox = ses.map((s) => s.t).filter((t) => t >= ahora).sort()[0];
    return `<button type="button" class="cartel" data-titulo="${esc(p.titulo)}">
      <img loading="lazy" src="cartel/${encodeURIComponent(pid)}.svg" alt="" onerror="this.style.visibility='hidden'">
      <strong>${esc(p.titulo)}</strong>
      <small>${ses.length} pase${ses.length > 1 ? "s" : ""} · ${ncin} cine${ncin > 1 ? "s" : ""}${prox && st.dia === hoyISO() ? ` · <span class="proximo">próximo ${hora(prox)}</span>` : ""}</small></button>`;
  }).join("")}</div>`;
}
document.addEventListener("click", (e) => {
  const c = e.target.closest?.(".rejilla .cartel");
  if (!c) return;
  st.q = c.dataset.titulo; $("#q").value = st.q;
  st.vista = "peliculas";
  document.querySelectorAll(".vista button").forEach((x) => x.setAttribute("aria-selected", x.dataset.vista === "peliculas"));
  contar("cartel-abierto");
  render().then(() => $("#resultados").scrollIntoView({ block: "start" }));
});

document.addEventListener("click", (e) => {
  const b = e.target.closest?.("button.fav");
  if (!b) return;
  const cid = b.dataset.fav;
  FAVS.has(cid) ? FAVS.delete(cid) : (FAVS.add(cid), contar("mis-cines-anadir"));
  guardarFavs();
  if (!FAVS.size) st.mis = false;
  marcarMis();
  render();
});
function marcarMis() {
  const l = $("#lblMis"); if (!l) return;
  l.hidden = !FAVS.size;
  $("#mis").checked = st.mis;
}

function htmlTambien() {
  if (!OTRAS.length) return "";
  const links = OTRAS.map((o) => {
    const u = urlSegura(o.web);
    return u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(o.cadena)}</a>` : esc(o.cadena);
  }).join(" · ");
  return `<p class="tambien">Consulta también horarios en ${links} ↗</p>`;
}

function htmlCinesEnlace() {
  if (!ENLACES.length) return "";
  if (st.cine && !CINES.get(st.cine)?.enlace) return "";
  const lista = ENLACES.filter((c) => !st.cadenas.size || st.cadenas.has(c.cadena));
  if (!lista.length) return "";
  const ord = ordenCines(lista.map((c) => c.id)).map((id) => CINES.get(id));
  const items = ord.map((c) => {
    const u = urlSegura(c.web);
    const ap = c.aprox != null ? ` <span class="tag pr aprox" title="Precio aproximado, NO oficial: confírmalo en su web">≈ ${esc(precioTxt(c.aprox))} aprox.</span>` : "";
    return `<li>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(c.nombre)} ↗</a>` : esc(c.nombre)}${ap}<small>${distTxt(c).replace(" · ", "")}</small></li>`;
  }).join("");
  return `<article class="card sin-poster enlaces"><div>
    <h2>Más cines (horarios en su web)</h2>
    <div class="meta">Estas cadenas no permiten que mostremos sus horarios aquí; te llevamos a su web.</div>
    <ul class="lista-enlaces">${items}</ul></div></article>`;
}

function pintarPorCine(lista) {
  const porCine = agrupar(lista, "c");
  return ordenCines([...porCine.keys()]).map((cid) => {
    const c = CINES.get(cid), ses = porCine.get(cid);
    const porPeli = agrupar(ses, "p");
    const grupos = [...porPeli.keys()]
      .sort((a, b) => PELIS.get(a).titulo.localeCompare(PELIS.get(b).titulo, "es"))
      .map((pid) => `<div class="grupo"><div class="quien">${esc(PELIS.get(pid).titulo)}</div>
        <div class="pases">${htmlPases(porPeli.get(pid))}</div></div>`).join("");
    const web = urlSegura(c.web);
    return `<article class="card sin-poster"><div>
      <h2>${btnFav(cid)}${web ? `<a href="${esc(web)}" target="_blank" rel="noopener">${esc(c.nombre)}</a>` : esc(c.nombre)}</h2>
      <div class="meta">${esc(c.cadena)}${distTxt(c)} · ${porPeli.size} películas · ${ses.length} pases</div>
      ${grupos}</div></article>`;
  }).join("");
}

// Leaflet (≈ 150 KB) solo cuando el mapa se va a ver: en móvil está muy abajo y casi nadie llega.
const LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist/leaflet";
let cargaLeaflet = null, ultimaLista = null;
function cargarLeaflet() {
  if (window.L) return Promise.resolve();
  if (cargaLeaflet) return cargaLeaflet;
  cargaLeaflet = new Promise((ok, mal) => {
    const css = document.createElement("link");
    css.rel = "stylesheet"; css.href = LEAFLET + ".css";
    document.head.appendChild(css);
    const js = document.createElement("script");
    js.src = LEAFLET + ".js"; js.onload = ok; js.onerror = mal;
    document.head.appendChild(js);
  });
  return cargaLeaflet.then(() => { if (ultimaLista) pintarMapa(ultimaLista); }).catch(() => { cargaLeaflet = null; });
}
function vigilarMapa() {
  const el = $("#map"); if (!el) return;
  if (!("IntersectionObserver" in window)) { cargarLeaflet(); return; }
  const io = new IntersectionObserver((ents) => {
    if (ents.some((x) => x.isIntersecting)) { io.disconnect(); cargarLeaflet(); }
  }, { rootMargin: "300px" });
  io.observe(el);
}

function pintarMapa(lista) {
  ultimaLista = lista;
  if (!window.L) return;
  if (!mapa) {
    mapa = L.map("map", { zoomControl: true, attributionControl: true }).setView([40.42, -3.70], 10);
    // CARTO pide API key desde dic-2026: teselas de OpenStreetMap, oscurecidas por CSS (.leaflet-tile-pane)
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(mapa);
    capaMarcadores = L.layerGroup().addTo(mapa);
    mapa.on("click", (e) => ponPunto(e.latlng.lat, e.latlng.lng));
  }
  capaMarcadores.clearLayers();
  const cuenta = new Map();
  lista.forEach((s) => cuenta.set(s.c, (cuenta.get(s.c) || 0) + 1));
  const pts = [];
  for (const [cid, n] of cuenta) {
    const c = CINES.get(cid);
    if (!c?.lat) continue;
    pts.push([c.lat, c.lon]);
    const sel = st.cine === cid;
    const m = L.circleMarker([c.lat, c.lon], {
      radius: Math.min(6 + Math.sqrt(n), 16), weight: sel ? 3 : 1,
      color: sel ? "#f5b942" : "#5eead4", fillColor: sel ? "#f5b942" : "#5eead4", fillOpacity: .55,
    });
    const div = document.createElement("div");
    div.innerHTML = `<strong>${esc(c.nombre)}</strong><br>${esc(c.cadena)} · ${n} pases<br>`;
    const b = document.createElement("button");
    b.className = "secundario";
    b.textContent = sel ? "Ver todos los cines" : "Ver sólo este cine";
    b.onclick = () => { st.cine = sel ? "" : cid; $("#cine").value = st.cine; mapa.closePopup(); render(); };
    div.appendChild(b);
    m.bindPopup(div).addTo(capaMarcadores);
  }
  for (const c of ENLACES) {
    if (!c.lat || (st.cadenas.size && !st.cadenas.has(c.cadena))) continue;
    const u = urlSegura(c.web);
    L.circleMarker([c.lat, c.lon], { radius: 5, weight: 1, color: "#8b97ad", fillColor: "#8b97ad", fillOpacity: .35 })
      .bindPopup(`<strong>${esc(c.nombre)}</strong><br>${esc(c.cadena)}<br>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener">Ver horarios en su web ↗</a>` : ""}`)
      .addTo(capaMarcadores);
  }
  if (st.quedada) pintarQuedada();
  if (st.pos) L.circleMarker([st.pos.lat, st.pos.lon], { radius: 5, color: "#fff", fillOpacity: 1 })
    .bindTooltip("Tú").addTo(capaMarcadores);
  if (pts.length && !st.cine && !st.quedada) mapa.fitBounds(pts, { padding: [20, 20], maxZoom: 12 });
}

// ------------------------------------------------------------------ quedada
function iconoPersona(txt) {
  return L.divIcon({ className: "pin", html: `<span>${txt}</span>`, iconSize: null });
}
function pintarQuedada() {
  const q = st.quedada;
  const pon = (clave, txt) => {
    if (!q[clave]) return;
    const m = L.marker([q[clave].lat, q[clave].lon], { icon: iconoPersona(txt), draggable: true });
    m.on("dragend", () => { const ll = m.getLatLng(); q[clave] = { lat: ll.lat, lon: ll.lng }; render(); });
    m.addTo(capaMarcadores);
  };
  pon("a", "Tú"); pon("b", "Amigo/a");
  if (quedadaLista()) {
    const mid = { lat: (q.a.lat + q.b.lat) / 2, lon: (q.a.lon + q.b.lon) / 2 };
    L.polyline([[q.a.lat, q.a.lon], [q.b.lat, q.b.lon]], { color: "#f5b942", weight: 1, dashArray: "4 6" }).addTo(capaMarcadores);
    L.circleMarker([mid.lat, mid.lon], { radius: 4, color: "#f5b942", fillOpacity: 1 }).bindTooltip("Punto medio").addTo(capaMarcadores);
  }
}
function ayudaQuedada() {
  const q = st.quedada;
  const t = !q ? "" : q.paso === "a" ? "1/2 · Pulsa en el mapa dónde estás tú (o usa tu ubicación)."
    : q.paso === "b" ? "2/2 · Ahora pulsa dónde está tu amigo/a."
    : "Listo: cines ordenados por lo que tiene que moverse el que más lejos queda. Puedes arrastrar los puntos.";
  $("#quedadaAyuda").textContent = t;
  $("#quedadaPanel").hidden = !q;
  $("#btnQuedada").hidden = !!q;
}
function ponPunto(lat, lon) {
  const q = st.quedada; if (!q) return;
  if (q.paso === "a") { q.a = { lat, lon }; q.paso = "b"; }
  else if (q.paso === "b") { q.b = { lat, lon }; q.paso = "listo"; }
  else return;
  ayudaQuedada(); render();
}
function montarQuedada() {
  $("#btnQuedada").onclick = () => {
    cargarLeaflet();  // la quedada se marca en el mapa
    contar("quedada");
    st.quedada = { paso: "a", radio: +$("#qRadio").value };
    ayudaQuedada();
    $("#map").scrollIntoView({ behavior: "smooth", block: "center" });
  };
  $("#qReset").onclick = () => { st.quedada = { paso: "a", radio: st.quedada.radio }; ayudaQuedada(); render(); };
  $("#qSalir").onclick = () => { st.quedada = null; ayudaQuedada(); render(); };
  $("#qMiUbic").onclick = () => navigator.geolocation?.getCurrentPosition(
    (p) => { st.quedada.paso = st.quedada.paso === "listo" ? "listo" : "a";
      if (st.quedada.paso === "listo") { st.quedada.a = { lat: p.coords.latitude, lon: p.coords.longitude }; render(); }
      else ponPunto(p.coords.latitude, p.coords.longitude); },
    () => { $("#quedadaAyuda").textContent = "No pude obtener tu ubicación: pulsa en el mapa."; });
  $("#qRadio").oninput = (e) => {
    $("#qRadioTxt").textContent = +e.target.value > 30 ? "sin límite" : `${e.target.value} km`;
    if (st.quedada) { st.quedada.radio = +e.target.value; clearTimeout(window.__qr); window.__qr = setTimeout(render, 150); }
  };
}

function rellenarEventos(ses) {
  const tipos = [...new Set(ses.flatMap((s) => s.e || []))].sort((a, b) => a.localeCompare(b, "es"));
  const sel = $("#evento");
  sel.innerHTML = `<option value="">Todas las sesiones</option>` +
    (tipos.length ? `<option value="*">★ Sólo sesiones especiales</option>` : "") +
    tipos.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
  if (st.evento && st.evento !== "*" && !tipos.includes(st.evento)) st.evento = "";
  sel.value = st.evento;
}

// Si hoy ya han empezado todas las sesiones (de noche, o en Nochebuena) y nadie ha elegido día,
// la portada salta sola a mañana en vez de quedarse vacía.
function marcarDia(d) {
  st.dia = d;
  document.querySelectorAll(".dia").forEach((x) => x.setAttribute("aria-pressed", x.dataset.dia === d));
}
function diaSiguiente(d) { return IDX.dias.find((x) => x > d); }
const todoPasado = (ses) => ses.length > 0 && ses.every((s) => s.t < ahoraISO());

async function render() {
  let ses = await cargarDia(st.dia);
  if (!diaElegido && !st.pronto && st.ocultarPasadas && st.dia === hoyISO() && todoPasado(ses) && diaSiguiente(st.dia)) {
    marcarDia(diaSiguiente(st.dia));
    ses = await cargarDia(st.dia);
  }
  escribirHash();
  rellenarEventos(ses);
  const lista = filtrar(ses);
  const cont = $("#resultados");
  if (!ses.length) cont.innerHTML = `<div class="vacio"><p><strong>Los cines aún no han publicado horarios para este día.</strong></p>
    <p>Elige otro día arriba o mira los <a href="proximos-estrenos/">próximos estrenos</a>, que ya venden entradas.</p></div>`;
  else if (!lista.length) cont.innerHTML = quedadaLista()
    ? `<div class="vacio"><p><strong>Ningún cine a menos de ${st.quedada.radio} km para los dos.</strong></p><p>Sube el máximo por persona en el panel de la quedada.</p></div>`
    : htmlSinResultados(ses);
  else cont.innerHTML = htmlDatosAntiguos() + (st.vista === "cines" ? pintarPorCine(lista) + htmlCinesEnlace()
    : st.vista === "carteles" ? pintarCarteles(lista)
    : htmlTambien() + pintarPorPelicula(lista));
  marcarFiltros();
  limitarFilas(cont);
  pintarMapa(lista);
}

// Sin resultados: dice qué filtros están puestos y deja quitarlos uno a uno (o todos).
function filtrosActivos() {
  const hh = (h) => (h === 24 ? "24:00" : String(h).padStart(2, "0") + ":00");
  const f = [];
  if (st.q) f.push(["q", `Búsqueda «${st.q}»`]);
  if (st.cine) f.push(["cine", CINES.get(st.cine)?.nombre || "Un cine"]);
  st.cadenas.forEach((c) => f.push(["cadena:" + c, c]));
  if (st.mis) f.push(["mis", "Solo mis cines"]);
  if (st.vose) f.push(["vose", "Solo VOSE/VO"]);
  if (st.barato) f.push(["barato", "Más baratas"]);
  if (st.pronto) f.push(["pronto", "En las próximas 2 h"]);
  if (st.evento) f.push(["evento", st.evento === "*" ? "Solo sesiones especiales" : st.evento]);
  if (st.desde !== 10 || st.hasta !== 24) f.push(["franja", `De ${hh(st.desde)} a ${hh(st.hasta)}`]);
  return f;
}
function htmlSinResultados(ses) {
  const f = filtrosActivos();
  if (st.dia === hoyISO() && todoPasado(ses)) {
    const man = diaSiguiente(st.dia);
    return `<div class="vacio"><p><strong>Ya han empezado todas las sesiones de hoy.</strong></p>
      ${man ? `<p><button type="button" class="link" data-ir-dia="${man}">Ver las de mañana</button></p>` : ""}</div>`;
  }
  // ¿La película buscada está otro día? (solo mirando el índice: no descarga nada)
  let otro = "";
  if (st.q) {
    const qn = norm(st.q);
    const p = [...PELIS.values()].find((x) => norm(x.titulo).includes(qn));
    if (p && !ses.some((s) => s.p === p.id)) otro = `<p>«${esc(p.titulo)}» no tiene sesiones este día:
      mira su <a href="pelicula/${esc(p.id)}/">ficha con todos los días</a>.</p>`;
  }
  const chips = f.map(([k, t]) => `<button type="button" class="chip quitar" data-quitar="${esc(k)}" aria-label="Quitar filtro: ${esc(t)}">${esc(t)} ✕</button>`).join("");
  return `<div class="vacio"><p><strong>No hay sesiones con estos filtros.</strong></p>${otro}
    ${f.length ? `<p class="filtros-activos">${chips}</p><p><button type="button" class="link" data-quitar="todo">Quitar todos los filtros</button></p>` : ""}</div>`;
}
document.addEventListener("click", (e) => {
  const d = e.target.closest?.("[data-ir-dia]");
  if (d) { diaElegido = true; marcarDia(d.dataset.irDia); render(); return; }
  const b = e.target.closest?.("[data-quitar]"); if (!b) return;
  const k = b.dataset.quitar;
  if (k === "todo") return $("#limpiar").click();
  if (k === "q") { st.q = ""; $("#q").value = ""; }
  else if (k === "cine") { st.cine = ""; $("#cine").value = ""; }
  else if (k.startsWith("cadena:")) {
    st.cadenas.delete(k.slice(7));
    document.querySelectorAll(`.chip[data-cadena]`).forEach((x) => x.setAttribute("aria-pressed", st.cadenas.has(x.dataset.cadena)));
  }
  else if (k === "mis") { st.mis = false; $("#mis").checked = false; }
  else if (k === "vose") { st.vose = false; $("#vose").checked = false; }
  else if (k === "barato") { st.barato = false; $("#barato").checked = false; }
  else if (k === "pronto") { st.pronto = false; $("#pronto").checked = false; }
  else if (k === "evento") { st.evento = ""; $("#evento").value = ""; }
  else if (k === "franja") { $("#desde").value = 10; $("#hasta").value = 24; $("#desde").dispatchEvent(new Event("input")); return; }
  render();
});

// Si alguna cadena lleva más de 6 h sin actualizarse, se dice (y se muestran sus últimos horarios conocidos).
function htmlDatosAntiguos() {
  const ahora = Date.now(), viejas = [];
  for (const [cad, e] of Object.entries(IDX?.estado || {})) {
    if (e.ok !== false || !e.reutilizadas) continue;
    const desde = e.fallo_desde ? Date.parse(e.fallo_desde) : null;
    if (desde && ahora - desde < 6 * 3600e3) continue;
    const ref = e.ultimo_ok || e.fallo_desde;
    const cuando = ref ? new Date(ref).toLocaleDateString("es-ES", { day: "numeric", month: "short" }) : "";
    viejas.push(`${esc(cad)}${cuando ? ` (datos del ${cuando})` : ""}`);
  }
  if (!viejas.length) return "";
  return `<p class="aviso-datos" role="status">⚠️ No hemos podido actualizar ${viejas.join(", ")}:
    se muestran sus últimos horarios conocidos. Confírmalos en la web del cine. <a href="estado/">Estado de los datos</a></p>`;
}

// Vista de películas: como mucho FILAS_PASES filas de horas por cine; lo que no cabe, tras un «+N».
// Se mide en pantalla (las etiquetas VOSE, rebaja, precio… cambian el ancho de cada pase).
function limitarFilas(raiz) {
  raiz.querySelectorAll(".card.peli .pases:not([data-todo])").forEach((caja) => {
    if (!caja.offsetParent) return; // dentro de un desplegable cerrado: se hace al abrirlo
    caja.querySelector(":scope > .mas-pases")?.remove();
    const pases = [...caja.children];
    pases.forEach((el) => { el.hidden = false; });
    caja.classList.add("midiendo"); // se mide con salto de línea; fuera de aquí la fila no salta
    const filas = [...new Set(pases.map((el) => el.offsetTop))];
    if (filas.length <= FILAS_PASES) { caja.classList.remove("midiendo"); return; }
    const ultima = filas[FILAS_PASES - 1];
    const btn = document.createElement("button");
    btn.type = "button"; btn.className = "mas-pases";
    btn.title = "Ver todas las horas de este cine";
    btn.addEventListener("click", () => {
      contar("mas-pases");
      caja.dataset.todo = "1"; btn.remove();
      pases.forEach((el) => { el.hidden = false; });
    });
    caja.appendChild(btn);
    let visibles = pases.filter((el) => el.offsetTop <= ultima).length;
    pases.slice(visibles).forEach((el) => { el.hidden = true; });
    // hueco para el «+N» al final de la última fila
    for (;;) {
      btn.textContent = `+${pases.length - visibles}`;
      if (btn.offsetTop <= ultima || visibles === 1) break;
      pases[--visibles].hidden = true;
    }
    caja.classList.remove("midiendo");
  });
}
// Recalcular si cambia el ancho (ventana, barra de scroll, anuncios que se cargan después…)
let tRedim = null, anchoPrevio = 0;
new ResizeObserver(([e]) => {
  const w = Math.round(e.contentRect.width);
  if (w === anchoPrevio) return;
  anchoPrevio = w;
  clearTimeout(tRedim);
  tRedim = setTimeout(() => limitarFilas($("#resultados")), 100);
}).observe($("#resultados"));
// Al abrir «Ver N cines más», recortar también esas filas
document.addEventListener("toggle", (e) => {
  if (e.target.matches?.(".mas-cines") && e.target.open) { limitarFilas(e.target); contar("ver-mas-cines"); }
}, true);

// ------------------------------------------------------------------ UI
function montarUI() {
  // días
  const hoy = hoyISO();
  const dias = IDX.dias.filter((d) => d >= hoy);
  if (!st.dia || !dias.includes(st.dia)) st.dia = dias[0] || IDX.dias[IDX.dias.length - 1];
  $("#dias").innerHTML = dias.map((d) => {
    const [a, b] = etiquetaDia(d);
    return `<button class="dia" data-dia="${d}" aria-pressed="${d === st.dia}"><small>${a}</small><strong>${b}</strong></button>`;
  }).join("");
  $("#dias").onclick = (e) => {
    const b = e.target.closest(".dia"); if (!b) return;
    diaElegido = true;
    marcarDia(b.dataset.dia);
    if (st.pronto && st.dia !== hoyISO()) { st.pronto = false; $("#pronto").checked = false; }
    render();
  };

  // cines y cadenas
  $("#cine").innerHTML = `<option value="">Todos los cines</option>` +
    [...CINES.values()].filter((c) => !c.enlace).sort((a, b) => a.nombre.localeCompare(b.nombre, "es"))
      .map((c) => `<option value="${esc(c.id)}">${esc(c.nombre)}</option>`).join("");
  $("#cine").value = st.cine;
  $("#cadenas").innerHTML = CADENAS.map((c) =>
    `<button class="chip" data-cadena="${esc(c)}" aria-pressed="${st.cadenas.has(c)}">${esc(c)}</button>`).join("");
  $("#cadenas").onclick = (e) => {
    const b = e.target.closest(".chip"); if (!b) return;
    const c = b.dataset.cadena;
    st.cadenas.has(c) ? st.cadenas.delete(c) : st.cadenas.add(c);
    b.setAttribute("aria-pressed", st.cadenas.has(c));
    render();
  };

  // vista
  document.querySelectorAll(".vista button").forEach((b) => {
    b.setAttribute("aria-selected", b.dataset.vista === st.vista);
    b.onclick = () => {
      st.vista = b.dataset.vista;
      contar("vista-" + st.vista);
      document.querySelectorAll(".vista button").forEach((x) => x.setAttribute("aria-selected", x === b));
      render();
    };
  });

  // filtros
  let t;
  $("#q").value = st.q;
  $("#q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { st.q = e.target.value; render(); }, 150); };
  $("#cine").onchange = (e) => { st.cine = e.target.value; render(); };
  $("#evento").onchange = (e) => { st.evento = e.target.value; render(); };
  montarQuedada();
  marcarMis();
  $("#mis").onchange = (e) => { st.mis = e.target.checked; if (st.mis) contar("solo-mis-cines"); render(); };
  $("#vose").checked = st.vose;
  $("#vose").onchange = (e) => { st.vose = e.target.checked; render(); };
  $("#barato").checked = st.barato;
  $("#barato").onchange = (e) => { st.barato = e.target.checked; render(); };
  $("#pasadas").onchange = (e) => { st.ocultarPasadas = e.target.checked; render(); };
  $("#pronto").checked = st.pronto;
  $("#pronto").onchange = (e) => {
    st.pronto = e.target.checked;
    if (st.pronto) {  // solo tiene sentido hoy
      contar("proximas-2h");
      const hoyD = hoyISO();
      if (IDX.dias.includes(hoyD) && st.dia !== hoyD) {
        st.dia = hoyD;
        document.querySelectorAll(".dia").forEach((x) => x.setAttribute("aria-pressed", x.dataset.dia === hoyD));
      }
    }
    render();
  };
  // móvil: filtros plegados
  $("#btnFiltros").onclick = () => {
    const f = $("#filtros"), abierto = !f.classList.contains("abierto");
    f.classList.toggle("abierto", abierto);
    $("#btnFiltros").setAttribute("aria-expanded", abierto);
    if (abierto) contar("filtros-movil");
  };
  const franja = () => {
    let d = +$("#desde").value, h = +$("#hasta").value;
    if (d > h) [d, h] = [h, d];
    st.desde = d; st.hasta = h;
    $("#franja").textContent = `${String(d).padStart(2, "0")}:00 – ${h === 24 ? "24:00+" : String(h).padStart(2, "0") + ":00"}`;
  };
  $("#desde").oninput = $("#hasta").oninput = () => { franja(); clearTimeout(t); t = setTimeout(render, 120); };
  franja();
  $("#limpiar").onclick = () => {
    Object.assign(st, { q: "", cine: "", vose: false, mis: false, desde: 10, hasta: 24, evento: "", pronto: false });
    $("#mis").checked = false;
    $("#pronto").checked = false;
    st.cadenas.clear();
    $("#q").value = ""; $("#cine").value = ""; $("#vose").checked = false; $("#barato").checked = false; st.barato = false;
    $("#desde").value = 10; $("#hasta").value = 24; franja();
    document.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", false));
    render();
  };
  // La ubicación se guarda solo en este navegador, redondeada (~1 km), para ordenar por cercanía
  // en la próxima visita. Se borra con «Olvidar ubicación».
  const CLAVE_POS = "cm_pos";
  const textoCerca = () => { $("#cerca").textContent = st.pos ? "📍 Por cercanía · olvidar ubicación" : "📍 Ordenar cines por cercanía"; };
  try {
    const g = JSON.parse(localStorage.getItem(CLAVE_POS) || "null");
    if (g && typeof g.lat === "number" && typeof g.lon === "number") st.pos = { lat: g.lat, lon: g.lon };
  } catch { /* sin almacenamiento: no pasa nada */ }
  textoCerca();
  $("#cerca").onclick = () => {
    if (st.pos) {
      st.pos = null;
      try { localStorage.removeItem(CLAVE_POS); } catch { /* */ }
      textoCerca(); render(); return;
    }
    if (!navigator.geolocation) return;
    contar("cercania");
    $("#cerca").textContent = "Buscando tu ubicación…";
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const r = (x) => Math.round(x * 100) / 100;
        st.pos = { lat: r(p.coords.latitude), lon: r(p.coords.longitude) };
        try { localStorage.setItem(CLAVE_POS, JSON.stringify(st.pos)); } catch { /* */ }
        textoCerca(); render();
      },
      () => { $("#cerca").textContent = "No pude obtener tu ubicación"; },
      { timeout: 10000 },
    );
  };

  // cabecera + estado de las cadenas
  const gen = new Date(IDX.generado);
  $("#actualizado").textContent = `${IDX.peliculas.length} películas · ${CINES.size - ENLACES.length} cines · actualizado ${gen.toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" })}`;
  $("#estado").innerHTML = Object.entries(IDX.estado || {}).sort().map(([cad, e]) => {
    const ok = e.ok;
    const txt = ok ? `${e.sesiones} pases` : (e.reutilizadas ? `sin actualizar (uso ${e.reutilizadas} pases de ayer)` : "sin datos hoy");
    return `<div class="${ok ? "" : "ko"}">${ok ? "✔" : "⚠"} ${esc(cad)}: ${esc(txt)}</div>`;
  }).join("");
}

// Analítica sin cookies (GoatCounter): sólo si data/sitio.json trae el código (variable GOATCOUNTER
// del repo). Cuenta visitas y unos pocos clics (+N, ver más cines, cercanía, quedada, carteles,
// próximas 2 h, filtros en móvil) sin cookies ni datos personales.
function cargarGoatCounter(codigo) {
  if (!/^[a-z0-9-]{2,40}$/.test(codigo || "") || document.querySelector("script[data-goatcounter]")) return;
  const s = document.createElement("script");
  s.async = true; s.src = "https://gc.zgo.at/count.js";
  s.dataset.goatcounter = `https://${codigo}.goatcounter.com/count`;
  document.head.appendChild(s);
}
function contar(evento) {
  try { window.goatcounter?.count?.({ path: "evento/" + evento, title: evento, event: true }); } catch { /* */ }
}

// Móvil: el botón «Filtros» dice cuántos hay activos
function marcarFiltros() {
  const n = [st.cine, st.cadenas.size, st.vose, st.barato, st.evento, st.pronto, !st.ocultarPasadas,
    st.desde !== 10 || st.hasta !== 24].filter(Boolean).length;
  $("#btnFiltros").innerHTML = n ? `Filtros <span class="n">${n}</span>` : "Filtros";
}

// AdSense: sólo si data/sitio.json trae el ID de editor (variable ADSENSE_CLIENT del repo).
// El aviso de consentimiento lo pone la CMP de Google configurada en el panel de AdSense.
async function cargarAnuncios() {
  try {
    const r = await fetch("data/sitio.json", { cache: "no-cache" });
    if (!r.ok) return;
    const { adsense, goatcounter } = await r.json();
    cargarGoatCounter(goatcounter);
    // Si la portada ya trae la etiqueta en el HTML (la pone sitio.py), no cargarla dos veces.
    if (document.querySelector('script[src*="adsbygoogle.js"]')) return;
    if (!/^ca-pub-\d+$/.test(adsense || "")) return;
    const s = document.createElement("script");
    s.async = true; s.crossOrigin = "anonymous";
    s.src = `https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${adsense}`;
    document.head.appendChild(s);
  } catch (_) { /* sin anuncios */ }
}

(async function init() {
  cargarAnuncios();
  try {
    leerHash();
    await cargarIndice();
    montarUI();
    await render();
    vigilarMapa();
  } catch (e) {
    console.error(e);
    $("#resultados").innerHTML = `<p class="vacio">No se pudieron cargar los datos (${esc(e.message)}).</p>`;
  }
})();
