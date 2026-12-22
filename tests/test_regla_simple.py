from conftest import leer_textos

from derivaciones.clasificador import proponer_con_respaldo
from derivaciones.modelos import MAX_PALABRAS_EXPLICACION
from derivaciones.privacidad import ocultar_datos_personales
from derivaciones.regla_simple import aplicar_regla_simple, explicar_regla_simple
from derivaciones.texto import contar_palabras
from derivaciones.validacion import aparece_en_el_texto, citas_entre_comillas


def test_un_termino_urgente_da_urgente():
    propuesta_regla_simple = aplicar_regla_simple("Dolor de pecho opresivo al caminar, con sudoración.")

    assert (propuesta_regla_simple.especialidad, propuesta_regla_simple.urgencia) == ("Cardiología", "Urgente")
    assert propuesta_regla_simple.terminos_urgencia == ["opresivo"]


def test_un_termino_preferente_da_preferente():
    propuesta_regla_simple = aplicar_regla_simple("Lunar que cambia de color en el brazo, con picazón.")

    assert (propuesta_regla_simple.especialidad, propuesta_regla_simple.urgencia) == ("Dermatología", "Preferente")


def test_sin_terminos_queda_otra_y_regular():
    propuesta_regla_simple = aplicar_regla_simple("Control anual de salud.")

    assert (propuesta_regla_simple.especialidad, propuesta_regla_simple.urgencia) == ("Otra", "Regular")


def test_un_empate_lo_gana_la_primera_especialidad_de_la_lista():
    propuesta_regla_simple = aplicar_regla_simple("Palpitaciones y acidez después de comer.")

    assert propuesta_regla_simple.especialidad == "Cardiología"


def test_la_regla_no_entiende_las_negaciones():
    propuesta_regla_simple = aplicar_regla_simple("Dolor lumbar sin pérdida de fuerza.")

    assert propuesta_regla_simple.urgencia == "Urgente"


def test_la_explicacion_cita_el_texto_en_30_palabras_o_menos():
    for texto in leer_textos().values():
        oculto = ocultar_datos_personales(texto)

        explicacion = explicar_regla_simple(aplicar_regla_simple(oculto.texto))

        citas_validas = [cita for cita in citas_entre_comillas(explicacion) if aparece_en_el_texto(cita, oculto.texto)]
        assert contar_palabras(explicacion) <= MAX_PALABRAS_EXPLICACION
        assert citas_validas


def test_el_respaldo_nunca_deja_una_derivacion_como_regular():
    for derivacion_id, texto in leer_textos().items():
        propuesta = proponer_con_respaldo(derivacion_id, ocultar_datos_personales(texto), "modo respaldo")

        assert propuesta.urgencia != "Regular"
