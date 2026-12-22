import re

from pydantic import ValidationError

from .modelos import MAX_PALABRAS_EXPLICACION, PropuestaIA
from .privacidad import TextoOculto, contiene_datos_personales, ocultar_datos_personales
from .texto import contar_palabras, quitar_tildes_y_mayusculas

CITA_ENTRE_COMILLAS = re.compile(r"[«“\"]([^«»“”\"]+)[»”\"]")
BORDES_DE_CITA = " \t\r\n.,;:¡!¿?()'\"«»“”"
LARGO_MINIMO_DE_CITA = 3
MAX_ERRORES_DE_ESQUEMA = 5


def validar_respuesta(contenido: str, oculto: TextoOculto) -> tuple[PropuestaIA | None, list[str]]:
    try:
        propuesta_ia = PropuestaIA.model_validate_json(contenido)
    except ValidationError as error:
        errores_de_esquema = _errores_de_esquema(error)
        return None, _sin_datos_personales(errores_de_esquema)

    errores_de_contenido = _errores_de_contenido(propuesta_ia, oculto)
    return propuesta_ia, _sin_datos_personales(errores_de_contenido)


def _errores_de_esquema(error: ValidationError) -> list[str]:
    errores = []
    for detalle in error.errors()[:MAX_ERRORES_DE_ESQUEMA]:
        campo = ".".join(str(parte) for parte in detalle["loc"]) or "respuesta"
        errores.append(f"Campo «{campo}»: {detalle['msg']}")
    return errores


def _errores_de_contenido(propuesta_ia: PropuestaIA, oculto: TextoOculto) -> list[str]:
    errores = []

    cantidad_de_palabras = contar_palabras(propuesta_ia.explicacion)
    if cantidad_de_palabras == 0:
        errores.append("La explicación está vacía.")
    elif cantidad_de_palabras > MAX_PALABRAS_EXPLICACION:
        errores.append(f"La explicación tiene {cantidad_de_palabras} palabras; el máximo es {MAX_PALABRAS_EXPLICACION}.")

    citas_de_la_explicacion = citas_entre_comillas(propuesta_ia.explicacion)
    explicacion_cita_el_texto = any(aparece_en_el_texto(cita, oculto.texto) for cita in citas_de_la_explicacion)
    if not explicacion_cita_el_texto:
        errores.append("La explicación debe incluir entre «» al menos un fragmento copiado tal cual del texto.")

    if not propuesta_ia.citas:
        errores.append("El campo «citas» debe traer al menos un fragmento del texto.")

    citas_inventadas = [cita for cita in propuesta_ia.citas if not aparece_en_el_texto(cita, oculto.texto)]
    if citas_inventadas:
        lista_de_citas = "; ".join(f"«{cita}»" for cita in citas_inventadas[:3])
        errores.append(f"Estas citas no aparecen tal cual en el texto: {lista_de_citas}")

    textos_de_la_respuesta = [
        propuesta_ia.explicacion,
        propuesta_ia.motivo_revision or "",
        *propuesta_ia.citas,
        *propuesta_ia.signos_alarma_presentes,
        *propuesta_ia.signos_negados,
    ]
    trae_datos_personales = any(
        contiene_datos_personales(texto, oculto.datos_originales) for texto in textos_de_la_respuesta
    )
    if trae_datos_personales:
        errores.append(
            "La respuesta contiene un posible dato personal (teléfono, correo, RUT o nombre); no lo incluyas."
        )

    return errores


def _sin_datos_personales(errores: list[str]) -> list[str]:
    # Los errores citan lo que escribió la IA y se le reenvían en el reintento: se ocultan por si traen un dato.
    return [ocultar_datos_personales(error).texto for error in errores]


def citas_entre_comillas(texto: str) -> list[str]:
    return CITA_ENTRE_COMILLAS.findall(texto)


def aparece_en_el_texto(cita: str, texto: str) -> bool:
    cita_simplificada = _simplificar(cita)
    cita_suficiente = len(cita_simplificada) >= LARGO_MINIMO_DE_CITA
    return cita_suficiente and cita_simplificada in _simplificar(texto)


def _simplificar(texto: str) -> str:
    return " ".join(quitar_tildes_y_mayusculas(texto).split()).strip(BORDES_DE_CITA)
