import os

import pytest

from derivaciones.cli import cargar_entorno
from derivaciones.config import ErrorDeConfiguracion, leer_config


def test_por_defecto_usa_haiku_de_anthropic_y_sin_key_no_hay_ia():
    config = leer_config({})

    assert (config.proveedor, config.modelo, config.base_url) == ("anthropic", "claude-haiku-5-5", "https://api.anthropic.com")
    assert config.precios == (0.10, 0.50)
    assert not config.ia_configurada


def test_la_key_no_aparece_al_imprimir_la_configuracion():
    config = leer_config({"LLM_API_KEY": "sk-ant-secreta"})

    assert config.ia_configurada
    assert "sk-ant-secreta" not in repr(config)


def test_ollama_no_necesita_key_pero_si_modelo():
    config = leer_config({"LLM_PROVIDER": "ollama", "LLM_MODEL": "llama3.2"})

    assert config.ia_configurada
    assert config.base_url == "http://localhost:11434/v1"
    with pytest.raises(ErrorDeConfiguracion, match="Falta LLM_MODEL"):
        leer_config({"LLM_PROVIDER": "ollama"})


def test_compatible_exige_url_y_modelo():
    with pytest.raises(ErrorDeConfiguracion, match="Falta LLM_MODEL.*Falta LLM_BASE_URL"):
        leer_config({"LLM_PROVIDER": "compatible", "LLM_API_KEY": "k"})


def test_un_proveedor_desconocido_es_un_error_claro():
    with pytest.raises(ErrorDeConfiguracion, match="LLM_PROVIDER «otro» no existe"):
        leer_config({"LLM_PROVIDER": "otro"})


@pytest.mark.parametrize("proveedor", ["openai", "gemini"])
def test_una_key_de_anthropic_no_se_envia_a_otra_empresa(proveedor):
    with pytest.raises(ErrorDeConfiguracion, match="es una key de Anthropic"):
        leer_config({"LLM_PROVIDER": proveedor, "LLM_MODEL": "modelo", "LLM_API_KEY": "sk-ant-api03-prueba"})


def test_precios_tiempo_de_espera_y_tope_de_tokens_configurables():
    config = leer_config({
        "LLM_PRICE_INPUT_USD_MTOK": "1,5",
        "LLM_PRICE_OUTPUT_USD_MTOK": "3",
        "LLM_TIMEOUT_S": "30",
        "LLM_MAX_TOKENS": "2500",
    })

    assert (config.precios, config.timeout_s, config.max_tokens) == ((1.5, 3.0), 30.0, 2500)
    assert config.calcular_costo_usd(1_000_000, 1_000_000) == 4.5


def test_un_modelo_sin_precio_conocido_no_inventa_costo():
    config = leer_config({"LLM_MODEL": "claude-modelo-nuevo"})

    assert config.calcular_costo_usd(1000, 1000) is None


@pytest.mark.parametrize(
    "variables",
    [
        {"LLM_TIMEOUT_S": "rápido"},
        {"LLM_TIMEOUT_S": "0"},
        {"LLM_MAX_TOKENS": "2,5"},
        {"LLM_PRICE_INPUT_USD_MTOK": "-1", "LLM_PRICE_OUTPUT_USD_MTOK": "1"},
        {"LLM_PRICE_INPUT_USD_MTOK": "1"},
    ],
)
def test_valores_invalidos_son_errores_de_configuracion(variables):
    with pytest.raises(ErrorDeConfiguracion):
        leer_config(variables)


def test_cargar_entorno_lee_el_env_de_la_carpeta_sin_pisar_variables(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    (tmp_path / ".env").write_text("LLM_PROVIDER=ollama\nLLM_MODEL=modelo-del-env\n", encoding="utf-8")

    try:
        se_cargo = cargar_entorno(tmp_path)
        config = leer_config()
    finally:
        # load_dotenv escribe directo en os.environ, sin pasar por monkeypatch.
        os.environ.pop("LLM_MODEL", None)

    assert se_cargo
    assert (config.proveedor, config.modelo) == ("anthropic", "modelo-del-env")


def test_cargar_entorno_no_busca_en_carpetas_superiores(tmp_path, monkeypatch):
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED")
    (tmp_path / ".env").write_text("LLM_MODEL=de-la-carpeta-superior\n", encoding="utf-8")
    subcarpeta = tmp_path / "proyecto"
    subcarpeta.mkdir()

    assert not cargar_entorno(subcarpeta)


def test_python_dotenv_disabled_desactiva_la_lectura(tmp_path):
    (tmp_path / ".env").write_text("LLM_MODEL=no-debe-leerse\n", encoding="utf-8")

    assert not cargar_entorno(tmp_path)
