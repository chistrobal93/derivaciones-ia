from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from .texto import quitar_tildes_y_mayusculas

Especialidad = Literal["Cardiología", "Traumatología", "Dermatología", "Gastroenterología", "Salud mental", "Otra"]  # Literal: lista cerrada de valores
Urgencia = Literal["Urgente", "Preferente", "Regular", "Revisión humana"]
Confianza = Literal["alta", "media", "baja"]
Origen = Literal["ia", "respaldo", "regla", "texto_insuficiente"]

ESPECIALIDADES = get_args(Especialidad)  # get_args saca los valores del Literal como tupla
URGENCIAS = get_args(Urgencia)
CONFIANZAS = get_args(Confianza)
URGENTE, PREFERENTE, REGULAR, REVISION_HUMANA = URGENCIAS

COLUMNAS_SALIDA = ["derivacion_id", "especialidad", "urgencia", "explicacion", "confianza"]
MAX_PALABRAS_EXPLICACION = 30

OPCIONES_POR_CAMPO = {"especialidad": ESPECIALIDADES, "urgencia": URGENCIAS, "confianza": CONFIANZAS}


class PropuestaIA(BaseModel):
    model_config = ConfigDict(extra="forbid")  # rechaza campos que no estén en la clase

    citas: list[str] = Field(  # la descripción viaja en el JSON Schema que lee la IA
        description="De 1 a 3 fragmentos copiados tal cual del texto que sustentan la propuesta."
    )
    signos_alarma_presentes: list[str] = Field(
        description="Signos de la categoría Urgente de la guía que están presentes y no negados."
    )
    signos_negados: list[str] = Field(
        description="Síntomas que el texto menciona negados, por ejemplo «sin dolor de pecho»."
    )
    especialidad: Especialidad
    urgencia: Urgencia
    confianza: Confianza
    explicacion: str = Field(
        description="Hasta 30 palabras. Incluye entre «» al menos un fragmento copiado tal cual del texto."
    )
    motivo_revision: str | None = Field(description="Si la urgencia es «Revisión humana», por qué; si no, null.")

    # La salida estructurada no garantiza las mayúsculas de una lista cerrada, y algunos modelos omiten las tildes.
    @field_validator("especialidad", "urgencia", "confianza", mode="before")  # corre antes de validar el tipo
    @classmethod
    def usar_la_opcion_de_la_lista(cls, valor: object, info: ValidationInfo) -> object:
        if not isinstance(valor, str):
            return valor

        valor_simplificado = _simplificar(valor)
        for opcion in OPCIONES_POR_CAMPO[info.field_name]:
            if _simplificar(opcion) == valor_simplificado:
                return opcion

        return valor


def _simplificar(texto: str) -> str:
    return " ".join(quitar_tildes_y_mayusculas(texto).split())


class PropuestaClasificacion(BaseModel):
    derivacion_id: str
    especialidad: Especialidad
    urgencia: Urgencia
    explicacion: str
    confianza: Confianza
    origen: Origen
    motivo_respaldo: str | None = None
    motivo_revision: str | None = None
    urgencia_modelo: Urgencia | None = None
    citas: list[str] = []
    signos_alarma_presentes: list[str] = []
    signos_negados: list[str] = []
    modelo: str | None = None
    intentos: int = 0
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    costo_usd: float | None = None
    latencia_ms: int | None = None
    errores_validacion: list[str] = []
