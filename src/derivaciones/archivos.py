import csv
import io
import json
from pathlib import Path

from .modelos import COLUMNAS_SALIDA, PropuestaClasificacion


class ErrorDeArchivo(ValueError):
    pass


def leer_csv(ruta: Path) -> tuple[list[str], list[dict[str, str]]]:
    return leer_csv_de_texto(ruta.read_text(encoding="utf-8-sig"))


def leer_csv_de_texto(contenido: str) -> tuple[list[str], list[dict[str, str]]]:
    contenido = contenido.removeprefix("\ufeff")
    encabezado = contenido.split("\n", 1)[0]
    separador = ";" if encabezado.count(";") > encabezado.count(",") else ","

    lector = csv.DictReader(io.StringIO(contenido), delimiter=separador)
    columnas = [_nombre_de_columna(columna) for columna in lector.fieldnames or []]
    filas = [_limpiar_fila(fila) for fila in lector]
    return columnas, filas


def _nombre_de_columna(columna: str) -> str:
    return columna.strip().lower()


def _limpiar_fila(fila: dict) -> dict[str, str]:
    fila_limpia = {}
    for columna, valor in fila.items():
        # csv deja bajo la columna None las celdas que sobran en una fila más larga que el encabezado.
        if columna is None:
            continue
        fila_limpia[_nombre_de_columna(columna)] = valor or ""
    return fila_limpia


def leer_derivaciones(ruta: Path) -> tuple[list[str], list[dict[str, str]]]:
    return leer_derivaciones_de_texto(ruta.read_text(encoding="utf-8-sig"), ruta.name)


def leer_derivaciones_de_texto(contenido: str, nombre: str) -> tuple[list[str], list[dict[str, str]]]:
    columnas, filas = leer_csv_de_texto(contenido)

    if "texto" not in columnas:
        raise ErrorDeArchivo(f"{nombre}: falta la columna «texto».")

    if "derivacion_id" not in columnas:
        columnas = ["derivacion_id", *columnas]

    for numero, fila in enumerate(filas, start=1):
        derivacion_id = fila.get("derivacion_id", "").strip()
        fila["derivacion_id"] = derivacion_id or f"FILA-{numero:03d}"

    return columnas, filas


def leer_filas_por_id(ruta: Path) -> dict[str, dict[str, str]]:
    _, filas = leer_csv(ruta)
    filas_con_id = [fila for fila in filas if fila.get("derivacion_id", "").strip()]
    return {fila["derivacion_id"].strip(): fila for fila in filas_con_id}


def leer_propuestas_detalladas(ruta: Path) -> dict[str, dict]:
    if not ruta.exists():
        return {}

    lineas = ruta.read_text(encoding="utf-8").splitlines()
    registros = [json.loads(linea) for linea in lineas if linea.strip()]
    return {registro["derivacion_id"]: registro for registro in registros}


def escribir_csv(ruta: Path, columnas: list[str], filas: list[dict]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, extrasaction="ignore", lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)


def escribir_propuestas(carpeta: Path, propuestas: list[PropuestaClasificacion]) -> None:
    filas_de_salida = [propuesta.model_dump(include=set(COLUMNAS_SALIDA)) for propuesta in propuestas]
    escribir_csv(carpeta / "salida.csv", COLUMNAS_SALIDA, filas_de_salida)

    with (carpeta / "salida_detallada.jsonl").open("w", encoding="utf-8", newline="\n") as archivo:
        for propuesta in propuestas:
            archivo.write(propuesta.model_dump_json() + "\n")
