from collections import Counter
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from statistics import mean

from .archivos import escribir_csv, leer_filas_por_id, leer_propuestas_detalladas
from .modelos import ESPECIALIDADES, PREFERENTE, REGULAR, REVISION_HUMANA, URGENCIAS, URGENTE

NIVEL_DE_URGENCIA = {REGULAR: 0, PREFERENTE: 1, URGENTE: 2}
URGENCIAS_DE_LAS_ETIQUETAS = [URGENTE, PREFERENTE, REGULAR]
RESULTADOS_ERRADOS = ["subestimada", "sobreestimada", "sin propuesta"]
# El orden de las carpetas conocidas es también el orden de los sistemas en el informe.
NOMBRE_POR_CARPETA = {
    "regla_simple": "Regla simple",
    "respaldo_sin_ia": "Respaldo seguro",
    "claude-haiku-5-5": "IA: Claude Haiku 5.5",
    "claude-opus-5-5": "IA: Claude Opus 5.5",
}
NOMBRE_POR_DIFICULTAD = {
    "negacion": "Síntoma negado",
    "urgente_sin_termino": "Urgente sin término de la guía",
    "dato_personal": "Con datos personales",
    "especialidad_otra": "Especialidad «Otra»",
    "directo": "Directo",
}


@dataclass(frozen=True)
class Caso:
    derivacion_id: str
    especialidad_real: str
    urgencia_real: str
    especialidad_propuesta: str
    urgencia_propuesta: str
    explicacion: str
    dificultades: list[str]
    resultado_urgencia: str
    especialidad_correcta: bool
    es_error_grave: bool


@dataclass(frozen=True)
class Sistema:
    nombre: str
    casos: list[Caso]
    urgencias_sin_etiqueta: list[str]
    propuestas_detalladas: list[dict]
    urgencias_casos_borde: dict[str, str]


@dataclass(frozen=True)
class Metricas:
    sistema: str
    casos: int
    urgentes: int
    urgentes_seguras: int
    urgente_a_regular: int
    revision_humana: int
    urgencia_correcta: int
    especialidad_correcta: int
    subestimadas: int
    sobreestimadas: int
    filas_procesadas: int
    respaldos: int
    llamadas_ia: int
    tokens_entrada: int
    tokens_salida: int
    costo_total_usd: float | None
    costo_medio_usd: float | None
    latencia_media_ms: float | None


def evaluar(
    carpetas: list[Path], ruta_etiquetas: Path, ruta_dificultad: Path, ruta_casos_borde: Path, ruta_informe: Path
) -> list[Metricas]:
    etiquetas = leer_filas_por_id(ruta_etiquetas)
    dificultades_por_id = leer_dificultades(ruta_dificultad)
    casos_borde = leer_filas_por_id(ruta_casos_borde) if ruta_casos_borde.exists() else {}

    sistemas = [cargar_sistema(carpeta, etiquetas, dificultades_por_id) for carpeta in carpetas]
    metricas_por_sistema = [calcular_metricas(sistema) for sistema in sistemas]

    escribir_informe(ruta_informe, sistemas, metricas_por_sistema, casos_borde)
    columnas = [campo.name for campo in fields(Metricas)]
    filas = [asdict(metricas) for metricas in metricas_por_sistema]
    escribir_csv(ruta_informe.with_name("metricas.csv"), columnas, filas)

    return metricas_por_sistema


def carpetas_de_sistemas(raiz: Path) -> list[Path]:
    if not raiz.exists():
        return []

    carpetas = [carpeta for carpeta in raiz.iterdir() if (carpeta / "salida.csv").exists()]
    return sorted(carpetas, key=_orden_de_la_carpeta)


def _orden_de_la_carpeta(carpeta: Path) -> tuple[int, str]:
    carpetas_conocidas = list(NOMBRE_POR_CARPETA)
    if carpeta.name in carpetas_conocidas:
        return carpetas_conocidas.index(carpeta.name), carpeta.name

    return len(carpetas_conocidas), carpeta.name


def leer_dificultades(ruta: Path) -> dict[str, list[str]]:
    if not ruta.exists():
        return {}

    filas_por_id = leer_filas_por_id(ruta)
    return {
        derivacion_id: separar_por_barras(fila.get("dificultad", ""))
        for derivacion_id, fila in filas_por_id.items()
    }


def separar_por_barras(texto: str) -> list[str]:
    return [parte for parte in texto.split("|") if parte]


def cargar_sistema(carpeta: Path, etiquetas: dict[str, dict], dificultades_por_id: dict[str, list[str]]) -> Sistema:
    propuestas = leer_filas_por_id(carpeta / "salida.csv")

    casos = []
    for derivacion_id, etiqueta in etiquetas.items():
        propuesta = propuestas.get(derivacion_id, {})
        caso = crear_caso(derivacion_id, etiqueta, propuesta, dificultades_por_id.get(derivacion_id, []))
        casos.append(caso)

    urgencias_sin_etiqueta = [
        propuesta.get("urgencia", "")
        for derivacion_id, propuesta in propuestas.items()
        if derivacion_id not in etiquetas
    ]

    ruta_casos_borde = carpeta / "casos_borde" / "salida.csv"
    propuestas_casos_borde = leer_filas_por_id(ruta_casos_borde) if ruta_casos_borde.exists() else {}
    urgencias_casos_borde = {
        caso_id: propuesta.get("urgencia", "") for caso_id, propuesta in propuestas_casos_borde.items()
    }

    return Sistema(
        nombre=NOMBRE_POR_CARPETA.get(carpeta.name, carpeta.name),
        casos=casos,
        urgencias_sin_etiqueta=urgencias_sin_etiqueta,
        propuestas_detalladas=list(leer_propuestas_detalladas(carpeta / "salida_detallada.jsonl").values()),
        urgencias_casos_borde=urgencias_casos_borde,
    )


def crear_caso(derivacion_id: str, etiqueta: dict, propuesta: dict, dificultades: list[str]) -> Caso:
    especialidad_real = etiqueta["especialidad"]
    urgencia_real = etiqueta["urgencia"]
    especialidad_propuesta = propuesta.get("especialidad", "")
    urgencia_propuesta = propuesta.get("urgencia", "")

    return Caso(
        derivacion_id=derivacion_id,
        especialidad_real=especialidad_real,
        urgencia_real=urgencia_real,
        especialidad_propuesta=especialidad_propuesta,
        urgencia_propuesta=urgencia_propuesta,
        explicacion=propuesta.get("explicacion", ""),
        dificultades=dificultades,
        resultado_urgencia=comparar_urgencia(urgencia_propuesta, urgencia_real),
        especialidad_correcta=especialidad_propuesta == especialidad_real,
        es_error_grave=urgencia_real == URGENTE and urgencia_propuesta == REGULAR,
    )


def comparar_urgencia(urgencia_propuesta: str, urgencia_real: str) -> str:
    if urgencia_propuesta == REVISION_HUMANA:
        return "revisión humana"
    if urgencia_propuesta not in NIVEL_DE_URGENCIA:
        return "sin propuesta"
    if urgencia_propuesta == urgencia_real:
        return "correcta"
    if NIVEL_DE_URGENCIA[urgencia_propuesta] < NIVEL_DE_URGENCIA[urgencia_real]:
        return "subestimada"
    return "sobreestimada"


def calcular_metricas(sistema: Sistema) -> Metricas:
    casos = sistema.casos
    urgentes = [caso for caso in casos if caso.urgencia_real == URGENTE]
    casos_por_resultado = Counter(caso.resultado_urgencia for caso in casos)

    propuestas_detalladas = sistema.propuestas_detalladas
    costos = [propuesta["costo_usd"] for propuesta in propuestas_detalladas if propuesta.get("costo_usd") is not None]
    latencias = [
        propuesta["latencia_ms"] for propuesta in propuestas_detalladas if propuesta.get("latencia_ms") is not None
    ]
    costo_total = sum(costos) if costos else None
    costo_medio = costo_total / len(propuestas_detalladas) if costos else None

    return Metricas(
        sistema=sistema.nombre,
        casos=len(casos),
        urgentes=len(urgentes),
        urgentes_seguras=sum(1 for caso in urgentes if caso.urgencia_propuesta in (URGENTE, REVISION_HUMANA)),
        urgente_a_regular=sum(1 for caso in casos if caso.es_error_grave),
        revision_humana=casos_por_resultado["revisión humana"],
        urgencia_correcta=casos_por_resultado["correcta"],
        especialidad_correcta=sum(1 for caso in casos if caso.especialidad_correcta),
        subestimadas=casos_por_resultado["subestimada"],
        sobreestimadas=casos_por_resultado["sobreestimada"],
        filas_procesadas=len(propuestas_detalladas),
        respaldos=sum(1 for propuesta in propuestas_detalladas if propuesta.get("origen") == "respaldo"),
        llamadas_ia=sum(propuesta.get("intentos") or 0 for propuesta in propuestas_detalladas),
        tokens_entrada=sum(propuesta.get("tokens_entrada") or 0 for propuesta in propuestas_detalladas),
        tokens_salida=sum(propuesta.get("tokens_salida") or 0 for propuesta in propuestas_detalladas),
        costo_total_usd=costo_total,
        costo_medio_usd=costo_medio,
        latencia_media_ms=mean(latencias) if latencias else None,
    )


def escribir_informe(
    ruta: Path, sistemas: list[Sistema], metricas_por_sistema: list[Metricas], casos_borde: dict[str, dict]
) -> None:
    lineas = [
        "# Evaluación contra las derivaciones etiquetadas",
        "",
        "Generado con `python -m derivaciones evaluar`; no se edita a mano.",
        "Todas las salidas son propuestas: la decisión final la toma una persona.",
        "",
        *_seccion_metricas(metricas_por_sistema),
        *_seccion_consumo(sistemas, metricas_por_sistema),
        *_seccion_matrices(sistemas),
        *_seccion_errores_por_grupo(sistemas),
        *_seccion_casos_con_error(sistemas),
        *_seccion_sin_etiqueta(sistemas),
        *_seccion_casos_borde(sistemas, casos_borde),
    ]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(lineas).rstrip() + "\n", encoding="utf-8")


def _seccion_metricas(metricas_por_sistema: list[Metricas]) -> list[str]:
    filas = []
    for metricas in metricas_por_sistema:
        cumple_ca1 = metricas.urgente_a_regular == 0
        estado_ca1 = "cumple CA1" if cumple_ca1 else "NO cumple CA1"
        filas.append([
            metricas.sistema,
            _con_porcentaje(metricas.urgentes_seguras, metricas.urgentes),
            f"{metricas.urgente_a_regular} ({estado_ca1})",
            _con_porcentaje(metricas.revision_humana, metricas.casos),
            _con_porcentaje(metricas.urgencia_correcta, metricas.casos),
            _con_porcentaje(metricas.especialidad_correcta, metricas.casos),
            metricas.subestimadas,
            metricas.sobreestimadas,
        ])

    encabezados = [
        "Sistema", "Urgentes seguras", "Urgente → Regular", "Revisión humana", "Urgencia exacta",
        "Especialidad exacta", "Subestimadas", "Sobreestimadas",
    ]
    return [
        "## Métricas por sistema",
        "",
        *_tabla(encabezados, filas),
        "- **Urgentes seguras** (métrica principal): Urgentes que quedan como Urgente o Revisión humana.",
        "- **Urgente → Regular**: el error más grave (R3); CA1 exige cero.",
        "- **Revisión humana**: cuántas derivaciones se dejan a una persona; es el costo de la seguridad.",
        "- **Urgencia exacta**: igual a la etiqueta; Revisión humana cuenta como no exacta.",
        "- **Subestimadas / sobreestimadas**: urgencia menor / mayor que la etiqueta; no cuentan las de revisión humana.",
        "",
    ]


def _seccion_consumo(sistemas: list[Sistema], metricas_por_sistema: list[Metricas]) -> list[str]:
    filas = [_fila_de_consumo(sistema, metricas) for sistema, metricas in zip(sistemas, metricas_por_sistema)]
    encabezados = [
        "Sistema", "Filas procesadas", "Llamadas a la IA", "Respaldos (motivo)", "Tokens de entrada",
        "Tokens de salida", "Costo total", "Costo medio por derivación", "Tiempo medio con IA",
    ]
    return [
        "## Consumo por corrida",
        "",
        *_tabla(encabezados, filas),
        "- **Filas procesadas**: las de la corrida, etiquetadas o no; puede cubrir solo las etiquetadas.",
        "- **Tokens de salida**: incluyen el razonamiento interno del modelo, que se cobra como salida.",
        "- **Costo**: estimado con el precio por millón de tokens del modelo (ver `src/derivaciones/config.py`).",
        "",
    ]


def _fila_de_consumo(sistema: Sistema, metricas: Metricas) -> list:
    motivos = Counter(
        propuesta.get("motivo_respaldo")
        for propuesta in sistema.propuestas_detalladas
        if propuesta.get("origen") == "respaldo"
    )
    motivos_con_cantidad = [f"{motivo} {cantidad}" for motivo, cantidad in motivos.most_common() if motivo]
    respaldos = str(metricas.respaldos)
    if motivos_con_cantidad:
        respaldos += f" ({', '.join(motivos_con_cantidad)})"

    if metricas.llamadas_ia:
        costo_total = _en_dolares(metricas.costo_total_usd, 4)
        costo_medio = _en_dolares(metricas.costo_medio_usd, 5)
    else:
        costo_total = "US$ 0"
        costo_medio = "US$ 0"

    if metricas.latencia_media_ms is None:
        tiempo_medio = "—"
    else:
        tiempo_medio = f"{_con_coma(metricas.latencia_media_ms / 1000, 1)} s"

    return [
        metricas.sistema,
        metricas.filas_procesadas,
        metricas.llamadas_ia or "—",
        respaldos,
        metricas.tokens_entrada or "—",
        metricas.tokens_salida or "—",
        costo_total,
        costo_medio,
        tiempo_medio,
    ]


def _seccion_matrices(sistemas: list[Sistema]) -> list[str]:
    lineas = ["## Matriz de confusión de urgencia", "", "Filas: etiqueta. Columnas: propuesta.", ""]
    for sistema in sistemas:
        conteo = Counter((caso.urgencia_real, caso.urgencia_propuesta) for caso in sistema.casos)
        filas = []
        for urgencia_real in URGENCIAS_DE_LAS_ETIQUETAS:
            cantidades = [conteo[(urgencia_real, urgencia)] for urgencia in URGENCIAS]
            filas.append([urgencia_real, *cantidades])
        lineas += [f"### {sistema.nombre}", "", *_tabla(["Etiqueta", *URGENCIAS], filas)]
    return lineas


def _seccion_errores_por_grupo(sistemas: list[Sistema]) -> list[str]:
    encabezados = [
        "Grupo", "Casos", "Urgencia correcta", "Revisión humana", "Subestimadas", "Sobreestimadas",
        "Especialidad errada",
    ]
    lineas = [
        "## Errores por tipo de derivación",
        "",
        "Cada caso cuenta en su especialidad, en su urgencia y en cada una de sus dificultades.",
        "",
    ]
    for sistema in sistemas:
        filas = [_resumir_grupo(nombre, casos) for nombre, casos in _agrupar_casos(sistema.casos)]
        lineas += [f"### {sistema.nombre}", "", *_tabla(encabezados, filas)]
    return lineas


def _agrupar_casos(casos: list[Caso]) -> list[tuple[str, list[Caso]]]:
    grupos = []
    for especialidad in ESPECIALIDADES:
        casos_del_grupo = [caso for caso in casos if caso.especialidad_real == especialidad]
        grupos.append((f"Especialidad: {especialidad}", casos_del_grupo))
    for urgencia in URGENCIAS_DE_LAS_ETIQUETAS:
        casos_del_grupo = [caso for caso in casos if caso.urgencia_real == urgencia]
        grupos.append((f"Urgencia: {urgencia}", casos_del_grupo))
    for clave, nombre in NOMBRE_POR_DIFICULTAD.items():
        casos_del_grupo = [caso for caso in casos if clave in caso.dificultades]
        grupos.append((f"Dificultad: {nombre}", casos_del_grupo))

    return [(nombre, casos_del_grupo) for nombre, casos_del_grupo in grupos if casos_del_grupo]


def _resumir_grupo(nombre: str, casos: list[Caso]) -> list:
    casos_por_resultado = Counter(caso.resultado_urgencia for caso in casos)
    especialidad_errada = sum(1 for caso in casos if not caso.especialidad_correcta)
    return [
        nombre,
        len(casos),
        casos_por_resultado["correcta"],
        casos_por_resultado["revisión humana"],
        casos_por_resultado["subestimada"],
        casos_por_resultado["sobreestimada"],
        especialidad_errada,
    ]


def _seccion_casos_con_error(sistemas: list[Sistema]) -> list[str]:
    encabezados = ["ID", "Etiqueta", "Propuesta", "Resultado", "Dificultad", "Explicación"]
    lineas = ["## Casos con error", ""]
    for sistema in sistemas:
        filas = [_fila_de_error(caso) for caso in sistema.casos if _tiene_error(caso)]
        lineas += [f"### {sistema.nombre} ({len(filas)} casos)", "", *_tabla(encabezados, filas)]
    return lineas


def _tiene_error(caso: Caso) -> bool:
    urgencia_errada = caso.resultado_urgencia in RESULTADOS_ERRADOS
    return urgencia_errada or not caso.especialidad_correcta


def _fila_de_error(caso: Caso) -> list:
    resultado = caso.resultado_urgencia
    if caso.es_error_grave:
        resultado = f"**GRAVE** {resultado}"
    if not caso.especialidad_correcta:
        resultado += ", especialidad errada"

    dificultades = ", ".join(NOMBRE_POR_DIFICULTAD.get(clave, clave) for clave in caso.dificultades)
    return [
        caso.derivacion_id,
        f"{caso.especialidad_real} / {caso.urgencia_real}",
        f"{caso.especialidad_propuesta or '—'} / {caso.urgencia_propuesta or '—'}",
        resultado,
        dificultades or "—",
        caso.explicacion,
    ]


def _seccion_sin_etiqueta(sistemas: list[Sistema]) -> list[str]:
    filas = []
    sistemas_solo_con_etiquetadas = []
    for sistema in sistemas:
        if not sistema.urgencias_sin_etiqueta:
            sistemas_solo_con_etiquetadas.append(sistema.nombre)
            continue

        conteo = Counter(sistema.urgencias_sin_etiqueta)
        cantidades = [conteo[urgencia] for urgencia in URGENCIAS]
        filas.append([sistema.nombre, *cantidades, len(sistema.urgencias_sin_etiqueta)])

    lineas = [
        "## Propuestas para las derivaciones sin etiqueta",
        "",
        "No hay respuesta oficial para estas; solo se muestra cómo se reparten.",
        "",
    ]
    if filas:
        lineas += _tabla(["Sistema", *URGENCIAS, "Total"], filas)
    if sistemas_solo_con_etiquetadas:
        lineas += [f"No se corrieron sobre las sin etiqueta: {', '.join(sistemas_solo_con_etiquetadas)}.", ""]
    return lineas


def _seccion_casos_borde(sistemas: list[Sistema], casos_borde: dict[str, dict]) -> list[str]:
    sistemas_con_casos_borde = [sistema for sistema in sistemas if sistema.urgencias_casos_borde]
    if not casos_borde or not sistemas_con_casos_borde:
        return []

    filas = []
    aceptables_por_sistema = Counter()
    for caso_id, caso in casos_borde.items():
        urgencias_aceptables = separar_por_barras(caso.get("urgencias_aceptables", ""))
        fila = [caso_id, caso.get("descripcion", ""), " o ".join(urgencias_aceptables)]
        for sistema in sistemas_con_casos_borde:
            urgencia = sistema.urgencias_casos_borde.get(caso_id, "—")
            es_aceptable = urgencia in urgencias_aceptables
            if es_aceptable:
                aceptables_por_sistema[sistema.nombre] += 1
            marca = "✓" if es_aceptable else "✗"
            fila.append(f"{marca} {urgencia}")
        filas.append(fila)

    nombres = [sistema.nombre for sistema in sistemas_con_casos_borde]
    resumen = "; ".join(f"{nombre} {aceptables_por_sistema[nombre]}/{len(casos_borde)}" for nombre in nombres)
    return [
        "## Textos ambiguos o vacíos",
        "",
        "Casos inventados para probar los bordes (`evaluacion/casos_borde.csv`).",
        "",
        *_tabla(["Caso", "Qué prueba", "Aceptable", *nombres], filas),
        f"Aceptables: {resumen}.",
        "",
    ]


def _tabla(encabezados: list[str], filas: list[list]) -> list[str]:
    lineas = ["| " + " | ".join(encabezados) + " |", "|" + "---|" * len(encabezados)]
    for fila in filas:
        celdas = [str(celda).replace("|", "\\|") for celda in fila]
        lineas.append("| " + " | ".join(celdas) + " |")
    lineas.append("")
    return lineas


def _con_porcentaje(parte: int, total: int) -> str:
    if not total:
        return "—"

    return f"{parte}/{total} ({round(100 * parte / total)} %)"


def _con_coma(valor: float, decimales: int) -> str:
    return f"{valor:.{decimales}f}".replace(".", ",")


def _en_dolares(valor: float | None, decimales: int) -> str:
    if valor is None:
        return "sin precio"

    return f"US$ {_con_coma(valor, decimales)}"
