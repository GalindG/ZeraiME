import os
import re
import shutil
import tarfile
import tempfile
import zipfile
import subprocess
import threading
import queue
import urllib.request
from utils.paths_utils import get_appdata_dir

APPDATA_DIR = get_appdata_dir()
RUTA_PIPER_DIR = os.path.join(APPDATA_DIR, "piper")
RUTA_PIPER_EXE = os.path.join(RUTA_PIPER_DIR, "piper.exe")
RUTA_VOCES_DIR = os.path.join(APPDATA_DIR, "voces")

URL_PIPER_ZIP = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"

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

_callback_inicio = None
_callback_fin = None

def establecer_callbacks_animacion(on_inicio=None, on_fin=None):
    global _callback_inicio, _callback_fin
    _callback_inicio = on_inicio
    _callback_fin = on_fin

_PATRON_CODIGO = re.compile(r"```.*?```", re.DOTALL)
_PATRON_MARKDOWN = re.compile(r"[*_#`>]")


def _limpiar_para_voz(texto: str) -> str:
    texto = _PATRON_CODIGO.sub(" Te dejé un bloque de código en pantalla. ", texto)
    texto = _PATRON_MARKDOWN.sub("", texto)
    return texto.strip()


def listar_voces_disponibles() -> list:
    if not os.path.isdir(RUTA_VOCES_DIR):
        return []
    return sorted(
        os.path.splitext(a)[0] for a in os.listdir(RUTA_VOCES_DIR) if a.endswith(".onnx")
    )


def ruta_voz(nombre_voz: str) -> str:
    return os.path.join(RUTA_VOCES_DIR, f"{nombre_voz}.onnx")


def voz_existe(nombre_voz: str) -> bool:
    return bool(nombre_voz) and os.path.exists(ruta_voz(nombre_voz))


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


def hablar(texto: str, nombre_voz: str = None, velocidad: float = 1.0, tono: float = 0.0):
    texto_limpio = _limpiar_para_voz(texto)
    if not texto_limpio:
        return
    voz_resuelta = nombre_voz if voz_existe(nombre_voz) else voz_por_defecto_disponible()
    if not voz_resuelta:
        return
    _cola.put((texto_limpio, voz_resuelta, velocidad, tono))
    _asegurar_hilo()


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

    factor = 2 ** (semitonos / 12.0)
    fd, ruta_salida = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        filtro = f"asetrate=22050*{factor},aresample=22050,atempo={1/factor}"
        resultado = subprocess.run(
            ["ffmpeg", "-y", "-i", ruta_wav_original, "-af", filtro, ruta_salida],
            capture_output=True,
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

    global _hilo_habla

    while True:
        try:
            texto, nombre_voz, velocidad, tono = _cola.get(timeout=2)
        except queue.Empty:
            with _lock_hilo:
                if _cola.empty():
                    _hilo_habla = None
                    return
                else:
                    continue

        if not os.path.exists(RUTA_PIPER_EXE):
            continue

        _detener_flag.clear()
        ruta_wav = None
        ruta_reproducir = None
        try:
            fd, ruta_wav = tempfile.mkstemp(suffix=".wav")
            os.close(fd)

            length_scale = 1.0 / max(velocidad, 0.1)
            proceso = subprocess.run(
                [
                    RUTA_PIPER_EXE, "--model", ruta_voz(nombre_voz),
                    "--length_scale", str(length_scale),
                    "--output_file", ruta_wav,
                ],
                input=texto.encode("utf-8"),
                capture_output=True,
            )
            if proceso.returncode != 0:
                print(f"[TTS] Error Piper: {proceso.stderr.decode('utf-8', 'ignore')}")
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

            if _detener_flag.is_set():
                continue

            if _callback_inicio:
                _callback_inicio()
            sd.play(datos, frecuencia)
            sd.wait()
        except Exception as e:
            print(f"[TTS] Excepción: {e}")
        finally:
            if _callback_fin:
                _callback_fin()
            for ruta in {ruta_wav, ruta_reproducir}:
                if ruta and os.path.exists(ruta):
                    try:
                        os.remove(ruta)
                    except Exception:
                        pass