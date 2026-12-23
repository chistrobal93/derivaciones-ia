import pytest
from conftest import DATOS_PERSONALES, leer_textos

from derivaciones.privacidad import contiene_datos_personales, ocultar_datos_personales


@pytest.mark.parametrize("derivacion_id", DATOS_PERSONALES)
def test_oculta_los_datos_personales_inventados(derivacion_id):
    valores = DATOS_PERSONALES[derivacion_id]

    oculto = ocultar_datos_personales(leer_textos()[derivacion_id])

    assert oculto.total == len(valores)
    for valor in valores:
        assert valor not in oculto.texto


def test_no_cambia_los_textos_sin_datos_personales():
    textos_por_id = leer_textos()
    textos_sin_datos = [texto for derivacion_id, texto in textos_por_id.items() if derivacion_id not in DATOS_PERSONALES]

    textos_ocultos = [ocultar_datos_personales(texto).texto for texto in textos_sin_datos]

    assert textos_ocultos == textos_sin_datos


@pytest.mark.parametrize(
    ("texto", "marca"),
    [
        ("Llamar al 9 8765 4321 en la tarde.", "[TELEFONO]"),
        ("RUT 12345678-9, control anual.", "[RUT]"),
        ("Ficha 123456789 del hospital.", "[NUMERO]"),
        ("Sra. María José de la Fuente consulta por tos.", "[NOMBRE]"),
    ],
)
def test_reconoce_otros_formatos(texto, marca):
    assert marca in ocultar_datos_personales(texto).texto


def test_no_toca_los_datos_clinicos():
    texto = "Presión 150/95, hemoglobina 8,2 g/dL, 2 episodios en 3 semanas, desde el 12-03-2026."

    assert ocultar_datos_personales(texto).texto == texto


def test_detecta_un_dato_personal_conocido_aunque_no_tenga_forma_de_dato():
    assert contiene_datos_personales("La acompaña su hija Catalina.", datos_originales=["Catalina"])
    assert not contiene_datos_personales("Dolor de rodilla al subir escaleras.")


def test_no_deja_restos_cuando_un_dato_va_pegado_a_un_nombre():
    oculto = ocultar_datos_personales("Paciente Ana López12345678 con dolor; Sra. Ana Rojas912345678 llamar.")

    assert oculto.texto == "Paciente [NOMBRE][NUMERO] con dolor; Sra. [NOMBRE][TELEFONO] llamar."
    assert not contiene_datos_personales(oculto.texto)
