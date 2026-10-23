import os
import json
import threading
from pathlib import Path

_DEFAULT_MODELO_CHAT = "hf.co/QuantFactory/Gemma-2-2B-ArliAI-RPMax-v1.1-GGUF:Q4_K_M"
_DEFAULT_MODELO_CODIGO = "qwen2.5-coder:3b"

_DEFAULT_API_KEY = "(pon tu api aqui)"
_DEFAULT_API_BASE_URL = "https://api.deepseek.com/v1"
_DEFAULT_API_MODEL_CHAT = "deepseek-flash"
_DEFAULT_API_MODEL_CODE = "deepseek-flash"

_APPDATA = os.environ.get("APPDATA")
if _APPDATA:
    _CONFIG_DIR = Path(_APPDATA) / "ZeraiME"
else:
    _CONFIG_DIR = Path.home() / ".zeraime"

_CONFIG_PATH = _CONFIG_DIR / "config_modelos.json"

_DEFAULTS = {
    "MODELO_CHAT": _DEFAULT_MODELO_CHAT,
    "MODELO_CODIGO": _DEFAULT_MODELO_CODIGO,
    "API_KEY": _DEFAULT_API_KEY,
    "API_BASE_URL": _DEFAULT_API_BASE_URL,
    "API_MODEL_CHAT": _DEFAULT_API_MODEL_CHAT,
    "API_MODEL_CODE": _DEFAULT_API_MODEL_CODE,
}

_lock_config = threading.Lock()


def _leer_archivo() -> dict:
    try:
        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                contenido = json.load(f)
            if isinstance(contenido, dict):
                return contenido
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def _cargar_config_modelos():
    datos = dict(_DEFAULTS)
    contenido = _leer_archivo()
    for clave in _DEFAULTS:
        valor = contenido.get(clave)
        if isinstance(valor, str) and valor.strip():
            datos[clave] = valor.strip()

    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        combinado = dict(contenido)
        for clave, valor in _DEFAULTS.items():
            if not (isinstance(combinado.get(clave), str) and combinado.get(clave).strip()):
                combinado[clave] = valor
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(combinado, f, indent=4, ensure_ascii=False)
    except OSError:
        pass

    return datos


_config = _cargar_config_modelos()

MODELO_CHAT = _config["MODELO_CHAT"]
MODELO_CODIGO = _config["MODELO_CODIGO"]


def obtener_config_api() -> dict:
    """Devuelve la configuración de API releyendo el archivo (aplica sin reiniciar)."""
    with _lock_config:
        contenido = _leer_archivo()

    api = {
        "api_key": _DEFAULT_API_KEY,
        "base_url": _DEFAULT_API_BASE_URL,
        "modelo_chat": _DEFAULT_API_MODEL_CHAT,
        "modelo_codigo": _DEFAULT_API_MODEL_CODE,
    }
    mapeo = {
        "api_key": "API_KEY",
        "base_url": "API_BASE_URL",
        "modelo_chat": "API_MODEL_CHAT",
        "modelo_codigo": "API_MODEL_CODE",
    }
    for destino, clave in mapeo.items():
        valor = contenido.get(clave)
        if isinstance(valor, str) and valor.strip():
            api[destino] = valor.strip()
    return api


def guardar_config_api(api_key=None, base_url=None, modelo_chat=None,
                       modelo_codigo=None) -> None:
    with _lock_config:
        contenido = _leer_archivo()
        if not contenido:
            contenido = dict(_DEFAULTS)
        if api_key is not None:
            contenido["API_KEY"] = api_key.strip()
        if base_url is not None:
            contenido["API_BASE_URL"] = base_url.strip()
        if modelo_chat is not None:
            contenido["API_MODEL_CHAT"] = modelo_chat.strip()
        if modelo_codigo is not None:
            contenido["API_MODEL_CODE"] = modelo_codigo.strip()
        try:
            _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(contenido, f, indent=4, ensure_ascii=False)
        except OSError:
            pass


def api_key_configurada(api_key: str) -> bool:
    if not api_key or not api_key.strip():
        return False
    return "(pon tu api" not in api_key.strip().lower()


# ---------------------------------------------------------------- búsqueda web

_BUSQUEDA_PATH = _CONFIG_DIR / "config_busqueda.json"

_BUSQUEDA_DEFAULTS = {
    "SEARXNG_URL": "http://localhost:8888",
    "BRAVE_KEY": "",
    "TAVILY_KEY": "",
    "REWRITE_LLM": False,
}


def _leer_config_busqueda() -> dict:
    try:
        if _BUSQUEDA_PATH.exists():
            with open(_BUSQUEDA_PATH, "r", encoding="utf-8") as f:
                contenido = json.load(f)
            if isinstance(contenido, dict):
                return contenido
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def obtener_config_busqueda() -> dict:
    """Config de búsqueda (relee el archivo: aplica sin reiniciar)."""
    with _lock_config:
        contenido = _leer_config_busqueda()

    cfg = {
        "searxng_url": _BUSQUEDA_DEFAULTS["SEARXNG_URL"],
        "brave_key": _BUSQUEDA_DEFAULTS["BRAVE_KEY"],
        "tavily_key": _BUSQUEDA_DEFAULTS["TAVILY_KEY"],
        "rewrite_llm": _BUSQUEDA_DEFAULTS["REWRITE_LLM"],
    }
    mapeo = {
        "searxng_url": "SEARXNG_URL",
        "brave_key": "BRAVE_KEY",
        "tavily_key": "TAVILY_KEY",
    }
    for destino, clave in mapeo.items():
        valor = contenido.get(clave)
        if isinstance(valor, str) and valor.strip():
            cfg[destino] = valor.strip()
    if isinstance(contenido.get("REWRITE_LLM"), bool):
        cfg["rewrite_llm"] = contenido["REWRITE_LLM"]

    # Crear el archivo con defaults la primera vez (sin pisar lo existente).
    try:
        combinado = dict(contenido)
        for clave, valor in _BUSQUEDA_DEFAULTS.items():
            if clave not in combinado:
                combinado[clave] = valor
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(_BUSQUEDA_PATH, "w", encoding="utf-8") as f:
            json.dump(combinado, f, indent=4, ensure_ascii=False)
    except OSError:
        pass
    return cfg


def guardar_config_busqueda(searxng_url=None, brave_key=None, tavily_key=None,
                            rewrite_llm=None) -> None:
    with _lock_config:
        contenido = _leer_config_busqueda() or dict(_BUSQUEDA_DEFAULTS)
        if searxng_url is not None:
            contenido["SEARXNG_URL"] = searxng_url.strip()
        if brave_key is not None:
            contenido["BRAVE_KEY"] = brave_key.strip()
        if tavily_key is not None:
            contenido["TAVILY_KEY"] = tavily_key.strip()
        if rewrite_llm is not None:
            contenido["REWRITE_LLM"] = bool(rewrite_llm)
        try:
            _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(_BUSQUEDA_PATH, "w", encoding="utf-8") as f:
                json.dump(contenido, f, indent=4, ensure_ascii=False)
        except OSError:
            pass
