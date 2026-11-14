"""Instalación aislada de servidores LSP."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from utils.paths_utils import get_appdata_dir


def raiz() -> Path:
    ruta = Path(get_appdata_dir()) / "lsp"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _confirmar(confirmar, detalles):
    if confirmar:
        try:
            return bool(confirmar(detalles))
        except Exception:
            return False
    return True


def local_candidates(extension):
    base = raiz()
    node_bin = base / "node" / "node_modules" / ".bin"
    venv_bin = base / "venv" / ("Scripts" if os.name == "nt" else "bin")
    if extension in (".py", ".pyw"):
        return [venv_bin / ("pylsp.exe" if os.name == "nt" else "pylsp"),
                node_bin / ("pyright-langserver.cmd" if os.name == "nt"
                            else "pyright-langserver"),
                node_bin / "pyright-langserver"]
    if extension in (".ts", ".tsx", ".js", ".jsx"):
        return [node_bin / ("typescript-language-server.cmd"
                            if os.name == "nt" else "typescript-language-server"),
                node_bin / "typescript-language-server"]
    return []


def instalar(lenguaje, confirmar=None):
    lenguaje = str(lenguaje or "python").lower()
    if lenguaje in ("python", "py"):
        if shutil.which("pyright-langserver") or shutil.which("pylsp"):
            return {"ok": True, "mensaje": "Ya hay un LSP de Python instalado."}
        detalles = {"lenguaje": "python", "paquete": "python-lsp-server"}
        if not _confirmar(confirmar, detalles):
            return {"ok": False, "cancelado": True}
        venv = raiz() / "venv"
        py = shutil.which("python") or shutil.which("py")
        if not py:
            return {"ok": False, "error": "Falta Python para instalar pylsp."}
        try:
            subprocess.run([py, "-m", "venv", str(venv)], check=True, timeout=180)
            exe = venv / ("Scripts/python.exe" if os.name == "nt"
                          else "bin/python")
            proc = subprocess.run([str(exe), "-m", "pip", "install",
                                   "python-lsp-server[all]"],
                                  capture_output=True, text=True, timeout=900)
            if proc.returncode != 0:
                return {"ok": False,
                        "error": (proc.stderr or proc.stdout or "pip falló")[-1200:]}
            return {"ok": True, "mensaje": "pylsp instalado en la carpeta aislada."}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if lenguaje in ("typescript", "javascript", "js", "ts"):
        detalles = {"lenguaje": "typescript",
                    "paquete": "typescript-language-server"}
        if not _confirmar(confirmar, detalles):
            return {"ok": False, "cancelado": True}
        if not shutil.which("npm"):
            return {"ok": False, "error": "Falta Node/npm para instalar el LSP."}
        destino = raiz() / "node"
        try:
            proc = subprocess.run(
                ["npm", "install", "--prefix", str(destino), "typescript",
                 "typescript-language-server"],
                capture_output=True, text=True, timeout=900)
            if proc.returncode != 0:
                return {"ok": False,
                        "error": (proc.stderr or proc.stdout or "npm falló")[-1200:]}
            return {"ok": True, "mensaje": "typescript-language-server instalado."}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": False, "error": f"LSP no soportado: {lenguaje}"}
