"""Instalación aislada de paquetes MCP y runtimes faltantes."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import requests

from services.mcp import config


def runtime_faltante(candidato):
    kind = str(candidato.get("install_kind") or "")
    runtime = str(candidato.get("runtime") or "")
    if kind in ("npm", "npx") or runtime == "node":
        return [] if shutil.which("npm") and shutil.which("node") else ["node"]
    if kind == "pypi" or runtime == "python":
        return [] if shutil.which("python") or shutil.which("py") else ["python"]
    if kind == "oci" or runtime == "docker":
        return [] if shutil.which("docker") else ["docker"]
    return []


def instalar_runtime(nombre, confirmar=None):
    nombre = str(nombre or "").lower()
    comandos = {
        "node": ["winget", "install", "--id", "OpenJS.NodeJS.LTS", "--scope", "user",
                 "--accept-package-agreements", "--accept-source-agreements"],
        "python": ["winget", "install", "--id", "Python.Python.3.12", "--scope", "user",
                   "--accept-package-agreements", "--accept-source-agreements"],
        "docker": ["winget", "install", "--id", "Docker.DockerDesktop",
                   "--accept-package-agreements", "--accept-source-agreements"],
    }
    cmd = comandos.get(nombre)
    if not cmd:
        return {"ok": False, "error": f"Runtime no soportado: {nombre}"}
    if confirmar and not confirmar({"runtime": nombre, "comando": " ".join(cmd)}):
        return {"ok": False, "cancelado": True}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        ok = proc.returncode == 0
        return {"ok": ok, "salida": (proc.stdout or proc.stderr or "")[-2000:]}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _npm_install(candidato, destino):
    identificador = candidato.get("identifier") or ""
    version = candidato.get("version") or ""
    paquete = f"{identificador}@{version}" if version and version != "?" else identificador
    npm = shutil.which("npm") or "npm"
    cmd = [npm, "install", "--prefix", str(destino), "--ignore-scripts", paquete]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "npm install falló")[-1200:])
    return {
        "tipo": "npm",
        "comando": npm,
        "args": ["exec", "--prefix", str(destino), "--yes", "--", paquete],
        "cwd": str(destino),
    }


def _pypi_install(candidato, destino):
    venv = destino / "venv"
    py = shutil.which("python") or shutil.which("py")
    if not py:
        raise RuntimeError("Python no está disponible")
    subprocess.run([py, "-m", "venv", str(venv)], check=True, timeout=180)
    exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    paquete = candidato.get("identifier") or ""
    version = candidato.get("version") or ""
    paquete = f"{paquete}=={version}" if version and version != "?" else paquete
    proc = subprocess.run([str(exe), "-m", "pip", "install", paquete],
                          capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "pip install falló")[-1200:])
    scripts = list((venv / ("Scripts" if os.name == "nt" else "bin")).glob("*"))
    elegido = next((p for p in scripts
                    if p.suffix.lower() in (".exe", ".cmd", "")
                    and "python" not in p.name.lower()
                    and "pip" not in p.name.lower()), None)
    if elegido:
        comando = str(elegido)
    else:
        modulo = str(candidato.get("identifier") or "").replace("-", "_")
        comando = str(exe)
        return {"tipo": "pypi", "comando": comando,
                "args": ["-m", modulo], "cwd": str(destino)}
    return {"tipo": "pypi", "comando": comando, "args": [], "cwd": str(destino)}


def _mcpb_install(candidato, destino):
    paquete = candidato.get("package") or {}
    url = candidato.get("identifier") or ""
    if not str(url).startswith(("http://", "https://")):
        raise RuntimeError("El paquete MCPB no tiene URL descargable")
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    ruta = destino / "server.mcpb"
    ruta.write_bytes(resp.content)
    esperado = str(paquete.get("fileSha256") or "").lower()
    if esperado:
        import hashlib
        if hashlib.sha256(resp.content).hexdigest() != esperado:
            raise RuntimeError("El SHA-256 del MCPB no coincide")
    return {"tipo": "mcpb", "comando": str(ruta), "args": [], "cwd": str(destino)}


def instalar(candidato, confirmar=None):
    if not candidato:
        return {"ok": False, "error": "Candidato MCP vacío"}
    detalles = {
        "nombre": candidato.get("titulo"),
        "version": candidato.get("version"),
        "fuente": candidato.get("fuente"),
        "tipo": candidato.get("install_kind"),
        "repositorio": candidato.get("repositorio"),
        "comando": candidato.get("identifier"),
    }
    faltan = runtime_faltante(candidato)
    if faltan:
        return {"ok": False, "requiere_runtime": faltan,
                "detalles": detalles}
    if confirmar and not confirmar(detalles):
        return {"ok": False, "cancelado": True}
    sid = config.slug(candidato.get("id") or candidato.get("titulo"))
    destino = config.directorio_servidor(sid)
    backup = destino.with_name(f".{sid}.backup-{uuid.uuid4().hex[:8]}")
    tenia_anterior = destino.exists()
    if tenia_anterior:
        try:
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            destino.rename(backup)
        except OSError as exc:
            return {"ok": False, "error": f"No pude preparar la actualización: {exc}"}
    kind = candidato.get("install_kind")
    try:
        if kind == "npm":
            datos = _npm_install(candidato, destino)
        elif kind == "pypi":
            datos = _pypi_install(candidato, destino)
        elif kind == "mcpb":
            datos = _mcpb_install(candidato, destino)
        elif kind == "remote":
            datos = {"tipo": "remote", "comando": "", "args": [],
                     "remote": candidato.get("remote") or {}}
        else:
            if backup.exists():
                backup.rename(destino)
            return {"ok": False,
                    "error": ("Ese MCP no tiene un paquete instalable automático. "
                              "Revisa su repositorio o busca otra versión."),
                    "requiere_manual": True, "detalles": detalles}
        entry = {
            "id": sid,
            "titulo": candidato.get("titulo") or sid,
            "server_name": candidato.get("server_name") or "",
            "version": candidato.get("version") or "?",
            "fuente": candidato.get("fuente") or "",
            "repositorio": candidato.get("repositorio") or "",
            "website": candidato.get("website") or "",
            "tipo": datos.get("tipo") or kind,
            "comando": datos.get("comando") or "",
            "args": datos.get("args") or [],
            "cwd": datos.get("cwd") or str(destino),
            "env": {},
            "remote": datos.get("remote") or {},
            "enabled": True,
            "estado": "pendiente_validacion",
            "tools": [],
            "env_spec": candidato.get("env_spec") or [],
            "lock": {
                "version": candidato.get("version") or "?",
                "kind": kind,
                "identifier": candidato.get("identifier") or "",
                "source": candidato.get("fuente") or "",
                "installed_at": time.time(),
            },
        }
        from services.mcp import catalog
        catalog.guardar(entry)
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        return {"ok": True, "entry": entry}
    except Exception as exc:
        try:
            shutil.rmtree(destino, ignore_errors=True)
            if backup.exists():
                backup.rename(destino)
        except OSError:
            pass
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                "detalles": detalles}
