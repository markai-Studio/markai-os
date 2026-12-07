// markai-libre · pantalla. Todo pasa por api(), que lleva el código secreto en cada petición.
const TOKEN = new URLSearchParams(location.search).get("t") || "";
history.replaceState(null, "", "/"); // el código no se queda a la vista ni en el historial

const $ = (id) => document.getElementById(id);
let estado = null;
let paso = 0;
let visto = 0;

async function api(ruta, cuerpo) {
  const r = await fetch(ruta, {
    method: cuerpo ? "POST" : "GET",
    headers: { "X-Markai-Token": TOKEN, ...(cuerpo ? { "Content-Type": "application/json" } : {}) },
    body: cuerpo ? JSON.stringify(cuerpo) : undefined,
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status);
  return r.json();
}

function el(etiqueta, clase, texto) {
  const e = document.createElement(etiqueta);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto; // siempre texto, nunca HTML: lo que diga una web no se ejecuta
  return e;
}

// --- asistente de inicio ------------------------------------------------------------------
function pintarPaso() {
  document.querySelectorAll(".paso").forEach((p) => (p.hidden = Number(p.dataset.paso) !== paso));
  document.querySelectorAll("#pasos li").forEach((li, i) => li.classList.toggle("activo", i === paso));
  $("atras").hidden = paso === 0;
  $("siguiente").textContent = paso === 3 ? "Empezar" : "Siguiente";
  $("siguiente").disabled = (paso === 0 && !$("nombre").value.trim()) || (paso === 2 && !$("entendido").checked);
}

function pintarModelos() {
  const { equipo, modelos } = estado;
  const p = equipo.propuesta;
  $("equipo").textContent = `Tu equipo: ${equipo.chip}, ${equipo.memoria_gb} GB de memoria. ` +
    (p ? `Te recomiendo la IA ${p.nivel}: ${p.para_que}.` : equipo.aviso || "");
  const caja = $("modelos");
  caja.replaceChildren();
  const lista = [...new Set([...(p && modelos.includes(nombre(p)) ? [nombre(p)] : []), ...modelos])];
  lista.forEach((m, i) => {
    const etiqueta = el("label");
    const radio = el("input");
    Object.assign(radio, { type: "radio", name: "modelo", value: m, checked: i === 0 });
    etiqueta.append(radio, el("span", "", m + (p && m === nombre(p) ? " · recomendada" : "")));
    caja.append(etiqueta);
  });
  $("nota-modelo").textContent = !modelos.length
    ? "No hay ninguna IA instalada todavía."
    : p && !modelos.includes(nombre(p)) ? `Tu equipo da para la IA ${p.nivel} (${p.descarga_gb} GB). Pídeselo a Markai y la descarga.` : "";
}

// Cada motor llama a la IA a su manera: llama.cpp por su archivo, Ollama por su nombre
const nombre = (p) => (estado.motor === "llama" ? p.archivo : p.modelo);

function pintarClaude() {
  const c = estado.claude;
  const caja = $("claude");
  caja.replaceChildren();
  if (c.dentro) {
    caja.append(el("p", "", `Has entrado con tu cuenta${c.correo ? " (" + c.correo + ")" : ""}.`));
    const etiqueta = el("label", "check");
    const casilla = el("input");
    Object.assign(casilla, { type: "checkbox", id: "usar-claude", checked: true });
    etiqueta.append(casilla, el("span", "", "Usarla para tareas difíciles (siempre con mi ✅)"));
    caja.append(etiqueta);
  } else {
    caja.append(el("p", "", c.instalado
      ? "Para conectarla, abre la Terminal y escribe: claude auth login. El inicio de sesión lo haces tú; nosotros nunca vemos tu contraseña."
      : "No hay ninguna IA grande instalada. Puedes seguir solo con la IA del equipo."));
    const otra = el("button", "secundario", "Comprobar otra vez");
    otra.type = "button";
    otra.onclick = async () => { estado = await api("/api/estado"); pintarClaude(); };
    if (c.instalado) caja.append(otra);
  }
}

async function siguiente() {
  if (paso < 3) { paso++; return pintarPaso(); }
  const elegido = document.querySelector("input[name=modelo]:checked");
  await api("/api/config", {
    nombre: $("nombre").value.trim(),
    modelo: elegido ? elegido.value : estado.config.modelo,
    ia_grande: Boolean($("usar-claude") && $("usar-claude").checked),
  });
  estado = await api("/api/estado");
  abrirChat();
}

// --- chat ----------------------------------------------------------------------------------
function pintarEvento(ev) {
  const caja = $("mensajes");
  if (ev.tipo === "listo") return;
  if (ev.tipo === "decision") {
    const tarjeta = document.querySelector(`[data-ok="${ev.id}"]`);
    if (tarjeta) {
      tarjeta.classList.add("decidido");
      tarjeta.querySelector(".acciones").replaceChildren(el("span", "", ev.ok ? "✅ Aprobado" : "❌ No aprobado"));
    }
    return;
  }
  if (ev.tipo === "ruta") pintarRutas().catch(() => {});
  if (ev.tipo === "deshacer") {
    const t = el("div", "msg deshacer");
    t.append(el("span", "", "Hecho: " + ev.texto + " "));
    const b = el("button", "no", "↩ Deshacer");
    b.onclick = async () => {
      b.disabled = true;
      await api("/api/deshacer", {});
    };
    t.append(b);
    caja.append(t);
    window.scrollTo(0, document.body.scrollHeight);
    return;
  }
  if (ev.tipo === "pide_ok") {
    const t = el("div", "msg ok");
    t.dataset.ok = ev.id;
    t.append(el("b", "", "✋ " + ev.texto));
    const dl = el("dl");
    Object.entries(ev.args).forEach(([k, v]) => dl.append(el("dt", "", k), el("dd", "", v)));
    t.append(dl);
    ev.avisos.forEach((a) => t.append(el("div", "aviso", a)));
    const acciones = el("div", "acciones");
    const si = el("button", "", "✅ Aprobar");
    const no = el("button", "no", "❌ No");
    si.onclick = () => api("/api/aprobar", { id: ev.id, ok: true });
    no.onclick = () => api("/api/aprobar", { id: ev.id, ok: false });
    acciones.append(si, no);
    t.append(acciones);
    caja.append(t);
  } else {
    const marcas = { bloqueado: "⛔ ", pausa: "⏸ ", paso: "· " };
    caja.append(el("div", "msg " + ev.tipo, (marcas[ev.tipo] || "") + ev.texto));
  }
  window.scrollTo(0, document.body.scrollHeight);
}

async function escuchar() {
  try {
    const r = await api("/api/eventos?desde=" + visto);
    r.eventos.forEach(pintarEvento);
    visto += r.eventos.length;
    $("enviar").disabled = r.trabajando;
    $("pausa").textContent = r.pausa ? "▶ Seguir" : "⏸ Pausa";
    $("pausa").classList.toggle("activa", r.pausa);
    $("pausa").dataset.pausa = r.pausa ? "1" : "";
  } catch (e) {
    $("estado").textContent = "Sin conexión con el agente. ¿Está abierto?";
  }
  setTimeout(escuchar, 700);
}

// --- rutas aprendidas: verlas y borrarlas -----------------------------------------------------
async function pintarRutas() {
  const { rutas } = await api("/api/rutas");
  $("aprendidas").hidden = !rutas.length;
  $("cuantas").textContent = rutas.length;
  $("lista-rutas").replaceChildren(...rutas.map((r) => {
    const li = el("li", "", `«${r.frase}» → ${r.herramienta} `);
    const x = el("button", "no", "✕");
    x.title = "Olvidar esta ruta";
    x.onclick = async () => {
      await api("/api/rutas/olvidar", { frase: r.frase });
      pintarRutas();
    };
    li.append(x);
    return li;
  }));
}

function abrirChat() {
  $("inicio").hidden = true;
  $("chat").hidden = false;
  $("pausa").hidden = false;
  const c = estado.config;
  $("estado").textContent = `IA ${estado.ia_en_uso || c.modelo || "?"} · ${estado.internet ? "con internet" : "sin internet"}${c.ia_grande ? " · IA grande conectada" : ""}`;
  if (!visto) pintarEvento({ tipo: "respuesta", texto: `Hola${c.nombre ? ", " + c.nombre : ""}. ¿Qué hago? Lo hago yo solo y te pido ✅ solo para lo delicado.` });
  $("pedido").focus();
  pintarRutas().catch(() => {});
  escuchar();
}

// «Este equipo» (31/10: sustituye a «Acerca de» del sistema): versión, procesador, memoria e IA en uso
async function pintarEquipo() {
  estado = await api("/api/estado");
  const e = estado.equipo;
  const gb = (n) => `${Number(n).toLocaleString("es-ES", { maximumFractionDigits: 1 })} GB`;
  const filas = [
    ["Sistema", e.sistema],
    ["Procesador", e.chip],
    ["Memoria", gb(e.memoria_gb)],
    ["Gráfica", e.grafica ? `${e.grafica.nombre} (${gb(e.grafica.memoria_gb)})` : "La del procesador"],
    ["IA en uso", estado.ia_en_uso || "—"],
    ["Espacio libre", gb(e.disco_libre_gb)],
    ["Internet", estado.internet ? "Conectado" : "Sin conexión"],
  ];
  if (e.propuesta && estado.ia_en_uso && !estado.ia_en_uso.includes(e.propuesta.archivo)) {
    filas.push(["Puede tener", `La IA ${e.propuesta.nivel} (${gb(e.propuesta.descarga_gb)}). Dime «baja la IA mejor».`]);
  }
  $("datos-equipo").replaceChildren(...filas.flatMap(([k, v]) => [el("dt", "", k), el("dd", "", String(v))]));
}
$("ver-equipo").onclick = async () => {
  const abrir = $("este-equipo").hidden;
  if (abrir) await pintarEquipo().catch(() => {});
  $("este-equipo").hidden = !abrir;
  $("ver-equipo").setAttribute("aria-expanded", String(abrir));
};

$("formulario").onsubmit = async (e) => {
  e.preventDefault();
  const texto = $("pedido").value.trim();
  if (!texto) return;
  $("pedido").value = "";
  await api("/api/pedido", { texto }).catch((err) => pintarEvento({ tipo: "bloqueado", texto: String(err.message) }));
};
$("pausa").onclick = () => api("/api/pausa", { pausa: !$("pausa").dataset.pausa });
$("siguiente").onclick = siguiente;
$("atras").onclick = () => { paso--; pintarPaso(); };
$("nombre").oninput = pintarPaso;
$("entendido").onchange = pintarPaso;

(async () => {
  try {
    estado = await api("/api/estado");
  } catch (e) {
    document.body.replaceChildren(el("p", "tarjeta", "Abre Markai OS desde su icono: esta dirección ya no vale."));
    return;
  }
  $("carpeta").textContent = estado.trabajo;
  if (estado.config.listo) return abrirChat();
  $("inicio").hidden = false;
  $("nombre").value = estado.config.nombre || "";
  pintarModelos();
  pintarClaude();
  pintarPaso();
})();
