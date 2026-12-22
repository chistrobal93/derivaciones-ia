import pytest
from conftest import DATOS_PERSONALES, TEXTO_URGENTE, ProveedorFalso, leer_textos, respuesta_valida

from derivaciones.clasificador import MOTIVO_ERROR_INESPERADO, MOTIVO_RESPUESTA_INVALIDA, MOTIVO_SIN_KEY, Clasificador
from derivaciones.modelos import MAX_PALABRAS_EXPLICACION
from derivaciones.privacidad import TextoOculto, ocultar_datos_personales
from derivaciones.proveedores import MOTIVO_SIN_RESPUESTA, ErrorDeAcceso, ErrorDeIA
from derivaciones.texto import contar_palabras

OCULTO = ocultar_datos_personales(TEXTO_URGENTE)


def test_acepta_una_respuesta_valida_de_la_ia():
    proveedor = ProveedorFalso(respuesta_valida())

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.especialidad, propuesta.urgencia) == ("ia", "Cardiología", "Urgente")
    assert (propuesta.intentos, propuesta.tokens_entrada, propuesta.costo_usd) == (1, 1000, 0.0002)
    assert proveedor.llamadas == [(TEXTO_URGENTE, [])]


@pytest.mark.parametrize("texto", ["", "   ", "Dolor.", "[NOMBRE] [TELEFONO] control"])
def test_un_texto_insuficiente_pasa_a_revision_humana_sin_llamar_a_la_ia(texto):
    proveedor = ProveedorFalso()

    propuesta = Clasificador(proveedor).proponer("DER-1", ocultar_datos_personales(texto))

    assert (propuesta.urgencia, propuesta.origen) == ("Revisión humana", "texto_insuficiente")
    assert proveedor.llamadas == []


def test_sin_ia_usa_el_respaldo_marcado_como_tal():
    propuesta = Clasificador(None).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo, propuesta.confianza) == ("respaldo", MOTIVO_SIN_KEY, "baja")
    assert propuesta.explicacion.startswith(f"Respaldo ({MOTIVO_SIN_KEY}):")


def test_si_la_ia_no_responde_usa_el_respaldo():
    proveedor = ProveedorFalso(ErrorDeIA(MOTIVO_SIN_RESPUESTA, "tiempo de espera agotado"))

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo, propuesta.intentos) == ("respaldo", MOTIVO_SIN_RESPUESTA, 1)
    assert propuesta.urgencia == "Urgente"


def test_ante_un_error_inesperado_del_conector_usa_el_respaldo_y_avisa(capsys):
    proveedor = ProveedorFalso(RuntimeError("falla rara"))

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo) == ("respaldo", MOTIVO_ERROR_INESPERADO)
    assert "RuntimeError" in capsys.readouterr().err


def test_un_error_de_acceso_detiene_la_corrida():
    proveedor = ProveedorFalso(ErrorDeAcceso("AuthenticationError (HTTP 401): key inválida"))

    with pytest.raises(ErrorDeAcceso):
        Clasificador(proveedor).proponer("DER-1", OCULTO)


def test_reintenta_una_vez_con_los_errores_de_la_respuesta_anterior():
    proveedor = ProveedorFalso(respuesta_valida(explicacion="Urgente sin cita."), respuesta_valida())

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    _, errores_enviados = proveedor.llamadas[1]
    error_esperado = "La explicación debe incluir entre «» al menos un fragmento copiado tal cual del texto."
    assert (propuesta.origen, propuesta.intentos) == ("ia", 2)
    assert errores_enviados == [error_esperado]
    assert propuesta.errores_validacion == errores_enviados


def test_dos_respuestas_invalidas_pasan_al_respaldo():
    proveedor = ProveedorFalso("no es json", respuesta_valida(especialidad="Neurología"))

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.origen, propuesta.motivo_respaldo, propuesta.intentos) == ("respaldo", MOTIVO_RESPUESTA_INVALIDA, 2)
    assert len(propuesta.errores_validacion) == 2


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"confianza": "baja"}, "confianza baja"),
        ({"urgencia": "Preferente"}, "señal de alarma sin urgencia Urgente"),
    ],
)
def test_lo_dudoso_pasa_a_revision_humana(cambios, motivo):
    proveedor = ProveedorFalso(respuesta_valida(**cambios))

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.urgencia, propuesta.motivo_revision) == ("Revisión humana", motivo)
    assert propuesta.explicacion.startswith(f"Revisión humana por {motivo}")
    assert contar_palabras(propuesta.explicacion) <= MAX_PALABRAS_EXPLICACION


def test_conserva_el_motivo_cuando_la_ia_propone_revision_humana():
    proveedor = ProveedorFalso(respuesta_valida(urgencia="Revisión humana", motivo_revision="síntomas poco claros"))

    propuesta = Clasificador(proveedor).proponer("DER-1", OCULTO)

    assert (propuesta.urgencia, propuesta.motivo_revision) == ("Revisión humana", "síntomas poco claros")


def test_los_errores_que_se_reenvian_no_llevan_datos_personales():
    con_telefono = respuesta_valida(citas=["llamar al +56 9 5550 1506"])
    proveedor = ProveedorFalso(con_telefono, respuesta_valida())

    Clasificador(proveedor).proponer("DER-1", OCULTO)

    _, errores_enviados = proveedor.llamadas[1]
    assert "Estas citas no aparecen tal cual en el texto: «llamar al [TELEFONO]»" in errores_enviados


def test_no_procesa_un_texto_que_todavia_tiene_datos_personales():
    sin_ocultar = TextoOculto("Llamar al +56 9 5550 1506 por dolor de pecho.", conteos={})

    with pytest.raises(ValueError, match="todavía contiene datos personales"):
        Clasificador(None).proponer("DER-1", sin_ocultar)


@pytest.mark.parametrize("derivacion_id", DATOS_PERSONALES)
def test_ningun_dato_personal_llega_a_la_ia_ni_a_la_salida(derivacion_id):
    oculto = ocultar_datos_personales(leer_textos()[derivacion_id])
    proveedor = ProveedorFalso("no es json", "tampoco")

    propuesta = Clasificador(proveedor).proponer(derivacion_id, oculto)

    textos_enviados = [texto for texto, _ in proveedor.llamadas]
    salida = propuesta.model_dump_json()
    for valor in DATOS_PERSONALES[derivacion_id]:
        assert all(valor not in texto for texto in textos_enviados)
        assert valor not in salida
