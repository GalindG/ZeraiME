"""Configuración persistente de MCP en %APPDATA%/ZeraiME/mcp."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from utils.paths_utils import get_appdata_dir

DEFAULTS = {
    "enabled": True,
    "provider": "api",
    "allow_local": False,
    "confirm_before_install": True,
    "confirm_runtime_install": True,
    "max_candidates": 3,
    "timeout": 30,
}


def raiz() -> Path:
    ruta = Path(get_appdata_dir()) / "mcp"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def ruta_instalados() -> Path:
    return raiz() / "installed.json"


def ruta_ajustes() -> Path:
    return raiz() / "config.json"


def _leer_json(ruta, defecto):
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else defecto
    except Exception:
        return defecto


def _escribir_json(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(ruta.suffix + ".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    os.replace(temporal, ruta)


def ajustes() -> dict:
    datos = dict(DEFAULTS)
    datos.update(_leer_json(ruta_ajustes(), {}))
    return datos


def guardar_ajustes(datos):
    actual = ajustes()
    actual.update(dict(datos or {}))
    _escribir_json(ruta_ajustes(), actual)
    return actual


def api_activa(config=None) -> bool:
    if config is None:
        try:
            from model.config_manager import cargar_configuracion
            config = cargar_configuracion()
        except Exception:
            config = {}
    return bool(config.get("modo_api_chat") or config.get("modo_api_codigo"))


def slug(nombre) -> str:
    base = re.sub(r"[^a-z0-9._-]+", "-", str(nombre or "").lower()).strip("-")
    return base[:70] or "mcp"


def ruta_pendiente() -> Path:
    return raiz() / "pending.json"


def guardar_pendiente(datos):
    _escribir_json(ruta_pendiente(), dict(datos or {}))


def leer_pendiente():
    return _leer_json(ruta_pendiente(), {})


def limpiar_pendiente():
    try:
        ruta_pendiente().unlink(missing_ok=True)
    except OSError:
        pass


def directorio_servidor(server_id) -> Path:
    ruta = raiz() / "servers" / slug(server_id)
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta
