import re
from model.config_manager import cargar_configuracion

_PATRON_FACTUAL = re.compile(
    r'\b(qu[eé]\s+(es|son|significa|hace)|qui[eé]n|d[oó]nde|cu[aá]ndo|cu[aá]nto|'
    r'c[oó]mo\s+(se|funciona)|what\s+(is|are|does)|who|where|when|how\s+(does|do|to))\b',
    re.IGNORECASE
)

_PATRON_PERSONAL = re.compile(
    r'\b(me|te|mi|m[ií]|yo|t[uú]|tu|you|my|est[aá]s|eres|tienes|hablas|'
    r'conversas|sabes|puedes|quieres|haces|dices|sientes|piensas|crees|'
    r'hiciste|dijiste|viste|fuiste|extra[nñ]aste|recuerdas)\b',
    re.IGNORECASE
)

_PATRON_PREGUNTA = re.compile(
    r'[?¿]|\b(qu[eé]|cu[aá]l|cu[aá]les|qui[eé]n|qui[eé]nes|d[oó]nde|cu[aá]ndo|'
    r'c[oó]mo|cu[aá]nto|cu[aá]nta|cu[aá]ntos|cu[aá]ntas|por\s+qu[eé]|para\s+qu[eé]|'
    r'acaso)\b',
    re.IGNORECASE
)

_PATRON_IDENTIDAD = re.compile(r'\*\([^)]+\)\*\s*$')

_PATRON_PERSONAL_FUERTE = re.compile(
    r'\b(con\s+qui[eé]n|contigo|conmigo|me\s+llamo|mi\s+nombre\s+es|'
    r'est[aá]s\s+hablando|hablas\s+con|conversas\s+con|qui[eé]n\s+eres)\b',
    re.IGNORECASE
)

def inyectar_identidad_oculta(mensaje_original: str) -> str:
    if not mensaje_original:
        return mensaje_original

    if _PATRON_IDENTIDAD.search(mensaje_original):
        return mensaje_original

    es_personal_fuerte = bool(_PATRON_PERSONAL_FUERTE.search(mensaje_original))
    es_pregunta = bool(_PATRON_PREGUNTA.search(mensaje_original))

    if not es_pregunta and not es_personal_fuerte:
        return mensaje_original

    if not es_personal_fuerte and _PATRON_FACTUAL.search(mensaje_original):
        return mensaje_original

    if es_personal_fuerte or _PATRON_PERSONAL.search(mensaje_original):
        config = cargar_configuracion()
        nombre_usuario = config.get("nombre_usuario", "Usuario").strip()

        return f"{mensaje_original} *(Estas hablando con {nombre_usuario})*"

    return mensaje_original