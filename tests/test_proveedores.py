import json

import anthropic
import httpx2
import openai
import pytest
from conftest import DATOS_PERSONALES, TEXTO_URGENTE, leer_textos, respuesta_valida

from derivaciones import proveedores
from derivaciones.clasificador import Clasificador
from derivaciones.config import leer_config
from derivaciones.privacidad import ocultar_datos_personales
from derivaciones.prompt import PROMPT_SISTEMA
from derivaciones.proveedores import (
    BETA_FALLBACK,
    MOTIVO_RECHAZO,
    MOTIVO_RESPUESTA_CORTADA,
    MOTIVO_SIN_RESPUESTA,
    ErrorDeAcceso,
    ProveedorAnthropic,
    ProveedorCompatibleOpenAI,
    crear_proveedor,
)

OCULTO = ocultar_datos_personales(TEXTO_URGENTE)


class ServidorFalso:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.peticiones = []

    def __call__(self, peticion: httpx2.Request) -> httpx2.Response:
        self.peticiones.append(peticion)
        siguiente = self.respuestas.pop(0)
        if isinstance(siguiente, Exception):
            raise siguiente

        codigo, cuerpo = siguiente
        return httpx2.Response(codigo, json=cuerpo)

    def cuerpos(self) -> list[dict]:
        return [json.loads(peticion.content) for peticion in self.peticiones]


def respuesta_de_anthropic(contenido=None, stop_reason="end_turn", modelo="claude-haiku-5-5", **extra):
    bloques = [{"type": "thinking", "thinking": "", "signature": "firma"}]
    if contenido is not None:
        bloques.append({"type": "text", "text": contenido})

    cuerpo = {
        "id": "msg_prueba",
        "type": "message",
        "role": "assistant",
        "model": modelo,
        "content": bloques,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1200, "output_tokens": 300},
        **extra,
    }
    return 200, cuerpo


def respuesta_de_openai(contenido=None, finish_reason="stop", refusal=None):
    mensaje = {"role": "assistant", "content": contenido, "refusal": refusal}
    cuerpo = {
        "id": "chatcmpl-prueba",
        "object": "chat.completion",
        "created": 0,
        "model": "modelo-prueba",
        "choices": [{"index": 0, "finish_reason": finish_reason, "message": mensaje}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200},
    }
    return 200, cuerpo


def error_http(codigo, mensaje):
    return codigo, {"type": "error", "error": {"type": "error_de_prueba", "message": mensaje}}


def proveedor_anthropic(servidor, **variables):
    config = leer_config({"LLM_API_KEY": "sk-prueba", **variables})
    cliente_http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(servidor))
    return ProveedorAnthropic(config, http_client=cliente_http)


def proveedor_compatible(servidor, **variables):
    config = leer_config({"LLM_MODEL": "modelo-prueba", **variables})
    cliente_http = openai.DefaultHttpxClient(transport=httpx2.MockTransport(servidor))
    return ProveedorCompatibleOpenAI(config, http_client=cliente_http)


def test_crear_proveedor_elige_el_conector_segun_la_configuracion():
    sin_key = crear_proveedor(leer_config({}))
    con_anthropic = crear_proveedor(leer_config({"LLM_API_KEY": "sk-ant-prueba"}))
    con_ollama = crear_proveedor(leer_config({"LLM_PROVIDER": "ollama", "LLM_MODEL": "llama3.2"}))

    assert sin_key is None
    assert isinstance(con_anthropic, ProveedorAnthropic)
    assert isinstance(con_ollama, ProveedorCompatibleOpenAI)


def test_anthropic_envia_el_prompt_el_esquema_y_el_texto_oculto():
    servidor = ServidorFalso(respuesta_de_anthropic(respuesta_valida()))

    propuesta = Clasificador(proveedor_anthropic(servidor)).proponer("DER-1", OCULTO)

    [peticion] = servidor.peticiones
    [cuerpo] = servidor.cuerpos()
    assert str(peticion.url) == "https://api.anthropic.com/v1/messages"
    assert peticion.headers["authorization"] == "Bearer sk-prueba"
    assert (cuerpo["model"], cuerpo["max_tokens"], cuerpo["system"]) == ("claude-haiku-5-5", 8000, PROMPT_SISTEMA)
    assert cuerpo["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert cuerpo["messages"] == [{"role": "user", "content": f"<derivacion>\n{TEXTO_URGENTE}\n</derivacion>"}]
    assert "fallbacks" not in cuerpo
    assert (propuesta.origen, propuesta.modelo, propuesta.tokens_entrada, propuesta.tokens_salida) == (
        "ia", "claude-haiku-5-5", 1200, 300
    )
    assert propuesta.costo_usd == pytest.approx((1200 * 0.10 + 300 * 0.50) / 1_000_000)


def test_anthropic_con_opus_pide_el_fallback_y_suma_los_tokens_de_cada_intento():
    uso = {
        "input_tokens": 1000,
        "output_tokens": 250,
        "iterations": [
            {"type": "message", "model": "claude-opus-5-5", "input_tokens": 1000, "output_tokens": 0},
            {"type": "fallback_message", "model": "claude-opus-4-8", "input_tokens": 1000, "output_tokens": 250},
        ],
    }
    servidor = ServidorFalso(respuesta_de_anthropic(respuesta_valida(), modelo="claude-opus-4-8", usage=uso))

    propuesta = Clasificador(proveedor_anthropic(servidor, LLM_MODEL="claude-opus-5-5")).proponer("DER-1", OCULTO)

    [peticion] = servidor.peticiones
    assert servidor.cuerpos()[0]["fallbacks"] == "default"
    assert BETA_FALLBACK in peticion.headers["anthropic-beta"]
    assert (propuesta.modelo, propuesta.tokens_entrada, propuesta.tokens_salida) == ("claude-opus-4-8", 2000, 250)


@pytest.mark.parametrize(
    ("respuesta_del_servidor", "motivo"),
    [
        (respuesta_de_anthropic(stop_reason="refusal", stop_details={"type": "refusal"}), MOTIVO_RECHAZO),
        (respuesta_de_anthropic('{"citas": ["dolor', stop_reason="max_tokens"), MOTIVO_RESPUESTA_CORTADA),
    ],
)
def test_anthropic_un_rechazo_o_una_respuesta_cortada_pasan_al_respaldo_sin_reintentar(respuesta_del_servidor, motivo):
    servidor = ServidorFalso(respuesta_del_servidor)

    propuesta = Clasificador(proveedor_anthropic(servidor)).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo) == ("respaldo", motivo)
    assert (len(servidor.peticiones), propuesta.tokens_entrada) == (1, 1200)


@pytest.mark.parametrize("falla", [httpx2.ConnectError("sin red"), error_http(429, "demasiadas peticiones")])
def test_anthropic_sin_conexion_o_con_limite_de_uso_pasa_al_respaldo(falla, monkeypatch):
    monkeypatch.setattr(proveedores, "REINTENTOS_DEL_SDK", 0)
    servidor = ServidorFalso(falla)

    propuesta = Clasificador(proveedor_anthropic(servidor)).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo) == ("respaldo", MOTIVO_SIN_RESPUESTA)


def test_un_error_de_acceso_muestra_el_mensaje_del_servicio():
    servidor = ServidorFalso(error_http(401, "key inválida"))

    with pytest.raises(ErrorDeAcceso, match=r"HTTP 401\): key inválida"):
        Clasificador(proveedor_anthropic(servidor)).proponer("DER-1", OCULTO)


def test_el_mensaje_de_error_no_muestra_la_key():
    servidor = ServidorFalso(error_http(401, "Incorrect API key provided: sk-prueba."))
    proveedor = proveedor_compatible(servidor, LLM_PROVIDER="openai", LLM_API_KEY="sk-prueba")

    with pytest.raises(ErrorDeAcceso) as error:
        Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert "sk-prueba" not in str(error.value)
    assert "***" in str(error.value)


@pytest.mark.parametrize("derivacion_id", DATOS_PERSONALES)
def test_ningun_dato_personal_viaja_en_las_peticiones_http(derivacion_id):
    oculto = ocultar_datos_personales(leer_textos()[derivacion_id])
    servidor = ServidorFalso(respuesta_de_anthropic("no es json"), respuesta_de_anthropic("tampoco"))

    Clasificador(proveedor_anthropic(servidor)).proponer(derivacion_id, oculto)

    assert len(servidor.peticiones) == 2
    for peticion in servidor.peticiones:
        contenido_enviado = peticion.content.decode("utf-8")
        for valor in DATOS_PERSONALES[derivacion_id]:
            valor_escapado_en_json = json.dumps(valor)[1:-1]
            assert valor not in contenido_enviado
            assert valor_escapado_en_json not in contenido_enviado


def test_compatible_openai_envia_el_esquema_estricto_y_el_tope_de_openai():
    servidor = ServidorFalso(respuesta_de_openai(respuesta_valida()))
    proveedor = proveedor_compatible(servidor, LLM_PROVIDER="openai", LLM_API_KEY="sk-prueba")

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    [peticion] = servidor.peticiones
    [cuerpo] = servidor.cuerpos()
    assert str(peticion.url) == "https://api.openai.com/v1/chat/completions"
    assert cuerpo["messages"][0] == {"role": "system", "content": PROMPT_SISTEMA}
    assert cuerpo["response_format"]["json_schema"]["strict"] is True
    assert cuerpo["max_completion_tokens"] == 8000
    assert "max_tokens" not in cuerpo
    assert (propuesta.origen, propuesta.modelo, propuesta.costo_usd) == ("ia", "modelo-prueba", None)


@pytest.mark.parametrize(
    ("proveedor", "url"),
    [
        ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"),
        ("ollama", "http://localhost:11434/v1/chat/completions"),
    ],
)
def test_compatible_openai_usa_la_url_de_cada_proveedor(proveedor, url):
    servidor = ServidorFalso(respuesta_de_openai(respuesta_valida()))

    Clasificador(proveedor_compatible(servidor, LLM_PROVIDER=proveedor, LLM_API_KEY="k")).proponer("DER-1", OCULTO)

    [peticion] = servidor.peticiones
    assert str(peticion.url) == url
    assert servidor.cuerpos()[0]["max_tokens"] == 8000


def test_ollama_funciona_sin_key():
    servidor = ServidorFalso(respuesta_de_openai(respuesta_valida()))

    propuesta = Clasificador(proveedor_compatible(servidor, LLM_PROVIDER="ollama")).proponer("DER-1", OCULTO)

    assert servidor.peticiones[0].headers["authorization"] == "Bearer no-requerida"
    assert propuesta.origen == "ia"


@pytest.mark.parametrize(
    ("respuesta_del_servidor", "motivo"),
    [
        (respuesta_de_openai(refusal="No puedo ayudar con eso."), MOTIVO_RECHAZO),
        (respuesta_de_openai('{"citas": [', finish_reason="length"), MOTIVO_RESPUESTA_CORTADA),
    ],
)
def test_compatible_openai_un_rechazo_o_una_respuesta_cortada_pasan_al_respaldo(respuesta_del_servidor, motivo):
    servidor = ServidorFalso(respuesta_del_servidor)
    proveedor = proveedor_compatible(servidor, LLM_PROVIDER="openai", LLM_API_KEY="k")

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo) == ("respaldo", motivo)


def test_compatible_openai_sin_conexion_pasa_al_respaldo(monkeypatch):
    monkeypatch.setattr(proveedores, "REINTENTOS_DEL_SDK", 0)
    servidor = ServidorFalso(httpx2.ConnectError("sin red"))

    propuesta = Clasificador(proveedor_compatible(servidor, LLM_PROVIDER="ollama")).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo) == ("respaldo", MOTIVO_SIN_RESPUESTA)
