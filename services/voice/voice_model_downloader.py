import os
import threading

TAMANO_MODELO = "small"
TAMANO_MODELO_WAKE = "base"

CARPETA_DATOS_USUARIO = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME"
)
CARPETA_MODELOS_WHISPER = os.path.join(CARPETA_DATOS_USUARIO, "whisper-models")

_modelo_whisper = None
_modelo_wake = None
_modelo_lock = threading.Lock()


class ErrorDescargaModelo(Exception):
    pass


def modelo_ya_existe() -> bool:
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
    if _modelo_whisper is None:
        raise ErrorDescargaModelo("El modelo de voz todavía no se ha cargado.")
    return _modelo_whisper


def modelo_wake_ya_existe() -> bool:
    global _modelo_wake
    if _modelo_wake is not None:
        return True
    try:
        from faster_whisper import WhisperModel
        os.makedirs(CARPETA_MODELOS_WHISPER, exist_ok=True)
        with _modelo_lock:
            _modelo_wake = WhisperModel(
                TAMANO_MODELO_WAKE, device="cpu", compute_type="int8",
                download_root=CARPETA_MODELOS_WHISPER, local_files_only=True,
            )
        return True
    except Exception:
        return False


def descargar_modelo_wake(callback_progreso=None) -> None:
    global _modelo_wake

    if modelo_wake_ya_existe():
        return

    if callback_progreso:
        callback_progreso(None, "Descargando modelo ligero de activación...")

    try:
        from faster_whisper import WhisperModel
        os.makedirs(CARPETA_MODELOS_WHISPER, exist_ok=True)
        with _modelo_lock:
            _modelo_wake = WhisperModel(
                TAMANO_MODELO_WAKE, device="cpu", compute_type="int8",
                download_root=CARPETA_MODELOS_WHISPER,
            )
    except Exception as e:
        raise ErrorDescargaModelo(f"No se pudo descargar/cargar el modelo wake: {e}")


def obtener_modelo_wake():
    if _modelo_wake is None:
        raise ErrorDescargaModelo("El modelo wake todavía no se ha cargado.")
    return _modelo_wake