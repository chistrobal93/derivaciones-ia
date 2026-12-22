import argparse
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv

from .archivos import ErrorDeArchivo, escribir_csv, escribir_propuestas, leer_csv, leer_derivaciones
from .clasificador import MOTIVO_MODO_RESPALDO, Clasificador, proponer_con_regla_simple
from .config import ConfigIA, ErrorDeConfiguracion, leer_config
from .evaluacion import carpetas_de_sistemas, evaluar
from .modelos import PropuestaClasificacion
from .privacidad import TIPOS_DE_DATO, TextoOculto, ocultar_datos_personales
from .prompt import VERSION_PROMPT
from .proveedores import ErrorDeAcceso, crear_proveedor

AVISO_DECISION_HUMANA = "Son propuestas: la decisión final la toma una persona."
SUFIJO_OCULTO = "_oculto"
MOTORES = ["ia", "regla", "respaldo"]

DerivacionOculta = tuple[str, TextoOculto]
Motor = Callable[[str, TextoOculto], PropuestaClasificacion]


def cargar_entorno(carpeta: Path | None = None) -> bool:
    # Solo el .env de esta carpeta, no el de las superiores, para no tomar la key de otro proyecto.
    ruta = (carpeta or Path.cwd()) / ".env"
    return ruta.is_file() and load_dotenv(ruta, override=False)


def comando_ocultar(argumentos: argparse.Namespace) -> int:
    derivaciones, ruta_archivo_oculto = ocultar_archivo(argumentos.entrada, argumentos.salida)

    totales_por_tipo = Counter()
    filas_con_datos_personales = 0
    for _, oculto in derivaciones:
        totales_por_tipo.update(oculto.conteos)
        if oculto.total > 0:
            filas_con_datos_personales += 1
    resumen = ", ".join(f"{tipo}: {totales_por_tipo[tipo]}" for tipo in TIPOS_DE_DATO if totales_por_tipo[tipo])

    print(f"{len(derivaciones)} filas; {filas_con_datos_personales} traían datos personales ({resumen or 'ninguno'}).")
    print(f"Archivo con datos ocultos: {ruta_archivo_oculto}")
    return 0


def ocultar_archivo(entrada: Path, carpeta_salida: Path) -> tuple[list[DerivacionOculta], Path]:
    columnas, filas = leer_derivaciones(entrada)
    ocultos = [ocultar_datos_personales(fila["texto"]) for fila in filas]

    filas_ocultas = [{**fila, "texto": oculto.texto} for fila, oculto in zip(filas, ocultos)]
    ruta_archivo_oculto = carpeta_salida / f"{entrada.stem}{SUFIJO_OCULTO}.csv"
    escribir_csv(ruta_archivo_oculto, columnas, filas_ocultas)

    filas_conteo = [
        {"derivacion_id": fila["derivacion_id"], **oculto.conteos, "total": oculto.total}
        for fila, oculto in zip(filas, ocultos)
    ]
    ruta_conteos = carpeta_salida / f"{entrada.stem}_ocultamiento.csv"
    escribir_csv(ruta_conteos, ["derivacion_id", *TIPOS_DE_DATO, "total"], filas_conteo)

    derivaciones = [(fila["derivacion_id"], oculto) for fila, oculto in zip(filas, ocultos)]
    return derivaciones, ruta_archivo_oculto


def comando_clasificar(argumentos: argparse.Namespace) -> int:
    ids_pedidos = leer_ids(argumentos.solo_ids) if argumentos.solo_ids else None
    motor, usa_ia = crear_motor(argumentos.motor)

    derivaciones = cargar_derivaciones_ocultas(argumentos.entrada, argumentos.salida)
    elegidas = elegir_derivaciones(derivaciones, ids_pedidos, argumentos.limite)
    if len(elegidas) < len(derivaciones):
        print(f"Se procesan {len(elegidas)} de {len(derivaciones)} filas.")

    propuestas, error_de_acceso = proponer_todas(elegidas, motor, mostrar_avance=usa_ia)
    if error_de_acceso:
        mostrar_error_de_acceso(error_de_acceso)
        if not propuestas:
            return 2

    escribir_propuestas(argumentos.salida, propuestas)
    mostrar_resumen(propuestas, argumentos.salida, usa_ia)

    if error_de_acceso:
        aviso = f"Proceso detenido: se guardaron solo las {len(propuestas)} propuestas anteriores al error."
        print(aviso, file=sys.stderr)
        return 2

    print(AVISO_DECISION_HUMANA)
    return 0


def leer_ids(ruta: Path) -> set[str]:
    columnas, filas = leer_csv(ruta)
    if "derivacion_id" not in columnas:
        raise ErrorDeArchivo(f"{ruta} no tiene la columna «derivacion_id».")

    return {fila["derivacion_id"].strip() for fila in filas}


def crear_motor(nombre: str) -> tuple[Motor, bool]:
    if nombre == "regla":
        return proponer_con_regla_simple, False

    if nombre == "respaldo":
        return Clasificador(None, MOTIVO_MODO_RESPALDO).proponer, False

    config = leer_config()
    proveedor = crear_proveedor(config)
    if proveedor is None:
        print("Sin IA configurada (LLM_API_KEY vacía): se usa el respaldo, marcado como tal.")
    else:
        print(describir_ia(config))

    return Clasificador(proveedor).proponer, proveedor is not None


def describir_ia(config: ConfigIA) -> str:
    if config.precios:
        precio_entrada, precio_salida = config.precios
        precio = f"US$ {precio_entrada:g} / {precio_salida:g} por millón de tokens de entrada / salida"
    else:
        precio = "sin precio conocido (LLM_PRICE_INPUT_USD_MTOK y LLM_PRICE_OUTPUT_USD_MTOK)"

    return f"IA: {config.proveedor} · {config.modelo} · prompt {VERSION_PROMPT} · {precio}"


def cargar_derivaciones_ocultas(entrada: Path, carpeta_salida: Path) -> list[DerivacionOculta]:
    if entrada.stem.endswith(SUFIJO_OCULTO):
        _, filas = leer_derivaciones(entrada)
        print(f"Entrada con datos ya ocultos: {entrada}")
        # Ocultar de nuevo no cambia un texto ya oculto, y lo protege si el archivo se editó a mano.
        return [(fila["derivacion_id"], ocultar_datos_personales(fila["texto"])) for fila in filas]

    derivaciones, ruta_archivo_oculto = ocultar_archivo(entrada, carpeta_salida)
    print(f"Archivo con datos ocultos (lo único que se procesa): {ruta_archivo_oculto}")
    return derivaciones


def elegir_derivaciones(
    derivaciones: list[DerivacionOculta], ids_pedidos: set[str] | None, limite: int | None
) -> list[DerivacionOculta]:
    elegidas = derivaciones
    if ids_pedidos is not None:
        elegidas = [(derivacion_id, oculto) for derivacion_id, oculto in elegidas if derivacion_id in ids_pedidos]
    if limite is not None:
        elegidas = elegidas[:limite]
    return elegidas


def proponer_todas(
    derivaciones: list[DerivacionOculta], motor: Motor, mostrar_avance: bool
) -> tuple[list[PropuestaClasificacion], ErrorDeAcceso | None]:
    propuestas = []
    error_de_acceso = None
    for numero, (derivacion_id, oculto) in enumerate(derivaciones, start=1):
        try:
            propuesta = motor(derivacion_id, oculto)
        except ErrorDeAcceso as error:
            error_de_acceso = error
            break

        propuestas.append(propuesta)
        if mostrar_avance:
            print(f"\r{numero}/{len(derivaciones)}", end="", file=sys.stderr, flush=True)

    if mostrar_avance:
        print(file=sys.stderr)

    return propuestas, error_de_acceso


def mostrar_error_de_acceso(error: ErrorDeAcceso) -> None:
    print(f"Error: el servicio de IA rechazó la petición: {error}", file=sys.stderr)
    print(
        "Revisa que LLM_PROVIDER corresponda a la empresa de LLM_API_KEY, que LLM_MODEL exista "
        "y que la cuenta tenga saldo. Con Anthropic, la key debe estar acotada a un workspace.",
        file=sys.stderr,
    )


def mostrar_resumen(propuestas: list[PropuestaClasificacion], carpeta_salida: Path, usa_ia: bool) -> None:
    urgencias = Counter(propuesta.urgencia for propuesta in propuestas)
    origenes = Counter(propuesta.origen for propuesta in propuestas)
    print(f"{len(propuestas)} propuestas en {carpeta_salida / 'salida.csv'}")
    print(f"Urgencia: {_listar_conteo(urgencias)}")
    print(f"Origen: {_listar_conteo(origenes)}")

    if usa_ia and propuestas:
        mostrar_consumo(propuestas)


def mostrar_consumo(propuestas: list[PropuestaClasificacion]) -> None:
    llamadas = sum(propuesta.intentos for propuesta in propuestas)
    tokens = sum((propuesta.tokens_entrada or 0) + (propuesta.tokens_salida or 0) for propuesta in propuestas)
    print(f"Llamadas a la IA: {llamadas}; tokens: {tokens}")

    costos = [propuesta.costo_usd for propuesta in propuestas if propuesta.costo_usd is not None]
    if costos:
        costo_total = sum(costos)
        costo_por_derivacion = costo_total / len(propuestas)
        print(f"Costo estimado: US$ {costo_total:.4f} (US$ {costo_por_derivacion:.5f} por derivación)")


def _listar_conteo(conteo: Counter) -> str:
    return ", ".join(f"{valor} {cantidad}" for valor, cantidad in conteo.most_common())


def comando_evaluar(argumentos: argparse.Namespace) -> int:
    carpetas = argumentos.sistemas or carpetas_de_sistemas(argumentos.raiz)
    if not carpetas:
        print(f"No hay resultados que evaluar en {argumentos.raiz}.", file=sys.stderr)
        return 1

    metricas_por_sistema = evaluar(
        carpetas, argumentos.etiquetas, argumentos.dificultad, argumentos.casos_borde, argumentos.informe
    )

    for metricas in metricas_por_sistema:
        casos = metricas.casos
        print(
            f"{metricas.sistema}: urgentes seguras {metricas.urgentes_seguras}/{metricas.urgentes}, "
            f"Urgente->Regular {metricas.urgente_a_regular}, revision humana {metricas.revision_humana}/{casos}, "
            f"urgencia exacta {metricas.urgencia_correcta}/{casos}, "
            f"especialidad exacta {metricas.especialidad_correcta}/{casos}"
        )
    print(f"Informe: {argumentos.informe}")
    return 0


def entero_positivo(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError:
        raise argparse.ArgumentTypeError(f"«{texto}» no es un entero") from None

    if valor < 1:
        raise argparse.ArgumentTypeError(f"debe ser 1 o más, no {valor}")

    return valor


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m derivaciones",
        description=f"Propone especialidad y urgencia para derivaciones. {AVISO_DECISION_HUMANA}",
    )
    comandos = parser.add_subparsers(dest="comando", required=True)

    parser_ocultar = comandos.add_parser("ocultar", help="Crea una copia del CSV sin datos personales.")
    parser_ocultar.add_argument("entrada", type=Path, help="CSV con una columna «texto».")
    parser_ocultar.add_argument("--salida", type=Path, default=Path("resultados"), help="Carpeta de destino.")
    parser_ocultar.set_defaults(funcion=comando_ocultar)

    parser_clasificar = comandos.add_parser("clasificar", help="Propone especialidad y urgencia por fila.")
    parser_clasificar.add_argument("entrada", type=Path, help="CSV con una columna «texto».")
    parser_clasificar.add_argument(
        "--motor",
        choices=MOTORES,
        default="ia",
        help="ia (por defecto; sin key usa el respaldo), regla (línea base) o respaldo (regla con resguardo).",
    )
    parser_clasificar.add_argument("--salida", type=Path, default=Path("resultados"), help="Carpeta de destino.")
    parser_clasificar.add_argument(
        "--solo-ids",
        type=Path,
        help="CSV con una columna derivacion_id: procesa solo esas filas (por ejemplo, datos/etiquetas.csv).",
    )
    parser_clasificar.add_argument(
        "--limite", type=entero_positivo, help="Procesa solo las primeras N filas (para una prueba corta)."
    )
    parser_clasificar.set_defaults(funcion=comando_clasificar)

    parser_evaluar = comandos.add_parser("evaluar", help="Compara los sistemas contra las etiquetadas.")
    parser_evaluar.add_argument("sistemas", nargs="*", type=Path, help="Carpetas con salida.csv.")
    parser_evaluar.add_argument("--raiz", type=Path, default=Path("resultados/sistemas"))
    parser_evaluar.add_argument("--etiquetas", type=Path, default=Path("datos/etiquetas.csv"))
    parser_evaluar.add_argument("--dificultad", type=Path, default=Path("evaluacion/dificultad.csv"))
    parser_evaluar.add_argument("--casos-borde", type=Path, default=Path("evaluacion/casos_borde.csv"))
    parser_evaluar.add_argument("--informe", type=Path, default=Path("resultados/evaluacion.md"))
    parser_evaluar.set_defaults(funcion=comando_evaluar)

    return parser


def main(argv: list[str] | None = None) -> int:
    # En una consola de Windows sin UTF-8, un carácter que no se puede mostrar no debe cortar la corrida.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    argumentos = construir_parser().parse_args(argv)
    cargar_entorno()

    try:
        return argumentos.funcion(argumentos)
    except (ErrorDeArchivo, ErrorDeConfiguracion, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
