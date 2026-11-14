"""Subagentes API de solo lectura con allowlist y presupuesto propio."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROLES = {
    "explorador": {
        "descripcion": "Explora código y devuelve hallazgos con rutas exactas.",
        "tools": ("listar", "leer", "buscar", "localizar", "simbolos",
                  "lsp_diagnosticos", "lsp_definicion", "lsp_referencias"),
    },
    "revisor": {
        "descripcion": "Revisa calidad, errores, pruebas y riesgos.",
        "tools": ("listar", "leer", "buscar", "simbolos", "probar",
                  "lsp_diagnosticos", "lsp_definicion", "lsp_referencias"),
    },
    "investigador": {
        "descripcion": "Investiga fuentes y resume evidencia para una decisión.",
        "tools": ("leer_web", "buscar_web", "investigar", "notas_leer"),
    },
}


def _api_activa():
    from model.config_manager import cargar_configuracion
    from services.mcp import config as mcp_config
    return mcp_config.api_activa(cargar_configuracion())


def _perfil():
    from model.provider_config import api_disponible, obtener_config_api
    perfil = obtener_config_api("codigo")
    if not api_disponible(perfil):
        return None
    return perfil


def _hash_archivos(archivos):
    h = hashlib.sha256()
    for ruta in archivos or []:
        try:
            p = Path(ruta)
            h.update(str(p).encode())
            h.update(str(p.stat().st_mtime_ns).encode())
            h.update(str(p.stat().st_size).encode())
        except OSError:
            h.update(str(ruta).encode())
    return h.hexdigest()[:20]


def _cache_dir():
    from utils.paths_utils import get_appdata_dir
    ruta = Path(get_appdata_dir()) / "cache" / "subagents"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _cache_leer(clave):
    try:
        return json.loads((_cache_dir() / f"{clave}.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def _cache_guardar(clave, datos):
    try:
        (_cache_dir() / f"{clave}.json").write_text(
            json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _recortar(texto, max_chars=2400):
    texto = str(texto or "")
    if len(texto) <= max_chars:
        return texto
    return texto[:max_chars] + "\n[...resultado de subagente truncado...]"


def _herramientas(rol):
    from services.tools import registro
    from services.tools.catalogo import registrar_catalogo
    registrar_catalogo()
    permitidas = ROLES[rol]["tools"]
    salida = []
    for nombre in permitidas:
        tool = registro.obtener(nombre)
        if tool is not None:
            salida.append(tool)
    return salida


def ejecutar(rol, tarea, archivos=None, *, max_pasos=12, max_tokens=6000,
             debe_detenerse=None, evento_cb=None):
    rol = str(rol or "explorador").lower()

    def _evento(estado, paso=0, **extra):
        if evento_cb:
            try:
                evento_cb({"tipo": "subagente", "rol": rol, "estado": estado,
                           "paso": paso, **extra})
            except Exception:
                pass

    if rol not in ROLES:
        return {"ok": False, "error": f"Rol desconocido: {rol}"}
    if not _api_activa():
        return {"ok": False, "error": "Los subagentes están disponibles por ahora solo con API."}
    perfil = _perfil()
    if not perfil:
        return {"ok": False, "error": "Configura un perfil API válido para subagentes."}
    archivos = list(archivos or [])
    clave = hashlib.sha256(
        (rol + "\n" + str(tarea) + "\n" + _hash_archivos(archivos)).encode()
    ).hexdigest()[:24]
    cache = _cache_leer(clave)
    if cache and cache.get("resumen"):
        _evento("cache", cache=True)
        return {"ok": True, "resumen": cache["resumen"], "cache": True,
                "rol": rol}
    from services.api_client import ClienteAPIOnline
    from services.context_budget import estimar_tokens
    herramientas = _herramientas(rol)
    if not herramientas:
        return {"ok": False, "error": "No hay tools de lectura disponibles."}
    cliente = ClienteAPIOnline(
        perfil.get("api_key", ""), perfil.get("base_url", ""),
        perfil.get("modelo_codigo") or perfil.get("modelo_chat"),
        temperature=0.1, max_tokens=min(int(max_tokens or 6000), 6000),
        timeout=min(120, int(perfil.get("timeout") or 120)),
        tools=[t.esquema_json() for t in herramientas],
        parametros=dict(perfil.get("parametros") or {}),
        token_param=perfil.get("token_param", "max_tokens"),
        context_window=perfil.get("context_window", 1_000_000),
        rol="codigo", tools_mode="si",
    )
    sistema = (
        f"Eres un subagente de ZeraiME con rol {rol}. {ROLES[rol]['descripcion']} "
        "Trabajas SOLO con las herramientas de lectura permitidas. No escribes "
        "archivos, no ejecutas comandos de escritura y no delegas a otros "
        "subagentes. Devuelve un resumen estructurado con: hallazgos, riesgos, "
        "archivos y recomendación. Cita rutas y líneas exactas. Si no tienes "
        "evidencia suficiente, dilo."
    )
    mensajes = [
        {"role": "system", "content": sistema},
        {"role": "user", "content": f"Tarea: {tarea}\nArchivos: "
                                    f"{', '.join(map(str, archivos)) or 'los relevantes'}"},
    ]
    inicio = time.monotonic()
    for paso in range(1, max(1, int(max_pasos or 12)) + 1):
        _evento("pensando", paso, max_pasos=max_pasos)
        if debe_detenerse and debe_detenerse():
            _evento("cancelado", paso)
            return {"ok": False, "error": "Subagente cancelado."}
        if sum(estimar_tokens(m) for m in mensajes) > 60000:
            mensajes = mensajes[:2] + mensajes[-8:]
        try:
            respuesta = cliente.invoke(mensajes)
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if respuesta.incompleto:
            return {"ok": False, "error": str(respuesta.error or "respuesta incompleta")}
        calls = respuesta.tool_calls or []
        if not calls:
            resumen = str(respuesta or "").strip()
            _cache_guardar(clave, {"resumen": resumen, "rol": rol,
                                   "segundos": round(time.monotonic() - inicio, 2)})
            _evento("listo", paso, max_pasos=max_pasos)
            return {"ok": True, "resumen": resumen, "rol": rol, "cache": False}
        mensajes.append({"role": "assistant", "content": str(respuesta or ""),
                         "tool_calls": calls})
        for call in calls:
            funcion = (call.get("function") or {})
            nombre = funcion.get("name") or ""
            try:
                argumentos = json.loads(funcion.get("arguments") or "{}")
            except ValueError:
                argumentos = {}
            permitidas = {t.nombre for t in herramientas}
            if nombre not in permitidas:
                contenido = f"ERROR: tool {nombre} no permitida para subagente."
            else:
                tool = next(t for t in herramientas if t.nombre == nombre)
                _evento("tool", paso, tool=nombre)
                try:
                    contenido = str(tool.ejecutar(argumentos or {}))
                except Exception as exc:
                    contenido = f"ERROR: {type(exc).__name__}: {exc}"
            mensajes.append({"role": "tool", "tool_call_id": call.get("id"),
                             "content": _recortar(contenido)})
    return {"ok": False, "error": "El subagente agotó sus pasos sin cerrar."}


def delegar_varios(tareas, *, max_concurrency=2, debe_detenerse=None):
    tareas = list(tareas or [])
    if not tareas:
        return []
    limite = max(1, min(int(max_concurrency or 2), 3, len(tareas)))
    with ThreadPoolExecutor(max_workers=limite) as pool:
        futuros = [pool.submit(ejecutar, t.get("rol", "explorador"),
                               t.get("tarea", ""), t.get("archivos") or [],
                               max_pasos=t.get("max_pasos", 12),
                               debe_detenerse=debe_detenerse,
                               evento_cb=t.get("evento_cb"))
                   for t in tareas]
        return [f.result() for f in futuros]
