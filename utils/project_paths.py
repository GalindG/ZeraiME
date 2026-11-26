"""Rutas canónicas para herramientas del proyecto y raíces autorizadas."""

import os
from pathlib import Path

from model.agent_loop_settings import obtener
from utils.paths_utils import ruta_peligrosa


def escritorio():
    if os.name == "nt":
        import ctypes

        buffer = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buffer) == 0:
            return Path(buffer.value)
    return Path.home() / "Desktop"


def protegida(ruta):
    if ruta_peligrosa(str(ruta)):
        return True
    for variable in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        valor = os.environ.get(variable)
        if valor and ruta.is_relative_to(Path(valor).resolve()):
            return True
    return False


def raices(workspace):
    candidatas = [workspace, escritorio(), *obtener()["raices_permitidas"]]
    resultado = []
    for candidata in candidatas:
        if not isinstance(candidata, (str, Path)) or not candidata:
            continue
        raiz = Path(os.path.expandvars(str(candidata))).expanduser()
        if not raiz.is_absolute():
            continue
        try:
            raiz = raiz.resolve()
        except (OSError, RuntimeError):
            continue
        if not protegida(raiz) and raiz not in resultado:
            resultado.append(raiz)
    return resultado


def resolver(nombre, workspace, *, todas=False):
    """Resuelve hasta los ancestros existentes y rechaza dispositivos y ADS."""
    if nombre is None:
        return None
    texto = os.path.expandvars(str(nombre).strip().strip("\"'"))
    if not texto or texto.startswith(("\\\\", "//")):
        return None
    if os.name != "nt":
        texto = texto.replace("\\", os.sep)
    try:
        candidato = Path(texto).expanduser()
        if ".." in candidato.parts or (candidato.anchor and not candidato.is_absolute()):
            return None
        if os.name == "nt" and any(":" in parte or Path(parte).is_reserved()
                                   for parte in candidato.parts if parte != candidato.anchor):
            return None
        base = Path(workspace).resolve()
        candidato = (base / candidato).resolve()
        permitidas = raices(base) if todas else (base,)
        if protegida(candidato) or not any(candidato.is_relative_to(raiz) for raiz in permitidas):
            return None
        return candidato
    except (OSError, RuntimeError, ValueError):
        return None


def relativa(ruta, workspace):
    ruta = Path(ruta)
    try:
        return str(ruta.relative_to(Path(workspace).resolve()))
    except ValueError:
        return str(ruta)
