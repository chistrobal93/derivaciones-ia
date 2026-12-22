import re
import unicodedata

MARCA_DE_DATO_OCULTO = re.compile(r"\[(?:RUT|TELEFONO|EMAIL|NUMERO|NOMBRE)\]")


def quitar_tildes_y_mayusculas(texto: str) -> str:
    # Cada letra se cambia por una sola letra: así se conservan las posiciones del texto original.
    return "".join(_simplificar_letra(letra) for letra in texto)


def _simplificar_letra(letra: str) -> str:
    letra_sin_tilde = unicodedata.normalize("NFD", letra)[0]
    return letra_sin_tilde.lower()[0]


def contar_palabras(texto: str) -> int:
    return len(texto.split())


def contar_palabras_utiles(texto: str) -> int:
    texto_sin_marcas = MARCA_DE_DATO_OCULTO.sub(" ", texto)
    palabras_con_letras = [palabra for palabra in texto_sin_marcas.split() if _tiene_letras(palabra)]
    return len(palabras_con_letras)


def _tiene_letras(palabra: str) -> bool:
    return any(caracter.isalpha() for caracter in palabra)


def primeras_palabras(texto: str, cantidad: int) -> str:
    return " ".join(texto.split()[:cantidad])
