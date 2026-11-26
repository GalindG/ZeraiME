"""Runtime y registro dinámico de servidores MCP."""
from __future__ import annotations

import re
import threading

from services.mcp import catalog, config, secrets
from services.mcp.client import MCPClient, MCPError
from services.tools.registro import Tool, quitar, registrar

_CLIENTES = {}
_REGISTRADAS = set()
_REGISTRADOS_TODOS = False
_LOCK = threading.RLock()


def _api_ok():
    if not config.api_activa():
        raise MCPError("MCP está disponible por ahora solo con API.")
    return True


def _cliente(entry):
    sid = entry["id"]
    with _LOCK:
        cliente = _CLIENTES.get(sid)
        if cliente is not None:
            return cliente
    if entry.get("tipo") == "remote":
        from services.mcp.remote_client import MCPRemoteClient
        remoto = entry.get("remote") or {}
        url = remoto.get("url") or entry.get("url") or ""
        headers = {}
        for item in remoto.get("headers") or []:
            if isinstance(item, dict) and item.get("name"):
                headers[str(item["name"])] = str(item.get("value") or "")
        from services.mcp import oauth as _oauth
        from services.mcp import secrets as _secrets
        headers = {k: _secrets.desproteger(v) for k, v in headers.items()}
        token_provider = None
        if entry.get("oauth") or remoto.get("oauth"):
            token_provider = lambda forzar=False: _oauth.access_token(
                entry, forzar=forzar)
        cliente = MCPRemoteClient(
            url, headers=headers,
            timeout=config.ajustes().get("timeout", 30),
            transport=remoto.get("type") or "streamable-http",
            token_provider=token_provider)
    else:
        if not entry.get("comando"):
            raise MCPError("El servidor MCP no tiene comando de arranque.")
        cliente = MCPClient(entry["comando"], entry.get("args") or [],
                            cwd=entry.get("cwd") or None,
                            env=secrets.desproteger_env(entry.get("env") or {}),
                            timeout=config.ajustes().get("timeout", 30))
    cliente.start()
    with _LOCK:
        _CLIENTES[sid] = cliente
    return cliente


def validar(server_id):
    _api_ok()
    entry = catalog.obtener(server_id)
    if not entry:
        return {"ok": False, "error": "MCP no instalado"}
    try:
        cliente = _cliente(entry)
        cliente.initialize()
        tools = cliente.list_tools()
        catalog.actualizar(entry["id"], estado="ok", tools=[t.name for t in tools],
                           ultimo_error="", validado=True)
        return {"ok": True, "tools": tools, "entry": catalog.obtener(entry["id"])}
    except Exception as exc:
        catalog.actualizar(entry["id"], estado="error",
                           ultimo_error=f"{type(exc).__name__}: {exc}")
        return {"ok": False, "error": str(exc)}


def listar_tools(server_id):
    entry = catalog.obtener(server_id)
    if not entry:
        return []
    if not entry.get("tools"):
        validar(server_id)
        entry = catalog.obtener(server_id) or entry
    return list(entry.get("tools") or [])


def llamar(server_id, tool, argumentos=None):
    _api_ok()
    entry = catalog.obtener(server_id)
    if not entry:
        raise MCPError("MCP no instalado")
    cliente = _cliente(entry)
    try:
        try:
            resultado = cliente.call_tool(tool, argumentos or {})
        except MCPError as exc:
            if "Initialize" not in str(exc):
                raise
            cliente.initialize()
            resultado = cliente.call_tool(tool, argumentos or {})
        catalog.actualizar(entry["id"], estado="ok", ultimo_error="")
        return resultado
    except Exception as exc:
        catalog.actualizar(entry["id"], estado="error",
                           ultimo_error=f"{type(exc).__name__}: {exc}")
        raise


def _nombre_tool(server_id, tool):
    limpio = re.sub(r"[^A-Za-z0-9_]+", "_", str(tool or "")).strip("_") or "tool"
    return f"mcp__{config.slug(server_id).replace('-', '_')}__{limpio}"[:64]


def _params_schema(schema):
    props = (schema or {}).get("properties") or {}
    required = set((schema or {}).get("required") or [])
    params = {}
    for nombre, meta in props.items():
        if not isinstance(meta, dict):
            meta = {}
        tipo = str(meta.get("type") or "string")
        if tipo not in ("string", "number", "boolean", "integer"):
            tipo = "string"
        params[str(nombre)] = {
            "tipo": "boolean" if tipo == "boolean" else
                    "number" if tipo in ("number", "integer") else "string",
            "requerido": nombre in required,
            "descripcion": str(meta.get("description") or "")[:160],
        }
    return params


def registrar_tools(entry):
    if isinstance(entry, str):
        entry = catalog.obtener(entry) or {}
    if not entry.get("id"):
        return []
    sid = entry["id"]
    if not entry.get("enabled", True):
        return []
    validacion = validar(sid)
    if not validacion.get("ok"):
        return []
    cliente = _cliente(entry)
    try:
        herramientas = cliente.list_tools()
    except Exception:
        return []
    registradas = []
    for item in herramientas:
        nombre = _nombre_tool(sid, item.name)
        if nombre in _REGISTRADAS:
            registradas.append(nombre)
            continue
        read_only = bool((item.annotations or {}).get("readOnlyHint"))
        tool = Tool(
            nombre,
            f"[MCP {entry.get('titulo') or sid}] {item.description or item.name}",
            (lambda p, s=sid, n=item.name: llamar(s, n, p)),
            _params_schema(item.input_schema),
            ("mcp",), riesgo="auto" if read_only else "confirmar",
        )
        registrar(tool)
        _REGISTRADAS.add(nombre)
        registradas.append(nombre)
    return registradas


def registrar_todos(force=False):
    global _REGISTRADOS_TODOS
    if not config.api_activa():
        return []
    if _REGISTRADOS_TODOS and not force:
        return []
    registradas = []
    for entry in catalog.listar():
        try:
            registradas.extend(registrar_tools(entry))
        except Exception:
            continue
    _REGISTRADOS_TODOS = True
    return registradas


def desregistrar(server_id=None):
    with _LOCK:
        objetivo = [n for n in list(_REGISTRADAS)
                    if server_id is None or n.startswith(
                        "mcp__" + config.slug(server_id).replace("-", "_") + "__")]
        for nombre in objetivo:
            quitar(nombre)
            _REGISTRADAS.discard(nombre)
        return objetivo


def detener(server_id=None):
    with _LOCK:
        ids = [server_id] if server_id else list(_CLIENTES)
        for sid in ids:
            cliente = _CLIENTES.pop(sid, None)
            if cliente:
                try:
                    cliente.close()
                except Exception:
                    pass


def estado(server_id):
    entry = catalog.obtener(server_id)
    if not entry:
        return {"ok": False, "error": "MCP no instalado"}
    try:
        cliente = _cliente(entry)
        if getattr(cliente, "tipo", "") == "remote":
            return {"ok": True, "estado": "remoto",
                    "logs": cliente.logs()[-20:], "entry": entry}
        return {"ok": cliente.proc is not None and cliente.proc.poll() is None,
                "estado": "activo" if cliente.proc and cliente.proc.poll() is None else "detenido",
                "logs": cliente.logs()[-20:], "entry": entry}
    except Exception as exc:
        return {"ok": False, "estado": "error", "error": str(exc), "entry": entry}
