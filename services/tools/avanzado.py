"""Gating de herramientas avanzadas: API activo o permiso local explícito."""


def permitido(config=None):
    if config is None:
        from model.config_manager import cargar_configuracion
        config = cargar_configuracion()
    api = bool(config.get("modo_api_codigo") or config.get("modo_api_chat"))
    local = bool((config.get("agente") or {}).get("herramientas_avanzadas_local"))
    return api or local


def exigir(config=None):
    if not permitido(config):
        raise PermissionError(
            "Herramientas avanzadas desactivadas en modo local. Actívalas en Ajustes "
            "o cambia a API.")
    return True
