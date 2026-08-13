"""
controller/voice_model_downloader.py

Antes descargábamos un modelo de Vosk a mano (zip + extraer). Con
faster-whisper ya no hace falta: la librería descarga el modelo sola la
primera vez que se instancia WhisperModel(), y lo cachea en disco para
las siguientes veces. Este archivo solo envuelve eso para:

  1) Guardar el modelo en AppData (no en la carpeta del proyecto, por lo
     mismo de siempre: en producción el proyecto es un .exe empaquetado).
  2) Poder mostrar un diálogo de carga mientras se descarga la primera vez,
     en vez de que la app se quede "congelada" sin explicación.
  3) Cachear el objeto WhisperModel ya cargado en memoria, para que
     voice_input.py no tenga que recargarlo en cada transcripción.
"""

import os
import threading

TAMANO_MODELO = "small"  # tiny / base / small / medium / large-v3 -- "base"
# es el punto dulce de precisión vs. peso para
# frases cortas de un asistente de voz casero.

CARPETA_DATOS_USUARIO = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME"
)
CARPETA_MODELOS_WHISPER = os.path.join(CARPETA_DATOS_USUARIO, "whisper-models")

_modelo_whisper = None
_modelo_lock = threading.Lock()


class ErrorDescargaModelo(Exception):
    """Se lanza si la descarga/carga del modelo falla, para que quien
    llame (voice_input.py / la UI) decida cómo avisarle al usuario."""
    pass


def modelo_ya_existe() -> bool:
    """Intenta cargar el modelo SOLO desde caché local (sin tocar
    internet). Si funciona, ya está descargado Y de paso lo dejamos
    cacheado en memoria para no cargarlo dos veces."""
    global _modelo_whisper
    if _modelo_whisper is not None:
        return True

    try:
        from faster_whisper import WhisperModel
        os.makedirs(CARPETA_MODELOS_WHISPER, exist_ok=True)
        with _modelo_lock:
            _modelo_whisper = WhisperModel(
                TAMANO_MODELO, device="cpu", compute_type="int8",
                download_root=CARPETA_MODELOS_WHISPER, local_files_only=True,
            )
        return True
    except Exception:
        return False


def descargar_modelo_voz(callback_progreso=None) -> None:
    """Descarga (si hace falta) y carga el modelo de Whisper en memoria.

    A diferencia del zip de Vosk, aquí no hay un porcentaje exacto fácil
    de obtener (la librería descarga varios archivos internamente), así
    que callback_progreso se usa en modo "indeterminado": solo se llama
    una vez al inicio con un mensaje, para que la UI muestre una barra
    animada en vez de congelarse sin explicación."""
    global _modelo_whisper

    if modelo_ya_existe():
        return

    if callback_progreso:
        callback_progreso(None, "Descargando modelo de voz...")

    try:
        from faster_whisper import WhisperModel
        os.makedirs(CARPETA_MODELOS_WHISPER, exist_ok=True)
        with _modelo_lock:
            _modelo_whisper = WhisperModel(
                TAMANO_MODELO, device="cpu", compute_type="int8",
                download_root=CARPETA_MODELOS_WHISPER,
            )
    except Exception as e:
        raise ErrorDescargaModelo(f"No se pudo descargar/cargar el modelo de voz: {e}")


def obtener_modelo():
    """Devuelve el WhisperModel ya cargado. Asume que modelo_ya_existe()
    o descargar_modelo_voz() ya corrieron antes (voice_input.py se
    encarga de eso)."""
    if _modelo_whisper is None:
        raise ErrorDescargaModelo("El modelo de voz todavía no se ha cargado.")
    return _modelo_whisper