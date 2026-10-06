"""Escucha continua con palabra de activacion (estilo Alexa, pero con Zerai).

Como funciona:
  1. No abre un segundo microfono: se suscribe como "sink" al stream unico
     que ya mantiene ``services.voice.voice_input`` (ver ``registrar_sink_audio``).
  2. Un VAD barato por energia (RMS + piso de ruido adaptativo) detecta
     segmentos de habla. Solo esos segmentos se transcriben con faster-whisper,
     asi el CPU en reposo es casi cero.
  3. Si la transcripcion contiene la palabra de activacion (por defecto el
     ``nombre_ia`` de la configuracion, ej. "Zerai"):
       - Si en la misma frase hay texto despues -> se envia como comando.
       - Si solo se dijo la palabra -> se abre una ventana de escucha de unos
         segundos para dictar el comando (como Alexa).
  4. Anti-eco: mientras Zerai habla por TTS (ver ``voice_output``) la
     deteccion se pausa, mas un pequeno cooldown al terminar.

Todo el trabajo pesado ocurre en un hilo worker propio; los callbacks
(on_comando / on_confirmar / on_estado) se invocan desde ese hilo, asi que
la UI debe redirigirlos al hilo principal (``after(0, ...)`` en tkinter).
"""

import collections
import difflib
import queue
import re
import threading
import time

import numpy as np

from model.config_manager import cargar_configuracion
from services.voice.voice_input import (
    SAMPLE_RATE,
    CLAVES_COMANDO,
    MARCADOR_DICTADO_DUDOSO,
    corregir_terminos_clave,
    precalentar_microfono,
    registrar_sink_audio,
    quitar_sink_audio,
    transcribir_wake,
    transcribir_segmento,
    procesar_audio,
)
from services.voice.voice_model_downloader import (
    modelo_wake_ya_existe,
    descargar_modelo_wake,
    ErrorDescargaModelo,
)

VENTANA_COMANDO_SEG = 6.0
COOLDOWN_TTS_SEG = 1.8
COOLDOWN_TRAS_WAKE_SEG = 2.0
COOLDOWN_TRAS_RUIDO_SEG = 2.5
RMS_MINIMO_ABSOLUTO = 0.012
FACTOR_UMBRAL_RUIDO = 3.0
SILENCIO_FIN_SEG = 0.5
PREROLL_SEG = 0.5
DURACION_MIN_SEGMENTO_SEG = 0.4
DURACION_MAX_SEGMENTO_SEG = 8.0
MAX_CHUNKS_PREROLL = 64

UMBRALES_SENSIBILIDAD = {
    "baja": 0.85,
    "media": 0.75,
    "alta": 0.62,
}

UMBRAL_RMS_SENSIBILIDAD = {
    "baja": 0.020,
    "media": 0.012,
    "alta": 0.006,
}

PICO_MINIMO_SEGMENTO = 0.05
PICO_EXENTO_CONFIANZA = 0.20
CONFIANZA_MINIMA_PALABRAS = 0.30

RMS_INTERRUPCION = 0.05
PICO_INTERRUPCION = 0.10
SILENCIO_INTERRUPCION_SEG = 0.4
DURACION_MAX_INTERRUPCION_SEG = 3.0

UMBRAL_CONFIANZA_DICTADO = 0.45

# Puerta anti-alucinacion para el wake difuso (backend, sin UI).
# - ratio >= _UMBRAL_WAKE_EXACTO: coincidencia (casi) exacta -> se acepta.
# - Si no: el nombre debe ir al inicio (indice <= _INDICE_MAX_WAKE_DIFUSO)
#   y el token debe tener confianza minima (_PROB_MIN_WAKE_DIFUSO).
# - Sin probabilidades por palabra se exige ratio >= _RATIO_MIN_SIN_PROBS.
_UMBRAL_WAKE_EXACTO = 0.95
_INDICE_MAX_WAKE_DIFUSO = 1
_PROB_MIN_WAKE_DIFUSO = 0.35
_RATIO_MIN_SIN_PROBS = 0.90

_CLAVES_INTERRUPCION = (
    "callate", "cállate", "calla", "calle", "detente", "deten", "pare",
    "para", "silencio", "basta", "chito", "chitón", "chiton", "pausa",
    "espera", "ya", "alto", "stop", "calladito", "quieto",
)

_CLAVES_REPETIBLES = CLAVES_COMANDO

_RELLENO_IGNORABLE = {
    "eh", "ehh", "ah", "mmm", "mm", "hmm", "hmmm",
    "este", "esto", "pues", "o", "y", "m", "eh?",
}

_PATRON_LIMPIEZA = re.compile(r"[^\w\sáéíóúüñ]", re.UNICODE)


def normalizar_texto_wake(texto: str) -> str:
    texto = (texto or "").lower()
    texto = _PATRON_LIMPIEZA.sub(" ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def calcular_rms(chunk: np.ndarray) -> float:
    try:
        datos = np.asarray(chunk, dtype="float32").flatten()
    except Exception:
        return 0.0
    if datos.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(datos))))


_MAPA_ACENTOS = str.maketrans("áéíóúü", "aeiouu")


def _fonetizar_es(palabra: str) -> str:
    p = (palabra or "").lower().translate(_MAPA_ACENTOS)
    p = p.replace("ch", "\x00").replace("ll", "y").replace("qu", "k")
    p = re.sub(r"c([ei])", r"s\1", p)
    p = p.replace("c", "k").replace("z", "s").replace("v", "b")
    p = p.replace("h", "").replace("j", "x").replace("w", "u")
    p = p.replace("ñ", "n").replace("\x00", "x")
    return p


def _similitud_wake(candidato: str, wake_norm: str) -> float:
    try:
        crudo = difflib.SequenceMatcher(None, candidato, wake_norm).ratio()
    except Exception:
        crudo = 0.0
    try:
        fono = difflib.SequenceMatcher(
            None, _fonetizar_es(candidato), _fonetizar_es(wake_norm)).ratio()
    except Exception:
        fono = 0.0
    return max(crudo, fono)


def _tomar_preroll(chunks: list, muestras_objetivo: int) -> list:
    if muestras_objetivo <= 0:
        return []
    total = 0
    inicio = len(chunks)
    for i in range(len(chunks) - 1, -1, -1):
        try:
            total += len(chunks[i])
        except Exception:
            continue
        inicio = i
        if total >= muestras_objetivo:
            break
    return list(chunks[inicio:])


_VOCAB_INTENCIONES_RAPIDAS = {
    "hora", "horas", "ora", "oras", "clima", "fecha", "fechas", "tiempo",
    "temperatura", "grados", "celsius", "dime", "diga", "la", "el", "las",
    "los", "y", "e", "que", "qué", "es", "está", "esta", "por", "favor",
    "actual", "hoy", "del", "de", "un", "una", "cuál", "cual", "cómo",
    "como", "hay", "hace",
}


_PARTICULAS_CORTESIA = {
    "por", "favor", "porfa", "porfavor", "porfis", "please", "ya", "ahora",
}


def _tokens_sin_relleno(tokens, wake_norm: str):
    relleno = set(_RELLENO_IGNORABLE) | _PARTICULAS_CORTESIA
    if wake_norm:
        relleno.add(wake_norm)
        relleno.update(wake_norm.split())
    return {t for t in tokens if t not in relleno}


def _coincide_pedido_silencio(texto: str, wake: str = "", claves=None) -> bool:
    claves = set(_CLAVES_INTERRUPCION if claves is None else claves)
    if not claves:
        return False
    crudo = normalizar_texto_wake(texto)
    tokens = set(crudo.split())
    if not tokens:
        return False
    wake_norm = normalizar_texto_wake(wake)

    permitidos = set(claves)
    if wake_norm:
        permitidos.add(wake_norm)
    if (tokens & claves) and tokens <= permitidos:
        return True

    restantes = _tokens_sin_relleno(tokens, wake_norm)
    if restantes and (restantes & claves) and restantes <= claves:
        return True

    if restantes and len(restantes) <= 2:
        objetivo = " ".join(sorted(restantes))
        if not (5 <= len(objetivo) <= 16):
            return False
        for clave in claves:
            if len(clave) < 5:
                continue
            if _similitud_wake(objetivo, clave) >= 0.8:
                return True
    return False


def es_pedido_de_silencio(texto: str, wake: str = "") -> bool:
    """True si el texto es únicamente un pedido de callarse/detenerse.

    Tolera mala transcripción de voz: "tetente" o "iretente" (por "detente")
    también cuentan. "para qué sirve esto" -> False.
    """
    return _coincide_pedido_silencio(texto, wake)


def clasificar_interrupcion(texto: str, texto_tts: str):
    """Decide si un segmento oído mientras Zerai habla es una interrupción.

    Devuelve "stop" (palabra para callarla), "bargein" (el usuario habló
    otra cosa) o None (es el eco de la propia voz de Zerai).
    """
    tokens = set(normalizar_texto_wake(texto).split())
    if not tokens:
        return None
    tts_tokens = set(normalizar_texto_wake(texto_tts).split())
    claves = [c for c in _CLAVES_INTERRUPCION if c not in tts_tokens]
    if tokens & set(claves) or _coincide_pedido_silencio(texto, claves=claves):
        return "stop"
    if texto_tts:
        if _es_subfrase(texto, texto_tts):
            return None
        if _solapamiento_eco(texto, texto_tts) >= 0.75:
            return None
        if solapamiento_contenido(texto, texto_tts) >= 0.8:
            return None
    return "bargein"


def es_transcripcion_alucinada(texto: str) -> bool:
    """Detecta el balbuceo repetitivo típico de alucinación de Whisper.

    Patrones como "hora hora clima hora clima" (pocas palabras únicas
    repetidas en ciclo) no son comandos reales: se descartan en silencio
    para que Zerai no hable de la nada.
    """
    tokens = normalizar_texto_wake(texto).split()
    if not tokens:
        return False
    if len(tokens) >= 4 and len(set(tokens)) / len(tokens) <= 0.5:
        return True
    if len(tokens) >= 3:
        for i in range(len(tokens) - 2):
            if tokens[i] == tokens[i + 1] == tokens[i + 2]:
                return True
    if len(tokens) >= 4:
        bigramas = [(tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)]
        frecuencias = collections.Counter(bigramas)
        _mas_comun, repeticiones = frecuencias.most_common(1)[0]
        if repeticiones >= 2 and len(frecuencias) <= 2:
            return True
    return False


def solapamiento_tokens(texto_corto: str, texto_largo: str) -> float:
    """Fracción de palabras de ``texto_corto`` que aparecen en ``texto_largo``."""
    a = set(normalizar_texto_wake(texto_corto).split())
    b = set(normalizar_texto_wake(texto_largo).split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a)


_PALABRAS_VACIAS = {
    "de", "del", "la", "el", "los", "las", "un", "una", "unos", "unas",
    "y", "o", "u", "e", "que", "qué", "a", "al", "en", "con", "por", "para",
    "es", "soy", "eres", "fue", "fui", "ser", "está", "esta", "están", "estan",
    "lo", "le", "les", "se", "su", "sus", "mi", "mis", "tu", "tus", "me", "te",
    "nos", "os", "como", "cómo", "más", "mas", "muy", "ya", "no", "sí", "si",
    "pero", "sin", "sobre", "entre", "hasta", "desde", "hay", "he", "ha", "han",
    "has", "era", "eran", "van", "vas", "va", "voy", "este", "esta", "esto",
    "estos", "estas", "ese", "esa", "eso", "esos", "esas", "aquel", "aquella",
    "pues", "eh", "mmm", "mm", "hmm", "bueno",
}


def _palabras_contenido(texto: str) -> list:
    return [t for t in normalizar_texto_wake(texto).split()
            if len(t) > 2 and t not in _PALABRAS_VACIAS]


_MAPA_SIN_ACENTOS = str.maketrans("áéíóúüñ", "aeiouun")


def _normalizar_eco(texto: str) -> str:
    base = (texto or "").lower().translate(_MAPA_SIN_ACENTOS)
    base = _PATRON_LIMPIEZA.sub(" ", base)
    return re.sub(r"\s+", " ", base).strip()


def _solapamiento_eco(texto_corto: str, texto_largo: str) -> float:
    a = set(_normalizar_eco(texto_corto).split())
    b = set(_normalizar_eco(texto_largo).split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a)


def _es_subfrase(corto: str, largo: str) -> bool:
    """True si las palabras de ``corto`` aparecen seguidas en ``largo``."""
    ct = _normalizar_eco(corto).split()
    lt = _normalizar_eco(largo).split()
    if not ct or not lt or len(ct) > len(lt):
        return False
    n = len(ct)
    for i in range(len(lt) - n + 1):
        if lt[i:i + n] == ct:
            return True
    return False


def solapamiento_contenido(texto_corto: str, texto_largo: str,
                           umbral_token: float = 0.72) -> float:
    """Fracción de palabras con *significado* de ``corto`` presentes en ``largo``.

    Ignora muletillas ("y", "lo", "un"…) y tolera mala transcripción comparando
    también fonéticamente. Así una pregunta real que comparte alguna palabra con
    el TTS no se confunde con eco.
    """
    cortos = _palabras_contenido(texto_corto)
    if not cortos:
        return 0.0
    largos = set(normalizar_texto_wake(texto_largo).split())
    if not largos:
        return 0.0
    coincidencias = 0
    for token in cortos:
        if token in largos:
            coincidencias += 1
            continue
        if any(_similitud_wake(token, otro) >= umbral_token for otro in largos):
            coincidencias += 1
    return coincidencias / len(cortos)


def es_eco_de_tts(texto: str, ventana_seg: float = 30.0, umbral: float = 0.75) -> bool:
    """True si ``texto`` se parece demasiado a lo que Zerai acaba de decir por TTS.

    Evita el bucle de eco: el micro capta la propia voz del asistente, Whisper
    la transcribe (a veces insertando el hotword) y eso se reenviaba como
    comando, repitiendo la misma respuesta en ciclo. El umbral es alto para no
    descartar preguntas reales que solo comparten alguna palabra suelta.
    """
    try:
        from services.voice.voice_output import texto_recien_hablado
        dicho, _t_fin = texto_recien_hablado(ventana_seg)
    except Exception:
        return False
    if not dicho:
        return False
    if not texto:
        return False
    # Los comandos/órdenes cortas ("hora", "clima", "y hora", "detente") nunca
    # se consideran eco aunque su palabra aparezca en lo que Zerai acaba de decir.
    if len(_normalizar_eco(texto).split()) < 3:
        return False
    if _es_subfrase(texto, dicho):
        return True
    return _solapamiento_eco(texto, dicho) >= umbral


def quitar_wake_del_texto(texto: str, wake: str) -> str:
    """Devuelve ``texto`` sin los tokens que se parecen a la palabra wake.

    Conserva las mayúsculas del resto del texto (nombres propios, etc.).
    """
    wake_norm = normalizar_texto_wake(wake)
    if not wake_norm:
        return texto
    partes = []
    for token in texto.split():
        limpio = token.strip(",.!¿?").lower()
        if limpio and _similitud_wake(limpio, wake_norm) >= 0.7:
            continue
        partes.append(token)
    return " ".join(partes)


def es_comando_repetible(texto: str, programas=None) -> bool:
    """True si el comando toca una palabra clave que debe ejecutarse siempre.

    El anti-bucle ignora comandos idénticos repetidos, pero preguntas como
    "¿qué hora es?" o "dime el clima" deben responderse aunque se digan
    varias veces seguidas.
    """
    t = normalizar_texto_wake(texto)
    if not t:
        return False
    for clave in _CLAVES_REPETIBLES:
        if re.search(rf"\b{clave}\b", t):
            return True
    try:
        alias = (programas or {}).keys()
    except Exception:
        alias = []
    for nombre in alias:
        a = normalizar_texto_wake(nombre)
        if a and a in t:
            return True
    return False


def confianza_promedio_palabras(resultado: dict) -> float:
    palabras = (resultado or {}).get("palabras") or []
    if not palabras:
        return 1.0
    total = 0.0
    for p in palabras:
        try:
            total += float(p.get("probabilidad", 0.0))
        except Exception:
            continue
    return total / len(palabras)


def pico_de_audio(audio) -> float:
    try:
        datos = np.asarray(audio, dtype="float32").flatten()
    except Exception:
        return 0.0
    if datos.size == 0:
        return 0.0
    return float(np.abs(datos).max())


def recortar_silencios(audio, umbral: float = 0.01, pad_muestras: int = 1600):
    """Recorta el silencio inicial/final del segmento por energía.

    Menos muestras al codificador de Whisper = transcripción más rápida,
    sin tocar el habla real (se deja un margen de 0.1s a cada lado).
    """
    try:
        datos = np.asarray(audio, dtype="float32").flatten()
    except Exception:
        return audio
    if datos.size < 3200:
        return datos
    util = (datos.size // 200) * 200
    if util == 0:
        return datos
    bloques = datos[:util].reshape(-1, 200)
    rms = np.sqrt(np.mean(bloques ** 2, axis=1))
    idx = np.where(rms >= umbral)[0]
    if idx.size == 0:
        return datos
    inicio = max(0, int(idx[0]) * 200 - pad_muestras)
    fin = min(datos.size, (int(idx[-1]) + 1) * 200 + pad_muestras)
    return datos[inicio:fin]


def buscar_wake_word(texto: str, wake: str, umbral: float = 0.75) -> dict:
    """Busca la palabra de activacion dentro de un texto transcrito.

    Devuelve dict con: detectado, ratio, indice, tokens_consumidos, residuo
    (texto posterior a la palabra, ya normalizado).
    """
    resultado_vacio = {
        "detectado": False, "ratio": 0.0, "indice": -1,
        "tokens_consumidos": 0, "residuo": "",
    }
    wake_norm = normalizar_texto_wake(wake)
    if not wake_norm:
        return resultado_vacio
    tokens = normalizar_texto_wake(texto).split()
    if not tokens:
        return resultado_vacio

    n_wake = len(wake_norm.split())
    mejor_ratio = 0.0
    mejor_indice = -1
    mejor_consumidos = 0

    for i in range(len(tokens)):
        candidatos = [(tokens[i], 1)]
        if i + 1 < len(tokens):
            candidatos.append((tokens[i] + tokens[i + 1], 2))
            if n_wake > 1:
                candidatos.append((" ".join(tokens[i:i + n_wake]), n_wake))
        for candidato, consumidos in candidatos:
            ratio = _similitud_wake(candidato, wake_norm)
            if ratio > mejor_ratio:
                mejor_ratio = ratio
                mejor_indice = i
                mejor_consumidos = consumidos

    if mejor_ratio < umbral or mejor_indice < 0:
        return resultado_vacio

    residuo = " ".join(tokens[mejor_indice + mejor_consumidos:])
    return {
        "detectado": True,
        "ratio": round(mejor_ratio, 3),
        "indice": mejor_indice,
        "tokens_consumidos": mejor_consumidos,
        "residuo": residuo,
    }


def es_relleno(residuo: str) -> bool:
    limpio = normalizar_texto_wake(residuo)
    if len(limpio) < 2:
        return True
    tokens = limpio.split()
    if not tokens:
        return True
    return all(t in _RELLENO_IGNORABLE for t in tokens)


def _prob_minima_span_wake(palabras, indice: int, consumidos: int):
    """Probabilidad minima del tramo que matcheo el wake, o None sin datos.

    Alinea por orden cada palabra con probabilidad contra los tokens
    normalizados. Si la correccion del nombre altero el tokenizado y no
    cuadra, devuelve None para usar el fallback estricto por ratio.
    """
    try:
        items = list(palabras or [])
    except Exception:
        return None
    if not items or indice < 0 or consumidos <= 0:
        return None
    try:
        probs = []
        for p in items:
            try:
                t = normalizar_texto_wake(str((p or {}).get("texto", "")))
            except Exception:
                continue
            if not t:
                continue
            try:
                probs.append(float((p or {}).get("probabilidad", 0.0)))
            except Exception:
                probs.append(0.0)
        if len(probs) < indice + consumidos:
            return None
        tramo = probs[indice:indice + consumidos]
        if not tramo:
            return None
        return min(tramo)
    except Exception:
        return None


def aceptar_wake(hallazgo: dict, palabras) -> tuple:
    """True si un hallazgo de wake (incluso difuso) puede disparar.

    Devuelve (aceptado, motivo). Los exactos (ratio >= 0.95) siempre pasan
    ("Zerai", "serai", "se rai"); los difusos ("sera", "cera") deben ir al
    inicio del segmento y tener confianza minima en el token. Sin
    probabilidades se exige ratio >= 0.90.
    """
    try:
        ratio = float((hallazgo or {}).get("ratio", 0.0))
    except Exception:
        ratio = 0.0
    try:
        indice = int((hallazgo or {}).get("indice", -1))
    except Exception:
        indice = -1
    try:
        consumidos = int((hallazgo or {}).get("tokens_consumidos", 0)) or 1
    except Exception:
        consumidos = 1
    if ratio >= _UMBRAL_WAKE_EXACTO:
        return True, "exacto"
    if indice < 0 or indice > _INDICE_MAX_WAKE_DIFUSO:
        return False, f"mitad-de-frase idx={indice}"
    prob = _prob_minima_span_wake(palabras, indice, consumidos)
    if prob is None:
        if ratio >= _RATIO_MIN_SIN_PROBS:
            return True, "difuso-sin-probs"
        return False, f"difuso-sin-probs ratio={ratio:.3f}"
    if prob >= _PROB_MIN_WAKE_DIFUSO:
        return True, f"difuso-confiable prob={prob:.2f}"
    return False, f"difuso-poca-confianza prob={prob:.2f} ratio={ratio:.3f}"


class WakeWordListener:
    def __init__(self, on_comando=None, on_confirmar=None, on_estado=None,
                 on_transcripcion=None):
        self.on_comando = on_comando
        self.on_confirmar = on_confirmar
        self.on_estado = on_estado
        self.on_transcripcion = on_transcripcion

        self._activo = False
        self._detenido = True
        self._listo = False
        self._hilo = None
        self._hilo_setup = None

        self._cola = queue.Queue()
        self._preroll = collections.deque(maxlen=MAX_CHUNKS_PREROLL)

        self._piso_ruido = 0.004
        self._nivel_ema = 0.0
        self._seg_frames: list = []
        self._seg_inicio = 0.0
        self._ultima_voz = 0.0
        self._cooldown_hasta = 0.0

        self._cfg_cache = None
        self._cfg_leida_en = 0.0
        self._forzar_activo = False

        self._tts_activo = False
        self._tts_ultimo_fin = 0.0

        self._capturando_comando = False
        self._ventana_hasta = 0.0

        self._int_frames: list = []
        self._int_ultima_voz = 0.0
        self._interrupcion_ts = 0.0

        self._lock = threading.Lock()

    # ------------------------------------------------------------------ API

    def iniciar(self, callback_progreso=None, forzar_activo: bool = False) -> None:
        with self._lock:
            if self._hilo_setup is not None and self._hilo_setup.is_alive():
                return
            if self._hilo is not None and self._hilo.is_alive():
                return
            self._detenido = False
            self._forzar_activo = bool(forzar_activo)
            self._hilo_setup = threading.Thread(
                target=self._setup_modelo_y_arranque,
                args=(callback_progreso,),
                daemon=True,
            )
            self._hilo_setup.start()

    def detener(self) -> None:
        with self._lock:
            self._detenido = True
            self._activo = False
            self._listo = False
        try:
            quitar_sink_audio(self._on_chunk)
        except Exception:
            pass
        self._emitir_estado("inactivo")

    def set_activo(self, activo: bool) -> None:
        with self._lock:
            self._activo = bool(activo)
            if not activo:
                self._capturando_comando = False
                self._seg_frames = []
        self._emitir_estado("escuchando" if activo else "inactivo")

    def esta_listo(self) -> bool:
        return self._listo and not self._detenido

    def nivel_actual(self) -> float:
        return float(self._nivel_ema)

    def notificar_tts(self, hablando: bool) -> None:
        with self._lock:
            if hablando:
                self._tts_activo = True
                self._seg_frames = []
                try:
                    self._preroll.clear()
                except Exception:
                    pass
            else:
                self._tts_activo = False
                if time.monotonic() - self._interrupcion_ts < 1.5:
                    self._tts_ultimo_fin = 0.0
                else:
                    self._tts_ultimo_fin = time.monotonic()
                self._seg_frames = []
                try:
                    self._preroll.clear()
                except Exception:
                    pass

    # ------------------------------------------------------------- internas

    def _setup_modelo_y_arranque(self, callback_progreso=None):
        try:
            precalentar_microfono()
            if not modelo_wake_ya_existe():
                self._emitir_estado("cargando_modelo")
                try:
                    descargar_modelo_wake(callback_progreso=callback_progreso)
                except ErrorDescargaModelo as e:
                    print(f"[WAKE] Modelo ligero no disponible ({e}); "
                          f"usaré el modelo completo en modo rápido.")
            with self._lock:
                if self._detenido:
                    return
                config = cargar_configuracion()
                self._activo = self._forzar_activo or bool(
                    config.get("escucha_continua_activa", True))
                self._listo = True
                registrar_sink_audio(self._on_chunk)
                if self._hilo is None or not self._hilo.is_alive():
                    self._hilo = threading.Thread(target=self._bucle, daemon=True)
                    self._hilo.start()
            self._emitir_estado("escuchando" if self._activo else "inactivo")
            print("[WAKE] Escucha continua lista.")
        except Exception as e:
            print(f"[WAKE] Fallo al iniciar escucha continua: {e}")
            self._emitir_estado("error_modelo", str(e))

    def _emitir_estado(self, estado: str, detalle: str = "") -> None:
        if self.on_estado:
            try:
                self.on_estado(estado, detalle)
            except Exception:
                pass

    def _emitir_transcripcion(self, texto: str, ratio: float, detectado: bool) -> None:
        if self.on_transcripcion:
            try:
                self.on_transcripcion(texto, ratio, detectado)
            except Exception:
                pass

    def _on_chunk(self, chunk) -> None:
        try:
            datos = np.asarray(chunk, dtype="float32").flatten()
        except Exception:
            return
        if datos.size == 0:
            return
        rms = calcular_rms(datos)
        try:
            self._nivel_ema = 0.9 * self._nivel_ema + 0.1 * rms
        except Exception:
            pass
        try:
            self._cola.put_nowait((time.monotonic(), rms, datos))
        except queue.Full:
            pass
        try:
            self._preroll.append(datos)
        except Exception:
            pass

    def _bucle(self) -> None:
        while not self._detenido:
            try:
                t_cap, rms, datos = self._cola.get(timeout=0.2)
            except queue.Empty:
                self._revisar_timeout_ventana()
                continue
            try:
                self._procesar_frame(rms, datos, t_cap)
            except Exception as e:
                print(f"[WAKE] Excepcion en worker: {e}")

    def _procesar_frame(self, rms: float, datos: np.ndarray, t_cap: float = None) -> None:
        ahora = t_cap if t_cap is not None else time.monotonic()
        if not self._activo or self._detenido:
            self._seg_frames = []
            return

        with self._lock:
            tts = self._tts_activo
            ultimo_fin_tts = self._tts_ultimo_fin
        if tts:
            self._seg_frames = []
            self._procesar_interrupcion(rms, datos, ahora)
            return
        if (ahora - ultimo_fin_tts) < COOLDOWN_TTS_SEG:
            self._seg_frames = []
            return

        if rms < self._piso_ruido * 2.0 and rms < 0.05:
            self._piso_ruido = 0.95 * self._piso_ruido + 0.05 * max(rms, 1e-4)

        _wake, _umbral, rms_minimo, _cfg = self._refrescar_cfg_cache()
        umbral = max(rms_minimo, self._piso_ruido * FACTOR_UMBRAL_RUIDO)
        hay_voz = rms >= umbral

        if ahora < self._cooldown_hasta and not self._seg_frames:
            return

        if self._capturando_comando:
            self._revisar_timeout_ventana()
            if not self._capturando_comando:
                self._seg_frames = []
                return

        finalizado = self._alimentar_segmento(hay_voz, datos, ahora)
        if finalizado is not None:
            if self._capturando_comando:
                self._finalizar_comando(finalizado)
            else:
                self._revisar_wake(finalizado)

    def _alimentar_segmento(self, hay_voz: bool, datos: np.ndarray, ahora: float):
        if not self._seg_frames:
            if not hay_voz:
                return None
            self._seg_frames = _tomar_preroll(
                list(self._preroll), int(PREROLL_SEG * SAMPLE_RATE))
            self._seg_inicio = ahora
            self._ultima_voz = ahora
        self._seg_frames.append(datos)
        if hay_voz:
            self._ultima_voz = ahora
            total = sum(len(f) for f in self._seg_frames)
            if total >= int(DURACION_MAX_SEGMENTO_SEG * SAMPLE_RATE):
                return self._cerrar_segmento()
            return None
        if (ahora - self._ultima_voz) >= SILENCIO_FIN_SEG:
            return self._cerrar_segmento()
        return None

    def _cerrar_segmento(self):
        frames = self._seg_frames
        self._seg_frames = []
        if not frames:
            return None
        try:
            audio = np.concatenate(frames, axis=0).flatten().astype("float32")
        except Exception:
            return None
        max_muestras = int(DURACION_MAX_SEGMENTO_SEG * SAMPLE_RATE)
        if len(audio) > max_muestras:
            audio = audio[-max_muestras:]
        if len(audio) < int(DURACION_MIN_SEGMENTO_SEG * SAMPLE_RATE):
            return None
        return audio

    def _requiere_dos_etapas(self, texto: str, programas) -> bool:
        """Balance velocidad/precisión.

        Frases simples (intenciones puras u apertura de programa) se quedan
        con la transcripción ligera; el texto libre o largo se re-transcribe
        con el modelo completo para escribir bien nombres y frases.
        """
        tokens = set(normalizar_texto_wake(texto).split())
        if not tokens:
            return False
        if tokens <= _VOCAB_INTENCIONES_RAPIDAS:
            return False
        texto_norm = normalizar_texto_wake(texto)
        for alias in (programas or {}):
            alias_norm = normalizar_texto_wake(alias)
            if alias_norm and alias_norm in texto_norm:
                return False
        return True

    # ------------------------------------------------- interrupción (barge-in)

    def _procesar_interrupcion(self, rms: float, datos: np.ndarray, ahora: float):
        """Mientras Zerai habla, busca voz del usuario para callarla o escucharlo."""
        hay_voz = rms >= max(RMS_INTERRUPCION, self._piso_ruido * 4.0)

        if not self._int_frames:
            if not hay_voz:
                return
            self._int_frames = [datos]
            self._int_ultima_voz = ahora
            return

        self._int_frames.append(datos)
        if hay_voz:
            self._int_ultima_voz = ahora
            total = sum(len(f) for f in self._int_frames)
            if total >= int(DURACION_MAX_INTERRUPCION_SEG * SAMPLE_RATE):
                self._evaluar_interrupcion()
            return
        if (ahora - self._int_ultima_voz) >= SILENCIO_INTERRUPCION_SEG:
            self._evaluar_interrupcion()

    def _evaluar_interrupcion(self):
        frames = self._int_frames
        self._int_frames = []
        if not frames:
            return
        try:
            audio = np.concatenate(frames, axis=0).flatten().astype("float32")
        except Exception:
            return
        if len(audio) < int(DURACION_MIN_SEGMENTO_SEG * SAMPLE_RATE):
            return
        if pico_de_audio(audio) < PICO_INTERRUPCION:
            return

        try:
            from services.voice.voice_output import texto_en_curso
            texto_tts = texto_en_curso()
        except Exception:
            texto_tts = ""

        try:
            resultado = transcribir_wake(recortar_silencios(audio))
        except Exception as e:
            print(f"[WAKE] No se pudo transcribir la interrupción: {e}")
            return
        texto = corregir_terminos_clave((resultado.get("texto") or "").strip())
        if not texto or es_transcripcion_alucinada(texto):
            return

        clase = clasificar_interrupcion(texto, texto_tts)
        if clase is None:
            return
        wake, umbral, _rms, cfg = self._leer_wake_config()
        if clase == "stop":
            print(f"[WAKE] Pedido de silencio en interrupción: {texto!r}")
            self._ejecutar_interrupcion()
            return
        # Mientras habla, lo único que puede reaccionar (además del silencio) es
        # que se diga el nombre de Zerai: corta y abre la ventana para dictar.
        # Cualquier otra cosa (eco, charla, ruido) se ignora sin escribir nada.
        h_int = buscar_wake_word(texto, wake, umbral)
        ok_int, motivo_int = aceptar_wake(h_int, resultado.get("palabras"))
        if h_int["detectado"] and ok_int:
            print(f"[WAKE] Nombre durante el habla: corto TTS y abro ventana: {texto!r}")
            self._ejecutar_interrupcion(abrir_ventana=True, wake=wake, config=cfg)
        elif h_int["detectado"]:
            print(f"[WAKE] Posible nombre durante el habla descartado "
                  f"({motivo_int}): {texto!r}")
        return

    def _ejecutar_interrupcion(self, abrir_ventana: bool = False,
                               wake: str = "", config: dict = None):
        self._interrupcion_ts = time.monotonic()
        try:
            from services.voice.voice_output import detener_habla
            detener_habla()
        except Exception as e:
            print(f"[WAKE] No se pudo detener el TTS: {e}")

        with self._lock:
            self._tts_activo = False
            self._tts_ultimo_fin = 0.0
            self._seg_frames = []
            self._int_frames = []
            try:
                self._preroll.clear()
            except Exception:
                pass
        self._cooldown_hasta = 0.0
        self._emitir_estado("interrumpido", "")

        if not abrir_ventana:
            return
        with self._lock:
            self._capturando_comando = True
            self._ventana_hasta = time.monotonic() + VENTANA_COMANDO_SEG
            self._seg_frames = []
            self._int_frames = []
        self._emitir_estado("capturando", wake)
        self._sonar_confirmacion(config or {})

    # ------------------------------------------------- wake word y comando

    def _leer_wake_config(self):
        try:
            config = cargar_configuracion()
        except Exception:
            config = {}
        nombre = (config.get("nombre_ia") or "Zerai").strip() or "Zerai"
        palabra = (config.get("palabra_activacion") or "").strip()
        wake = palabra or nombre
        sensibilidad = str(config.get("sensibilidad_wake", "media")).lower()
        umbral = UMBRALES_SENSIBILIDAD.get(sensibilidad, UMBRALES_SENSIBILIDAD["media"])
        rms_minimo = UMBRAL_RMS_SENSIBILIDAD.get(
            sensibilidad, UMBRAL_RMS_SENSIBILIDAD["media"])
        return wake, umbral, rms_minimo, config

    def _refrescar_cfg_cache(self):
        ahora = time.monotonic()
        if self._cfg_cache is None or (ahora - self._cfg_leida_en) > 2.0:
            self._cfg_cache = self._leer_wake_config()
            self._cfg_leida_en = ahora
        return self._cfg_cache

    def _revisar_wake(self, audio: np.ndarray) -> None:
        ahora = time.monotonic()
        if pico_de_audio(audio) < PICO_MINIMO_SEGMENTO:
            print("[WAKE] Segmento demasiado débil (ruido), se descarta sin transcribir.")
            self._cooldown_hasta = ahora + 0.5
            return
        try:
            resultado = transcribir_wake(recortar_silencios(audio))
        except Exception as e:
            print(f"[WAKE] No se pudo transcribir segmento: {e}")
            self._cooldown_hasta = ahora + COOLDOWN_TRAS_RUIDO_SEG
            return
        texto = (resultado.get("texto") or "").strip()
        if not texto:
            self._cooldown_hasta = ahora + 0.5
            return
        texto = corregir_terminos_clave(texto)

        pico = pico_de_audio(audio)
        confianza = confianza_promedio_palabras(resultado)
        if pico < PICO_EXENTO_CONFIANZA and confianza < CONFIANZA_MINIMA_PALABRAS:
            print(f"[WAKE] Alucinación descartada (confianza {confianza:.2f}, pico {pico:.3f}): {texto!r}")
            self._cooldown_hasta = ahora + 0.5
            return

        if es_transcripcion_alucinada(texto):
            print(f"[WAKE] Balbuceo repetitivo descartado en silencio: {texto!r}")
            self._cooldown_hasta = ahora + COOLDOWN_TRAS_RUIDO_SEG
            return

        wake_cfg, umbral_cfg, _rms_minimo, config = self._leer_wake_config()
        texto_sin_wake = quitar_wake_del_texto(texto, wake_cfg)
        if es_eco_de_tts(texto_sin_wake):
            print(f"[WAKE] Eco del propio TTS descartado: {texto!r}")
            self._cooldown_hasta = ahora + 0.5
            return

        wake, umbral = wake_cfg, umbral_cfg
        hallazgo = buscar_wake_word(texto, wake, umbral)
        self._emitir_transcripcion(texto, hallazgo.get("ratio", 0.0), hallazgo["detectado"])
        if not hallazgo["detectado"]:
            self._cooldown_hasta = ahora + COOLDOWN_TRAS_RUIDO_SEG
            return

        # Puerta anti-alucinacion: un "sera"/"cera" a mitad de frase inventada
        # no dispara; un "Zerai"/"serai" claro al inicio, si.
        aceptado, motivo_wake = aceptar_wake(hallazgo, resultado.get("palabras"))
        if not aceptado:
            print(f"[WAKE] Wake difuso descartado ({motivo_wake}): {texto!r}")
            self._cooldown_hasta = ahora + COOLDOWN_TRAS_RUIDO_SEG
            return
        fue_exacto = hallazgo.get("ratio", 0.0) >= _UMBRAL_WAKE_EXACTO

        print(f"[WAKE] Palabra '{wake}' detectada (ratio={hallazgo['ratio']}): {texto!r}")
        residuo = quitar_wake_del_texto(texto, wake).strip()

        if es_relleno(residuo):
            with self._lock:
                self._capturando_comando = True
                self._ventana_hasta = time.monotonic() + VENTANA_COMANDO_SEG
                self._seg_frames = []
            self._emitir_estado("capturando", wake)
            self._sonar_confirmacion(config)
        else:
            if es_pedido_de_silencio(residuo, wake):
                print(f"[WAKE] Pedido de silencio por voz: {residuo!r}")
                self._ejecutar_interrupcion()
                return
            if self._requiere_dos_etapas(residuo, config.get("programas", {})):
                try:
                    segundo = transcribir_segmento(
                        audio, rapido=True, con_palabras=True)
                    texto2 = corregir_terminos_clave(
                        (segundo.get("texto") or "").strip())
                    confianza2 = confianza_promedio_palabras(segundo)
                except Exception as e:
                    print(f"[WAKE] Falló la re-transcripción precisa: {e}")
                    texto2 = ""
                    confianza2 = 1.0
                if texto2 and not es_transcripcion_alucinada(texto2):
                    h2 = buscar_wake_word(texto2, wake, umbral)
                    # Si el primer hallazgo fue difuso, la etapa precisa debe
                    # confirmar el wake; si no, era un espejismo y se descarta
                    # en silencio en vez de ejecutar el texto inventado.
                    if not fue_exacto:
                        ok2, motivo2 = aceptar_wake(h2, segundo.get("palabras"))
                        if not ok2:
                            print(f"[WAKE] Segunda etapa sin wake confirmado "
                                  f"({motivo2}): {texto2!r}")
                            self._cooldown_hasta = ahora + COOLDOWN_TRAS_RUIDO_SEG
                            return
                    cmd2 = (quitar_wake_del_texto(texto2, wake).strip()
                            if h2["detectado"] and not es_relleno(
                                quitar_wake_del_texto(texto2, wake).strip())
                            else texto2)
                    if es_pedido_de_silencio(cmd2, wake):
                        print(f"[WAKE] Pedido de silencio por voz: {cmd2!r}")
                        self._ejecutar_interrupcion()
                        return
                    if (len(cmd2.split()) >= 2
                            and confianza2 < UMBRAL_CONFIANZA_DICTADO):
                        print(f"[WAKE] Dictado dudoso (confianza {confianza2:.2f}): {cmd2!r}")
                        cmd2 = f"{cmd2} {MARCADOR_DICTADO_DUDOSO}"
                    residuo = cmd2
            self._cooldown_hasta = ahora + COOLDOWN_TRAS_WAKE_SEG
            self._emitir_estado("despertado", residuo)
            if self.on_comando:
                try:
                    self.on_comando(residuo)
                except Exception as e:
                    print(f"[WAKE] Fallo callback comando: {e}")

    def _revisar_timeout_ventana(self) -> None:
        if not self._capturando_comando:
            return
        ahora = time.monotonic()
        if ahora >= self._ventana_hasta and not self._seg_frames:
            with self._lock:
                self._capturando_comando = False
            self._emitir_estado("escuchando", "timeout")
        elif ahora >= self._ventana_hasta + 4.0 and self._seg_frames:
            finalizado = self._cerrar_segmento()
            if finalizado is not None:
                self._finalizar_comando(finalizado)

    def _finalizar_comando(self, audio: np.ndarray) -> None:
        with self._lock:
            self._capturando_comando = False
        ahora = time.monotonic()
        if pico_de_audio(audio) < PICO_MINIMO_SEGMENTO:
            print("[WAKE] Comando demasiado débil (ruido), se descarta.")
            self._emitir_estado("escuchando", "debil")
            return
        self._cooldown_hasta = ahora + COOLDOWN_TRAS_WAKE_SEG
        self._emitir_estado("escuchando", "procesando")
        try:
            resultado = procesar_audio(audio)
        except Exception as e:
            print(f"[WAKE] Fallo al procesar comando: {e}")
            self._emitir_estado("escuchando", "error")
            return
        texto = (resultado.get("texto") or "").strip() if resultado else ""
        if not texto:
            self._emitir_estado("escuchando", "vacio")
            return
        texto = corregir_terminos_clave(texto)
        wake_cfg, _umbral_cfg, _rms_minimo, _config = self._leer_wake_config()
        if es_eco_de_tts(quitar_wake_del_texto(texto, wake_cfg)):
            print(f"[WAKE] Comando-eco del propio TTS descartado: {texto!r}")
            self._emitir_estado("escuchando", "eco")
            return
        if es_transcripcion_alucinada(texto):
            print(f"[WAKE] Balbuceo repetitivo descartado en silencio: {texto!r}")
            self._emitir_estado("escuchando", "alucinacion")
            return
        if es_pedido_de_silencio(texto, wake_cfg):
            print(f"[WAKE] Pedido de silencio en dictado: {texto!r}")
            self._emitir_estado("interrumpido", "")
            return
        if resultado.get("estado") == "confirmar":
            if self.on_confirmar:
                try:
                    self.on_confirmar(resultado)
                except Exception as e:
                    print(f"[WAKE] Fallo callback confirmar: {e}")
        else:
            if self.on_comando:
                try:
                    self.on_comando(texto)
                except Exception as e:
                    print(f"[WAKE] Fallo callback comando: {e}")

    @staticmethod
    def _sonar_confirmacion(config: dict) -> None:
        try:
            if not config.get("sonido_confirmacion", True):
                return
            import winsound
            winsound.Beep(880, 160)
        except Exception:
            pass
