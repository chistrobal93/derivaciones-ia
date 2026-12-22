import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field

URL_POR_PROVEEDOR = {
    "anthropic": "https://api.anthropic.com",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "ollama": "http://localhost:11434/v1",
    "compatible": "",
}
MODELO_POR_DEFECTO = "claude-haiku-5-5"
PROVEEDORES_SIN_KEY = ["ollama"]
PROVEEDORES_DE_OTRAS_EMPRESAS = ["openai", "gemini"]
PREFIJO_KEY_ANTHROPIC = "sk-ant-"

# US$ por millón de tokens de entrada y de salida, según la documentación de Anthropic de diciembre de 2026.
PRECIOS_POR_MODELO = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
TIMEOUT_S_POR_DEFECTO = 60.0
MAX_TOKENS_POR_DEFECTO = 8000


class ErrorDeConfiguracion(ValueError):
    pass


@dataclass(frozen=True)
class ConfigIA:
    proveedor: str
    api_key: str = field(repr=False)
    modelo: str
    base_url: str
    precios: tuple[float, float] | None
    timeout_s: float
    max_tokens: int

    @property
    def ia_configurada(self) -> bool:
        return bool(self.api_key) or self.proveedor in PROVEEDORES_SIN_KEY

    def calcular_costo_usd(self, tokens_entrada: int, tokens_salida: int) -> float | None:
        if self.precios is None:
            return None

        precio_entrada, precio_salida = self.precios
        return (tokens_entrada * precio_entrada + tokens_salida * precio_salida) / 1_000_000


def leer_config(entorno: Mapping[str, str] | None = None) -> ConfigIA:
    entorno = os.environ if entorno is None else entorno

    proveedor = _leer_texto(entorno, "LLM_PROVIDER").lower() or "anthropic"
    if proveedor not in URL_POR_PROVEEDOR:
        proveedores_validos = ", ".join(URL_POR_PROVEEDOR)
        raise ErrorDeConfiguracion(f"LLM_PROVIDER «{proveedor}» no existe; usa uno de: {proveedores_validos}.")

    modelo_por_defecto = MODELO_POR_DEFECTO if proveedor == "anthropic" else ""
    modelo = _leer_texto(entorno, "LLM_MODEL") or modelo_por_defecto
    config = ConfigIA(
        proveedor=proveedor,
        api_key=_leer_texto(entorno, "LLM_API_KEY"),
        modelo=modelo,
        base_url=_leer_texto(entorno, "LLM_BASE_URL") or URL_POR_PROVEEDOR[proveedor],
        precios=_leer_precios(entorno, modelo),
        timeout_s=_leer_timeout(entorno),
        max_tokens=_leer_max_tokens(entorno),
    )

    if config.ia_configurada:
        _validar_configuracion(config)

    return config


def _validar_configuracion(config: ConfigIA) -> None:
    problemas = []
    if not config.modelo:
        problemas.append(f"Falta LLM_MODEL: el proveedor «{config.proveedor}» no tiene modelo por defecto.")
    if not config.base_url:
        problemas.append(f"Falta LLM_BASE_URL: el proveedor «{config.proveedor}» no tiene URL por defecto.")

    # Una key de Anthropic no debe viajar a OpenAI ni a Google por un LLM_PROVIDER equivocado.
    es_key_de_anthropic = config.api_key.startswith(PREFIJO_KEY_ANTHROPIC)
    va_a_otra_empresa = config.proveedor in PROVEEDORES_DE_OTRAS_EMPRESAS
    if es_key_de_anthropic and va_a_otra_empresa:
        problemas.append(
            f"LLM_API_KEY es una key de Anthropic, pero LLM_PROVIDER es «{config.proveedor}»; "
            "usa LLM_PROVIDER=anthropic."
        )

    if problemas:
        raise ErrorDeConfiguracion(" ".join(problemas))


def _leer_texto(entorno: Mapping[str, str], nombre: str) -> str:
    return entorno.get(nombre, "").strip()


def _leer_numero(entorno: Mapping[str, str], nombre: str) -> float | None:
    texto = _leer_texto(entorno, nombre)
    if not texto:
        return None

    try:
        numero = float(texto.replace(",", "."))
    except ValueError:
        raise ErrorDeConfiguracion(f"{nombre} debe ser un número, no «{texto}».") from None

    es_numero_valido = math.isfinite(numero) and numero >= 0
    if not es_numero_valido:
        raise ErrorDeConfiguracion(f"{nombre} debe ser un número mayor o igual a 0, no «{texto}».")

    return numero


def _leer_precios(entorno: Mapping[str, str], modelo: str) -> tuple[float, float] | None:
    precio_entrada = _leer_numero(entorno, "LLM_PRICE_INPUT_USD_MTOK")
    precio_salida = _leer_numero(entorno, "LLM_PRICE_OUTPUT_USD_MTOK")

    sin_precios_propios = precio_entrada is None and precio_salida is None
    if sin_precios_propios:
        return PRECIOS_POR_MODELO.get(modelo)

    falta_un_precio = precio_entrada is None or precio_salida is None
    if falta_un_precio:
        raise ErrorDeConfiguracion(
            "Indica los dos precios, LLM_PRICE_INPUT_USD_MTOK y LLM_PRICE_OUTPUT_USD_MTOK, o ninguno."
        )

    return precio_entrada, precio_salida


def _leer_timeout(entorno: Mapping[str, str]) -> float:
    timeout_s = _leer_numero(entorno, "LLM_TIMEOUT_S")
    if timeout_s is None:
        return TIMEOUT_S_POR_DEFECTO

    if timeout_s == 0:
        raise ErrorDeConfiguracion("LLM_TIMEOUT_S debe ser mayor que 0.")

    return timeout_s


def _leer_max_tokens(entorno: Mapping[str, str]) -> int:
    max_tokens = _leer_numero(entorno, "LLM_MAX_TOKENS")
    if max_tokens is None:
        return MAX_TOKENS_POR_DEFECTO

    es_entero_positivo = max_tokens > 0 and max_tokens.is_integer()
    if not es_entero_positivo:
        texto = _leer_texto(entorno, "LLM_MAX_TOKENS")
        raise ErrorDeConfiguracion(f"LLM_MAX_TOKENS debe ser un entero mayor que 0, no «{texto}».")

    return int(max_tokens)
