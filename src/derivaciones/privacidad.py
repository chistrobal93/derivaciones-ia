import re
from dataclasses import dataclass, field

TIPOS_DE_DATO = ["rut", "telefono", "email", "numero", "nombre"]

MAYUSCULA = "A-ZÁÉÍÓÚÜÑ"
MINUSCULA = "a-záéíóúüñ"
PALABRA_DE_NOMBRE = rf"[{MAYUSCULA}][{MINUSCULA}]+(?:-[{MAYUSCULA}][{MINUSCULA}]+)?"
PARTICULA_DE_NOMBRE = r"(?:de|del|la|las|los|y)"
ANTES_DE_UN_NOMBRE = r"(?:[Pp]aciente|[Ss]r\.|[Ss]ra\.|[Ss]rta\.|[Dd]on|[Dd]oña|[Nn]ombre|[Ll]lamad[oa])"

# El orden importa: un RUT o un teléfono también calzan con «cifra de 8 dígitos o más».
PATRONES = [
    ("email", re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("rut", re.compile(r"(?<![\w.])(?:\d{1,2}\.\d{3}\.\d{3}|\d{7,8})-[\dkK](?!\w)")),
    ("telefono", re.compile(r"(?<![\w+])(?:\+?56[\s.-]?\d(?:[\s.-]?\d){7,8}|[29][\s.-]?\d{4}[\s.-]?\d{4})(?!\d)")),
    ("numero", re.compile(r"(?<![\w.])\d{8,}(?!\w)")),
]
# Los nombres solo se reconocen después de palabras como «Paciente» o «Sra.»: un nombre suelto no se oculta.
PATRON_DE_NOMBRE = re.compile(
    rf"\b(?P<antes>{ANTES_DE_UN_NOMBRE}:?\s+)"
    rf"(?P<nombre>{PALABRA_DE_NOMBRE}(?:\s+(?:{PARTICULA_DE_NOMBRE}\s+)*{PALABRA_DE_NOMBRE}){{1,3}})"
)


@dataclass(frozen=True)
class TextoOculto:
    texto: str
    conteos: dict[str, int]
    # Los datos originales quedan solo en memoria, para revisar que la IA no los repita.
    datos_originales: list[str] = field(default_factory=list, repr=False)

    @property
    def total(self) -> int:
        return sum(self.conteos.values())


def marca(tipo: str) -> str:
    return f"[{tipo.upper()}]"


def ocultar_datos_personales(texto: str | None) -> TextoOculto:
    texto_oculto = texto or ""
    conteos = dict.fromkeys(TIPOS_DE_DATO, 0)
    datos_originales = []

    # Los nombres van primero: así una cifra pegada a un nombre queda suelta y la reconoce su patrón.
    nombres = [coincidencia.group("nombre") for coincidencia in PATRON_DE_NOMBRE.finditer(texto_oculto)]
    texto_oculto = PATRON_DE_NOMBRE.sub(rf"\g<antes>{marca('nombre')}", texto_oculto)
    conteos["nombre"] = len(nombres)
    datos_originales.extend(nombres)

    for tipo, patron in PATRONES:
        encontrados = patron.findall(texto_oculto)
        texto_oculto = patron.sub(marca(tipo), texto_oculto)
        conteos[tipo] = len(encontrados)
        datos_originales.extend(encontrados)

    return TextoOculto(texto_oculto, conteos, datos_originales)


def contiene_datos_personales(texto: str, datos_originales: list[str] | None = None) -> bool:
    tiene_forma_de_dato = any(patron.search(texto) for _, patron in PATRONES)
    tiene_nombre = PATRON_DE_NOMBRE.search(texto) is not None
    if tiene_forma_de_dato or tiene_nombre:
        return True

    texto_simplificado = _simplificar(texto)
    datos_simplificados = [_simplificar(dato) for dato in datos_originales or [] if dato.strip()]
    return any(dato in texto_simplificado for dato in datos_simplificados)


def _simplificar(texto: str) -> str:
    return " ".join(texto.lower().split())
