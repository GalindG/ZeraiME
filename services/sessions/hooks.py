"""Puentes tolerantes a fallos entre el runtime y las sesiones globales."""
from __future__ import annotations

import time

from . import manager


def _sid_actual() -> str:
    try:
        from services.run_context import actual
        run = actual()
        if run is not None:
            return str(run.session_id or "")
    except Exception:
        pass
    try:
        from services.tools import cache_proyecto
        return str(cache_proyecto.sesion_activa_id() or "")
    except Exception:
        return ""


def _workspace_actual() -> str:
    try:
        from utils.workspace import ruta_base
        return str(ruta_base() or "")
    except Exception:
        return ""


def _activo() -> bool:
    return manager.esta_activo()


def crear_desde_cache(sid, titulo="", objetivo="", workspace="") -> dict | None:
    if not _activo() or not sid:
        return None
    try:
        return manager.crear(sid=str(sid), titulo=titulo or objetivo or "Sesión",
                             objetivo=objetivo or "", workspace=workspace or _workspace_actual())
    except Exception:
        return None


def sincronizar_cache(datos: dict, sid=None) -> bool:
    if not _activo():
        return False
    sid = str(sid or _sid_actual() or "")
    if not sid:
        return False
    datos = dict(datos or {})
    try:
        sesion = manager.asegurar(
            sid,
            titulo=datos.get("objetivo_proyecto") or datos.get("objetivo") or "Sesión",
            objetivo=datos.get("objetivo_proyecto") or datos.get("objetivo") or "",
            workspace=_workspace_actual(),
        )
        cambios = {}
        if datos.get("objetivo_proyecto"):
            cambios["objective"] = str(datos["objetivo_proyecto"])
            cambios["title"] = str(datos["objetivo_proyecto"])[:120]
        if datos.get("archivos"):
            cambios["files"] = list(datos["archivos"])
        if datos.get("resumen"):
            cambios["last_preview"] = str(datos["resumen"])[:240]
        if "agotado" in datos:
            cambios["status"] = "pausada" if datos.get("agotado") else "activa"
        if cambios:
            manager.actualizar(sid, **cambios)
        if datos.get("plan"):
            manager.guardar_plan(sid, datos["plan"])
        if datos.get("archivos"):
            manager.guardar_archivos(sid, datos["archivos"], datos.get("rutas") or {})
        if datos.get("ultimo_pensamiento"):
            manager.guardar_pensamiento(sid, datos["ultimo_pensamiento"])
        if datos.get("resumen"):
            manager.guardar_resumen(sid, datos["resumen"], motivo="turno")
        return bool(sesion)
    except Exception:
        return False


def mensajes(sid, lista) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.escribir_mensajes(sid, lista)
    except Exception:
        return False


def mensaje(sid, rol, texto, tipo="", canal="chat", ts=None, **extra) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.agregar_mensaje(sid, rol, texto, tipo, canal, ts, **extra)
    except Exception:
        return False


def plan(sid, valor) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_plan(sid, valor)
    except Exception:
        return False


def notas(sid, valor) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_notas(sid, valor)
    except Exception:
        return False


def archivos(sid, lista, rutas=None) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_archivos(sid, lista, rutas)
    except Exception:
        return False


def checkpoint(sid, valor) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_checkpoint(sid, valor)
    except Exception:
        return False


def evento(sid, tipo, **datos) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_evento(sid, tipo, **datos)
    except Exception:
        return False


def evento_actual(tipo, **datos) -> bool:
    if not _activo():
        return False
    sid = _sid_actual()
    return evento(sid, tipo, **datos) if sid else False


def resumen(sid, texto, motivo="incremental", tokens=0, fase="") -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_resumen(sid, texto, motivo=motivo,
                                       tokens=tokens, fase=fase)
    except Exception:
        return False


def usage(sid, usage_dict, estimado=0) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_usage(sid, usage_dict, estimado=estimado)
    except Exception:
        return False


def pensamiento(sid, texto) -> bool:
    if not _activo() or not sid:
        return False
    try:
        return manager.guardar_pensamiento(sid, texto)
    except Exception:
        return False


def latido(sid, tipo="actividad", **datos) -> bool:
    return evento(sid, tipo, ts=time.time(), **datos)
