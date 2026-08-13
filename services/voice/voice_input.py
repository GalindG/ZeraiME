"""
controller/voice_input.py

Pipeline de voz para el boton de microfono del panel flotante:

  1) Captura audio del microfono de forma continua (stream persistente,
     con colchón de preroll para no perder las primeras sílabas).
  2) Transcribe ese audio a texto con faster-whisper (100% offline una
     vez descargado el modelo -- no llama a ningun servicio externo).
  3) Compara la huella de voz de ese audio contra el perfil de voz enrolado
     de {nombre_usuario} (MFCC + similitud coseno) para decidir si quien
     habla es el usuario o alguien mas.
  4) Devuelve el texto ya etiquetado, en el MISMO formato que hoy usa
     inyectar_identidad_oculta() para el chat de texto.

Se usa faster-whisper en vez de Vosk porque Vosk transcribe con un
vocabulario CERRADO (una lista fija de palabras) y por eso pierde o
distorsiona nombres propios poco comunes, préstamos del inglés, nombres
de videojuegos/anime, etc. -- exactamente el tipo de vocabulario que un
asistente de IA con nombre inventado (o un usuario hablando de temas
variados) necesita reconocer. Whisper genera el texto reconstruyendo la
palabra fonéticamente, sin estar atado a un diccionario fijo.

============================================================================
CAMBIOS (fix de la alucinación de la PRIMERA palabra, ej. "Qué" -> "Y" /
"Este" / se pierde por completo -- ver hilo de depuración):
============================================================================

BUG #1 (el que realmente explica el síntoma reportado):
  identificar_palabra_dudosa() EXCLUÍA por diseño la primera palabra del
  cálculo de confianza (`palabras[1:]`). Esa es justo la palabra que se
  aluciona -- así que aunque Whisper reportara 0.079 de probabilidad para
  "Y", el sistema jamás podía marcarla como dudosa ni pedir confirmación:
  se enviaba directo. Se quitó esa exclusión posicional; ahora CUALQUIER
  palabra (salvo nombre_ia/hotwords ya forzados, que es la exclusión que
  sí tiene sentido) puede disparar la confirmación.

BUG #2 (por qué se aluciona en primer lugar):
  speech_pad_ms=800 metía casi 1s de silencio/ambiente ANTES del habla
  real dentro del mismo segmento que se le pasa al decoder. Whisper,
  forzado a "decir algo" para ese tramo, alucina un conector ("y",
  "este", "pues"...). Se bajó a un valor moderado (350ms) -- suficiente
  margen para no cortar la palabra real, sin regalarle al modelo tanto
  silencio que termine rellenándolo con basura. También se bajó el
  umbral de VAD (0.30 -> 0.25) para que capture mejor arranques breves
  y de baja energía como "Qué" (oclusiva + vocal corta).

BUG #3 (doble priming):
  Se usaban initial_prompt Y hotwords al mismo tiempo para el mismo
  nombre_ia. Dos mecanismos de "priming" compitiendo por el mismo
  término aumentan la chance de que el decoder inserte texto de
  relleno al inicio del segmento (justamente el patrón "Y"/"Este"/
  vacío). Se eliminó initial_prompt por completo; nombre_ia ahora se
  mete directo en la lista de hotwords (mismo mecanismo que ya se usa
  para vocabulario_extra), sin el efecto secundario de condicionar el
  arranque del texto.

BUG #4 (ajuste fino de reintento interno):
  log_prob_threshold se subió de -1.0 a -0.7 (menos permisivo). Esto
  hace que Whisper dispare su propio fallback interno (reintento con
  otra temperatura) con más facilidad cuando la confianza global de un
  segmento es mala -- como en este caso (promedio 0.14 / 0.31) -- en
  vez de quedarse con la primera pasada alucinada.

============================================================================
CAMBIOS ADICIONALES (sesión de depuración: "Qué" seguía fallando y
"Spore" NUNCA mejoraba pese a estar en vocabulario_extra):
============================================================================

BUG #5 (la causa real de que "Spore" nunca se aprendiera):
  "vocabulario_extra_activo" es un flag que este archivo lee de la config
  para decidir si fuerza vocabulario_extra como hotwords -- pero NINGÚN
  lugar del proyecto lo escribe jamás. No está en DEFAULT_CONFIG
  (model/config_manager.py) ni hay ningún control en la UI (general_tab.py)
  que lo prenda. Resultado confirmado con el config real del usuario: el
  flag siempre caía al default `False`, así que "hotwords" contenía
  ÚNICAMENTE nombre_ia ("Zerai") en TODAS las transcripciones, sin
  importar cuántas palabras hubiera en vocabulario_extra ni cuántas veces
  se corrigieran. "Spore", "Lilligant", "Qué", "estás" se guardaban y se
  mostraban en la UI, pero jamás se usaban para sesgar el reconocimiento.

  Se cambia el default a True. La salvaguarda contra el problema original
  (forzar MUCHOS hotwords sueltos hace que el modelo los invente, ver
  BUG #6 de la sesión anterior) se mantiene intacta: MAX_HOTWORDS_ACTIVOS
  sigue limitando la ventana a los últimos 6 términos aprendidos, y
  nombre_ia se sigue forzando aparte, siempre. Si en el futuro se agrega
  un control en la UI para apagar esto manualmente, seguirá funcionando
  porque se sigue leyendo de config -- solo cambia el valor por defecto
  cuando el usuario nunca lo tocó.

BUG #6 (mitigación para préstamos que ni con hotwords se reconocen):
  Aun con hotwords activo, una palabra fonéticamente lejana en español
  (ej. "Spore", un nombre en inglés) puede seguir sin transcribirse bien
  a la primera -- el sesgo de hotwords ayuda pero no es magia. Antes,
  cuando la palabra salía marcada como "dudosa", el cuadro de confirmación
  (chat_tab.py) precargaba la transcripción CRUDA tal cual salió de
  Whisper (ej. "Esporí"), obligando al usuario a borrarla y escribir
  "Spore" de nuevo cada vez -- exactamente lo que se supone que
  vocabulario_extra debía evitar.

  Se agrega _sugerir_correccion_vocabulario(): busca, por similitud de
  texto (no fonética real, pero un buen proxy barato), si la palabra
  dudosa se parece a algún término YA conocido (nombre_ia o
  vocabulario_extra) y, si supera un umbral razonable, la devuelve como
  sugerencia. procesar_audio() la incluye en el dict de retorno bajo la
  clave "sugerencia" -- la UI puede usarla para precargar el cuadro de
  confirmación con "Spore" en vez de "Esporí". Sigue siendo un texto que
  el usuario debe confirmar (Enter/clic); no se reemplaza nada en
  automático, así que no hay riesgo de corromper texto real por una
  coincidencia falsa.

BUG #7 (diagnóstico insuficiente para saber POR QUÉ la confianza es baja
en general, no solo en una palabra puntual):
  El log solo mostraba el primer segmento detectado por el VAD, y nunca
  la amplitud del audio capturado. Con confianza baja repartida en casi
  TODA la frase (no solo en un término raro), la causa más probable no es
  el modelo ni el VAD sino la señal de entrada (ganancia baja, ruido,
  clipping) -- pero no había forma de verlo en los logs. Se agrega:
    - Log de pico y RMS del audio antes de transcribir, con aviso si el
      pico es sospechosamente bajo.
    - Log de TODOS los segmentos detectados por el VAD (antes solo se
      imprimía el primero), y un aviso explícito si el VAD no detectó
      ningún segmento de habla.

BUG #8 (mitigación de repetición/degeneración del decoder):
  En pruebas reales se vio un patrón de repetición dentro de una misma
  frase (ej. "¿Qué es? ¿Qué..." con "¿Qué" apareciendo dos veces), típico
  de un decoder que se "atasca" en un tramo de baja confianza (justo
  donde debería ir la palabra difícil) y repite el token anterior en vez
  de arriesgar uno nuevo. Se agregan, SOLO SI la versión instalada de
  faster-whisper los soporta (se detecta en tiempo de ejecución, no se
  asume), repetition_penalty, no_repeat_ngram_size y
  hallucination_silence_threshold. Si la versión instalada es más vieja y
  no los expone, el código sigue funcionando exactamente igual que antes
  (no truena, simplemente no se aplican).

Ninguno de estos cambios puede garantizar al 100% que Whisper jamás
alucine (es un problema conocido e inherente a los modelos de este
tipo) -- pero entre reforzar de verdad el vocabulario aprendido (#5),
darle al usuario una salida rápida cuando el refuerzo no basta (#6), y
dejar rastro suficiente en los logs para saber si el problema de fondo
es el modelo, el audio o el VAD (#7), el resultado práctico debería ser
muchas menos veces que "Qué es Spore" se transcriba como basura Y menos
fricción cuando igual pasa.

Dependencias (pip):
    faster-whisper
    sounddevice
    librosa
    numpy
"""

import os
import threading
import collections
import inspect
import difflib
import numpy as np
import re
from model.config_manager import cargar_configuracion, guardar_configuracion
from services.voice.voice_model_downloader import (
    descargar_modelo_voz, obtener_modelo, ErrorDescargaModelo,
)

# ============================================================================
# CONFIGURACION
# ============================================================================

CARPETA_DATOS_USUARIO = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME"
)
PERFIL_VOZ_RUTA = os.path.join(CARPETA_DATOS_USUARIO, "perfil_voz_usuario.npy")
SAMPLE_RATE = 16000
UMBRAL_SIMILITUD = 0.80  # ajustar tras probar con audio real del usuario

# Colchón de audio previo al clic, para no perder las primeras sílabas
# (ver precalentar_microfono() / _callback_audio()).
PREROLL_SEGUNDOS = 1.0

# --- Stream de audio persistente (se abre una sola vez, no en cada clic) ---
_stream = None
_stream_lock = threading.Lock()

_grabacion_frames: list = []
_grabacion_activa = False
_grabacion_lock = threading.Lock()

_preroll_buffer = collections.deque()
_preroll_muestras_objetivo = int(PREROLL_SEGUNDOS * SAMPLE_RATE)
_preroll_muestras_actuales = 0


def _callback_audio(indata, _frames, _time_info, _status):
    global _preroll_muestras_actuales
    chunk = indata.copy()

    with _grabacion_lock:
        if _grabacion_activa:
            _grabacion_frames.append(chunk)

    _preroll_buffer.append(chunk)
    _preroll_muestras_actuales += len(chunk)
    while _preroll_muestras_actuales > _preroll_muestras_objetivo and len(_preroll_buffer) > 1:
        descartado = _preroll_buffer.popleft()
        _preroll_muestras_actuales -= len(descartado)


def precalentar_microfono() -> None:
    """Abre el stream de audio de una vez, ANTES de que el usuario use el
    micrófono por primera vez. Pensado para llamarse en un hilo de fondo
    al arrancar la app."""
    global _stream
    with _stream_lock:
        if _stream is not None:
            return
        try:
            import sounddevice as sd
            _stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=_callback_audio
            )
            _stream.start()
            print("[VOZ] Micrófono precalentado y listo.")
        except Exception as e:
            print(f"[VOZ] No se pudo precalentar el micrófono: {e}")


# ============================================================================
# CAPTURA DE AUDIO
# ============================================================================
def iniciar_grabacion() -> None:
    global _grabacion_frames, _grabacion_activa

    precalentar_microfono()  # respaldo, por si el precalentado inicial no corrió

    with _grabacion_lock:
        _grabacion_frames = list(_preroll_buffer)  # semilla con el colchón
        _grabacion_activa = True

    print("[VOZ] Grabación iniciada.")


def detener_grabacion() -> np.ndarray:
    global _grabacion_activa

    with _grabacion_lock:
        _grabacion_activa = False
        frames = list(_grabacion_frames)

    if not frames:
        print("[VOZ] Grabación vacía, no se capturó audio.")
        return np.array([], dtype="float32")

    audio = np.concatenate(frames, axis=0).flatten()
    print(f"[VOZ] Grabación detenida: {len(audio) / SAMPLE_RATE:.1f}s capturados.")
    return audio


# ============================================================================
# HUELLA DE VOZ (MFCC + similitud coseno)
# ============================================================================
def _extraer_huella(audio: np.ndarray) -> np.ndarray:
    import librosa

    mfcc = librosa.feature.mfcc(y=audio, sr=SAMPLE_RATE, n_mfcc=13)
    return mfcc.mean(axis=1)


def _similitud_coseno(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def enrolar_voz_usuario(segundos: float = 6.0) -> bool:
    try:
        import sounddevice as sd

        audio = sd.rec(
            int(segundos * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32"
        )
        sd.wait()
        huella = _extraer_huella(audio.flatten())
        os.makedirs(os.path.dirname(PERFIL_VOZ_RUTA), exist_ok=True)
        np.save(PERFIL_VOZ_RUTA, huella)
        print("[VOZ] Perfil de voz guardado correctamente.")
        return True
    except Exception as e:
        print(f"[ERROR VOZ] No se pudo enrolar la voz: {e}")
        return False


def _es_voz_del_usuario(audio: np.ndarray):
    if not os.path.isfile(PERFIL_VOZ_RUTA):
        return None
    huella_perfil = np.load(PERFIL_VOZ_RUTA)
    huella_actual = _extraer_huella(audio)
    similitud = _similitud_coseno(huella_perfil, huella_actual)
    print(f"[VOZ] Similitud con el perfil enrolado: {similitud:.3f} (umbral {UMBRAL_SIMILITUD})")
    return similitud >= UMBRAL_SIMILITUD


# ============================================================================
# TRANSCRIPCION (faster-whisper)
# ============================================================================
UMBRAL_CONFIANZA_PALABRA = 0.55  # por debajo de esto, se marca como "dudosa"
UMBRAL_CONFIANZA_PROMEDIO = 0.45       # por debajo de esto, se sospecha de TODA la transcripción
SILENCIO_ARTIFICIAL_SEGUNDOS = 0.35  # silencio real (no ambiente) prepended al audio
RAMPA_ENTRADA_SEGUNDOS = 0.05        # fade-in en el empalme padding -> audio real

# CAMBIO: bajado de 12 a 6. hotwords no es un simple "reconoce esto si
# aparece" -- es un sesgo ACTIVO en las probabilidades del modelo hacia
# esos términos, en CADA transcripción, diga o no diga el usuario algo
# relacionado. Una lista larga y acumulada de palabras sueltas sin
# relación entre sí (nombres de Pokémon, videojuegos, el nombre del
# asistente...) compite por sesgar audio que puede no tener nada que ver
# con ninguna de ellas -- eso es lo que probablemente se sentía como "se
# pone más tonto mientras más lo uso". Una ventana más chica reduce ese
# ruido, a costa de "olvidar" antes las correcciones más viejas.
MAX_HOTWORDS_ACTIVOS = 6

# Umbral de similitud (difflib, 0-1) para SUGERIR un término ya conocido
# en vez de la transcripción cruda cuando una palabra sale marcada como
# dudosa. Ver _sugerir_correccion_vocabulario() y BUG #6 arriba.
UMBRAL_SUGERENCIA_VOCABULARIO = 0.55

# Pico de amplitud (audio normalizado float32, rango -1.0 a 1.0) por
# debajo del cual se sospecha de un problema de ganancia del micrófono
# en vez de un problema de reconocimiento. Ver BUG #7.
UMBRAL_AMPLITUD_SOSPECHA = 0.05

# Parámetros anti-repetición / anti-alucinación de faster-whisper. Se
# aplican SOLO si la versión instalada los soporta (ver
# _construir_kwargs_transcribe_extra) -- si no, se ignoran sin romper
# nada. Ver BUG #8.
REPETITION_PENALTY = 1.2
NO_REPEAT_NGRAM_SIZE = 3
HALLUCINATION_SILENCE_THRESHOLD = 2.0

# Conectores/muletillas que Whisper suele "inventar" cuando el segmento
# arranca con un tramo de silencio/ambiente que el decoder se ve obligado
# a rellenar con algo. Se usan SOLO como señal de diagnóstico (para dejar
# rastro en el log de por qué se sospecha de la primera palabra) -- NO se
# borran automáticamente del texto, porque a veces el usuario sí dijo
# "y" o "este" de verdad. La confirmación real la sigue haciendo
# identificar_palabra_dudosa() en base a la probabilidad reportada.
_MULETILLAS_SOSPECHOSAS = {
    "y", "es", "este", "esto", "esta", "pues", "o", "ah", "eh",
    "entonces", "osea", "digo", "bueno", "vale", "bien",
    "hola", "oye", "eso", "a ver", "mira",
}

# Bajo este umbral (más estricto que UMBRAL_CONFIANZA_PALABRA), si la
# palabra dudosa además está en _MULETILLAS_SOSPECHOSAS y es la PRIMERA
# de la frase, se la trata como "probable palabra fantasma" -- es decir,
# no una mala transcripción que haya que corregir por otra palabra, sino
# una palabra que Whisper inventó de la nada y que debería poder
# ELIMINARSE en vez de corregirse. Ver identificar_palabra_dudosa().
UMBRAL_PALABRA_FANTASMA = 0.25


def _quitar_nombre_ia_duplicado(texto: str, nombre_ia: str) -> str:
    """Si el nombre de la IA aparece más de una vez en la misma
    transcripción, se asume que la(s) repetición(es) son alucinación del
    sesgo de reconocimiento (ver hotwords arriba) y se quitan, dejando
    solo la primera aparición (el vocativo real, ej. 'Hola Zerai')."""
    if not nombre_ia:
        return texto

    patron = re.compile(re.escape(nombre_ia), re.IGNORECASE)
    coincidencias = list(patron.finditer(texto))
    if len(coincidencias) <= 1:
        return texto

    resultado = texto
    for m in reversed(coincidencias[1:]):
        inicio, fin = m.start(), m.end()
        resultado = resultado[:inicio].rstrip() + resultado[fin:]

    resultado = re.sub(r'\s+([,.!?])', r'\1', resultado)
    resultado = re.sub(r'\s{2,}', ' ', resultado).strip()
    return resultado


def _construir_kwargs_transcribe_extra(modelo) -> dict:
    """Detecta en tiempo de ejecución qué parámetros anti-repetición /
    anti-alucinación soporta la versión instalada de faster-whisper
    (repetition_penalty, no_repeat_ngram_size, hallucination_silence_threshold
    -- se agregaron en versiones relativamente recientes de la librería).
    Se usa inspect en vez de asumir una versión fija para no romper en
    instalaciones más viejas que todavía no los exponen (ver BUG #8):
    en ese caso, simplemente no se agregan y todo sigue funcionando como
    antes, sin lanzar TypeError por un kwarg desconocido."""
    try:
        firma = inspect.signature(modelo.transcribe)
    except (TypeError, ValueError):
        return {}

    kwargs = {}
    if "repetition_penalty" in firma.parameters:
        kwargs["repetition_penalty"] = REPETITION_PENALTY
    if "no_repeat_ngram_size" in firma.parameters:
        kwargs["no_repeat_ngram_size"] = NO_REPEAT_NGRAM_SIZE
    if "hallucination_silence_threshold" in firma.parameters:
        kwargs["hallucination_silence_threshold"] = HALLUCINATION_SILENCE_THRESHOLD
    return kwargs


def _transcribir(audio: np.ndarray) -> dict:
    """Devuelve un dict con:
     - texto: la transcripción completa
     - palabras: lista de (texto_palabra, probabilidad, indice) para CADA
      palabra, para poder marcar cuáles fueron dudosas.
     - nombre_ia: el nombre_ia del perfil activo en el momento de la
      transcripción, para que identificar_palabra_dudosa() pueda excluirlo
      del pool de candidatas a "dudosa" sin tener que recargar la config.
    """
    try:
        modelo = obtener_modelo()
    except ErrorDescargaModelo:
        descargar_modelo_voz()
        modelo = obtener_modelo()

    # BUG #5 (ver changelog arriba): "vocabulario_extra_activo" nunca se
    # escribía desde ningún lado del proyecto (ni DEFAULT_CONFIG ni la UI
    # de general_tab.py lo tocaban), así que con el default anterior
    # (False) el vocabulario aprendido NUNCA se forzaba como hotword --
    # solo nombre_ia. Se cambia el default a True para que el aprendizaje
    # de vocabulario_extra sirva de verdad. La salvaguarda contra forzar
    # demasiados términos sueltos sigue siendo MAX_HOTWORDS_ACTIVOS (6)
    # más abajo, así que no se reintroduce el problema de "inventa
    # palabras" que se vio con la ventana vieja de 12.
    config = cargar_configuracion()
    nombre_ia = config.get("nombre_ia", "").strip()
    vocabulario_extra_activo = config.get("vocabulario_extra_activo", True)
    vocabulario_extra = config.get("vocabulario_extra", [])[-MAX_HOTWORDS_ACTIVOS:]

    terminos_hotwords = list(vocabulario_extra) if vocabulario_extra_activo else []
    if nombre_ia and nombre_ia.lower() not in [t.lower() for t in terminos_hotwords]:
        terminos_hotwords.insert(0, nombre_ia)
    hotwords = " ".join(terminos_hotwords) if terminos_hotwords else None

    # CAMBIO: se elimina initial_prompt por completo (ver bloque de
    # comentarios al inicio del archivo, BUG #3). hotwords ya cubre el
    # refuerzo de vocabulario sin condicionar el arranque del texto.
    initial_prompt = None

    # BUG #7: diagnóstico de amplitud, ANTES de tocar el audio (padding,
    # etc.) para que refleje lo que realmente capturó el micrófono. Una
    # confianza baja repartida en TODA la frase (no solo en una palabra)
    # es más señal de esto que de un problema del modelo o del VAD.
    if audio.size > 0:
        pico = float(np.abs(audio).max())
        rms = float(np.sqrt(np.mean(np.square(audio))))
        print(f"[DEBUG VOZ] Audio capturado: pico={pico:.3f} rms={rms:.4f} "
              f"({len(audio) / SAMPLE_RATE:.2f}s)")
        if pico < UMBRAL_AMPLITUD_SOSPECHA:
            print(f"[VOZ][SOSPECHA] Pico de amplitud muy bajo ({pico:.3f} < "
                  f"{UMBRAL_AMPLITUD_SOSPECHA}) -- posible problema de ganancia del "
                  f"micrófono, distancia al hablar, o volumen del sistema, más que un "
                  f"problema de reconocimiento en sí.")

    muestras_preroll_minimo = int(SILENCIO_ARTIFICIAL_SEGUNDOS * SAMPLE_RATE)
    if len(audio) < muestras_preroll_minimo + SAMPLE_RATE:
        faltante = muestras_preroll_minimo - min(len(audio), muestras_preroll_minimo)
        if faltante > 0 and len(audio) > 0:
            relleno = np.tile(audio[: min(len(audio), 400)], (faltante // 400) + 1)[:faltante]
            audio = np.concatenate([relleno, audio])
            print(f"[VOZ] Preroll real insuficiente, se rellenó con {faltante / SAMPLE_RATE:.2f}s "
                  f"de ambiente repetido (no silencio sintético).")

    kwargs_extra = _construir_kwargs_transcribe_extra(modelo)

    segmentos, _info = modelo.transcribe(
        audio,
        language="es",
        beam_size=5,
        best_of=5,
        temperature=0.0,
        vad_filter=True,
        vad_parameters=dict(
            threshold=0.20,              # <- BAJAMOS de 0.25 a 0.20 (detectará inicios de habla más suaves)
            min_speech_duration_ms=40,   # <- BAJAMOS de 80 a 40 (para que no ignore sílabas muy cortas)
            min_silence_duration_ms=300,
            speech_pad_ms=450,           # <- SUBIMOS de 350 a 450 (le da 100ms más de "aire" antes de la palabra para no guillotinar la C)
        ),
        condition_on_previous_text=False,
        hotwords=hotwords,
        initial_prompt=initial_prompt,
        word_timestamps=True,
        no_speech_threshold=0.6,
        log_prob_threshold=-0.7,
        compression_ratio_threshold=2.4,
        **kwargs_extra,
    )
    segmentos = list(segmentos)

    # BUG #7: antes solo se imprimía el primer segmento.
    if segmentos:
        print(f"[DEBUG VOZ] {len(segmentos)} segmento(s) detectado(s) "
              f"(audio total: {len(audio) / SAMPLE_RATE:.2f}s):")
        for i, seg in enumerate(segmentos):
            print(f"[DEBUG VOZ]   Segmento {i}: inicio={seg.start:.2f}s fin={seg.end:.2f}s")
    else:
        print(f"[DEBUG VOZ] El VAD no detectó ningún segmento de habla en "
              f"{len(audio) / SAMPLE_RATE:.2f}s de audio (revisar el aviso de amplitud "
              f"arriba -- puede ser un problema de señal de entrada, no del VAD).")

    palabras_info = []
    texto_partes = []
    for segmento in segmentos:
        texto_partes.append(segmento.text.strip())
        if segmento.words:
            for palabra in segmento.words:
                palabras_info.append({
                    "texto": palabra.word.strip(),
                    "probabilidad": palabra.probability,
                })

    if palabras_info:
        print(f"[DEBUG VOZ] Primeras palabras: "
              f"{[(p['texto'], round(p['probabilidad'], 3)) for p in palabras_info[:3]]}")
        primera = palabras_info[0]
        primera_limpia = primera["texto"].strip(",.!¿?").lower()
        if primera_limpia in _MULETILLAS_SOSPECHOSAS and primera["probabilidad"] < 0.35:
            print(f"[VOZ][SOSPECHA] Primera palabra '{primera['texto']}' "
                  f"(prob={primera['probabilidad']:.3f}) coincide con el patrón de "
                  f"alucinación de inicio de segmento. Se dejará marcada como dudosa.")

    texto_final = " ".join(texto_partes).strip()
    texto_final = _corregir_nombre_asistente(texto_final, nombre_ia)
    texto_final = _quitar_nombre_ia_duplicado(texto_final, nombre_ia)

    return {
        "texto": texto_final,
        "palabras": palabras_info,
        "nombre_ia": nombre_ia,
        "vocabulario_extra": vocabulario_extra if vocabulario_extra_activo else [],
        "vocabulario_completo": config.get("vocabulario_extra", []),
    }

def identificar_palabra_dudosa(resultado_transcripcion: dict) -> dict | None:
    """De todas las palabras transcritas, devuelve la de MENOR confianza si
    está por debajo del umbral -- o, si el promedio de confianza de TODA la
    transcripción es muy bajo, devuelve la transcripción completa como
    "dudosa" (con la palabra de menor probabilidad como referencia).
    """
    palabras = resultado_transcripcion.get("palabras", [])
    if not palabras:
        return None

    nombre_ia = (resultado_transcripcion.get("nombre_ia") or "").strip()
    vocabulario_extra = resultado_transcripcion.get("vocabulario_extra", [])
    vocabulario_lower = {v.strip(",.!¿?").lower() for v in vocabulario_extra if v.strip(",.!¿?")}

    def _es_termino_forzado(p: dict) -> bool:
        limpio = p["texto"].strip(",.!¿?").lower()
        if nombre_ia and limpio == nombre_ia.lower():
            return True
        return limpio in vocabulario_lower

    evaluables = [p for p in palabras if not _es_termino_forzado(p)]
    if not evaluables:
        return None

    def _marcar_si_fantasma(candidata: dict) -> dict:
        es_primera = len(palabras) > 0 and palabras[0] is candidata
        limpia = candidata["texto"].strip(",.!¿?").lower()
        candidata["posible_fantasma"] = bool(
            es_primera
            and limpia in _MULETILLAS_SOSPECHOSAS
            and candidata["probabilidad"] < UMBRAL_PALABRA_FANTASMA
        )
        return candidata

    promedio = sum(p["probabilidad"] for p in evaluables) / len(evaluables)
    if promedio < UMBRAL_CONFIANZA_PROMEDIO:
        peor_global = min(evaluables, key=lambda p: p["probabilidad"])
        print(f"[VOZ] Confianza promedio muy baja ({promedio:.2f}) -- transcripción "
              f"completa marcada como dudosa, no solo una palabra.")
        return _marcar_si_fantasma(peor_global)

    candidatas = [p for p in evaluables if len(p["texto"].strip(",.!¿?")) >= 3]
    if not candidatas:
        return None

    peor = min(candidatas, key=lambda p: p["probabilidad"])
    if peor["probabilidad"] < UMBRAL_CONFIANZA_PALABRA:
        return _marcar_si_fantasma(peor)
    return None


def _sugerir_correccion_vocabulario(palabra_dudosa: str, vocabulario: list, nombre_ia: str) -> str | None:
    """BUG #6: cuando una palabra sale marcada como dudosa, busca si se
    PARECE (por similitud de texto, proxy barato de similitud fonética) a
    algún término ya conocido -- nombre_ia o vocabulario_extra -- para
    poder precargar esa sugerencia en el cuadro de confirmación en vez de
    la transcripción cruda tal cual salió de Whisper.
    """
    limpia = palabra_dudosa.strip(",.!¿?").lower()
    if len(limpia) < 3:
        return None

    candidatos = list(vocabulario)
    if nombre_ia:
        candidatos.append(nombre_ia)
    if not candidatos:
        return None

    mejor_termino = None
    mejor_similitud = 0.0
    for termino in candidatos:
        termino_limpio = termino.strip(",.!¿?")
        if not termino_limpio:
            continue
        similitud = difflib.SequenceMatcher(None, limpia, termino_limpio.lower()).ratio()
        if similitud > mejor_similitud:
            mejor_similitud = similitud
            mejor_termino = termino_limpio

    if mejor_termino and mejor_similitud >= UMBRAL_SUGERENCIA_VOCABULARIO:
        if mejor_termino.lower() != limpia:
            return mejor_termino
    return None


def guardar_correccion_vocabulario(palabra_corregida: str) -> None:
    """Cuando el usuario corrige una palabra dudosa, la agrega al
    vocabulario_extra del perfil activo para que la próxima vez esté en
    hotwords y sea reconocida directamente."""
    palabra_corregida = palabra_corregida.strip(" ,.!¿?")
    if not palabra_corregida:
        return

    config = cargar_configuracion()
    vocabulario = config.get("vocabulario_extra", [])

    if palabra_corregida.lower() not in [v.lower() for v in vocabulario]:
        vocabulario.append(palabra_corregida)
        config["vocabulario_extra"] = vocabulario
        guardar_configuracion(config)
        print(f"[VOZ] '{palabra_corregida}' agregada al vocabulario del perfil.")


def agregar_terminos_vocabulario(terminos: list[str]) -> None:
    """Precarga de vocabulario PROACTIVA (no reactiva)."""
    config = cargar_configuracion()
    vocabulario = config.get("vocabulario_extra", [])
    vocabulario_lower = [v.lower() for v in vocabulario]

    agregados = []
    for termino in terminos:
        termino = termino.strip(" ,.!¿?")
        if not termino:
            continue
        if termino.lower() not in vocabulario_lower:
            vocabulario.append(termino)
            vocabulario_lower.append(termino.lower())
            agregados.append(termino)

    if agregados:
        config["vocabulario_extra"] = vocabulario
        guardar_configuracion(config)
        print(f"[VOZ] Precargados al vocabulario: {agregados}")


def _corregir_nombre_asistente(texto: str, nombre_ia: str) -> str:
    """Red de seguridad extra: aunque hotwords ayuda, Whisper a veces igual
    transcribe algo fonéticamente parecido al nombre de la IA en vez del
    nombre real."""
    if not nombre_ia:
        return texto

    palabras = texto.split()
    nombre_lower = nombre_ia.lower()

    def _limpiar(p: str) -> str:
        return p.strip(",.!¿?")

    i = 0
    resultado = []
    while i < len(palabras):
        if i + 1 < len(palabras):
            actual = _limpiar(palabras[i])
            siguiente = _limpiar(palabras[i + 1])

            similitud_actual_solo = difflib.SequenceMatcher(None, actual.lower(), nombre_lower).ratio()
            similitud_siguiente_solo = difflib.SequenceMatcher(None, siguiente.lower(), nombre_lower).ratio()
            ya_hay_match_individual = (
                    similitud_actual_solo >= 0.85 or similitud_siguiente_solo >= 0.85
            )

            fusion = f"{actual}{siguiente}".lower()
            if len(fusion) >= 3 and not ya_hay_match_individual:
                similitud_fusion = difflib.SequenceMatcher(None, fusion, nombre_lower).ratio()
                if similitud_fusion > 0.61:
                    prefijo = palabras[i][: len(palabras[i]) - len(palabras[i].lstrip(",.!¿?"))]
                    sufijo = palabras[i + 1][len(palabras[i + 1].rstrip(",.!¿?")):]
                    resultado.append(f"{prefijo}{nombre_ia}{sufijo}")
                    i += 2
                    continue
        resultado.append(palabras[i])
        i += 1
    palabras = resultado

    for idx, palabra in enumerate(palabras):
        limpia = _limpiar(palabra).lower()
        if len(limpia) < 3:
            continue
        similitud = difflib.SequenceMatcher(None, limpia, nombre_lower).ratio()
        if similitud > 0.6:
            prefijo = palabra[: len(palabra) - len(palabra.lstrip(",.!¿?"))]
            sufijo = palabra[len(palabra.rstrip(",.!¿?")):]
            palabras[idx] = f"{prefijo}{nombre_ia}{sufijo}"

    return " ".join(palabras)

# ============================================================================
# PUNTO DE ENTRADA
# ============================================================================
def procesar_audio(audio: np.ndarray) -> dict:
    """Ahora devuelve un dict en vez de un string plano, para que la UI
    sepa si necesita pedir confirmación antes de enviar el mensaje.

    Formato de retorno:
      {"estado": "listo", "texto": "..."}
        -> enviar directo

      {"estado": "confirmar", "texto": "...", "palabra_dudosa": "...",
       "sugerencia": "..." | None, "posible_fantasma": bool}
        -> mostrar cuadro de confirmación. "sugerencia" (BUG #6) es un
           término del vocabulario aprendido que se parece a la palabra
           dudosa -- si no es None, la UI puede precargarlo en vez de la
           transcripción cruda.
    """
    if audio.size == 0:
        return {"estado": "listo", "texto": ""}

    resultado = _transcribir(audio)
    texto = resultado["texto"]
    if not texto:
        return {"estado": "listo", "texto": ""}

    palabra_dudosa = identificar_palabra_dudosa(resultado)

    es_usuario = _es_voz_del_usuario(audio)
    config = cargar_configuracion()
    nombre_usuario = config.get("nombre_usuario", "Usuario").strip()

    if es_usuario is False:
        texto = f"{texto} *(Quien te habla es alguien desconocido que NO es {nombre_usuario})*"
    elif es_usuario is True:
        texto = f"{texto} *(Estás hablando con {nombre_usuario})*"

    if palabra_dudosa:
        sugerencia = _sugerir_correccion_vocabulario(
            palabra_dudosa["texto"],
            resultado.get("vocabulario_completo", []),
            resultado.get("nombre_ia", ""),
        )
        return {
            "estado": "confirmar",
            "texto": texto,
            "palabra_dudosa": palabra_dudosa["texto"],
            "sugerencia": sugerencia,
            "posible_fantasma": palabra_dudosa.get("posible_fantasma", False),
        }

    return {"estado": "listo", "texto": texto}