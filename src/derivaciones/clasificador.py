import sys
import time
from dataclasses import asdict, dataclass, field

from .modelos import MAX_PALABRAS_EXPLICACION, REGULAR, REVISION_HUMANA, URGENTE, PropuestaClasificacion, PropuestaIA
from .privacidad import TextoOculto, contiene_datos_personales
from .proveedores import ErrorDeAcceso, ErrorDeIA, Proveedor, RespuestaIA
from .regla_simple import aplicar_regla_simple, explicar_regla_simple
from .texto import contar_palabras, contar_palabras_utiles, primeras_palabras
from .validacion import citas_entre_comillas, validar_respuesta

MIN_PALABRAS_UTILES = 3
MAX_INTENTOS = 2

MOTIVO_SIN_KEY = "sin key de IA"
MOTIVO_MODO_RESPALDO = "modo respaldo"
MOTIVO_RESPUESTA_INVALIDA = "respuesta inválida de la IA"
MOTIVO_ERROR_INESPERADO = "error inesperado de la IA"

MOTIVO_CONFIANZA_BAJA = "confianza baja"
MOTIVO_ALARMA_SIN_URGENTE = "señal de alarma sin urgencia Urgente"
MOTIVO_SIN_TERMINOS_URGENCIA = "la regla de respaldo no encontró términos de urgencia"


@dataclass
class Consumo:
    modelo: str
    intentos: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float | None = None
    latencia_ms: int = 0
    errores_validacion: list[str] = field(default_factory=list)

    def registrar_intento(self, inicio: float, respuesta: RespuestaIA | None = None) -> None:
        self.intentos += 1
        self.latencia_ms += round((time.perf_counter() - inicio) * 1000)
        if respuesta is None:
            return

        # Con fallback, el modelo que responde puede no ser el configurado.
        self.modelo = respuesta.modelo
        self.tokens_entrada += respuesta.tokens_entrada
        self.tokens_salida += respuesta.tokens_salida
        if respuesta.costo_usd is not None:
            self.costo_usd = (self.costo_usd or 0) + respuesta.costo_usd


class Clasificador:
    def __init__(self, proveedor: Proveedor | None, motivo_sin_ia: str = MOTIVO_SIN_KEY) -> None:
        self.proveedor = proveedor
        self.motivo_sin_ia = motivo_sin_ia

    def proponer(self, derivacion_id: str, oculto: TextoOculto) -> PropuestaClasificacion:
        if contiene_datos_personales(oculto.texto):
            raise ValueError(f"{derivacion_id}: el texto todavía contiene datos personales; no se procesa.")

        texto_insuficiente = contar_palabras_utiles(oculto.texto) < MIN_PALABRAS_UTILES
        if texto_insuficiente:
            return proponer_revision_por_texto_insuficiente(derivacion_id, oculto)

        if self.proveedor is None:
            return proponer_con_respaldo(derivacion_id, oculto, self.motivo_sin_ia)

        return self._proponer_con_ia(derivacion_id, oculto)

    def _proponer_con_ia(self, derivacion_id: str, oculto: TextoOculto) -> PropuestaClasificacion:
        consumo = Consumo(modelo=self.proveedor.modelo)
        errores_previos = []

        for _ in range(MAX_INTENTOS):
            inicio = time.perf_counter()
            try:
                respuesta_ia = self.proveedor.responder(oculto.texto, errores_previos)
            except ErrorDeAcceso:
                # Una key, un saldo o un modelo inválidos fallarían en todas las filas: se detiene la corrida.
                raise
            except ErrorDeIA as error:
                consumo.registrar_intento(inicio, error.respuesta)
                respaldo = proponer_con_respaldo(derivacion_id, oculto, error.motivo)
                return _con_consumo(respaldo, consumo)
            except Exception as error:
                consumo.registrar_intento(inicio)
                print(f"Aviso: el conector de IA falló ({type(error).__name__}); se usa el respaldo.", file=sys.stderr)
                respaldo = proponer_con_respaldo(derivacion_id, oculto, MOTIVO_ERROR_INESPERADO)
                return _con_consumo(respaldo, consumo)

            consumo.registrar_intento(inicio, respuesta_ia)
            propuesta_ia, errores = validar_respuesta(respuesta_ia.contenido, oculto)
            if not errores:
                propuesta = _armar_propuesta(derivacion_id, propuesta_ia)
                return _con_consumo(propuesta, consumo)

            consumo.errores_validacion.extend(errores)
            errores_previos = errores

        respaldo = proponer_con_respaldo(derivacion_id, oculto, MOTIVO_RESPUESTA_INVALIDA)
        return _con_consumo(respaldo, consumo)


def proponer_con_regla_simple(derivacion_id: str, oculto: TextoOculto) -> PropuestaClasificacion:
    propuesta_regla_simple = aplicar_regla_simple(oculto.texto)
    return PropuestaClasificacion(
        derivacion_id=derivacion_id,
        especialidad=propuesta_regla_simple.especialidad,
        urgencia=propuesta_regla_simple.urgencia,
        explicacion=explicar_regla_simple(propuesta_regla_simple),
        confianza="baja",
        origen="regla",
    )


def proponer_con_respaldo(derivacion_id: str, oculto: TextoOculto, motivo: str) -> PropuestaClasificacion:
    propuesta_regla_simple = aplicar_regla_simple(oculto.texto)

    # La regla no reconoce una Urgente dicha con otras palabras: lo que dejaría Regular lo revisa una persona.
    if propuesta_regla_simple.urgencia == REGULAR:
        urgencia = REVISION_HUMANA
        motivo_revision = MOTIVO_SIN_TERMINOS_URGENCIA
    else:
        urgencia = propuesta_regla_simple.urgencia
        motivo_revision = None

    return PropuestaClasificacion(
        derivacion_id=derivacion_id,
        especialidad=propuesta_regla_simple.especialidad,
        urgencia=urgencia,
        explicacion=explicar_regla_simple(propuesta_regla_simple, prefijo=f"Respaldo ({motivo})", urgencia=urgencia),
        confianza="baja",
        origen="respaldo",
        motivo_respaldo=motivo,
        motivo_revision=motivo_revision,
    )


def proponer_revision_por_texto_insuficiente(derivacion_id: str, oculto: TextoOculto) -> PropuestaClasificacion:
    inicio_del_texto = primeras_palabras(oculto.texto, 8)
    if inicio_del_texto:
        explicacion = f"Revisión humana: el texto «{inicio_del_texto}» no basta para proponer especialidad ni urgencia."
    else:
        explicacion = "Revisión humana: la derivación llegó vacía; no hay datos para proponer."

    return PropuestaClasificacion(
        derivacion_id=derivacion_id,
        especialidad="Otra",
        urgencia=REVISION_HUMANA,
        explicacion=explicacion,
        confianza="baja",
        origen="texto_insuficiente",
        motivo_revision=f"texto vacío o con menos de {MIN_PALABRAS_UTILES} palabras",
    )


def _armar_propuesta(derivacion_id: str, propuesta_ia: PropuestaIA) -> PropuestaClasificacion:
    motivo_duda = _motivo_duda(propuesta_ia)
    if motivo_duda:
        urgencia = REVISION_HUMANA
        motivo_revision = motivo_duda
        explicacion = _explicar_revision(motivo_duda, propuesta_ia)
    elif propuesta_ia.urgencia == REVISION_HUMANA:
        urgencia = REVISION_HUMANA
        motivo_revision = propuesta_ia.motivo_revision
        explicacion = propuesta_ia.explicacion
    else:
        urgencia = propuesta_ia.urgencia
        motivo_revision = None
        explicacion = propuesta_ia.explicacion

    return PropuestaClasificacion(
        derivacion_id=derivacion_id,
        especialidad=propuesta_ia.especialidad,
        urgencia=urgencia,
        explicacion=explicacion,
        confianza=propuesta_ia.confianza,
        origen="ia",
        motivo_revision=motivo_revision,
        urgencia_modelo=propuesta_ia.urgencia,
        citas=propuesta_ia.citas,
        signos_alarma_presentes=propuesta_ia.signos_alarma_presentes,
        signos_negados=propuesta_ia.signos_negados,
    )


def _motivo_duda(propuesta_ia: PropuestaIA) -> str | None:
    if propuesta_ia.urgencia == REVISION_HUMANA:
        return None

    if propuesta_ia.confianza == "baja":
        return MOTIVO_CONFIANZA_BAJA

    alarma_sin_urgente = bool(propuesta_ia.signos_alarma_presentes) and propuesta_ia.urgencia != URGENTE
    if alarma_sin_urgente:
        return MOTIVO_ALARMA_SIN_URGENTE

    return None


def _explicar_revision(motivo: str, propuesta_ia: PropuestaIA) -> str:
    inicio = f"Revisión humana por {motivo}; la IA propuso {propuesta_ia.urgencia} con"
    palabras_disponibles = max(MAX_PALABRAS_EXPLICACION - contar_palabras(inicio), 1)

    # La validación ya exigió que la explicación cite el texto entre comillas.
    primera_cita = citas_entre_comillas(propuesta_ia.explicacion)[0]
    cita_recortada = primeras_palabras(primera_cita, palabras_disponibles)
    return f"{inicio} «{cita_recortada}»."


def _con_consumo(propuesta: PropuestaClasificacion, consumo: Consumo) -> PropuestaClasificacion:
    return propuesta.model_copy(update=asdict(consumo))
