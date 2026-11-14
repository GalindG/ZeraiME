"""Catálogo de servidores MCP instalados."""
from __future__ import annotations

import time

from services.mcp import config


def _datos():
    datos = config._leer_json(config.ruta_instalados(), {})
    if not isinstance(datos.get("servers"), dict):
        datos["servers"] = {}
    return datos


def listar():
    return list(_datos()["servers"].values())


def obtener(server_id):
    return _datos()["servers"].get(config.slug(server_id))


def guardar(entry):
    if not isinstance(entry, dict) or not entry.get("id"):
        raise ValueError("Entrada MCP inválida")
    datos = _datos()
    entry = dict(entry)
    entry["id"] = config.slug(entry["id"])
    entry.setdefault("instalado", time.time())
    entry.setdefault("estado", "desconocido")
    entry.setdefault("tools", [])
    datos["servers"][entry["id"]] = entry
    config._escribir_json(config.ruta_instalados(), datos)
    return entry


def actualizar(server_id, **campos):
    datos = _datos()
    sid = config.slug(server_id)
    entry = datos["servers"].get(sid)
    if not entry:
        return None
    entry.update(campos)
    entry["id"] = sid
    config._escribir_json(config.ruta_instalados(), datos)
    return entry


def eliminar(server_id):
    datos = _datos()
    sid = config.slug(server_id)
    entry = datos["servers"].pop(sid, None)
    config._escribir_json(config.ruta_instalados(), datos)
    return entry


def activar(server_id, activo=True):
    return actualizar(server_id, enabled=bool(activo), estado="ok" if activo else "deshabilitado")


def formatear_lista():
    servidores = listar()
    if not servidores:
        return "No hay servidores MCP instalados todavía."
    lineas = ["MCP instalados:"]
    for item in sorted(servidores, key=lambda x: x.get("titulo", x["id"])):
        estado = item.get("estado", "desconocido")
        activo = "activo" if item.get("enabled", True) else "deshabilitado"
        tools = ", ".join(item.get("tools") or []) or "sin tools detectadas"
        lineas.append(
            f"- {item.get('titulo') or item['id']} v{item.get('version', '?')} "
            f"[{activo}/{estado}] — {tools}")
    return "\n".join(lineas)
