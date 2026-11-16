"""Almacenamiento global de sesiones en AppData."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from utils.atomic_store import escribir_json, escribir_texto

ROOT_ENV = "ZERAIME_SESSIONS_DIR"
INDEX_NAME = "index.json"
DELETED_NAME = "deleted.json"
DB_NAME = "sessions.db"
SESSION_NAME = "session.json"
MESSAGES_NAME = "messages.jsonl"
EVENTS_NAME = "events.jsonl"
SUMMARIES_NAME = "summaries.json"
PLAN_NAME = "plan.json"
NOTES_NAME = "notas.json"
FILES_NAME = "files.json"
CHECKPOINT_NAME = "checkpoint.json"
ARTIFACTS_NAME = "artifacts.json"
TOOLS_DIR = "tool_results"

_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.RLock()


def raiz(crear: bool = True) -> Path:
    override = os.environ.get(ROOT_ENV, "").strip()
    if override:
        base = Path(override)
    else:
        from utils.paths_utils import get_appdata_dir
        base = Path(get_appdata_dir()) / "sessions"
    if crear:
        base.mkdir(parents=True, exist_ok=True)
    return base


def sid_seguro(sid) -> str:
    sid = str(sid or "").strip()
    if not _ID_RE.fullmatch(sid):
        raise ValueError("Identificador de sesión inválido")
    return sid


def carpeta(sid, crear: bool = True) -> Path:
    ruta = raiz(crear) / sid_seguro(sid)
    if crear:
        ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def ruta(sid, nombre: str, crear: bool = True) -> Path:
    return carpeta(sid, crear) / nombre


def lock_sesion(sid) -> threading.RLock:
    sid = sid_seguro(sid)
    with _locks_guard:
        if sid not in _locks:
            _locks[sid] = threading.RLock()
        return _locks[sid]


def _leer_texto_plano(ruta_archivo: Path) -> str:
    try:
        return ruta_archivo.read_text(encoding="utf-8")
    except OSError:
        return ""


def leer_texto(ruta_archivo: Path) -> str:
    ruta_archivo = Path(ruta_archivo)
    if ruta_archivo.exists():
        return _leer_texto_plano(ruta_archivo)
    comprimido = ruta_archivo.with_name(ruta_archivo.name + ".gz")
    if comprimido.exists():
        try:
            with gzip.open(comprimido, "rt", encoding="utf-8") as flujo:
                return flujo.read()
        except (OSError, ValueError):
            return ""
    return ""


def escribir_texto_seguro(ruta_archivo: Path, texto: str) -> None:
    ruta_archivo = Path(ruta_archivo)
    escribir_texto(ruta_archivo, texto)
    comprimido = ruta_archivo.with_name(ruta_archivo.name + ".gz")
    if comprimido.exists():
        try:
            comprimido.unlink()
        except OSError:
            pass


def leer_json(ruta_archivo: Path, defecto=None):
    texto = leer_texto(ruta_archivo)
    if not texto:
        return defecto
    try:
        return json.loads(texto)
    except (TypeError, ValueError):
        return defecto


def escribir_json_seguro(ruta_archivo: Path, datos) -> None:
    ruta_archivo = Path(ruta_archivo)
    escribir_json(ruta_archivo, datos)
    comprimido = ruta_archivo.with_name(ruta_archivo.name + ".gz")
    if comprimido.exists():
        try:
            comprimido.unlink()
        except OSError:
            pass


def leer_jsonl(ruta_archivo: Path) -> list:
    texto = leer_texto(Path(ruta_archivo))
    filas = []
    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        try:
            datos = json.loads(linea)
        except ValueError:
            continue
        if isinstance(datos, dict):
            filas.append(datos)
    return filas


def escribir_jsonl(ruta_archivo: Path, filas) -> None:
    lineas = []
    for fila in filas or []:
        if isinstance(fila, dict):
            lineas.append(json.dumps(fila, ensure_ascii=False))
    escribir_texto_seguro(Path(ruta_archivo), "\n".join(lineas) + ("\n" if lineas else ""))


def agregar_jsonl(ruta_archivo: Path, fila: dict) -> None:
    ruta_archivo = Path(ruta_archivo)
    if ruta_archivo.with_name(ruta_archivo.name + ".gz").exists():
        filas = leer_jsonl(ruta_archivo)
        filas.append(dict(fila or {}))
        escribir_jsonl(ruta_archivo, filas)
        return
    ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta_archivo, "a", encoding="utf-8", newline="\n") as flujo:
        flujo.write(json.dumps(dict(fila or {}), ensure_ascii=False) + "\n")


def hash_texto(texto: str) -> str:
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


def guardar_tool_result(sid, texto: str) -> dict:
    texto = str(texto or "")
    digest = hash_texto(texto)
    carpeta_tools = carpeta(sid) / TOOLS_DIR
    carpeta_tools.mkdir(parents=True, exist_ok=True)
    archivo = carpeta_tools / (digest[:24] + ".txt")
    if not archivo.exists():
        escribir_texto_seguro(archivo, texto)
    return {
        "hash": digest,
        "ruta": str(archivo),
        "relativa": f"{TOOLS_DIR}/{archivo.name}",
        "bytes": len(texto.encode("utf-8", "ignore")),
    }


def _comprimir_archivo(archivo: Path) -> bool:
    archivo = Path(archivo)
    comprimido = archivo.with_name(archivo.name + ".gz")
    if not archivo.exists() or comprimido.exists():
        return False
    temporal = archivo.with_name(archivo.name + ".gz.tmp")
    try:
        with open(archivo, "rb") as origen, gzip.open(temporal, "wb") as destino:
            shutil.copyfileobj(origen, destino)
        os.replace(temporal, comprimido)
        archivo.unlink()
        return True
    except OSError:
        try:
            if temporal.exists():
                temporal.unlink()
        except OSError:
            pass
        return False


def comprimir_sesion(sid, dias: int = 30, incluir_tools: bool = True,
                     solo_inactivas: bool = True) -> int:
    datos = leer_json(ruta(sid, SESSION_NAME), {}) or {}
    if not isinstance(datos, dict):
        datos = {}
    if datos.get("pinned"):
        return 0
    if solo_inactivas and datos.get("status") == "activa":
        return 0
    corte = time.time() - max(0, int(dias)) * 86400
    total = 0
    for nombre in (MESSAGES_NAME, EVENTS_NAME):
        archivo = ruta(sid, nombre)
        try:
            if (archivo.exists() and archivo.stat().st_mtime <= corte
                    and _comprimir_archivo(archivo)):
                total += 1
        except OSError:
            pass
    if incluir_tools:
        carpeta_tools = carpeta(sid) / TOOLS_DIR
        if carpeta_tools.is_dir():
            for archivo in carpeta_tools.glob("*.txt"):
                try:
                    if (archivo.stat().st_mtime <= corte
                            and _comprimir_archivo(archivo)):
                        total += 1
                except OSError:
                    pass
    if total and datos:
        datos["compressed"] = True
        datos["compressed_at"] = time.time()
        escribir_json_seguro(ruta(sid, SESSION_NAME), datos)
    return total


def borrar_sesion(sid) -> bool:
    sid = sid_seguro(sid)
    carpeta_sid = carpeta(sid, crear=False)
    try:
        if carpeta_sid.exists():
            shutil.rmtree(carpeta_sid)
        return True
    except OSError:
        return False


def leer_indice() -> dict:
    datos = leer_json(raiz() / INDEX_NAME, {})
    if not isinstance(datos, dict):
        return {"version": 1, "sessions": {}}
    sesiones = datos.get("sessions")
    if not isinstance(sesiones, dict):
        datos["sessions"] = {}
    datos.setdefault("version", 1)
    return datos


def escribir_indice(datos: dict) -> None:
    escribir_json_seguro(raiz() / INDEX_NAME, datos)


def indexar(datos_sesion: dict) -> None:
    sid = str((datos_sesion or {}).get("id") or "").strip()
    if not sid:
        return
    with _locks_guard:
        indice = leer_indice()
        indice.setdefault("sessions", {})[sid] = dict(datos_sesion)
        indice["actualizado"] = time.time()
        escribir_indice(indice)


def quitar_del_indice(sid) -> None:
    with _locks_guard:
        indice = leer_indice()
        indice.setdefault("sessions", {}).pop(str(sid), None)
        indice["actualizado"] = time.time()
        escribir_indice(indice)


def leer_eliminadas() -> dict:
    datos = leer_json(raiz() / DELETED_NAME, {})
    return datos if isinstance(datos, dict) else {}


def marcar_eliminada(sid) -> None:
    sid = sid_seguro(sid)
    with _locks_guard:
        datos = leer_eliminadas()
        datos[sid] = time.time()
        escribir_json_seguro(raiz() / DELETED_NAME, datos)


def desmarcar_eliminada(sid) -> None:
    sid = sid_seguro(sid)
    with _locks_guard:
        datos = leer_eliminadas()
        if sid in datos:
            datos.pop(sid, None)
            escribir_json_seguro(raiz() / DELETED_NAME, datos)


def esta_eliminada(sid) -> bool:
    try:
        sid = sid_seguro(sid)
    except ValueError:
        return False
    return sid in leer_eliminadas()


def listar_indice() -> list:
    indice = leer_indice()
    sesiones = []
    for sid, datos in (indice.get("sessions") or {}).items():
        if isinstance(datos, dict):
            fila = dict(datos)
            fila.setdefault("id", sid)
            sesiones.append(fila)
    sesiones.sort(key=lambda s: float(s.get("updated_at") or s.get("created_at") or 0),
                  reverse=True)
    return sesiones


def obtener_id_existe(sid) -> bool:
    try:
        sid = sid_seguro(sid)
    except ValueError:
        return False
    carpeta_sid = raiz(False) / sid
    return carpeta_sid.exists()


def listar_ids() -> list:
    vistos = {}
    for datos in listar_indice():
        vistos[str(datos.get("id"))] = True
    try:
        for entrada in raiz(False).iterdir():
            if entrada.is_dir() and _ID_RE.fullmatch(entrada.name):
                vistos.setdefault(entrada.name, True)
    except OSError:
        pass
    return sorted(vistos)


def ruta_db() -> Path:
    return raiz() / DB_NAME
