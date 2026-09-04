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


CARPETA_DATOS_USUARIO = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME"
)
PERFIL_VOZ_RUTA = os.path.join(CARPETA_DATOS_USUARIO, "perfil_voz_usuario.npy")
SAMPLE_RATE = 16000
UMBRAL_SIMILITUD = 0.80  

PREROLL_SEGUNDOS = 1.0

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


def iniciar_grabacion() -> None:
    global _grabacion_frames, _grabacion_activa

    precalentar_microfono()  

    with _grabacion_lock:
        _grabacion_frames = list(_preroll_buffer)  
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


UMBRAL_CONFIANZA_PALABRA = 0.55  
UMBRAL_CONFIANZA_PROMEDIO = 0.45       
SILENCIO_ARTIFICIAL_SEGUNDOS = 0.35  
RAMPA_ENTRADA_SEGUNDOS = 0.05        

MAX_HOTWORDS_ACTIVOS = 6

UMBRAL_SUGERENCIA_VOCABULARIO = 0.55

UMBRAL_AMPLITUD_SOSPECHA = 0.05

REPETITION_PENALTY = 1.2
NO_REPEAT_NGRAM_SIZE = 3
HALLUCINATION_SILENCE_THRESHOLD = 2.0

_MULETILLAS_SOSPECHOSAS = {
    "y", "es", "este", "esto", "esta", "pues", "o", "ah", "eh",
    "entonces", "osea", "digo", "bueno", "vale", "bien",
    "hola", "oye", "eso", "a ver", "mira",
}

UMBRAL_PALABRA_FANTASMA = 0.25


def _quitar_nombre_ia_duplicado(texto: str, nombre_ia: str) -> str:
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
    try:
        modelo = obtener_modelo()
    except ErrorDescargaModelo:
        descargar_modelo_voz()
        modelo = obtener_modelo()

    config = cargar_configuracion()
    nombre_ia = config.get("nombre_ia", "").strip()
    vocabulario_extra_activo = config.get("vocabulario_extra_activo", True)
    vocabulario_extra = config.get("vocabulario_extra", [])[-MAX_HOTWORDS_ACTIVOS:]

    terminos_hotwords = list(vocabulario_extra) if vocabulario_extra_activo else []
    if nombre_ia and nombre_ia.lower() not in [t.lower() for t in terminos_hotwords]:
        terminos_hotwords.insert(0, nombre_ia)
    hotwords = " ".join(terminos_hotwords) if terminos_hotwords else None

    initial_prompt = None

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
            threshold=0.20,              
            min_speech_duration_ms=40,   
            min_silence_duration_ms=300,
            speech_pad_ms=450,           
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

def procesar_audio(audio: np.ndarray) -> dict:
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