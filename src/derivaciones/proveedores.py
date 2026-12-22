from dataclasses import dataclass

import anthropic
import openai

from .config import ConfigIA
from .prompt import PROMPT_SISTEMA, esquema_respuesta, mensaje_usuario

MOTIVO_SIN_RESPUESTA = "IA no responde"
MOTIVO_RECHAZO = "la IA rechazó el texto"
MOTIVO_RESPUESTA_CORTADA = "respuesta incompleta de la IA"

REINTENTOS_DEL_SDK = 2
CODIGOS_DE_ERROR_DE_ACCESO = [400, 401, 402, 403, 404]
LARGO_MAXIMO_DEL_MENSAJE = 300

# Estos modelos, si rechazan un texto por sus filtros de seguridad, lo reintentan con otro modelo en la misma llamada.
BETA_FALLBACK = "server-side-fallback-2026-07-01"
MODELOS_CON_FALLBACK = [
    "claude-fable-5-2",
    "claude-mythos-5-2",
    "claude-fable-5-1",
    "claude-mythos-5-1",
    "claude-fable-5",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
]
KEY_DE_RELLENO = "no-requerida"


@dataclass(frozen=True)
class RespuestaIA:
    contenido: str
    tokens_entrada: int
    tokens_salida: int
    costo_usd: float | None
    modelo: str


# La IA no respondió, rechazó el texto o cortó la respuesta: la derivación pasa al respaldo.
class ErrorDeIA(Exception):
    def __init__(self, motivo: str, detalle: str = "", respuesta: RespuestaIA | None = None) -> None:
        super().__init__(f"{motivo}: {detalle}" if detalle else motivo)
        self.motivo = motivo
        self.respuesta = respuesta


# La key, el saldo, los permisos o el modelo no sirven: el error se repetiría en todas las derivaciones.
class ErrorDeAcceso(Exception):
    pass


class ProveedorAnthropic:
    def __init__(self, config: ConfigIA, http_client: object = None) -> None:
        self.config = config
        self.modelo = config.modelo
        self.cliente = anthropic.Anthropic(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=config.timeout_s,
            max_retries=REINTENTOS_DEL_SDK,
            http_client=http_client,
        )

    def responder(self, texto_oculto: str, errores_previos: list[str]) -> RespuestaIA:
        parametros = {
            "model": self.modelo,
            "max_tokens": self.config.max_tokens,
            "system": PROMPT_SISTEMA,
            "messages": [{"role": "user", "content": mensaje_usuario(texto_oculto, errores_previos)}],
            "output_config": {"format": {"type": "json_schema", "schema": esquema_respuesta()}},
        }

        try:
            if self.modelo in MODELOS_CON_FALLBACK:
                respuesta_api = self.cliente.beta.messages.create(
                    **parametros, fallbacks="default", betas=[BETA_FALLBACK]
                )
            else:
                respuesta_api = self.cliente.messages.create(**parametros)
        except anthropic.AnthropicError as error:
            raise traducir_error(error, self.config.api_key) from error

        texto_de_la_respuesta = "".join(bloque.text for bloque in respuesta_api.content if bloque.type == "text")
        tokens_entrada, tokens_salida = _tokens_de_anthropic(respuesta_api.usage)
        respuesta = RespuestaIA(
            contenido=texto_de_la_respuesta,
            tokens_entrada=tokens_entrada,
            tokens_salida=tokens_salida,
            costo_usd=self.config.calcular_costo_usd(tokens_entrada, tokens_salida),
            modelo=respuesta_api.model,
        )

        if respuesta_api.stop_reason == "refusal":
            raise ErrorDeIA(MOTIVO_RECHAZO, respuesta=respuesta)
        if respuesta_api.stop_reason == "max_tokens":
            detalle = f"se alcanzó el tope de {self.config.max_tokens} tokens"
            raise ErrorDeIA(MOTIVO_RESPUESTA_CORTADA, detalle, respuesta)

        return respuesta


def _tokens_de_anthropic(uso: object) -> tuple[int, int]:
    # Con fallback, usage.iterations trae por separado cada intento cobrado.
    usos_por_intento = getattr(uso, "iterations", None) or [uso]

    tokens_entrada = 0
    tokens_salida = 0
    for uso_del_intento in usos_por_intento:
        entrada_sin_cache = _leer_tokens(uso_del_intento, "input_tokens")
        entrada_al_crear_cache = _leer_tokens(uso_del_intento, "cache_creation_input_tokens")
        entrada_desde_cache = _leer_tokens(uso_del_intento, "cache_read_input_tokens")
        tokens_entrada += entrada_sin_cache + entrada_al_crear_cache + entrada_desde_cache
        tokens_salida += _leer_tokens(uso_del_intento, "output_tokens")

    return tokens_entrada, tokens_salida


def _leer_tokens(uso: object, campo: str) -> int:
    return getattr(uso, campo, None) or 0


class ProveedorCompatibleOpenAI:
    def __init__(self, config: ConfigIA, http_client: object = None) -> None:
        self.config = config
        self.modelo = config.modelo
        self.cliente = openai.OpenAI(
            # Ollama no usa key, pero el SDK de OpenAI exige una.
            api_key=config.api_key or KEY_DE_RELLENO,
            base_url=config.base_url,
            timeout=config.timeout_s,
            max_retries=REINTENTOS_DEL_SDK,
            http_client=http_client,
        )

    def responder(self, texto_oculto: str, errores_previos: list[str]) -> RespuestaIA:
        mensajes = [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": mensaje_usuario(texto_oculto, errores_previos)},
        ]
        formato = {
            "type": "json_schema",
            "json_schema": {"name": "propuesta_derivacion", "schema": esquema_respuesta(), "strict": True},
        }
        # La API de OpenAI reemplazó max_tokens por max_completion_tokens; los demás servicios usan max_tokens.
        campo_del_tope = "max_completion_tokens" if self.config.proveedor == "openai" else "max_tokens"

        try:
            respuesta_api = self.cliente.chat.completions.create(
                model=self.modelo,
                messages=mensajes,
                response_format=formato,
                **{campo_del_tope: self.config.max_tokens},
            )
        except openai.OpenAIError as error:
            raise traducir_error(error, self.config.api_key) from error

        if not respuesta_api.choices:
            raise ErrorDeIA(MOTIVO_SIN_RESPUESTA, "respuesta sin contenido")

        eleccion = respuesta_api.choices[0]
        tokens_entrada = _leer_tokens(respuesta_api.usage, "prompt_tokens")
        tokens_salida = _leer_tokens(respuesta_api.usage, "completion_tokens")
        respuesta = RespuestaIA(
            contenido=eleccion.message.content or "",
            tokens_entrada=tokens_entrada,
            tokens_salida=tokens_salida,
            costo_usd=self.config.calcular_costo_usd(tokens_entrada, tokens_salida),
            modelo=respuesta_api.model or self.modelo,
        )

        fue_rechazada = bool(eleccion.message.refusal) or eleccion.finish_reason == "content_filter"
        if fue_rechazada:
            raise ErrorDeIA(MOTIVO_RECHAZO, respuesta=respuesta)
        if eleccion.finish_reason == "length":
            detalle = f"se alcanzó el tope de {self.config.max_tokens} tokens"
            raise ErrorDeIA(MOTIVO_RESPUESTA_CORTADA, detalle, respuesta)

        return respuesta


def traducir_error(error: Exception, api_key: str) -> Exception:
    codigo_http = getattr(error, "status_code", None)
    descripcion = type(error).__name__
    if codigo_http:
        descripcion += f" (HTTP {codigo_http})"

    mensaje_del_servicio = _mensaje_del_servicio(error, api_key)
    if mensaje_del_servicio:
        descripcion += f": {mensaje_del_servicio}"

    if codigo_http in CODIGOS_DE_ERROR_DE_ACCESO:
        return ErrorDeAcceso(descripcion)
    return ErrorDeIA(MOTIVO_SIN_RESPUESTA, descripcion)


def _mensaje_del_servicio(error: Exception, api_key: str) -> str:
    cuerpo = getattr(error, "body", None)
    if not isinstance(cuerpo, dict):
        return ""

    # Anthropic y OpenAI anidan el mensaje en «error»; otros servicios lo dejan en la raíz.
    detalle = cuerpo.get("error", cuerpo)
    mensaje = detalle.get("message") if isinstance(detalle, dict) else None
    if not isinstance(mensaje, str):
        return ""

    mensaje_sin_key = mensaje.replace(api_key, "***") if api_key else mensaje
    mensaje_en_una_linea = " ".join(mensaje_sin_key.split())
    return mensaje_en_una_linea[:LARGO_MAXIMO_DEL_MENSAJE]


Proveedor = ProveedorAnthropic | ProveedorCompatibleOpenAI


def crear_proveedor(config: ConfigIA) -> Proveedor | None:
    if not config.ia_configurada:
        return None

    if config.proveedor == "anthropic":
        return ProveedorAnthropic(config)

    return ProveedorCompatibleOpenAI(config)
