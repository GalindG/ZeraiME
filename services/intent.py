"""Enrutado por capacidad y evidencias; los nombres de proyectos no son reglas."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Intencion:
    capacidad: str
    seguimiento: bool = False
    ambigua: bool = False
    operacion: str = 'consultar'


def normalizar(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def detectar(text, modo_codigo=False, sesion=None):
    value = normalizar(text)
    modificar = bool(re.search(r'\b(agreg\w*|anad\w*|cambi\w*|modific\w*|edit\w*|corrig\w*|arregl\w*|termin\w*|continua\w*)\b', value))
    crear = bool(re.search(r'\b(crea\w*|constru\w*|desarroll\w*|implement\w*|gener\w*|haz\w*|escrib\w*)\b', value))
    operacion = 'modificar' if modificar else 'crear' if crear else 'consultar'
    if modo_codigo:
        return Intencion("codigo", bool(sesion and sesion.get("archivos")), operacion=operacion)
    action = bool(re.search(r"\b(crea\w*|constru\w*|desarroll\w*|implement\w*|gener\w*|haz\w*|escrib\w*|agreg\w*|anad\w*|cambi\w*|modific\w*|edit\w*|corrig\w*|arregl\w*|termin\w*|continua\w*|necesito|quiero|dame)\b", value))
    source = bool(re.search(r"```|\b(def\s+\w+\(|function\s+\w+\(|class\s+\w+[:{])", text))
    artifact = bool(re.search(r"\b(codigo|programa|aplicacion|app|script|software|proyecto|web|pagina|juego|servidor|dashboard|api|backend|frontend|componente|funcion|modulo)\b", value))
    path = bool(re.search(r"[\w./\\-]+\.(py|js|ts|tsx|jsx|html|css|json|go|rs|java|cpp|cs|sql)\b", value))
    existing = bool(sesion and sesion.get("archivos"))
    follow = existing and bool(re.search(r"\b(corrig\w*|arregl\w*|continua\w*|sigue|termin\w*|cambi\w*|modific\w*|agreg\w*|anad\w*|no funciona|falla)\b", value))
    if source or follow or (action and (artifact or path)):
        return Intencion("codigo", follow, operacion=operacion)
    file_action = action and bool(re.search(r"\b(archivo|carpeta|directorio|documento)\b", value))
    if file_action or re.search(r"\b(captura|screenshot|procesos)\b", value):
        return Intencion("herramientas", follow, operacion=operacion)
    return Intencion("chat", False, action, operacion)
