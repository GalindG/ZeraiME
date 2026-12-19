"""Instalación privada del servidor oficial sin modificar PATH ni servicios."""
import hashlib
import os
from pathlib import Path
import platform
import tarfile
import tempfile
import threading
import zipfile

import requests

_LOCK = threading.Lock()
RELEASE = "https://api.github.com/repos/ollama/ollama/releases/latest"


def _extraer(asset, destino, progreso):
    nombre = asset["name"]
    url = asset["browser_download_url"]
    digest = asset.get("digest") or ""
    if not url.startswith("https://github.com/ollama/ollama/releases/download/") or not digest.startswith("sha256:"):
        raise ValueError("No se pudo verificar el origen de Ollama")
    sha = hashlib.sha256()
    with tempfile.TemporaryFile(dir=destino.parent) as f:
        with requests.get(url, stream=True, timeout=(10, 90)) as r:
            r.raise_for_status()
            for bloque in r.iter_content(4 << 20):
                sha.update(bloque)
                f.write(bloque)
                if progreso:
                    progreso(int(100 * f.tell() / asset["size"]), "Descargando " + nombre)
        if "sha256:" + sha.hexdigest() != digest:
            raise ValueError("La descarga de Ollama no coincide con su SHA-256")
        f.seek(0)
        if nombre.endswith(".zip"):
            with zipfile.ZipFile(f) as z:
                z.extractall(destino)
        else:
            import zstandard
            with zstandard.ZstdDecompressor().stream_reader(f) as reader:
                with tarfile.open(fileobj=reader, mode="r|") as tar:
                    tar.extractall(destino, filter="data")


def instalar(progreso=None, *, amd=False):
    from model.constantes import _CONFIG_DIR
    sistema = platform.system().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64",
            "arm64": "arm64"}.get(platform.machine().lower())
    if sistema not in ("windows", "linux") or not arch:
        raise RuntimeError("Instala Ollama manualmente para esta plataforma")
    windows = sistema == "windows"
    base = f"ollama-{sistema}-{arch}"
    ext = ".zip" if windows else ".tar.zst"
    ruta = _CONFIG_DIR / "runtime" / (base + ("-amd" if amd else ""))
    relativo = "ollama.exe" if windows else "bin/ollama"
    with _LOCK:
        if (ruta / relativo).is_file():
            return str(ruta / relativo)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        res = requests.get(RELEASE, timeout=15)
        res.raise_for_status()
        assets = {a["name"]: a for a in res.json()["assets"]}
        with tempfile.TemporaryDirectory(dir=ruta.parent) as temp:
            stage = Path(temp) / "ollama"
            stage.mkdir()
            _extraer(assets[base + ext], stage, progreso)
            if amd and base + "-rocm" + ext in assets:
                _extraer(assets[base + "-rocm" + ext], stage, progreso)
            if not (stage / relativo).is_file():
                raise RuntimeError("El paquete no contiene el servidor de Ollama")
            stage.rename(ruta)
        return str(ruta / relativo)
