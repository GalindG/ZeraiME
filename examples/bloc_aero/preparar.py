"""Prepara una copia del ejemplo revisado en una carpeta nueva."""
from pathlib import Path
import argparse
import shutil
import subprocess
import sys
import os

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1]))
from services.banco_visual import insertar
from services.entrega_directa import buscar_rustc


def preparar(destino):
    compilador = buscar_rustc()
    if not compilador:
        raise RuntimeError("Se requiere rustc para compilar el servidor.")
    destino.mkdir(parents=True, exist_ok=False)
    (destino/"tests").mkdir()
    shutil.copyfile(BASE/"main.rs",destino/"main.rs")
    shutil.copyfile(BASE/"prueba_visual.py",destino/"tests/prueba_visual.py")
    html = insertar((BASE/"plantilla.html").read_text(encoding="utf8"),"Aero azul suave")
    (destino/"index.html").write_text(html,encoding="utf8")
    env = os.environ.copy()
    rust = Path(compilador).resolve().parent
    linker = rust.parent/"lib/rustlib/x86_64-pc-windows-gnu/bin"
    if os.name == "nt" and linker.is_dir():
        env["PATH"] = os.pathsep.join([str(rust),str(linker),env["PATH"]])
    nombre = "BlocAero.exe" if os.name=="nt" else "BlocAero"
    subprocess.run([compilador,"--edition=2021","main.rs","-o",nombre],cwd=destino,env=env,check=True)
    print(destino/nombre)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destino",type=Path,help="Carpeta nueva de salida")
    preparar(parser.parse_args().destino)
