from derivaciones.regla_simple import aplicar_regla_simple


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
