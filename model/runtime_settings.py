"""Presupuestos locales editables por perfil, sin cambiar modelos ni personalidad."""
import os

DEFAULTS = {
    "chat_ctx": 4096, "codigo_ctx": 8192, "codigo_salida": 2048,
    "pasos_local": 64, "pasos_api": 200, "solo_cpu": False,
    "constructor_local": True, "modelo_vision": "moondream:latest",
    "revision_visual": False, "vision_local": False,
    "ollama_url": "http://127.0.0.1:11434", "clasificar_intencion": True,
    "acciones_estructuradas": True,
    "lote_local": 128,
    "hilos_local": 0,  # Ollama elige los hilos del equipo.
    "cache_prompts_mb": 0, "consultas_api": 6, "limite_api": 200,
}


def limite_peticiones(config, hibrido):
    """Si el límite guardado es inválido, evita el gasto hasta corregirlo."""
    key, maximo = ("consultas_api", 20) if hibrido else ("limite_api", 2000)
    agente = config.get("agente", {})
    if not isinstance(agente, dict):
        return 0
    valor = agente.get(key, DEFAULTS[key])
    if type(valor) not in (str, int):
        return 0
    try:
        return max(0, min(maximo, int(valor)))
    except ValueError:
        return 0


def obtener_ajustes(config=None):
    if config is None:
        from model.config_manager import cargar_configuracion
        config = cargar_configuracion()
    agente = config.get("agente")
    values = {**DEFAULTS, **(agente if isinstance(agente, dict) else {})}
    values["consultas_api"] = limite_peticiones(config, True)
    values["limite_api"] = limite_peticiones(config, False)
    for name, bajo, alto in (
        ("chat_ctx", 2048, 65536), ("codigo_ctx", 2048, 65536),
        ("codigo_salida", 256, 8192), ("lote_local", 32, 1024),
        ("hilos_local", 0, 32), ("cache_prompts_mb", 0, 4096),
        ("pasos_local", 1, 500), ("pasos_api", 1, 500),
    ):
        try:
            valor = int(values[name])
        except (TypeError, ValueError, OverflowError):
            valor = DEFAULTS[name]
        values[name] = max(bajo, min(alto, valor))
    values["codigo_salida"] = min(values["codigo_salida"], values["codigo_ctx"] // 2)
    for key in ("modelo_chat", "modelo_codigo", "directorio_modelos", "ollama_url"):
        if key in values and not isinstance(values[key], str):
            values[key] = DEFAULTS.get(key, "")
    url = (os.environ.get("OLLAMA_HOST") or values["ollama_url"]).strip() or DEFAULTS["ollama_url"]
    values["ollama_url"] = (url if "://" in url else "http://" + url).rstrip("/")
    return values
