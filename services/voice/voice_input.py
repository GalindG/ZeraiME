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

CLAVES_COMANDO = (
    "hora", "horas", "clima", "fecha", "temperatura", "tiempo", "cronometro",
    "timer", "recordatorio", "limpia", "borra", "olvida", "abre", "cierra",
    "sube", "baja", "volumen", "brillo", "bateria",
)

_MAPA_SIN_H = {}
for _clave in CLAVES_COMANDO:
    if _clave.startswith("h"):
        _MAPA_SIN_H[_clave[1:]] = _clave

MARCADOR_DICTADO_DUDOSO = "*(dictado dudoso)*"


def separar_marcador_dictado(texto: str):
    """Quita el marcador de dictado dudoso y devuelve (texto_limpio, dudoso)."""
    if not texto:
        return "", False
    if MARCADOR_DICTADO_DUDOSO not in texto:
        return texto, False
    return texto.replace(MARCADOR_DICTADO_DUDOSO, "").strip(), True

PREROLL_SEGUNDOS = 1.0

_stream = None
_stream_lock = threading.Lock()
_stream_device = None
_stream_nombre = "Predeterminado del sistema"
_stream_samplerate = SAMPLE_RATE

_grabacion_frames: list = []
_grabacion_activa = False
_grabacion_lock = threading.Lock()

_preroll_buffer = collections.deque()
_preroll_muestras_objetivo = int(PREROLL_SEGUNDOS * SAMPLE_RATE)
_preroll_muestras_actuales = 0

_sinks_audio: list = []
_sinks_lock = threading.Lock()

_transcribe_lock = threading.Lock()


def registrar_sink_audio(funcion) -> None:
    with _sinks_lock:
        if funcion not in _sinks_audio:
            _sinks_audio.append(funcion)


def quitar_sink_audio(funcion) -> None:
    with _sinks_lock:
        if funcion in _sinks_audio:
            _sinks_audio.remove(funcion)


def _callback_audio(indata, _frames, _time_info, _status):
    global _preroll_muestras_actuales
    crudo = indata.copy()
    if _stream_samplerate != SAMPLE_RATE and crudo.size:
        mono = crudo[:, 0] if crudo.ndim > 1 else crudo
        salida = max(1, int(round(len(mono) * SAMPLE_RATE / _stream_samplerate)))
        origen = np.arange(len(mono), dtype="float32")
        destino = np.linspace(0, len(mono) - 1, salida, dtype="float32")
        chunk = np.interp(destino, origen, mono).astype("float32").reshape(-1, 1)
    else:
        chunk = crudo

    with _grabacion_lock:
        if _grabacion_activa:
            _grabacion_frames.append(chunk)

    _preroll_buffer.append(chunk)
    _preroll_muestras_actuales += len(chunk)
    while _preroll_muestras_actuales > _preroll_muestras_objetivo and len(_preroll_buffer) > 1:
        descartado = _preroll_buffer.popleft()
        _preroll_muestras_actuales -= len(descartado)

    with _sinks_lock:
        sinks = list(_sinks_audio)
    for sink in sinks:
        try:
            sink(chunk)
        except Exception:
            pass


def _arrancar_stream(sd, device):
    global _stream_samplerate
    stream, rate = _abrir_stream(sd, device)
    _stream_samplerate = rate
    stream.start()
    return stream, rate


def precalentar_microfono() -> None:
    global _stream, _stream_device, _stream_nombre, _stream_samplerate
    with _stream_lock:
        if _stream is not None:
            return
        objetivo = resolver_dispositivo()
        nombre_objetivo = _nombre_dispositivo(objetivo)
        try:
            import sounddevice as sd
            stream, rate = _arrancar_stream(sd, objetivo)
            _stream = stream
            _stream_device = objetivo
            _stream_nombre = nombre_objetivo
            print(f"[VOZ] Micrófono listo: {nombre_objetivo} ({rate} Hz).")
        except Exception as e:
            print(f"[VOZ] No se pudo abrir '{nombre_objetivo}': {e}")
            if objetivo is not None:
                try:
                    import sounddevice as sd
                    stream, rate = _arrancar_stream(sd, None)
                    _stream = stream
                    _stream_device = None
                    _stream_nombre = "Predeterminado del sistema"
                    print(f"[VOZ] Se usó el micrófono predeterminado del sistema ({rate} Hz).")
                except Exception as e2:
                    _stream = None
                    print(f"[VOZ] No se pudo precalentar el micrófono: {e2}")


def _abrir_stream(sd, device):
    candidatos = []
    try:
        info = sd.query_devices(device)
        nativo = int(round(float(info.get("default_samplerate") or 0)))
        if nativo > 0:
            candidatos.append(nativo)
    except Exception:
        pass
    if SAMPLE_RATE not in candidatos:
        candidatos.append(SAMPLE_RATE)
    ultimo_error = None
    for rate in candidatos:
        kwargs = dict(
            samplerate=rate, channels=1, dtype="float32", callback=_callback_audio
        )
        if device is not None:
            kwargs["device"] = device
        try:
            stream = sd.InputStream(**kwargs)
            return stream, rate
        except Exception as exc:
            ultimo_error = exc
    raise ultimo_error or RuntimeError("No hay una frecuencia válida para el micrófono.")


def _nombre_dispositivo(indice) -> str:
    if indice is None:
        return "Predeterminado del sistema"
    for d in listar_microfonos():
        if d["indice"] == indice:
            return d["nombre"]
    return f"Dispositivo {indice}"


def dispositivo_en_uso() -> dict:
    return {"indice": _stream_device, "nombre": _stream_nombre}


def nombre_entrada_predeterminada() -> str:
    try:
        import sounddevice as sd
        try:
            idx = sd.default.device[0]
        except Exception:
            idx = None
        if idx is not None:
            info = sd.query_devices(idx)
        else:
            info = sd.query_devices(kind="input")
        return str(info.get("name", ""))
    except Exception:
        return ""


def reiniciar_microfono() -> dict:
    global _stream, _stream_samplerate, _preroll_muestras_actuales
    with _stream_lock:
        viejo = _stream
        _stream = None
    _stream_samplerate = SAMPLE_RATE
    if viejo is not None:
        try:
            viejo.stop()
        except Exception:
            pass
        try:
            viejo.close()
        except Exception:
            pass
    with _grabacion_lock:
        _grabacion_frames.clear()
    _preroll_buffer.clear()
    _preroll_muestras_actuales = 0
    precalentar_microfono()
    return dispositivo_en_uso()


_ORDEN_API_PREFERIDA = ("wasapi", "directsound", "wdm-ks", "mme")


def _rango_api(nombre_api: str) -> int:
    bajo = (nombre_api or "").lower()
    for i, clave in enumerate(_ORDEN_API_PREFERIDA):
        if clave in bajo:
            return i
    return len(_ORDEN_API_PREFERIDA)


def _es_truncado_mme(nombre: str, api: str) -> bool:
    return "mme" in (api or "").lower() and len(nombre) >= 31


def _filtrar_y_dedup(dispositivos) -> list:
    resultado = []
    for i, d in enumerate(dispositivos or []):
        try:
            nombre = re.sub(r"\s+", " ", str(d.get("name", ""))).strip()
            canales = int(d.get("max_input_channels", 0) or 0)
            api = str(d.get("api", "") or "")
        except Exception:
            continue
        if canales <= 0 or not nombre:
            continue
        bajo = nombre.lower()
        if "sound mapper" in bajo or "primary sound capture" in bajo:
            continue
        # WDM-KS abre pero PortAudio falla con "Blocking API not supported";
        # ademas crea duplicados "Varios microfonos 1 ()" que no capturan.
        if "wdm-ks" in (api or "").lower() or "wdm ks" in (api or "").lower():
            continue
        norma = re.sub(r"\s+", " ", bajo)
        entrada = {"indice": i, "nombre": nombre, "canales": canales,
                   "_norma": norma, "_api": api, "_rango": _rango_api(api)}

        gemelo = None
        for existente in resultado:
            o_norma = existente["_norma"]
            if norma == o_norma:
                gemelo = existente
                break
            if _es_truncado_mme(nombre, api) and o_norma.startswith(norma):
                gemelo = existente
                break
            if _es_truncado_mme(existente["nombre"], existente["_api"]) \
                    and norma.startswith(o_norma):
                gemelo = existente
                break

        if gemelo is None:
            resultado.append(entrada)
        elif len(nombre) > len(gemelo["nombre"]) or entrada["_rango"] < gemelo["_rango"]:
            gemelo.update(entrada)

    for r in resultado:
        r.pop("_norma", None)
        r.pop("_api", None)
        r.pop("_rango", None)
    return resultado


def listar_microfonos() -> list:
    try:
        import sounddevice as sd
        dispositivos = list(sd.query_devices())
        try:
            nombres_api = [h.get("name", "") for h in sd.query_hostapis()]
        except Exception:
            nombres_api = []
        for d in dispositivos:
            try:
                d["api"] = nombres_api[d["hostapi"]]
            except Exception:
                d["api"] = ""
    except Exception as e:
        print(f"[VOZ] No se pudieron listar micrófonos: {e}")
        return []
    return _filtrar_y_dedup(dispositivos)


def resolver_dispositivo(config=None, disponibles=None):
    try:
        cfg = config if isinstance(config, dict) else cargar_configuracion()
    except Exception:
        cfg = {}
    nombre = str(cfg.get("microfono_nombre") or "").strip().lower()
    try:
        valor = cfg.get("microfono_dispositivo", None)
        idx_cfg = None if valor is None or valor == "" else int(valor)
    except Exception:
        idx_cfg = None
    if disponibles is None:
        try:
            disponibles = listar_microfonos()
        except Exception:
            disponibles = []
    if nombre:
        for d in disponibles or []:
            try:
                if str(d.get("nombre", "")).strip().lower() == nombre:
                    return d["indice"]
            except Exception:
                continue
    if idx_cfg is not None:
        for d in disponibles or []:
            try:
                if int(d.get("indice")) == idx_cfg:
                    return d["indice"]
            except Exception:
                continue
    return None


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


def grabar_muestra(segundos: float = 4.0) -> np.ndarray:
    try:
        import time
        precalentar_microfono()
        iniciar_grabacion()
        time.sleep(max(0.2, float(segundos)))
        audio = detener_grabacion()
        objetivo = int(float(segundos) * SAMPLE_RATE)
        if len(audio) > objetivo:
            audio = audio[-objetivo:]
        return np.asarray(audio, dtype="float32").flatten()
    except Exception as e:
        print(f"[VOZ] No se pudo grabar la muestra: {e}")
        return np.array([], dtype="float32")


def enrolar_voz_usuario(segundos: float = 6.0) -> bool:
    try:
        audio = grabar_muestra(segundos)
        if audio.size == 0:
            return False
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


_PATRON_INICIO_PREGUNTA = re.compile(
    r'^(?:qu[eé]|cu[aá]l|cu[aá]les|qui[eé]n|qui[eé]nes|d[oó]nde|cu[aá]ndo|c[oó]mo|'
    r'cu[aá]nto|cu[aá]nta|cu[aá]ntos|cu[aá]ntas|por\s+qu[eé]|para\s+qu[eé]|acaso)\b',
    re.IGNORECASE,
)


def _normalizar_signos_de_pregunta(texto: str) -> str:
    """Añade "¿...?" cuando la transcripción empieza con palabra interrogativa.

    Whisper suele omitir los signos en español; sin ellos el sistema de
    identidad ("Estás hablando con X") no detectaba que era una pregunta.
    """
    t = (texto or "").strip()
    if not t or '?' in t:
        return t
    if _PATRON_INICIO_PREGUNTA.search(t):
        return f"¿{t}?"
    return t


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


def _transcribir(audio: np.ndarray, rapido: bool = False, modelo=None,
                 max_hotwords: int | None = None, con_palabras: bool = False,
                 solo_wake: bool = False) -> dict:
    if modelo is None:
        try:
            modelo = obtener_modelo()
        except ErrorDescargaModelo:
            descargar_modelo_voz()
            modelo = obtener_modelo()

    config = cargar_configuracion()
    nombre_ia = config.get("nombre_ia", "").strip()
    vocabulario_extra_activo = config.get("vocabulario_extra_activo", True)
    vocabulario_extra = config.get("vocabulario_extra", [])[-MAX_HOTWORDS_ACTIVOS:]

    if solo_wake:
        # Escucha continua: SIN sesgo de comandos ("hora", "clima"...) para que
        # el ruido de fondo no se transcriba como "Zerai hora". Solo el nombre
        # de activacion. El recall se conserva via _corregir_nombre_asistente
        # y el matcher fonetico de wake_word.
        terminos_hotwords = []
        palabra_wake = (config.get("palabra_activacion") or "").strip()
        if palabra_wake:
            terminos_hotwords.append(palabra_wake)
        if nombre_ia and nombre_ia.lower() not in [t.lower() for t in terminos_hotwords]:
            terminos_hotwords.append(nombre_ia)
        terminos_hotwords = terminos_hotwords[:1]
    else:
        terminos_hotwords = []
        if nombre_ia and nombre_ia.lower() not in [t.lower() for t in terminos_hotwords]:
            terminos_hotwords.insert(0, nombre_ia)
        palabra_wake = (config.get("palabra_activacion") or "").strip()
        if palabra_wake and palabra_wake.lower() not in [t.lower() for t in terminos_hotwords]:
            terminos_hotwords.insert(0, palabra_wake)
        for clave in CLAVES_COMANDO:
            if clave not in terminos_hotwords:
                terminos_hotwords.append(clave)
        if vocabulario_extra_activo:
            for termino in vocabulario_extra:
                if termino not in terminos_hotwords:
                    terminos_hotwords.append(termino)
        if max_hotwords is not None:
            terminos_hotwords = terminos_hotwords[:max_hotwords]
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

    import time as _time
    t0 = _time.perf_counter()
    with _transcribe_lock:
        if rapido:
            # En escucha continua (solo_wake) el VAD descarta el ruido que no
            # es habla, para que no llegue al matcher como frase inventada.
            # El dictado manual rapido sigue sin VAD para no recortar nada.
            if solo_wake:
                vad_rapido = True
                params_vad_rapido = dict(
                    threshold=0.40,
                    min_speech_duration_ms=200,
                    min_silence_duration_ms=300,
                    speech_pad_ms=200,
                )
            else:
                vad_rapido = False
                params_vad_rapido = None
            kwargs_rapido = dict(
                language="es",
                beam_size=1,
                best_of=1,
                temperature=0.0,
                vad_filter=vad_rapido,
                condition_on_previous_text=False,
                hotwords=hotwords,
                initial_prompt=initial_prompt,
                word_timestamps=con_palabras,
            )
            if params_vad_rapido is not None:
                kwargs_rapido["vad_parameters"] = params_vad_rapido
            segmentos, _info = modelo.transcribe(
                audio,
                **kwargs_rapido,
                **kwargs_extra,
            )
        else:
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
    print(f"[TIEMPO VOZ] Transcripción {'rápida' if rapido else 'completa'}: "
          f"{_time.perf_counter() - t0:.2f}s")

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
    if vocabulario_extra_activo:
        texto_final = _corregir_vocabulario(texto_final, vocabulario_extra)
    texto_final = _normalizar_signos_de_pregunta(texto_final)

    return {
        "texto": texto_final,
        "palabras": palabras_info,
        "nombre_ia": nombre_ia,
        "vocabulario_extra": vocabulario_extra if vocabulario_extra_activo else [],
        "vocabulario_completo": config.get("vocabulario_extra", []),
    }


def _corregir_vocabulario(texto: str, vocabulario) -> str:
    """Reemplaza palabras mal transcritas por tu vocabulario aprendido.

    Ej.: "esporre" -> "Spore", "lilligante" -> "Lilligant". Solo corrige
    palabras largas muy parecidas para no tocar texto normal.
    """
    if not texto or not vocabulario:
        return texto

    terminos = []
    for termino in vocabulario:
        termino = str(termino or "").strip()
        if len(termino) >= 5 and " " not in termino:
            terminos.append(termino)
    if not terminos:
        return texto

    palabras = texto.split()
    for i, palabra in enumerate(palabras):
        limpia = palabra.strip(",.!¿?").lower()
        if len(limpia) < 5:
            continue
        mejor_termino = None
        mejor_ratio = 0.0
        for termino in terminos:
            ratio = difflib.SequenceMatcher(None, limpia, termino.lower()).ratio()
            if ratio > mejor_ratio:
                mejor_termino, mejor_ratio = termino, ratio
        if mejor_termino and mejor_ratio >= 0.82:
            prefijo = palabra[: len(palabra) - len(palabra.lstrip(",.!¿?"))]
            sufijo = palabra[len(palabra.rstrip(",.!¿?")):]
            palabras[i] = f"{prefijo}{mejor_termino}{sufijo}"
    return " ".join(palabras)


def corregir_terminos_clave(texto: str) -> str:
    """Repara malentendidos comunes de Whisper con claves de comando.

    Ejemplo tipico: "Zerai, ora" cuando el usuario dijo "Zerai, hora"
    (la H es muda y Whisper la pierde). Devuelve el texto corregido.
    """
    if not texto or not _MAPA_SIN_H:
        return texto
    palabras = texto.split()
    for i, p in enumerate(palabras):
        limpia = p.strip(",.!¿?").lower()
        if limpia in _MAPA_SIN_H:
            prefijo = p[: len(p) - len(p.lstrip(",.!¿?"))]
            sufijo = p[len(p.rstrip(",.!¿?")):]
            palabras[i] = f"{prefijo}{_MAPA_SIN_H[limpia]}{sufijo}"
    return " ".join(palabras)


def transcribir_segmento(audio: np.ndarray, rapido: bool = False,
                         con_palabras: bool = False) -> dict:
    if audio is None or getattr(audio, "size", 0) == 0:
        return {"texto": "", "palabras": [], "nombre_ia": "", "vocabulario_extra": []}
    return _transcribir(np.asarray(audio, dtype="float32").flatten(),
                        rapido=rapido, con_palabras=con_palabras)


def transcribir_wake(audio: np.ndarray) -> dict:
    """Transcripción ligera para la escucha continua (modelo 'base').

    Si el modelo ligero no está disponible, cae al modelo completo en modo
    rápido para que la activación nunca quede muda.
    """
    if audio is None or getattr(audio, "size", 0) == 0:
        return {"texto": "", "palabras": [], "nombre_ia": "", "vocabulario_extra": []}
    audio = np.asarray(audio, dtype="float32").flatten()
    try:
        from services.voice.voice_model_downloader import obtener_modelo_wake
        modelo = obtener_modelo_wake()
    except Exception:
        modelo = None
    # solo_wake: hotwords restringidos al nombre (sin "hora"/"clima"...) para
    # no inventar "Zerai hora" desde ruido; con_palabras=True para que la
    # puerta anti-alucinacion de wake_word tenga confianza real por token.
    if modelo is None:
        return _transcribir(audio, rapido=True, solo_wake=True, con_palabras=True)
    return _transcribir(audio, rapido=True, modelo=modelo,
                        solo_wake=True, con_palabras=True)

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