"""Perfiles compatibles con OpenAI, migración y escritura atómica de configuración."""
from __future__ import annotations

import copy
import ipaddress
import json
import os
import shutil
import tempfile
from urllib.parse import urlsplit

FIELDS = {"api_key": "API_KEY", "base_url": "API_BASE_URL", "modelo_chat": "API_MODEL_CHAT", "modelo_codigo": "API_MODEL_CODE"}


def es_endpoint_local(url):
    host = urlsplit(url).hostname or ""
    if host.lower() in {"localhost", "localhost.localdomain"}:
        return True
    try:
        return ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _normalizar(profile):
    p = dict(profile)
    url = str(p.get("base_url") or "").strip().rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("La URL debe ser http(s), sin credenciales incrustadas")
    p["base_url"] = url
    for name in ("api_key", "modelo_chat", "modelo_codigo"):
        p[name] = str(p.get(name) or "").strip()
    if not p["modelo_chat"] or not p["modelo_codigo"]:
        raise ValueError("Indica los modelos de chat y código")
    p["requiere_clave"] = bool(p.get("requiere_clave", not es_endpoint_local(url)))
    # Perfiles antiguos: 32K/8K era el default histórico, no una elección real.
    # DeepSeek documenta 1M de contexto y 384K de salida máxima para sus modelos
    # actuales. Se migra solo el default antiguo; un valor distinto se respeta.
    if (parsed.hostname == "api.deepseek.com" and p.get("context_window") in (None, 32768)
            and p.get("max_tokens") in (None, 8192)
            and "contexto" not in p):
        p["context_window"] = 1000000
        p["max_tokens"] = 65536
    for name, default, minimum, maximum in (
            ("max_tokens", 8192, 128, 384000),
            ("context_window", 32768, 2048, 2000000),
            ("timeout", 180, 5, 1800)):
        try:
            p[name] = int(p.get(name, default))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Valor inválido: {name}") from exc
        if not minimum <= p[name] <= maximum:
            raise ValueError(f"{name} debe estar entre {minimum} y {maximum}")
    if p["max_tokens"] >= p["context_window"]:
        raise ValueError("El contexto debe ser mayor que la salida máxima")
    p["tools_nativas"] = p.get("tools_nativas", "auto")
    if p["tools_nativas"] not in {"auto", "si", "no"}:
        raise ValueError("Tools nativas: auto, si o no")
    p["vision"] = None if p.get("vision") is None else bool(p["vision"])
    p["parametros"] = dict(p.get("parametros") or {})
    p["token_param"] = p.get("token_param", "max_completion_tokens" if parsed.hostname == "api.openai.com" else "max_tokens")
    if p["token_param"] not in {"max_tokens", "max_completion_tokens"}:
        raise ValueError("Parámetro de tokens no compatible")
    contexto = dict(p.get("contexto") or {})
    contexto.setdefault("reserva_salida", min(p["max_tokens"], 65536))
    contexto.setdefault("umbral_compactacion", 0.70)
    contexto.setdefault("limite_salida_tool", 8000)
    contexto.setdefault("tokens_salida_protegidos", 40000)
    contexto.setdefault("max_resumen", 2000)
    contexto.setdefault("turnos_resumen_incremental", 6)
    contexto.setdefault("mensajes_recientes", 10)
    contexto.setdefault("tokens_imagen", 1024)
    p["contexto"] = contexto
    return p


def _estado():
    from model import constantes as c
    raw = c._leer_archivo()
    profiles = copy.deepcopy(raw.get("API_PROFILES") or {})
    if not profiles:
        legacy = {dest: raw.get(src, c._DEFAULTS[src]) for dest, src in FIELDS.items()}
        profiles = {"default": _normalizar(legacy)}
    active = raw.get("API_ACTIVE_PROFILE", "default")
    if active not in profiles:
        active = next(iter(profiles))
    return raw, profiles, active, dict(raw.get("API_ROLE_PROFILES") or {})


def listar_perfiles_api():
    from model import constantes as c
    with c._lock_config:
        _, profiles, active, roles = _estado()
        return {"perfiles": profiles, "activo": active, "roles": roles}


def obtener_config_api(rol=None):
    from services.run_context import actual
    run = actual()
    if run and run.config.get("_proveedores"):
        return dict(run.config["_proveedores"].get(rol or "chat") or {})
    from model import constantes as c
    with c._lock_config:
        _, profiles, active, roles = _estado()
        name = roles.get(rol, active)
        if name not in profiles:
            name = active
        return {**credenciales(_normalizar(profiles[name])), "perfil": name}


def credenciales(perfil):
    # La variable de entorno solo puede viajar al endpoint oficial.
    if perfil.get("base_url", "").rstrip("/") == "https://api.openai.com/v1" and not perfil.get("api_key"):
        return {**perfil, "api_key": os.environ.get("OPENAI_API_KEY", "")}
    return perfil


def _guardar(raw):
    from model import constantes as c
    path = c._CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not raw.get("API_CONFIG_VERSION"):
        shutil.copy2(path, path.with_suffix(".pre-v2.json"))
    raw["API_CONFIG_VERSION"] = 2
    name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            name = stream.name
            json.dump(raw, stream, indent=2, ensure_ascii=False)
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def guardar_perfil_api(nombre, valores, *, activar=True, roles=None):
    from model import constantes as c
    nombre = str(nombre or "").strip()
    if not nombre or len(nombre) > 80:
        raise ValueError("Nombre de perfil vacío o demasiado largo")
    with c._lock_config:
        raw, profiles, active, assigned = _estado()
        profile = dict(profiles.get(nombre) or {})
        if profile and valores.get("base_url", profile.get("base_url")) != profile.get("base_url"):
            profile = {}
        if not profile:
            # Compatibilidad con clientes que solo asignan la URL. Nunca copiar
            # una credencial ni los parámetros de otro servidor.
            profile = {key: profiles[active].get(key) for key in ("modelo_chat", "modelo_codigo")}
        profile.update(valores)
        profiles[nombre] = _normalizar(profile)
        if activar:
            active = nombre
        if roles is not None:
            for role, name in roles.items():
                if role not in {"chat", "codigo", "vision"} or name not in profiles:
                    raise ValueError("Asignación de rol/proveedor inválida")
            assigned.update(roles)
        raw.update(API_PROFILES=profiles, API_ACTIVE_PROFILE=active, API_ROLE_PROFILES=assigned)
        for dest, src in FIELDS.items():
            raw[src] = profiles[active][dest]
        _guardar(raw)


def api_disponible(config):
    from model.constantes import api_key_configurada
    return (not config.get("requiere_clave", not es_endpoint_local(config.get("base_url", "")))
            or api_key_configurada(config.get("api_key", "")))


def modelo_vision_api(config, rol):
    modelo = config.get("modelo_vision") or config.get("modelo_codigo" if rol == "codigo" else "modelo_chat")
    capacidad = config.get("vision")
    if capacidad is None:
        capacidad = (bool(config.get("modelo_vision"))
                     or (urlsplit(config.get("base_url", "")).hostname == "api.deepseek.com"
                         and modelo == "deepseek-flash"))
    return modelo if capacidad else None


def perfil_vision_api(rol="vision"):
    for destino in dict.fromkeys((rol, "vision")):
        perfil = obtener_config_api(destino)
        modelo = modelo_vision_api(perfil, destino)
        if modelo and api_disponible(perfil):
            return {**perfil, "vision": True, "modelo_vision": modelo}
    return None
