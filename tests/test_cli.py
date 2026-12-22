from conftest import TEXTO_URGENTE, ProveedorFalso, respuesta_valida

from derivaciones import cli
from derivaciones.archivos import escribir_csv, leer_csv
from derivaciones.modelos import COLUMNAS_SALIDA
from derivaciones.proveedores import ErrorDeAcceso


def escribir_entrada(carpeta, textos):
    filas = [{"derivacion_id": f"DER-{numero}", "texto": texto} for numero, texto in enumerate(textos, start=1)]
    ruta = carpeta / "entrada.csv"
    escribir_csv(ruta, ["derivacion_id", "texto"], filas)
    return ruta


def usar_proveedor_falso(monkeypatch, proveedor):
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-prueba")
    monkeypatch.setattr(cli, "crear_proveedor", lambda config: proveedor)


def test_clasificar_sin_key_usa_el_respaldo_y_procesa_solo_el_archivo_oculto(tmp_path, capsys):
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE, "Llamar al +56 9 5550 1506 por control de presión."])

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    salida = capsys.readouterr().out
    columnas, filas = leer_csv(tmp_path / "salida.csv")
    archivo_oculto = (tmp_path / "entrada_oculto.csv").read_text(encoding="utf-8")
    assert codigo == 0
    assert columnas == COLUMNAS_SALIDA
    assert [fila["urgencia"] for fila in filas] == ["Urgente", "Revisión humana"]
    assert "5550 1506" not in archivo_oculto
    assert "Sin IA configurada" in salida
    assert cli.AVISO_DECISION_HUMANA in salida


def test_clasificar_con_la_regla_simple(tmp_path):
    entrada = escribir_entrada(tmp_path, ["Control anual de salud sin molestias."])

    codigo = cli.main(["clasificar", str(entrada), "--motor", "regla", "--salida", str(tmp_path)])

    _, filas = leer_csv(tmp_path / "salida.csv")
    assert codigo == 0
    assert (filas[0]["especialidad"], filas[0]["urgencia"]) == ("Otra", "Regular")


def test_acepta_punto_y_coma_y_numera_las_filas_sin_id(tmp_path):
    entrada = tmp_path / "entrada.csv"
    entrada.write_text("texto;edad\nDolor de pecho opresivo al caminar;60\n", encoding="utf-8")

    codigo = cli.main(["clasificar", str(entrada), "--motor", "regla", "--salida", str(tmp_path)])

    _, filas = leer_csv(tmp_path / "salida.csv")
    assert codigo == 0
    assert filas[0]["derivacion_id"] == "FILA-001"


def test_un_csv_sin_columna_texto_es_un_error_claro(tmp_path, capsys):
    entrada = tmp_path / "entrada.csv"
    entrada.write_text("derivacion_id,descripcion\nDER-1,dolor\n", encoding="utf-8")

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    assert codigo == 2
    assert "Error: entrada.csv: falta la columna «texto»." in capsys.readouterr().err


def test_procesa_solo_los_ids_pedidos_y_hasta_el_limite(tmp_path, capsys):
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE, TEXTO_URGENTE, TEXTO_URGENTE])
    ids = tmp_path / "ids.csv"
    ids.write_text("derivacion_id\nDER-2\nDER-3\n", encoding="utf-8")

    codigo = cli.main(["clasificar", str(entrada), "--solo-ids", str(ids), "--limite", "1", "--salida", str(tmp_path)])

    _, filas = leer_csv(tmp_path / "salida.csv")
    assert codigo == 0
    assert [fila["derivacion_id"] for fila in filas] == ["DER-2"]
    assert "Se procesan 1 de 3 filas." in capsys.readouterr().out


def test_un_error_de_configuracion_se_muestra_sin_traza(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LLM_PROVIDER", "otro")
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE])

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    assert codigo == 2
    assert "Error: LLM_PROVIDER «otro» no existe" in capsys.readouterr().err


def test_con_ia_informa_el_modelo_las_llamadas_y_el_costo(tmp_path, monkeypatch, capsys):
    usar_proveedor_falso(monkeypatch, ProveedorFalso(respuesta_valida()))
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE])

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    salida = capsys.readouterr().out
    assert codigo == 0
    assert "IA: anthropic · claude-haiku-5-5 · prompt v1" in salida
    assert "Llamadas a la IA: 1; tokens: 1200" in salida
    assert "Costo estimado: US$ 0.0002" in salida


def test_un_error_de_acceso_detiene_la_corrida_y_guarda_lo_anterior(tmp_path, monkeypatch, capsys):
    error = ErrorDeAcceso("AuthenticationError (HTTP 401): key inválida")
    usar_proveedor_falso(monkeypatch, ProveedorFalso(respuesta_valida(), error))
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE, TEXTO_URGENTE, TEXTO_URGENTE])

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    errores = capsys.readouterr().err
    _, filas = leer_csv(tmp_path / "salida.csv")
    assert codigo == 2
    assert [fila["derivacion_id"] for fila in filas] == ["DER-1"]
    assert "el servicio de IA rechazó la petición: AuthenticationError (HTTP 401): key inválida" in errores
    assert "se guardaron solo las 1 propuestas anteriores al error" in errores


def test_si_la_primera_llamada_falla_por_acceso_no_escribe_la_salida(tmp_path, monkeypatch):
    usar_proveedor_falso(monkeypatch, ProveedorFalso(ErrorDeAcceso("PermissionDeniedError (HTTP 403)")))
    entrada = escribir_entrada(tmp_path, [TEXTO_URGENTE])

    codigo = cli.main(["clasificar", str(entrada), "--salida", str(tmp_path)])

    assert codigo == 2
    assert not (tmp_path / "salida.csv").exists()


def test_ocultar_informa_cuantos_datos_oculto(tmp_path, capsys):
    textos = ["Escribir a ana@correo.cl por dolor de rodilla.", "Dolor de rodilla al subir."]
    entrada = escribir_entrada(tmp_path, textos)

    codigo = cli.main(["ocultar", str(entrada), "--salida", str(tmp_path)])

    _, conteos = leer_csv(tmp_path / "entrada_ocultamiento.csv")
    assert codigo == 0
    assert "2 filas; 1 traían datos personales (email: 1)." in capsys.readouterr().out
    assert [fila["total"] for fila in conteos] == ["1", "0"]
