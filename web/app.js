/* Buscador privado de obras.
   Los datos (datos/vivas.bin y datos/ejecucion.bin) están cifrados con la clave de la web (openssl enc -aes-256-cbc
   -pbkdf2 -md sha256 -iter 200000, sobre JSON comprimido con gzip): se descifran aquí, en el navegador.
   Lo guardado (obras guardadas, notas, última visita) se queda en este dispositivo (localStorage). */
"use strict";

const ITERACIONES = 200000;
const POR_PAGINA = 50;
// fecha de hoy en la hora del dispositivo (con toISOString, de 0 a 2 h en España aún sería ayer)
const HOY = new Date(Date.now() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 10);
const AHORA = new Date().toISOString(); // hora exacta (UTC), para saber qué es nuevo desde la última visita

const FASES = {
  planificacion: { nombre: "Planificación", color: "var(--f-planificacion)", ayuda: "Idea o anuncio: aún sin proyecto" },
  proyecto: { nombre: "Proyecto", color: "var(--f-proyecto)", ayuda: "Redactándose o en trámite de autorización" },
  licitacion: { nombre: "Licitación", color: "var(--f-licitacion)", ayuda: "Buscan empresa: se pueden presentar ofertas" },
  inicio: { nombre: "A punto de empezar", color: "var(--f-inicio)", ayuda: "Adjudicada o autorizada hace poco" },
  ejecucion: { nombre: "En ejecución", color: "var(--f-ejecucion)", ayuda: "En obras (estimado con su plazo)" },
};
const FASES_INICIALES = ["planificacion", "proyecto", "licitacion", "inicio"];
const TIPOS = {
  obra: "Obras públicas", menor: "Contratos menores", proyecto: "Proyectos y direcciones de obra",
  autorizacion: "Privadas en trámite", licencia: "Licencias (Madrid)", noticia: "Noticias de prensa",
};
const TIPO_CORTO = {
  obra: "Obra pública", menor: "Contrato menor", proyecto: "Proyecto / dirección de obra",
  autorizacion: "Privada en trámite", licencia: "Licencia", noticia: "Noticia",
};
const TIPO_LARGO = {
  obra: "Licitación pública de obra", menor: "Contrato menor de obra pública (menos de 40.000 €)",
  proyecto: "Redacción de proyecto o dirección de obra: anuncia una obra futura",
  autorizacion: "Proyecto privado en trámite oficial (boletines y registros oficiales)",
  licencia: "Licencia de obra privada concedida (Ayuntamiento de Madrid)",
  noticia: "Noticia de prensa: es una pista, hay que confirmarla",
};
const ESTADOS = {
  PRE: "Anuncio previo", PUB: "En plazo de ofertas", EV: "Pendiente de adjudicar", ADJ: "Adjudicada", RES: "Resuelta",
  CONCEDIDA: "Licencia concedida", AUTORIZADA: "Autorizada", INFO_PUBLICA: "En información pública",
  IMPACTO_AMBIENTAL: "Evaluación ambiental", EN_TRAMITE: "En tramitación", NOTICIA: "Noticia",
};
// fases que solo se ven en las guardadas (esas obras ya no están en la lista)
const FASES_FIN = {
  terminada: { nombre: "Terminada", color: "var(--tinta-3)", ayuda: "Estimado con su plazo de obra" },
  anulada: { nombre: "Anulada", color: "#b3261e", ayuda: "Anulada, retirada o no autorizada" },
};
const faseDe = (o) => FASES[o.fase] || FASES_FIN[o.fase];
const ESTADOS_GUARDADA = ["Oportunidad", "Contactado", "Presupuesto enviado", "Ganada", "Descartada"];
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

// iconos de trazo (24×24)
const ICONO = {
  lugar: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6.1-7-11.5A7 7 0 0 1 19 9.5C19 14.9 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  edificio: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 21V5l8-2v18M12 21h8V9l-8-2M8 8v.01M8 12v.01M8 16v.01M16 12v.01M16 16v.01"/></svg>',
  copa: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4h8v5a4 4 0 0 1-8 0V4zM8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13v4M8 21h8M10 17h4"/></svg>',
  reloj: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  tel: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/></svg>',
  correo: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 6.5 8.5 6.5 8.5-6.5"/></svg>',
  buscar: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  libro: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4zM5 17a3 3 0 0 1 3-3h11"/></svg>',
  lista: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/></svg>',
  fuera: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  marca: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4z"/></svg>',
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const norm = (s) => String(s ?? "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9ñ]+/g, " ").trim();
const euros = (x) => (x == null ? "" : new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 }).format(x) + " €");
// 1.250.000 -> "1,25 M €"; para leer de un vistazo
const eurosCorto = (x) => {
  if (x == null) return "";
  if (x >= 1e6) return (x / 1e6).toLocaleString("es-ES", { maximumFractionDigits: x >= 1e8 ? 0 : x >= 1e7 ? 1 : 2 }) + " M €";
  return euros(x);
};
const fecha = (f) => (f ? f.slice(0, 10).split("-").reverse().join("/") : "");
const fechaLarga = (f) => { if (!f) return ""; const [a, m, d] = f.slice(0, 10).split("-"); return `${Number(d)} ${MESES[Number(m) - 1]} ${a}`; };
const diasEntre = (a, b) => Math.round((Date.parse(b.slice(0, 10)) - Date.parse(a.slice(0, 10))) / 864e5);
const cuando = (f) => {
  if (!f) return "";
  const d = diasEntre(f, HOY);
  if (d <= 0) return "hoy";
  if (d === 1) return "ayer";
  if (d < 7) return `hace ${d} días`;
  return fechaLarga(f);
};
const plazoTexto = (p) => (p ? fecha(p) + (p.length > 10 ? " a las " + p.slice(11, 16) : "") : "");
const enlaceSeguro = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
// "Zaragoza, Zaragoza" -> "Zaragoza"
const sitio = (o) => [o.municipio, o.provincia !== o.municipio ? o.provincia : null].filter(Boolean).join(", ");
const esPersona = (n) => /^(un autónomo|un particular)$/.test(n || "");
const plazoAbierto = (o) => o.estado === "PUB" && o.plazo && o.plazo.slice(0, 10) >= HOY;

// ---------------------------------------------------------------- estado
const datos = { obras: [], porId: new Map(), generado: null, ejecucionCargada: false, lugares: new Map(), sinonimos: {}, temas: {} };
const filtro = {
  q: "", lugar: null, radio: 0, fases: new Set(FASES_INICIALES), tipos: new Set(Object.keys(TIPOS)),
  temas: new Set(), via: false, // sin temas marcados = todos; via = calles, asfalto y redes (escondidas salvo que se pidan)
  impMin: null, impMax: null, sinImporte: true, dias: 0, abiertas: false, nuevas: false, empresa: null, orden: "fecha",
};
let resultado = [];
let cuentas = {};
let mostradas = POR_PAGINA;
let vista = "lista";
let clave = null;
const guardadas = JSON.parse(localStorage.getItem("obras.guardadas") || "{}");
const visitaAnterior = localStorage.getItem("obras.visita") || null;

// ---------------------------------------------------------------- descifrado
async function descifrar(buffer, pass) {
  const b = new Uint8Array(buffer);
  if (new TextDecoder().decode(b.slice(0, 8)) !== "Salted__") throw new Error("formato");
  const sal = b.slice(8, 16);
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(pass), "PBKDF2", false, ["deriveBits"]);
  const bits = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", salt: sal, iterations: ITERACIONES, hash: "SHA-256" }, base, 384));
  const llave = await crypto.subtle.importKey("raw", bits.slice(0, 32), "AES-CBC", false, ["decrypt"]);
  const plano = await crypto.subtle.decrypt({ name: "AES-CBC", iv: bits.slice(32, 48) }, llave, b.slice(16));
  const flujo = new Blob([plano]).stream().pipeThrough(new DecompressionStream("gzip"));
  return JSON.parse(await new Response(flujo).text());
}

async function bajar(parte, pass) {
  const r = await fetch(`datos/${parte}.bin`, { cache: "no-cache" });
  if (!r.ok) throw new Error("descarga");
  return descifrar(await r.arrayBuffer(), pass);
}

async function cargar(parte, pass) {
  const d = await bajar(parte, pass);
  const i = Object.fromEntries(d.campos.map((c, n) => [c, n]));
  for (const f of d.obras) {
    const o = {};
    for (const c of d.campos) o[c] = f[i[c]];
    o.texto = " " + norm([o.titulo, o.organo, o.municipio, o.provincia, o.adjudicataria, o.promotor, o.adjudicataria_nif].join(" ")) + " ";
    o.textoObra = " " + norm([o.titulo, o.organo].join(" ")) + " ";
    o.empresas = [o.adjudicataria, o.promotor].filter(Boolean);
    datos.obras.push(o);
    datos.porId.set(o.id, o);
    if (o.municipio && o.lat != null) datos.lugares.set(`${o.municipio} (${o.provincia})`, { tipo: "municipio", nombre: o.municipio, provincia: o.provincia, lat: o.lat, lon: o.lon });
    if (o.provincia) datos.lugares.set(`Provincia de ${o.provincia}`, { tipo: "provincia", nombre: o.provincia });
    if (o.comunidad) datos.lugares.set(`${o.comunidad} (comunidad)`, { tipo: "comunidad", nombre: o.comunidad });
  }
  datos.generado = d.generado;
  if (d.sinonimos) datos.sinonimos = d.sinonimos;
  if (d.temas) datos.temas = d.temas;
  // islas como lugar: "Isla de Lanzarote" = sus municipios
  for (const [isla, [provincia, municipios]] of Object.entries(d.islas || {}))
    datos.lugares.set(`Isla de ${isla}`, { tipo: "isla", nombre: `Isla de ${isla}`, provincia, municipios: new Set(municipios) });
}

$("#form-clave").addEventListener("submit", async (e) => {
  e.preventDefault();
  const pass = $("#clave").value;
  const estado = $("#cerrojo-estado");
  estado.className = "estado";
  estado.textContent = "Abriendo los datos…";
  $("#abrir").disabled = true;
  try {
    await cargar("vivas", pass);
    clave = pass;
    if ($("#recordar").checked) localStorage.setItem("obras.clave", pass);
    arrancar();
  } catch (err) {
    estado.className = "estado error";
    estado.textContent = err.message === "descarga"
      ? "No se han podido descargar los datos. Comprueba la conexión y vuelve a intentarlo."
      : "Clave incorrecta.";
    datos.obras = []; datos.porId.clear();
  } finally {
    $("#abrir").disabled = false;
  }
});

// ---------------------------------------------------------------- arranque
function arrancar() {
  $("#cerrojo").hidden = true;
  $("#app").hidden = false;
  localStorage.setItem("obras.visita", AHORA);
  const nuevas = visitaAnterior ? datos.obras.filter((o) => !esVia(o) && o.visto && o.visto > visitaAnterior).length : 0;
  $("#n-nuevas").textContent = visitaAnterior ? `(${nuevas.toLocaleString("es-ES")} desde el ${fecha(visitaAnterior)})` : "";
  const g = datos.generado ? new Date(datos.generado) : null;
  $("#actualizado").textContent = g && !isNaN(g)
    ? `Datos actualizados el ${g.toLocaleString("es-ES", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" })}`
    : "";
  pintarTipos();
  pintarTemas();
  pintarContadorGuardadas();
  aplicar();
  revisarGuardadas();
}

const esVia = (o) => o.temas?.[0] === "via";
function pintarTemas() {
  const n = {};
  for (const o of datos.obras) for (const t of o.temas || []) n[t] = (n[t] || 0) + 1;
  $("#temas").innerHTML = Object.entries(datos.temas).filter(([k]) => k !== "via").map(([k, nombre]) =>
    `<button type="button" data-tema="${k}" class="${filtro.temas.has(k) ? "activa" : ""}" aria-pressed="${filtro.temas.has(k)}">` +
    `<span class="marca-check"></span>${esc(nombre)}<small>${(n[k] || 0).toLocaleString("es-ES")}</small></button>`).join("");
  $("#n-via").textContent = `(${(n.via || 0).toLocaleString("es-ES")})`;
}

function pintarTipos() {
  const n = {};
  for (const o of datos.obras) n[o.cat] = (n[o.cat] || 0) + 1;
  $("#tipos").innerHTML = Object.entries(TIPOS).map(([k, nombre]) =>
    `<button type="button" data-tipo="${k}" class="${filtro.tipos.has(k) ? "activa" : ""}" aria-pressed="${filtro.tipos.has(k)}">` +
    `<span class="marca-check"></span>${esc(nombre)}<small>${(n[k] || 0).toLocaleString("es-ES")}</small></button>`).join("");
}

function pintarFases() {
  $("#fases").innerHTML = Object.entries(FASES).map(([k, f]) => {
    const activa = filtro.fases.has(k);
    const numero = k === "ejecucion" && !datos.ejecucionCargada
      ? '<span class="fp-numero pedir">Pulsa para ver</span>'
      : `<span class="fp-numero">${(cuentas[k] || 0).toLocaleString("es-ES")}</span>`;
    return `<button type="button" class="fase-pestana${activa ? " activa" : ""}" data-fase="${k}" style="--c:${f.color}"
      aria-pressed="${activa}" title="${esc(f.ayuda)}"><span class="fp-nombre">${esc(f.nombre)}</span>${numero}</button>`;
  }).join("");
}

// ---------------------------------------------------------------- filtros
function distanciaKm(a, b, c, d) {
  const r = Math.PI / 180, x = Math.sin(((c - a) * r) / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin(((d - b) * r) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(x));
}

// todo menos la fase (las pestañas de fase cuentan sobre esto)
function pasa(o) {
  if (!filtro.tipos.has(o.cat)) return false;
  if (!esVia(o) && filtro.temas.size && !o.temas?.some((t) => filtro.temas.has(t))) return false;
  const l = filtro.lugar;
  o._km = null;
  if (l) {
    if (l.tipo === "provincia" && o.provincia !== l.nombre) return false;
    if (l.tipo === "comunidad" && o.comunidad !== l.nombre) return false;
    if (l.tipo === "isla" && !(o.provincia === l.provincia && l.municipios.has(o.municipio))) return false;
    if (l.tipo === "municipio") {
      if (filtro.radio > 0) {
        if (o.lat == null) return false;
        o._km = distanciaKm(l.lat, l.lon, o.lat, o.lon);
        if (o._km > filtro.radio) return false;
      } else if (o.municipio !== l.nombre || o.provincia !== l.provincia) return false;
    }
  }
  const imp = o.importe ?? o.importe_adj;
  if (imp == null) { if ((filtro.impMin || filtro.impMax) && !filtro.sinImporte) return false; }
  else {
    if (filtro.impMin && imp < filtro.impMin) return false;
    if (filtro.impMax && imp > filtro.impMax) return false;
  }
  if (filtro.dias) {
    const desde = new Date(Date.parse(HOY) - filtro.dias * 864e5).toISOString().slice(0, 10);
    if ((o.fecha || o.fecha_adj || "") < desde) return false;
  }
  if (filtro.abiertas && !(o.estado === "PUB" && (!o.plazo || o.plazo.slice(0, 10) >= HOY))) return false;
  if (filtro.nuevas && !(visitaAnterior && o.visto && o.visto > visitaAnterior)) return false;
  if (filtro.empresa && !o.empresas.some((e) => norm(e) === filtro.empresa.clave) &&
      !(filtro.empresa.nif && (o.adjudicataria_nif || "").includes(filtro.empresa.nif))) return false;
  if (filtro.q) for (const { p, formas } of filtro.q) {
    if (formas ? !formas.some((v) => o.textoObra.includes(" " + v)) : !o.texto.includes(" " + p)) return false;
  }
  // calles, asfalto y redes: solo si se piden (de una empresa se ven todas sus obras)
  if (esVia(o) && !filtro.via && !filtro.empresa) { if (filtro.fases.has(o.fase)) viasOcultas++; return false; }
  return true;
}

let viasOcultas = 0;
function aplicar() {
  viasOcultas = 0;
  const base = datos.obras.filter(pasa);
  cuentas = {};
  for (const o of base) cuentas[o.fase] = (cuentas[o.fase] || 0) + 1;
  resultado = base.filter((o) => filtro.fases.has(o.fase));
  const o = filtro.orden;
  const f = (x) => x.fecha || x.fecha_adj || "";
  if (o === "importe") resultado.sort((a, b) => (b.importe ?? b.importe_adj ?? -1) - (a.importe ?? a.importe_adj ?? -1));
  else if (o === "plazo") resultado.sort((a, b) => ((a.plazo && a.plazo >= HOY) ? a.plazo : "9").localeCompare((b.plazo && b.plazo >= HOY) ? b.plazo : "9"));
  else if (o === "cerca" && filtro.lugar?.tipo === "municipio") {
    for (const x of resultado) if (x._km == null && x.lat != null) x._km = distanciaKm(filtro.lugar.lat, filtro.lugar.lon, x.lat, x.lon);
    resultado.sort((a, b) => (a._km ?? 1e9) - (b._km ?? 1e9));
  } else if (filtro.q) {
    // al buscar palabras, lo oficial primero: las noticias de prensa son pistas
    resultado.sort((a, b) => (a.cat === "noticia") - (b.cat === "noticia") || f(b).localeCompare(f(a)));
  } else resultado.sort((a, b) => f(b).localeCompare(f(a)));
  mostradas = POR_PAGINA;
  pintarFases();
  pintarResumen();
  pintarValores();
  if (vista === "lista") pintarLista();
  if (vista === "mapa") pintarMapa();
}

// lo elegido en cada filtro, escrito en su botón
function pintarValores() {
  const l = filtro.lugar;
  const zona = l ? (l.tipo === "municipio" && filtro.radio ? `${l.nombre} +${filtro.radio} km` : l.tipo === "provincia" ? `Provincia de ${l.nombre}` : l.nombre) : "Toda España";
  const nt = filtro.tipos.size, total = Object.keys(TIPOS).length;
  const tipo = nt === total ? "Todos" : nt === 1 ? TIPOS[[...filtro.tipos][0]] : `${nt} de ${total}`;
  const importe = filtro.impMin && filtro.impMax ? `${eurosCorto(filtro.impMin)} – ${eurosCorto(filtro.impMax)}`
    : filtro.impMin ? `Desde ${eurosCorto(filtro.impMin)}` : filtro.impMax ? `Hasta ${eurosCorto(filtro.impMax)}` : "Cualquiera";
  const fechas = { 0: "Cuando sea", 7: "Última semana", 30: "Último mes", 90: "3 meses" };
  let cuandoTxt = fechas[filtro.dias];
  if (filtro.abiertas) cuandoTxt = filtro.dias ? cuandoTxt + " · en plazo" : "Plazo abierto";
  if (filtro.nuevas) cuandoTxt = "Nuevas para mí";
  const ns = filtro.temas.size;
  let tema = !ns ? "Todos" : ns === 1 ? datos.temas[[...filtro.temas][0]] : `${ns} temas`;
  if (filtro.via) tema += " + calles";
  const valores = { zona: [zona, !!l], tema: [tema, !!(ns || filtro.via)], tipo: [tipo, nt !== total], importe: [importe, !!(filtro.impMin || filtro.impMax)],
                    fecha: [cuandoTxt, !!(filtro.dias || filtro.abiertas || filtro.nuevas)] };
  let n = 0;
  for (const [g, [texto, activo]] of Object.entries(valores)) {
    $(`#v-${g}`).textContent = texto;
    $(`.grupo[data-grupo="${g}"]`).classList.toggle("con-valor", activo);
    n += activo ? 1 : 0;
  }
  $("#n-filtros").hidden = !n;
  $("#n-filtros").textContent = n;
  $("#borrar-filtros").hidden = !n && !filtro.empresa;
  $("#aplicar-filtros").textContent = `Ver ${resultado.length.toLocaleString("es-ES")} ${resultado.length === 1 ? "obra" : "obras"}`;
  for (const b of $$("#importes-rapidos button"))
    b.classList.toggle("activa", (Number(b.dataset.min) || null) === filtro.impMin && (Number(b.dataset.max) || null) === filtro.impMax);
}

function pintarResumen() {
  const total = resultado.reduce((s, o) => s + (o.importe ?? o.importe_adj ?? 0), 0);
  let t = `<span class="total">${resultado.length.toLocaleString("es-ES")} ${resultado.length === 1 ? "obra" : "obras"}</span>`;
  if (total) t += ` · <b>${eurosCorto(total)}</b> <span class="largo">de presupuesto conocido</span>`;
  // si se busca algo concreto ("asfalto") que está escondido, se dice
  if (filtro.q && viasOcultas) t += ` · ${viasOcultas.toLocaleString("es-ES")} de calles y redes sin mostrar <button type="button" class="enlace" id="mostrar-via">Mostrar</button>`;
  $("#resumen").innerHTML = t;
  if ($("#mostrar-via")) $("#mostrar-via").onclick = () => { filtro.via = true; $("#ver-via").checked = true; aplicar(); };
  const fe = $("#filtro-empresa");
  if (filtro.empresa) {
    fe.hidden = false;
    fe.innerHTML = `Mostrando las obras de <b>${esc(filtro.empresa.nombre)}</b> <button type="button" class="enlace" id="quitar-empresa">Ver todas</button>`;
    $("#quitar-empresa").onclick = () => { filtro.empresa = null; aplicar(); };
  } else fe.hidden = true;
}

// ---------------------------------------------------------------- lista
function quien(o) {
  if (o.cat === "noticia") return o.organo ? [ICONO.edificio, o.organo] : null;
  if (o.adjudicataria && o.cat !== "autorizacion" && o.cat !== "licencia")
    return [ICONO.copa, (esPersona(o.adjudicataria) ? "Ganada por un autónomo" : "Ganada por " + o.adjudicataria)];
  if (o.promotor && !esPersona(o.promotor)) return [ICONO.edificio, o.promotor];
  if (o.organo) return [ICONO.edificio, o.organo];
  return null;
}

function tarjeta(o, nueva, g) {
  const f = faseDe(o);
  const imp = o.importe ?? o.importe_adj;
  const lugar = sitio(o) || "Lugar sin indicar";
  const q = quien(o);
  let plazo = "";
  if (plazoAbierto(o)) {
    const d = diasEntre(HOY, o.plazo);
    const resta = d <= 0 ? "cierra hoy" : d === 1 ? "cierra mañana" : `quedan ${d} días`;
    plazo = `<span class="plazo${d <= 3 ? " urgente" : ""}">${ICONO.reloj}Ofertas hasta el ${fecha(o.plazo)} · ${resta}</span>`;
  }
  return `<li class="obra${g ? " guardada" : ""}" data-id="${esc(o.id)}" tabindex="0" role="button">
    <div class="obra-cabeza">
      ${f ? `<span class="fase" style="--c:${f.color}">${esc(f.nombre)}</span>` : ""}
      ${g ? `<span class="etiqueta-guardada">${esc(g.estado)}</span>` : ""}
      ${g?.sinVer ? '<span class="nueva">Ha avanzado</span>' : ""}
      <span>${esc(TIPO_CORTO[o.cat] || "")}</span>
      ${nueva ? '<span class="nueva">Nueva</span>' : ""}
      <span class="cuando">${cuando(o.fecha || o.fecha_adj)}</span>
    </div>
    <h3>${esc(o.titulo)}</h3>
    ${imp != null || ["obra", "menor", "proyecto"].includes(o.cat) ? `<div class="obra-importe${imp == null ? " sin" : ""}">
      <b>${imp != null ? eurosCorto(imp) : "Sin importe"}</b>
      ${imp != null ? `<small>${o.importe != null ? "presupuesto" : "adjudicada"}</small>` : ""}
    </div>` : ""}
    <div class="obra-meta">
      <span>${ICONO.lugar}${esc(lugar)}${o._km >= 1 && filtro.radio ? ` · a ${Math.round(o._km)} km` : ""}</span>
      ${q ? `<span class="quien">${q[0]} ${esc(q[1])}</span>` : ""}
    </div>
    ${plazo}
    ${g?.avances?.length ? `<p class="avance">${fecha(g.avances[0].fecha)}: ${esc(g.avances[0].texto)}</p>` : ""}
    ${g && g.nota ? `<p class="nota-guardada">${esc(g.nota.slice(0, 160))}</p>` : ""}
  </li>`;
}

function pintarLista() {
  const ol = $("#lista");
  const trozo = resultado.slice(0, mostradas);
  ol.innerHTML = trozo.length ? trozo.map((o) => tarjeta(o, visitaAnterior && o.visto > visitaAnterior, guardadas[o.id])).join("")
    : `<li class="vacio"><b>No hay obras con estos filtros.</b><span>Prueba a ampliar la zona, quitar palabras o marcar más fases.</span></li>`;
  $("#mas").hidden = resultado.length <= mostradas;
  $("#mas").textContent = `Ver ${Math.min(POR_PAGINA * 2, resultado.length - mostradas).toLocaleString("es-ES")} más (quedan ${(resultado.length - mostradas).toLocaleString("es-ES")})`;
}
$("#mas").addEventListener("click", () => { mostradas += POR_PAGINA * 2; pintarLista(); });

function alPulsarObra(e) {
  const li = e.target.closest("li.obra");
  if (li && (e.type === "click" || e.key === "Enter" || e.key === " ")) { e.preventDefault(); abrirFicha(li.dataset.id); }
}
for (const id of ["#lista", "#guardadas"]) {
  $(id).addEventListener("click", alPulsarObra);
  $(id).addEventListener("keydown", alPulsarObra);
}

// ---------------------------------------------------------------- mapa
let mapa = null, grupo = null, mapaPintado = null;
const MOVIL = matchMedia("(max-width: 860px)");
// "Ver ficha" de las ventanitas del mapa (sin onclick en el HTML: el id va como dato, no como código)
$("#mapa").addEventListener("click", (e) => { const b = e.target.closest("[data-abrir]"); if (b) abrirFicha(b.dataset.abrir); });
function pintarMapa() {
  if (!mapa) {
    mapa = L.map("mapa", { preferCanvas: true }).setView([40.2, -3.7], 6);
    // OpenStreetMap bloquea (403 "Access blocked") las teselas pedidas sin "Referer": la página entera va con
    // no-referrer (los enlaces de fuera no reciben nada), pero las teselas mandan solo el dominio de la web.
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, referrerPolicy: "strict-origin",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).on("tileerror", ({ tile }) => { // un trozo que no llega (mala cobertura): se pide otra vez, como mucho dos
      const n = Number(tile.dataset.intentos || 0);
      if (n < 2) { tile.dataset.intentos = n + 1; setTimeout(() => { const u = tile.src; tile.src = ""; tile.src = u; }, 1500 * (n + 1)); }
    }).addTo(mapa);
    grupo = L.markerClusterGroup({
      chunkedLoading: true, showCoverageOnHover: false, maxClusterRadius: 50,
      iconCreateFunction: (c) => { // el círculo crece con las cifras ("18.964" no cabe en uno pequeño)
        const n = c.getChildCount().toLocaleString("es-ES", { useGrouping: "always" }), t = 40 + Math.max(0, n.length - 3) * 6;
        return L.divIcon({ className: "marker-cluster", html: `<div>${n}</div>`, iconSize: [t, t] });
      },
    });
    mapa.addLayer(grupo);
  }
  mapa.invalidateSize();
  setTimeout(() => mapa.invalidateSize(), 300); // y otra vez con la página ya colocada
  if (mapaPintado === resultado) return; // al volver de la lista, el mapa sigue donde estaba
  mapaPintado = resultado;
  grupo.clearLayers();
  // varias obras en el mismo municipio: se separan un poco para que se puedan pulsar
  const repetidos = new Map();
  const marcas = [];
  for (const o of resultado) {
    if (o.lat == null) continue;
    const k = o.lat + "," + o.lon, n = repetidos.get(k) || 0;
    repetidos.set(k, n + 1);
    const ang = n * 2.4, r = n ? 0.0025 * Math.sqrt(n) : 0;
    const icono = L.divIcon({ className: "", html: `<div class="punto-toque"><div class="punto" style="--c:${FASES[o.fase]?.color || "var(--acento)"}"></div></div>`, iconSize: MOVIL.matches ? [34, 34] : [16, 16] });
    const m = L.marker([o.lat + r * Math.cos(ang), o.lon + r * Math.sin(ang)], { icon: icono, title: o.titulo });
    m.bindPopup(() => {
      const imp = o.importe ?? o.importe_adj;
      return `<b>${esc(o.titulo.length > 120 ? o.titulo.slice(0, 117) + "…" : o.titulo)}</b><br><span class="suave">${esc(sitio(o))}${imp != null ? " · " + eurosCorto(imp) : ""}</span><br>` +
        `<button type="button" class="boton" data-abrir="${esc(o.id)}">Ver ficha</button>`;
    }, { maxWidth: Math.min(300, mapa.getSize().x - 90), autoPanPadding: [12, 12] });
    marcas.push(m);
  }
  grupo.addLayers(marcas);
  if (filtro.lugar?.tipo === "municipio") mapa.setView([filtro.lugar.lat, filtro.lugar.lon], filtro.radio > 50 ? 8 : filtro.radio > 10 ? 9 : 11);
  else if (marcas.length) {
    const b = L.latLngBounds(marcas.map((m) => m.getLatLng()));
    // en el móvil, con Canarias y la península a la vez solo se vería mar y África: se encuadra la península
    if (MOVIL.matches && b.getWest() < -12 && b.getEast() > -10) mapa.fitBounds([[36, -9.3], [43.8, 4.3]]);
    else mapa.fitBounds(b, { maxZoom: 11, padding: [20, 20] });
  }
}

// ---------------------------------------------------------------- ficha
function buscarEnGoogle(nombre, extra) {
  return "https://www.google.com/search?q=" + encodeURIComponent(`"${nombre.replace(/\s*\(.*?\)/g, "")}" ${extra}`);
}

function hecho(titulo, valor, destacado) {
  return valor ? `<div class="hecho${destacado ? " destacado" : ""}"><dt>${titulo}</dt><dd>${valor}</dd></div>` : "";
}

function abrirFicha(id) {
  const o = datos.porId.get(id) || guardadas[id]?.copia;
  if (!o) return;
  if (guardadas[id]?.sinVer) { delete guardadas[id].sinVer; guardar(); }
  const f = faseDe(o);
  const g = guardadas[id];
  const tel = o.telefono ? String(o.telefono).replace(/[^\d+]/g, "") : "";

  let hechos = "";
  if (o.importe != null) hechos += hecho("Presupuesto (sin IVA)", euros(o.importe));
  if (o.importe_adj != null) hechos += hecho("Adjudicada por (sin IVA)", euros(o.importe_adj));
  if (o.importe == null && o.importe_adj == null) hechos += hecho("Importe", '<span class="suave">No publicado</span>');
  if (o.estado === "PUB" && o.plazo) hechos += hecho(o.plazo.slice(0, 10) >= HOY ? "Fin del plazo de ofertas" : "Plazo de ofertas (cerrado)", plazoTexto(o.plazo), o.plazo.slice(0, 10) >= HOY);
  hechos += hecho("Lugar", esc(sitio(o) || "Sin indicar"));
  if (o.detalle) hechos += hecho(o.cat === "autorizacion" ? "Potencia" : "Plazo de obra", esc(o.detalle));
  hechos += hecho("Situación", esc(ESTADOS[o.estado] || o.estado || "—"));
  if (o.fecha) hechos += hecho("Publicada", fechaLarga(o.fecha));
  if (o.fecha_adj) hechos += hecho("Adjudicada el", fechaLarga(o.fecha_adj));

  let h = `<header class="ficha-cabeza">
      <p class="tipo">${esc(TIPO_LARGO[o.cat] || "")}</p>
      <h2>${esc(o.titulo)}</h2>
      ${f ? `<div class="fase-linea"><span class="fase" style="--c:${f.color}">${esc(f.nombre)}</span>${esc(f.ayuda)}</div>` : ""}
    </header>
    <div class="ficha-cuerpo">
      <dl class="hechos">${hechos}</dl>`;

  if (o.organo) {
    const titulo = o.cat === "noticia" ? "Medio" : o.cat === "autorizacion" || o.cat === "licencia" ? "Organismo que lo tramita" : "Quién contrata";
    h += `<section class="seccion"><h3>${titulo}</h3>
      <div class="entidad"><div class="entidad-nombre">${esc(o.organo)}</div>
      ${tel || o.email ? `<div class="botones">
        ${tel ? `<a class="boton" href="tel:${esc(tel)}">${ICONO.tel}Llamar · ${esc(o.telefono)}</a>` : ""}
        ${o.email ? `<a class="boton" href="mailto:${esc(o.email)}">${ICONO.correo}${esc(o.email)}</a>` : ""}
      </div>` : ""}</div></section>`;
  }
  for (const [rol, nombre, nif, sede] of [["Empresa adjudicataria", o.adjudicataria, o.adjudicataria_nif, o.adjudicataria_sede],
                                         ["Promotor", o.promotor, null, null]]) {
    if (!nombre) continue;
    if (esPersona(nombre)) { // personas: ni nombre ni enlaces para buscarlas
      h += `<section class="seccion"><h3>${rol}</h3><div class="entidad"><div class="entidad-nombre">${nombre === "un autónomo" ? "Un autónomo" : "Un particular"}</div>
        <div class="entidad-datos">Por privacidad no se muestra su nombre.</div></div></section>`;
      continue;
    }
    const una = !nombre.includes(";");
    const datosEmp = [nif && una ? `NIF ${esc(nif)}` : "", sede && una ? `Sede en ${esc(sede)}` : ""].filter(Boolean).join(" · ");
    h += `<section class="seccion"><h3>${rol}</h3><div class="entidad">
      <div><div class="entidad-nombre">${esc(nombre)}</div>${datosEmp ? `<div class="entidad-datos">${datosEmp}</div>` : ""}</div>
      <div class="botones">
        <a class="boton" href="${esc(buscarEnGoogle(nombre, "contacto"))}" target="_blank" rel="noopener noreferrer">${ICONO.buscar}Web y contacto</a>
        <a class="boton" href="${esc(buscarEnGoogle(nombre, "BORME site:boe.es"))}" target="_blank" rel="noopener noreferrer">${ICONO.libro}Registro Mercantil</a>
        <a class="boton" href="#" data-empresa="${esc(nombre)}" data-nif="${esc(nif && una ? nif : "")}">${ICONO.lista}Sus obras</a>
      </div></div></section>`;
  }
  if (g?.avances?.length) {
    h += `<section class="seccion"><h3>Cómo ha avanzado desde que la guardaste</h3><ul class="avances">
      ${g.avances.map((a) => `<li><b>${fecha(a.fecha)}</b> ${esc(a.texto)}</li>`).join("")}</ul></section>`;
  }
  if (g) {
    h += `<section class="seccion"><h3>Tu seguimiento</h3><div class="guardar-panel">
      <div class="opciones" id="estado-guardada">${ESTADOS_GUARDADA.map((e) => `<button type="button" data-estado="${esc(e)}" class="${g.estado === e ? "activa" : ""}">${esc(e)}</button>`).join("")}</div>
      <textarea id="nota" placeholder="Notas: con quién hablaste, qué quedó pendiente… (solo en este dispositivo)">${esc(g.nota || "")}</textarea>
      <button type="button" class="enlace" id="quitar-guardada" style="justify-self:start">Quitar de guardadas</button>
    </div></section>`;
  }
  if (o.cat === "noticia") h += `<p class="aviso">Las noticias son pistas: confirma los datos antes de actuar.</p>`;
  const enlace = enlaceSeguro(o.enlace);
  h += `</div><div class="ficha-acciones">
      ${enlace ? `<a class="boton" href="${esc(enlace)}" target="_blank" rel="noopener noreferrer">${ICONO.fuera}${o.cat === "noticia" ? "Leer la noticia" : "Ficha oficial"}</a>` : ""}
      <button type="button" class="boton ${g ? "" : "boton-principal"}" id="boton-guardar">${ICONO.marca}${g ? "Guardada" : "Guardar"}</button>
    </div>`;

  const misma = $("#ficha").classList.contains("abierta") && $("#ficha").dataset.id === id; // al guardar o cambiar el estado no se sube
  const altura = $("#ficha").scrollTop;
  $("#ficha").dataset.id = id;
  $("#ficha-cuerpo").innerHTML = h;
  $("#ficha").scrollTop = misma ? altura : 0;
  $("#ficha").classList.add("abierta");
  $("#ficha").setAttribute("aria-hidden", "false");
  $("#velo").hidden = false;
  ponerCapa();
  $("#cerrar-ficha").focus({ preventScroll: true });

  $("#boton-guardar").onclick = () => {
    if (!guardadas[id]) {
      const copia = { ...o }; delete copia.texto; delete copia.textoObra; delete copia.empresas; delete copia._km;
      guardadas[id] = { estado: "Oportunidad", nota: "", fecha: HOY, copia };
      guardar(); abrirFicha(id);
    }
  };
  if (g) {
    $("#estado-guardada").onclick = (e) => { const b = e.target.closest("button"); if (b) { g.estado = b.dataset.estado; guardar(); abrirFicha(id); } };
    $("#nota").oninput = (e) => { g.nota = e.target.value; guardar(false); };
    $("#quitar-guardada").onclick = () => { delete guardadas[id]; guardar(); abrirFicha(id); };
  }
  for (const a of $$("#ficha-cuerpo [data-empresa]")) {
    a.onclick = (e) => {
      e.preventDefault();
      filtro.empresa = { nombre: a.dataset.empresa, clave: norm(a.dataset.empresa), nif: a.dataset.nif || null };
      filtro.fases = new Set(Object.keys(FASES));
      cargarEjecucion().then(() => { cerrarFicha(); verVista("lista"); aplicar(); });
    };
  }
}
window.abrirFicha = abrirFicha;

// Ficha y hoja de filtros van por encima de la página: el fondo no se mueve y el botón «atrás» del móvil las cierra
let capa = false;
history.scrollRestoration = "manual";
const hayCapa = () => $("#ficha").classList.contains("abierta") || $("#filtros").classList.contains("abierta");
function ponerCapa() {
  document.body.classList.add("con-capa");
  if (!capa) { capa = true; history.pushState({ capa: true }, ""); }
}
function quitarCapa() {
  if (hayCapa()) return;
  document.body.classList.remove("con-capa");
  if (capa) { capa = false; history.back(); }
}
window.addEventListener("popstate", () => { capa = false; cerrarFicha(); cerrarFiltros(); });

function cerrarFicha() {
  $("#ficha").classList.remove("abierta");
  $("#ficha").setAttribute("aria-hidden", "true");
  if (!$("#filtros").classList.contains("abierta")) $("#velo").hidden = true;
  quitarCapa();
}
$("#cerrar-ficha").addEventListener("click", cerrarFicha);
$("#velo").addEventListener("click", () => { cerrarFicha(); cerrarFiltros(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { cerrarFicha(); cerrarFiltros(); cerrarDesplegables(); } });

// ---------------------------------------------------------------- guardadas
function guardar(repintar = true) {
  localStorage.setItem("obras.guardadas", JSON.stringify(guardadas));
  if (!repintar) return;
  pintarContadorGuardadas();
  if (vista === "guardadas") pintarGuardadas();
  if (vista === "lista") pintarLista();
}
function pintarContadorGuardadas() {
  const n = Object.keys(guardadas).length;
  $("#n-guardadas").hidden = !n;
  const avanzadas = Object.values(guardadas).filter((g) => g.sinVer).length;
  $("#n-guardadas").textContent = avanzadas ? `${n} · ${avanzadas}↑` : n;
  $("#n-guardadas").title = avanzadas ? `${avanzadas} con avances sin ver` : "";
  $("#n-guardadas").classList.toggle("con-avances", !!avanzadas);
}

// Compara cada guardada con los datos de hoy y apunta lo que ha cambiado (fase, situación, ganadora, plazo)
function cambios(antes, ahora) {
  const c = [];
  if (ahora.fase !== antes.fase) c.push(`Pasa de «${faseDe(antes)?.nombre || "sin fase"}» a «${faseDe(ahora)?.nombre || "sin fase"}»`);
  else if (ahora.estado !== antes.estado) c.push(`Ahora: ${ESTADOS[ahora.estado] || ahora.estado}`);
  if (ahora.adjudicataria && ahora.adjudicataria !== antes.adjudicataria)
    c.push(esPersona(ahora.adjudicataria) ? "Ganada por un autónomo" : `Ganada por ${ahora.adjudicataria}` + (ahora.importe_adj != null ? ` (${eurosCorto(ahora.importe_adj)})` : ""));
  if (ahora.plazo && ahora.plazo !== antes.plazo && ahora.estado === "PUB") c.push(`Nuevo plazo de ofertas: ${plazoTexto(ahora.plazo)}`);
  return c.join(". ");
}
async function revisarGuardadas() {
  const ids = Object.keys(guardadas);
  if (!ids.length) return;
  const faltan = () => ids.filter((id) => !datos.porId.has(id));
  let resto = {};
  try {
    // las que ya no están entre las vivas: o están en ejecución o han terminado / se han anulado
    if (faltan().length) { await cargarEjecucion(); aplicar(); }
    if (faltan().length) resto = (await bajar("resto", clave)).obras;
  } catch { /* sin conexión: se queda la copia guardada y se mira otro día */ }
  let hay = false;
  for (const id of ids) {
    const g = guardadas[id], r = resto[id];
    if (!g) continue; // quitada mientras se descargaba
    const hoy = datos.porId.get(id) || (r && r[0] ? { ...g.copia, fase: r[0], estado: r[1], fecha_adj: r[2] ?? g.copia.fecha_adj } : null);
    if (!hoy) continue;
    const texto = cambios(g.copia, hoy);
    if (!texto) continue;
    (g.avances ||= []).unshift({ fecha: HOY, texto });
    g.sinVer = true;
    g.copia = { ...hoy };
    for (const c of ["texto", "textoObra", "empresas", "_km"]) delete g.copia[c];
    hay = true;
  }
  if (hay) guardar();
}
let estadoGuardadas = null;
function pintarGuardadas() {
  const todas = Object.entries(guardadas);
  $("#estados-guardadas").innerHTML = [null, ...ESTADOS_GUARDADA].map((e) => {
    const n = todas.filter(([, g]) => !e || g.estado === e).length;
    return `<button type="button" data-estado="${esc(e || "")}" class="${(estadoGuardadas || null) === e ? "activa" : ""}">${esc(e || "Todas")} · ${n}</button>`;
  }).join("");
  $("#estados-guardadas").hidden = !todas.length;
  const lista = todas.filter(([, g]) => !estadoGuardadas || g.estado === estadoGuardadas)
    .sort((a, b) => !!b[1].sinVer - !!a[1].sinVer || (b[1].fecha || "").localeCompare(a[1].fecha || ""));
  $("#guardadas").innerHTML = lista.map(([id, g]) => tarjeta(datos.porId.get(id) || g.copia, false, g)).join("");
  $("#sin-guardadas").hidden = todas.length > 0;
}
$("#estados-guardadas").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  estadoGuardadas = b.dataset.estado || null; pintarGuardadas();
});

// ---------------------------------------------------------------- controles
async function cargarEjecucion() {
  if (datos.ejecucionCargada) return;
  $("#resumen").textContent = "Descargando las obras en ejecución…";
  try { await cargar("ejecucion", clave); datos.ejecucionCargada = true; pintarTipos(); pintarTemas(); }
  catch { $("#resumen").textContent = "No se han podido descargar las obras en ejecución."; }
}

$("#fases").addEventListener("click", async (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const k = b.dataset.fase;
  if (filtro.fases.has(k) && filtro.fases.size > 1) filtro.fases.delete(k); else filtro.fases.add(k);
  if (filtro.fases.has("ejecucion")) await cargarEjecucion();
  aplicar();
});
$("#tipos").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const k = b.dataset.tipo;
  if (filtro.tipos.has(k) && filtro.tipos.size > 1) filtro.tipos.delete(k); else filtro.tipos.add(k);
  pintarTipos(); aplicar();
});
$("#temas").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const k = b.dataset.tema;
  if (!filtro.temas.delete(k)) filtro.temas.add(k);
  pintarTemas(); aplicar();
});
$("#ver-via").addEventListener("change", (e) => { filtro.via = e.target.checked; aplicar(); });
function elegirUno(sel, attr, cb) {
  $(sel).addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    for (const x of $$(sel + " button")) x.classList.toggle("activa", x === b);
    cb(Number(b.dataset[attr])); aplicar();
  });
}
elegirUno("#radios", "radio", (v) => { filtro.radio = v; });
elegirUno("#fechas", "dias", (v) => { filtro.dias = v; });

$("#importes-rapidos").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const min = Number(b.dataset.min) || null, max = Number(b.dataset.max) || null;
  const igual = filtro.impMin === min && filtro.impMax === max;
  filtro.impMin = igual ? null : min; filtro.impMax = igual ? null : max;
  $("#imp-min").value = filtro.impMin ? euros(filtro.impMin) : "";
  $("#imp-max").value = filtro.impMax ? euros(filtro.impMax) : "";
  aplicar();
});

let pausa = null;
$("#q").addEventListener("input", (e) => {
  clearTimeout(pausa);
  pausa = setTimeout(() => {
    // cada palabra: su raíz y, si es un tipo de obra con sinónimos (hotel, nave, colegio...), sus otras formas
    // ("nau", "allotjament"); esas solo se buscan en título y organismo (ni en el pueblo Naves), no en el nombre de las empresas
    filtro.q = norm(e.target.value).split(" ").filter((p) => p.length > 1).map((w) => {
      const p = w.replace(/(es|s)$/, "").length > 2 ? w.replace(/(es|s)$/, "") : w;
      const clave = [w, w.replace(/s$/, ""), w.replace(/es$/, "")].find((k) => datos.sinonimos[k]);
      return { p, formas: clave ? [p, ...datos.sinonimos[clave]] : null };
    });
    if (!filtro.q.length) filtro.q = "";
    aplicar();
    if (vista === "guardadas") verVista("lista"); // se busca en todas las obras
    window.scrollTo({ top: 0 });
  }, 180);
});
$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.blur(); }); // esconde el teclado
// sugerencias de lugar propias: las del navegador (datalist) apenas funcionan en algunos móviles
let nombresLugar = null;
function sugerir(v) {
  const n = norm(v), caja = $("#sugerencias");
  $("#lugar-error").hidden = true;
  if (nombresLugar?.total !== datos.lugares.size)
    nombresLugar = { total: datos.lugares.size, lista: [...datos.lugares.keys()].sort((a, b) => a.localeCompare(b, "es")).map((k) => [k, " " + norm(k)]) };
  const empiezan = [], contienen = [];
  if (n) for (const [k, t] of nombresLugar.lista) {
    if (t.startsWith(" " + n)) empiezan.push(k); else if (t.includes(" " + n)) contienen.push(k);
  }
  const exacto = (k) => (norm(k.replace(/\(.*/, "").replace(/^(Provincia|Isla) de /, "")) === n ? 0 : 1);
  const zona = (k) => (/^(Provincia|Isla) de |\(comunidad\)$/.test(k) && !/ de .* \(/.test(k.replace(/\(comunidad\)$/, "")) ? 0 : 1);
  contienen.sort((a, b) => zona(a) - zona(b)); // "zara": la provincia antes que los pueblos de Zaragoza
  const lista = [...empiezan.slice(0, 5), ...contienen].sort((a, b) => exacto(a) - exacto(b)).slice(0, 7);
  caja.innerHTML = lista.map((k) => `<button type="button" data-lugar="${esc(k)}">${esc(k)}</button>`).join("");
  caja.hidden = !lista.length;
}
$("#lugar").addEventListener("input", (e) => sugerir(e.target.value));
$("#lugar").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.blur(); });
$("#lugar").addEventListener("blur", () => { $("#sugerencias").hidden = true; });
$("#sugerencias").addEventListener("pointerdown", (e) => e.preventDefault()); // que el campo no pierda el foco antes de elegir
$("#sugerencias").addEventListener("mousedown", (e) => e.preventDefault());
$("#sugerencias").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  $("#lugar").value = b.dataset.lugar;
  $("#lugar").dispatchEvent(new Event("change"));
  $("#lugar").blur();
});
$("#lugar").addEventListener("change", (e) => {
  const v = e.target.value.trim();
  $("#sugerencias").hidden = true;
  filtro.lugar = datos.lugares.get(v) || null;
  if (!filtro.lugar && v) {
    // escrito a mano: se busca el primero que empiece igual
    const n = norm(v);
    const claves = [...datos.lugares.keys()];
    const k = claves.find((x) => norm(x.replace(/\(.*/, "")) === n) || claves.find((x) => norm(x).startsWith(n))
      || claves.find((x) => (" " + norm(x)).includes(" " + n));
    if (k) { filtro.lugar = datos.lugares.get(k); e.target.value = k; }
  }
  $("#lugar-error").hidden = !v || !!filtro.lugar;
  $("#lugar-error").textContent = `No encuentro «${v}» entre los lugares con obras: se muestra toda España.`;
  aplicar();
});
const numero = (s) => { const n = Number(String(s).replace(/[.\s€]/g, "").replace(",", ".")); return n > 0 ? n : null; };
$("#imp-min").addEventListener("change", (e) => { filtro.impMin = numero(e.target.value); aplicar(); });
$("#imp-max").addEventListener("change", (e) => { filtro.impMax = numero(e.target.value); aplicar(); });
$("#sin-importe").addEventListener("change", (e) => { filtro.sinImporte = e.target.checked; aplicar(); });
$("#abiertas").addEventListener("change", (e) => { filtro.abiertas = e.target.checked; aplicar(); });
$("#nuevas").addEventListener("change", (e) => { filtro.nuevas = e.target.checked; aplicar(); });
$("#orden").addEventListener("change", (e) => { filtro.orden = e.target.value; aplicar(); });

function borrarFiltros() {
  Object.assign(filtro, { lugar: null, radio: 0, tipos: new Set(Object.keys(TIPOS)), temas: new Set(), via: false, impMin: null, impMax: null,
    sinImporte: true, dias: 0, abiertas: false, nuevas: false, empresa: null });
  for (const s of ["#lugar", "#imp-min", "#imp-max"]) $(s).value = "";
  $("#lugar-error").hidden = true;
  $("#ver-via").checked = false; $("#sin-importe").checked = true; $("#abiertas").checked = false; $("#nuevas").checked = false;
  for (const s of ["#radios", "#fechas"]) $$(s + " button").forEach((b, i) => b.classList.toggle("activa", i === 0));
  pintarTipos(); pintarTemas(); aplicar();
}
$("#borrar-filtros").addEventListener("click", borrarFiltros);
$("#borrar-filtros-movil").addEventListener("click", borrarFiltros);

// desplegables de la barra de filtros (ordenador)
function cerrarDesplegables(excepto) {
  for (const g of $$(".grupo.abierto")) if (g !== excepto) {
    g.classList.remove("abierto");
    g.querySelector(".filtro-boton").setAttribute("aria-expanded", "false");
  }
}
for (const g of $$(".grupo")) {
  g.querySelector(".filtro-boton").addEventListener("click", () => {
    cerrarDesplegables(g);
    const abierto = g.classList.toggle("abierto");
    g.querySelector(".filtro-boton").setAttribute("aria-expanded", String(abierto));
    if (abierto && MOVIL.matches) g.scrollIntoView({ block: "nearest" }); // sin foco: saldría el teclado
    else if (abierto) g.querySelector("input:not([type=checkbox]), button:not(.filtro-boton)")?.focus({ preventScroll: true });
  });
}
// (composedPath: al marcar un tema se repinta la lista y el botón pulsado ya no está en la página)
document.addEventListener("click", (e) => { if (!e.composedPath().some((x) => x.classList?.contains("grupo"))) cerrarDesplegables(); });

const alturas = {};
function verVista(v) {
  alturas[vista] = window.scrollY;
  vista = v;
  for (const b of $$(".pestanas button")) b.classList.toggle("activa", b.dataset.vista === v);
  $("#vista-lista").hidden = v !== "lista";
  $("#vista-mapa").hidden = v !== "mapa";
  $("#vista-guardadas").hidden = v !== "guardadas";
  $(".resumen").hidden = v === "guardadas";
  $("#fases").hidden = v === "guardadas";
  $(".orden").hidden = v === "mapa";  // en el mapa el orden no cambia nada y en el móvil quita sitio
  if (v === "lista") pintarLista();
  if (v === "mapa") pintarMapa();
  if (v === "guardadas") pintarGuardadas();
  window.scrollTo(0, v === "lista" ? alturas.lista || 0 : 0);
}
$(".pestanas").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) verVista(b.dataset.vista); });

// hoja de filtros (móvil)
// la hoja de filtros va dentro de la cabecera (capa 900): mientras está abierta la cabecera sube por encima del velo
function cerrarFiltros() {
  $("#filtros").classList.remove("abierta"); document.body.classList.remove("con-filtros");
  if (!$("#ficha").classList.contains("abierta")) $("#velo").hidden = true;
  quitarCapa();
}
$("#ver-filtros").addEventListener("click", () => {
  $("#filtros").classList.add("abierta"); document.body.classList.add("con-filtros"); $("#velo").hidden = false; ponerCapa();
});
$("#cerrar-filtros").addEventListener("click", cerrarFiltros);
$("#aplicar-filtros").addEventListener("click", () => { cerrarFiltros(); window.scrollTo({ top: 0 }); });

$("#salir").addEventListener("click", () => {
  if (!confirm("¿Olvidar la clave en este dispositivo? Tus obras guardadas y notas se conservan.")) return;
  localStorage.removeItem("obras.clave");
  location.reload();
});

// Si la clave está recordada, se abre solo
(async () => {
  const recordada = localStorage.getItem("obras.clave");
  if (!recordada) return;
  $("#clave").value = recordada;
  $("#form-clave").requestSubmit();
})();
