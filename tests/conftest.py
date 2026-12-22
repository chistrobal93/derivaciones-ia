import csv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Los datos personales inventados que trae datos/derivaciones.csv, revisados a mano (CA2).
DATOS_PERSONALES = {
    "DER-014": ["Catalina Muñoz Ortiz", "+56 9 5550 1506"],
    "DER-015": ["11.056.776-7"],
    "DER-018": ["17.280.963-7"],
    "DER-036": ["isidora.93@correo-ficticio.cl"],
    "DER-042": ["Valentina Soto Rivas", "+56 9 5550 2478"],
    "DER-096": ["tomas.92@correo-ficticio.cl"],
    "DER-100": ["+56 9 5550 3612"],
    "DER-103": ["+56 9 5550 1847"],
    "DER-114": ["+56 9 5550 3295"],
    "DER-119": ["benjamin.65@correo-ficticio.cl"],
}


def leer_textos() -> dict[str, str]:
    with (RAIZ / "datos" / "derivaciones.csv").open(encoding="utf-8-sig", newline="") as archivo:
        return {fila["derivacion_id"]: fila["texto"] for fila in csv.DictReader(archivo)}
