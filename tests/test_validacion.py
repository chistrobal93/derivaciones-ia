from conftest import TEXTO_URGENTE, respuesta_valida

from derivaciones.privacidad import ocultar_datos_personales
from derivaciones.validacion import validar_respuesta

OCULTO = ocultar_datos_personales(TEXTO_URGENTE)


def test_una_respuesta_valida_no_tiene_errores():
    propuesta_ia, errores = validar_respuesta(respuesta_valida(), OCULTO)

    assert propuesta_ia.urgencia == "Urgente"
    assert errores == []


def test_rechaza_una_explicacion_de_mas_de_30_palabras():
    explicacion = "Urgente por «dolor torácico opresivo»" + " y además" * 15

    _, errores = validar_respuesta(respuesta_valida(explicacion=explicacion), OCULTO)

    assert errores == ["La explicación tiene 35 palabras; el máximo es 30."]


def test_exige_citar_el_texto_tal_cual():
    contenido = respuesta_valida(explicacion="Urgente por «dolor abdominal».", citas=["dolor de cabeza"])

    _, errores = validar_respuesta(contenido, OCULTO)

    assert errores == [
        "La explicación debe incluir entre «» al menos un fragmento copiado tal cual del texto.",
        "Estas citas no aparecen tal cual en el texto: «dolor de cabeza»",
    ]


def test_acepta_citas_con_otras_mayusculas_tildes_y_espacios():
    _, errores = validar_respuesta(respuesta_valida(citas=["DOLOR  toracico opresivo."]), OCULTO)

    assert errores == []


def test_rechaza_una_respuesta_con_datos_personales():
    contenido = respuesta_valida(motivo_revision="Llamar al +56 9 5550 1506.")

    _, errores = validar_respuesta(contenido, OCULTO)

    error_esperado = "La respuesta contiene un posible dato personal (teléfono, correo, RUT o nombre); no lo incluyas."
    assert errores == [error_esperado]


def test_una_especialidad_fuera_de_la_lista_es_un_error_de_esquema():
    propuesta_ia, errores = validar_respuesta(respuesta_valida(especialidad="Neurología"), OCULTO)

    assert propuesta_ia is None
    assert errores[0].startswith("Campo «especialidad»:")


def test_usa_la_opcion_de_la_lista_aunque_cambien_mayusculas_y_tildes():
    contenido = respuesta_valida(especialidad="cardiologia", urgencia="REVISION HUMANA", confianza="Alta")

    propuesta_ia, _ = validar_respuesta(contenido, OCULTO)

    assert propuesta_ia.especialidad == "Cardiología"
    assert propuesta_ia.urgencia == "Revisión humana"
    assert propuesta_ia.confianza == "alta"
