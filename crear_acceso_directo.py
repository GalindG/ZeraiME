"""Crea accesos directos para correr ZeraiME sin abrir el IDE.

Uso:
    python crear_acceso_directo.py                # Escritorio + Menú Inicio
    python crear_acceso_directo.py --arranque     # + iniciar con Windows
    python crear_acceso_directo.py --quitar-arranque   # elimina el auto-arranque

Los accesos apuntan a ``.venv\\Scripts\\pythonw.exe launcher.pyw`` (sin consola).
"""
import argparse
import os
import shutil
import subprocess
import sys

from utils.paths_utils import ICONO_APP

RAIZ = os.path.dirname(os.path.abspath(__file__))
PYTHONW = os.path.join(RAIZ, ".venv", "Scripts", "pythonw.exe")
LAUNCHER = os.path.join(RAIZ, "launcher.pyw")
ICONO = ICONO_APP
NOMBRE_ATAJO = "ZeraiME.lnk"


def _generar_icono() -> str:
    if os.path.exists(ICONO):
        return ICONO
    try:
        from PIL import Image
        from utils.paths_utils import get_appdata_dir

        base = os.path.join(get_appdata_dir(), "Avatares")
        candidato = None
        if os.path.isdir(base):
            for nombre in sorted(os.listdir(base)):
                ruta = os.path.join(base, nombre, "cuerpo.png")
                if os.path.isfile(ruta):
                    candidato = ruta
                    break
        if not candidato:
            return ""
        imagen = Image.open(candidato).convert("RGBA")
        imagen.thumbnail((256, 256))
        imagen.save(
            ICONO, format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )
        print(f"[OK] Icono generado desde el avatar: {ICONO}")
        return ICONO
    except Exception as e:
        print(f"[AVISO] No se pudo generar el icono ({e}); se usará el default.")
        return ""


def _carpeta_special(nombre: str) -> str:
    try:
        import comtypes.client
        shell = comtypes.client.CreateObject("WScript.Shell")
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
    icono_ps = f"$s.IconLocation='{icono},0';" if icono else ""
    comando = (
        f"$s=(New-Object -COM WScript.Shell).CreateShortcut('{ruta_lnk}');"
        f"$s.TargetPath='{PYTHONW}';$s.Arguments='{argumentos}';"
        f"$s.WorkingDirectory='{RAIZ}';{icono_ps}"
        f"$s.Description='Asistente de voz ZeraiME';$s.Save()"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", comando],
            check=True, capture_output=True,
        )
        return
    except Exception as e:
        print(f"[AVISO] PowerShell falló ({e}); intento con comtypes.")

    import comtypes.client
    shell = comtypes.client.CreateObject("WScript.Shell")
    atajo = shell.CreateShortCut(ruta_lnk)
    atajo.TargetPath = PYTHONW
    atajo.Arguments = argumentos
    atajo.WorkingDirectory = RAIZ
    if icono:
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

    icono = _generar_icono()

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

    print("\nListo: doble clic en 'ZeraiME' para correrlo sin el IDE y sin consola.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
