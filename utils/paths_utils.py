import os
import re
import sys


ICONO_APP = os.path.join(
    getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "zeraime.ico",
)


def get_appdata_dir() -> str:
    base = os.getenv("APPDATA") or os.getenv("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    ruta = os.path.join(base, "ZeraiME")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def carpeta_datos(*subcarpetas: str) -> str:
    ruta = os.path.join(get_appdata_dir(), *subcarpetas)
    os.makedirs(ruta, exist_ok=True)
    return ruta


def ruta_recurso_empaquetado(*partes: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, *partes)


_ARCHIVO_AVISO_DOCKER = "aviso_docker_visto.flag"


def aviso_docker_ya_visto() -> bool:
    ruta = os.path.join(get_appdata_dir(), _ARCHIVO_AVISO_DOCKER)
    return os.path.exists(ruta)


def marcar_aviso_docker_visto() -> None:
    ruta = os.path.join(get_appdata_dir(), _ARCHIVO_AVISO_DOCKER)
    try:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("visto")
    except Exception:
        pass


_RAICES_PROTEGIDAS = (
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
    "c:\\programdata",
    "c:\\$recycle.bin",
    "c:\\system volume information",
    "c:\\users\\default",
    "c:\\users\\public",
)


def normalizar_ruta(texto) -> str:
    """Limpia una ruta escrita por el usuario o el modelo.

    Quita comillas sobrantes, unifica separadores a ``\\``, colapsa barras
    repetidas (preservando el prefijo UNC ``\\\\``), expande ``~`` y ``%VAR%``
    y normaliza. No comprueba existencia: eso lo decide quien la use.
    """
    if texto is None:
        return ""
    s = str(texto).strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'`":
        s = s[1:-1].strip()
    s = s.strip().strip("\"'`").strip()
    if not s:
        return ""
    s = os.path.expandvars(s)
    s = os.path.expanduser(s)
    s = s.replace("/", "\\")
    unc = s.startswith("\\\\")
    s = re.sub(r"\\{2,}", lambda _m: "\\", s)
    if unc:
        s = "\\" + s
    try:
        s = os.path.normpath(s)
    except Exception:
        pass
    return s


def ruta_peligrosa(ruta) -> bool:
    """True si la ruta toca raíces del sistema, la raíz de una unidad o UNC.

    Estas rutas exigen confirmación antes de abrir/organizar/eliminar; no se
    auto-aprueban aunque la tool sea de tier ``auto``.
    """
    r = normalizar_ruta(ruta).lower().rstrip("\\")
    if not r:
        return False
    if r.startswith("\\\\"):
        return True
    if re.fullmatch(r"[a-z]:", r):
        return True
    for base in _RAICES_PROTEGIDAS:
        if r == base or r.startswith(base + "\\"):
            return True
    return False
