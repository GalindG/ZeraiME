import os
import re
import json
import shutil
import tarfile
import tempfile
import time
import zipfile
import subprocess
import threading
import queue
import urllib.request
from utils.paths_utils import get_appdata_dir

APPDATA_DIR = get_appdata_dir()
_CREAR_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RUTA_PIPER_DIR = os.path.join(APPDATA_DIR, "piper")
RUTA_PIPER_EXE = os.path.join(RUTA_PIPER_DIR, "piper.exe")
RUTA_VOCES_DIR = os.path.join(APPDATA_DIR, "voces")

URL_PIPER_ZIP = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"

URL_PIPER_VOICES_INDEX = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"
URL_PIPER_VOICES_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

VOZ_DEFAULT_NOMBRE = "es-hikari-medium"
URL_VOZ_DEFAULT_TARGZ = "https://huggingface.co/AIHeaven/piper_unofficial_voices/resolve/main/es/es-hikari-medium.tar.gz"

def _descargar_voz_default():
    fd, ruta_tar = tempfile.mkstemp(suffix=".tar.gz", dir=RUTA_VOCES_DIR)
    os.close(fd)
    try:
        urllib.request.urlretrieve(URL_VOZ_DEFAULT_TARGZ, ruta_tar)
        with tarfile.open(ruta_tar, "r:gz") as tf:
            tf.extractall(RUTA_VOCES_DIR)
    finally:
        if os.path.exists(ruta_tar):
            os.remove(ruta_tar)

_lock_setup = threading.Lock()

_cola = queue.Queue()
_detener_flag = threading.Event()
_hilo_habla = None
_lock_hilo = threading.Lock()

_ultimo_texto_hablado = ""
_ultimo_fin_habla = 0.0
_texto_en_curso = ""


def texto_en_curso() -> str:
    """Texto que Zerai está hablando en este momento (para anti-eco/interrupción)."""
    return _texto_en_curso


def texto_recien_hablado(ventana_seg: float = 30.0):
    """Devuelve (texto, marca_temporal) de lo último que Zerai dijo por TTS.

    Sirve para que la escucha continua descarte transcripciones que son en
    realidad eco de la propia voz del asistente (anti-bucle).
    """
    if not _ultimo_texto_hablado:
        return "", 0.0
    if time.monotonic() - _ultimo_fin_habla > ventana_seg:
        return "", 0.0
    return _ultimo_texto_hablado, _ultimo_fin_habla

_callback_inicio = None
_callback_fin = None

_suscriptores_habla: list = []
_lock_suscriptores = threading.Lock()


def establecer_callbacks_animacion(on_inicio=None, on_fin=None):
    global _callback_inicio, _callback_fin
    _callback_inicio = on_inicio
    _callback_fin = on_fin


def suscribirse_a_habla(on_inicio=None, on_fin=None):
    with _lock_suscriptores:
        _suscriptores_habla.append((on_inicio, on_fin))


def _notificar_inicio_habla():
    if _callback_inicio:
        try:
            _callback_inicio()
        except Exception:
            pass
    with _lock_suscriptores:
        suscriptores = list(_suscriptores_habla)
    for on_inicio, _on_fin in suscriptores:
        try:
            if on_inicio:
                on_inicio()
        except Exception:
            pass


def _notificar_fin_habla():
    if _callback_fin:
        try:
            _callback_fin()
        except Exception:
            pass
    with _lock_suscriptores:
        suscriptores = list(_suscriptores_habla)
    for _on_inicio, on_fin in suscriptores:
        try:
            if on_fin:
                on_fin()
        except Exception:
            pass

_PATRON_CODIGO = re.compile(r"```.*?```", re.DOTALL)
_PATRON_MARKDOWN = re.compile(r"[*_#`>]")


def _limpiar_para_voz(texto: str) -> str:
    texto = _PATRON_CODIGO.sub(" Te dejé un bloque de código en pantalla. ", texto)
    from services.expresiones import para_voz
    texto = _PATRON_MARKDOWN.sub("", para_voz(texto))
    return texto.strip()


def listar_voces_disponibles() -> list:
    """Voces listas para usar (necesitan .onnx y su .onnx.json)."""
    if not os.path.isdir(RUTA_VOCES_DIR):
        return []
    return sorted(
        os.path.splitext(a)[0]
        for a in os.listdir(RUTA_VOCES_DIR)
        if a.endswith(".onnx") and _voz_esta_completa(os.path.splitext(a)[0])
    )


def voces_incompletas() -> list:
    """Voces .onnx a las que les falta el .onnx.json (Piper fallaría con ellas)."""
    if not os.path.isdir(RUTA_VOCES_DIR):
        return []
    return sorted(
        os.path.splitext(a)[0]
        for a in os.listdir(RUTA_VOCES_DIR)
        if a.endswith(".onnx") and not _voz_esta_completa(os.path.splitext(a)[0])
    )


def ruta_voz(nombre_voz: str) -> str:
    return os.path.join(RUTA_VOCES_DIR, f"{nombre_voz}.onnx")


def _ruta_json_voz(nombre_voz: str) -> str:
    return os.path.join(RUTA_VOCES_DIR, f"{nombre_voz}.onnx.json")


def _voz_esta_completa(nombre_voz: str) -> bool:
    return (os.path.exists(ruta_voz(nombre_voz))
            and os.path.exists(_ruta_json_voz(nombre_voz)))


def voz_existe(nombre_voz: str) -> bool:
    return bool(nombre_voz) and _voz_esta_completa(nombre_voz)


def asegurar_piper_y_voz_default(callback_progreso=None) -> bool:
    with _lock_setup:
        os.makedirs(RUTA_VOCES_DIR, exist_ok=True)
        os.makedirs(RUTA_PIPER_DIR, exist_ok=True)

        try:
            if not os.path.exists(RUTA_PIPER_EXE):
                _avisar(callback_progreso, "Descargando motor de voz (una sola vez, ~50MB)...")
                _descargar_y_extraer_piper()

            if not listar_voces_disponibles():
                _avisar(callback_progreso, "Descargando voz en español por defecto...")
                _descargar_voz_default()
                _avisar(callback_progreso, "Voz lista.")

            return os.path.exists(RUTA_PIPER_EXE) and bool(listar_voces_disponibles())
        except Exception as e:
            _avisar(callback_progreso, f"No se pudo preparar la voz: {e}")
            return False


def _avisar(callback, texto):
    print(f"[TTS setup] {texto}")
    if callback:
        try:
            callback(texto)
        except Exception:
            pass


def _descargar_y_extraer_piper():
    fd, ruta_zip = tempfile.mkstemp(suffix=".zip", dir=RUTA_PIPER_DIR)
    os.close(fd)
    try:
        urllib.request.urlretrieve(URL_PIPER_ZIP, ruta_zip)
        with zipfile.ZipFile(ruta_zip, "r") as zf:
            zf.extractall(RUTA_PIPER_DIR)
    finally:
        if os.path.exists(ruta_zip):
            os.remove(ruta_zip)

    subcarpeta = os.path.join(RUTA_PIPER_DIR, "piper")
    if os.path.isdir(subcarpeta) and not os.path.exists(RUTA_PIPER_EXE):
        for nombre in os.listdir(subcarpeta):
            shutil.move(os.path.join(subcarpeta, nombre), os.path.join(RUTA_PIPER_DIR, nombre))
        shutil.rmtree(subcarpeta, ignore_errors=True)

def descargar_voz_por_url(nombre_voz: str, url_onnx: str, url_json: str, callback_progreso=None) -> bool:
    try:
        os.makedirs(RUTA_VOCES_DIR, exist_ok=True)
        _avisar(callback_progreso, f"Descargando voz '{nombre_voz}'...")
        urllib.request.urlretrieve(url_onnx, ruta_voz(nombre_voz))
        urllib.request.urlretrieve(url_json, ruta_voz(nombre_voz) + ".json")
        return True
    except Exception as e:
        _avisar(callback_progreso, f"Fallo al descargar '{nombre_voz}': {e}")
        return False


def voz_por_defecto_disponible() -> str:
    disponibles = listar_voces_disponibles()
    return disponibles[0] if disponibles else None


def _ruta_indice_piper() -> str:
    return os.path.join(RUTA_PIPER_DIR, "piper_voices_index.json")


def _cargar_indice_piper(usar_cache: bool = True) -> dict:
    ruta = _ruta_indice_piper()
    if usar_cache and os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    try:
        os.makedirs(RUTA_PIPER_DIR, exist_ok=True)
        urllib.request.urlretrieve(URL_PIPER_VOICES_INDEX, ruta)
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[TTS] No se pudo obtener el catálogo de voces Piper: {e}")
        return {}


def descargar_json_voz(nombre_voz: str, callback_progreso=None) -> bool:
    """Descarga el .onnx.json oficial que le falta a una voz.

    Piper exige ese archivo (trae la tasa de muestreo y la tabla de fonemas del
    modelo). Sin él, piper.exe falla; sólo con el .onnx la voz no sirve.
    """
    if _voz_esta_completa(nombre_voz):
        return True
    if not os.path.exists(ruta_voz(nombre_voz)):
        _avisar(callback_progreso, f"'{nombre_voz}' no tiene el archivo .onnx.")
        return False

    indice = _cargar_indice_piper()
    entrada = indice.get(nombre_voz) if isinstance(indice, dict) else None
    if not entrada:
        _avisar(callback_progreso,
                f"'{nombre_voz}' no está en el catálogo oficial de Piper; "
                f"no se puede reparar automáticamente.")
        return False

    archivos = entrada.get("files", {}) or {}
    ruta_oficial = next((p for p in archivos if p.endswith(".onnx.json")), None)
    if not ruta_oficial:
        _avisar(callback_progreso, f"No se encontró el .json oficial de '{nombre_voz}'.")
        return False

    try:
        _avisar(callback_progreso, f"Descargando el .json de '{nombre_voz}'...")
        os.makedirs(RUTA_VOCES_DIR, exist_ok=True)
        destino = _ruta_json_voz(nombre_voz)
        temporal = destino + ".tmp"
        urllib.request.urlretrieve(URL_PIPER_VOICES_BASE + ruta_oficial, temporal)
        os.replace(temporal, destino)
        _avisar(callback_progreso, f"'{nombre_voz}' reparada.")
        return True
    except Exception as e:
        if os.path.exists(destino + ".tmp"):
            try:
                os.remove(destino + ".tmp")
            except Exception:
                pass
        _avisar(callback_progreso, f"Fallo al descargar el .json de '{nombre_voz}': {e}")
        return False


def reparar_voces_incompletas(callback_progreso=None) -> dict:
    resultados = {}
    for nombre in voces_incompletas():
        resultados[nombre] = descargar_json_voz(nombre, callback_progreso)
    return resultados


def hablar(texto: str, nombre_voz: str = None, velocidad: float = 1.0, tono: float = 0.0,
           dinamismo: float = 0.0):
    texto_limpio = _limpiar_para_voz(texto)
    if not texto_limpio:
        return
    voz_resuelta = nombre_voz if voz_existe(nombre_voz) else voz_por_defecto_disponible()
    if not voz_resuelta:
        return
    try:
        factor = max(0.0, min(1.5, float(dinamismo)))
    except (TypeError, ValueError):
        factor = 0.0
    _cola.put((texto_limpio, voz_resuelta, velocidad, tono, factor))
    _asegurar_hilo()


def _aplicar_dinamismo(datos, frecuencia: int, factor: float):
    """Añade un vibrato leve (modulación del tono) para que la voz no suene plana.

    Se hace en Python para no depender de ffmpeg ni del soporte de ruido del modelo
    Piper. factor 0.0 = sin cambios; valores altos = voz más expresiva.
    """
    try:
        import numpy as np
    except Exception:
        return datos
    try:
        profundidad = min(0.05, 0.04 * float(factor))
        if profundidad <= 0:
            return datos
        cantidad = datos.shape[0]
        if cantidad < 2 or frecuencia <= 0:
            return datos
        t = np.arange(cantidad) / float(frecuencia)
        tasa = 1.0 + profundidad * np.sin(2.0 * np.pi * 5.5 * t)
        posiciones = np.clip(np.cumsum(tasa), 0, cantidad - 1)
        base = np.arange(cantidad)
        if datos.ndim == 1:
            return np.interp(posiciones, base, datos.astype(np.float64)).astype(datos.dtype)
        salida = np.empty_like(datos)
        for canal in range(datos.shape[1]):
            valores = datos[:, canal].astype(np.float64)
            salida[:, canal] = np.interp(posiciones, base, valores).astype(datos.dtype)
        return salida
    except Exception:
        return datos


def detener_habla():
    _detener_flag.set()
    with _cola.mutex:
        _cola.queue.clear()
    try:
        import sounddevice as sd
        sd.stop()
    except Exception:
        pass


def _asegurar_hilo():
    global _hilo_habla
    with _lock_hilo:
        if _hilo_habla is None or not _hilo_habla.is_alive():
            _hilo_habla = threading.Thread(target=_bucle_habla, daemon=True)
            _hilo_habla.start()

def _aplicar_tono(ruta_wav_original: str, semitonos: float) -> str:
    if not semitonos or shutil.which("ffmpeg") is None:
        return ruta_wav_original

    import wave
    try:
        with wave.open(ruta_wav_original, "rb") as wf:
            frecuencia_muestreo = wf.getframerate()
    except Exception:
        frecuencia_muestreo = 22050

    factor = 2 ** (semitonos / 12.0)
    fd, ruta_salida = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        filtro = (f"asetrate={frecuencia_muestreo}*{factor},"
                  f"aresample={frecuencia_muestreo},atempo={1/factor}")
        resultado = subprocess.run(
            ["ffmpeg", "-y", "-i", ruta_wav_original, "-af", filtro, ruta_salida],
            capture_output=True, creationflags=_CREAR_SIN_VENTANA,
        )
        if resultado.returncode != 0 or not os.path.exists(ruta_salida):
            return ruta_wav_original
        return ruta_salida
    except Exception:
        return ruta_wav_original

def _bucle_habla():
    import wave
    import numpy as np
    import sounddevice as sd

    global _hilo_habla, _ultimo_texto_hablado, _ultimo_fin_habla, _texto_en_curso

    while True:
        try:
            elemento = _cola.get(timeout=2)
        except queue.Empty:
            with _lock_hilo:
                if _cola.empty():
                    _hilo_habla = None
                    return
                else:
                    continue

        texto, nombre_voz, velocidad, tono = elemento[0], elemento[1], elemento[2], elemento[3]
        try:
            factor_dinamismo = float(elemento[4]) if len(elemento) > 4 and elemento[4] is not None else 0.0
        except (TypeError, ValueError):
            factor_dinamismo = 0.0

        if not os.path.exists(RUTA_PIPER_EXE):
            continue

        _detener_flag.clear()
        ruta_wav = None
        ruta_reproducir = None
        try:
            fd, ruta_wav = tempfile.mkstemp(suffix=".wav")
            os.close(fd)

            length_scale = 1.0 / max(velocidad, 0.1)
            comando = [
                RUTA_PIPER_EXE, "--model", ruta_voz(nombre_voz),
                "--length_scale", str(length_scale),
                "--output_file", ruta_wav,
            ]
            proceso = subprocess.run(
                comando,
                input=texto.encode("utf-8"),
                capture_output=True, creationflags=_CREAR_SIN_VENTANA,
            )
            if proceso.returncode != 0:
                salida_err = (proceso.stderr or b"").decode("utf-8", "ignore").strip()
                salida_out = (proceso.stdout or b"").decode("utf-8", "ignore").strip()
                detalle = salida_err or salida_out or "sin detalle"
                print(f"[TTS] Error Piper (código {proceso.returncode}) con la voz "
                      f"'{nombre_voz}': {detalle}")
                if not _voz_esta_completa(nombre_voz):
                    print(f"[TTS] A '{nombre_voz}' le falta su archivo .onnx.json; "
                          f"Piper no puede usarla sin él.")
                continue
            if _detener_flag.is_set():
                continue

            ruta_reproducir = _aplicar_tono(ruta_wav, tono)

            with wave.open(ruta_reproducir, "rb") as wf:
                frecuencia = wf.getframerate()
                canales = wf.getnchannels()
                ancho_muestra = wf.getsampwidth()
                cuadros = wf.readframes(wf.getnframes())

            dtype = {1: np.uint8, 2: np.int16, 4: np.int32}.get(ancho_muestra, np.int16)
            datos = np.frombuffer(cuadros, dtype=dtype)
            if canales > 1:
                datos = datos.reshape(-1, canales)

            if factor_dinamismo > 0:
                datos = _aplicar_dinamismo(datos, frecuencia, factor_dinamismo)

            if _detener_flag.is_set():
                continue

            _ultimo_texto_hablado = texto
            _texto_en_curso = texto
            _notificar_inicio_habla()
            sd.play(datos, frecuencia)
            sd.wait()
        except Exception as e:
            print(f"[TTS] Excepción: {e}")
        finally:
            _texto_en_curso = ""
            _ultimo_fin_habla = time.monotonic()
            _notificar_fin_habla()
            for ruta in {ruta_wav, ruta_reproducir}:
                if ruta and os.path.exists(ruta):
                    try:
                        os.remove(ruta)
                    except Exception:
                        pass