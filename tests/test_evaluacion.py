import json

from derivaciones import cli
from derivaciones.archivos import escribir_csv, leer_csv
from derivaciones.modelos import COLUMNAS_SALIDA

ETIQUETAS = """derivacion_id,especialidad,urgencia
A,Cardiología,Urgente
B,Dermatología,Preferente
C,Otra,Regular
"""
DIFICULTAD = """derivacion_id,dificultad
A,urgente_sin_termino
B,negacion|dato_personal
"""
CASOS_BORDE = """derivacion_id,urgencias_aceptables,descripcion
BORDE-1,Urgente|Revisión humana,dos problemas a la vez
"""


def escribir_salida(carpeta, propuestas):
    filas = [
        {"derivacion_id": derivacion_id, "especialidad": especialidad, "urgencia": urgencia, "explicacion": "x"}
        for derivacion_id, especialidad, urgencia in propuestas
    ]
    escribir_csv(carpeta / "salida.csv", COLUMNAS_SALIDA, filas)


def escribir_detalle(carpeta, registros):
    lineas = [json.dumps(registro, ensure_ascii=False) for registro in registros]
    (carpeta / "salida_detallada.jsonl").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def preparar_sistemas(raiz):
    regla = raiz / "regla_simple"
    escribir_salida(regla, [
        ("A", "Cardiología", "Regular"),
        ("B", "Dermatología", "Preferente"),
        ("C", "Otra", "Regular"),
        ("D", "Otra", "Urgente"),
    ])
    escribir_salida(regla / "casos_borde", [("BORDE-1", "Otra", "Regular")])

    ia = raiz / "claude-haiku-5-5"
    escribir_salida(ia, [
        ("A", "Cardiología", "Urgente"),
        ("B", "Dermatología", "Revisión humana"),
        ("C", "Cardiología", "Regular"),
    ])
    escribir_salida(ia / "casos_borde", [("BORDE-1", "Otra", "Revisión humana")])
    escribir_detalle(ia, [
        {
            "derivacion_id": "A",
            "origen": "ia",
            "intentos": 1,
            "tokens_entrada": 1000,
            "tokens_salida": 200,
            "costo_usd": 0.0002,
            "latencia_ms": 1500,
        },
        {"derivacion_id": "B", "origen": "respaldo", "motivo_respaldo": "IA no responde", "intentos": 1, "latencia_ms": 500},
    ])


def test_evaluar_compara_los_sistemas_contra_las_etiquetas(tmp_path, capsys):
    (tmp_path / "etiquetas.csv").write_text(ETIQUETAS, encoding="utf-8")
    (tmp_path / "dificultad.csv").write_text(DIFICULTAD, encoding="utf-8")
    (tmp_path / "casos_borde.csv").write_text(CASOS_BORDE, encoding="utf-8")
    preparar_sistemas(tmp_path / "sistemas")
    informe = tmp_path / "evaluacion.md"

    codigo = cli.main([
        "evaluar",
        "--raiz", str(tmp_path / "sistemas"),
        "--etiquetas", str(tmp_path / "etiquetas.csv"),
        "--dificultad", str(tmp_path / "dificultad.csv"),
        "--casos-borde", str(tmp_path / "casos_borde.csv"),
        "--informe", str(informe),
    ])

    salida = capsys.readouterr().out
    texto_del_informe = informe.read_text(encoding="utf-8")
    _, metricas = leer_csv(tmp_path / "metricas.csv")
    assert codigo == 0
    assert "Regla simple: urgentes seguras 0/1, Urgente->Regular 1, revision humana 0/3, urgencia exacta 2/3" in salida
    assert "IA: Claude Haiku 5.5: urgentes seguras 1/1, Urgente->Regular 0, revision humana 1/3" in salida
    assert "| A | Cardiología / Urgente | Cardiología / Regular | **GRAVE** subestimada |" in texto_del_informe
    assert "| 2 | 2 | 1 (IA no responde 1) | 1000 | 200 | US$ 0,0002 | US$ 0,00010 | 1,0 s |" in texto_del_informe
    assert "No se corrieron sobre las sin etiqueta: IA: Claude Haiku 5.5." in texto_del_informe
    assert "Aceptables: Regla simple 0/1; IA: Claude Haiku 5.5 1/1." in texto_del_informe
    assert [fila["sistema"] for fila in metricas] == ["Regla simple", "IA: Claude Haiku 5.5"]


def test_evaluar_sin_resultados_lo_avisa(tmp_path, capsys):
    codigo = cli.main(["evaluar", "--raiz", str(tmp_path / "vacia")])

    assert codigo == 1
    assert "No hay resultados que evaluar" in capsys.readouterr().err
