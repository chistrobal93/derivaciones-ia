# Escribe evaluacion/dificultad_borrador.csv, un borrador de las dificultades de cada derivación etiquetada.
# El borrador se revisó a mano y se guardó como evaluacion/dificultad.csv: «negacion» quedó solo cuando lo negado
# es un signo de la guía, y cada cambio está anotado en la columna «nota». Estas etiquetas sirven para analizar
# errores y nunca llegan al modelo.
import re
from collections import Counter
from pathlib import Path

from derivaciones.archivos import escribir_csv, leer_derivaciones, leer_filas_por_id
from derivaciones.modelos import URGENTE
from derivaciones.privacidad import TextoOculto, ocultar_datos_personales
from derivaciones.regla_simple import aplicar_regla_simple
from derivaciones.texto import quitar_tildes_y_mayusculas

RAIZ = Path(__file__).resolve().parent.parent
NEGACION = re.compile(r"\b(?:sin|ni|niega|no presenta|no refiere)\b")
# Una oración que se repite en 10 textos o más es de plantilla: su negación no describe el caso.
REPETICIONES_DE_PLANTILLA = 10
COLUMNAS = ["derivacion_id", "especialidad", "urgencia", "dificultad", "oraciones_propias"]


def separar_oraciones(texto: str) -> list[str]:
    partes = re.split(r"(?<=[.])\s+", texto)
    return [parte.strip() for parte in partes if parte.strip()]


def sugerir_dificultades(etiqueta: dict, oculto: TextoOculto, oraciones_propias: list[str]) -> list[str]:
    dificultades = []

    niega_algo = any(NEGACION.search(quitar_tildes_y_mayusculas(oracion)) for oracion in oraciones_propias)
    if niega_algo:
        dificultades.append("negacion")

    terminos_urgencia = aplicar_regla_simple(oculto.texto).terminos_urgencia
    urgente_sin_termino = etiqueta["urgencia"] == URGENTE and not terminos_urgencia
    if urgente_sin_termino:
        dificultades.append("urgente_sin_termino")

    if oculto.total > 0:
        dificultades.append("dato_personal")

    if etiqueta["especialidad"] == "Otra":
        dificultades.append("especialidad_otra")

    return dificultades or ["directo"]


def main() -> None:
    _, filas = leer_derivaciones(RAIZ / "datos" / "derivaciones.csv")
    etiquetas = leer_filas_por_id(RAIZ / "datos" / "etiquetas.csv")

    ocultos = {fila["derivacion_id"]: ocultar_datos_personales(fila["texto"]) for fila in filas}
    frecuencia_de_oraciones = Counter()
    for oculto in ocultos.values():
        frecuencia_de_oraciones.update(set(separar_oraciones(oculto.texto)))

    borrador = []
    for derivacion_id, etiqueta in etiquetas.items():
        oculto = ocultos[derivacion_id]
        oraciones_propias = [
            oracion
            for oracion in separar_oraciones(oculto.texto)
            if frecuencia_de_oraciones[oracion] < REPETICIONES_DE_PLANTILLA
        ]
        dificultades = sugerir_dificultades(etiqueta, oculto, oraciones_propias)
        borrador.append({
            "derivacion_id": derivacion_id,
            "especialidad": etiqueta["especialidad"],
            "urgencia": etiqueta["urgencia"],
            "dificultad": "|".join(dificultades),
            "oraciones_propias": " ".join(oraciones_propias),
        })

    destino = RAIZ / "evaluacion" / "dificultad_borrador.csv"
    escribir_csv(destino, COLUMNAS, borrador)
    print(f"{len(borrador)} casos en {destino}")


if __name__ == "__main__":
    main()
