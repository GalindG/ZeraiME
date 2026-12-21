"""Selecciona la carpeta antes de crear la sesión y de exponer herramientas."""
import os
from pathlib import Path
import re
from services.chat_rapido import normalizar


def escritorio():
    if os.name == "nt":
        import ctypes
        ruta = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 16, None, 0, ruta) == 0 and ruta.value:
            return Path(ruta.value)
    else:
        archivo = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"user-dirs.dirs"
        if archivo.is_file():
            for linea in archivo.read_text(encoding="utf8").splitlines():
                if linea.startswith("XDG_DESKTOP_DIR="):
                    ruta = Path(linea.split("=",1)[1].strip('"').replace("$HOME",str(Path.home())))
                    if ruta.is_absolute() and ruta != Path.home():
                        return ruta
    return Path.home() / "Desktop"


def predeterminado():
    return Path.home() / "ZeraiME" / "Proyectos" / "Mi proyecto"


def carpeta_trabajo(ruta):
    if ruta and Path(ruta).is_absolute() and Path(ruta).is_dir():
        return Path(ruta).resolve()
    base = predeterminado()
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def destino_pedido(texto):
    s = normalizar(texto)
    if not re.search(r"\b(?:en|al|a) (?:mi |el )?(?:escritorio|desktop)\b", s):
        return None
    if not re.search(r"\b(?:proyecto|archivos|carpeta|crea|haz|hazme|guarda|genera)\b", s):
        return None
    if re.search(r"\b(?:no|nunca|evita) (?:\w+ ){0,4}(?:escritorio|desktop)\b", s):
        return None
    pedido = re.search(r'\b(?:carpeta|directorio) (?:llamad[ao]|con (?:el )?nombre|de nombre)\s+'
                       r'(?:"([^"]+)"|«([^»]+)»|([^\s,;]+))', texto, re.I)
    nombre = next((g for g in pedido.groups() if g), "proyecto") if pedido else "proyecto"
    if not re.fullmatch(r"[\w-][\w -]{0,79}", nombre) or nombre != nombre.strip():
        raise ValueError("Elige un nombre de carpeta sin rutas ni caracteres especiales.")
    base = escritorio().resolve()
    destino = base/nombre
    if destino.is_symlink() or destino.resolve().parent != base or (destino.exists() and not destino.is_dir()):
        raise ValueError("Ya existe un archivo o enlace en ese destino. Elige otra carpeta.")
    return destino
