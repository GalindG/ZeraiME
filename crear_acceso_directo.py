"""Crea accesos directos para correr ZeraiME sin abrir el IDE.

Uso:
    python crear_acceso_directo.py                # Escritorio + Menú Inicio
    python crear_acceso_directo.py --arranque     # + iniciar con Windows
    python crear_acceso_directo.py --quitar-arranque   # elimina el auto-arranque

Los accesos apuntan a ``.venv\\Scripts\\pythonw.exe launcher.pyw`` (sin consola).
El selector define el icono del acceso y el avatar activo del perfil actual.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from model.avatar_assets import INCLUIDO, cargar_cuadros, datos_avatar, es_copia_anterior, icono_avatar
from utils.paths_utils import ICONO_APP, carpeta_datos

RAIZ = Path(__file__).resolve().parent
PYTHONW = os.path.join(RAIZ, ".venv", "Scripts", "pythonw.exe")
LAUNCHER = os.path.join(RAIZ, "launcher.pyw")
NOMBRE_ATAJO = "ZeraiME.lnk"
ICONOS_PROPIOS = {
    INCLUIDO.name: RAIZ / "zeraime-morado.ico",
    "ZeraiMiniVariada": RAIZ / "zeraime-variada.ico",
}
NOMBRES_AVATAR = {
    INCLUIDO.name: "Zerai Mini (morada)",
    "ZeraiMiniVariada": "Zerai Mini Variada",
    "ZeraiMiniBlanco": "Zerai Mini Blanco",
    "ZeraiMiniLavanda": "Zerai Mini Lavanda",
    "ZeraiMiniNaranja": "Zerai Mini Naranja",
}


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


def _elegir_avatar(avatares: dict, activo: str) -> str | None:
    nombres = list(avatares)
    ventana = tk.Tk()
    ventana.title("Crear acceso directo de ZeraiME")
    ventana.resizable(False, False)
    panel = ttk.Frame(ventana, padding=20)
    panel.grid(sticky="nsew")
    ttk.Label(panel, text="Elige el avatar de ZeraiME").grid(row=0, column=0, columnspan=2, sticky="w")
    selector = ttk.Combobox(
        panel, state="readonly", width=32, values=[NOMBRES_AVATAR.get(nombre, nombre) for nombre in nombres]
    )
    selector.grid(row=1, column=0, columnspan=2, pady=(8, 16), sticky="ew")
    predeterminado = activo if activo in avatares else INCLUIDO.name
    selector.current(nombres.index(predeterminado) if predeterminado in avatares else 0)
    elegido = None

    def confirmar(evento=None):
        nonlocal elegido
        elegido = nombres[selector.current()]
        ventana.destroy()

    ttk.Button(panel, text="Cancelar", command=ventana.destroy).grid(row=2, column=0, sticky="e", padx=(0, 8))
    ttk.Button(panel, text="Crear acceso directo", command=confirmar).grid(row=2, column=1, sticky="e")
    ventana.bind("<Escape>", lambda evento: ventana.destroy())
    ventana.bind("<Return>", confirmar)
    selector.focus_set()
    ventana.mainloop()
    return elegido


def _icono_para(carpeta: Path, datos: dict) -> str:
    propio = ICONOS_PROPIOS.get(carpeta.name)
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


def _crear_lnk(ruta_lnk: str, icono: str) -> None:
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
            env=dict(os.environ, ZERAI_LNK=ruta_lnk, ZERAI_LNK_TARGET=PYTHONW,
                     ZERAI_LNK_ARGS=argumentos, ZERAI_LNK_DIR=str(RAIZ), ZERAI_LNK_ICON=f"{icono},0"),
            check=True, capture_output=True,
        )
        return
    except Exception as e:
        print(f"[AVISO] PowerShell falló ({e}); intento con comtypes.")

    import comtypes.client
    shell = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
    atajo = shell.CreateShortCut(ruta_lnk)
    atajo.TargetPath = PYTHONW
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

    if not os.path.exists(PYTHONW):
        print(f"[ERROR] No existe {PYTHONW}. Crea el venv e instala requirements.txt.")
        return 1
    if not os.path.exists(LAUNCHER):
        print(f"[ERROR] No existe {LAUNCHER}.")
        return 1

    if args.quitar_arranque:
        ruta = os.path.join(_carpeta_special("Startup"), NOMBRE_ATAJO)
        if os.path.exists(ruta):
            os.remove(ruta)
            print(f"[OK] Auto-arranque eliminado: {ruta}")
        else:
            print("[OK] No había auto-arranque que quitar.")
        return 0

    from model.config_manager import cargar_configuracion, guardar_configuracion

    avatares = _avatares_disponibles()
    if not avatares:
        print("[ERROR] No se encontraron avatares disponibles.")
        return 1
    config = cargar_configuracion()
    elegido = _elegir_avatar(avatares, config.get("avatar_activo"))
    if elegido is None:
        return 0
    icono = _icono_para(*avatares[elegido])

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
        _crear_lnk(ruta, icono)
        print(f"[OK] {nombre}: {ruta}")

    config = cargar_configuracion(config["_perfil"])
    config["avatar_activo"] = elegido
    config.pop("avatar_dir", None)
    guardar_configuracion(config)
    print(f"\nListo: abre 'ZeraiME' para iniciar con {NOMBRES_AVATAR.get(elegido, elegido)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
