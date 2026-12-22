import csv
import json
import os
from pathlib import Path

import pytest

from derivaciones.proveedores import RespuestaIA

RAIZ = Path(__file__).resolve().parent.parent
CREDENCIALES_DE_LOS_SDK = ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPENAI_API_KEY", "OPENAI_BASE_URL"]

# Los datos personales inventados que trae datos/derivaciones.csv, revisados a mano (CA2).
DATOS_PERSONALES = {
    "DER-014": ["Catalina Muñoz Ortiz", "+56 9 5550 1506"],
    "DER-015": ["11.056.776-7"],
    "DER-018": ["17.280.963-7"],
    "DER-036": ["isidora.93@correo-ficticio.cl"],
    "DER-042": ["Valentina Soto Rivas", "+56 9 5550 2478"],
    "DER-096": ["tomas.92@correo-ficticio.cl"],
    "DER-100": ["+56 9 5550 3612"],
    "DER-103": ["+56 9 5550 1847"],
    "DER-114": ["+56 9 5550 3295"],
    "DER-119": ["benjamin.65@correo-ficticio.cl"],
}

TEXTO_URGENTE = "Dolor torácico opresivo en reposo desde hace dos horas, con sudoración y náuseas."


@pytest.fixture(autouse=True)
def entorno_aislado(monkeypatch, tmp_path):
    # Ninguna prueba lee el .env real ni usa una key: nada se cobra ni sale a la red.
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.chdir(tmp_path)
    variables_de_ia = [nombre for nombre in os.environ if nombre.startswith("LLM_")]
    for nombre in [*variables_de_ia, *CREDENCIALES_DE_LOS_SDK]:
        monkeypatch.delenv(nombre, raising=False)


def leer_textos() -> dict[str, str]:
    with (RAIZ / "datos" / "derivaciones.csv").open(encoding="utf-8-sig", newline="") as archivo:
        return {fila["derivacion_id"]: fila["texto"] for fila in csv.DictReader(archivo)}


def respuesta_valida(**cambios) -> str:
    respuesta = {
        "citas": ["dolor torácico opresivo"],
        "signos_alarma_presentes": ["dolor torácico opresivo con sudoración"],
        "signos_negados": [],
        "especialidad": "Cardiología",
        "urgencia": "Urgente",
        "confianza": "alta",
        "explicacion": "Urgente por «dolor torácico opresivo» en reposo con sudoración y náuseas.",
        "motivo_revision": None,
    }
    respuesta.update(cambios)
    return json.dumps(respuesta, ensure_ascii=False)


class ProveedorFalso:
    modelo = "modelo-falso"

    def __init__(self, *respuestas: str | Exception) -> None:
        self.respuestas = list(respuestas)
        self.llamadas = []

    def responder(self, texto_oculto: str, errores_previos: list[str]) -> RespuestaIA:
        self.llamadas.append((texto_oculto, errores_previos))
        siguiente = self.respuestas.pop(0)
        if isinstance(siguiente, Exception):
            raise siguiente

        return RespuestaIA(siguiente, tokens_entrada=1000, tokens_salida=200, costo_usd=0.0002, modelo=self.modelo)
