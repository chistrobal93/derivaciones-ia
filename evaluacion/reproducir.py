import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from derivaciones.cli import cargar_entorno
from derivaciones.config import leer_config

RAIZ = Path(__file__).resolve().parent.parent
DERIVACIONES = Path("datos/derivaciones.csv")
ARCHIVO_OCULTO = Path("resultados/derivaciones_oculto.csv")
CASOS_BORDE = Path("evaluacion/casos_borde.csv")
CARPETA_SISTEMAS = Path("resultados/sistemas")
ARCHIVOS_DE_SALIDA = ["salida.csv", "salida_detallada.jsonl"]


def ejecutar(*argumentos: str) -> None:
    comando = [sys.executable, "-m", "derivaciones", *argumentos]
    print(f"\n$ derivaciones {' '.join(argumentos)}", flush=True)
    proceso = subprocess.run(comando, cwd=RAIZ, check=False)
    if proceso.returncode != 0:
        sys.exit(f"Falló: {' '.join(argumentos)} (código {proceso.returncode}).")


def clasificar(motor: str, carpeta: Path) -> None:
    ejecutar("clasificar", str(ARCHIVO_OCULTO), "--motor", motor, "--salida", str(carpeta))
    ejecutar("clasificar", str(CASOS_BORDE), "--motor", motor, "--salida", str(carpeta / "casos_borde"))


def carpeta_de_la_ia() -> Path:
    cargar_entorno(RAIZ)
    config = leer_config()
    if not config.ia_configurada:
        sys.exit("--con-ia necesita LLM_API_KEY en .env (ver .env.example).")

    # Los modelos de Ollama y de otros servicios traen «/» o «:» en el nombre, que no sirven en una carpeta.
    nombre_del_modelo = config.modelo.replace("/", "-").replace(":", "-")
    return CARPETA_SISTEMAS / nombre_del_modelo


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reproduce resultados/ de punta a punta: ocultamiento, regla, respaldo y evaluación. "
        "Sin --con-ia no llama a ningún servicio externo y evalúa la corrida de IA ya guardada."
    )
    parser.add_argument("--con-ia", action="store_true", help="Corre también la IA de .env (tiene costo).")
    argumentos = parser.parse_args()

    carpeta_ia = carpeta_de_la_ia() if argumentos.con_ia else None

    ejecutar("ocultar", str(DERIVACIONES), "--salida", "resultados")
    clasificar("regla", CARPETA_SISTEMAS / "regla_simple")
    clasificar("respaldo", CARPETA_SISTEMAS / "respaldo_sin_ia")

    if carpeta_ia:
        clasificar("ia", carpeta_ia)
        for archivo in ARCHIVOS_DE_SALIDA:
            shutil.copyfile(RAIZ / carpeta_ia / archivo, RAIZ / "resultados" / archivo)
        print(f"\nSalida oficial actualizada desde {carpeta_ia}.")

    ejecutar("evaluar")


if __name__ == "__main__":
    main()
