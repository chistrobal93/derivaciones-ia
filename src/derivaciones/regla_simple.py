import re
from dataclasses import dataclass

from .modelos import MAX_PALABRAS_EXPLICACION, PREFERENTE, REGULAR, REVISION_HUMANA, URGENTE
from .texto import contar_palabras, primeras_palabras, quitar_tildes_y_mayusculas

# Cada término es una expresión regular en minúsculas y sin tildes que calza con palabras completas.
# Las listas se escribieron una sola vez, desde la guía y vocabulario clínico general, sin mirar las etiquetas.
TERMINOS_POR_ESPECIALIDAD = {
    "Cardiología": [
        "pecho", "toracic[oa]", "corazon", "cardiac[oa]", "palpitacion(?:es)?", "arritmias?",
        "taquicardias?", "hipertension", "presion arterial", "soplos?", "infartos?", "anginas?",
        "desmayos?", "sincopes?", "electrocardiogramas?",
    ],
    "Traumatología": [
        "fracturas?", "esguinces?", "luxacion(?:es)?", "tobillos?", "rodillas?", "hombros?",
        "munecas?", "caderas?", "codos?", "columna", "lumbar", "espalda", "cervical", "huesos?",
        "articulacion(?:es)?", "tendon(?:es)?", "tendinitis", "meniscos?", "ligamentos?",
        "caidas?", "traumatismos?", "artrosis",
    ],
    "Dermatología": [
        "piel", "lunar(?:es)?", "nevus", "manchas?", "erupcion(?:es)?", "sarpullidos?",
        "ampollas?", "acne", "eccemas?", "dermatitis", "psoriasis", "picazon", "prurito",
        "verrugas?", "urticaria", "cuero cabelludo",
    ],
    "Gastroenterología": [
        "abdominal", "abdomen", "estomago", "gastric[oa]", "gastritis", "reflujo", "acidez",
        "tragar", "disfagia", "deposiciones", "heces", "diarreas?", "estrenimiento",
        "constipacion", "vomitos?", "sangrado digestivo", "higado", "hepatic[oa]", "colon",
        "hemorroides", "endoscopias?", "colonoscopias?",
    ],
    "Salud mental": [
        "animo", "depresion", "depresiv[oa]", "ansiedad", "angustia", "panico", "insomnio",
        "suicidio", "suicida", "quitarse la vida", "hacerse dano", "autolesion(?:es)?",
        "psiquiatric[oa]", "psicologic[oa]", "estres", "llanto",
    ],
}
TERMINOS_URGENTE = [
    "opresiv[oa]", "desmayos?", "sangrado digestivo", "perdida de fuerza", "esfinter(?:es)?",
    "fractura expuesta", "suicidio", "suicida", "ampollas?",
]
TERMINOS_PREFERENTE = [
    "persistente", "no mejora", "lunar(?:es)? que cambia(?:n)?", "baja de peso", "tragar",
    "hipertension sin control", "presion (?:arterial )?sin control", "no controlad[oa]",
]
MAX_TERMINOS_CITADOS = 3


def _compilar(terminos: list[str]) -> list[re.Pattern]:
    return [re.compile(r"\b" + termino.replace(" ", r"\s+") + r"\b") for termino in terminos]


PATRONES_POR_ESPECIALIDAD = {
    especialidad: _compilar(terminos) for especialidad, terminos in TERMINOS_POR_ESPECIALIDAD.items()
}
PATRONES_URGENTE = _compilar(TERMINOS_URGENTE)
PATRONES_PREFERENTE = _compilar(TERMINOS_PREFERENTE)


@dataclass(frozen=True)
class PropuestaReglaSimple:
    especialidad: str
    urgencia: str
    terminos_especialidad: list[str]
    terminos_urgencia: list[str]
    inicio_del_texto: str


def aplicar_regla_simple(texto: str) -> PropuestaReglaSimple:
    # Si dos especialidades empatan, gana la primera de la lista.
    especialidad = "Otra"
    terminos_especialidad = []
    for posible_especialidad, patrones in PATRONES_POR_ESPECIALIDAD.items():
        terminos = buscar_terminos(patrones, texto)
        if len(terminos) > len(terminos_especialidad):
            especialidad = posible_especialidad
            terminos_especialidad = terminos

    terminos_urgente = buscar_terminos(PATRONES_URGENTE, texto)
    terminos_preferente = buscar_terminos(PATRONES_PREFERENTE, texto)
    if terminos_urgente:
        urgencia = URGENTE
        terminos_urgencia = terminos_urgente
    elif terminos_preferente:
        urgencia = PREFERENTE
        terminos_urgencia = terminos_preferente
    else:
        urgencia = REGULAR
        terminos_urgencia = []

    return PropuestaReglaSimple(
        especialidad, urgencia, terminos_especialidad, terminos_urgencia, _inicio_del_texto(texto)
    )


def buscar_terminos(patrones: list[re.Pattern], texto: str) -> list[str]:
    texto_sin_tildes = quitar_tildes_y_mayusculas(texto)
    posiciones = sorted(
        (coincidencia.start(), coincidencia.end())
        for patron in patrones
        for coincidencia in patron.finditer(texto_sin_tildes)
    )

    terminos = []
    terminos_vistos = set()
    for inicio, fin in posiciones:
        termino = " ".join(texto[inicio:fin].split())
        termino_sin_tildes = quitar_tildes_y_mayusculas(termino)
        if termino_sin_tildes not in terminos_vistos:
            terminos_vistos.add(termino_sin_tildes)
            terminos.append(termino)
    return terminos


def _inicio_del_texto(texto: str) -> str:
    primera_oracion = re.split(r"(?<=[.;:!?])\s+", texto.strip(), maxsplit=1)[0]
    return primeras_palabras(primera_oracion, 6).rstrip(".,;:!?")


def explicar_regla_simple(
    propuesta_regla_simple: PropuestaReglaSimple, prefijo: str = "Regla", urgencia: str | None = None
) -> str:
    urgencia_propuesta = urgencia or propuesta_regla_simple.urgencia

    # Se citan menos términos hasta que la explicación quepa en 30 palabras.
    for cantidad in range(MAX_TERMINOS_CITADOS, 0, -1):
        explicacion = _armar_explicacion(prefijo, propuesta_regla_simple, urgencia_propuesta, cantidad)
        if contar_palabras(explicacion) <= MAX_PALABRAS_EXPLICACION:
            break

    return explicacion


def _armar_explicacion(prefijo: str, propuesta_regla_simple: PropuestaReglaSimple, urgencia: str, cantidad: int) -> str:
    terminos_especialidad = propuesta_regla_simple.terminos_especialidad[:cantidad]
    terminos_urgencia = propuesta_regla_simple.terminos_urgencia[:cantidad]

    if terminos_especialidad:
        verbo = _verbo(terminos_especialidad)
        parte_especialidad = f"{_citar(terminos_especialidad)} {verbo} {propuesta_regla_simple.especialidad}"
    elif propuesta_regla_simple.inicio_del_texto:
        inicio_del_texto = propuesta_regla_simple.inicio_del_texto
        parte_especialidad = f"sin términos de especialidad (texto: «{inicio_del_texto}»), queda Otra"
    else:
        parte_especialidad = "texto vacío, queda Otra"

    if terminos_urgencia:
        parte_urgencia = f"{_citar(terminos_urgencia)} {_verbo(terminos_urgencia)} {urgencia}"
    elif urgencia == REVISION_HUMANA:
        parte_urgencia = "sin términos de urgencia, pasa a revisión humana"
    else:
        parte_urgencia = f"sin términos de urgencia, queda {urgencia}"

    return f"{prefijo}: {parte_especialidad}; {parte_urgencia}."


def _citar(terminos: list[str]) -> str:
    return ", ".join(f"«{termino}»" for termino in terminos)


def _verbo(terminos: list[str]) -> str:
    return "indica" if len(terminos) == 1 else "indican"
