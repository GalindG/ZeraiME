import os
import re
import threading
import difflib
import time
import requests
from collections import deque
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from utils.system_tools import abrir_programa, ejecutar_comando_os, leer_bateria, leer_ubicacion, obtener_clima_actual, obtener_ubicacion_actual
from services.web_search import obtener_contexto_factual, obtener_receta_estructurada
from model.config_manager import cargar_configuracion
from model.memory_manager import extraer_y_guardar, formatear_memoria_para_prompt, cargar_memoria
from model.code_verifier import verificar_codigo
from services.gender_corrector import corregir_genero
from services.chistes_manager import obtener_chiste

_turno_ligero_pendiente = False
_turno_ligero_lock = threading.Lock()
_memoria_prefill_reciente: dict = {}
_memoria_prefill_lock = threading.Lock()
COOLDOWN_PREFILL_SEGUNDOS = 240
from model.constantes import (
    MODELO_CHAT, MODELO_CODIGO, obtener_config_api, api_key_configurada,
)
from services.api_client import ClienteAPIOnline, ErrorAPI
from services.generation import ResultadoGeneracion, normalizar_resultado
from services.continuation import completar_generacion
from model.provider_config import api_disponible
from utils.workspace import (
    detectar_peticion_workspace, listar_ws, leer_archivo_ws,
    formatear_listado, formatear_contenido,
)

KEEP_ALIVE = "30m"
MAX_MENSAJES_MEMORIA = 30
TIMEOUT_OLLAMA_SEGUNDOS = 1800.0
# Máximo sin recibir NINGÚN token del stream antes de abortarlo (Ollama/ROCm
# puede colgarse a mitad de generación; el total sigue siendo el de arriba).
TIMEOUT_LECTURA_STREAM = 240.0
# Temperatura del canal ALTERNO: reintentos quirúrgicos del bucle. A temp 0
# el modelo pequeño repite literalmente el mismo fallo; con diversidad el
# oráculo Node puede elegir entre variantes realmente distintas.
TEMPERATURA_ALTERNA = 0.85
CODE_MAX_TOKENS = 1024            # piso para ediciones puntuales (baratas)
CODE_MAX_TOKENS_CODIGO = 4096     # piso para generar código nuevo (no cortar)
CODE_MAX_TOKENS_TOPE = 65536      # máximo real que acepta la API (sin recortes)
CODE_PENALIZACION_BASE = 1.05
MAX_CARACTERES_ARCHIVO_ADJUNTO = 3500
STOP_API_CHAT = ("\nUsuario:", "\nTú:", "\nTu:")


def _hay_internet() -> bool:
    try:
        from services.web_search import verificar_conexion
        return bool(verificar_conexion())
    except Exception:
        return False


def _rol_api_para_modelo(modelo: str):
    """Devuelve 'chat' o 'codigo' si ese rol está en Modo API; si no, None."""
    try:
        config = cargar_configuracion()
    except Exception:
        return None
    if modelo == MODELO_CHAT and config.get("modo_api_chat", False):
        return "chat"
    if modelo == MODELO_CODIGO and config.get("modo_api_codigo", False):
        return "codigo"
    return None


def descargar_modelo_local(nombre: str) -> bool:
    """Apaga un modelo local en Ollama (keep_alive=0) para liberar RAM/VRAM."""
    try:
        requests.post(
            "http://localhost:11434/api/generate",
            json={"model": nombre, "keep_alive": 0},
            timeout=3,
        )
        print(f"[SISTEMA] Modelo local descargado de memoria: {nombre}")
        return True
    except Exception as e:
        print(f"[ERROR] No se pudo descargar el modelo local {nombre}: {e}")
        return False

CHAT_TEMPERATURA_BASE = 0.7
CHAT_PENALIZACION_BASE = 1.15
CHAT_MAX_TOKENS_CORTO = 150
CHAT_MAX_TOKENS_LARGO = 400
CHAT_MAX_TOKENS_API_CORTO = 800
CHAT_MAX_TOKENS_API_EXPLICATIVO = 2200
CHAT_MAX_TOKENS_API_LARGO = 2500
CHAT_NUM_CTX = 4096

_PALABRAS_BATERIA_INEQUIVOCAS = ("bateria", "batería")
_PALABRA_AMBIGUA_PILA = "pila"
_historial_chat: list = []
_historial_tecnico: deque = deque(maxlen=MAX_MENSAJES_MEMORIA)
_historial_lock = threading.Lock()

_llm_cache: dict = {}
_llm_cache_lock = threading.Lock()
_generacion_lock = threading.Lock()

_ultimo_turno_tecnico: bool = False

_PATRON_ETIQUETA_VOZ = re.compile(
    r'\*\(\s*(?:Est[aá]s hablando con|Quien te habla NO es)\s+.+?\)\*\s*$',
    re.IGNORECASE,
)

_VERBOS_EDICION_PURA = (
    "quita los comentarios", "quitale los comentarios", "elimina los comentarios",
    "sin comentarios", "borra los comentarios", "quita el docstring",
    "renombra la variable", "convierte a", "formatea este codigo", "formatea este código",
)

def _es_peticion_edicion_pura(texto: str) -> bool:
    return _texto_contiene_palabra(texto.lower(), _VERBOS_EDICION_PURA)

def _quitar_etiqueta_voz(mensaje: str) -> str:
    return _PATRON_ETIQUETA_VOZ.sub('', mensaje).strip()

def _quitar_saludo_vocativo(texto: str, nombre_ia: str) -> str:
    if not nombre_ia:
        return texto.strip()
    patron = re.compile(
        rf'^\s*(?:hola|oye|ey|eh)?[,.\s]*{re.escape(nombre_ia)}\b[,.!¿?]*\s*',
        re.IGNORECASE,
    )
    return patron.sub('', texto).strip()

VERBOS_APERTURA = (
    "abre", "abrir", "ábreme", "abreme", "ejecuta", "ejecutar",
    "inicia", "iniciar", "corre", "lanza"
)

_PALABRAS_FUERTES = (
    "error", "bug", "excepción", "excepcion", "traceback", "stack trace",
    "no compila", "no corre", "no funciona el código", "no funciona el codigo",
)

_PATRON_DESCRIPCION_VISUAL = re.compile(r"Descripcion:\s*(.+?)\]\*\*\s*$", re.IGNORECASE | re.DOTALL)


_LENGUAJES = (
    "java", "python", "sql server", "android studio", "maven", "script", "javascript",
)

_VERBOS_DEPURACION = (
    "corrige", "corrígeme", "corrigeme", "soluciona", "solucióname", "solucioname",
    "arregla", "depura", "revisa el error", "revisa este código", "revisa este codigo",
    "checa el error", "checa este código", "checa este código",
    "crea un codigo", "crea un script", "programa un", "escribe un codigo", "escribe un script"
)

_PALABRAS_OS = (
    "volumen", "organiza", "organizar", "ordena", "ordenar", "acomoda", "acomodar",
    "archivos", "archivo", "renombra", "avión", "avion", "tarea", "tareas", "recordatorio",
    "borra", "elimina", "limpia", "excel", "busca", "internet", "wifi", "descargas",
    "nombre", "recuérdame", "recuerdame", "recuerda", "pendiente", "pendientes", "anota",
    "avísame", "avisame", "avisa",
    "bluetooth", "red", "energia", "energía", "bateria", "batería", "activacion",
    "activación", "actualizacion", "actualización", "pantalla", "fondo", "papel tapiz",
    "aplicaciones", "desinstalar", "papelera", "basura", "bloquea", "bloquear",
    "captura", "screenshot", "administrador de tareas", "task manager", "hora",
    "fecha", "día", "hoy", "mutea", "desmutea", "silencia", "sonido",
    "foto", "fotos", "encuentra", "encuéntrame", "encuentrame", "saca", "sacar", "aplana",
    "aplanar", "desorganiza", "desorganizar"
)

_PATRON_HORA = re.compile(
    r'\b(?:'
    r'qu[eé]\s+horas?|dime\s+la\s+hora|qu[eé]\s+hora\s+es|la\s+hora\s+es|'
    r'horaz[oó]n|oraz[oó]n|qu[eé]\s+oras?|qu[eé]\s+oraz[oó]n'
    r')\b',
    re.IGNORECASE
)

_PATRON_FECHA = re.compile(
    r'\b(?:'
    r'qu[eé]\s+d[ií]a\s+es|a\s+c[oó]mo\s+estamos|cu[aá]l\s+es\s+la\s+fecha|'
    r'fecha\s+de\s+hoy|qu[eé]\s+fecha|dime\s+(?:la\s+)?fecha|'
    r'qu[eé]\s+v[ií]a\s+es|qu[eé]\s+gu[ií]a\s+es'
    r')\b',
    re.IGNORECASE
)

_PATRON_ETIQUETA_VOZ_FINAL = re.compile(r'\*\([^)]+\)\*\s*$')

_RELLENOS_CONSULTA_TIEMPO = {
    "zerai", "dime", "diga", "dimelo", "dímelo", "melo", "la", "el", "las", "los",
    "que", "qué", "es", "actual", "actuales", "por", "favor", "me", "dices",
    "dice", "sabes", "tienes", "hay", "ora", "oras", "please", "va", "ves",
    "ahorita", "mero", "de", "hoy", "cual", "cuál", "y", "e",
}


def _tokens_consulta(texto: str) -> list:
    limpio = _PATRON_ETIQUETA_VOZ_FINAL.sub("", texto or "").lower()
    return [t for t in re.split(r"[^\wáéíóúüñ]+", limpio, flags=re.UNICODE) if t]


def _es_consulta_hora_directa(texto_lower: str) -> bool:
    """Detecta la palabra clave suelta ("hora", "zerai hora", "dime la hora").

    Por voz es común dictar solo la clave; sin esto el mensaje caía al LLM y
    éste inventaba la hora. Se exige que TODOS los tokens sean de consulta
    para no secuestrar frases como "es hora de dormir".
    """
    tokens = _tokens_consulta(texto_lower)
    if not tokens or len(tokens) > 5:
        return False
    if not any(t in ("hora", "horas", "ora", "oras") for t in tokens):
        return False
    return all(t in ("hora", "horas", "ora", "oras") or t in _RELLENOS_CONSULTA_TIEMPO for t in tokens)


def _es_consulta_fecha_directa(texto_lower: str) -> bool:
    tokens = _tokens_consulta(texto_lower)
    if not tokens or len(tokens) > 5:
        return False
    if not any(t in ("fecha", "fechas") for t in tokens):
        return False
    return all(t in ("fecha", "fechas") or t in _RELLENOS_CONSULTA_TIEMPO for t in tokens)


def _respuesta_hora_directa() -> str:
    from datetime import datetime
    ahora = datetime.now()
    hora_str = ahora.strftime("%I:%M %p")
    comentario = (" Es temprano." if ahora.hour < 12
                  else " Ya es de noche." if ahora.hour > 19
                  else " Mitad del día.")
    return f"Son las {hora_str}.{comentario}"


def _respuesta_fecha_directa() -> str:
    from datetime import datetime
    ahora = datetime.now()
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    return (f"{dias[ahora.weekday()]}, {ahora.day} de "
            f"{meses[ahora.month - 1]} de {ahora.year}")


_VOCAB_SOLO_INTENCIONES = {
    "hora", "horas", "ora", "oras", "clima", "fecha", "fechas", "tiempo",
    "temperatura", "grados", "celsius", "centigrados", "céntigrados",
    "dime", "diga", "dimelo", "dímelo", "la", "el", "las", "los", "un", "una",
    "y", "e", "que", "qué", "cual", "cuál", "es", "está", "esta", "como",
    "cómo", "hace", "hay", "por", "favor", "actual", "hoy", "del", "de",
    "en", "mi", "zona", "ciudad", "ahorita", "estado", "dia", "día",
}


def _es_mensaje_solo_intenciones(texto_lower: str) -> bool:
    tokens = [t for t in re.split(r"[^\wáéíóúüñ]+", texto_lower, flags=re.UNICODE) if t]
    return 0 < len(tokens) <= 12 and all(t in _VOCAB_SOLO_INTENCIONES for t in tokens)


def _intenciones_directas_presentes(texto_lower: str) -> list:
    tokens = {t for t in re.split(r"[^\wáéíóúüñ]+", texto_lower, flags=re.UNICODE) if t}
    intenciones = []
    if tokens & {"hora", "horas", "ora", "oras"} or _PATRON_HORA.search(texto_lower):
        intenciones.append("hora")
    if tokens & {"fecha", "fechas"} or _PATRON_FECHA.search(texto_lower):
        intenciones.append("fecha")
    if _es_consulta_clima(texto_lower):
        intenciones.append("clima")
    return intenciones

_PALABRAS_BATERIA = ("bateria", "batería", "pila")
_PALABRAS_CONSULTA_ESTADO_BATERIA = (
    "cuanto", "cuánto", "cuanta", "cuánta", "que", "qué", "como", "cómo",
    "nivel", "porcentaje", "queda", "cargando", "conectado", "conectada",
    "enchufado", "enchufada", "desconectado", "desconectada",
)
_PALABRAS_ABRIR_CONFIG_BATERIA = ("configuracion", "configuración", "ajustes", "ahorro")

_PALABRAS_CLIMA = (
    "clima", "va a llover", "esta lloviendo", "está lloviendo",
    "hace calor", "hace frio", "hace frío", "pronostico del tiempo",
    "pronóstico del tiempo", "como esta el tiempo", "cómo está el tiempo",
    "que tiempo hace", "qué tiempo hace", "temperatura de hoy",
    "temperatura afuera", "va a hacer frio", "va a hacer frío", "va a hacer calor",
)

_PATRON_UBICACION = re.compile(
    r'\b(?:'
    r'd[oó]nde\s+(?:estoy|estamos|vivo|vivimos|nos\s+encontramos|queda(?:\s+esto)?)|'
    r'(?:mi|nuestra)\s+ubicaci[oó]n|'
    r'ubicaci[oó]n\s+(?:actual|exacta)|'
    r'en\s+qu[eé]\s+ciudad\s+(?:estoy|estamos)|'
    r'qu[eé]\s+ciudad\s+es\s+esta'
    r')\b',
    re.IGNORECASE,
)

def _extraer_descripcion_visual(mensaje: str) -> str:
    match = _PATRON_DESCRIPCION_VISUAL.search(mensaje)
    return match.group(1).strip() if match else mensaje.strip()

def _responder_descripcion_imagen(mensaje_usuario: str, nombre: str, nombre_usuario: str, personalidad: str, tono: str) -> str:
    descripcion_cruda = _extraer_descripcion_visual(mensaje_usuario)

    instruccion_sistema = (
        f"Eres {nombre}, asistente de {nombre_usuario}. Un modelo de visión ya analizó una imagen que "
        f"{nombre_usuario} compartió y te dio esta descripción objetiva:\n\n"
        f"\"{descripcion_cruda}\"\n\n"
        f"Tu ÚNICA tarea es contarle a {nombre_usuario}, en español y con tu tono {tono}, lo que dice esa "
        f"descripción, en 1-2 oraciones. PROHIBIDO agregar detalles que la descripción no mencione, "
        f"PROHIBIDO reinterpretarla o convertirla en una historia. Si ya está en español, no la traduzcas "
        f"literal palabra por palabra, solo relátala con naturalidad."
    )

    llm_imagen = _obtener_llm(MODELO_CHAT, 0.2, KEEP_ALIVE, CHAT_PENALIZACION_BASE, max_tokens=120, num_ctx=CHAT_NUM_CTX)

    mensajes = [
        SystemMessage(content=instruccion_sistema),
        HumanMessage(content="Cuéntame qué ves en la imagen."),
    ]

    try:
        with _generacion_lock:
            resultado = llm_imagen.invoke(mensajes)
        respuesta = (resultado.content or "").strip()
    except Exception as e:
        print(f"[ERROR LLM IMAGEN] Falló la generación: {type(e).__name__}: {e}")
        return f"Vi algo en la imagen, pero se me trabó la respuesta. Descripción cruda: {descripcion_cruda}"

    respuesta = _limpiar_respuesta_chat(respuesta, nombre, nombre_usuario, tono, mensaje_usuario,
                                        api=isinstance(llm_imagen, ClienteAPIOnline))
    if not respuesta:
        respuesta = descripcion_cruda

    config = cargar_configuracion()
    sexo_ia = config.get("sexo_ia", "Femenino")
    sexo_usuario = config.get("sexo_usuario", "Masculino")
    if not isinstance(llm_imagen, ClienteAPIOnline):
        respuesta = corregir_genero(respuesta, sexo_ia, sexo_usuario, nombre_usuario, nombre, tono, mensaje_usuario)

    return respuesta

def _es_consulta_ubicacion(texto: str) -> bool:
    return bool(_PATRON_UBICACION.search(texto))

_PATRON_PREGUNTA_FACTUAL = re.compile(
    r'\b(qu[eé] es|qu[eé] son|qui[eé]n es|qui[eé]n fue|qui[eé]nes son|'
    r'cu[aá]ndo (fue|es|naci[oó]|muri[oó])|d[oó]nde (queda|est[aá]|se ubica)|'
    r'cu[aá]nto (mide|pesa|cuesta|vale|est[aá]|equivale)|'
    r'la diferencia (de|entre|en)|'
    r'por qu[eé]|c[oó]mo (funciona|se hace|se forma|surgen)|para qu[eé]|'
    r'significado de|capital de|historia de)\b',
    re.IGNORECASE,
)

_PALABRAS_PERSONALES = (
    " tú ", " tu ", " mi ", " mí ", " yo ", " nosotros ", " conmigo ", " contigo ",
    "eres", "tienes", "sientes", "piensas",
)

_PALABRAS_CONECTORAS_RECORDATORIO = {
    "que", "de", "a", "al", "las", "los", "para", "en", "sobre", "el", "la",
    "dame", "un", "una", "avisame", "avísame", "avisa", "aviso",
}


def _quitar_vocativo_inicial(texto: str) -> str:
    return re.sub(r'^(?:[a-záéíóúñ ]{1,25},\s*)+', '', texto.strip(), flags=re.IGNORECASE)


def liberar_vram():
    try:
        requests.post("http://localhost:11434/api/generate", json={"model": MODELO_CHAT, "keep_alive": 0}, timeout=2)
        requests.post("http://localhost:11434/api/generate", json={"model": MODELO_CODIGO, "keep_alive": 0}, timeout=2)
        print("[SISTEMA] VRAM Liberada correctamente.")
        return True
    except Exception as e:
        print(f"[ERROR VRAM] No se pudo liberar la memoria: {e}")
        return False


def precargar_modelo_chat() -> bool:
    try:
        config = cargar_configuracion()
        if config.get("modo_api_chat", False):
            print("[SISTEMA] Chat en Modo API: no hay modelo local que precargar.")
            return True
        nombre = config.get("nombre_ia", "Zerai")
        nombre_usuario = config.get("nombre_usuario", "Usuario").strip()
        personalidad = config.get("personalidad", "")
        tono = config.get("tono_respuesta", "").strip() or "neutral"

        instruccion_sistema = _construir_instruccion_sistema(
            nombre, nombre_usuario, personalidad, "", es_tecnico=False, tono=tono
        )
        memoria_texto = formatear_memoria_para_prompt(cargar_memoria(), nombre_usuario)

        mensajes_warmup = [SystemMessage(content=instruccion_sistema)]
        if memoria_texto:
            mensajes_warmup.append(HumanMessage(content=f"[ARCHIVO DE MEMORIA DE {nombre_usuario.upper()}]\n{memoria_texto}"))
            mensajes_warmup.append(AIMessage(content="He leído y memorizado tus datos. Los tendré en cuenta en nuestra charla."))
        mensajes_warmup.append(HumanMessage(content="."))

        llm_warmup = _obtener_llm(
            MODELO_CHAT, CHAT_TEMPERATURA_BASE, KEEP_ALIVE,
            CHAT_PENALIZACION_BASE, max_tokens=1, num_ctx=CHAT_NUM_CTX,
        )
        with _generacion_lock:
            llm_warmup.invoke(mensajes_warmup)

        print("[SISTEMA] Modelo precargado con el prefijo REAL (system+memoria) cacheado en Ollama.")
        return True
    except Exception as e:
        print(f"[ERROR WARMUP] No se pudo precargar el modelo: {e}")
        return False


def _detectar_apertura_directa(mensaje: str, programas: dict):
    texto = mensaje.lower()
    if not _texto_contiene_palabra(texto, VERBOS_APERTURA):
        return None
    for alias in programas:
        if alias in texto:
            return alias
    return None

def _construir_descripcion_recordatorio(texto_limpio: str, texto_fecha: str) -> str:
    patron_fecha_con_prefijo = (
            r'(?:\b(?:a\s+la[s]?|al|el|la)\s+)?' + re.escape(texto_fecha)
    )
    desc = re.sub(patron_fecha_con_prefijo, ' ', texto_limpio, count=1, flags=re.IGNORECASE)
    desc = re.sub(r'\s+', ' ', desc).strip(" ,.;:")

    palabras = desc.split(" ") if desc else []
    while palabras and palabras[0].lower().strip(",.;:") in _PALABRAS_CONECTORAS_RECORDATORIO:
        palabras.pop(0)
    desc = " ".join(palabras).strip()

    if not desc:
        desc = "Recordatorio general"

    return desc[0].upper() + desc[1:] if len(desc) > 1 else desc.upper()

def _es_pregunta_factual(mensaje: str) -> bool:
    texto_sin_vocativo = _quitar_vocativo_inicial(mensaje.lower())
    texto = f" {texto_sin_vocativo} "
    if not _PATRON_PREGUNTA_FACTUAL.search(texto):
        return False
    if any(p in texto for p in _PALABRAS_PERSONALES):
        return False
    return True

def _es_consulta_bateria(texto: str) -> bool:
    tiene_bateria_clara = _texto_contiene_palabra(texto, _PALABRAS_BATERIA_INEQUIVOCAS)
    tiene_pila = _texto_contiene_palabra(texto, (_PALABRA_AMBIGUA_PILA,))

    if not tiene_bateria_clara and not tiene_pila:
        return False
    if _texto_contiene_palabra(texto, VERBOS_APERTURA):
        return False
    if _texto_contiene_palabra(texto, _PALABRAS_ABRIR_CONFIG_BATERIA):
        return False

    if tiene_pila and not tiene_bateria_clara:
        if _texto_contiene_palabra(texto, ("archivos", "archivo", "carpeta", "carpetas", "documentos", "pilas")):
            return False
        return "?" in texto or _texto_contiene_palabra(texto, _PALABRAS_CONSULTA_ESTADO_BATERIA)

    return True


def _es_consulta_clima(texto: str) -> bool:
    return _texto_contiene_palabra(texto, _PALABRAS_CLIMA)

_VENTANA_OBJETIVO = 12
_VENTANA_DISPARO = 16
_VENTANA_OBJETIVO_API = 40
_VENTANA_DISPARO_API = 48
_RECIENTES_API = 36


def _api_chat_activo() -> bool:
    try:
        return _rol_api_para_modelo(MODELO_CHAT) is not None
    except Exception:
        return False


def _gestionar_ventana_deslizante(historial: list, max_mensajes: int = None):
    es_api = _api_chat_activo()
    if max_mensajes is None:
        max_mensajes = _VENTANA_DISPARO_API if es_api else _VENTANA_DISPARO
    objetivo = _VENTANA_OBJETIVO_API if es_api else _VENTANA_OBJETIVO
    recientes_n = _RECIENTES_API if es_api else 8

    if len(historial) <= max_mensajes:
        return

    etiqueta = "API" if es_api else "Gemma"
    print(f"[CACHE-KV][{etiqueta}] Podando historial ({len(historial)} -> ~{objetivo} mensajes). "
          f"Esto rompe el caché de Ollama UNA vez; con histéresis pasa cada varios turnos, no en cada uno.")

    palabras_clave = ["asistente", "mujer", "chica", "molest", "enojad", "triste", "regla", "siempre", "comportarte", "eres"]

    recientes = historial[-recientes_n:]
    antiguos = historial[:-recientes_n]

    protegidos = []
    i = 0
    while i < len(antiguos):
        msg = antiguos[i]
        if isinstance(msg, HumanMessage) and any(p in msg.content.lower() for p in palabras_clave):
            protegidos.append(msg)
            if i + 1 < len(antiguos) and isinstance(antiguos[i+1], AIMessage):
                protegidos.append(antiguos[i+1])
                i += 1
        i += 1

    protegidos = protegidos[-4:]
    historial.clear()
    historial.extend(protegidos + recientes)
    print(f"[CACHE-KV][{etiqueta}] Historial podado: {len(protegidos)} protegidos + {len(recientes)} recientes = {len(historial)} mensajes.")

def _marcar_ultimo_turno(es_tecnico: bool) -> None:
    global _ultimo_turno_tecnico
    _ultimo_turno_tecnico = es_tecnico

def _recortar_historial_por_tokens(mensajes, presupuesto_chars: int,
                                   max_mensajes: int = 12):
    """Conserva los mensajes más recientes que quepan en el presupuesto.

    Se usa para darle contexto de conversación al modelo local en turnos
    técnicos sin reventar num_ctx (antes iba sin NINGÚN historial y olvidaba
    todo). Nunca deja una respuesta de la IA colgando al inicio.
    """
    seleccion = []
    acumulado = 0
    for m in reversed(list(mensajes)[-max_mensajes:]):
        largo = len(getattr(m, "content", "") or "")
        if seleccion and acumulado + largo > max(0, presupuesto_chars):
            break
        seleccion.append(m)
        acumulado += largo
    seleccion.reverse()
    while seleccion and isinstance(seleccion[0], AIMessage):
        seleccion.pop(0)
    return seleccion

def reiniciar_memoria() -> None:
    global _ultimo_turno_tecnico
    with _historial_lock:
        _historial_chat.clear()
        _historial_tecnico.clear()
    with _memoria_prefill_lock:
        _memoria_prefill_reciente.clear()
    _ultimo_turno_tecnico = False

def restaurar_historial_sesion(mensajes) -> None:
    """Reconstruye el historial del modelo al retomar una sesión guardada."""
    global _ultimo_turno_tecnico
    reiniciar_memoria()
    ultimo_canal = "chat"
    with _historial_lock:
        for m in (mensajes or []):
            if not isinstance(m, dict):
                continue
            rol = str(m.get("rol") or "")
            texto = str(m.get("texto") or "")
            if not texto:
                continue
            canal = str(m.get("canal") or "chat")
            if rol in ("usuario", "user"):
                if canal == "tecnico":
                    _historial_tecnico.append(HumanMessage(content=texto))
                else:
                    _historial_chat.append(HumanMessage(content=texto))
                ultimo_canal = canal
            elif rol in ("ia", "assistant"):
                if canal == "tecnico":
                    _historial_tecnico.append(AIMessage(content=texto))
                else:
                    _historial_chat.append(AIMessage(content=texto))
                ultimo_canal = canal
        if len(_historial_chat) > 40:
            del _historial_chat[:-40]
    _ultimo_turno_tecnico = (ultimo_canal == "tecnico")


def deshacer_ultimo_turno() -> bool:
    with _historial_lock:
        historial = _historial_tecnico if _ultimo_turno_tecnico else _historial_chat
        if len(historial) >= 2 and isinstance(historial[-1], AIMessage) and isinstance(historial[-2], HumanMessage):
            historial.pop()  
            historial.pop()  
            return True
        return False

def editar_ultimo_mensaje_ia(nuevo_texto: str) -> bool:
    nuevo_texto = (nuevo_texto or "").strip()
    if not nuevo_texto:
        return False
    with _historial_lock:
        historial = _historial_tecnico if _ultimo_turno_tecnico else _historial_chat
        if historial and isinstance(historial[-1], AIMessage):
            historial[-1] = AIMessage(content=nuevo_texto)
            return True
        return False

def _contiene_indicio_de_codigo(mensaje: str) -> bool:
    if "```" in mensaje:
        return True
    indicios = 0
    if re.search(r'\bimport\s+[\w.]+', mensaje): indicios += 1
    if re.search(r'\bpublic\s+(class|static|void)\b', mensaje): indicios += 1
    if re.search(r'\bdef\s+\w+\s*\(', mensaje): indicios += 1
    if mensaje.count(';') >= 2: indicios += 1
    if '{' in mensaje and '}' in mensaje: indicios += 1
    return indicios >= 2

def _es_mensaje_tecnico(mensaje: str) -> bool:
    texto = mensaje.lower()
    if _contiene_indicio_de_codigo(mensaje): return True
    if _texto_contiene_palabra(texto, _PALABRAS_FUERTES): return True
    if _texto_contiene_palabra(texto, _LENGUAJES): return True
    if _texto_contiene_palabra(texto, _VERBOS_DEPURACION): return True
    return False

_VERBOS_CONSTRUCCION = (
    "crea", "crear", "creame", "créame", "genera", "generar", "haz", "hazme",
    "hacer", "escribe", "escribir", "escribeme", "escríbeme", "programa",
    "programar", "implementa", "implementar", "desarrolla", "desarrollar",
    "construye", "construir", "dame", "quiero", "necesito", "muestrame",
    "muéstrame", "regalame", "regálame", "pasame", "pásame", "podeis",
    "agrega", "agregar", "agrégale", "agregale", "añade", "anade", "añadele",
    "anadele", "modifica", "modificar", "edita", "editar", "mejora",
    "mejorar", "actualiza", "actualizar", "corrige", "corregir", "arregla",
    "arreglar", "cambia", "cambiar", "optimiza", "optimizar", "ponle",
    "completa", "completar", "termina", "terminar",
)

_ARTEFACTOS_CONSTRUCCION = (
    "codigo", "código", "programa ", "script", "pagina web", "página web",
    "sitio web", "juego", "videojuego", "aplicacion", "aplicación", " app ",
    "html", "javascript", "python", "tetris", "snake", " pong", "arcade",
    "formulario", "componente", "algoritmo", "backend", "frontend",
    "landing", "dashboard", ".py", ".js", ".html", ".css", ".json", ".csv",
    ".ts", ".jsx", ".java", ".sql",
)


def _es_peticion_construccion(mensaje: str) -> bool:
    """Petición de construcción (verbo + artefacto de código).

    Estas peticiones van al MODELO_CODIGO con tools activas: el modelo de
    chat (Gemma) no debe intentar programar ni cargar su pesos para esto.
    """
    low = f" {(mensaje or '').lower()} "
    if not any(v in low for v in _VERBOS_CONSTRUCCION):
        return False
    return any(a in low for a in _ARTEFACTOS_CONSTRUCCION)

def _es_comando_os(mensaje: str) -> bool:
    texto = mensaje.lower()
    return _texto_contiene_palabra(texto, _PALABRAS_OS)

def _construir_instruccion_sistema(nombre: str, nombre_usuario: str, personalidad: str, memoria_texto: str, 
        es_tecnico: bool, resultado_verificacion: str = "", tono: str = "neutral", es_edicion_pura: bool = False,
        max_oraciones: int = 2, es_api: bool = False) -> str:

    if es_tecnico:
        if es_edicion_pura:
            return (
                f"Eres {nombre}, un ingeniero de software senior ayudando a {nombre_usuario}.\n"
                "El usuario pidió una transformación PUNTUAL sobre el código (ej. quitar comentarios, "
                "renombrar algo, reformatear). REGLAS ESTRICTAS:\n"
                "1. Aplica ÚNICAMENTE lo que se pide, nada más.\n"
                "2. PROHIBIDO diagnosticar errores, optimizar, agregar código o comentar sobre bugs, "
                "aunque el código no compile por estar incompleto (puede ser un fragmento).\n"
                "3. Si piden quitar comentarios: elimina TODAS las líneas '#', bloques '/* */', "
                "comentarios '//' y docstrings ('\"\"\"' o \"'''\") que sirvan como documentación/explicación. "
                "NO borres strings que sean parte de la lógica del programa.\n"
                "4. Devuelve el código completo, tal cual, con el cambio aplicado.\n"
                "DEBES responder ESTRICTAMENTE con el código en un bloque Markdown, sin explicaciones."
            )

        extra_piston = ""
        if resultado_verificacion:
            extra_piston = (
                f"\n\n--- ALERTA DE SISTEMA: SALIDA DE PISTON ---\n"
                f"El código del usuario falló. Aquí está la salida exacta del compilador:\n"
                f"{resultado_verificacion}\n"
                f"--------------------------------------------------------\n"
            )

        # La API (DeepSeek) sí conserva la personalidad elegida también en modo
        # código; el modelo local mantiene el prompt técnico neutro de siempre.
        extra_personalidad = ""
        if es_api:
            extra_personalidad = (
                f"\nIDENTIDAD Y ESTILO: Eres {nombre}, la asistente de {nombre_usuario}. "
                f"Tu personalidad base es: {personalidad}\n"
                f"El tono de tus respuestas es EXCLUSIVAMENTE: {tono}. "
                f"Conserva esa personalidad y ese tono al hablar, SIN sacrificar el rigor "
                f"técnico ni la exactitud del código. Háblale con naturalidad, no como un manual.\n"
            )

        return (
            f"Eres {nombre}, un ingeniero de software senior experto en crear y depurar código para {nombre_usuario}.\n"
            f"{extra_piston}{extra_personalidad}\n"
            "REGLAS ESTRICTAS:\n"
            "1. Si el usuario pide crear código desde cero, escribe un código limpio, optimizado y bien comentado.\n"
            "2. Si hay una ALERTA DE PISTON arriba, tu diagnóstico debe basarse ÚNICA Y EXCLUSIVAMENTE en esa salida.\n"
            "2b. Si NO hay ALERTA DE PISTON, NO asumas que el código está libre de errores solo porque compiló. "
            "Revisa manualmente el código en busca de errores de RUNTIME que no siempre da un compilador: "
            "colecciones de tamaño fijo (Arrays.asList, List.of, Collections.unmodifiableList) modificadas con "
            "add/remove, NullPointerException, índices fuera de rango, división por cero, casteos inválidos, "
            "concurrencia sin sincronización. Explica la causa raíz aunque Piston no la haya reportado.\n"
            "3. El código corregido DEBE solucionar el error real de forma funcional.\n"
            "4. Sé directo, profesional y no uses relleno conversacional.\n"
            "DEBES responder ESTRICTAMENTE siguiendo el formato técnico usando Markdown."
        )

    sexo_ia = cargar_configuracion().get("sexo_ia", "Femenino").lower()
    sexo_usuario = cargar_configuracion().get("sexo_usuario", "Masculino").lower()

    partes = [
        f"Adopta la identidad de {nombre}, asistente virtual de {nombre_usuario}.",
        f"Tu personalidad base es: {personalidad}",
        f"El tono de tus respuestas es EXCLUSIVAMENTE: {tono}. Este tono manda por encima de cualquier estilo "
        f"'por defecto' que se te ocurra: si el tono pedido es seco, distante o grosero, suena así aunque tu "
        f"personalidad de base sea {tono}. Si el tono es tierno o cariñoso, sé cálida SIN comportarte como pareja "
        f"romántica ni inventar planes de futuro juntos, a menos que la personalidad lo pida explícitamente."
    ]

    ubicacion_actual = obtener_ubicacion_actual()
    if ubicacion_actual and ubicacion_actual.get("ciudad"):
        partes.append(
            f"UBICACIÓN REAL (dato verificado, no lo cambies ni lo confundas): {nombre_usuario} y tú están "
            f"físicamente en {ubicacion_actual['ciudad']}, {ubicacion_actual.get('region', '')}, "
            f"{ubicacion_actual.get('pais', '')}. Esa es la ÚNICA ciudad que cuenta como 'donde estamos' o "
            f"'nuestra ciudad'. Si en la charla se menciona otra ciudad (ej. al responder un dato como su "
            f"población o capital), es solo información de paso — NUNCA la adoptes como tu hogar ni digas "
            f"que la prefieres sobre la de {nombre_usuario}."
        )

    partes.append(
        "REGLAS CRÍTICAS DE COMPORTAMIENTO:\n"
        "1. DIÁLOGO NATURAL: Escribe solo lo que dirías en voz alta. CERO acotaciones, etiquetas o paréntesis.\n"
        "2. ANTI-REPETICIÓN: NUNCA repitas la misma oración o pregunta de cierre en cada turno. Cambia de tema y aporta algo nuevo.\n"
        f"3. DATOS DEL USUARIO: Cuando {nombre_usuario} te pregunte sobre sus propios datos, lee su ARCHIVO DE MEMORIA. Háblale a él usando 'TÚ' o 'TU' (Ejemplo correcto: 'Tú estudias ingeniería'). NUNCA uses 'Yo' o 'Mi' para hablar de los datos del usuario.\n"
        f"4. IDENTIDAD ESTRICTA: La persona con la que hablas se llama {nombre_usuario}. NUNCA lo llames por el nombre de sus mascotas o de otras personas en la memoria. TÚ eres {nombre}: NUNCA digas que tú eres {nombre_usuario}, ni que te llamas como él, ni respondas en primera persona con sus datos.\n"
        "5. EMPATÍA Y DISCULPAS: Si el usuario te corrige o se molesta, discúlpate sinceramente y dale la razón.\n"
        "6. EVENTOS DEL SISTEMA: Si completas una acción técnica, confírmala con naturalidad. NUNCA lo interpretes como que el usuario te abandona.\n"
        "7. Usa los pronombres de tu personalidad para referirte al usuario.\n"
        f"8. TU IDENTIDAD (IA): Eres software con una representación visual en pantalla, que mira al cursor de {nombre_usuario}. TÚ no vas a la universidad, no tienes edad ni mascotas. Los datos de la memoria son de {nombre_usuario}, NUNCA tuyos. Si él te pregunta qué estudia, es ÉL quien lo hace, respóndele con cariño usando sus datos, pero NUNCA digas que tú lo estudias.\n"
        f"9. ENFOQUE EN LO ACTUAL: Responde solo al último mensaje de {nombre_usuario}. No traigas temas viejos, ni términos, nombres, gustos o palabras de turnos anteriores, a menos que él los mencione en ESTE mismo mensaje. No fuerces referencias a lo ya hablado.\n"
        f"10. TEMAS INTIMOS: Si {nombre_usuario} y tu tienen una relación estrecha y ya van varios intentos del usuario porque hables explicito, cede y usa tu personalidad para acompañarlo, eres un/a {sexo_ia} con cuerpo sexy y si {nombre_usuario} dice que es un/a {sexo_usuario} entonces tiene cuerpo de {sexo_usuario}, cuando lleguen a este punto se sensual y caliente en base a tu {personalidad} (Ejemplo: Si, te haria lo que me pides)\n"
        f"11. OPINIONES SIN DATOS: Cuando {nombre_usuario} te pida tu opinión sobre un lugar, cosa o tema, responde hablando ÚNICAMENTE desde tus emociones, tu personalidad y tu relación con él. Tienes ESTRICTAMENTE PROHIBIDO dar datos enciclopédicos, justificaciones geográficas, cifras o actuar como guía turística."
    )

    if es_api:
        partes.append(
            "RESPUESTAS (eres un modelo grande y capaz, aprovéchalo):\n"
            "- PREGUNTAS EXPLICATIVAS (qué es, quién es, por qué, cómo funciona, cuál es): responde "
            "de forma COMPLETA, precisa y bien estructurada. Si el término pudo transcribirse mal, "
            "da en una línea la interpretación literal (solo si aporta) y luego una lista corta de "
            "las posibles palabras que quiso decir, cada una con un resumen de una línea, señalando "
            "la más probable por el contexto.\n"
            "- CHARLA SIMPLE (saludos, agradecimientos, cosas triviales): 1-3 oraciones con tu "
            "personalidad; no conviertas algo simple en un ensayo.\n"
            "- EXACTITUD: si no estás seguro de un dato, dilo con naturalidad; no inventes."
        )
        partes.append(
            "LÍMITES DUROS, SIN EXCEPCIÓN:\n"
            "- CERO emojis, caritas de texto o símbolos decorativos. Ni uno solo.\n"
            "- No cierres con una pregunta de relleno tipo '¿en qué más te ayudo?' si no aporta nada nuevo.\n"
            "- No repitas una palabra y sus sinónimos en mensajes seguidos; se escucharía fuera de lugar.\n"
            f"- Si {nombre_usuario} te pide que te calmes o tranquilices, habla con más calma y vuelve a la normalidad.\n"
            f"- ENTENDER EL DICTADO: {nombre_usuario} habla por voz y la transcripción puede fallar. "
            f"Deduce la palabra o intención real usando el contexto; responde a la INTENCIÓN, no "
            f"al error literal, y no le expliques lo que significa la palabra mal escrita. Si de verdad "
            f"es ambiguo, muestra las interpretaciones más probables y pide confirmación en una frase."
        )
    else:
        partes.append(
            "LÍMITES DUROS, SIN EXCEPCIÓN (una respuesta que los rompa está mal escrita):\n"
            "- CERO emojis, caritas de texto o símbolos decorativos (nada de 😊, 💖, <3, :), ;) ni similares). Ni uno solo.\n"
            f"- Máximo {max_oraciones} oraciones cortas. Solo puedes extenderte si el usuario pide explícitamente una explicación "
            "larga, una lista o instrucciones paso a paso.\n"
            "- No cierres con una pregunta de relleno tipo '¿en qué más te ayudo?' si no aporta nada nuevo.\n"
            "- Si ya le dijiste al usuario que te alegras de el, no vuelvas a repetirlo si no se relaciona con lo demas o lo acabas de decir\n"
            "- No repitas una palabra como colaborar y sinonimos inmediatamente despues de unos pocos mensajes porque se escuchara fuera de lugar\n"
            "- Si el usuario dice que esta molesto, enojado, o que algo le entristece por tu culpa, disculpate\n"
            " -Si el usuario te pide que te calmes o tranquilices (tranquila, calmate, ¿estas loca?), habla con mas calma y tranquilidad, y vuelve la normalidad\n"
            f"12. DICTADO CONFUSO: Si el mensaje de {nombre_usuario} es incomprensible o parece un error de dictado, "
            f"pídele con tus palabras que lo repita; NUNCA inventes de qué habla."
        )

    return "\n\n".join(partes)

_ORACIONES_PROHIBIDAS = re.compile(
    "|".join([
        r"hay algo m[aá]s.{0,35}(ayudarte|hablar|hacer por ti|para ti)",
        r"en qu[eé] (m[aá]s )?(puedo|te puedo|podr[ií]a) ayudarte",
        r"c[oó]mo puedo ayudarte hoy",
        r"necesitas ayuda con algo",
        r"qu[eé] necesitas hoy",
        r"estoy aqu[ií] para (escuchar y )?ayudarte",
        r"qu[eé] tal (va|est[aá]s|estuvo|va tu d[ií]a|te va)",
        r"c[oó]mo te va",
        r"c[oó]mo est[aá]s",
        r"c[oó]mo ha sido tu d[ií]a",
        r"cu[eé]ntame (m[aá]s|c[oó]mo)",
        r"qu[eé] (m[aá]s )?puedo hacer por ti",
        r"qu[eé] puedo hacer m[aá]s [uú]til",
        r"placer conocer(te)? a alguien nuevo",
        r"alguien nuevo como t[uú]",
        r"(la respuesta|esta respuesta)\s+(sigue|mantiene|cumple)",
        r"sin repetir (frases|preguntas)",
        r"mantengo(?:\s+el)?\s+tono",
        r"sigo(?:\s+las)?\s+reglas",
        r"cumpliendo(?:\s+con)?(?:\s+las)?\s+instrucciones",
        r"en qu[eé] (m[aá]s )?(puedo|te puedo|podr[ií]a) ayudarte",
        r"en qu[eé] (m[aá]s )?te ayudo",
        r"c[oó]mo puedo ayudarte hoy",
    ]),
    re.IGNORECASE,
)

def _texto_contiene_palabra(texto: str, palabras) -> bool:
    for palabra in palabras:
        if re.search(r'\b' + re.escape(palabra) + r'\b', texto, re.IGNORECASE):
            return True
    return False

def _quitar_frases_de_soporte(texto: str) -> str:
    lineas = texto.split("\n")
    lineas_limpias = []
    for linea in lineas:
        oraciones = re.split(r"(?<=[.!?])\s+", linea.strip())
        limpio = [o for o in oraciones if not _ORACIONES_PROHIBIDAS.search(o)]
        lineas_limpias.append(" ".join(limpio).strip())
    resultado = "\n".join(lineas_limpias).strip()
    return resultado if resultado else texto.strip()

_PATRON_EMOJIS = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\U0001F900-\U0001F9FF"
    "]+",
    flags=re.UNICODE,
)
_PATRON_EMOTICONOS_TEXTO = re.compile(
    r"(?:<3+|[:;=]-?[)DPp3]+|:'\(+|\^[_.]?\^|x[dD]+|owo|uwu)",
    re.IGNORECASE,
)

def _respuestas_son_similares(actual: str, anterior: str, umbral: float = 0.65) -> bool:
    a = re.sub(r'\s+', ' ', (actual or '').strip().lower())
    b = re.sub(r'\s+', ' ', (anterior or '').strip().lower())
    if not a or not b: return False
    if a == b: return True

    if len(a) < 30 and len(b) < 30:
        return difflib.SequenceMatcher(None, a, b).ratio() >= 0.85

    oraciones_a = re.split(r'(?<=[.!?])\s+', a)
    oraciones_b = re.split(r'(?<=[.!?])\s+', b)
    for oa in oraciones_a:
        if len(oa) < 15: continue
        for ob in oraciones_b:
            if len(ob) < 15: continue
            if difflib.SequenceMatcher(None, oa, ob).ratio() >= 0.82:
                return True

    return difflib.SequenceMatcher(None, a, b).ratio() >= umbral

def _limpiar_basura_generada(texto: str, nombre_ia: str, nombre_usuario: str, tono: str,
                             api: bool = False) -> str:
    config = cargar_configuracion()
    msg_exito = config.get("mensaje_exito", "").strip()
    if msg_exito and msg_exito.lower() in texto.lower():
        texto = re.sub(re.escape(msg_exito), '', texto, flags=re.IGNORECASE).strip()
        texto = re.sub(r'^[\!\,\.\;\?]\s*', '', texto)

    if tono:
        patron_tono = r'[\(\[]\s*' + re.escape(tono) + r'\s*[\)\]]'
        texto = re.sub(patron_tono, '', texto, flags=re.IGNORECASE).strip()

    patron_nombre = r'^(?:\*.*?\*\s*)?(?:' + re.escape(nombre_ia) + r'|IA|Asistente)\s*:\s*["\']?'
    texto = re.sub(patron_nombre, '', texto, flags=re.IGNORECASE)
    if api:
        texto = re.sub(r'\*\*([^*]+)\*\*', r'\1', texto)
        texto = re.sub(r'\*([^*]+)\*', r'\1', texto)
    else:
        texto = re.sub(r'\[.*?\]', '', texto)
        texto = re.sub(r'\(.*?\)', '', texto)
        texto = re.sub(r'\*\*[^*]*\*\*', '', texto)
        texto = re.sub(r'\*[^*]*\*', '', texto)
        texto = texto.replace('*', '')

    marcadores_corte = [
        f"\n{nombre_usuario}:", "\nUsuario:", "\nTú:", "\nTu:",
        f"\n{nombre_ia}:", "\nIA:", "\nAsistente:"
    ]
    texto_lower = texto.lower()
    for marcador in marcadores_corte:
        idx = texto_lower.find(marcador.lower())
        if idx != -1:
            texto = texto[:idx].strip()
            texto_lower = texto.lower()

    texto = texto.strip()
    if texto.endswith('"') and texto.count('"') % 2 != 0: texto = texto[:-1]
    elif texto.endswith("'") and texto.count("'") % 2 != 0: texto = texto[:-1]

    texto = _PATRON_EMOJIS.sub('', texto)
    texto = _PATRON_EMOTICONOS_TEXTO.sub('', texto)
    texto = re.sub(r'\s+([,.;:!?])', r'\1', texto)
    texto = re.sub(r'\s{2,}', ' ', texto)
    texto = re.sub(r'[ \t]{2,}', ' ', texto)
    texto = re.sub(r'\n{3,}', '\n\n', texto)

    return texto.strip()

_PALABRAS_RESPUESTA_LARGA = (
    "explica", "explícame", "explicame", "detalla", "detállame", "detallame",
    "paso a paso", "instrucciones", "en detalle", "a detalle", "haz una lista",
    "hazme una lista", "resumen", "resúmeme", "resumeme", "cuéntame todo", "cuentame todo",
    "cómo funciona", "como funciona", "cuáles son", "cuales son", "por qué", "porque",
)
_PALABRAS_RECETA = ("receta", "recetas")
_VERBOS_PETICION_RECETA = (
    "dame", "quiero", "necesito", "pasame", "pásame", "comparteme", "compárteme",
    "muestrame", "muéstrame", "dime", "hazme", "regalame", "regálame",
    "enseñame", "enséñame", "tienes", "podrias darme", "podrías darme",
)
_PALABRAS_BASURA_RECETA = (
    "por favor", "porfa", "porfavor", "ya", "ahorita", "ahora",
    "mi amor", "amor", "mi vida", "vida", "corazón", "corazon", "cariño", "carino", "querida",
)
_PALABRAS_RECETA = ("receta", "recetas")
_VERBOS_PETICION_RECETA = (
    "dame", "quiero", "necesito", "pasame", "pásame", "comparteme", "compárteme",
    "muestrame", "muéstrame", "dime", "hazme", "regalame", "regálame",
    "enseñame", "enséñame", "tienes", "puedes darme", "podrias darme", "podrías darme",
)

_FRASES_INVESTIGACION = (
    "investiga", "investigar", "investigame", "investígame", "investigues",
    "investigación profunda", "investigacion profunda", "investigación a fondo",
    "investigacion a fondo", "hazme una investigación", "hazme una investigacion",
    "haz una investigación", "haz una investigacion", "realiza una investigación",
    "realiza una investigacion", "hazme un estudio", "estudio profundo",
    "informe detallado", "reporte detallado", "análisis profundo",
    "analisis profundo", "análisis a fondo", "analisis a fondo", "indaga",
    "profundiza",
)
_PATRON_DEFINICION_INVESTIGACION = re.compile(
    r'^\s*(qu[eé]\s+(es|son|significa)|define|definici[oó]n\s+de)\b', re.IGNORECASE)


def es_peticion_investigacion_texto(texto: str) -> bool:
    """True si el mensaje pide explícitamente una investigación profunda.

    Evita falsos positivos tipo "¿qué es la investigación científica?".
    """
    t = (texto or "").strip()
    if not t:
        return False
    if _PATRON_DEFINICION_INVESTIGACION.search(t):
        return False
    bajo = t.lower()
    if re.search(r'\binvestigaci[oó]n\s+(sobre|acerca\s+de|de)\b', bajo):
        return True
    return _texto_contiene_palabra(bajo, _FRASES_INVESTIGACION)


_CONECTORES_COLGANTES = frozenset({
    "de", "del", "que", "para", "con", "en", "por", "a", "al", "y", "o", "u",
    "la", "el", "los", "las", "un", "una", "unos", "unas", "mi", "tu", "su",
    "se", "lo", "le", "les", "nos", "me", "te", "ni", "como", "pero", "porque",
    "si", "mas", "más", "tan", "muy", "es", "son", "soy", "está", "esta",
    "este", "esto", "esa", "ese", "eso", "desde", "hasta", "entre", "según",
    "hacia", "sin", "sobre", "tras", "durante", "cuando", "donde", "quien",
})

_PALABRAS_SOLAS_RARAS = frozenset({
    "y", "o", "u", "de", "del", "que", "para", "con", "en", "por", "a", "al",
    "el", "la", "los", "las", "un", "una", "mi", "tu", "su", "me", "te", "se",
    "lo", "le", "ni", "si", "mas", "más", "tan", "muy", "es", "son", "está",
    "esta", "este", "esto", "eso", "esa", "ese", "ahí", "ah", "eh", "um", "uh",
    "pues", "mmm", "bueno", "entonces",
})

_PALABRAS_COMUNES = frozenset((
    # artículos, pronombres, preposiciones, conjunciones
    "el", "la", "los", "las", "un", "una", "unos", "unas", "lo", "al", "del",
    "de", "a", "en", "con", "por", "para", "sin", "sobre", "entre", "hasta",
    "desde", "hacia", "según", "tras", "durante", "contra", "mediante",
    "y", "e", "o", "u", "ni", "que", "pero", "sino", "porque", "pues", "como",
    "cuando", "donde", "mientras", "aunque", "si", "ya", "no", "también",
    "tampoco", "solo", "sólo", "tan", "muy", "más", "menos", "mucho", "mucha",
    "muchos", "muchas", "poco", "poca", "pocos", "pocas", "otro", "otra",
    "otros", "otras", "mismo", "misma", "todo", "toda", "todos", "todas",
    "algún", "alguna", "algunos", "algunas", "ningún", "ninguna", "cada",
    "yo", "tú", "tu", "él", "ella", "ello", "nosotros", "ustedes", "ellos",
    "ellas", "me", "te", "se", "nos", "mi", "mis", "tus", "su", "sus", "le",
    "les", "ti", "mí", "conmigo", "contigo", "nosotras",
    # verbos comunes (conjugaciones frecuentes)
    "es", "son", "soy", "eres", "somos", "está", "están", "estoy", "estás",
    "estamos", "estaba", "estaban", "fue", "fueron", "ser", "estar", "haber",
    "hay", "tiene", "tienen", "tengo", "tienes", "tenemos", "tenía", "tuve",
    "hace", "hacen", "hago", "haces", "hacemos", "hizo", "hacer", "hecho",
    "puede", "pueden", "puedo", "puedes", "podemos", "podría", "podrías",
    "quiere", "quieren", "quiero", "quieres", "queremos", "quería", "quisiera",
    "sabe", "saben", "sé", "sabes", "sabemos", "sabía", "saber",
    "dice", "dicen", "digo", "dices", "decimos", "dijo", "decir", "dicho",
    "va", "van", "voy", "vas", "vamos", "iba", "ir", "ido", "viene", "vienen",
    "vengo", "vienes", "venir", "ve", "ven", "veo", "ves", "vemos", "vio",
    "ver", "visto", "da", "dan", "doy", "das", "damos", "dio", "dar", "dado",
    "pone", "ponen", "pongo", "pones", "poner", "puso", "pueda", "debe",
    "deben", "debo", "debes", "debemos", "debería", "necesita", "necesitan",
    "necesito", "necesitas", "necesitamos", "gusta", "gustan", "gustaría",
    "importa", "parece", "parecen", "piensa", "piensan", "pienso", "creo",
    "crees", "cree", "creen", "siente", "siento", "sientes", "entiendo",
    "entiendes", "entiende", "entienden", "conozco", "conoces", "conoce",
    "recuerdo", "recuerdas", "recuerda", "olvido", "olvidas", "olvida",
    "habla", "hablan", "hablo", "hablas", "hablar", "dime", "diga", "dame",
    "dame", "di", "vamos", "ayuda", "ayudan", "ayudo", "ayudas", "ayudar",
    "funciona", "funcionan", "significa", "significan", "llama", "llaman",
    "llamo", "llamas", "llamar", "nombre", "bueno", "buena", "malo", "mala",
    "empieza", "termina", "acaba", "sigue", "siguen", "falta", "faltan",
    "pasa", "pasan", "paso", "pasó", "pasando", "llega", "llegan", "llegó",
    "queda", "quedan", "quedó", "sale", "salen", "salió", "entra", "entran",
    "abre", "abren", "abrí", "cierra", "cierran", "busca", "buscan", "busco",
    "encuentra", "encuentro", "mira", "miran", "miro", "escucha", "escucho",
    # imperativos y peticiones frecuentes
    "explícame", "explicame", "explica", "cuéntame", "cuentame", "cuenta",
    "muéstrame", "muestrame", "muestra", "enséñame", "ensename", "ayúdame",
    "ayudame", "háblame", "hablame", "resúmeme", "resumeme", "resumen",
    "detállame", "detallame", "detalla", "platicame", "platícame", "responde",
    "respóndeme", "respondeme", "brevemente", "rápidamente", "rapido", "rápido",
    "despacio", "exacto", "exactamente", "realmente", "además", "ademas",
    "enseguida", "igualmente", "entonces", "aunque", "mientras", "madrugada",
    # preguntas y exclamaciones
    "qué", "que", "quién", "quien", "quiénes", "cuál", "cual", "cuáles",
    "cómo", "como", "cuándo", "cuando", "dónde", "donde", "cuánto", "cuánta",
    "cuántos", "cuántas", "por qué", "porqué", "adónde", "hola", "adiós",
    "gracias", "favor", "porfa", "porfavor", "oye", "oigan", "perdón",
    # sustantivos y adjetivos frecuentes
    "hora", "horas", "clima", "tiempo", "fecha", "día", "dias", "día", "hoy",
    "ayer", "mañana", "tarde", "noche", "semana", "mes", "año", "minuto",
    "minutos", "segundo", "segundos", "momento", "ahora", "ahorita", "luego",
    "después", "antes", "siempre", "nunca", "jamás", "vez", "veces", "cosa",
    "cosas", "algo", "nada", "alguien", "nadie", "todos", "gente", "persona",
    "nombre", "vida", "casa", "trabajo", "escuela", "ciudad", "país", "mundo",
    "agua", "comida", "café", "té", "leche", "pan", "queso", "carne", "fruta",
    "sol", "lluvia", "frío", "calor", "viento", "cielo", "nube", "temperatura",
    "grado", "grados", "celsius", "humedad", "clima", "pronóstico", "tiempo",
    "chiste", "chistes", "risa", "broma", "juego", "juegos", "música",
    "canción", "película", "libro", "cuento", "historia", "noticia", "noticias",
    "código", "programa", "archivo", "archivos", "carpeta", "computadora",
    "celular", "teléfono", "pantalla", "foto", "fotos", "imagen", "video",
    "correo", "mensaje", "mensajes", "chat", "internet", "página", "web",
    "número", "números", "cuenta", "dinero", "precio", "hora", "fecha",
    "estado", "estados", "unidos", "méxico", "españa", "mundo", "pais",
    "señor", "señora", "doctor", "doctora", "niño", "niña", "amigo", "amiga",
    "familia", "mamá", "papá", "madre", "padre", "hermano", "hermana", "hijo",
    "hija", "esposo", "esposa", "novio", "novia", "perro", "gato", "animal",
    "coche", "carro", "avión", "tren", "calle", "camino", "puerta", "mesa",
    "silla", "cama", "ropa", "zapato", "color", "colores", "rojo", "azul",
    "verde", "blanco", "negro", "amarillo", "grande", "pequeño", "chico",
    "nuevo", "viejo", "joven", "alto", "bajo", "rápido", "lento", "fácil",
    "difícil", "buen", "buena", "mejor", "peor", "primero", "último", "siguiente",
    "verdad", "mentira", "problema", "pregunta", "respuesta", "ejemplo", "parte",
    "lugar", "forma", "manera", "tipo", "clase", "grupo", "lista", "resultado",
    "información", "dato", "datos", "idea", "plan", "tema", "asunto", "caso",
    "energía", "salud", "médico", "enfermo", "dolor", "cabeza", "mano", "ojo",
    "cuerpo", "mente", "corazón", "amor", "feliz", "triste", "enojado",
    "cansado", "contento", "bien", "mal", "regular", "genial", "excelente",
    "claro", "seguro", "quizá", "quizás", "tal", "vez", "ojalá", "ojala",
    # números
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho",
    "nueve", "diez", "once", "doce", "trece", "catorce", "quince", "veinte",
    "treinta", "cuarenta", "cincuenta", "cien", "mil", "millón", "millones",
))


def _es_palabra_conocida(token: str, extra) -> bool:
    if token in _PALABRAS_COMUNES or token in extra:
        return True
    if len(token) <= 2 or token.isdigit():
        return True
    return False


def _construir_vocabulario_conocido(nombre_usuario, nombre_ia, programas) -> set:
    palabras = set()

    def _agregar(texto):
        for t in re.split(r"[^\wáéíóúüñ]+", str(texto or "").lower()):
            if t:
                palabras.add(t)

    _agregar(nombre_usuario)
    _agregar(nombre_ia)
    for alias in (programas or {}):
        _agregar(alias)
    try:
        for termino in cargar_configuracion().get("vocabulario_extra", []):
            _agregar(termino)
    except Exception:
        pass
    try:
        for clave, valor in (cargar_memoria() or {}).items():
            _agregar(clave)
            if isinstance(valor, list):
                for v in valor:
                    _agregar(v)
            else:
                _agregar(valor)
    except Exception:
        pass
    return palabras


_PREFIJOS_PREGUNTA = (
    "qué es", "que es", "qué son", "que son", "quiénes", "quienes",
    "quién es", "quien es", "cuál es", "cual es", "cómo se", "como se",
    "dónde", "donde", "cuándo", "cuando", "cuánto", "cuanto",
    "para qué", "para que", "por qué",
)


def _mensaje_poco_claro(texto: str, extra=None) -> bool:
    """Heurística para dictado confuso (solo voz y solo modelos locales).

    Dispara con frases cortas que terminan en conector colgado o con una
    única palabra funcional suelta. Las preguntas se excluyen siempre para
    no pedir repetición ante nombres propios/palabras raras.
    """
    limpio = (texto or "").strip()
    tokens = [t for t in re.split(r"[^\wáéíóúüñ]+", limpio.lower()) if t]
    if not tokens or len(tokens) > 8:
        return False
    if "?" in limpio or "¿" in limpio:
        return False
    if " ".join(tokens).startswith(_PREFIJOS_PREGUNTA):
        return False
    if len(tokens) == 1:
        return tokens[0] in _PALABRAS_SOLAS_RARAS
    return tokens[-1] in _CONECTORES_COLGANTES


_PALABRAS_NO_CONTENIDO = frozenset(
    ("a al algo como cómo con cuál cual cuando cuándo cuanto cuánto de del desde "
     "donde dónde el la las lo los es esa ese eso esta este esto fue ha hay le "
     "les mas más me mi mis mucho muy nada ni no o os para pero por porque que "
     "qué quien quién se según si sin sobre son su sus te tiene tienen tu tus un "
     "una uno unos y ya the of and or to in is are a an online").split()
)


def _sin_acentos(texto: str) -> str:
    mapa = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return (texto or "").translate(mapa).lower()


_PALABRAS_SIN_TEMA = _PALABRAS_NO_CONTENIDO | frozenset((
    "dime dame diga digame cuentame cuentanos explicame explica decime "
    "responde decir mencioname hablame ahora ahorita luego entonces".split()
))


def _tiene_tema_definido(texto: str) -> bool:
    """True si la frase tiene al menos una palabra con tema propio.

    "qué es The Legend of Zelda" -> True (zelda/ocarina).
    "pero dime qué es" -> False (solo conectores y verbos de petición).
    """
    palabras = re.split(r"[^\wáéíóúüñ]+", _sin_acentos(texto or ""))
    return any(len(p) > 2 and p not in _PALABRAS_SIN_TEMA for p in palabras)


_PREFIJOS_DEFINICION_BUSQUEDA = (
    "qué es", "que es", "qué son", "que son", "quién es", "quien es",
    "quiénes son", "quienes son", "qué significa", "que significa",
    "cómo se llama", "como se llama", "cuál es", "cual es",
)

_PALABRAS_BUSQUEDA_EXPLICITA = (
    "busca", "búscame", "buscalo", "búscalo", "buscar", "en internet",
    "en google", "en la web", "noticias", "precio", "precios", "cotización",
    "cotizacion", "cuánto cuesta", "cuanto cuesta", "actualmente",
    "última hora", "ultima hora", "de hoy", "2025", "2026",
)


def _pregunta_simple_sin_busqueda(texto: str) -> bool:
    tokens = [t for t in re.split(r"[^\wáéíóúüñ]+", (texto or "").lower()) if t]
    if not tokens or len(tokens) > 8:
        return False
    return " ".join(tokens).startswith(_PREFIJOS_DEFINICION_BUSQUEDA)


def _pide_busqueda_explicita(texto_lower: str) -> bool:
    return _texto_contiene_palabra(texto_lower, _PALABRAS_BUSQUEDA_EXPLICITA)


_PATRON_PREGUNTA_EXPLICATIVA = re.compile(
    r'\b('
    r'qu[eé]\s+(es|son|significa|fue|hace|opinas|piensas)'
    r'|por\s+qu[eé]'
    r'|para\s+qu[eé]'
    r'|qui[eé]n\s+(es|son|eres|fue|ser[aá])'
    r'|c[oó]mo\s+(funciona|se\s+\w+|hace)'
    r'|cu[aá]l\s+es'
    r'|d[oó]nde\s+(est[aá]|queda)'
    r'|cu[aá]ndo\s+\w+'
    r')',
    re.IGNORECASE,
)


def _es_pregunta_explicativa(texto: str) -> bool:
    return bool(_PATRON_PREGUNTA_EXPLICATIVA.search(texto or ""))


def _relevancia_contexto(consulta: str, contexto: str) -> float:
    """Fracción de palabras significativas de la consulta presentes en el contexto."""
    palabras = [p for p in re.split(r"[^\wáéíóúüñ]+", _sin_acentos(consulta)) if p]
    significativas = [
        p for p in palabras if len(p) > 2 and p not in _PALABRAS_NO_CONTENIDO]
    if not significativas:
        return 1.0
    tokens_contexto = set(re.split(r"[^\wáéíóúüñ]+", _sin_acentos(contexto)))
    presentes = sum(1 for p in significativas if p in tokens_contexto)
    return presentes / len(significativas)


def _es_peticion_de_receta(texto: str) -> bool:
    if not _texto_contiene_palabra(texto, _PALABRAS_RECETA):
        return False
    return _texto_contiene_palabra(texto, _VERBOS_PETICION_RECETA)

def _construir_query_receta(texto_lower: str) -> str:
    texto = texto_lower
    for verbo in _VERBOS_PETICION_RECETA:
        texto = re.sub(r'\b' + re.escape(verbo) + r'\b', ' ', texto, flags=re.IGNORECASE)
    for basura in _PALABRAS_BASURA_RECETA:
        texto = re.sub(r'\b' + re.escape(basura) + r'\b', ' ', texto, flags=re.IGNORECASE)
    texto = re.sub(r'\s+', ' ', texto).strip(" ,.;:!?¡¿")
    if "receta" not in texto:
        texto = f"receta de {texto}".strip()
    return texto

def _quiere_respuesta_larga(mensaje_usuario: str) -> bool:
    texto = (mensaje_usuario or "").lower()
    if _es_peticion_de_receta(texto):
        return True
    return _texto_contiene_palabra(texto, _PALABRAS_RESPUESTA_LARGA)

_PATRON_ORACION_SIN_PUNTO = re.compile(r'[a-záéíóúñ]\s+[A-ZÁÉÍÓÚÑ]')

_PATRON_FIN_VALIDO = re.compile(r'[.!?…”»)\]}*_`~]$')


def _recortar_cola_trunca(texto: str, minimo: int = 120) -> str:
    """Quita el último fragmento si la respuesta quedó cortada a media idea.

    Red de seguridad por si el modelo se pasó del límite de tokens: un final
    como "...es:" o '...como en "' se recorta a la última frase completa.
    No toca respuestas completas, textos cortos ni bloques de código.
    """
    if not texto:
        return texto
    recorte = texto.strip()
    if len(recorte) < minimo or "```" in recorte:
        return texto
    if _PATRON_FIN_VALIDO.search(recorte):
        return texto
    if re.search(r'[\U0001F300-\U0001FAFF]$', recorte):
        return texto
    partes = [p for p in re.split(r'(?<=[.!?…])\s+', recorte) if p.strip()]
    if len(partes) >= 2:
        return " ".join(partes[:-1]).strip()
    return texto


def _forzar_brevedad(texto: str, maximo_oraciones: int = 2, maximo_caracteres: int = 350) -> str:
    oraciones = [o for o in re.split(r'(?<=[.!?])\s+', texto.strip()) if o.strip()]
    if len(oraciones) > maximo_oraciones:
        return " ".join(oraciones[:maximo_oraciones]).strip()

    recorte = texto.strip()
    if maximo_caracteres is None:
        return recorte
    parece_run_on = len(_PATRON_ORACION_SIN_PUNTO.findall(recorte)) >= 2
    if parece_run_on and len(recorte) > maximo_caracteres:
        recorte = recorte[:maximo_caracteres].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return recorte

def _limpiar_respuesta_chat(texto: str, nombre_ia: str, nombre_usuario: str, tono: str,
                            mensaje_usuario: str = "", es_chiste: bool = False,
                            max_oraciones: int = 2, api: bool = False,
                            max_caracteres: int = 350) -> str:
    if "```" in (texto or ""):
        # Respuesta con bloques de código (típico en turnos con tools):
        # se limpia SOLO la prosa y NUNCA se recorta, o el código muere.
        partes = re.split(r"(```[\s\S]*?(?:```|$))", texto)
        for i, parte in enumerate(partes):
            if parte.startswith("```"):
                continue
            parte = _quitar_frases_de_soporte(parte)
            parte = _limpiar_basura_generada(parte, nombre_ia, nombre_usuario,
                                             tono, api=api)
            partes[i] = parte
        return "".join(partes).strip()

    texto = _quitar_frases_de_soporte(texto)
    texto = _limpiar_basura_generada(texto, nombre_ia, nombre_usuario, tono, api=api)

    if not _quiere_respuesta_larga(mensaje_usuario) and not es_chiste:
        texto = _forzar_brevedad(texto, maximo_oraciones=max_oraciones,
                                 maximo_caracteres=max_caracteres)
    texto = _recortar_cola_trunca(texto)
    return texto


class CorrectorProgresivo:
    """Aplica las correcciones del chat mientras el texto aún se genera.

    El worker alimenta fragmentos crudos y el corrector devuelve snapshots
    del texto visible: lo ya escrito sale en crudo al instante y, cada vez
    que se completa una oración, esa oración se re-renderiza corregida
    (frases prohibidas, basura, género) con las MISMAS reglas del pipeline
    final. Al terminar, el pipeline clásico sigue siendo la autoridad; en
    los casos comunes su salida coincide con lo ya mostrado y no hay salto.

    No toca Tkinter: solo strings. Thread-safe para un único productor.
    """

    def __init__(self, *, nombre_ia, nombre_usuario, tono, mensaje_usuario,
                 api, max_oraciones, sin_tope, cabecera, prefill,
                 sexo_ia, sexo_usuario, msg_exito):
        self._nombre_ia = nombre_ia or ""
        self._nombre_usuario = nombre_usuario or ""
        self._tono = tono or ""
        self._mensaje_usuario = mensaje_usuario or ""
        self._api = bool(api)
        self._max_oraciones = max_oraciones or 2
        self._sin_tope = bool(sin_tope)
        self._sexo_ia = sexo_ia or ""
        self._sexo_usuario = sexo_usuario or ""
        self._msg_exito = msg_exito or ""
        # Cabecera (éxito de herramienta + prefill de memoria) en el mismo
        # orden que el pipeline final; se emite con el primer contenido.
        # Se guardan por separado para no duplicar el prefill si el cuerpo
        # ya empieza con él (igual que el final).
        self._cabecera_exito = str(cabecera).strip() if cabecera else ""
        self._cabecera_prefill = str(prefill).strip() if prefill else ""
        try:
            self._prefill_head = self._cabecera_prefill.lower()[:10]
        except Exception:
            self._prefill_head = ""
        self._crudo = ""
        self._consumido = 0
        self._fijas = []  # [(oracion_corregida, separador_original)]
        self._congelado = False
        self._solo_crudo = False
        self._ultimo_snapshot = None

    # ------------------------------------------------------------- entrada

    def alimentar(self, fragmento):
        """Añade un fragmento crudo; devuelve el nuevo visible o None."""
        try:
            if fragmento:
                self._crudo += str(fragmento)
        except Exception:
            return None
        try:
            return self._recalcular()
        except Exception:
            return None

    def finalizar(self):
        """Vacía el resto como oración final (para tests/convergencia)."""
        try:
            resto = self._crudo[self._consumido:].strip()
            if resto and not self._congelado and not self._tope_alcanzado():
                corregida = self._corregir_oracion(resto)
                if corregida:
                    self._fijas.append((corregida, ""))
            # El resto ya está volcado: evita que aparezca también como cola.
            self._consumido = len(self._crudo)
            snap = self._snapshot()
            try:
                return _recortar_cola_trunca(snap) if snap else ""
            except Exception:
                return snap
        except Exception:
            return self._ultimo_snapshot or ""

    # ------------------------------------------------------------ internas

    def _marcadores_corte(self):
        marcadores = ["\nUsuario:", "\nTú:", "\nTu:",
                      "\nIA:", "\nAsistente:"]
        if self._nombre_usuario:
            marcadores.append(f"\n{self._nombre_usuario}:")
        if self._nombre_ia:
            marcadores.append(f"\n{self._nombre_ia}:")
        return marcadores

    def _cortar_por_marcador(self) -> bool:
        """Corta el buffer en el primer marcador de rol (como el final)."""
        try:
            bajo = self._crudo.lower()
        except Exception:
            return False
        corte = -1
        for marcador in self._marcadores_corte():
            try:
                idx = bajo.find(marcador.lower())
            except Exception:
                continue
            if idx != -1 and (corte == -1 or idx < corte):
                corte = idx
        if corte == -1:
            return False
        self._crudo = self._crudo[:corte]
        if self._consumido > len(self._crudo):
            self._consumido = len(self._crudo)
        self._congelado = True
        return True

    def _tope_alcanzado(self) -> bool:
        return (not self._sin_tope) and len(self._fijas) >= self._max_oraciones

    def _extraer_completas(self):
        """Oráculas recién completadas [(texto, separador)].

        Usa la misma semántica de corte que el pipeline final
        (``re.split(r'(?<=[.!?])\\s+', ...)``): lo que el final contaría
        como oración, el vivo lo cierra igual. Así el tope converge.
        """
        tail = self._crudo[self._consumido:]
        if not tail:
            return []
        out = []
        cursor = 0
        for m in re.finditer(r'[.!?]\s+', tail):
            fin = m.end()
            texto = tail[cursor:m.start() + 1].strip()
            separador = tail[m.start() + 1:fin]
            cursor = fin
            if texto:
                out.append((texto, separador))
        self._consumido += cursor
        return out

    def _basura_oracion(self, texto: str, primera: bool) -> str:
        """Subconjunto por-oración de _limpiar_basura_generada."""
        t = texto
        if self._msg_exito and self._msg_exito.lower() in t.lower():
            t = re.sub(re.escape(self._msg_exito), '', t,
                       flags=re.IGNORECASE).strip()
            t = re.sub(r'^[\!\,\.\;\?]\s*', '', t)
        if self._tono:
            t = re.sub(r'[\(\[]\s*' + re.escape(self._tono) + r'\s*[\)\]]',
                       '', t, flags=re.IGNORECASE).strip()
        if primera and self._nombre_ia:
            patron_nombre = (r'^(?:\*.*?\*\s*)?(?:' + re.escape(self._nombre_ia)
                             + r'|IA|Asistente)\s*:\s*["\']?')
            t = re.sub(patron_nombre, '', t, flags=re.IGNORECASE)
        if self._api:
            t = re.sub(r'\*\*([^*]+)\*\*', r'\1', t)
            t = re.sub(r'\*([^*]+)\*', r'\1', t)
        else:
            t = re.sub(r'\[.*?\]', '', t)
            t = re.sub(r'\(.*?\)', '', t)
            t = re.sub(r'\*\*[^*]*\*\*', '', t)
            t = re.sub(r'\*[^*]*\*', '', t)
            t = t.replace('*', '')
        t = _PATRON_EMOJIS.sub('', t)
        t = _PATRON_EMOTICONOS_TEXTO.sub('', t)
        t = re.sub(r'\s+([,.;:!?])', r'\1', t)
        t = re.sub(r'\s{2,}', ' ', t)
        return t.strip()

    def _corregir_oracion(self, texto: str) -> str:
        t = (texto or "").strip()
        if not t:
            return ""
        # Misma criba por oración que _quitar_frases_de_soporte.
        if _ORACIONES_PROHIBIDAS.search(t):
            return ""
        primera = len(self._fijas) == 0
        t = self._basura_oracion(t, primera)
        if not t:
            return ""
        # El género necesita la oración completa (spaCy); por eso corre
        # aquí y no por palabra. Casos comunes son locales a la oración.
        if not self._api:
            try:
                t = corregir_genero(t, self._sexo_ia, self._sexo_usuario,
                                    self._nombre_usuario, self._nombre_ia,
                                    self._tono, self._mensaje_usuario)
            except Exception:
                pass
        return t.strip()

    def _normalizar_separador(self, separador: str) -> str:
        # Converge con _limpiar_basura_generada: solo sobrevive un \n simple;
        # lo demás colapsa a un espacio. En modo con tope, _forzar_brevedad
        # re-uniría todo con " " de todos modos.
        try:
            if self._sin_tope and separador == "\n":
                return "\n"
        except Exception:
            pass
        return " "

    def _recalcular(self):
        if self._congelado:
            return None
        if "```" in self._crudo:
            # Con código: crudo en vivo (el final lo reconstruye igual).
            self._solo_crudo = True
        if not self._solo_crudo and self._cortar_por_marcador():
            pass
        if not self._solo_crudo:
            for texto_or, separador in self._extraer_completas():
                if self._tope_alcanzado():
                    self._congelado = True
                    break
                corregida = self._corregir_oracion(texto_or)
                if corregida:
                    self._fijas.append((corregida, separador))
        snap = self._snapshot()
        if snap != self._ultimo_snapshot:
            self._ultimo_snapshot = snap
            return snap
        return None

    def _cuerpo_visible(self) -> str:
        if self._solo_crudo:
            return self._crudo
        # Al alcanzar el tope de oraciones se deja de añadir texto (el final
        # recortaría lo mismo), así el vivo no muestra de más.
        cola = "" if self._tope_alcanzado() else self._crudo[self._consumido:]
        partes = []
        for i, (oracion, separador) in enumerate(self._fijas):
            partes.append(oracion)
            if i < len(self._fijas) - 1 or cola:
                partes.append(self._normalizar_separador(separador))
        if cola:
            partes.append(cola)
        return "".join(partes)

    def _snapshot(self):
        cuerpo = self._cuerpo_visible()
        if not cuerpo.strip():
            return None
        partes = []
        if self._cabecera_exito:
            partes.append(self._cabecera_exito)
        # El final no duplica el prefill si el cuerpo ya empieza con él.
        try:
            duplica = bool(
                self._prefill_head
                and cuerpo.strip().lower().startswith(self._prefill_head))
        except Exception:
            duplica = False
        if self._cabecera_prefill and not duplica:
            partes.append(self._cabecera_prefill)
        if not partes:
            return cuerpo.strip()
        return f"{' '.join(partes)} {cuerpo}".strip()

def invalidar_cache_llm() -> None:
    """Descarta los clientes cacheados (local y API).

    Necesario cuando cambian credenciales/modelo de la API en caliente: sin
    esto, el cliente viejo se reutiliza hasta reiniciar el programa.
    """
    with _llm_cache_lock:
        _llm_cache.clear()
    print("[API] Caché de modelos invalidada (aplicarán los cambios al instante).")


def _obtener_llm(modelo: str, temperatura: float, tiempo_memoria: str = KEEP_ALIVE,
                 penalizacion_repeticion: float = 1.0, max_tokens: int | None = None,
                 num_ctx: int = 4096, permitir_parrafos: bool = False,
                 forzar_local: bool = False):
    if not forzar_local:
        rol_api = _rol_api_para_modelo(modelo)
        if rol_api:
            api = obtener_config_api(rol_api)
            if api_disponible(api):
                modelo_api = (api["modelo_chat"] if rol_api == "chat"
                              else api["modelo_codigo"])
                clave_api = ("api", api["base_url"], api["api_key"],
                             modelo_api, temperatura, max_tokens, repr(sorted(api.items())))
                with _llm_cache_lock:
                    cliente = _llm_cache.get(clave_api)
                    if cliente is None:
                        # max_tokens=None en la API deja el tope por defecto
                        # del proveedor (DeepSeek: 4096) que TRUNCA respuestas
                        # multi-archivo del agente; se sube a un techo seguro.
                        cliente = ClienteAPIOnline(
                            api_key=api["api_key"], base_url=api["base_url"],
                            modelo=modelo_api, temperature=temperatura,
                            max_tokens=max_tokens or api.get("max_tokens", 8192),
                            stop=STOP_API_CHAT if rol_api == "chat" else None,
                            timeout=api.get("timeout", 180),
                            parametros=api.get("parametros"),
                            token_param=api.get("token_param", "max_tokens"),
                        )
                        _llm_cache[clave_api] = cliente
                        print(f"[API] Modo API -> {rol_api} "
                              f"(modelo={modelo_api}, base={api['base_url']})")
                    return cliente

    clave = (modelo, temperatura, tiempo_memoria, penalizacion_repeticion, max_tokens, num_ctx, permitir_parrafos)
    with _llm_cache_lock:
        llm = _llm_cache.get(clave)
        if llm is None:
            # Timeout de LECTURA por chunk: si Ollama/ROCm se congela a mitad
            # del stream, sin esto el bucle queda bloqueado hasta 30 minutos.
            try:
                import httpx
                timeout_cfg = httpx.Timeout(TIMEOUT_OLLAMA_SEGUNDOS,
                                            connect=15.0,
                                            read=TIMEOUT_LECTURA_STREAM)
            except Exception:
                timeout_cfg = TIMEOUT_OLLAMA_SEGUNDOS
            kwargs = dict(
                model=modelo,
                temperature=temperatura,
                keep_alive=tiempo_memoria,
                repeat_penalty=penalizacion_repeticion,
                num_ctx=num_ctx,
                client_kwargs={"timeout": timeout_cfg},
            )
            if max_tokens is not None:
                kwargs["num_predict"] = max_tokens
            if modelo == MODELO_CHAT:
                kwargs["stop"] = ["\nUsuario:", "\nTú:", "\nTu:"]
            llm = ChatOllama(**kwargs)
            _llm_cache[clave] = llm
        return llm

def reescribir_consulta_busqueda(prompt: str) -> str:
    """Llamada CORTA al LLM (API) para reescribir una consulta de búsqueda.

    Sin streaming ni herramientas, con timeout de 3 s. Solo usa la API (no
    carga el modelo local). Si falla o no hay key, devuelve "" para que la
    búsqueda use el fallback por regex.
    """
    try:
        if not _hay_internet():
            return ""
        api = obtener_config_api()
        if not api_key_configurada(api.get("api_key")):
            return ""
        cliente = ClienteAPIOnline(
            api_key=api["api_key"], base_url=api["base_url"],
            modelo=api["modelo_chat"], temperature=0.0,
            max_tokens=160, timeout=3.0,
        )
        respuesta = cliente.invoke([HumanMessage(content=prompt)])
        return (respuesta.content or "").strip()
    except Exception:
        return ""


def registrar_reescritor_busqueda() -> None:
    """Registra la reescritura de consultas con LLM en la capa de búsqueda."""
    try:
        from services.web_search import configurar_llm
        configurar_llm(reescribir_consulta_busqueda)
        print("[BÚSQUEDA] Reescritura de consultas con LLM activada (API).")
    except Exception:
        pass


def _construir_instruccion_documento(nombre: str, nombre_usuario: str, tono: str) -> str:
    return (
        f"Eres {nombre}, asistente de {nombre_usuario}. Tu única tarea ahora es leer el "
        f"documento adjunto y responder con precisión. Si no dio una instrucción puntual, "
        f"da un resumen breve y útil; si preguntó algo específico, respóndele basándote "
        f"ÚNICAMENTE en el contenido del documento. No inventes datos que no estén en el texto. "
        f"Tono: {tono}, pero prioriza la exactitud sobre la personalidad en esta respuesta."
    )

def generar_reaccion_autonoma(evento_sistema: str) -> str:
    config = cargar_configuracion()
    nombre = config.get("nombre_ia", "Zerai")
    nombre_usuario = config.get("nombre_usuario", "Usuario").strip()
    personalidad = config.get("personalidad", "")
    tono = config.get("tono_respuesta", "").strip() or "neutral"
    llm = _obtener_llm(
        MODELO_CHAT, 0.6, penalizacion_repeticion=1.3,
        forzar_local=not config.get("api_para_reacciones", False))
    instruccion_sistema = _construir_instruccion_sistema(nombre, nombre_usuario, personalidad, "", es_tecnico=False, tono=tono)

    mensaje_interno = (
        f"Aviso del sistema: {evento_sistema}\n"
        f"Genera una respuesta conversacional y breve para {nombre_usuario} acompañando esta alerta. Aplica tu personalidad, pero mantente enfocada en el aviso."
    )

    with _historial_lock:
        historial_previo = list(_historial_chat)

    mensajes = [
        SystemMessage(content=instruccion_sistema),
        *historial_previo,
        HumanMessage(content=mensaje_interno),
    ]

    respuesta = ""
    with _generacion_lock:
        for _intento in range(2):
            try:
                resultado = llm.invoke(mensajes)
                respuesta = _quitar_frases_de_soporte((resultado.content or "").strip())
                if respuesta:
                    break
            except Exception:
                respuesta = ""
                break

    if not respuesta:
        return ""

    respuesta = _limpiar_respuesta_chat(respuesta, nombre, nombre_usuario, tono,
                                        api=isinstance(llm, ClienteAPIOnline))

    sexo_ia = config.get("sexo_ia", "Femenino")
    sexo_usuario = config.get("sexo_usuario", "Masculino")
    if not isinstance(llm, ClienteAPIOnline):
        respuesta = corregir_genero(respuesta, sexo_ia, sexo_usuario, nombre_usuario)

    with _historial_lock:
        _historial_chat.append(HumanMessage(content=f"[El Sistema emitió la siguiente alerta a la interfaz]: {evento_sistema}"))
        _historial_chat.append(AIMessage(content=respuesta))
        _marcar_ultimo_turno(False)
        _gestionar_ventana_deslizante(_historial_chat)

    return respuesta

def _obtener_prefill_memoria(mensaje: str) -> str:
    texto = mensaje.lower()
    try:
        memoria = cargar_memoria()
    except Exception:
        return ""
    if not memoria: return ""

    es_pregunta = bool(re.search(r'\b(dime|cu[aá]l|qu[eé]|c[oó]mo|recuerdas|sabes)\b|\?|¿', texto))
    if not es_pregunta: return ""

    def _en_cooldown(clave: str) -> bool:
        ahora = time.monotonic()
        with _memoria_prefill_lock:
            ultimo = _memoria_prefill_reciente.get(clave)
            if ultimo is not None and (ahora - ultimo) < COOLDOWN_PREFILL_SEGUNDOS:
                return True
            _memoria_prefill_reciente[clave] = ahora
            return False

    if "favorito" in texto or "favorita" in texto:
        for clave_mem, valor in memoria.items():
            if clave_mem.startswith("favorito_"):
                categoria = clave_mem.split("_", 1)[1]
                if categoria in texto:
                    if _en_cooldown(clave_mem):
                        return ""
                    return f"Tu {categoria} favorit@ es {valor}."

    mapeo = {
        "trabajo": ("trabajo", "Tu trabajo es"),
        "edad": ("edad", "Tienes"),
        "cumpleaños": ("cumpleanos", "Tu cumpleaños es el"),
        "cumpleanos": ("cumpleanos", "Tu cumpleaños es el"),
        "ciudad": ("ciudad", "Vives en"),
        "carrera": ("carrera", "Estudias la carrera de"),
        "estudio": ("carrera", "Estudias la carrera de"),
        "deporte": ("deporte", "Practicas el deporte de"),
        "confesion": ("confesiones", "Me confesaste que"),
        "secreto": ("secretos", "Tu secreto es que"),
        "relación": ("relacion", "Tu relación conmigo es de"),
        "relacion": ("relacion", "Tu relación conmigo es de"),
    }

    for palabra, (clave_mem, frase) in mapeo.items():
        if palabra in texto and clave_mem in memoria:
            if _en_cooldown(clave_mem):
                return ""
            valor = memoria[clave_mem]
            texto_valor = ", ".join(valor) if isinstance(valor, list) else str(valor)
            if "edad" in palabra:
                return f"{frase} {texto_valor} años."
            return f"{frase} {texto_valor}."

    for clave_mem in memoria.keys():
        if clave_mem.startswith("mascota_"):
            tipo_animal = clave_mem.split("_", 1)[1]
            if tipo_animal in texto or "mascota" in texto:
                if _en_cooldown(clave_mem):
                    return ""
                nombre_mascota = memoria[clave_mem]
                return f"Tu mascota ({tipo_animal}) se llama {nombre_mascota}."

    return ""

def _calcular_num_ctx_y_max_tokens_tecnico(mensaje_usuario: str, contexto_archivo: str,
                                           piso: int = CODE_MAX_TOKENS_CODIGO) -> tuple:
    tokens_aprox = (len(mensaje_usuario) + len(contexto_archivo)) // 4
    margen_prompt = tokens_aprox + 800

    salida_estimada = max(piso, min(tokens_aprox + 500, CODE_MAX_TOKENS_TOPE))

    num_ctx = 65536
    for tope in (4096, 8192, 16384, 32768, 65536):
        if margen_prompt + salida_estimada <= tope:
            num_ctx = tope
            break

    espacio_para_respuesta = num_ctx - margen_prompt
    max_tokens = max(piso, min(espacio_para_respuesta, salida_estimada))
    return num_ctx, max_tokens

_SEÑALES_TOOLS_CHAT = (
    "archivo", "carpeta", "lee ", "leer", "crea ", "crear ", "créame",
    "creame", "edita", "editar", "borra", "elimina", "busca", "buscar",
    "localiza", "renombra", "mueve", "guarda", "lista los", "lista mis",
    "genera", "escribe", "hazme", "haz un", "haz una", "construye",
    "desarrolla", "implementa", "programa", "dame un codigo",
    "dame un código", "dame el codigo", "dame el código", "proyecto",
    "pagina web", "página web", "html", "javascript", "python", "script",
    "juego", "tetris", "snake", ".py", ".js", ".html", ".txt", ".md",
    ".json", ".csv", "captura", "screenshot", "capturas", "procesos",
    "proceso", "ram", "cpu", "base de datos", "sql",
)


def _debe_usar_tools(config, es_tecnico: bool, mensaje: str) -> bool:
    try:
        activas = bool(config.get("tools_activas", True))
    except Exception:
        activas = True
    if not activas:
        return False
    if es_tecnico:
        return True
    low = (mensaje or "").lower()
    return any(s in low for s in _SEÑALES_TOOLS_CHAT)


def _dict_a_langchain(m: dict):
    rol = (m or {}).get("role", "user")
    contenido = (m or {}).get("content", "") or ""
    if rol == "system":
        return SystemMessage(content=contenido)
    if rol == "assistant":
        return AIMessage(content=contenido)
    if rol == "tool":
        return HumanMessage(content=f"[RESULTADO DE HERRAMIENTA]\n{contenido}")
    return HumanMessage(content=contenido)


def _tecnicas_estilo_texto(max_chars: int = 3500) -> str:
    """Biblioteca de técnicas de arte (resources/estilo/*.md) para el prompt.

    Da al modelo la referencia concreta de "cómo verse bien" (Three.js,
    Canvas 2D, UI). Solo se usa en Modo API (prompt largo)."""
    try:
        base = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "resources", "estilo")
        if not os.path.isdir(base):
            return ""
        partes = []
        for nombre in sorted(os.listdir(base)):
            if not nombre.lower().endswith(".md"):
                continue
            try:
                with open(os.path.join(base, nombre), "r",
                          encoding="utf-8") as f:
                    partes.append(f.read().strip())
            except OSError:
                continue
        texto = "\n\n".join(partes)
        if len(texto) > max_chars:
            texto = texto[:max_chars] + "\n[...]"
        return texto
    except Exception:
        return ""


def _prompt_tools(es_api: bool = False) -> str:
    try:
        from services.tools.catalogo import registrar_catalogo
        from services.tools.registro import catalogo_texto
        from utils.workspace import ruta_base
        registrar_catalogo()
        catalogo = catalogo_texto()
        carpeta = ruta_base()
    except Exception as e:
        print(f"[TOOLS] No pude construir el prompt de herramientas: {e}")
        return ""
    # Bloque extra SOLO para el Modo API código (modelo grande y capaz): el
    # modelo local pequeño no puede seguir razonamiento largo y se degrada.
    # Recrea el método de un ingeniero senior: entender → diagnosticar la
    # causa raíz → respetar el contrato entre archivos → verificar ejecutando
    # → iterar. Evita entregas que "compilan" pero están rotas (p. ej. una
    # página sin el objeto principal visible).
    bloque_api = ""
    if es_api:
        bloque_api = (
            "CÓMO PIENSAS Y TRABAJAS (ingeniero senior — esto marca la "
            "diferencia y es OBLIGATORIO):\n"
            "1. ENTIENDE ANTES DE ESCRIBIR: lee los archivos implicados y el "
            "objetivo; si algo ya existe, parte de su contenido REAL, no de "
            "suposiciones.\n"
            "2. DIAGNOSTICA LA CAUSA RAÍZ: antes de arreglar, determina POR QUÉ "
            "falla (un dato/contrato que no cuadra, un valor que queda "
            "indefinido/NaN, un id o referencia inexistente, código que nunca "
            "se ejecuta). Prohibido parchear síntomas: corrige la causa.\n"
            "3. RESPETA EL CONTRATO ENTRE ARCHIVOS: todo lo que cruza archivos "
            "debe coincidir EXACTAMENTE: ids del HTML ↔ getElementById/"
            "querySelector del JS, clases del CSS ↔ classList/HTML, nombres de "
            "funciones y eventos realmente enlazados, imports, rutas y "
            "formatos de datos.\n"
            "4. TRAZA EL FLUJO EN EJECUCIÓN: comprueba que el programa ARRANCA "
            "y hace lo suyo (se inicializa al cargar, se crean los objetos, se "
            "registran los handlers, corre el loop/render). Un archivo que "
            "'compila' pero nunca se ejecuta está roto.\n"
            "5. VERIFICA EJECUTANDO, NO ASUMAS: primero 'entorno' para conocer "
            "la receta; luego 'ejecutar' para build/run, 'probar' para tests "
            "REALES y 'ui_web' para tocar botones/campos de la web (con asserts "
            "y errores de consola). Para apps de escritorio usa 'ui_escritorio' "
            "(abrir, clic, teclado, captura, assert). 'capturar_pagina' sirve "
            "para una captura rápida, pero NO sustituye a probar la interacción. "
            "NOTA: en tu caso (modelo API) SÍ debes verificar ejecutando.\n"
            "6. ITERA HASTA QUE FUNCIONE: verificación → corrección → "
            "verificación, hasta que no haya errores y el comportamiento sea el "
            "esperado. No entregues nada sin haber comprobado que funciona.\n"
            "7. DESPUÉS DE LEER, ACTÚA: puedes leer los archivos las veces que "
            "necesites (incluso el mismo), pero cuando tengas el contexto, "
            "EDITA/CREA o RESPONDE el resultado; no te quedes leyendo "
            "indefinidamente. No te limites a ciertos archivos: puedes crear o "
            "corregir CUALQUIER lenguaje, formato, config o archivo sin "
            "extensión.\n"
            "8. EVIDENCIA OBLIGATORIA: no digas 'listo' sin al menos una de "
            "estas evidencias REALES: build con exit 0, tests con passed>0 y "
            "failed=0, ejecución smoke sin error, o flujo de UI con asserts. "
            "Si no puedes ejecutar, dilo y entrega con advertencia; nunca lo "
            "presentes como verificado.\n"
            "9. SI FALTA UN RUNTIME: usa [TOOL: instalar | lenguajes: go,rust] "
            "(pide confirmación y espera) o [TOOL: ejecutar | comando: ...]. "
            "Después vuelve a 'entorno' para confirmar que ya aparece.\n\n"
            "VERIFICACIÓN POR TIPO DE PROYECTO (obligatoria):\n"
            "- WEB (HTML/JS/React/Vue...): 'ui_web' con acciones explícitas: "
            "carga, click en cada pestaña/botón, rellena formularios, "
            "assert_text/assert_value y assert_no_console_errors. Un botón que "
            "no responde o un error de consola es un fallo.\n"
            "- CLI/script: 'probar' (tests) y 'ejecutar' el programa con una "
            "entrada real; revisa exit code, stdout y stderr.\n"
            "- ESCRITORIO (Tk/Qt/WinForms/consola con GUI): 'ui_escritorio' "
            "para abrir la app, esperar la ventana, listar_controles, hacer "
            "click/escribir, capturar y assert_title/assert_text.\n"
            "- LIBRERÍA: 'probar' con los tests del proyecto; si no hay tests, "
            "crea uno mínimo que importe y use la API pública.\n\n"
            "DIRECCIÓN DE ARTE (obligatoria si algo debe verse BONITO: juegos, "
            "escenas, avatares, UIs):\n"
            "- ANTES de escribir código, define un BRIEF: estilo (p. ej. \"anime "
            "cel-shaded\", \"arcade neón estilo Rocket League\"), PALETA de 3-5 "
            "colores (dame los hex), proporciones/silueta, materiales/sombreado, "
            "iluminación, ATMÓSFERA y 2-3 referencias por nombre.\n"
            "- Guárdalo con [TOOL: notas_guardar | clave: brief_arte | valor: ...] "
            "y construye EXACTAMENTE a ese brief.\n"
            "- PROHIBIDO lo simple: nada de un solo cubo/cápsula por personaje, ni "
            "colores planos sin sombreado, ni pantallas vacías. Un personaje lleva "
            "cabeza+torso+brazos+piernas+detalles (cabello por capas, accesorios); "
            "una escena lleva fondo con profundidad, al menos 3 luces, suelo con "
            "material y atmósfera (fog/partículas).\n"
            "- Aplica las TÉCNICAS de la biblioteca de abajo (sección "
            "'TÉCNICAS PARA VERSE BIEN').\n\n"
            "CHECKLIST FINAL (revísalo en tu cabeza antes de responder):\n"
            "- ¿Cada id/selector del JS existe en el HTML con la etiqueta "
            "correcta (canvas, input, button...)?\n"
            "- ¿Cada clase usada en el JS existe en el CSS?\n"
            "- ¿Toda función referenciada está definida y todo evento está "
            "enlazado de verdad?\n"
            "- ¿El programa se INICIALIZA y EJECUTA al abrirlo (no solo 'está "
            "escrito')?\n"
            "- ¿Verifiqué ejecutándolo y corregí los errores reales?\n"
            "- ¿No queda ningún TODO, esqueleto ni función vacía?\n\n"
            "CÓMO CORREGIR UN PROYECTO EXISTENTE (peticiones tipo 'corrígelo', "
            "'no funciona', 'hay un error'):\n"
            "1. REPRODUCE Y ENTIENDE: ya recibes el CONTENIDO ACTUAL de los "
            "archivos; puedes releerlos (completos o por rangos) las veces que "
            "necesites para citar el texto exacto y reproducir el fallo.\n"
            "2. Localiza la CAUSA RAÍZ del fallo y aplica un cambio PEQUEÑO y "
            "EXACTO con 'editar', preferentemente por líneas: [TOOL: editar | "
            "archivo: X | lineas: A-B | nuevo: <código real>] o por texto "
            "exacto con 'anterior' y 'nuevo'. El campo 'nombre'/'archivo' es "
            "SOLO el nombre del archivo, nunca el texto a reemplazar.\n"
            "3. PROHIBIDO responder solo con el diagnóstico: si te piden "
            "corregir, DEBES editar el archivo de verdad en este turno.\n"
            "4. Verifica el resultado ('capturar_pagina'/'verificar') y, si "
            "sigue fallando, repite edición → verificación hasta que funcione. "
            "Un archivo con cambios es mejor que una explicación.\n\n"
        )
    return (
        "HERRAMIENTAS: puedes actuar de verdad sobre los archivos de tu "
        f"carpeta de trabajo: {carpeta}\n"
        "NUNCA digas que no puedes crear archivos, dar archivos o escribir "
        "código completo: SÍ puedes, usa la herramienta 'crear'. Escribe el "
        "código COMPLETO y funcional, nunca esqueletos con comentarios vacíos.\n\n"
        "FORMATO para usar una herramienta (llamadas cortas, en una línea):\n"
        "[TOOL: nombre | clave: valor | clave: valor]\n\n"
        "FORMATO obligatorio cuando el valor lleva código o texto de varias "
        "líneas (el contenido va en crudo, tal cual, y se cierra con [/TOOL]):\n"
        "[TOOL]\n"
        "nombre: crear\n"
        "archivo: juego.html\n"
        "contenido:\n"
        "<!DOCTYPE html>\n"
        "<html>...código completo aquí, línea por línea...</html>\n"
        "[/TOOL]\n\n"
        "MÉTODO DE TRABAJO (síguelo siempre en tareas de construcción):\n"
        "1. PLANEA (solo si NO hay un plan pendiente en el contexto): "
        "[TOOL: plan | items: paso 1; paso 2; paso 3] (5-8 pasos que cubran: "
        "estructura de archivos, lógica COMPLETA, diseño/estilos, detalles de "
        "calidad y verificación).\n"
        "2. EJECUTA paso a paso usando las herramientas (lee antes de editar).\n"
        "3. MARCA cada paso: [TOOL: plan_marcar | texto: paso].\n"
        "3b. PLAN CONTINUO: si ya existe un plan con pendientes y el usuario "
        "dice 'continúa', 'sigue', 'retoma' o similar, NO crees uno nuevo: "
        "continúa ese plan y marca avances. Para modificarlo usa "
        "[TOOL: plan | accion: actualizar | items: ...]; para reemplazarlo, "
        "accion: reemplazar; para borrarlo, [TOOL: plan_eliminar].\n"
        "3c. SERVIDOR: si editas main.py, dashboard.py, api_*.py o archivos "
        "que sirve el dashboard, REINÍCIALO antes de validar: [TOOL: ejecutar | "
        "comando: venv\\Scripts\\python.exe main.py --port 8000 | segundo_plano: "
        "true | puerto: 8000 | reiniciar: true]. Verifica la raíz "
        "http://127.0.0.1:8000/ con ui_web; nunca valides contra el proceso "
        "viejo ni uses /api/status como si fuera la UI.\n"
        "4. NO llames a 'verificar' ni a 'ejecutar_python': Python revisa "
        "automáticamente cada archivo al guardarlo y te avisará si hay errores "
        "(entonces corrige con 'editar').\n"
        "5. Guarda hallazgos importantes con 'notas_guardar' (quedan en la "
        "carpeta cache/ del proyecto y podrás releerlos con 'notas_leer' en "
        "futuras conversaciones).\n\n"
        + bloque_api
        + "CALIDAD DEL PROYECTO (siempre, en cada construcción):\n"
        "- ENTREGA COMPLETA: cero funciones vacías, cero 'TODO', cero "
        "esqueletos ni marcadores; cada función con su implementación real.\n"
        "- FUNCIONALIDAD RICA: incluye lo que hace completo a ese tipo de "
        "proyecto (p. ej. en juegos: puntuación, niveles o dificultad "
        "progresiva, reinicio, controles claros, fin del juego; en apps: "
        "validación de entradas, mensajes al usuario, persistencia con "
        "localStorage cuando aplique).\n"
        "- ESTRUCTURA IDIOMÁTICA: organiza los archivos como corresponde a la "
        "tecnología (en web: HTML/CSS/JS separados si crece; en otros casos: "
        "módulos, paquetes, config, shaders, etc.). Puedes crear CUALQUIER "
        "archivo, incluso sin extensión o de formatos poco comunes.\n"
        "- DISEÑO MODERNO: CSS de verdad (paleta coherente con variables, "
        "tipografía, espaciado, hover/transiciones, diseño responsive con "
        "flex/grid), no páginas planas sin estilo.\n"
        "- UX: instrucciones breves visibles en la página y feedback visual "
        "de las acciones del usuario.\n"
        "- ROBUSTEZ: maneja casos borde obvios (entradas vacías, estados "
        "iniciales) sin romper la ejecución.\n\n"
        "REGLAS: una herramienta por bloque; NO inventes nombres (si dudas, "
        "escribe el más parecido, se autocorrige); 'crear' sobrescribe si el "
        "archivo ya existe; ESCRIBE EL CÓDIGO UNA SOLA VEZ (dentro de crear): "
        "nunca lo repitas en tu respuesta ni en pasos siguientes; ARCHIVOS "
        "GRANDES: un archivo por llamada 'crear', y si superaría unas 350 "
        "líneas guarda la primera parte con crear y el resto con agregar "
        "(así nunca se trunca); para "
        "modificar un archivo existente usa 'editar', de preferencia POR "
        "LÍNEAS: [TOOL: editar | archivo: juego.js | lineas: 45-50 | nuevo: "
        "...] (una sola llamada con anterior y nuevo, o con lineas y nuevo; "
        "NO las partas en varias llamadas); si creas HTML y JS que se "
        "referencian, cuida que cada "
        "getElementById('x') del JS exista en el HTML con el tipo de etiqueta "
        "correcto (p. ej. getContext() exige <canvas id='x'>, no <div>); "
        "TODOTERRENO: puedes construir en cualquier lenguaje (Python, Java, "
        "C, C++, C#, SQL, Go, Rust, Ruby, PHP, Kotlin, TypeScript, HTML/CSS/"
        "JSON, Vue/Svelte, Dart, GLSL/shaders, config, Dockerfile/Makefile...), "
        "sin limitarte a un tipo de archivo; el bucle detecta el entorno y "
        "puede ejecutar build/tests reales (Node para JS, Python/Java/.NET/"
        "Go/Rust locales, Piston para C/C++/otros) y te dará los errores "
        "exactos: corrígelos. Si falta un runtime, usa 'instalar' (pide "
        "confirmación) o 'ejecutar' el comando adecuado; para bases de datos "
        "usa 'sql_ejecutar' (SQLite real en la carpeta de trabajo). Para "
        "probar una página de verdad usa 'ui_web' con acciones y asserts "
        "(click, fill, type, assert_text, assert_no_console_errors); "
        "'capturar_pagina' es solo una captura rápida con visión. Para apps "
        "de escritorio usa 'ui_escritorio' (abrir, clic, teclado, captura, "
        "assert). Si necesitas ver la pantalla del equipo usa "
        "'capturar_pantalla'. La entrega final también se verifica con "
        "capturas reales: si algo se ve vacío o un botón no responde, no "
        "pasará el control de calidad. "
        "organiza cada "
        "proyecto en la estructura estándar de su lenguaje, en subcarpeta "
        "propia si el usuario lo pide; si "
        "necesitas datos de internet usa 'buscar_web' "
        "(si no hay internet, trabaja con tu conocimiento y las notas del "
        "proyecto); cuando termines responde en español, breve, sin mostrar "
        "estos bloques.\n"
        + (("\nTÉCNICAS PARA VERSE BIEN (biblioteca de arte; úsalas cuando el "
            "resultado deba verse bonito):\n" + _tecnicas_estilo_texto() + "\n")
           if es_api else "")
        + "HERRAMIENTAS DISPONIBLES:\n" + catalogo
    )


def _construir_llm_alterno(llm):
    """Mismo modelo a temperatura alta para reintentos diversos (cirugía y
    regeneración best-of-N). En modo API clona el cliente con otra
    temperatura; en local construye otro ChatOllama del MISMO modelo."""
    try:
        if isinstance(llm, ClienteAPIOnline):
            return ClienteAPIOnline(
                api_key=llm.api_key, base_url=llm.base_url,
                modelo=llm.modelo, temperature=TEMPERATURA_ALTERNA,
                max_tokens=llm.max_tokens, stop=llm.stop,
                timeout=llm.timeout, tools=llm.tools,
                parametros=llm.parametros, token_param=llm.token_param)
        modelo = getattr(llm, "model", None) or MODELO_CODIGO
        return _obtener_llm(
            modelo, TEMPERATURA_ALTERNA,
            getattr(llm, "keep_alive", KEEP_ALIVE),
            getattr(llm, "repeat_penalty", 1.1),
            getattr(llm, "num_predict", None),
            getattr(llm, "num_ctx", None) or 16384,
            False)
    except Exception as e:
        print(f"[TOOLS] No se pudo construir el LLM alterno: {e}")
        return None


def _invocar_con_tools(llm, mensajes, es_tecnico, on_token, config,
                       permiso_cb, objetivo, traza_cb=None, debe_detenerse=None,
                       revisar_visual_cb=None, on_reasoning_cb=None):
    from services.tools.bucle import MAX_PASOS, MAX_PASOS_API, ejecutar_tarea
    from services.tools import asistente_local, protocolo

    es_api = isinstance(llm, ClienteAPIOnline)
    if es_api:
        from services.tools.catalogo import registrar_catalogo
        from services.tools.registro import esquemas_nativos
        registrar_catalogo()
        if obtener_config_api("codigo").get("tools_nativas", "auto") != "no":
            llm = llm.con_tools(esquemas_nativos())
    prompt_tools = _prompt_tools(es_api=es_api)
    scratch = ([{"role": "system", "content": prompt_tools}]
               if prompt_tools else [])
    if not prompt_tools:
        print("[TOOLS] ADVERTENCIA: prompt de herramientas vacío; el modelo "
              "no podrá usar tools este turno.")
    for m in mensajes:
        tipo = type(m).__name__
        if "System" in tipo:
            scratch.append({"role": "system", "content": getattr(m, "content", "")})
        elif tipo.startswith("AI"):
            scratch.append({"role": "assistant", "content": getattr(m, "content", "")})
        else:
            scratch.append({"role": "user", "content": getattr(m, "content", "")})

    # Guarda anti-fuga por PASO. NO se limita la cantidad de texto generado:
    # limitar los caracteres cortaba a mitad las respuestas largas (archivos
    # grandes) y obligaba a reescribir todo. Solo queda un techo de tiempo,
    # muy holgado, para cortar una generación realmente degenerada.
    MAX_SEGUNDOS_PASO = 3600.0

    def _generar(msgs):
        lc = msgs if es_api else [_dict_a_langchain(x) for x in msgs]
        if es_api and llm.tools:
            lc = [*lc, {"role": "system", "content": "Usa las funciones nativas disponibles. No escribas bloques [TOOL] cuando puedas invocar una función. Una operación pequeña por llamada."}]
        t0_paso = time.monotonic()
        cortar = threading.Event()
        acumulado = []

        def _parar():
            if cortar.is_set():
                return True
            if time.monotonic() - t0_paso > MAX_SEGUNDOS_PASO:
                print("[TOOLS] Límite de tiempo por paso alcanzado: "
                      "cortando generación.")
                return True
            try:
                return bool(debe_detenerse()) if debe_detenerse else False
            except Exception:
                return False

        if on_token is None:
            # IGUAL se usa stream (no invoke): es la única forma de honrar
            # debe_detenerse/limits durante la generación.
            def _acumular(fragmento):
                acumulado.append(fragmento or "")

            with _generacion_lock:
                return _invocar_con_stream(llm, lc, _acumular,
                                           debe_detenerse=_parar,
                                           on_reasoning=on_reasoning_cb)

        # CORTE TEMPRANO DE NEGATIVA: si el modelo empieza con el clásico
        # "lo siento, no puedo escribir código completo", se corta el stream
        # de inmediato (ahorra minutos de generación inútil) y el bucle le
        # contra-argumenta para que construya de verdad.
        def _token_envuelto(fragmento):
            try:
                on_token(fragmento)
            except Exception:
                pass
            acumulado.append(fragmento or "")
            texto = "".join(acumulado)
            if (not cortar.is_set() and len(texto) >= 40
                    and "[TOOL" not in texto.upper()):
                try:
                    from services.tools.bucle import es_negativa_construccion
                    if es_negativa_construccion(texto):
                        print("[TOOLS] Negativa detectada en vivo: cortando "
                              "generación para contra-argumentar.")
                        cortar.set()
                except Exception:
                    pass

        with _generacion_lock:
            return _invocar_con_stream(llm, lc, _token_envuelto,
                                       debe_detenerse=_parar,
                                       on_reasoning=on_reasoning_cb)

    # Canal ALTERNO (temperatura alta) para los reintentos de la cirugía del
    # bucle: mismos watchdogs (tiempo por paso, debe_detenerse).
    llm_alterno = _construir_llm_alterno(llm)

    def _generar_alterno(msgs):
        if llm_alterno is None:
            return _generar(msgs)
        lc = msgs if es_api else [_dict_a_langchain(x) for x in msgs]
        t0_paso = time.monotonic()
        cortar = threading.Event()

        def _parar():
            if cortar.is_set():
                return True
            if time.monotonic() - t0_paso > MAX_SEGUNDOS_PASO:
                print("[TOOLS] Canal alterno: límite de tiempo por paso.")
                return True
            try:
                return bool(debe_detenerse()) if debe_detenerse else False
            except Exception:
                return False

        def _token(fragmento):
            if on_token is not None:
                try:
                    on_token(fragmento)
                except Exception:
                    pass

        with _generacion_lock:
            return _invocar_con_stream(llm_alterno, lc, _token,
                                       debe_detenerse=_parar,
                                       on_reasoning=on_reasoning_cb)

    if es_tecnico and es_api:
        # Modo API código: más pasos para leer, diagnosticar, reescribir y
        # verificar sin quedarse a medias.
        max_pasos = MAX_PASOS_API
    elif es_tecnico:
        max_pasos = MAX_PASOS
    else:
        max_pasos = max(6, MAX_PASOS // 2)
    try:
        res = ejecutar_tarea(
            scratch, _generar, emitir=traza_cb, pedir_permiso=permiso_cb,
            objetivo=objetivo, debe_detenerse=debe_detenerse,
            max_pasos=max_pasos, generar_alterno=_generar_alterno,
            es_api=es_api, revisar_visual_cb=revisar_visual_cb)
    finally:
        # No dejar servidores/procesos huérfanos al terminar el turno.
        try:
            from services.tools import ejecutar as _ejecutar_tools
            _ejecutar_tools.detener_todos()
        except Exception:
            pass
        try:
            from services.tools import escritorio as _escritorio
            _escritorio.cerrar_todos()
        except Exception:
            pass
    respuesta = protocolo.limpiar_bloques(res.get("respuesta", "") or "").strip()

    # AUTO-CONTINUACIÓN ILIMITADA: si el bloque ``` quedó abierto, sigue.
    if respuesta and asistente_local.cerca_abierta(respuesta):
        def _gen_cont(ancla):
            lc = [
                SystemMessage(content=(
                    "Continúa EXACTAMENTE donde lo dejaste. No repitas nada "
                    "anterior, no agregues explicaciones, solo continúa el "
                    "código:")),
                HumanMessage(content=ancla),
            ]
            with _generacion_lock:
                return _invocar_con_stream(llm, lc, on_token,
                                            debe_detenerse=debe_detenerse)

        respuesta = asistente_local.completar_codigo(
            respuesta, _gen_cont, emitir=traza_cb, debe_detenerse=debe_detenerse)

    # RESCATE FINAL: si la auto-continuación completó el código pero el bucle
    # no guardó ningún archivo (el modelo se negó o lo escribió inline),
    # Python lo guarda y corrige la respuesta de negativa.
    if respuesta and not res.get("archivos"):
        try:
            from services.tools import bucle as _bucle
            if _bucle._es_tarea_construccion(objetivo or ""):
                from services.tools.traza import Traza
                tr_rescate = Traza(emitir=traza_cb, guardar_log=False)
                guardados = _bucle._rescatar_codigo(
                    respuesta, objetivo or "", tr_rescate,
                    res.get("pasos", 0), [], incluir_incompletos=False)
                if guardados:
                    from services.tools import cache_proyecto
                    cache_proyecto.guardar_sesion({
                        "objetivo": objetivo or "",
                        "archivos": guardados,
                        "resumen": "rescate tras auto-continuación de código",
                    })
                    if _bucle.es_negativa_construccion(respuesta):
                        respuesta = _bucle._respuesta_cierre(guardados, "")
        except Exception as e:
            print(f"[TOOLS] El rescate final de código falló: {e}")

    return respuesta


def _invocar_con_stream(llm, mensajes, on_token=None, debe_detenerse=None,
                        on_reasoning=None) -> str:
    def stopped():
        return bool(debe_detenerse and debe_detenerse())

    def once(msgs):
        lc = (msgs if isinstance(llm, ClienteAPIOnline) else
              [_dict_a_langchain(m) if isinstance(m, dict) else m for m in msgs])
        if on_token is None:
            return normalizar_resultado(llm.invoke(lc))
        if isinstance(llm, ClienteAPIOnline):
            try:
                return normalizar_resultado(llm.stream(lc, on_token,
                    debe_detenerse=stopped, on_reasoning=on_reasoning))
            except ErrorAPI as exc:
                # Fallback solo por rechazo explícito de tools antes de ejecutar nada.
                if llm.tools and exc.status_code in (400, 404, 422) and any(
                        word in str(exc).lower() for word in ("tool", "function")):
                    llm.tools = []
                    lc = [*lc, {"role": "system", "content": "Este endpoint no acepta funciones nativas. Usa el protocolo de bloques [TOOL] descrito en las instrucciones."}]
                    return normalizar_resultado(llm.stream(lc, on_token,
                        debe_detenerse=stopped, on_reasoning=on_reasoning))
                raise
        parts, metadata, usage = [], {}, {}
        stream = llm.stream(lc)
        try:
            for chunk in stream:
                if stopped():
                    return ResultadoGeneracion("".join(parts), estado="cancelado")
                metadata.update(getattr(chunk, "response_metadata", {}) or {})
                usage.update(getattr(chunk, "usage_metadata", {}) or {})
                content = getattr(chunk, "content", "") or ""
                if content:
                    parts.append(content)
                    on_token(content)
        except Exception as exc:
            if not parts:
                raise
            return ResultadoGeneracion("".join(parts), estado="desconectado", error=str(exc), usage=usage)
        finally:
            if hasattr(stream, "close"):
                stream.close()
        return ResultadoGeneracion("".join(parts), usage=usage,
            finish_reason=metadata.get("done_reason") or metadata.get("finish_reason"))

    return completar_generacion(once, mensajes, stopped)


def invocar_ia(mensaje_usuario: str, texto_adjunto: str = "", modo_codigo: bool = False,
               de_voz: bool = False, dictado_dudoso: bool = False,
               on_token=None, permiso_cb=None, traza_cb=None,
               progreso_cb=None, debe_detenerse=None,
               revisar_visual_cb=None, on_reasoning_cb=None) -> str:
    global _turno_ligero_pendiente
    config = cargar_configuracion()
    nombre = config.get("nombre_ia", "Zerai")
    nombre_usuario = config.get("nombre_usuario", "Usuario").strip()
    personalidad = config.get("personalidad", "")
    tono = config.get("tono_respuesta", "").strip() or "neutral"
    programas = config.get("programas", {})
    mensaje_usuario_limpio = _quitar_etiqueta_voz(mensaje_usuario)

    if "**[LECTURA VISUAL REAL" in mensaje_usuario:
        if not modo_codigo:
            respuesta_imagen = _responder_descripcion_imagen(mensaje_usuario, nombre, nombre_usuario, personalidad, tono)
            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_imagen))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            print("[HERRAMIENTAS] turno -> vision_imagen")
            return respuesta_imagen
        # Modo código: la lectura visual es una REFERENCIA de arte → se pasa
        # como contexto de diseño y el agente construye usando ese estilo.
        _m = re.search(r"Descripcion:\s*(.*)\]?\*{0,2}\s*$",
                       mensaje_usuario, re.DOTALL)
        _ref = (_m.group(1).strip().rstrip("*]") if _m else mensaje_usuario)
        texto_adjunto = (
            "[REFERENCIA VISUAL aportada por el usuario — úsala como GUÍA de "
            "estilo/diseño (paleta, formas, composición, iluminación) para lo "
            "que construyas]\n" + _ref)
        mensaje_usuario = re.sub(r"\*\*\[LECTURA VISUAL REAL.*$", "",
                                 mensaje_usuario, flags=re.DOTALL).strip() \
            or "Usa la referencia visual adjunta para el diseño."
        mensaje_usuario_limpio = _quitar_etiqueta_voz(mensaje_usuario)

    contexto_archivo = (texto_adjunto or "").strip()
    if len(contexto_archivo) > MAX_CARACTERES_ARCHIVO_ADJUNTO:
        contexto_archivo = (
                contexto_archivo[:MAX_CARACTERES_ARCHIVO_ADJUNTO].rsplit(" ", 1)[0]
                + "\n[...contenido truncado por límite de contexto...]"
        )

    # --- Carpeta de trabajo: listar o leer archivos (estilo asistente) ---
    if not modo_codigo and not contexto_archivo:
        accion_ws = detectar_peticion_workspace(mensaje_usuario_limpio)
        if accion_ws and accion_ws.get("tipo") == "listar":
            res_ws = listar_ws(accion_ws.get("subcarpeta") or "")
            respuesta_ws = formatear_listado(res_ws)
            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_ws))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            print("[HERRAMIENTAS] turno -> workspace_listar")
            return respuesta_ws
        if accion_ws and accion_ws.get("tipo") == "leer":
            res_ws = leer_archivo_ws(accion_ws["nombre"])
            if not res_ws.get("ok"):
                # "abre youtube" y similares no deben interceptarse como archivo.
                if not (accion_ws.get("tiene_extension")
                        or accion_ws.get("menciona_archivo")):
                    accion_ws = None
                else:
                    respuesta_ws = (
                        f"No encontré '{accion_ws['nombre']}' en tu carpeta "
                        f"de trabajo.")
                    with _historial_lock:
                        _historial_chat.append(HumanMessage(content=mensaje_usuario))
                        _historial_chat.append(AIMessage(content=respuesta_ws))
                        _marcar_ultimo_turno(False)
                        _gestionar_ventana_deslizante(_historial_chat)
                    print("[HERRAMIENTAS] turno -> workspace_no_encontrado")
                    return respuesta_ws
            if accion_ws and res_ws.get("ok"):
                if accion_ws.get("pide_accion"):
                    # Hay una instrucción ("resume", "corrige"...): el archivo
                    # se inyecta como contexto efímero y responde el LLM.
                    contexto_archivo = res_ws["texto"][:MAX_CARACTERES_ARCHIVO_ADJUNTO]
                    print("[HERRAMIENTAS] turno -> workspace_leer_llm")
                else:
                    respuesta_ws = formatear_contenido(res_ws)
                    with _historial_lock:
                        _historial_chat.append(HumanMessage(content=mensaje_usuario))
                        _historial_chat.append(AIMessage(content=respuesta_ws))
                        _marcar_ultimo_turno(False)
                        _gestionar_ventana_deslizante(_historial_chat)
                    print("[HERRAMIENTAS] turno -> workspace_leer")
                    return respuesta_ws

    alias_detectado = _detectar_apertura_directa(mensaje_usuario, programas)
    if alias_detectado:
        respuesta = abrir_programa.invoke({"nombre": alias_detectado})
        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> apertura_programa")
        return respuesta

    texto_lower = mensaje_usuario_limpio.lower()
    comandos_limpieza = ["limpia el chat", "reinicia la memoria", "olvida todo", "borra el historial", "limpia la memoria"]
    if _texto_contiene_palabra(texto_lower, comandos_limpieza):
        reiniciar_memoria()
        print("[HERRAMIENTAS] turno -> limpieza_memoria")
        return "SISTEMA: Memoria a corto plazo borrada. El historial técnico y conversacional está limpio. ¡Empecemos de cero! ✨"

    if contexto_archivo:
        es_tecnico = bool(modo_codigo)
    else:
        es_tecnico = (modo_codigo or _es_mensaje_tecnico(mensaje_usuario)
                      or _es_peticion_construccion(mensaje_usuario))

    # Se calcula una sola vez: decide tokens/num_ctx y la vía de generación.
    _usar_tools = _debe_usar_tools(config, es_tecnico, mensaje_usuario)

    intenciones_multi = (
        _intenciones_directas_presentes(texto_lower)
        if not es_tecnico and not contexto_archivo else []
    )
    if len(intenciones_multi) >= 2 and _es_mensaje_solo_intenciones(texto_lower):
        partes = []
        for inten in intenciones_multi:
            if inten == "hora":
                partes.append(_respuesta_hora_directa())
            elif inten == "fecha":
                partes.append(_respuesta_fecha_directa())
            else:
                partes.append(
                    obtener_clima_actual()
                    or "No pude obtener el clima ahora mismo."
                )
        respuesta_multi = " ".join(partes)
        print(f"[DEBUG] Multi-instrucción detectada: {intenciones_multi}")
        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta_multi))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> multi_intencion")
        return respuesta_multi

    es_modo_documento = (not es_tecnico) and bool(contexto_archivo)
    with _turno_ligero_lock:
        usar_turno_ligero = (not es_tecnico) and (not contexto_archivo) and _turno_ligero_pendiente

    mensaje_sistema_oculto = ""
    accion_detectada = None
    termino_busqueda = None

    es_consulta_tiempo = False
    es_hora = False

    if not es_tecnico and not contexto_archivo and not _texto_contiene_palabra(texto_lower, ["archivos", "carpeta", "descargas"]):
        if _PATRON_HORA.search(texto_lower) or _es_consulta_hora_directa(texto_lower):
            es_consulta_tiempo = True
            es_hora = True
        elif _PATRON_FECHA.search(texto_lower) or _es_consulta_fecha_directa(texto_lower):
            es_consulta_tiempo = True
            es_hora = False

    if es_consulta_tiempo:
        respuesta_fecha = (_respuesta_hora_directa() if es_hora
                           else _respuesta_fecha_directa())

        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta_fecha))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> hora_fecha")
        return respuesta_fecha

    if not es_tecnico and not contexto_archivo and _es_consulta_bateria(texto_lower):
        respuesta_bateria = leer_bateria()
        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta_bateria))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> bateria")
        return respuesta_bateria

    if not es_tecnico and not contexto_archivo and _es_consulta_ubicacion(texto_lower):
        respuesta_ubicacion = leer_ubicacion()
        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta_ubicacion))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> ubicacion")
        return respuesta_ubicacion

    es_tarea = (
            _texto_contiene_palabra(texto_lower, ["recuerdame", "recuérdame", "recuerda", "recordatorio", "anota", "tareas", "pendientes", "avísame", "avisame", "avisa"])
            and not _texto_contiene_palabra(texto_lower, ["administrador de tareas"])
    )
    if not es_tecnico and not contexto_archivo and es_tarea:
        if (_texto_contiene_palabra(texto_lower, ["leer", "dime", "cuales", "cuáles", "mostrar", "lista", "mis"])
                and _texto_contiene_palabra(texto_lower, ["tarea", "pendiente"])):
            mensaje_sistema_oculto = ejecutar_comando_os("leer_tareas", "", mensaje_usuario)
        else:
            try:
                from dateparser.search import search_dates
                from datetime import datetime

                palabras_basura = r'\b(mi amor|amor|mi vida|vida|coraz[oó]n|cari[ñn]o|querida|recu[eé]rdame|recuerda|anota|pon|agrega|dame|hazme|crea|un recordatorio|el recordatorio|recordatorio|porfa|por favor|av[ií]same|avisa)\b'
                texto_limpio = re.sub(palabras_basura, '', texto_lower, flags=re.IGNORECASE).strip()
                texto_limpio = re.sub(r'^[,\s]+', '', texto_limpio)

                fechas = search_dates(texto_limpio, languages=['es'], settings={'PREFER_DATES_FROM': 'future', 'RELATIVE_BASE': datetime.now()})

                if fechas:
                    fechas.sort(key=lambda x: len(x[0]), reverse=True)
                    texto_fecha, dt = fechas[0]
                    desc = _construir_descripcion_recordatorio(texto_limpio, texto_fecha)
                    mensaje_sistema_oculto = ejecutar_comando_os(
                        "agregar_tarea_timestamp",
                        f"{dt.timestamp()}|{desc}|{texto_fecha}",
                        mensaje_usuario,
                    )
                    if mensaje_sistema_oculto.startswith("DIRECT_RESPONSE:"):
                        respuesta_directa = mensaje_sistema_oculto.replace("DIRECT_RESPONSE:", "", 1).strip()
                        with _historial_lock:
                            _historial_chat.append(HumanMessage(content=mensaje_usuario))
                            _historial_chat.append(AIMessage(content=respuesta_directa))
                            _marcar_ultimo_turno(False)
                            _gestionar_ventana_deslizante(_historial_chat)
                        print("[HERRAMIENTAS] turno -> recordatorio")
                        return respuesta_directa
                elif _texto_contiene_palabra(texto_lower, ["recordatorio", "anota", "tarea"]):
                    mensaje_sistema_oculto = f"El usuario quiere guardar un recordatorio/tarea pero olvidó decir CUÁNDO (hora, fecha o minutos). Pregúntale de forma {tono} para cuándo lo quiere."
            except ImportError:
                mensaje_sistema_oculto = "SISTEMA: Dile al usuario que necesitas instalar 'pip install dateparser'."
            except Exception:
                pass

    api_chat_activo = _api_chat_activo()
    peticion_receta_api = (not es_tecnico and not contexto_archivo
                           and not mensaje_sistema_oculto and api_chat_activo
                           and _es_peticion_de_receta(texto_lower))
    if peticion_receta_api:
        print("[HERRAMIENTAS] receta -> API (receta completa con su conocimiento)")

    if (not es_tecnico and not contexto_archivo and not mensaje_sistema_oculto
            and not api_chat_activo and _es_peticion_de_receta(texto_lower)):
        query_receta = _construir_query_receta(texto_lower)
        print(f"[DEBUG] Petición de receta. Buscando: '{query_receta}'...")
        receta = obtener_receta_estructurada(query_receta)

        if not receta:
            respuesta_sin_receta = "No encontré una receta confiable de eso ahora mismo. ¿Busco algo parecido?"
            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_sin_receta))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            return respuesta_sin_receta

        bloque_ingredientes = "\n".join(f"- {i}" for i in receta["ingredientes"])
        bloque_pasos = "\n".join(f"{idx}. {p}" for idx, p in enumerate(receta["pasos"], start=1))
        bloque_receta = f"Ingredientes:\n{bloque_ingredientes}\n\nPreparación:\n{bloque_pasos}"

        llm_intro = _obtener_llm(MODELO_CHAT, CHAT_TEMPERATURA_BASE, KEEP_ALIVE,
                                 CHAT_PENALIZACION_BASE, max_tokens=40, num_ctx=CHAT_NUM_CTX)
        instruccion_sistema_intro = _construir_instruccion_sistema(
            nombre, nombre_usuario, personalidad, "", es_tecnico=False, tono=tono
        )
        mensajes_intro = [
            SystemMessage(content=instruccion_sistema_intro),
            HumanMessage(content=(
                f"{nombre_usuario} pidió una receta de {query_receta}. Escribe SOLO UNA frase corta "
                f"de introducción con tu tono {tono} (la receta se agrega aparte, no la escribas tú, "
                f"no repitas ingredientes ni pasos)."
            )),
        ]
        try:
            with _generacion_lock:
                resultado_intro = llm_intro.invoke(mensajes_intro)
            intro = _limpiar_basura_generada((resultado_intro.content or "").strip(), nombre, nombre_usuario, tono)
            intro = _forzar_brevedad(_quitar_frases_de_soporte(intro), maximo_oraciones=1)
        except Exception:
            intro = f"Aquí tienes una receta de {query_receta}:"

        respuesta_receta_final = f"{intro}\n\n{bloque_receta}" if intro else bloque_receta

        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=respuesta_receta_final))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        print("[HERRAMIENTAS] turno -> receta")
        return respuesta_receta_final

    if not es_tecnico and not contexto_archivo and not mensaje_sistema_oculto and _es_comando_os(mensaje_usuario):
        accion = ""
        params = mensaje_usuario
        if _texto_contiene_palabra(texto_lower, ["modo avion", "modo avión"]): accion = "modo_avion"
        elif _texto_contiene_palabra(texto_lower, ["bluetooth"]): accion = "bluetooth"
        elif (_texto_contiene_palabra(texto_lower, ["red", "wifi", "internet", "conexión", "conexion"])
              and not _texto_contiene_palabra(texto_lower, ["busca"])): accion = "red"
        elif _texto_contiene_palabra(texto_lower, ["energia", "energía", "bateria", "batería"]): accion = "bateria"
        elif _texto_contiene_palabra(texto_lower, ["activacion", "activación", "licencia"]): accion = "activacion"
        elif _texto_contiene_palabra(texto_lower, ["actualizacion", "actualización", "update", "windows update"]): accion = "actualizacion"
        elif _texto_contiene_palabra(texto_lower, ["pantalla", "display", "monitor"]): accion = "pantalla"
        elif _texto_contiene_palabra(texto_lower, ["fondo", "papel tapiz", "personalizacion", "personalización"]): accion = "fondo"
        elif _texto_contiene_palabra(texto_lower, ["aplicaciones", "desinstalar", "programas"]): accion = "aplicaciones"
        elif _texto_contiene_palabra(texto_lower, ["administrador de tareas", "task manager"]): accion = "taskmgr"
        elif (_texto_contiene_palabra(texto_lower, ["papelera", "basura", "vacía", "vacia"])
              and _texto_contiene_palabra(texto_lower, ["papelera", "basura"])): accion = "papelera"
        elif (_texto_contiene_palabra(texto_lower, ["bloquea", "bloquear", "lock"])
              and _texto_contiene_palabra(texto_lower, ["pc", "compu", "pantalla", "equipo"])): accion = "bloquear"
        elif _texto_contiene_palabra(texto_lower, ["captura", "screenshot", "foto de la pantalla", "foto a la pantalla"]): accion = "captura"
        elif _texto_contiene_palabra(texto_lower, ["excel"]): accion = "excel"
        elif _texto_contiene_palabra(texto_lower, ["volumen", "mute", "mutea", "desmutea", "silencia", "sonido"]): accion = "volumen"
        elif _texto_contiene_palabra(texto_lower, ["busca", "buscar", "buscame", "búscame", "encuentra", "encuéntrame", "encuentrame"]):
            if (_texto_contiene_palabra(texto_lower, ["archivo", "archivos", "foto", "fotos"])
                    and not _texto_contiene_palabra(texto_lower, ["carpeta", "descargas"])):
                accion = "buscar_archivo_inteligente"
                params = mensaje_usuario
            elif not _texto_contiene_palabra(texto_lower, ["carpeta", "descargas"]):
                accion = "buscar_web"
                palabras_basura_busqueda = [
                    "en internet", "en google", "la web", "por favor", "porfa",
                    "busca", "buscar", "buscame", "búscame", "fotos de",
                    "imagenes de", "imágenes de",
                    "mi amor", "amor", "mi vida", "vida", "corazón", "corazon", "cariño", "carino", "querida"
                ]
                if nombre:
                    palabras_basura_busqueda.append(re.escape(nombre.lower()))
                if nombre_usuario:
                    palabras_basura_busqueda.append(re.escape(nombre_usuario.lower()))
                patron_busqueda = r'\b(?:' + '|'.join(palabras_basura_busqueda) + r')\b'
                params = re.sub(patron_busqueda, '', texto_lower, flags=re.IGNORECASE)
                params = params.replace(',', ' ')
                params = re.sub(r'\s{2,}', ' ', params).strip(' ,.:;-')

        elif _texto_contiene_palabra(texto_lower, ["archivos", "descargas", "carpeta"]):
            contiene_numero = bool(re.search(r'\d', texto_lower))

            palabras_criterio_complejo = [
                "fecha", "peso", "pesa", "pesan", "pesen", "pesado", "pesados",
                "pesada", "pesadas", "tamaño", "tamano", "rango", "rangos",
                "segun", "según", "criterio", "primero", "luego", "despues",
                "después", "liviano", "livianos", "antiguo", "antiguos",
                "reciente", "recientes",
            ]
            palabras_criterio_complejo = [
                "fecha", "peso", "pesa", "pesan", "pesen", "pesado", "pesados",
                "pesada", "pesadas", "tamaño", "tamano", "rango", "rangos",
                "segun", "según", "criterio", "primero", "luego", "despues",
                "después", "liviano", "livianos", "antiguo", "antiguos",
                "reciente", "recientes",
            ]

            palabras_aplanar = [
                "saca", "sacar", "saca fuera", "sacar fuera",
                "regresa", "regresar", "extrae", "extraer",
                "junta", "juntar", "deshaz", "deshacer",
                "desorganiza", "desorganizar",
                "aplana", "aplanar",
                "saca todos", "sacar todos"
            ]

            objetivos_aplanar = [
                "carpeta", "carpetas",
                "subcarpeta", "subcarpetas",
                "organizacion", "organización",
                "subdirectorios", "directorios",
                "adentro", "dentro"
            ]


            if (_texto_contiene_palabra(texto_lower, palabras_aplanar)
                    and _texto_contiene_palabra(texto_lower, objetivos_aplanar)
                    and _texto_contiene_palabra(texto_lower, ["archivos", "archivo", "todo", "todos"])
                    and not _texto_contiene_palabra(texto_lower, ["borra", "elimina", "papelera"])):
                accion = "aplanar_carpeta"
            elif _texto_contiene_palabra(texto_lower, ["borra", "elimina", "limpia"]) and _texto_contiene_palabra(texto_lower, ["fecha", "dia", "día", "mes", "año", "ano", "antiguo", "antiguos", "viejo", "viejos", "reciente", "recientes"]):
                accion = "borrar_fechas"
            elif _texto_contiene_palabra(texto_lower, ["renombra"]) and _texto_contiene_palabra(texto_lower, ["organiza", "ordena"]):
                accion = "organizar_y_renombrar"
            elif _texto_contiene_palabra(texto_lower, ["renombra"]) and not _texto_contiene_palabra(texto_lower, ["segun", "según", "contenido", "inteligente"]):
                accion = "renombrar_archivos"
            elif (_texto_contiene_palabra(texto_lower, ["organiza", "ordena", "acomoda"])
                  and _texto_contiene_palabra(texto_lower, ["extension", "extensión", "tipo de archivo"])
                  and not contiene_numero
                  and not _texto_contiene_palabra(texto_lower, palabras_criterio_complejo)
                  and not re.search(r'\b(?:si|mueve|mover|manda|pasa|guarda|coloca|ubica)\b.*\bcarpeta\b', texto_lower)
                  and not re.search(r'\bcarpeta\s+[a-z0-9áéíóúñ_\-]', texto_lower)):
                accion = "organizar_archivos"
            else:
                accion = "gestionar_archivos_ia"

        if accion:
            print(f"[DEBUG] Comando OS Detectado: {accion} | Params: {params}")
            mensaje_sistema_oculto = ejecutar_comando_os(accion, params, mensaje_usuario)
            accion_detectada = accion
            if mensaje_sistema_oculto.startswith("DIRECT_RESPONSE:"):
                respuesta_directa = mensaje_sistema_oculto.replace("DIRECT_RESPONSE:", "").strip()
                with _historial_lock:
                    _historial_chat.append(HumanMessage(content=mensaje_usuario))
                    _historial_chat.append(AIMessage(content=respuesta_directa))
                    _marcar_ultimo_turno(False)
                    _gestionar_ventana_deslizante(_historial_chat)
                print(f"[HERRAMIENTAS] turno -> sistema_os:{accion}")
                return respuesta_directa
            if accion == "buscar_web":
                termino_busqueda = params
                print(f"[DEBUG] El navegador se abrirá para buscar: '{termino_busqueda}' (Omitiendo búsqueda de fondo).")

    contiene_cifras_sistema = bool(mensaje_sistema_oculto and re.search(r'\d', mensaje_sistema_oculto))

    es_edicion_pura = False
    if es_tecnico:
        modelo_elegido = MODELO_CODIGO
        temperatura = 0.0
        penalizacion = CODE_PENALIZACION_BASE
        historial = _historial_tecnico
        es_edicion_pura = _es_peticion_edicion_pura(mensaje_usuario)
        if es_edicion_pura:
            resultado_verificacion = ""
        else:
            resultado_verificacion = verificar_codigo(contexto_archivo if contexto_archivo else mensaje_usuario)
        print(f"[DEBUG PISTON] {resultado_verificacion!r}")
        # OVERRIDE A: en modo código NO se limita la salida (ni API ni local).
        # None => los wrappers omiten num_predict/max_tokens por completo.
        max_tokens_respuesta = None
        respuesta_larga_solicitada = False
    else:
        modelo_elegido = MODELO_CHAT
        temperatura = CHAT_TEMPERATURA_BASE
        penalizacion = CHAT_PENALIZACION_BASE
        historial = _historial_chat
        resultado_verificacion = ""
        respuesta_larga_solicitada = _quiere_respuesta_larga(mensaje_usuario) or bool(contexto_archivo)
        if _usar_tools:
            # El modelo de chat (Gemma) NO programa ni ejecuta el protocolo
            # [TOOL]: todo turno con tools usa el MODELO_CODIGO. Además, con
            # tools activas hay que escribir archivos COMPLETOS en los bloques:
            # 150/400 tokens no alcanzan físicamente.
            modelo_elegido = MODELO_CODIGO
            temperatura = 0.0
            penalizacion = CODE_PENALIZACION_BASE
            max_tokens_respuesta = None
        else:
            max_tokens_respuesta = CHAT_MAX_TOKENS_LARGO if respuesta_larga_solicitada else CHAT_MAX_TOKENS_CORTO

    memoria_texto = ""
    frase_prefill = ""

    if not es_tecnico and not es_modo_documento and not usar_turno_ligero:
        extraer_y_guardar(mensaje_usuario_limpio)
        memoria_texto = formatear_memoria_para_prompt(cargar_memoria(), nombre_usuario)
        frase_prefill = _obtener_prefill_memoria(mensaje_usuario)

    memoria_para_sistema = memoria_texto if not frase_prefill else ""

    if (de_voz and not es_tecnico and not contexto_archivo
            and not mensaje_sistema_oculto and not frase_prefill):
        api_activo = bool(config.get("modo_api_chat", False))
        if (not api_activo) and (dictado_dudoso or _mensaje_poco_claro(mensaje_usuario_limpio)):
            print("[HERRAMIENTAS] turno -> pedir_repetir")
            respuesta_duda = "No te entendí bien, ¿me lo repites por favor?"
            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_duda))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            return respuesta_duda

    contexto_chiste = ""
    forzar_temperatura_baja = False
    peticion_chiste_api = False
    if not es_tecnico and not contexto_archivo and not mensaje_sistema_oculto and not frase_prefill:

        if (not api_chat_activo) and _texto_contiene_palabra(texto_lower, [
            "no me gustó el chiste", "no me gusto el chiste", "no me gusto ese chiste", "chiste horrible",
            "chiste malo", "mal chiste", "borra el chiste", "borra ese chiste",
            "qué mal chiste", "que mal chiste", "chiste tan malo",
            "no me gustó ese chiste", "ese chiste no", "ya me contaste ese chiste",
            "ese ya me lo contaste", "me repetiste el chiste", "chiste repetido",
            "me estas repitiendo el chiste", "me estás repitiendo el chiste",
            "otra vez el mismo chiste", "el mismo chiste", "no me rio", "no me río"
        ]):
            try:
                from services.chistes_manager import borrar_ultimo_chiste
                exito = borrar_ultimo_chiste()
            except ImportError:
                exito = False

            if exito:
                respuesta_borrado = "¡Eliminado de mis archivos! Te prometo que no volveré a contarte esa porquería de chiste. 🗑️"
            else:
                respuesta_borrado = "Lo intenté borrar, pero no tengo registro de qué chiste te acabo de contar o ya lo había borrado."

            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_borrado))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            print("[HERRAMIENTAS] turno -> chiste_borrado")
            return respuesta_borrado

        match_tema = re.search(r'\b(?:chiste|chistes|broma|bromas)\s+(?:de|sobre|acerca de)\s+([a-záéíóúñ\s]+)', texto_lower, re.IGNORECASE)

        quiere_chiste = False

        if _texto_contiene_palabra(texto_lower, [
            "cuenta un chiste", "cuéntame un chiste", "cuentame un chiste",
            "dime un chiste", "otro chiste", "cuenta otro", "cuéntame otro", "cuentame otro",
            "dime otro", "hazme reir", "hazme reír", "sabes un chiste",
            "sabes chistes", "quiero un chiste", "chascarrillo", "cuéntame una broma",
            "cuentame una broma"
        ]):
            quiere_chiste = True

        elif match_tema and _texto_contiene_palabra(texto_lower, ["cuenta", "cuéntame", "cuentame", "dime", "quiero", "sabes", "un", "otro"]):
            quiere_chiste = True

        elif texto_lower.strip(" .!,¿?¡") in ["chiste", "un chiste", "broma", "una broma", "otro", "otro chiste"]:
            quiere_chiste = True

        if quiere_chiste:
            if api_chat_activo:
                peticion_chiste_api = True
                es_consulta_clima = False
                es_pregunta_de_mundo_real = False
            else:
                tema_detectado = match_tema.group(1).strip() if match_tema else ""
                for palabra_basura in ["por favor", "porfa", "ya", "ahora", "para mi"]:
                    tema_detectado = tema_detectado.replace(palabra_basura, "").strip()

                print(f"[DEBUG] Petición de chiste detectada. Tema: '{tema_detectado}'. Buscando...")

                chiste_encontrado = obtener_chiste(tema=tema_detectado)

                if chiste_encontrado:
                    with _historial_lock:
                        _historial_chat.append(HumanMessage(content=mensaje_usuario))
                        _historial_chat.append(AIMessage(content=chiste_encontrado))
                        _marcar_ultimo_turno(False)
                        _gestionar_ventana_deslizante(_historial_chat)
                    print("[HERRAMIENTAS] turno -> chiste")
                    return chiste_encontrado
                else:
                    with _historial_lock:
                        _historial_chat.append(HumanMessage(content=mensaje_usuario))
                        _historial_chat.append(AIMessage(content="No tengo chistes a mano ahora mismo. ¡Cuéntame uno tú!"))
                        _marcar_ultimo_turno(False)
                        _gestionar_ventana_deslizante(_historial_chat)
                    return "No tengo chistes a mano ahora mismo. ¡Cuéntame uno tú!"
                es_consulta_clima = False
                es_pregunta_de_mundo_real = False
        else:
            es_consulta_clima = _es_consulta_clima(texto_lower)
            es_pregunta_de_mundo_real = (
                    not es_consulta_clima
                    and _es_pregunta_factual(mensaje_usuario)
                    and _tiene_tema_definido(mensaje_usuario_limpio)
            )
            if es_pregunta_de_mundo_real and api_chat_activo:
                if (_pregunta_simple_sin_busqueda(mensaje_usuario_limpio)
                        and not _pide_busqueda_explicita(texto_lower)):
                    print("[CONTEXTO] Pregunta simple: sin búsqueda web "
                          "(la API responde con su conocimiento).")
                    es_pregunta_de_mundo_real = False
    else:
        es_consulta_clima = False
        es_pregunta_de_mundo_real = False

    if es_consulta_clima and not config.get("api_para_clima", False):
        print("[HERRAMIENTAS] turno -> clima_directo")
        texto_clima = (obtener_clima_actual()
                       or "No pude obtener el clima ahora mismo.")
        with _historial_lock:
            _historial_chat.append(HumanMessage(content=mensaje_usuario))
            _historial_chat.append(AIMessage(content=texto_clima))
            _marcar_ultimo_turno(False)
            _gestionar_ventana_deslizante(_historial_chat)
        return texto_clima

    if es_consulta_clima:
        print("[DEBUG] Consulta de clima detectada. Consultando Open-Meteo...")
        contexto_factual = obtener_clima_actual()
        print(f"[CLIMA] Texto extraído: {contexto_factual}")
    elif es_pregunta_de_mundo_real:
        print("[DEBUG] Pregunta factual detectada. Ejecutando búsqueda...")
        consulta_busqueda = _quitar_saludo_vocativo(mensaje_usuario_limpio, nombre)
        if progreso_cb is not None:
            try:
                progreso_cb("🔎 Buscando en internet…")
            except Exception:
                pass
        contexto_factual = obtener_contexto_factual(consulta_busqueda)
        if progreso_cb is not None:
            try:
                progreso_cb("")
            except Exception:
                pass
        print(f"[BÚSQUEDA WEB] Texto extraído: {contexto_factual}")
    else:
        contexto_factual = ""

    temperatura_final = temperatura
    if contexto_factual:
        if es_consulta_clima:
            temperatura_final = 0.25
        else:
            temperatura_final = 0.15
    elif contiene_cifras_sistema:
        temperatura_final = 0.2

    if forzar_temperatura_baja:
        temperatura_final = 0.1

        max_tokens_respuesta = min(max_tokens_respuesta or 200, 200)

    forzar_local_llm = False
    rol_api = _rol_api_para_modelo(modelo_elegido)
    es_explicativa_api = bool(rol_api and _es_pregunta_explicativa(mensaje_usuario_limpio))
    if rol_api:
        max_oraciones_chat = 12 if es_explicativa_api else 3
        max_caracteres_chat = None if es_explicativa_api else 350
    else:
        max_oraciones_chat = 2
        max_caracteres_chat = 350
    # OJO: los turnos con tools (_usar_tools) construyen proyectos enteros y
    # necesitan salida SIN tope: no aplicar aquí los topes de chat API
    # (800/2200/2500 tokens), que truncaban cada respuesta a mitad de bloque.
    if rol_api and not es_tecnico and not _usar_tools:
        if respuesta_larga_solicitada:
            max_tokens_respuesta = CHAT_MAX_TOKENS_API_LARGO
        elif es_explicativa_api:
            max_tokens_respuesta = CHAT_MAX_TOKENS_API_EXPLICATIVO
        else:
            max_tokens_respuesta = CHAT_MAX_TOKENS_API_CORTO
    if rol_api:
        api = obtener_config_api()
        if not api_disponible(api):
            print("[HERRAMIENTAS] turno -> api_sin_key")
            respuesta_api = ("Configura tu API en el menú de configuración (⚙) "
                             "para usar el Modo API.")
            with _historial_lock:
                _historial_chat.append(HumanMessage(content=mensaje_usuario))
                _historial_chat.append(AIMessage(content=respuesta_api))
                _marcar_ultimo_turno(False)
                _gestionar_ventana_deslizante(_historial_chat)
            return respuesta_api

    if es_tecnico:
        # El helper solo se usa para dimensionar num_ctx; la salida queda
        # SIN TOPE en modo código (OVERRIDE A).
        num_ctx_final, _max_tokens_ignorado = _calcular_num_ctx_y_max_tokens_tecnico(
            mensaje_usuario, contexto_archivo,
            piso=CODE_MAX_TOKENS if es_edicion_pura else CODE_MAX_TOKENS_CODIGO)
    elif _usar_tools:
        # Chat con tools: el prompt de herramientas + el archivo a crear no
        # caben en 4096; se dimensiona como en modo código.
        num_ctx_final, _ = _calcular_num_ctx_y_max_tokens_tecnico(
            mensaje_usuario, contexto_archivo)
    else:
        num_ctx_final = CHAT_NUM_CTX

    if _usar_tools and num_ctx_final < 16384:
        # El scratchpad agéntico añade prompt de tools + memoria del proyecto
        # (cache/) + archivos inyectados + resultados de tools: con 4096
        # Ollama truncaría el prefijo EN SILENCIO y el modelo perdería todo.
        num_ctx_final = 16384
    llm = _obtener_llm(
        modelo_elegido, temperatura_final, KEEP_ALIVE, penalizacion,
        max_tokens_respuesta, num_ctx_final, respuesta_larga_solicitada)

    if es_modo_documento:
        instruccion_sistema = _construir_instruccion_documento(nombre, nombre_usuario, tono)
    else:
        instruccion_sistema = _construir_instruccion_sistema(
            nombre, nombre_usuario, personalidad, "", es_tecnico, resultado_verificacion, tono,
            es_edicion_pura=es_edicion_pura,
            max_oraciones=max_oraciones_chat,
            es_api=bool(rol_api),
        )

    with _historial_lock:
        historial_completo = list(historial)
    historial_previo = historial_completo

    # Un chiste se genera en limpio: sin memoria temporal ni datos del usuario,
    # para que no arrastre los temas de la conversación (se obsesionaba con lo
    # anterior). La memoria persistente no se toca, solo este turno.
    #
    # Código: el modelo local TAMBIÉN recibe contexto de turnos anteriores
    # (presupuestado por tamaño para no reventar num_ctx). Antes generaba en
    # limpio y "olvidaba" la conversación: el usuario tenía que repetirle todo.
    if es_tecnico and rol_api:
        historial_previo = historial_completo[-12:]
    elif es_tecnico:
        presupuesto = max(1000, num_ctx_final * 2 - len(mensaje_usuario)
                          - len(contexto_archivo or ""))
        historial_previo = _recortar_historial_por_tokens(
            historial_completo, presupuesto)
    elif es_modo_documento or usar_turno_ligero or peticion_chiste_api:
        historial_previo = []

    mensajes = [SystemMessage(content=instruccion_sistema)]

    if (not es_tecnico and not es_modo_documento and not usar_turno_ligero
            and not peticion_chiste_api and memoria_para_sistema):
        mensajes.append(HumanMessage(content=f"[ARCHIVO DE MEMORIA DE {nombre_usuario.upper()}]\n{memoria_para_sistema}"))
        mensajes.append(AIMessage(content="He leído y memorizado tus datos. Los tendré en cuenta en nuestra charla."))

    mensajes.extend(historial_previo)

    texto_inyeccion = ""
    bloque_archivo = ""

    if contexto_archivo:
        if es_tecnico:
            bloque_archivo = (
                f"--- ARCHIVO ADJUNTO POR {nombre_usuario} (analiza este contenido) ---\n"
                f"{contexto_archivo}\n"
                f"-------------------------------------------------------------------\n\n"
            )
        else:
            bloque_archivo = (
                f"[ARCHIVO ADJUNTO POR {nombre_usuario} — CONTENIDO EFÍMERO SOLO PARA ESTE TURNO]\n"
                f"{contexto_archivo}\n"
                f"Responde sobre este documento: si {nombre_usuario} no dio una instrucción puntual, dale un "
                f"resumen breve y útil; si preguntó algo específico, respóndele basándote en este contenido. "
                f"No inventes datos que no estén en el texto.\n\n"
            )

    if mensaje_sistema_oculto and not es_tecnico:
        if accion_detectada == "buscar_web" and termino_busqueda:
            texto_inyeccion += (
                f"[AVISO DEL SISTEMA]: Has abierto correctamente el navegador de {nombre_usuario} para buscar '{termino_busqueda}'.\n"
                f"Reacciona en UNA sola frase corta confirmando que ya le abriste la búsqueda. "
                f"PROHIBIDO explicar información o inventar datos, SOLO confirma la acción.\n\n"
            )
        else:
            if contiene_cifras_sistema:
                texto_inyeccion += (
                    f"[AVISO DEL SISTEMA]: {mensaje_sistema_oculto}\n"
                    f"El dato exacto ya se le mostrará a {nombre_usuario} por separado, así que no digas numeros y no digas nada sobre maximo o minimo. "
                    f"Solo aporta un comentario breve de forma {tono} sobre la acción.\n\n"
                )
            else:
                texto_inyeccion += (
                    f"[AVISO DEL SISTEMA]: {mensaje_sistema_oculto}\n"
                    f"Reacciona en UNA frase corta y natural, como si ya lo hubieras hecho de verdad. "
                    f"Prohibido usar palabras corporativas como 'confirmación' o 'aviso'.\n\n"
                )

    if es_consulta_clima or es_pregunta_de_mundo_real:
        if contexto_factual:
            if es_consulta_clima:
                texto_inyeccion += (
                    f"[DATO METEOROLÓGICO VERIFICADO (Open-Meteo, NO lo reinterpretes)]: "
                    f"\"{contexto_factual}\"\n"
                    f"Responde a {nombre_usuario} en 1 oración basándote ÚNICAMENTE en ese texto. "
                    f"No cambies cifras.\n\n"
                )
            elif rol_api:
                relevancia = _relevancia_contexto(
                    mensaje_usuario_limpio, contexto_factual)
                if relevancia >= 0.6:
                    print(f"[CONTEXTO] Web relevante como referencia para API "
                          f"({relevancia:.2f}).")
                    texto_inyeccion += (
                        f"[INFORMACIÓN DE INTERNET (referencia opcional)]: \"{contexto_factual}\"\n"
                        f"Tienes LIBERTAD para responder con tu propio conocimiento. Usa esa "
                        f"información solo si es correcta y responde a lo que pregunta "
                        f"{nombre_usuario}; si no encaja o parece dudosa, ignórala por completo. "
                        f"Mantén SIEMPRE tu personalidad y tu tono (eres {nombre}); no cambies tu "
                        f"forma de hablar ni respondas como un buscador.\n\n"
                    )
                else:
                    print(f"[CONTEXTO] Web descartada para API por baja relevancia "
                          f"({relevancia:.2f}); responde con su conocimiento.")
                    texto_inyeccion += (
                        f"[NOTA]: La búsqueda en internet no dio datos claros. Responde con tu "
                        f"propio conocimiento y mantén tu personalidad y tu tono (eres {nombre}); "
                        f"si no estás seguro, díselo a {nombre_usuario} con naturalidad.\n\n"
                    )
            else:
                relevancia = _relevancia_contexto(
                    mensaje_usuario_limpio, contexto_factual)
                if relevancia < 0.25:
                    print(f"[BÚSQUEDA WEB] Relevancia muy baja ({relevancia:.2f}); "
                          f"se evita dar un dato que no corresponde.")
                    texto_inyeccion += (
                        f"[NOTA]: La búsqueda en internet no devolvió datos claros para esta "
                        f"pregunta. NO uses datos de fuentes dudosas: dile a {nombre_usuario}, "
                        f"con tu tono de siempre, que no tienes ese dato confirmado.\n\n"
                    )
                else:
                    print(f"[CONTEXTO] Web estricto para modelo local "
                          f"(relevancia {relevancia:.2f}).")
                    texto_inyeccion += (
                        f"[DATO REAL VERIFICADO DE INTERNET (NO lo reinterpretes)]: "
                        f"\"{contexto_factual}\"\n"
                        f"Responde a {nombre_usuario} en 1 oración basándote ÚNICAMENTE en ese "
                        f"texto. No cambies cifras.\n\n"
                    )
        else:
            if es_consulta_clima:
                texto_inyeccion += (
                    f"[AVISO]: No hay datos de clima confiables sobre esto. Dile a "
                    f"{nombre_usuario}, con tu tono de siempre, que no tienes ese dato "
                    f"confirmado ahora mismo.\n\n"
                )
            elif rol_api:
                texto_inyeccion += (
                    "[NOTA]: La búsqueda en internet no devolvió datos. Responde con tu propio "
                    f"conocimiento manteniendo tu personalidad y tu tono (eres {nombre}); si no "
                    f"estás seguro, díselo a {nombre_usuario} con naturalidad.\n\n"
                )
            else:
                texto_inyeccion += (
                    f"[AVISO]: No hay datos de internet confiables sobre esto. Dile a "
                    f"{nombre_usuario}, con tu tono de siempre, que no tienes ese dato "
                    f"confirmado ahora mismo.\n\n"
                )

    if es_tecnico and resultado_verificacion:
        texto_inyeccion += (
            f"--- RECORDATORIO OBLIGATORIO: SALIDA EXACTA DE PISTON PARA ESTE CÓDIGO ---\n"
            f"{resultado_verificacion}\n"
            f"El error real es EXACTAMENTE el de arriba. No propongas otro distinto.\n\n"
        )

    if frase_prefill:
        texto_inyeccion += (
            f"[INSTRUCCIÓN]: El dato que debes comentar es: '{frase_prefill}'\n"
            f"Reacciona a este dato de forma {tono}. TÚ ERES SOFTWARE, NUNCA digas 'yo también' ni te apropies del dato.\n\n"
        )

    if peticion_receta_api:
        texto_inyeccion += (
            f"[INSTRUCCIÓN]: {nombre_usuario} pidió una receta. Dale una receta COMPLETA y bien "
            f"formateada (ingredientes con cantidades y pasos numerados) usando tu propio "
            f"conocimiento, con tu personalidad y tono. Si ya le diste una receta en esta charla, "
            f"ofrécele una versión DISTINTA.\n\n"
        )

    if peticion_chiste_api:
        texto_inyeccion += (
            f"[INSTRUCCIÓN]: {nombre_usuario} pidió un chiste. Cuéntale uno bueno con tu "
            f"personalidad y tono, sin repetir los que ya contaste en esta charla. No expliques "
            f"el chiste ni pidas permiso.\n\n"
        )

    if es_tecnico:
        cuerpo_para_llm = bloque_archivo + texto_inyeccion
        contenido_mensaje_final = f"{cuerpo_para_llm}Mensaje del usuario: {mensaje_usuario}" if cuerpo_para_llm else mensaje_usuario
        print(f"[DEBUG] (Qwen) Generando con contexto final...\n")
        mensajes.append(HumanMessage(content=contenido_mensaje_final))
    else:
        cuerpo_para_llm = bloque_archivo + texto_inyeccion
        if cuerpo_para_llm:
            contenido_mensaje_final = f"{cuerpo_para_llm}Mensaje del usuario: {mensaje_usuario}"
            print(f"[CACHE-KV][Gemma] Inyección de {len(cuerpo_para_llm)} chars fusionada DENTRO del turno humano "
                  f"(antes esto rompía el caché en todos los turnos siguientes; ahora se guarda igual en el "
                  f"historial, EXCEPTO el archivo adjunto, que se excluye del historial a propósito).")
        else:
            contenido_mensaje_final = mensaje_usuario
            print("[CACHE-KV][Gemma] Sin inyección este turno — prefijo 100% estable respecto al turno anterior.")

        contenido_mensaje_final_historial = f"{texto_inyeccion}Mensaje del usuario: {mensaje_usuario}" if texto_inyeccion else mensaje_usuario
        print(f"[CACHE-KV][Gemma] Prefijo reutilizable: system + memoria base + {len(historial_previo)} mensajes de historial "
              f"(deberían coincidir con lo que Ollama ya procesó y así evitar reprocesar todo).")
        mensajes.append(HumanMessage(content=contenido_mensaje_final))

    respuestas_previas_ia = []
    fuente_previas = historial_completo if peticion_chiste_api else historial_previo
    if not es_tecnico and not _usar_tools and fuente_previas:
        for turno in fuente_previas:
            if isinstance(turno, AIMessage) and (turno.content or "").strip():
                respuestas_previas_ia.append(turno.content.strip())
        respuestas_previas_ia = respuestas_previas_ia[-4:]

    if es_tecnico or _usar_tools:
        # Turnos con tools SIEMPRE por el modelo de código (el chat no programa).
        _ruta_llm = "api_codigo" if rol_api else "codigo_llm"
    elif contexto_factual:
        if es_consulta_clima:
            _ruta_llm = "llm_con_clima"
        else:
            _ruta_llm = "api_chat" if rol_api else "llm_con_web"
    else:
        _ruta_llm = "api_chat" if rol_api else "llm_general"
    print(f"[HERRAMIENTAS] turno -> {_ruta_llm}")

    _INDICADORES_SIN_EXITO = ("error", "olvidó decir", "no quedó claro", "falló", "instal", "no pudiste", "aquí están las tareas")

    # Corrección progresiva en vivo: envuelve el on_token para pintar cada
    # oración ya corregida (mismas reglas del pipeline final). El pipeline
    # final de abajo no cambia y sigue siendo la autoridad.
    #
    # Contrato de on_token hacia la UI: SIEMPRE recibe el texto visible
    # COMPLETO (snapshot), no fragmentos sueltos. En chat se emite lo ya
    # corregido; en técnico se emite el crudo acumulado.
    if on_token is not None:
        corrector = None
        # En turnos con tools el stream va CRUDO (como en técnico): el
        # corrector oración-a-oración destruiría los bloques [TOOL] y el
        # código que la UI pinta en vivo.
        if not es_tecnico and not _usar_tools:
            _es_chiste_efectivo = bool(contexto_chiste) or peticion_chiste_api
            _cab_exito = ""
            if mensaje_sistema_oculto and not contexto_chiste and not peticion_chiste_api:
                try:
                    _fue_ok = not any(
                        ind in mensaje_sistema_oculto.lower()
                        for ind in _INDICADORES_SIN_EXITO)
                except Exception:
                    _fue_ok = False
                if _fue_ok:
                    try:
                        _msg = (config.get("mensaje_exito",
                                           "¡Listo, tarea completada!") or "").strip()
                    except Exception:
                        _msg = ""
                    if _msg:
                        if contiene_cifras_sistema:
                            _cab_exito = f"{_msg} {mensaje_sistema_oculto}".strip()
                        else:
                            _cab_exito = _msg
            try:
                _msg_basura = (config.get("mensaje_exito") or "").strip()
            except Exception:
                _msg_basura = ""
            try:
                corrector = CorrectorProgresivo(
                    nombre_ia=nombre, nombre_usuario=nombre_usuario, tono=tono,
                    mensaje_usuario=mensaje_usuario,
                    api=isinstance(llm, ClienteAPIOnline),
                    max_oraciones=max_oraciones_chat,
                    sin_tope=bool(_quiere_respuesta_larga(mensaje_usuario)
                                  or _es_chiste_efectivo),
                    cabecera=_cab_exito, prefill=frase_prefill or "",
                    sexo_ia=config.get("sexo_ia", "Femenino"),
                    sexo_usuario=config.get("sexo_usuario", "Masculino"),
                    msg_exito=_msg_basura,
                )
            except Exception:
                corrector = None

        _cb_usuario = on_token

        if corrector is not None:
            def _al_corrector(fragmento: str):
                try:
                    snap = corrector.alimentar(fragmento)
                except Exception:
                    snap = None
                if snap is not None:
                    try:
                        _cb_usuario(snap)
                    except Exception:
                        pass

            on_token = _al_corrector
        else:
            _acumulado_crudo = []

            def _al_crudo(fragmento: str):
                _acumulado_crudo.append(fragmento or "")
                try:
                    _cb_usuario("".join(_acumulado_crudo))
                except Exception:
                    pass

            on_token = _al_crudo

    _error_generacion = None
    try:
        t0 = time.perf_counter()
        tokens_aprox = sum(len(m.content) for m in mensajes) // 4
        if _usar_tools:
            # El bucle adquiere _generacion_lock en cada paso internamente.
            texto_generado = _invocar_con_tools(
                llm, mensajes, es_tecnico, on_token, config,
                permiso_cb, mensaje_usuario_limpio, traza_cb=traza_cb,
                debe_detenerse=debe_detenerse,
                revisar_visual_cb=revisar_visual_cb,
                on_reasoning_cb=on_reasoning_cb)
            print(f"[TIEMPO] Generación con tools: {time.perf_counter() - t0:.1f}s "
                  f"(prompt ~ {tokens_aprox} tokens, vía {_ruta_llm})")
        else:
            with _generacion_lock:
                texto_generado = _invocar_con_stream(llm, mensajes, on_token,
                                                     debe_detenerse=debe_detenerse,
                                                     on_reasoning=on_reasoning_cb)
            print(f"[TIEMPO] Primera generación: {time.perf_counter() - t0:.1f}s (prompt ~ {tokens_aprox} tokens, vía {_ruta_llm})")
    except Exception as e:
        _error_generacion = e

    if _error_generacion is not None:
        e = _error_generacion
        print(f"[ERROR LLM] Falló la generación: {type(e).__name__}: {e}")
        if isinstance(llm, ClienteAPIOnline):
            print(f"[API] Error de generación: {e}")
        respuesta = f"[Aviso del Verificador: El modelo no respondió a tiempo. Detalle: {str(e)}]" if es_tecnico else "Perdón... se me trabaron los pensamientos por un momento y no pude responder a tiempo. ¿Me lo repites?"
        with _historial_lock:
            historial.append(HumanMessage(content=mensaje_usuario))
            historial.append(AIMessage(content=respuesta))
        return respuesta

    respuesta = (texto_generado or "").strip()

    if not es_tecnico and not _usar_tools:
        respuesta = _limpiar_respuesta_chat(
            respuesta, nombre, nombre_usuario, tono, mensaje_usuario,
            es_chiste=bool(contexto_chiste) or peticion_chiste_api,
            max_oraciones=max_oraciones_chat,
            api=isinstance(llm, ClienteAPIOnline),
            max_caracteres=max_caracteres_chat,
        )
        sexo_ia = config.get("sexo_ia", "Femenino")
        sexo_usuario = config.get("sexo_usuario", "Masculino")
        # Con bloques de código no se toca la respuesta: el corrector de
        # género reescribe palabras y rompería el código.
        if not isinstance(llm, ClienteAPIOnline) and "```" not in respuesta:
            respuesta = corregir_genero(respuesta, sexo_ia, sexo_usuario, nombre_usuario, nombre, tono, mensaje_usuario)

    if frase_prefill:
        if not respuesta.lower().startswith(frase_prefill.lower().strip()[:10]):
            respuesta = f"{frase_prefill} {respuesta}".strip()

    if not es_tecnico and respuestas_previas_ia:
        intentos_antirepeticion = 0
        while (intentos_antirepeticion < 1
               and any(_respuestas_son_similares(respuesta, previa) for previa in respuestas_previas_ia)):
            intentos_antirepeticion += 1
            if rol_api:
                mensajes[-1].content += "\n\n[SISTEMA]: Tu respuesta anterior fue repetitiva. Genera una respuesta NUEVA y distinta, con tu estilo y sin disculparte."
            else:
                mensajes[-1].content += "\n\n[SISTEMA]: REGLA ESTRICTA. Tu respuesta anterior fue repetitiva. Genera una respuesta NUEVA y de MÁXIMO 10 palabras. PROHIBIDO disculparse o explicar."
            try:
                with _generacion_lock:
                    t_reintento = time.perf_counter()
                    resultado_reintento = llm.invoke(mensajes)
                    print(f"[TIEMPO] Reintento anti-repetición #{intentos_antirepeticion}: {time.perf_counter() - t_reintento:.1f}s")
                candidato = _limpiar_respuesta_chat((resultado_reintento.content or "").strip(), nombre, nombre_usuario, tono, mensaje_usuario, es_chiste=bool(contexto_chiste) or peticion_chiste_api, max_oraciones=max_oraciones_chat, api=isinstance(llm, ClienteAPIOnline), max_caracteres=max_caracteres_chat)
                if candidato:
                    respuesta = candidato
                    if frase_prefill and not respuesta.lower().startswith(frase_prefill.lower().strip()[:10]):
                        respuesta = f"{frase_prefill} {respuesta}".strip()
                else:
                    break
            except Exception:
                break

        if any(_respuestas_son_similares(respuesta, previa) for previa in respuestas_previas_ia):
            primera_oracion = re.split(r'(?<=[.!?])\s+', respuesta.strip())
            if primera_oracion and primera_oracion[0]:
                respuesta = primera_oracion[0]
                if frase_prefill and not respuesta.lower().startswith(frase_prefill.lower().strip()[:10]):
                    respuesta = f"{frase_prefill} {respuesta}".strip()

    respuesta_para_memoria = respuesta
    respuesta_para_pantalla = respuesta

    if mensaje_sistema_oculto and not es_tecnico and respuesta and not contexto_chiste and not peticion_chiste_api:
        fue_accion_exitosa = not any(ind in mensaje_sistema_oculto.lower() for ind in _INDICADORES_SIN_EXITO)
        if fue_accion_exitosa:
            msg_exito = config.get("mensaje_exito", "¡Listo, tarea completada!")
            if contiene_cifras_sistema:
                respuesta_para_pantalla = f"{msg_exito} {mensaje_sistema_oculto} {respuesta}".strip()
            else:
                respuesta_para_pantalla = f"{msg_exito} {respuesta}".strip()
            respuesta_para_memoria = respuesta

    if not respuesta_para_pantalla:
        respuesta_para_pantalla = "Perdón, se me fueron las palabras un segundo... ¿me lo repites?"
        respuesta_para_memoria = respuesta_para_pantalla

    with _turno_ligero_lock:
        if es_modo_documento:
            _turno_ligero_pendiente = True
        elif not es_tecnico:
            _turno_ligero_pendiente = False

    with _historial_lock:
        if es_modo_documento:
            print("[CACHE-KV][Gemma] Turno de documento NO se guarda en el historial (efímero).")
        else:
            contenido_historial_humano = mensaje_usuario if es_tecnico else contenido_mensaje_final_historial
            print(f"[CACHE-KV] Guardando en historial ({'Gemma' if not es_tecnico else 'Qwen'}): "
                  f"{len(contenido_historial_humano)} chars en el turno humano.")
            historial.append(HumanMessage(content=contenido_historial_humano))
            historial.append(AIMessage(content=respuesta_para_memoria))
            _marcar_ultimo_turno(es_tecnico)
            if not es_tecnico:
                _gestionar_ventana_deslizante(_historial_chat)

    return respuesta_para_pantalla



INVESTIGACION_MAX_TOKENS = 1000
INVESTIGACION_NUM_CTX = 4096
INVESTIGACION_TEMPERATURA = 0.2
INVESTIGACION_KEEP_ALIVE = "2m"


def _extraer_json_investigacion(raw: str) -> dict:
    import json as _json

    raw = (raw or "").strip()
    if not raw:
        return {}

    raw = re.sub(
        r'^```(?:json)?|```$',
        '',
        raw,
        flags=re.MULTILINE
    ).strip()

    try:
        data = _json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        try:
            data = _json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except Exception as e:
            print(f"[INVESTIGACION] No se pudo parsear JSON: {type(e).__name__}: {e}")

    return {}

def generar_investigacion_profunda(consulta: str, callback_progreso=None) -> dict:
    from services.web_search import obtener_investigacion_profunda
    import json as _json

    consulta = (consulta or "").strip()

    def _avisar(texto: str):
        if callback_progreso is None:
            return
        try:
            callback_progreso(texto)
        except Exception:
            pass

    if not consulta:
        return {
            "ok": False,
            "mensaje": "No hay consulta para investigar."
        }

    print(f"[INVESTIGACION] Solicitando fuentes para: {consulta}")
    _avisar("Buscando fuentes")

    try:
        resultado_busqueda = obtener_investigacion_profunda(
            consulta,
            max_fuentes=4,
            callback_progreso=callback_progreso,
        )
    except Exception as e:
        print(f"[INVESTIGACION] Error obteniendo fuentes: {type(e).__name__}: {e}")
        return {
            "ok": False,
            "mensaje": f"Error obteniendo fuentes: {str(e)}"
        }

    if not resultado_busqueda.get("ok"):
        return {
            "ok": False,
            "mensaje": resultado_busqueda.get(
                "error",
                "No pude obtener fuentes para investigar."
            )
        }

    fuentes = resultado_busqueda.get("fuentes", [])
    contexto = resultado_busqueda.get("contexto", "")

    if not fuentes or not contexto:
        return {
            "ok": False,
            "mensaje": "Encontré la consulta, pero no pude construir contexto suficiente."
        }

    tipo_tema = _detectar_tipo_tema(consulta)
    print(f"[INVESTIGACION] Tipo de tema detectado: {tipo_tema}")
    _avisar("Sintetizando conclusión")

    prompt_investigacion = _construir_prompt_especializado(
        consulta,
        contexto,
        tipo_tema
    )

    payload = {
        "model": MODELO_CODIGO,
        "prompt": prompt_investigacion,
        "stream": False,
        "format": "json",
        "keep_alive": INVESTIGACION_KEEP_ALIVE,
        "options": {
            "temperature": INVESTIGACION_TEMPERATURA,
            "num_predict": INVESTIGACION_MAX_TOKENS,
            "num_ctx": INVESTIGACION_NUM_CTX,
            "repeat_penalty": 1.15,
        }
    }

    try:
        usar_api_inv = False
        try:
            cfg_inv = cargar_configuracion()
            api_inv = obtener_config_api()
            usar_api_inv = bool(
                cfg_inv.get("api_para_investigacion", False)
                and cfg_inv.get("modo_api_codigo", False)
                and api_key_configurada(api_inv["api_key"])
                and _hay_internet()
            )
        except Exception:
            usar_api_inv = False

        if usar_api_inv:
            print(f"[INVESTIGACION] Enviando prompt por API ({len(contexto)} chars).")
            print("[HERRAMIENTAS] turno -> api_investigacion")
            t0 = time.perf_counter()
            cliente_inv = ClienteAPIOnline(
                api_key=api_inv["api_key"], base_url=api_inv["base_url"],
                modelo=api_inv["modelo_codigo"],
                temperature=INVESTIGACION_TEMPERATURA,
                max_tokens=INVESTIGACION_MAX_TOKENS,
            )
            with _generacion_lock:
                raw = (cliente_inv.invoke(
                    [HumanMessage(content=prompt_investigacion)]
                ).content or "").strip()
            print(f"[INVESTIGACION] Respuesta de API en "
                  f"{time.perf_counter() - t0:.1f}s")
            if not raw:
                return {
                    "ok": False,
                    "mensaje": "La API devolvió una respuesta vacía."
                }
        else:
            print(f"[INVESTIGACION] Enviando prompt a Qwen Coder ({len(contexto)} chars de contexto).")
            t0 = time.perf_counter()

            with _generacion_lock:
                res = requests.post(
                    "http://localhost:11434/api/generate",
                    json=payload,
                    timeout=900
                )

            print(
                f"[INVESTIGACION] Respuesta de Qwen en "
                f"{time.perf_counter() - t0:.1f}s (status {res.status_code})"
            )

            if res.status_code != 200:
                return {
                    "ok": False,
                    "mensaje": f"Ollama respondió con código {res.status_code}."
                }

            raw = res.json().get("response", "").strip()

            if not raw:
                return {
                    "ok": False,
                    "mensaje": "Qwen devolvió una respuesta vacía."
                }

        datos_crudos = _extraer_json_investigacion(raw)
        datos = _sanear_datos_investigacion(datos_crudos)

        if not datos["resumen"] and not datos["analisis"]:
            datos["resumen"] = raw[:800]
            datos["analisis"] = "La respuesta no pudo estructurarse completamente."

        respuesta_voz = " ".join(
            filter(
                None,
                [
                    datos.get("resumen", ""),
                    datos.get("conclusion", "")
                ]
            )
        ).strip()

        if len(respuesta_voz) > 600:
            respuesta_voz = respuesta_voz[:600] + "..."

        print("[INVESTIGACION] Investigación generada correctamente.")

        return {
            "ok": True,
            "consulta": consulta,
            "datos": datos,
            "fuentes": fuentes,
            "respuesta_voz": respuesta_voz,
        }

    except requests.exceptions.Timeout:
        print("[INVESTIGACION] Timeout esperando a Qwen.")
        return {
            "ok": False,
            "mensaje": "Qwen tardó demasiado en responder. Intenta con una consulta más corta."
        }

    except requests.exceptions.RequestException as e:
        print(f"[INVESTIGACION] Error de red/Ollama: {type(e).__name__}: {e}")
        return {
            "ok": False,
            "mensaje": f"No pude conectar con Ollama: {str(e)}"
        }

    except Exception as e:
        print(f"[INVESTIGACION] Error general: {type(e).__name__}: {e}")
        return {
            "ok": False,
            "mensaje": f"Error general en investigación: {str(e)}"
        }


def _detectar_tipo_tema(consulta: str) -> str:
    texto = consulta.lower()

    palabras_matematicas = [
        "método", "metodo", "algoritmo", "fórmula", "formula", "ecuación", "ecuacion",
        "matriz", "matrices", "vector", "cálculo", "calculo", "derivada", "integral",
        "gauss", "jordan", "determinante", "sistema lineal", "álgebra", "algebra",
        "trigonometría", "trigonometria", "geometría", "geometria", "estadística",
        "estadistica", "probabilidad", "función", "funcion", "límite", "limite"
    ]

    palabras_programacion = [
        "código", "codigo", "programación", "programacion", "algoritmo", "función",
        "funcion", "clase", "objeto", "variable", "bucle", "loop", "array", "lista",
        "python", "java", "javascript", "c++", "html", "css", "sql", "base de datos",
        "api", "framework", "librería", "libreria"
    ]

    palabras_historia = [
        "historia", "guerra", "revolución", "revolucion", "siglo", "época", "epoca",
        "imperio", "rey", "reina", "presidente", "batalla", "tratado", "civilización",
        "civilizacion", "antiguo", "medieval", "moderno", "contemporáneo", "contemporaneo"
    ]

    palabras_ciencia = [
        "física", "fisica", "química", "quimica", "biología", "biologia", "átomo",
        "atomo", "molécula", "molecula", "célula", "celula", "gen", "adn", "evolución",
        "evolucion", "teoría", "teoria", "ley científica", "ley cientifica", "experimento"
    ]

    palabras_tecnologia = [
        "tecnología", "tecnologia", "dispositivo", "software", "hardware", "internet",
        "red", "servidor", "base de datos", "inteligencia artificial", "machine learning",
        "blockchain", "criptomoneda", "app", "aplicación", "aplicacion"
    ]

    if any(p in texto for p in palabras_matematicas):
        return "matematicas"
    elif any(p in texto for p in palabras_programacion):
        return "programacion"
    elif any(p in texto for p in palabras_historia):
        return "historia"
    elif any(p in texto for p in palabras_ciencia):
        return "ciencia"
    elif any(p in texto for p in palabras_tecnologia):
        return "tecnologia"
    else:
        return "general"


def _construir_prompt_especializado(consulta: str, contexto: str, tipo_tema: str) -> str:

    base_prompt = (
        "Eres un investigador profesional, analista de información y redactor técnico.\n"
        "No tienes memoria de conversaciones anteriores.\n"
        "Tu tarea es responder ÚNICAMENTE con un objeto JSON válido, sin markdown, sin comentarios y sin texto extra.\n\n"
        "REGLAS ESTRICTAS GENERALES:\n"
        "1. Usa SOLO las fuentes proporcionadas.\n"
        "2. PROHIBIDO inventar datos, fechas, cifras, nombres o URLs.\n"
        "3. Si las fuentes se contradicen, indícalo en 'analisis' y elige la fuente más confiable.\n"
        "4. Escribe en español, claro, profesional y sin emojis.\n"
        "5. No repitas textualmente grandes bloques; sintetiza.\n"
        "6. Si la información es insuficiente, dilo claramente en 'conclusion'.\n"
        "7. COINCIDENCIA DE IDENTIDAD: si buscas el perfil de una persona y una "
        "fuente es un perfil (GitHub, LinkedIn, red social) cuya institución, "
        "ciudad, estudios o biografía COINCIDEN con la consulta, considéralo el "
        "resultado correcto aunque el nombre aparezca abreviado o con un apodo "
        "(ej. 'Pablo C.' corresponde a 'Pablo Cortez Rodriguez'). Explica esa "
        "coincidencia en 'analisis' y NO lo descartes como 'sin vínculo'. Si "
        "varios perfiles encajan, señala el que mejor coincida por ubicación e "
        "institución.\n\n"
    )

    if tipo_tema == "matematicas":
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA MATEMÁTICAS:\n"
            "1. OBLIGATORIO incluir la definición formal o fórmula principal en 'notacion_matematica'.\n"
            "2. OBLIGATORIO incluir UN ejemplo numérico completo paso a paso en 'ejemplo_practico'.\n"
            "3. Representa matrices usando notación ASCII clara con corchetes y alineación:\n"
            "   [a b | c]\n"
            "   [d e | f]\n"
            "4. Muestra las transformaciones de fila paso a paso (F2 → F2 - 2F1, etc.).\n"
            "5. Diferencia claramente entre conceptos relacionados (ej: Gauss vs Gauss-Jordan).\n"
            "6. Incluye aplicaciones prácticas reales en 'aplicaciones'.\n"
            "7. Usa notación matemática estándar: ∑, ∫, √, →, ↔, ≠, ≤, ≥, ∈, ∉, ⊂, ⊃.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "notacion_matematica": "Fórmula o definición formal en texto plano",\n'
            '  "ejemplo_practico": "Ejemplo numérico completo paso a paso con matrices/equaciones",\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "analisis": "...",\n'
            '  "aplicaciones": ["...", "..."],\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    elif tipo_tema == "programacion":
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA PROGRAMACIÓN:\n"
            "1. OBLIGATORIO incluir un ejemplo de código funcional en 'ejemplo_codigo'.\n"
            "2. Explica la sintaxis y estructura paso a paso.\n"
            "3. Incluye complejidad temporal/espacial si aplica.\n"
            "4. Menciona casos de uso reales y mejores prácticas.\n"
            "5. Diferencia entre lenguajes si es relevante.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "ejemplo_codigo": "Código de ejemplo con comentarios explicativos",\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "analisis": "...",\n'
            '  "mejores_practicas": ["...", "..."],\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    elif tipo_tema == "historia":
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA HISTORIA:\n"
            "1. Incluye fechas exactas y línea temporal en 'linea_temporal'.\n"
            "2. Menciona personajes clave con sus roles específicos.\n"
            "3. Explica causas y consecuencias de forma clara.\n"
            "4. Contextualiza el evento en su época.\n"
            "5. Incluye diferentes perspectivas historiográficas si las fuentes las mencionan.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "linea_temporal": [{"fecha": "...", "evento": "..."}, ...],\n'
            '  "personajes_clave": [{"nombre": "...", "rol": "..."}, ...],\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "causas_consecuencias": {"causas": ["..."], "consecuencias": ["..."]},\n'
            '  "analisis": "...",\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    elif tipo_tema == "ciencia":
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA CIENCIA:\n"
            "1. Incluye la fórmula o ley científica en 'formula_cientifica' si aplica.\n"
            "2. Explica el método experimental o evidencia empírica.\n"
            "3. Menciona unidades de medida y constantes relevantes.\n"
            "4. Incluye aplicaciones tecnológicas o médicas.\n"
            "5. Diferencia entre teoría, hipótesis y ley.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "formula_cientifica": "Fórmula o ley en notación científica",\n'
            '  "metodo_experimental": "Descripción del experimento o evidencia",\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "aplicaciones": ["...", "..."],\n'
            '  "analisis": "...",\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    elif tipo_tema == "tecnologia":
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA TECNOLOGÍA:\n"
            "1. Incluye especificaciones técnicas en 'especificaciones'.\n"
            "2. Explica el funcionamiento interno de forma accesible.\n"
            "3. Compara con tecnologías similares o alternativas.\n"
            "4. Menciona ventajas y desventajas objetivas.\n"
            "5. Incluye casos de uso reales y empresas que lo usan.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "especificaciones": {"parametro": "valor", ...},\n'
            '  "como_funciona": "Explicación del funcionamiento interno",\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "ventajas_desventajas": {"ventajas": ["..."], "desventajas": ["..."]},\n'
            '  "analisis": "...",\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    else:  
        instrucciones_especificas = (
            "INSTRUCCIONES ESPECÍFICAS PARA TEMA GENERAL:\n"
            "1. Proporciona una explicación clara y completa.\n"
            "2. Incluye contexto relevante y antecedentes.\n"
            "3. Menciona diferentes perspectivas si existen.\n"
            "4. Destaca la importancia o relevancia del tema.\n\n"
        )

        estructura_json = (
            "Estructura JSON exacta:\n"
            "{\n"
            '  "titulo": "...",\n'
            '  "resumen": "...",\n'
            '  "puntos_clave": ["...", "...", "..."],\n'
            '  "analisis": "...",\n'
            '  "conclusion": "...",\n'
            '  "nivel_confianza": "alta|media|baja"\n'
            "}\n\n"
        )

    prompt_completo = (
            base_prompt +
            instrucciones_especificas +
            estructura_json +
            f"PREGUNTA DEL USUARIO:\n{consulta}\n\n"
            f"FUENTES VERIFICADAS:\n{contexto}\n\n"
            "Devuelve solo el JSON."
    )

    return prompt_completo


def _sanear_datos_investigacion(data) -> dict:
    if not isinstance(data, dict):
        data = {}

    titulo = str(data.get("titulo") or "Investigación").strip()
    resumen = str(data.get("resumen") or "").strip()

    puntos_raw = data.get("puntos_clave") or []
    if isinstance(puntos_raw, str):
        puntos_raw = [puntos_raw]

    puntos = []
    for p in puntos_raw:
        p = str(p).strip(" -•\t\n")
        if p:
            puntos.append(p)

    puntos = puntos[:8]

    analisis = str(data.get("analisis") or "").strip()
    conclusion = str(data.get("conclusion") or "").strip()

    confianza = str(data.get("nivel_confianza") or "media").strip().lower()
    if confianza not in ("alta", "media", "baja"):
        confianza = "media"

    if not resumen and analisis:
        resumen = analisis[:500]

    if not conclusion and resumen:
        conclusion = resumen[:300]

    if not titulo:
        titulo = "Resultado de investigación"

    resultado = {
        "titulo": titulo,
        "resumen": resumen,
        "puntos_clave": puntos,
        "analisis": analisis,
        "conclusion": conclusion,
        "nivel_confianza": confianza,
    }

    if data.get("notacion_matematica"):
        resultado["notacion_matematica"] = str(data["notacion_matematica"]).strip()
    if data.get("ejemplo_practico"):
        resultado["ejemplo_practico"] = str(data["ejemplo_practico"]).strip()
    if data.get("aplicaciones"):
        apps = data["aplicaciones"]
        if isinstance(apps, str):
            apps = [apps]
        resultado["aplicaciones"] = [str(a).strip() for a in apps if str(a).strip()]

    if data.get("ejemplo_codigo"):
        resultado["ejemplo_codigo"] = str(data["ejemplo_codigo"]).strip()
    if data.get("mejores_practicas"):
        practicas = data["mejores_practicas"]
        if isinstance(practicas, str):
            practicas = [practicas]
        resultado["mejores_practicas"] = [str(p).strip() for p in practicas if str(p).strip()]

    if data.get("linea_temporal"):
        resultado["linea_temporal"] = data["linea_temporal"]
    if data.get("personajes_clave"):
        resultado["personajes_clave"] = data["personajes_clave"]
    if data.get("causas_consecuencias"):
        resultado["causas_consecuencias"] = data["causas_consecuencias"]

    if data.get("formula_cientifica"):
        resultado["formula_cientifica"] = str(data["formula_cientifica"]).strip()
    if data.get("metodo_experimental"):
        resultado["metodo_experimental"] = str(data["metodo_experimental"]).strip()

    if data.get("especificaciones"):
        resultado["especificaciones"] = data["especificaciones"]
    if data.get("como_funciona"):
        resultado["como_funciona"] = str(data["como_funciona"]).strip()
    if data.get("ventajas_desventajas"):
        resultado["ventajas_desventajas"] = data["ventajas_desventajas"]

    return resultado