"""Configuración del bucle con valores de proyecto, perfil y entorno."""

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

DEFAULTS = json.loads(Path(__file__).with_name("agent_loop_defaults.json").read_text(encoding="utf-8"))
_actual = ContextVar("ajustes_bucle", default=None)


def obtener():
    actual = _actual.get()
    if actual is not None:
        return actual
    from services.run_context import actual as ejecucion

    run = ejecucion()
    perfil = run.config.get("agente", {}).get("loop_guard", {}) if run else {}
    ajustes = dict(DEFAULTS)
    for nombre, defecto in DEFAULTS.items():
        valor = (perfil or {}).get(nombre, defecto)
        variable = os.environ.get(f"ZERAI_LOOP_{nombre.upper()}")
        try:
            if variable is not None:
                valor = variable if isinstance(defecto, str) else json.loads(variable)
            if type(valor) is type(defecto) or isinstance(defecto, float) and type(valor) is int:
                ajustes[nombre] = valor
        except (ValueError, TypeError):
            continue
    ajustes["ventana"] = max(3, min(200, ajustes["ventana"]))
    ajustes["repeticiones"] = max(2, min(ajustes["ventana"], ajustes["repeticiones"]))
    for nombre in ("pasos_sin_avance", "pasos_aviso", "pasos_restriccion",
                   "pasos_aborto", "pasos_estado", "lectura_lineas", "lectura_bytes",
                   "timeout_comando", "salida_bytes"):
        ajustes[nombre] = max(1, ajustes[nombre])
    ajustes["similitud"] = max(0.0, min(1.0, ajustes["similitud"]))
    ajustes["temperatura"] = max(0.01, min(2.0, ajustes["temperatura"]))
    ajustes["repeat_penalty"] = max(0.5, min(2.0, ajustes["repeat_penalty"]))
    ajustes["compactacion"] = max(0.5, min(0.95, ajustes["compactacion"]))
    if ajustes["escritura_shell"] not in ("bloquear", "avisar"):
        ajustes["escritura_shell"] = "bloquear"
    return ajustes


@contextmanager
def usar():
    token = _actual.set(obtener())
    try:
        yield
    finally:
        _actual.reset(token)
