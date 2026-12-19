"""Crea accesos directos para correr ZeraiME sin abrir el IDE.

Uso:
    python crear_acceso_directo.py                # Escritorio + Menú Inicio
    python crear_acceso_directo.py --arranque     # + iniciar con Windows
    python crear_acceso_directo.py --quitar-arranque   # elimina el auto-arranque

Los accesos apuntan al ``pythonw.exe`` del entorno virtual del proyecto si existe
(``.venv``/``venv``/``.env``/``env``); si no, al ``pythonw.exe`` de Python del
sistema. Si faltan dependencias de ``requirements.txt`` se instalan solas.
El selector define el icono del acceso y el avatar activo del perfil actual.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from model.avatar_assets import INCLUIDO, cargar_cuadros, datos_avatar, es_copia_anterior, icono_avatar
from utils.paths_utils import ICONO_APP, carpeta_datos

RAIZ = Path(__file__).resolve().parent
REQUISITOS = os.path.join(RAIZ, "requirements.txt")
LAUNCHER = os.path.join(RAIZ, "launcher.pyw")
NOMBRES_VENV = (".venv", "venv", ".env", "env")
NOMBRE_ATAJO = "ZeraiME.lnk"
ICONOS_PREDETERMINADOS = {
    INCLUIDO.name: "zeraime-morado.ico",
    "ZeraiMiniVariada": "zeraime-variada.ico",
}
NOMBRES_ICONO = {
    "zeraime.ico": "Frutiger Aero",
    "zeraime-morado.ico": "Morada",
    "zeraime-variada.ico": "Variada · Frutiger Aero",
    "zeraime-variada-aero-dark-naranja.ico": "Variada · Aero Dark naranja",
}
AVATAR_POR_VARIANTE = {
    "variada": "ZeraiMiniVariada",
    "blanco": "ZeraiMiniBlanco",
    "lavanda": "ZeraiMiniLavanda",
    "naranja": "ZeraiMiniNaranja",
}
NOMBRES_AVATAR = {
    INCLUIDO.name: "Zerai Mini",
    "ZeraiMiniVariada": "Zerai Mini Variada",
    "ZeraiMiniBlanco": "Zerai Mini Blanco",
    "ZeraiMiniLavanda": "Zerai Mini Lavanda",
    "ZeraiMiniNaranja": "Zerai Mini Naranja",
}


def _pythonw_candidatos():
    for nombre in NOMBRES_VENV:
        exe = RAIZ / nombre / "Scripts" / "pythonw.exe"
        if exe.is_file():
            yield str(exe)
    hermano = Path(sys.executable).with_name("pythonw.exe")
    if hermano.is_file():
        yield str(hermano)
    en_path = shutil.which("pythonw")
    if en_path:
        yield en_path


def _pythonw() -> str | None:
    return next(_pythonw_candidatos(), None)


def _python_exe(pythonw: str) -> str:
    exe = Path(pythonw).with_name("python.exe")
    if exe.is_file():
        return str(exe)
    return sys.executable


_CHECK_DEPS = r"""
import re, sys, importlib.metadata as md
faltan = []
for linea in open(sys.argv[1], encoding="utf-8"):
    linea = linea.strip()
    if not linea or linea.startswith("#"):
        continue
    nombre = re.split(r"[<>=!~\[\s;]", linea, 1)[0].strip()
    if not nombre:
        continue
    try:
        md.version(nombre)
    except Exception:
        faltan.append(nombre)
print("\n".join(faltan))
"""


def _dependencias_faltantes(python_exe: str) -> list[str]:
    if not os.path.isfile(REQUISITOS):
        return []
    try:
        salida = subprocess.run(
            [python_exe, "-c", _CHECK_DEPS, REQUISITOS],
            capture_output=True, text=True, check=True,
        ).stdout
    except Exception as e:
        print(f"[AVISO] No pude comprobar las dependencias ({e}).")
        return []
    return [linea.strip() for linea in salida.splitlines() if linea.strip()]


def _asegurar_dependencias(python_exe: str) -> bool:
    faltan = _dependencias_faltantes(python_exe)
    if not faltan:
        return True
    print(f"[INFO] Faltan {len(faltan)} dependencias: {', '.join(faltan)}")
    print("[INFO] Instalando requirements.txt automáticamente… (puede tardar)")
    try:
        subprocess.run([python_exe, "-m", "pip", "install", "-r", REQUISITOS], check=True)
    except Exception as e:
        print(f"[ERROR] No se pudieron instalar las dependencias: {e}")
        return False
    restantes = _dependencias_faltantes(python_exe)
    if restantes:
        print(f"[ERROR] Siguen faltando: {', '.join(restantes)}")
        return False
    return True


def _avatares_disponibles() -> dict:
    avatares = {}
    for raiz in (INCLUIDO.parent, Path(carpeta_datos("Avatares"))):
        for carpeta in sorted(raiz.iterdir()):
            if not carpeta.is_dir() or carpeta.name == "Zerai_Default":
                continue
            try:
                datos = datos_avatar(carpeta)
                if datos and (carpeta.name != INCLUIDO.name or not es_copia_anterior(carpeta, datos)):
                    avatares[carpeta.name] = (carpeta, datos)
            except (OSError, ValueError):
                continue
    return avatares


def _iconos_raiz() -> dict[Path, str | None]:
    iconos = {}
    for ruta in sorted(RAIZ.iterdir(), key=lambda archivo: archivo.name.casefold()):
        if ruta.suffix.casefold() != ".ico" or not ruta.is_file():
            continue
        nombre = re.sub(r"[^a-z0-9]", "", ruta.stem.casefold())
        avatar = None
        if nombre.startswith(("zeraime", "zeraimini")):
            variante_nombre = re.sub(r"^zerai(?:mini|me)(?:mini)?", "", nombre)
            avatar = next((variante for clave, variante in AVATAR_POR_VARIANTE.items()
                           if variante_nombre.startswith(clave)), INCLUIDO.name)
        iconos[ruta] = avatar
    return iconos


def _elegir_avatar(avatares: dict, activo: str) -> tuple[str, Path | None] | None:
    nombres = list(avatares)
    iconos_raiz = _iconos_raiz()
    ventana = tk.Tk()
    ventana.title("Crear acceso directo de ZeraiME")
    ventana.resizable(False, False)
    panel = ttk.Frame(ventana, padding=20)
    panel.grid(sticky="nsew")
    ttk.Label(panel, text="Avatar").grid(row=0, column=0, columnspan=2, sticky="w")
    selector = ttk.Combobox(
        panel, state="readonly", width=32, values=[NOMBRES_AVATAR.get(nombre, nombre) for nombre in nombres]
    )
    selector.grid(row=1, column=0, columnspan=2, pady=(6, 12), sticky="ew")
    predeterminado = activo if activo in avatares else INCLUIDO.name
    selector.current(nombres.index(predeterminado) if predeterminado in avatares else 0)
    ttk.Label(panel, text="Icono del acceso directo").grid(row=2, column=0, columnspan=2, sticky="w")
    selector_icono = ttk.Combobox(panel, state="readonly", width=32)
    selector_icono.grid(row=3, column=0, columnspan=2, pady=(6, 16), sticky="ew")
    iconos = []
    elegido = None

    def actualizar_iconos(evento=None):
        avatar = nombres[selector.current()]
        iconos[:] = [None] + [ruta for ruta, grupo in iconos_raiz.items() if grupo in (None, avatar)]
        selector_icono["values"] = ["Icono automático"] + [
            NOMBRES_ICONO.get(ruta.name.casefold(), ruta.stem) for ruta in iconos[1:]
        ]
        preferido = ICONOS_PREDETERMINADOS.get(avatar)
        selector_icono.current(next((i for i, ruta in enumerate(iconos[1:], 1)
                                     if ruta.name.casefold() == preferido), 0))

    def confirmar(evento=None):
        nonlocal elegido
        elegido = nombres[selector.current()], iconos[selector_icono.current()]
        ventana.destroy()

    actualizar_iconos()
    selector.bind("<<ComboboxSelected>>", actualizar_iconos)
    ttk.Button(panel, text="Cancelar", command=ventana.destroy).grid(row=4, column=0, sticky="e", padx=(0, 8))
    ttk.Button(panel, text="Crear acceso directo", command=confirmar).grid(row=4, column=1, sticky="e")
    ventana.bind("<Escape>", lambda evento: ventana.destroy())
    ventana.bind("<Return>", confirmar)
    selector.focus_set()
    ventana.mainloop()
    return elegido


def _icono_para(carpeta: Path, datos: dict) -> str:
    nombre_propio = ICONOS_PREDETERMINADOS.get(carpeta.name)
    propio = RAIZ / nombre_propio if nombre_propio else None
    if propio and propio.is_file():
        return str(propio)
    existente = icono_avatar(carpeta)
    if existente != Path(ICONO_APP) and existente.is_file():
        return str(existente)

    destino = Path(carpeta_datos("iconos-accesos")) / f"{carpeta.name}.ico"
    imagen, = cargar_cuadros(carpeta, datos, "reposo", 256, alfa_suave=True, max_cuadros=1)
    imagen.save(destino, format="ICO",
                sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return str(destino)


def _carpeta_special(nombre: str) -> str:
    try:
        import comtypes.client
        shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
        ruta = shell.SpecialFolders(nombre)
        if ruta:
            return str(ruta)
    except Exception:
        pass
    if nombre == "Desktop":
        return os.path.join(os.path.expanduser("~"), "Desktop")
    if nombre == "StartMenu":
        return os.path.join(
            os.getenv("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
    if nombre == "Startup":
        return os.path.join(
            os.getenv("APPDATA", ""), "Microsoft", "Windows", "Start Menu",
            "Programs", "Startup")
    return ""


def _crear_lnk(ruta_lnk: str, icono: str, pythonw: str) -> None:
    argumentos = f'"{LAUNCHER}"'
    comando = (
        "$ErrorActionPreference='Stop';"
        "$s=(New-Object -COM WScript.Shell).CreateShortcut($env:ZERAI_LNK);"
        "$s.TargetPath=$env:ZERAI_LNK_TARGET;$s.Arguments=$env:ZERAI_LNK_ARGS;"
        "$s.WorkingDirectory=$env:ZERAI_LNK_DIR;$s.IconLocation=$env:ZERAI_LNK_ICON;"
        "$s.Description='Asistente de voz ZeraiME';$s.Save()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
            env=dict(os.environ, ZERAI_LNK=ruta_lnk, ZERAI_LNK_TARGET=pythonw,
                     ZERAI_LNK_ARGS=argumentos, ZERAI_LNK_DIR=str(RAIZ), ZERAI_LNK_ICON=f"{icono},0"),
            check=True, capture_output=True,
        )
        return
    except Exception as e:
        print(f"[AVISO] PowerShell falló ({e}); intento con comtypes.")

    import comtypes.client
    shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
    atajo = shell.CreateShortCut(ruta_lnk)
    atajo.TargetPath = pythonw
    atajo.Arguments = argumentos
    atajo.WorkingDirectory = str(RAIZ)
    atajo.IconLocation = f"{icono},0"
    atajo.Description = "Asistente de voz ZeraiME"
    atajo.Save()


def main() -> int:
    ap = argparse.ArgumentParser(description="Crea accesos directos de ZeraiME.")
    ap.add_argument("--arranque", action="store_true",
                    help="Agrega también inicio automático con Windows.")
    ap.add_argument("--quitar-arranque", action="store_true",
                    help="Elimina el acceso directo de arranque con Windows.")
    args = ap.parse_args()

    if args.quitar_arranque:
        ruta = os.path.join(_carpeta_special("Startup"), NOMBRE_ATAJO)
        if os.path.exists(ruta):
            os.remove(ruta)
            print(f"[OK] Auto-arranque eliminado: {ruta}")
        else:
            print("[OK] No había auto-arranque que quitar.")
        return 0

    pythonw = _pythonw()
    if not pythonw:
        print("[ERROR] No encontré pythonw.exe (ni venv en el proyecto ni Python del "
              "sistema). Instala Python 3.12 y crea el venv.")
        return 1
    if not os.path.exists(LAUNCHER):
        print(f"[ERROR] No existe {LAUNCHER}.")
        return 1
    print(f"[INFO] Intérprete: {pythonw}")
    if not _asegurar_dependencias(_python_exe(pythonw)):
        print("[ERROR] Quedaron dependencias sin instalar; no se puede crear el acceso.")
        return 1

    from model.config_manager import cargar_configuracion, guardar_configuracion

    avatares = _avatares_disponibles()
    if not avatares:
        print("[ERROR] No se encontraron avatares disponibles.")
        return 1
    config = cargar_configuracion()
    seleccion = _elegir_avatar(avatares, config.get("avatar_activo"))
    if seleccion is None:
        return 0
    elegido, variante = seleccion
    icono = str(variante) if variante else _icono_para(*avatares[elegido])

    destinos = [
        ("Escritorio", os.path.join(_carpeta_special("Desktop"), NOMBRE_ATAJO)),
        ("Menú Inicio", os.path.join(_carpeta_special("StartMenu"), NOMBRE_ATAJO)),
    ]
    if args.arranque:
        destinos.append(
            ("Arranque con Windows",
             os.path.join(_carpeta_special("Startup"), NOMBRE_ATAJO)))

    for nombre, ruta in destinos:
        if not ruta or ruta == NOMBRE_ATAJO:
            print(f"[ERROR] No se pudo resolver la carpeta de {nombre}.")
            return 1
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        _crear_lnk(ruta, icono, pythonw)
        print(f"[OK] {nombre}: {ruta}")

    config = cargar_configuracion(config["_perfil"])
    config["avatar_activo"] = elegido
    config.pop("avatar_dir", None)
    if elegido == "ZeraiMiniVariada":
        config["icono_variante"] = icono
    else:
        config.pop("icono_variante", None)
    guardar_configuracion(config)
    print(f"\nListo: abre 'ZeraiME' para iniciar con {NOMBRES_AVATAR.get(elegido, elegido)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
