"""Prepara Tesseract y los datos necesarios para OCR en Windows."""

from concurrent.futures import Future, TimeoutError as EsperaAgotada
from hashlib import sha256
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from urllib.request import urlopen

from services.run_context import comprobar
from utils.paths_utils import carpeta_datos


_PAQUETE = "tesseract-ocr.tesseract"
_DATOS = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/65727574dfcd264acbb0c3e07860e4e9e9b22185"
_HUELLAS = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "spa": "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464",
    "osd": "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff",
}
_RECURSOS_PDF = ("configs/pdf", "configs/tsv", "pdf.ttf")
_CODIGO = re.compile(r"(?:script/)?[a-z0-9_-]+", re.I | re.ASCII)
_inicio_lock = Lock()
_datos_lock = Lock()
_preparacion = None
_log = logging.getLogger(__name__)


def _rutas_registro():
    import winreg

    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(raiz, r"SOFTWARE\Tesseract-OCR", 0, winreg.KEY_READ | vista) as clave:
                    ruta, _ = winreg.QueryValueEx(clave, "Path")
            except OSError:
                continue
            if ruta:
                yield Path(os.path.expandvars(ruta)) / "tesseract.exe"


def motor_instalado():
    ruta = shutil.which("tesseract")
    if ruta or os.name != "nt":
        return ruta
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        raiz = os.environ.get(variable)
        if raiz:
            base = Path(raiz)
            if variable == "LOCALAPPDATA":
                base /= "Programs"
            candidato = base / "Tesseract-OCR" / "tesseract.exe"
            if candidato.is_file():
                return str(candidato)
    return next((str(ruta) for ruta in _rutas_registro() if ruta.is_file()), None)


def _comando(argumentos, timeout):
    from services.run_context import comunicar
    from services.tools.ejecutar import _matar_arbol

    with subprocess.Popen(argumentos, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                          start_new_session=os.name != "nt",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proceso:
        try:
            salida, _ = comunicar(proceso, timeout, _matar_arbol)
        except subprocess.TimeoutExpired:
            _matar_arbol(proceso)
            raise ValueError("Se agotó la espera al preparar Tesseract OCR.") from None
        if proceso.returncode:
            detalle = salida.strip()[-450:]
            raise ValueError(f"{Path(argumentos[0]).name} falló ({proceso.returncode}): {detalle}")
        return salida


def _instalar_motor():
    winget = shutil.which("winget.exe")
    if not winget:
        raise ValueError("Windows no encontró WinGet. Instala Tesseract OCR o habilita WinGet.")
    _comando([winget, "install", "--id", _PAQUETE, "--exact", "--source", "winget",
              "--silent", "--no-upgrade", "--disable-interactivity",
              "--accept-package-agreements", "--accept-source-agreements"], 300)
    exe = motor_instalado()
    if not exe:
        raise ValueError("WinGet terminó, pero ZeraiME no encuentra tesseract.exe.")
    return exe


def _leer_idiomas(exe, carpeta=None):
    argumentos = [exe, "--list-langs"]
    if carpeta is not None:
        argumentos.extend(("--tessdata-dir", str(carpeta)))
    salida = _comando(argumentos, 10)
    origen = re.search(r'^List of available languages in "([^"]+)"', salida, re.M)
    idiomas = {linea for texto in salida.splitlines() if _CODIGO.fullmatch(linea := texto.strip())}
    return (Path(origen[1]) if origen else Path(exe).parent / "tessdata"), idiomas


def _descargar_idioma(codigo, destino):
    with urlopen(f"{_DATOS}/{codigo}.traineddata", timeout=20) as respuesta:
        datos = respuesta.read(12 * 1024 * 1024)
    if sha256(datos).hexdigest() != _HUELLAS[codigo]:
        raise ValueError(f"El archivo de Tesseract para {codigo} no coincide con la huella esperada.")
    destino.write_bytes(datos)


def _preparar_datos(exe, idiomas):
    origen, nativos = _leer_idiomas(exe)
    faltantes = idiomas - nativos
    if not faltantes:
        return ()
    if os.name != "nt" or faltantes - _HUELLAS.keys():
        raise ValueError("Faltan los idiomas de Tesseract: " + ", ".join(sorted(faltantes)))

    destino = Path(carpeta_datos("ocr", "tessdata"))
    with _datos_lock, TemporaryDirectory(dir=destino.parent) as temporal:
        for relativo in (*_RECURSOS_PDF, *(f"{codigo}.traineddata" for codigo in sorted(idiomas))):
            comprobar()
            final = destino / relativo
            if final.is_file() and final.stat().st_size:
                continue
            fuente = origen / relativo
            candidato = Path(temporal) / Path(relativo).name
            if fuente.is_file() and fuente.stat().st_size:
                shutil.copyfile(fuente, candidato)
            elif relativo in _RECURSOS_PDF:
                fuente = Path(exe).parent / "tessdata" / relativo
                if not fuente.is_file() or not fuente.stat().st_size:
                    raise ValueError(f"A la instalación de Tesseract le falta {relativo}.")
                shutil.copyfile(fuente, candidato)
            else:
                _descargar_idioma(Path(relativo).stem, candidato)
            final.parent.mkdir(parents=True, exist_ok=True)
            candidato.replace(final)
        _, disponibles = _leer_idiomas(exe, destino)
        if idiomas - disponibles:
            raise ValueError("Tesseract no pudo leer los datos preparados.")
    return "--tessdata-dir", str(destino)


def iniciar_preparacion():
    """Abre un solo trabajo de instalación y devuelve el futuro sin bloquear la interfaz."""
    global _preparacion
    if os.name != "nt":
        return None
    with _inicio_lock:
        if _preparacion is not None and (
                not _preparacion.done() or _preparacion.exception() is None):
            return _preparacion
        resultado = _preparacion = Future()

        def preparar():
            try:
                exe = motor_instalado() or _instalar_motor()
                _preparar_datos(exe, set(_HUELLAS))
            except (OSError, ValueError) as exc:
                _log.warning("Tesseract OCR pendiente: %s", exc)
                resultado.set_exception(exc)
            else:
                resultado.set_result(exe)

        Thread(target=preparar, name="Tesseract OCR", daemon=True).start()
        return resultado


def preparar_ocr(idioma, *, orientacion=False):
    """Obtiene el motor y el directorio de datos para una operación de OCR."""
    idiomas = set(idioma.split("+"))
    if any(not _CODIGO.fullmatch(codigo) for codigo in idiomas):
        raise ValueError("Indica códigos de idioma de Tesseract separados con +.")
    exe = motor_instalado()
    try:
        if not exe:
            ingreso = iniciar_preparacion()
            if ingreso is None:
                raise ValueError("Tesseract OCR no está instalado.")
            while True:
                comprobar()
                try:
                    exe = ingreso.result(timeout=0.2)
                    break
                except EsperaAgotada:
                    if ingreso.done():
                        raise
        if orientacion and "osd" not in idiomas:
            try:
                return exe, _preparar_datos(exe, idiomas | {"osd"})
            except (OSError, ValueError) as exc:
                _log.warning("Detección de orientación pendiente: %s", exc)
        return exe, _preparar_datos(exe, idiomas)
    except (OSError, ValueError) as exc:
        raise ValueError(f"No se pudo preparar Tesseract OCR. {exc}") from exc
