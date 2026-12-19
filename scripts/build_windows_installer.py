"""Compile the committed Windows desktop app with a private Python runtime."""

import argparse
import io
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
APP_FILES = (
    "VERSION", "LICENSE", "README.md", "launcher.pyw", "main.py", "main_qt.py",
    "requirements.txt", "crear_acceso_directo.py", "perfil_activo.txt",
    "zeraime.ico", "zeraime-morado.ico", "zeraime-variada.ico",
    "zeraime-variada-aero-dark-naranja.ico",
    "docker-compose.yml", "docker-compose.quality.yml", "docker", "model", "resources",
    "services", "utils", "view", "view_qt",
)
RUNTIME_DIRS = ("DLLs", "Lib", "include", "libs", "tcl")
RUNTIME_FILES = (
    "python.exe", "pythonw.exe", "python312.dll", "python3.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt",
)


def stage_app(app):
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    source = subprocess.check_output(
        ["git", "archive", "--format=zip", revision, "--", *APP_FILES], cwd=ROOT
    )
    with ZipFile(io.BytesIO(source)) as archive:
        archive.extractall(app)
    version = (app / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("VERSION debe contener tres números separados por puntos.")
    (app / "REVISION").write_text(revision + "\n", encoding="ascii")
    return version


def stage_python(runtime, requirements, prepared_packages):
    base = Path(sys.base_prefix)
    runtime.mkdir()
    for name in RUNTIME_FILES:
        shutil.copy2(base / name, runtime / name)
    for name in RUNTIME_DIRS:
        shutil.copytree(
            base / name, runtime / name,
            ignore=shutil.ignore_patterns("__pycache__", "site-packages"),
        )

    packages = runtime / "Lib" / "site-packages"
    if prepared_packages is None:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-compile", "--target",
             str(packages), "-r", str(requirements)], check=True
        )
    else:
        shutil.copytree(prepared_packages, packages, ignore=shutil.ignore_patterns(".local-browsers"))

    browsers = runtime.parent / "browsers"
    if prepared_packages is not None:
        prepared_browsers = (
            prepared_packages / "playwright" / "driver" / "package" / ".local-browsers"
        )
        if prepared_browsers.is_dir():
            shutil.copytree(prepared_browsers, browsers, ignore=shutil.ignore_patterns(".links"))
    env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(browsers))
    python = str(runtime / "python.exe")
    subprocess.run([python, "-I", "-m", "playwright", "install", "chromium"],
                   cwd=requirements.parent, env=env, check=True)
    links = browsers / ".links"
    if links.is_dir():
        for registration in links.iterdir():
            registration.unlink()
        links.rmdir()

    # Console stubs generated with --target are bound to the build machine's Python.
    scripts = packages / "bin"
    if scripts.is_dir():
        shutil.rmtree(scripts)
    subprocess.run(
        [python, "-I", "-c",
         "import PySide6.QtWidgets, tkinter, PIL.Image, pymupdf, langchain, "
         "pywinauto, faster_whisper, playwright.sync_api; "
         "assert tkinter.Tcl().eval('info patchlevel'); "
         "from playwright.sync_api import sync_playwright; "
         "pw = sync_playwright().start(); browser = pw.chromium.launch(); "
         "browser.close(); pw.stop()"],
        cwd=requirements.parent, env=env, check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", default=shutil.which("ISCC.exe"), help="Ruta a ISCC.exe")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--prepared-packages", type=Path, help="Destino limpio de pip --target")
    args = parser.parse_args()
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        parser.error("Se requiere CPython 3.12 de 64 bits para Windows.")
    if not args.iscc:
        parser.error("Agrega Inno Setup al PATH o indica --iscc.")
    compiler = Path(args.iscc).resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="pack-", dir=output) as temporary:
        payload = Path(temporary)
        app = payload / "app"
        version = stage_app(app)
        stage_python(payload / "python", app / "requirements.txt", args.prepared_packages)
        subprocess.run(
            [str(compiler), "/Qp", f"/DAppVersion={version}", f"/DPayload={payload}",
             f"/O{output}", str(ROOT / "scripts" / "installer" / "ZeraiME.iss")],
            check=True,
        )
    print(output / f"ZeraiME-{version}-Setup-x64.exe")


if __name__ == "__main__":
    main()
