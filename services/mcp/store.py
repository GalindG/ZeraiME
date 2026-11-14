"""Catálogo/caché de la MCP Store."""
from __future__ import annotations

import json
import threading
import time

import requests

from services.mcp import config, discovery

CACHE_TTL = 6 * 60 * 60
HEADERS = {"User-Agent": "ZeraiME/1.0 MCP store"}
CATEGORIAS = {
    "juegos": ("godot", "unity", "unreal", "game", "videojuego", "steam",
               "blender", "proteus"),
    "desarrollo": ("code", "git", "github", "filesystem", "python", "node",
                   "lsp", "debug", "test"),
    "web": ("web", "browser", "http", "fetch", "search", "scrape", "url"),
    "documentos": ("pdf", "office", "word", "excel", "document", "ocr",
                   "markdown", "latex"),
    "datos": ("sql", "database", "postgres", "sqlite", "data", "csv",
              "analytics"),
    "sistema": ("system", "windows", "shell", "process", "files", "desktop"),
    "ia": ("ai", "llm", "model", "embedding", "rag", "agent", "vision"),
    "productividad": ("notion", "calendar", "task", "email", "slack",
                      "whatsapp", "notes"),
}
_LOCK = threading.RLock()
_ULTIMO = {"ts": 0, "error": "", "actualizando": False}


def ruta_cache():
    return config.raiz() / "store.json"


def _leer():
    try:
        datos = json.loads(ruta_cache().read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _guardar(datos):
    try:
        ruta_cache().write_text(json.dumps(datos, ensure_ascii=False, indent=2),
                                encoding="utf-8")
    except OSError:
        pass


def _categoria(candidato):
    texto = " ".join(str(candidato.get(k) or "") for k in
                     ("titulo", "descripcion")).lower()
    for categoria, claves in CATEGORIAS.items():
        if any(clave in texto for clave in claves):
            return categoria
    return "otros"


def _normalizar(candidato):
    if not candidato:
        return None
    candidato = dict(candidato)
    candidato["categoria"] = _categoria(candidato)
    return candidato


def actualizar(forzar=False, limite=100):
    with _LOCK:
        datos = _leer()
        actualizado = float(datos.get("actualizado") or 0)
        if not forzar and datos.get("servidores") and time.time() - actualizado < CACHE_TTL:
            return datos
        if _ULTIMO["actualizando"]:
            return datos
        _ULTIMO["actualizando"] = True
    try:
        resp = requests.get(
            "https://registry.modelcontextprotocol.io/v0.1/servers",
            params={"version": "latest", "limit": max(1, min(int(limite), 100))},
            headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        servidores = []
        for item in (resp.json().get("servers") or []):
            cand = _normalizar(discovery._candidato_desde_registro(
                item.get("server") or {}))
            if cand:
                servidores.append(cand)
        datos = {"actualizado": time.time(), "servidores": servidores,
                 "error": ""}
        _guardar(datos)
        with _LOCK:
            _ULTIMO.update(ts=time.time(), error="")
        return datos
    except Exception as exc:
        with _LOCK:
            _ULTIMO.update(ts=time.time(), error=str(exc))
        datos = _leer()
        datos["error"] = str(exc)
        return datos
    finally:
        with _LOCK:
            _ULTIMO["actualizando"] = False


def actualizar_en_segundo_plano(callback=None):
    def trabajo():
        datos = actualizar(forzar=True)
        if callback:
            try:
                callback(datos)
            except Exception:
                pass
    hilo = threading.Thread(target=trabajo, daemon=True, name="zeraime-mcp-store")
    hilo.start()
    return hilo


def datos():
    cache = _leer()
    cache.setdefault("servidores", [])
    cache.setdefault("actualizado", 0)
    cache["error"] = _ULTIMO.get("error") or cache.get("error", "")
    cache["actualizando"] = bool(_ULTIMO.get("actualizando"))
    return cache


def servidores():
    return list(datos().get("servidores") or [])


def buscar(consulta=""):
    termino = str(consulta or "").strip().lower()
    if not termino:
        return servidores()
    salida = []
    for item in servidores():
        texto = " ".join(str(item.get(k) or "") for k in
                         ("titulo", "descripcion", "categoria", "server_name")).lower()
        if termino in texto:
            salida.append(item)
    return salida


def categorias():
    return sorted({s.get("categoria", "otros") for s in servidores()})


def por_categoria(categoria):
    if not categoria or categoria == "todo":
        return servidores()
    return [s for s in servidores() if s.get("categoria") == categoria]


def resumen():
    datos_ = datos()
    if datos_.get("actualizando"):
        return "Actualizando catálogo MCP…"
    if datos_.get("error") and not datos_.get("servidores"):
        return f"No pude descargar el catálogo: {datos_['error']}"
    if not datos_.get("servidores"):
        return "Catálogo MCP vacío; pulsa Actualizar catálogo."
    fecha = time.strftime("%d/%m/%Y %H:%M",
                          time.localtime(float(datos_.get("actualizado") or 0)))
    return f"{len(datos_['servidores'])} servidores MCP · actualizado {fecha}"
