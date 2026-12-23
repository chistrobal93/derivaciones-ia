import csv
import io
import re
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .archivos import ErrorDeArchivo, leer_derivaciones_de_texto
from .cli import AVISO_DECISION_HUMANA, cargar_entorno
from .clasificador import Clasificador
from .config import leer_config
from .modelos import COLUMNAS_SALIDA, PropuestaClasificacion
from .privacidad import contiene_datos_personales, ocultar_datos_personales
from .proveedores import ErrorDeAcceso, crear_proveedor

MAX_FILAS = 10
MAX_CARACTERES_CSV = 100_000
MAX_CARACTERES_TEXTO = 2_000
MAX_CARACTERES_ID = 64
MAX_IPS_EN_MEMORIA = 10_000
MAX_CONSULTAS_SIMULTANEAS = 4
FILAS_EN_PARALELO = 4
CONSULTAS_POR_MINUTO_POR_IP = 5
TOPE_DIARIO_USD = 0.50
MOTIVO_TOPE_DIARIO = "tope diario de gasto de la demo"
MOTIVO_IA_NO_DISPONIBLE = "servicio de IA no disponible"
CARPETA_WEB = Path(__file__).parent / "web"
# Una celda que empieza con estos caracteres se ejecuta como fórmula al abrir el CSV en una planilla.
INICIOS_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")
# Una planilla en español separa con «;», así que una fórmula también puede empezar después de un separador.
FORMULA_TRAS_SEPARADOR = re.compile(r"([;,\t\r\n])(\s*[=+\-@])")
CAMPOS_DE_RESPUESTA = [*COLUMNAS_SALIDA, "origen", "motivo_respaldo", "motivo_revision", "costo_usd"]
ENCABEZADOS_DE_SEGURIDAD = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


class Solicitud(BaseModel):
    csv: str | None = Field(default=None, max_length=MAX_CARACTERES_CSV)
    texto: str | None = Field(default=None, max_length=MAX_CARACTERES_TEXTO)


class GastoDiario:
    def __init__(self, tope_usd: float) -> None:
        self.tope_usd = tope_usd
        self.dia = date.today()
        self.gastado_usd = 0.0
        self.candado = threading.Lock()

    def queda_presupuesto(self) -> bool:
        with self.candado:
            self._reiniciar_si_cambio_el_dia()
            return self.gastado_usd < self.tope_usd

    def sumar(self, costo_usd: float) -> None:
        with self.candado:
            self._reiniciar_si_cambio_el_dia()
            self.gastado_usd += costo_usd

    def _reiniciar_si_cambio_el_dia(self) -> None:
        hoy = date.today()
        if hoy != self.dia:
            self.dia = hoy
            self.gastado_usd = 0.0


class LimitePorIP:
    def __init__(self, consultas_por_minuto: int) -> None:
        self.consultas_por_minuto = consultas_por_minuto
        self.consultas_por_ip: dict[str, deque[float]] = defaultdict(deque)
        self.candado = threading.Lock()

    def permite(self, ip: str) -> bool:
        ahora = time.monotonic()
        with self.candado:
            if len(self.consultas_por_ip) > MAX_IPS_EN_MEMORIA:
                self._olvidar_ips_inactivas(ahora)

            consultas = self.consultas_por_ip[ip]
            while consultas and ahora - consultas[0] > 60:
                consultas.popleft()

            if len(consultas) >= self.consultas_por_minuto:
                return False

            consultas.append(ahora)
            return True

    def _olvidar_ips_inactivas(self, ahora: float) -> None:
        inactivas = [ip for ip, consultas in self.consultas_por_ip.items() if not consultas or ahora - consultas[-1] > 60]
        for ip in inactivas:
            del self.consultas_por_ip[ip]


cargar_entorno()
proveedor = crear_proveedor(leer_config())
gasto_diario = GastoDiario(TOPE_DIARIO_USD)
limite_por_ip = LimitePorIP(CONSULTAS_POR_MINUTO_POR_IP)
consultas_en_curso = threading.Semaphore(MAX_CONSULTAS_SIMULTANEAS)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def agregar_encabezados_de_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers.update(ENCABEZADOS_DE_SEGURIDAD)
    return respuesta


@app.post("/api/clasificar")
def clasificar(solicitud: Solicitud, request: Request) -> dict:
    ip = request.client.host if request.client else "desconocida"
    if not limite_por_ip.permite(ip):
        raise HTTPException(429, f"Máximo {CONSULTAS_POR_MINUTO_POR_IP} consultas por minuto. Espera un momento.")

    filas = leer_filas_de_la_solicitud(solicitud)

    if not consultas_en_curso.acquire(blocking=False):
        raise HTTPException(503, "La demo está ocupada. Intenta de nuevo en unos segundos.")
    try:
        propuestas = proponer_en_paralelo(filas)
    finally:
        consultas_en_curso.release()

    costo_total_usd = sum(propuesta.costo_usd or 0 for propuesta in propuestas)
    datos_ocultos = sum(ocultar_datos_personales(fila["texto"]).total for fila in filas)

    return {
        "propuestas": [propuesta.model_dump(include=set(CAMPOS_DE_RESPUESTA)) for propuesta in propuestas],
        "costo_total_usd": round(costo_total_usd, 6),
        "datos_ocultos": datos_ocultos,
        "csv": propuestas_a_csv(propuestas),
        "aviso": AVISO_DECISION_HUMANA,
    }


def leer_filas_de_la_solicitud(solicitud: Solicitud) -> list[dict[str, str]]:
    trae_csv = bool(solicitud.csv and solicitud.csv.strip())
    trae_texto = bool(solicitud.texto and solicitud.texto.strip())
    if trae_csv == trae_texto:
        raise HTTPException(400, "Envía un archivo CSV o un texto, no ambos ni ninguno.")

    if trae_texto:
        filas = [{"derivacion_id": "TEXTO-001", "texto": solicitud.texto}]
        revisar_que_se_puedan_ocultar(filas)
        return filas

    try:
        _, filas = leer_derivaciones_de_texto(solicitud.csv, "El archivo")
    except (ErrorDeArchivo, csv.Error) as error:
        raise HTTPException(400, str(error)) from None

    if not filas:
        raise HTTPException(400, "El archivo no trae filas.")

    if len(filas) > MAX_FILAS:
        raise HTTPException(400, f"El archivo trae {len(filas)} filas; la demo acepta hasta {MAX_FILAS}.")

    ids_largos = any(len(fila["derivacion_id"]) > MAX_CARACTERES_ID for fila in filas)
    if ids_largos:
        raise HTTPException(400, f"Cada derivacion_id puede tener hasta {MAX_CARACTERES_ID} caracteres.")

    textos_largos = [fila["derivacion_id"] for fila in filas if len(fila["texto"]) > MAX_CARACTERES_TEXTO]
    if textos_largos:
        lista = ", ".join(textos_largos[:3])
        raise HTTPException(400, f"Textos de más de {MAX_CARACTERES_TEXTO} caracteres: {lista}.")

    revisar_que_se_puedan_ocultar(filas)
    return filas


def revisar_que_se_puedan_ocultar(filas: list[dict[str, str]]) -> None:
    # Se revisa antes de llamar a la IA: una fila rechazada a mitad del lote dejaría gastado lo anterior.
    filas_con_datos_visibles = [
        fila["derivacion_id"]
        for fila in filas
        if contiene_datos_personales(ocultar_datos_personales(fila["texto"]).texto)
    ]
    if filas_con_datos_visibles:
        lista = ", ".join(filas_con_datos_visibles[:3])
        raise HTTPException(400, f"No se pudieron ocultar todos los datos personales de: {lista}. Revisa esos textos.")


def proponer_en_paralelo(filas: list[dict[str, str]]) -> list[PropuestaClasificacion]:
    if gasto_diario.queda_presupuesto():
        clasificador = Clasificador(proveedor)
    else:
        clasificador = Clasificador(None, MOTIVO_TOPE_DIARIO)

    def proponer(fila: dict[str, str]) -> PropuestaClasificacion:
        oculto = ocultar_datos_personales(fila["texto"])
        try:
            propuesta = clasificador.proponer(fila["derivacion_id"], oculto)
        except ErrorDeAcceso:
            propuesta = Clasificador(None, MOTIVO_IA_NO_DISPONIBLE).proponer(fila["derivacion_id"], oculto)

        # El gasto se suma por fila: así un error en otra fila no lo borra del tope diario.
        gasto_diario.sumar(propuesta.costo_usd or 0)
        return propuesta

    with ThreadPoolExecutor(max_workers=FILAS_EN_PARALELO) as hilos:
        return list(hilos.map(proponer, filas))


def propuestas_a_csv(propuestas: list[PropuestaClasificacion]) -> str:
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=COLUMNAS_SALIDA, lineterminator="\n")
    escritor.writeheader()
    for propuesta in propuestas:
        fila = propuesta.model_dump(include=set(COLUMNAS_SALIDA))
        escritor.writerow({columna: _sin_formula(str(valor)) for columna, valor in fila.items()})
    return salida.getvalue()


def _sin_formula(valor: str) -> str:
    valor = FORMULA_TRAS_SEPARADOR.sub(r"\1'\2", valor)
    return f"'{valor}" if valor.startswith(INICIOS_DE_FORMULA) else valor


app.mount("/", StaticFiles(directory=CARPETA_WEB, html=True), name="web")
