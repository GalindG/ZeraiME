"""Búsqueda FTS5 de sesiones con fallback textual."""
from __future__ import annotations

import json
import re
import sqlite3

from . import store

_TABLA = "sesiones_fts"


def _conectar():
    store.raiz()
    return sqlite3.connect(str(store.ruta_db()))


def _texto_json(valor) -> str:
    if isinstance(valor, str):
        return valor
    try:
        return json.dumps(valor or {}, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return str(valor or "")


def _datos_sesion(sid):
    carpeta = store.carpeta(sid, crear=False)
    session = store.leer_json(carpeta / store.SESSION_NAME, {}) or {}
    mensajes = store.leer_jsonl(carpeta / store.MESSAGES_NAME)
    resumenes = store.leer_json(carpeta / store.SUMMARIES_NAME, {}) or {}
    plan = store.leer_json(carpeta / store.PLAN_NAME, {}) or {}
    notas = store.leer_json(carpeta / store.NOTES_NAME, {}) or {}
    return session, mensajes, resumenes, plan, notas


def _texto_resumen(resumenes) -> str:
    if not isinstance(resumenes, dict):
        return ""
    actual = resumenes.get("actual") or {}
    return str(actual.get("texto") or "")


def _asegurar_tabla(conexion):
    conexion.execute(
        f"CREATE VIRTUAL TABLE IF NOT EXISTS {_TABLA} USING fts5("
        "id UNINDEXED, titulo, objetivo, resumen, notas, mensajes, "
        "archivos, tags, workspace)"
    )


def reindexar() -> int:
    total = 0
    conexion = None
    try:
        conexion = _conectar()
        with conexion:
            _asegurar_tabla(conexion)
            conexion.execute(f"DELETE FROM {_TABLA}")
            for sid in store.listar_ids():
                try:
                    session, mensajes, resumenes, plan, notas = _datos_sesion(sid)
                except Exception:
                    continue
                _insertar(conexion, session, mensajes, resumenes, plan, notas)
                total += 1
            conexion.commit()
    except sqlite3.Error:
        return 0
    finally:
        if conexion is not None:
            conexion.close()
    return total


def _insertar(conexion, session, mensajes, resumenes, plan, notas):
    sid = str(session.get("id") or "")
    if not sid:
        return
    mensajes_texto = "\n".join(
        str(m.get("texto") or "") for m in (mensajes or [])
        if isinstance(m, dict))
    conexion.execute(f"DELETE FROM {_TABLA} WHERE id = ?", (sid,))
    conexion.execute(
        f"INSERT INTO {_TABLA} (id, titulo, objetivo, resumen, notas, mensajes, "
        "archivos, tags, workspace) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            sid,
            str(session.get("title") or ""),
            str(session.get("objective") or ""),
            _texto_resumen(resumenes),
            _texto_json(notas),
            mensajes_texto,
            _texto_json(session.get("files") or []),
            _texto_json(session.get("tags") or []),
            str(session.get("workspace") or ""),
        ),
    )


def indexar(sid) -> bool:
    conexion = None
    try:
        session, mensajes, resumenes, plan, notas = _datos_sesion(sid)
        if not session:
            return False
        conexion = _conectar()
        with conexion:
            _asegurar_tabla(conexion)
            _insertar(conexion, session, mensajes, resumenes, plan, notas)
            conexion.commit()
        return True
    except (sqlite3.Error, OSError, ValueError):
        return False
    finally:
        if conexion is not None:
            conexion.close()


def _consulta(texto: str) -> str:
    tokens = re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ]+", texto or "")
    return " AND ".join(f'"{token}"' for token in tokens[:12])


def _fallback(texto: str, limite: int):
    buscado = str(texto or "").lower()
    salida = []
    for sid in store.listar_ids():
        try:
            session, mensajes, resumenes, plan, notas = _datos_sesion(sid)
        except Exception:
            continue
        texto_total = " ".join([
            str(session.get("title") or ""),
            str(session.get("objective") or ""),
            str(session.get("workspace") or ""),
            _texto_resumen(resumenes),
            _texto_json(notas),
            " ".join(str(m.get("texto") or "") for m in mensajes),
        ]).lower()
        if buscado in texto_total:
            salida.append({
                "id": sid,
                "titulo": session.get("title") or sid,
                "objetivo": session.get("objective") or "",
                "resumen": _texto_resumen(resumenes),
                "workspace": session.get("workspace") or "",
                "updated_at": session.get("updated_at") or 0,
            })
        if len(salida) >= limite:
            break
    return salida


def buscar(texto: str, limite: int = 80) -> list:
    texto = str(texto or "").strip()
    if not texto:
        return []
    consulta = _consulta(texto)
    if not consulta:
        return []
    conexion = None
    try:
        conexion = _conectar()
        with conexion:
            _asegurar_tabla(conexion)
            filas = conexion.execute(
                f"SELECT id, titulo, objetivo, resumen, workspace, rank "
                f"FROM {_TABLA} WHERE {_TABLA} MATCH ? "
                "ORDER BY rank LIMIT ?", (consulta, int(limite))).fetchall()
            if not filas:
                return _fallback(texto, limite)
            return [{
                "id": fila[0],
                "titulo": fila[1] or fila[0],
                "objetivo": fila[2] or "",
                "resumen": fila[3] or "",
                "workspace": fila[4] or "",
            } for fila in filas]
    except sqlite3.Error:
        return _fallback(texto, limite)
    finally:
        if conexion is not None:
            conexion.close()
