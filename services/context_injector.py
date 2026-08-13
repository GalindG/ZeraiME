import re
from model.config_manager import cargar_configuracion

# =====================================================================
# 1. ESCUDO FACTUAL (Guard Clause)
# Bloquea preguntas enciclopédicas o informativas.
# Ejemplos: "¿Qué es...?", "¿Quién fue...?", "¿What is...?"
# =====================================================================
_PATRON_FACTUAL = re.compile(
    r'\b(qu[eé]\s+(es|son|significa|hace)|qui[eé]n|d[oó]nde|cu[aá]ndo|cu[aá]nto|'
    r'c[oó]mo\s+(se|funciona)|what\s+(is|are|does)|who|where|when|how\s+(does|do|to))\b',
    re.IGNORECASE
)

# =====================================================================
# 2. PATRÓN PERSONAL
# Atrapa pronombres personales o posesivos (Español/Inglés).
# =====================================================================
_PATRON_PERSONAL = re.compile(
    r'\b(me|te|mi|m[ií]|yo|t[uú]|tu|you|my)\b',
    re.IGNORECASE
)

# =====================================================================
# 3. PATRÓN DE IDENTIDAD YA INYECTADA (Nuevo)
# Detecta si la cadena termina con la estructura simbólica: *( ... )*
# =====================================================================
_PATRON_IDENTIDAD = re.compile(r'\*\([^)]+\)\*\s*$')

def inyectar_identidad_oculta(mensaje_original: str) -> str:
    """
    Evalúa si la pregunta es autoreferencial/afectiva usando filtros inteligentes.
    Evita falsos positivos en preguntas enciclopédicas (factuales).
    """
    if not mensaje_original:
        return mensaje_original

    # NUEVO FILTRO: Si el mensaje ya tiene inyectada una etiqueta de identidad
    # (por ejemplo, desde el pipeline de voz), lo dejamos intacto y salimos.
    if _PATRON_IDENTIDAD.search(mensaje_original):
        return mensaje_original

    # Filtro 1: Si no es pregunta, ignorar (Ej: "Me gusta el helado").
    if '?' not in mensaje_original:
        return mensaje_original

    # Filtro 2: ESCUDO FACTUAL.
    # Si pregunta "¿Que es My singing monsters?", el "que es" lo detiene aquí.
    if _PATRON_FACTUAL.search(mensaje_original):
        return mensaje_original

    # Filtro 3: Evaluación Gramatical (Pronombres).
    # Si llegó hasta aquí, es una pregunta, no es enciclopédica y revisamos si nos involucra.
    if _PATRON_PERSONAL.search(mensaje_original):
        config = cargar_configuracion()
        nombre_usuario = config.get("nombre_usuario", "Usuario").strip()

        return f"{mensaje_original} *(Estas hablando con {nombre_usuario})*"

    return mensaje_original