"""Presupuestos locales editables por perfil, sin cambiar modelos ni personalidad."""
import os

DEFAULTS = {
    "chat_ctx": 4096, "codigo_ctx": 8192, "codigo_salida": 2048,
    "pasos_local": 64, "pasos_api": 200, "solo_cpu": False,
    "revision_visual": False, "vision_local": False,
    "ollama_url": "http://127.0.0.1:11434", "clasificar_intencion": True,
    "acciones_estructuradas": True,
    "lote_local": 128,
    "hilos_local": 8,
    "cache_prompts_mb": 0,
}


def obtener_ajustes(config=None):
    if config is None:
        from model.config_manager import cargar_configuracion
        config = cargar_configuracion()
    values = {**DEFAULTS, **(config.get("agente") or {})}
    for name in ("chat_ctx", "codigo_ctx"):
        values[name] = max(2048, min(65536, int(values[name])))
    values["codigo_salida"] = max(256, min(values["codigo_ctx"] // 2, int(values["codigo_salida"])))
    values["lote_local"] = max(32, min(1024, int(values["lote_local"])))
    values["hilos_local"] = max(1, min(32, int(values["hilos_local"])))
    values["cache_prompts_mb"] = max(0, min(4096, int(values['cache_prompts_mb'])))
    for name in ("pasos_local", "pasos_api"):
        values[name] = max(1, min(500, int(values[name])))
    url = os.environ.get("OLLAMA_HOST") or values["ollama_url"]
    values["ollama_url"] = (url if "://" in url else "http://" + url).rstrip("/")
    return values
