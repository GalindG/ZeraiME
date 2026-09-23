import json
import os
import re
import time
import threading
from utils.paths_utils import get_appdata_dir

TAREAS_PATH = os.path.join(get_appdata_dir(), "tareas.json")
_tareas_lock = threading.Lock()

_MAPA_VERBOS_1A2 = {
    "tengo": "tienes", "debo": "debes", "he": "has", "estoy": "estás",
    "soy": "eres", "sé": "sabes", "se": None,
    "quiero": "quieres", "puedo": "puedes", "necesito": "necesitas",
    "voy": "vas", "vengo": "vienes", "salgo": "sales", "llego": "llegas",
    "entro": "entras", "regreso": "regresas", "vuelvo": "vuelves",
    "empiezo": "empiezas", "comienzo": "comienzas", "termino": "terminas",
    "acabo": "acabas", "pienso": "piensas", "creo": "crees",
    "hago": "haces", "digo": "dices", "veo": "ves", "oigo": "oyes",
    "traigo": "traes", "pongo": "pones", "llevo": "llevas", "mando": "mandas",
    "envio": "envías", "envío": "envías", "pago": "pagas", "compro": "compras",
    "estudio": "estudias", "trabajo": "trabajas", "entreno": "entrenas",
    "practico": "practicas", "reviso": "revisas", "llamo": "llamas",
    "escribo": "escribes", "leo": "lees", "cocino": "cocinas", "limpio": "limpias",
    "ordeno": "ordenas", "tomo": "tomas", "dejo": "dejas", "asisto": "asistes",
    "presento": "presentas", "entrego": "entregas", "preparo": "preparas",
    "arreglo": "arreglas", "ceno": "cenas", "almuerzo": "almuerzas",
    "desayuno": "desayunas", "duermo": "duermes", "descanso": "descansas",
    "recojo": "recoges", "busco": "buscas", "encuentro": "encuentras",
    "visito": "visitas", "hablo": "hablas", "pregunto": "preguntas",
    "confirmo": "confirmas", "reservo": "reservas", "subo": "subes",
    "bajo": "bajas", "saco": "sacas", "meto": "metes", "abro": "abres",
    "cierro": "cierras", "cambio": "cambias", "mudo": "mudas",
    "tenía": "tenías", "tenia": "tenías", "debía": "debías", "debia": "debías",
    "estaba": "estabas", "quería": "querías", "queria": "querías",
    "podía": "podías", "podia": "podías", "iba": "ibas", "había": "habías",
    "habia": "habías", "tendré": "tendrás", "tendre": "tendrás",
    "haré": "harás", "hare": "harás", "iré": "irás", "ire": "irás",
    "deberé": "deberás", "debere": "deberás",
    "me": "te", "mi": "tu", "mí": "ti", "mis": "tus", "conmigo": "contigo",
    "yo": "tú", "mio": "tuyo", "mío": "tuyo", "mia": "tuya", "mía": "tuya",
}
_MAPA_VERBOS_1A2 = {k: v for k, v in _MAPA_VERBOS_1A2.items() if v}

_PATRON_VERBOS_1A2 = re.compile(
    r'\b(?:' + '|'.join(sorted(_MAPA_VERBOS_1A2, key=len, reverse=True)) + r')\b',
    re.IGNORECASE | re.UNICODE,
)

_SUFIJOS_PRONOMINALES = (
    (re.compile(r'\b(\w+?)rme\b', re.UNICODE), r'\1rte'),
    (re.compile(r'\b(\w+?)ndome\b', re.UNICODE), r'\1ndote'),
)


def _preservar_mayuscula(original: str, nueva: str) -> str:
    if original[:1].isupper():
        return nueva[:1].upper() + nueva[1:]
    return nueva


def convertir_primera_a_segunda_persona(texto: str) -> str:
    """Reescribe verbos/pronombres en primera persona como segunda persona.

    "Tengo que hacer la tarea" -> "Tienes que hacer la tarea". Se usa al
    GUARDAR recordatorios para que al sonar se lean dirigidos al usuario y
    no como si fueran tareas de la asistente.
    """
    if not texto:
        return texto
    resultado = texto
    for patron, reemplazo in _SUFIJOS_PRONOMINALES:
        resultado = patron.sub(reemplazo, resultado)

    def _sustituir(match):
        palabra = match.group(0)
        nueva = _MAPA_VERBOS_1A2.get(palabra.lower())
        if not nueva:
            return palabra
        return _preservar_mayuscula(palabra, nueva)

    return _PATRON_VERBOS_1A2.sub(_sustituir, resultado)


def cargar_tareas() -> list:
    with _tareas_lock:
        if not os.path.exists(TAREAS_PATH): return []
        try:
            with open(TAREAS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []

def guardar_tareas(tareas: list):
    with _tareas_lock:
        os.makedirs(os.path.dirname(TAREAS_PATH), exist_ok=True)
        with open(TAREAS_PATH, "w", encoding="utf-8") as f:
            json.dump(tareas, f, indent=4, ensure_ascii=False)

def agregar_tarea(descripcion: str, timestamp_limite: float):
    descripcion = convertir_primera_a_segunda_persona(descripcion or "")
    tareas = cargar_tareas()
    nueva = {
        "id": int(time.time() * 1000),
        "descripcion": descripcion,
        "timestamp": timestamp_limite,
        "notificada": False
    }
    tareas.append(nueva)
    guardar_tareas(tareas)

def obtener_tareas_vencidas() -> list:
    tareas = cargar_tareas()
    vencidas = []
    ahora = time.time()
    for t in tareas:
        if not t.get("notificada") and t.get("timestamp", 0) <= ahora:
            vencidas.append(t)
    return vencidas

def marcar_notificada(id_tarea: int):
    tareas = cargar_tareas()
    for t in tareas:
        if t["id"] == id_tarea:
            t["notificada"] = True
    guardar_tareas(tareas)

def formatear_pendientes_texto() -> str:
    tareas = cargar_tareas()
    pendientes = [t for t in tareas if not t.get("notificada")]
    if not pendientes:
        return "No hay tareas pendientes."

    lineas = []
    for t in pendientes:
        fecha_str = time.strftime('%d/%m/%Y %H:%M', time.localtime(t['timestamp']))
        lineas.append(f"- {t['descripcion']} (Para: {fecha_str})")
    return "\n".join(lineas)