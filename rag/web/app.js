const $ = (sel) => document.querySelector(sel);
const chat = $("#chat");
const forma = $("#forma");
const texto = $("#texto");
const enviar = $("#enviar");
const archivo = $("#archivo");
const botonFoto = $("#foto");
const estadoEl = $("#estado");
const punto = $("#punto");
const pie = $("#pie");
const nueva = $("#nueva");
const ayuda = $("#ayuda");
const ayudaBoton = $("#ayudaBoton");
const listaPreguntas = $("#listaPreguntas");
const listaCapacidades = $("#listaCapacidades");
const panePreguntas = $("#panePreguntas");
const paneCapacidades = $("#paneCapacidades");
const tabPreguntas = $("#tabPreguntas");
const tabCapacidades = $("#tabCapacidades");
const cerrarAyuda = $("#cerrarAyuda");
const velo = $("#velo");
const sugerencias = $("#sugerencias");
const lateral = $("#lateral");
const menu = $("#menu");
const fondoLateral = $("#fondoLateral");
const navChat = $("#navChat");

let sesion = localStorage.getItem("sesion");
if (!sesion) {
  sesion = crypto.randomUUID ? crypto.randomUUID() : String(Date.now());
  localStorage.setItem("sesion", sesion);
}

let listo = false;
let ocupado = false;
let ultimo = { listo: false, backend: {} };
let focoPrevio = null;

// ---------------------------------------------------------------------------
// Ideas y capacidades
// ---------------------------------------------------------------------------

const GRUPOS = [
  {
    titulo: "Inventario",
    preguntas: [
      "¿Cuánto cable calibre 12 hay en el norte?",
      "¿Hay cascos industriales en la bodega 2?",
      "¿Dónde está el pegamento PVC?",
      "¿Cuántas piezas de tornillo hexagonal 3/8 tenemos?",
    ],
  },
  {
    titulo: "Precios",
    preguntas: [
      "¿Cuánto cuestan 200 guantes de carnaza?",
      "Precio del casco industrial por mayoreo",
      "¿A cómo me sale el metro de cable calibre 10 si compro 500?",
    ],
  },
  {
    titulo: "Ventas",
    preguntas: [
      "¿Cómo nos fue este año contra el anterior?",
      "¿Qué tal nos fue en noviembre contra el año pasado?",
      "¿Vendimos más piezas que el año pasado?",
      "Compara las ventas de martillos entre 2025 y 2026",
    ],
  },
  {
    titulo: "Políticas y RH",
    preguntas: [
      "¿Quién autoriza una compra de 80 mil pesos?",
      "¿Cuántos días de vacaciones me tocan si llevo 4 años?",
      "¿Cuándo me pagan el aguinaldo?",
      "Me corté la mano con una sierra, ¿qué hago?",
    ],
  },
];

const CAPACIDADES = [
  ["Existencias", "Cuánto hay de un producto, por almacén, con tabla y gráfica."],
  ["Precios y mayoreo", "Precio de lista, tramo por volumen y total de la compra."],
  ["Ventas comparadas", "Año contra año, por mes, producto o margen."],
  ["Vacaciones", "Días que tocan según antigüedad, con la regla de la casa."],
  ["Políticas internas", "RH, dirección, contabilidad y servicio médico."],
  ["Seguimiento", "Preguntas cortas (y en el sur?, y 500?) retoman el tema anterior."],
  ["Búsqueda por foto", "Foto del producto y el índice visual propone candidatos.",
   "foto"],
];

const DESTACADAS = [
  GRUPOS[0].preguntas[0],
  GRUPOS[2].preguntas[0],
  GRUPOS[1].preguntas[0],
  GRUPOS[3].preguntas[0],
];

function preguntaIdea(que) {
  const b = el("button", "pregunta-idea", que);
  b.type = "button";
  b.addEventListener("click", () => {
    cerrar(true);
    pregunta(que);
  });
  return b;
}

function pintaSugerencias() {
  for (const que of DESTACADAS) {
    const b = el("button", "", que);
    b.type = "button";
    b.addEventListener("click", () => pregunta(que));
    sugerencias.append(b);
  }
}

function pintaAyuda() {
  for (const grupo of GRUPOS) {
    listaPreguntas.append(el("div", "grupo-titulo", grupo.titulo));
    for (const que of grupo.preguntas) listaPreguntas.append(preguntaIdea(que));
  }
  for (const [titulo, detalle, clave] of CAPACIDADES) {
    const item = el("li");
    if (clave) item.dataset.capacidad = clave;
    item.append(el("b", "", titulo), el("span", "", detalle));
    listaCapacidades.append(item);
  }
}

function cambiaTab(cual) {
  const preguntas = cual === "preguntas";
  panePreguntas.hidden = !preguntas;
  paneCapacidades.hidden = preguntas;
  tabPreguntas.classList.toggle("activa", preguntas);
  tabCapacidades.classList.toggle("activa", !preguntas);
  tabPreguntas.setAttribute("aria-selected", String(preguntas));
  tabCapacidades.setAttribute("aria-selected", String(!preguntas));
  (preguntas ? panePreguntas : paneCapacidades).scrollTop = 0;
}

function abrir() {
  focoPrevio = document.activeElement;
  velo.hidden = false;
  ayuda.hidden = false;
  ayudaBoton.setAttribute("aria-expanded", "true");
  ayuda.focus();
}

function cerrar(alComposer) {
  if (ayuda.hidden) return;
  velo.hidden = true;
  ayuda.hidden = true;
  ayudaBoton.setAttribute("aria-expanded", "false");
  if (alComposer && listo) texto.focus();
  else if (focoPrevio && document.contains(focoPrevio)) focoPrevio.focus();
  else if (listo) texto.focus();
}

// ---------------------------------------------------------------------------
// Arranque y estado
// ---------------------------------------------------------------------------

function pintaEstado(e) {
  ultimo = e;
  listo = !!e.listo && !e.error;
  punto.className = "punto" + (e.error ? " error" : e.listo ? " listo" : "");

  if (e.error) {
    estadoEl.textContent = "error";
    estadoEl.title = e.error;
    pie.textContent = "revisa la terminal del servidor";
  } else if (!e.listo) {
    estadoEl.textContent = e.paso + "… " + Math.round(e.segundos || 0) + " s";
    pie.textContent = "arrancando, " + e.paso;
  } else {
    const b = e.backend || {};
    const motor = (b.chat || {}).motor || "";
    const modelo = ((b.chat || {}).modelo || "").split("/").pop();
    estadoEl.textContent = e.sin_llm ? "sin modelo" : modelo || "listo";
    estadoEl.title = motor ? motor + ", " + modelo : "listo";
    pie.textContent = e.sin_llm ? "modo sin modelo, solo recuperación"
                               : "modelo local, sin conexión";
  }

  const visualLista = ((e.visual || {}).estado === "listo");
  botonFoto.disabled = !visualLista;
  botonFoto.title = visualLista ? "Buscar un producto por foto"
    : "El índice visual no está disponible en este equipo";
  const capFoto = listaCapacidades.querySelector('[data-capacidad="foto"]');
  if (capFoto) {
    const detalle = capFoto.querySelector("span");
    if (!detalle.dataset.texto) detalle.dataset.texto = detalle.textContent;
    detalle.textContent = visualLista ? detalle.dataset.texto
      : "No disponible en este equipo: el índice visual no cargó.";
    capFoto.classList.toggle("apagada", !visualLista);
  }

  texto.disabled = !listo;
  document.querySelectorAll(".pregunta-idea, .sugerencias button").forEach((b) => {
    b.disabled = !listo;
  });
  actualizaEnviar();
  if (listo && ayuda.hidden && document.activeElement === document.body) texto.focus();
}

function actualizaEnviar() {
  enviar.disabled = !listo || ocupado || !texto.value.trim();
}

async function mirar() {
  try {
    const r = await fetch("/api/estado");
    const e = await r.json();
    pintaEstado(e);
    if (!e.listo && !e.error) setTimeout(mirar, 1200);
  } catch (err) {
    estadoEl.textContent = "sin conexión";
    estadoEl.title = "";
    pie.textContent = "no encuentro el servidor";
    setTimeout(mirar, 2500);
  }
}

// ---------------------------------------------------------------------------
// Pintar una respuesta
// ---------------------------------------------------------------------------

function el(tag, clase, textoPlano) {
  const n = document.createElement(tag);
  if (clase) n.className = clase;
  if (textoPlano !== undefined) n.textContent = textoPlano;
  return n;
}

function imagen(ev, conTitulo = true) {
  const fig = el("figure");
  const img = el("img");
  img.src = "/api/archivo?ruta=" + encodeURIComponent(ev.archivo);
  img.alt = ev.alt || ev.titulo || "imagen";
  img.loading = "lazy";
  fig.append(img);
  if (conTitulo && ev.titulo) fig.append(el("figcaption", "", ev.titulo));
  return fig;
}

const NUMERICO = /^\s*[-−]?\s*\$?\s*[\d.,]+/;

// El backend manda {bold: ...} para resaltar cifras; aqui se vuelve <strong>.
const BOLD = /\{bold:\s*([^}]+)\}/g;

function conNegritas(textoPlano) {
  const texto = String(textoPlano ?? "");
  const frag = document.createDocumentFragment();
  let corte = 0;
  let m;
  BOLD.lastIndex = 0;
  while ((m = BOLD.exec(texto)) !== null) {
    if (m.index > corte) frag.append(document.createTextNode(texto.slice(corte, m.index)));
    frag.append(el("strong", "", m[1].trim()));
    corte = m.index + m[0].length;
  }
  if (corte < texto.length) frag.append(document.createTextNode(texto.slice(corte)));
  return frag;
}

function titulo(texto) {
  const t = String(texto ?? "");
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
}

function tabla(ev) {
  const t = el("table");
  const columnas = ev.columnas || [];
  const filas = ev.filas || [];
  const numerica = columnas.map((_, i) => filas.length > 0 && filas.every((fila) => {
    const celda = String(fila[i] ?? "").trim();
    return celda === "" || NUMERICO.test(celda);
  }));

  const cab = el("tr");
  columnas.forEach((columna, i) => {
    const th = el("th", numerica[i] ? "num" : "", titulo(columna));
    th.scope = "col";
    cab.append(th);
  });
  const thead = el("thead");
  thead.append(cab);
  const tbody = el("tbody");
  for (const fila of filas) {
    const tr = el("tr");
    fila.forEach((celda, i) => tr.append(el("td", numerica[i] ? "num" : "", celda)));
    tbody.append(tr);
  }
  t.append(thead, tbody);
  const caja = el("div", "tabla-caja");
  caja.append(t);
  return caja;
}

function candidatos(ev) {
  const caja = el("div", "candidatos");
  const lista = el("div", "lista");
  if (ev.duda) {
    caja.append(el("p", "aclaracion", "No estoy seguro. ¿Cuál de estos es?"));
  } else {
    caja.append(el("p", "", "Creo que es esta. Confirma o elige otra."));
  }
  for (const c of ev.candidatos || []) lista.append(tarjeta(c));
  caja.append(lista);
  caja.append(el("div", "fuente", "índice visual: " + (ev.encoder || "") +
    ", " + ((ev.ms || {}).total || 0) + " ms"));
  return caja;
}

function tarjeta(c) {
  const card = el("button", "cand");
  card.type = "button";
  const img = el("img");
  img.src = "/api/archivo?ruta=" + encodeURIComponent(c.archivo);
  img.alt = c.alt || c.nombre;
  img.loading = "lazy";
  const datos = el("div", "datos");
  datos.append(el("b", "", c.nombre));
  datos.append(el("span", "", (c.marca || "sin marca") + ", " + c.codigo));
  const score = el("span", "score", Math.round((c.score || 0) * 100) + "%");
  card.append(img, datos, score);
  card.addEventListener("click", () => {
    card.disabled = true;
    card.classList.add("elegida");
    pregunta("Existencia de " + c.nombre, {
      herramienta: "existencia",
      params: { producto: c.nombre },
    });
  });
  return card;
}

function respuesta(ev) {
  const tipo = ev.tipo;
  if (tipo === "texto" || tipo === "aclaracion") {
    const p = el("p", tipo === "aclaracion" ? "aclaracion" : "");
    p.append(conNegritas(ev.texto));
    return p;
  }
  if (tipo === "tabla") return tabla(ev);
  if (tipo === "candidatos") return candidatos(ev);
  if (tipo === "grafica") return imagen(ev, false);
  if (tipo === "imagen") return imagen(ev);
  if (tipo === "fuente") return el("div", "fuente", "Fuente: " + ev.texto);
  return el("p", "", ev.texto || "");
}

// ---------------------------------------------------------------------------
// Proceso visible (thinking)
// ---------------------------------------------------------------------------

const SUBS = {
  ruta: ["Leyendo tu pregunta", "Comparando con las herramientas disponibles"],
  parametros: {
    existencia: ["Ubicando el producto en el catálogo", "Revisando los almacenes",
                 "Comparando existencias"],
    precio: ["Buscando el precio de lista", "Revisando los tramos de mayoreo",
             "Calculando el total"],
    comparativa: ["Separando los periodos", "Alineando los meses",
                  "Calculando la variación"],
    vacaciones: ["Revisando la tabla de antigüedad", "Aplicando la regla de la casa"],
    politica: ["Leyendo las políticas internas", "Ubicando el área correcta"],
    _: ["Ordenando lo que pides", "Revisando los datos disponibles"],
  },
  dominio: ["Revisando el tema de la pregunta"],
  herramienta: ["Preparando la consulta"],
  documentos: ["Leyendo políticas internas", "Comparando fragmentos",
               "Descartando lo que no aplica"],
  datos: {
    existencia: ["Consultando existencias por almacén", "Cruzando mínimos de reposición",
                 "Sumando piezas"],
    precio: ["Consultando precios y tramos", "Aplicando el descuento por volumen",
             "Sumando el total"],
    comparativa: ["Leyendo ventas de ambos años", "Calculando totales",
                  "Comparando márgenes"],
    vacaciones: ["Consultando la tabla de antigüedad"],
    _: ["Consultando la base de datos"],
  },
  grafica: ["Ajustando los ejes", "Coloreando las barras", "Añadiendo etiquetas",
            "Mejorando el formato"],
  redaccion: ["Ordenando las cifras", "Mejorando el formato", "Revisando el tono"],
};

function svgTrazo(d, clase) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  if (clase) svg.setAttribute("class", clase);
  const p = document.createElementNS(ns, "path");
  p.setAttribute("d", d);
  svg.append(p);
  return svg;
}

const svgCheck = () => svgTrazo("M5 12.5l4.5 4.5L19 7");
const svgChevron = () => svgTrazo("M6 9.5l6 6 6-6", "chevron");

function listaSubs(clave, herramienta) {
  const valor = SUBS[clave];
  if (!valor) return [];
  if (Array.isArray(valor)) return valor;
  return valor[herramienta] || valor._ || [];
}

function crearProceso() {
  const nodo = el("div", "proceso");
  nodo.setAttribute("aria-live", "off");
  return { nodo, pasos: new Map(), activo: null, herramienta: null, reloj: null };
}

function creaFila(texto) {
  const nodo = el("div", "paso activo");
  const pico = el("span", "pico");
  pico.append(el("span", "giro"));
  const cuerpo = el("div", "cuerpo");
  const tituloNodo = el("span", "texto", texto);
  const sub = el("span", "sub", "");
  cuerpo.append(tituloNodo, sub);
  nodo.append(pico, cuerpo);
  return { nodo, pico, texto: tituloNodo, sub };
}

function marcaHecha(fila) {
  fila.nodo.classList.remove("activo");
  fila.nodo.classList.add("hecho");
  fila.pico.replaceChildren(svgCheck());
  fila.sub.textContent = "";
}

function arrancaSubs(proceso, fila, clave) {
  clearInterval(proceso.reloj);
  const subs = listaSubs(clave, proceso.herramienta);
  fila.sub.textContent = "";
  if (!subs.length) return;
  let i = 0;
  const pon = () => {
    fila.sub.textContent = subs[i % subs.length];
    fila.sub.classList.remove("entra");
    void fila.sub.offsetWidth;
    fila.sub.classList.add("entra");
    i += 1;
  };
  pon();
  proceso.reloj = setInterval(pon, 1500);
}

function actualizaProceso(proceso, paso) {
  if (paso.clave === "herramienta" && paso.detalle) proceso.herramienta = paso.detalle;
  let fila = proceso.pasos.get(paso.clave);
  if (fila) {
    fila.texto.textContent = paso.texto;
  } else {
    fila = creaFila(paso.texto);
    proceso.pasos.set(paso.clave, fila);
    proceso.nodo.append(fila.nodo);
  }
  if (proceso.activo && proceso.activo !== fila) marcaHecha(proceso.activo);
  fila.nodo.classList.remove("hecho");
  fila.nodo.classList.add("activo");
  fila.pico.replaceChildren(el("span", "giro"));
  proceso.activo = fila;
  arrancaSubs(proceso, fila, paso.clave);
  proceso.nodo.scrollIntoView({ behavior: "smooth", block: "end" });
}

function cierraProceso(proceso, segundos) {
  clearInterval(proceso.reloj);
  proceso.reloj = null;
  if (proceso.activo) marcaHecha(proceso.activo);
  proceso.activo = null;
  const caja = document.createElement("details");
  caja.className = "proceso-hecho";
  const resumen = document.createElement("summary");
  resumen.append(el("span", "", "Proceso · " + segundos + " s"), svgChevron());
  caja.append(resumen, proceso.nodo);
  return caja;
}

async function pideFlujo(que, extra, alPaso) {
  const r = await fetch("/api/preguntar/flujo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pregunta: que, sesion, ...extra }),
  });
  if (!r.ok) {
    const cuerpo = await r.json().catch(() => ({}));
    throw new Error(cuerpo.detail || ("HTTP " + r.status));
  }

  const lector = r.body.getReader();
  const decodifica = new TextDecoder();
  let resto = "";
  let fin = null;
  try {
    while (true) {
      const { value, done } = await lector.read();
      if (done) break;
      resto += decodifica.decode(value, { stream: true });
      let corte;
      while ((corte = resto.indexOf("\n\n")) >= 0) {
        const bloque = resto.slice(0, corte);
        resto = resto.slice(corte + 2);
        for (const linea of bloque.split("\n")) {
          if (!linea.startsWith("data:")) continue;
          const evento = JSON.parse(linea.slice(5).trim());
          if (evento.tipo === "paso") alPaso(evento);
          else if (evento.tipo === "fin") fin = evento;
          else if (evento.tipo === "error") throw new Error(evento.detalle);
        }
      }
    }
  } finally {
    if (!fin) await lector.cancel().catch(() => {});
  }
  if (!fin) throw new Error("la respuesta se cortó antes de terminar");
  return fin;
}

// ---------------------------------------------------------------------------
// Detalles de la respuesta
// ---------------------------------------------------------------------------

const NOMBRES = { existencia: "Existencias", precio: "Precios",
                  comparativa: "Ventas comparadas", vacaciones: "Vacaciones",
                  politica: "Políticas" };
const CAMPOS = { producto: "Producto", almacen: "Almacén", cantidad: "Cantidad",
                 metrica: "Métrica", mes: "Mes", anio: "Año", anio_a: "Año base",
                 anio_b: "Año comparado", anios: "Antigüedad" };
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
               "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const METRICAS = { ventas: "Ventas", unidades: "Unidades", margen: "Margen" };

function valorCampo(clave, valor) {
  if (valor === null || valor === undefined || valor === "") return null;
  if (clave === "mes") return MESES[Number(valor) - 1] || String(valor);
  if (clave === "metrica") return METRICAS[valor] || String(valor);
  return String(valor);
}

function metaDetalles(meta) {
  const filas = [];
  const pon = (etiqueta, valor) => filas.push([etiqueta, valor]);
  if (meta.herramienta) pon("Herramienta", NOMBRES[meta.herramienta] || meta.herramienta);
  for (const [clave, valor] of Object.entries(meta.params || {})) {
    const limpio = valorCampo(clave, valor);
    if (limpio !== null) pon(CAMPOS[clave] || clave, limpio);
  }
  if (meta.ms_total) pon("Tiempo", (meta.ms_total / 1000).toFixed(1) + " s");
  if (meta.probabilidades) {
    const top = Object.entries(meta.probabilidades)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 2)
      .map(([k, v]) => (NOMBRES[k] || k) + " " + Math.round(v * 100) + " %")
      .join(", ");
    if (top) pon("Confianza", top);
  }
  if (!filas.length) return null;

  const caja = document.createElement("details");
  caja.className = "detalles";
  const resumen = document.createElement("summary");
  resumen.append(el("span", "", "Detalles"), svgChevron());
  const lista = el("dl", "detalles-lista");
  for (const [etiqueta, valor] of filas) {
    lista.append(el("dt", "", etiqueta), el("dd", "", valor));
  }
  caja.append(resumen, lista);
  return caja;
}

function agrega(quien, nodos) {
  const m = el("div", "mensaje " + (quien === "yo" ? "yo" : "asistente"));
  const b = el("div", "burbuja");
  for (const n of nodos) b.append(n);
  m.append(b);
  chat.append(m);
  m.scrollIntoView({ behavior: "smooth", block: "end" });
  return m;
}

function vigilaImagenes(mensaje) {
  mensaje.querySelectorAll("img").forEach((img) => {
    if (img.complete) return;
    img.addEventListener("load", () => {
      if (mensaje === chat.lastElementChild) {
        mensaje.scrollIntoView({ behavior: "smooth", block: "end" });
      }
    }, { once: true });
  });
}

function pensando(etiqueta) {
  const caja = el("div", "pensando");
  const puntos = el("span", "puntos");
  puntos.append(el("i"), el("i"), el("i"));
  const segundos = el("span", "", "");
  caja.append(puntos, el("span", "", etiqueta), segundos);
  return { nodo: caja, segundos };
}

// ---------------------------------------------------------------------------
// Preguntar
// ---------------------------------------------------------------------------

async function pregunta(que, extra = {}) {
  if (!que.trim() || ocupado || !listo) return;
  const bienvenida = $("#bienvenida");
  if (bienvenida) bienvenida.remove();

  ocupado = true;
  actualizaEnviar();
  texto.value = "";
  texto.style.height = "auto";
  agrega("yo", [el("p", "", que)]);
  const proceso = crearProceso();
  const burbuja = agrega("asistente", [proceso.nodo]);
  const inicio = Date.now();

  try {
    const datos = await pideFlujo(que, extra, (paso) => actualizaProceso(proceso, paso));
    burbuja.remove();
    const ms = (datos.meta || {}).ms_total || (Date.now() - inicio);
    const nodos = [cierraProceso(proceso, Math.max(1, Math.round(ms / 1000)))];
    nodos.push(...(datos.eventos || []).map(respuesta));
    const detalles = metaDetalles(datos.meta || {});
    if (detalles) nodos.push(detalles);
    const mensaje = agrega("asistente", nodos);
    vigilaImagenes(mensaje);
  } catch (err) {
    clearInterval(proceso.reloj);
    burbuja.remove();
    agrega("asistente", [el("p", "error", "Error: " + err.message)]);
  } finally {
    ocupado = false;
    pintaEstado(ultimo);
    if (ayuda.hidden) texto.focus();
  }
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------

forma.addEventListener("submit", (e) => {
  e.preventDefault();
  pregunta(texto.value);
});

texto.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    pregunta(texto.value);
  }
});

texto.addEventListener("input", () => {
  texto.style.height = "auto";
  texto.style.height = Math.min(texto.scrollHeight, 200) + "px";
  actualizaEnviar();
});

ayudaBoton.addEventListener("click", () => (ayuda.hidden ? abrir() : cerrar()));
cerrarAyuda.addEventListener("click", () => cerrar());
velo.addEventListener("click", () => cerrar());
tabPreguntas.addEventListener("click", () => cambiaTab("preguntas"));
tabCapacidades.addEventListener("click", () => cambiaTab("capacidades"));

function navegaTab(e) {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  e.preventDefault();
  const preguntas = e.currentTarget === tabCapacidades;
  cambiaTab(preguntas ? "preguntas" : "capacidades");
  (preguntas ? tabPreguntas : tabCapacidades).focus();
}
tabPreguntas.addEventListener("keydown", navegaTab);
tabCapacidades.addEventListener("keydown", navegaTab);

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!ayuda.hidden) cerrar();
  else if (cajonAbierto) {
    cajonAbierto = false;
    pintaMenu();
    menu.focus();
  }
});

ayuda.addEventListener("keydown", (e) => {
  if (e.key !== "Tab" || ayuda.hidden) return;
  const foco = [...ayuda.querySelectorAll(
    'button:not([disabled]), [href], input, textarea, [tabindex]:not([tabindex="-1"])'
  )].filter((n) => n.offsetParent !== null);
  if (!foco.length) return;
  const primero = foco[0];
  const ultimo = foco[foco.length - 1];
  if (e.shiftKey && (document.activeElement === primero || document.activeElement === ayuda)) {
    e.preventDefault();
    ultimo.focus();
  } else if (!e.shiftKey && document.activeElement === ultimo) {
    e.preventDefault();
    primero.focus();
  }
});

// ---------------------------------------------------------------------------
// Barra lateral
// ---------------------------------------------------------------------------

const escritorio = window.matchMedia("(min-width: 901px)");
let lateralAbierto = localStorage.getItem("lateral") !== "cerrado";
let cajonAbierto = false;

function pintaMenu() {
  const ancho = escritorio.matches;
  document.documentElement.classList.toggle("sin-lateral", ancho && !lateralAbierto);
  lateral.classList.toggle("abierto", !ancho && cajonAbierto);
  fondoLateral.hidden = ancho || !cajonAbierto;
  menu.setAttribute("aria-expanded", String(ancho ? lateralAbierto : cajonAbierto));
  menu.setAttribute("aria-label", ancho
    ? (lateralAbierto ? "Ocultar barra lateral" : "Mostrar barra lateral")
    : (cajonAbierto ? "Cerrar menú" : "Abrir menú"));
}

function alternaMenu() {
  if (escritorio.matches) {
    lateralAbierto = !lateralAbierto;
    localStorage.setItem("lateral", lateralAbierto ? "abierto" : "cerrado");
  } else {
    cajonAbierto = !cajonAbierto;
  }
  pintaMenu();
  if (!escritorio.matches && cajonAbierto) navChat.focus();
}

menu.addEventListener("click", alternaMenu);

navChat.addEventListener("click", () => {
  if (!escritorio.matches) {
    cajonAbierto = false;
    pintaMenu();
    menu.focus();
  }
  if (listo) texto.focus();
});

fondoLateral.addEventListener("click", () => {
  cajonAbierto = false;
  pintaMenu();
  menu.focus();
});

escritorio.addEventListener("change", () => {
  cajonAbierto = false;
  pintaMenu();
});

// ---------------------------------------------------------------------------
// Buscar por foto
// ---------------------------------------------------------------------------

function leerArchivo(f) {
  return new Promise((ok, mal) => {
    const lector = new FileReader();
    lector.onload = () => ok(lector.result);
    lector.onerror = () => mal(new Error("no pude leer la imagen"));
    lector.readAsDataURL(f);
  });
}

async function porFoto(f) {
  if (!f || ocupado || !listo) return;
  ocupado = true;
  actualizaEnviar();
  const bienvenida = $("#bienvenida");
  if (bienvenida) bienvenida.remove();

  const mia = agrega("yo", []);
  const img = el("img", "subida");
  img.alt = "foto enviada";
  mia.querySelector(".burbuja").append(img);
  const espera = pensando("buscando");
  const burbuja = agrega("asistente", [espera.nodo]);

  try {
    const datos = await leerArchivo(f);
    img.src = datos;
    const r = await fetch("/api/imagen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ imagen: datos, sesion }),
    });
    const cuerpo = await r.json();
    burbuja.remove();
    if (!r.ok) throw new Error(cuerpo.detail || ("HTTP " + r.status));
    agrega("asistente", [candidatos(cuerpo)]);
  } catch (err) {
    burbuja.remove();
    agrega("asistente", [el("p", "error", "Error: " + err.message)]);
  } finally {
    ocupado = false;
    pintaEstado(ultimo);
  }
}

archivo.addEventListener("change", () => {
  const f = archivo.files[0];
  archivo.value = "";
  porFoto(f);
});

botonFoto.addEventListener("click", () => archivo.click());

nueva.addEventListener("click", () => {
  localStorage.removeItem("sesion");
  location.reload();
});

pintaSugerencias();
pintaAyuda();
pintaMenu();
mirar();
