"use strict";

const MAX_BYTES_CSV = 100_000;
const FILAS_DE_ESQUELETO = 3;

const EJEMPLO_TEXTO =
  "Paciente de 58 años con dolor torácico opresivo de 40 minutos, sudoración y náuseas. Contacto: +56 9 5550 1234.";

const PLANTILLA_CSV = [
  "derivacion_id,texto",
  '"EJ-001","Paciente de 58 años con dolor torácico opresivo de 40 minutos, sudoración y náuseas. Contacto: +56 9 5550 1234."',
  '"EJ-002","Lunar en la espalda que cambió de forma y color en los últimos meses. Sin sangrado."',
  '"EJ-003","Control por dolor lumbar crónico, sin pérdida de fuerza ni alteración de esfínteres."',
  "",
].join("\n");

const CLASE_POR_URGENCIA = {
  "Urgente": "urgencia-urgente",
  "Preferente": "urgencia-preferente",
  "Regular": "urgencia-regular",
  "Revisión humana": "urgencia-revision",
};

const NOMBRE_DE_ORIGEN = {
  ia: "IA",
  respaldo: "Respaldo",
  regla: "Regla",
  texto_insuficiente: "Texto insuficiente",
};

const elementos = {
  pestanaCsv: document.getElementById("pestana-csv"),
  pestanaTexto: document.getElementById("pestana-texto"),
  panelCsv: document.getElementById("panel-csv"),
  panelTexto: document.getElementById("panel-texto"),
  formulario: document.getElementById("formulario"),
  zonaArchivo: document.getElementById("zona-archivo"),
  archivo: document.getElementById("archivo"),
  nombreArchivo: document.getElementById("nombre-archivo"),
  texto: document.getElementById("texto"),
  contador: document.getElementById("contador"),
  usarEjemplo: document.getElementById("usar-ejemplo"),
  descargarPlantilla: document.getElementById("descargar-plantilla"),
  clasificar: document.getElementById("clasificar"),
  alerta: document.getElementById("alerta"),
  resultados: document.getElementById("resultados"),
  resumen: document.getElementById("resumen"),
  tablaContenedor: document.getElementById("tabla-contenedor"),
  filas: document.getElementById("filas"),
  descargarCsv: document.getElementById("descargar-csv"),
};

const TEXTO_INICIAL_ARCHIVO = elementos.nombreArchivo.textContent;
let modo = "csv";
let csvDeSalida = "";

function elegirModo(nuevoModo) {
  modo = nuevoModo;
  const esCsv = modo === "csv";

  elementos.pestanaCsv.setAttribute("aria-selected", String(esCsv));
  elementos.pestanaTexto.setAttribute("aria-selected", String(!esCsv));
  elementos.pestanaCsv.tabIndex = esCsv ? 0 : -1;
  elementos.pestanaTexto.tabIndex = esCsv ? -1 : 0;
  elementos.panelCsv.hidden = !esCsv;
  elementos.panelTexto.hidden = esCsv;
  ocultarAlerta();
}

function moverEntrePestanas(evento) {
  const esFlecha = evento.key === "ArrowLeft" || evento.key === "ArrowRight";
  if (!esFlecha) return;

  const siguiente = modo === "csv" ? "texto" : "csv";
  elegirModo(siguiente);
  (siguiente === "csv" ? elementos.pestanaCsv : elementos.pestanaTexto).focus();
}

function mostrarArchivoElegido() {
  const archivo = elementos.archivo.files[0];
  elementos.nombreArchivo.textContent = archivo ? archivo.name : TEXTO_INICIAL_ARCHIVO;
  elementos.zonaArchivo.classList.toggle("con-archivo", Boolean(archivo));
  ocultarAlerta();
}

function actualizarContador() {
  const largo = elementos.texto.value.length;
  elementos.contador.textContent = `${largo.toLocaleString("es-CL")} / 2.000`;
}

function descargar(contenido, nombre) {
  const blob = new Blob(["\ufeff" + contenido], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}

function mostrarAlerta(mensaje) {
  elementos.alerta.textContent = mensaje;
  elementos.alerta.hidden = false;
}

function ocultarAlerta() {
  elementos.alerta.hidden = true;
  elementos.alerta.textContent = "";
}

async function armarSolicitud() {
  if (modo === "texto") {
    const texto = elementos.texto.value.trim();
    if (!texto) throw new Error("Escribe o pega el texto de una derivación.");
    return { texto };
  }

  const archivo = elementos.archivo.files[0];
  if (!archivo) throw new Error("Elige un archivo CSV, o descarga la plantilla de ejemplo.");
  if (archivo.size > MAX_BYTES_CSV) {
    throw new Error(`El archivo pesa ${Math.round(archivo.size / 1000)} KB; la demo acepta hasta 100 KB.`);
  }

  return { csv: await archivo.text() };
}

function mostrarCargando() {
  elementos.clasificar.disabled = true;
  elementos.clasificar.textContent = "Clasificando…";
  elementos.resultados.setAttribute("aria-busy", "true");
  elementos.descargarCsv.hidden = true;
  elementos.resumen.textContent = "Ocultando datos personales y consultando a la IA. Puede tardar unos segundos.";

  elementos.filas.replaceChildren();
  for (let indice = 0; indice < FILAS_DE_ESQUELETO; indice++) {
    const fila = document.createElement("tr");
    fila.className = "esqueleto";
    for (let columna = 0; columna < 6; columna++) {
      const celda = document.createElement("td");
      celda.append(document.createElement("span"));
      fila.append(celda);
    }
    elementos.filas.append(fila);
  }
  elementos.tablaContenedor.hidden = false;
}

function terminarCargando() {
  elementos.clasificar.disabled = false;
  elementos.clasificar.textContent = "Clasificar";
  elementos.resultados.setAttribute("aria-busy", "false");
}

function celda(texto, clase) {
  const elemento = document.createElement("td");
  if (clase) elemento.className = clase;
  elemento.textContent = texto;
  return elemento;
}

function celdaUrgencia(urgencia) {
  const elemento = document.createElement("td");
  const etiqueta = document.createElement("span");
  etiqueta.className = `urgencia ${CLASE_POR_URGENCIA[urgencia] || "urgencia-regular"}`;
  etiqueta.textContent = urgencia;
  elemento.append(etiqueta);
  return elemento;
}

function celdaExplicacion(propuesta) {
  const elemento = document.createElement("td");
  elemento.className = "explicacion";
  elemento.textContent = propuesta.explicacion;

  const motivo = propuesta.motivo_revision || propuesta.motivo_respaldo;
  if (motivo) {
    const detalle = document.createElement("span");
    detalle.className = "motivo";
    detalle.textContent = `Motivo: ${motivo}.`;
    elemento.append(detalle);
  }
  return elemento;
}

function celdaOrigen(origen) {
  const esAlternativo = origen === "respaldo" || origen === "texto_insuficiente";
  const clase = esAlternativo ? "origen origen-respaldo" : "origen";
  return celda(NOMBRE_DE_ORIGEN[origen] || origen, clase);
}

function resumir(respuesta) {
  const cantidad = respuesta.propuestas.length;
  const derivaciones = cantidad === 1 ? "1 derivación" : `${cantidad} derivaciones`;
  const datos = respuesta.datos_ocultos === 1 ? "1 dato personal oculto" : `${respuesta.datos_ocultos} datos personales ocultos`;
  const costo = respuesta.costo_total_usd.toLocaleString("es-CL", { maximumFractionDigits: 4 });
  return `${derivaciones} · ${datos} · costo US$ ${costo}`;
}

function mostrarPropuestas(respuesta) {
  const filas = respuesta.propuestas.map((propuesta) => {
    const fila = document.createElement("tr");
    fila.append(
      celda(propuesta.derivacion_id),
      celdaUrgencia(propuesta.urgencia),
      celda(propuesta.especialidad),
      celdaExplicacion(propuesta),
      celda(propuesta.confianza),
      celdaOrigen(propuesta.origen),
    );
    return fila;
  });

  elementos.filas.replaceChildren(...filas);
  elementos.tablaContenedor.hidden = false;
  elementos.resumen.textContent = resumir(respuesta);
  csvDeSalida = respuesta.csv;
  elementos.descargarCsv.hidden = false;
}

function limpiarResultados() {
  elementos.filas.replaceChildren();
  elementos.tablaContenedor.hidden = true;
  elementos.resumen.textContent = "No se generaron propuestas. Revisa el mensaje de arriba y vuelve a intentar.";
}

async function leerError(respuesta) {
  try {
    const cuerpo = await respuesta.json();
    if (typeof cuerpo.detail === "string") return cuerpo.detail;
  } catch {
    // La respuesta no trae JSON: se usa el mensaje por código.
  }
  if (respuesta.status === 429) return "Demasiadas consultas seguidas. Espera un minuto.";
  if (respuesta.status === 413) return "El archivo es demasiado grande para la demo.";
  return "La demo no pudo responder. Intenta de nuevo en unos segundos.";
}

async function clasificar(evento) {
  evento.preventDefault();
  ocultarAlerta();

  let solicitud;
  try {
    solicitud = await armarSolicitud();
  } catch (error) {
    mostrarAlerta(error.message);
    return;
  }

  mostrarCargando();
  try {
    const respuesta = await fetch("api/clasificar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(solicitud),
    });

    if (!respuesta.ok) {
      mostrarAlerta(await leerError(respuesta));
      limpiarResultados();
      return;
    }

    mostrarPropuestas(await respuesta.json());
  } catch {
    mostrarAlerta("No hay conexión con la demo. Revisa tu red e intenta de nuevo.");
    limpiarResultados();
  } finally {
    terminarCargando();
  }
}

elementos.pestanaCsv.addEventListener("click", () => elegirModo("csv"));
elementos.pestanaTexto.addEventListener("click", () => elegirModo("texto"));
elementos.pestanaCsv.addEventListener("keydown", moverEntrePestanas);
elementos.pestanaTexto.addEventListener("keydown", moverEntrePestanas);
elementos.archivo.addEventListener("change", mostrarArchivoElegido);
elementos.zonaArchivo.addEventListener("dragenter", () => elementos.zonaArchivo.classList.add("arrastrando"));
elementos.zonaArchivo.addEventListener("dragleave", () => elementos.zonaArchivo.classList.remove("arrastrando"));
elementos.zonaArchivo.addEventListener("drop", () => elementos.zonaArchivo.classList.remove("arrastrando"));
elementos.texto.addEventListener("input", actualizarContador);
elementos.usarEjemplo.addEventListener("click", () => {
  elementos.texto.value = EJEMPLO_TEXTO;
  actualizarContador();
  elementos.texto.focus();
});
elementos.descargarPlantilla.addEventListener("click", () => descargar(PLANTILLA_CSV, "plantilla_derivaciones.csv"));
elementos.descargarCsv.addEventListener("click", () => descargar(csvDeSalida, "propuestas.csv"));
elementos.formulario.addEventListener("submit", clasificar);
