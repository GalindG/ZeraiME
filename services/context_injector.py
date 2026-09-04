import re
from model.config_manager import cargar_configuracion

_PATRON_FACTUAL = re.compile(
    r'\b(qu[eé]\s+(es|son|significa|hace)|qui[eé]n|d[oó]nde|cu[aá]ndo|cu[aá]nto|'
    r'c[oó]mo\s+(se|funciona)|what\s+(is|are|does)|who|where|when|how\s+(does|do|to))\b',
    re.IGNORECASE
)

_PATRON_PERSONAL = re.compile(
    r'\b(me|te|mi|m[ií]|yo|t[uú]|tu|you|my)\b',
    re.IGNORECASE
)

_PATRON_IDENTIDAD = re.compile(r'\*\([^)]+\)\*\s*$')

def inyectar_identidad_oculta(mensaje_original: str) -> str:
    if not mensaje_original:
        return mensaje_original

    if _PATRON_IDENTIDAD.search(mensaje_original):
        return mensaje_original

    if '?' not in mensaje_original:
        return mensaje_original

    if _PATRON_FACTUAL.search(mensaje_original):
        return mensaje_original

    if _PATRON_PERSONAL.search(mensaje_original):
        config = cargar_configuracion()
        nombre_usuario = config.get("nombre_usuario", "Usuario").strip()

        return f"{mensaje_original} *(Estas hablando con {nombre_usuario})*"

    return mensaje_original