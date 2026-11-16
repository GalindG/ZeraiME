"""Gestión global de sesiones: ciclo de vida, fork, migración y exportación."""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import search, store

_activo = False
_lock = threading.RLock()
_URL_BASE64 = re.compile(r"data:image/[^;]+;base64,[A-Za-z0-9+/=\s]+", re.I)


def activar(valor: bool = True) -> None:
    global _activo
    _activo = bool(valor)


def esta_activo() -> bool:
    return bool(_activo)


def _workspace() -> str:
    try:
        from utils.workspace import ruta_base
        return ruta_base()
    except Exception:
        return ""


def _perfil() -> str:
    try:
        from model.config_manager import obtener_perfil_activo
        return obtener_perfil_activo()
    except Exception:
        return ""


def _limpiar_texto(texto) -> str:
    return _URL_BASE64.sub("[imagen]", str(texto or ""))


def _nuevo_id() -> str:
    base = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    sid = base
    n = 1
    while store.obtener_id_existe(sid) or store.esta_eliminada(sid):
        sid = f"{base}_{n}"
        n += 1
    return sid


def _normalizar_mensaje(mensaje) -> dict | None:
    if not isinstance(mensaje, dict):
        return None
    rol = str(mensaje.get("rol") or mensaje.get("role") or "sistema")
    texto = _limpiar_texto(mensaje.get("texto") or mensaje.get("content") or "")
    if not texto.strip():
        return None
    salida = {
        "rol": rol,
        "texto": texto,
        "tipo": str(mensaje.get("tipo") or rol or "sistema"),
        "canal": str(mensaje.get("canal") or "chat"),
        "ts": mensaje.get("ts") or time.time(),
    }
    for clave in ("tool", "tool_call_id", "hash", "meta"):
        if mensaje.get(clave) is not None:
            salida[clave] = mensaje[clave]
    return salida


def _normalizar_mensajes(mensajes) -> list:
    salida = []
    for mensaje in mensajes or []:
        limpio = _normalizar_mensaje(mensaje)
        if limpio is not None:
            salida.append(limpio)
    return salida


def _plan_items(plan) -> list:
    if isinstance(plan, dict):
        return list(plan.get("items") or [])
    if isinstance(plan, list):
        return list(plan)
    return []


def _datos_base(sid=None, titulo="", objetivo="", workspace="", perfil="",
                provider="", model="", parent_id=None, forked_from=None) -> dict:
    ahora = time.time()
    return {
        "version": 1,
        "id": sid or _nuevo_id(),
        "title": (titulo or objetivo or "Nueva sesión").strip()[:120],
        "objective": str(objetivo or "").strip(),
        "created_at": ahora,
        "updated_at": ahora,
        "workspace": workspace or _workspace(),
        "profile": perfil or _perfil(),
        "provider": provider or "",
        "model": model or "",
        "status": "activa",
        "pinned": False,
        "archived": False,
        "compressed": False,
        "tags": [],
        "parent_id": parent_id,
        "forked_from": forked_from,
        "stats": {
            "mensajes": 0,
            "tokens_estimados": 0,
            "tokens_reales": 0,
            "tools": 0,
            "archivos": 0,
        },
        "plan_progress": {"hechos": 0, "total": 0},
        "last_preview": "",
        "summary_id": "",
        "last_thought": "",
        "files": [],
        "notes_count": 0,
        "token_factor": 1.0,
    }


def _guardar(datos: dict) -> dict:
    datos = dict(datos or {})
    sid = store.sid_seguro(datos.get("id"))
    datos["id"] = sid
    datos["version"] = 1
    datos["updated_at"] = time.time()
    if not str(datos.get("title") or "").strip():
        datos["title"] = (datos.get("objective") or "Sesión")[:120]
    datos["plan_progress"] = {
        "hechos": sum(1 for item in _plan_items(datos.get("plan") or {})
                      if isinstance(item, dict) and item.get("hecho")),
        "total": len(_plan_items(datos.get("plan") or {})),
    }
    with store.lock_sesion(sid):
        store.escribir_json_seguro(store.ruta(sid, store.SESSION_NAME), datos)
        store.indexar(datos)
    return datos


def crear(titulo="", objetivo="", workspace="", perfil="", provider="",
          model="", parent_id=None, forked_from=None, sid=None) -> dict:
    with _lock:
        datos = _datos_base(sid=sid, titulo=titulo, objetivo=objetivo,
                            workspace=workspace, perfil=perfil,
                            provider=provider, model=model,
                            parent_id=parent_id, forked_from=forked_from)
        sid = store.sid_seguro(datos["id"])
        store.desmarcar_eliminada(sid)
        carpeta = store.carpeta(sid)
        for nombre, defecto in (
                (store.MESSAGES_NAME, []),
                (store.EVENTS_NAME, []),
                (store.SUMMARIES_NAME, {"version": 1, "actual": {}, "items": []}),
                (store.PLAN_NAME, {}),
                (store.NOTES_NAME, {}),
                (store.FILES_NAME, []),
                (store.CHECKPOINT_NAME, {}),
                (store.ARTIFACTS_NAME, [])):
            destino = carpeta / nombre
            if nombre in (store.MESSAGES_NAME, store.EVENTS_NAME):
                if not destino.exists() and not destino.with_name(destino.name + ".gz").exists():
                    store.escribir_jsonl(destino, defecto)
            elif not destino.exists() and not destino.with_name(destino.name + ".gz").exists():
                store.escribir_json_seguro(destino, defecto)
        guardado = _guardar(datos)
        search.indexar(sid)
        return guardado


def obtener(sid) -> dict | None:
    try:
        sid = store.sid_seguro(sid)
    except ValueError:
        return None
    datos = store.leer_json(store.ruta(sid, store.SESSION_NAME), None)
    if isinstance(datos, dict) and datos:
        datos["id"] = sid
        return datos
    for fila in store.listar_indice():
        if str(fila.get("id")) == sid:
            return fila
    return None


def asegurar(sid, **datos) -> dict:
    sid = store.sid_seguro(sid)
    if store.esta_eliminada(sid):
        raise ValueError("Sesión eliminada")
    existente = obtener(sid)
    if existente:
        return existente
    return crear(sid=sid, **datos)


def actualizar(sid, **campos) -> dict:
    with _lock:
        datos = asegurar(sid)
        for clave, valor in (campos or {}).items():
            if valor is not None:
                datos[clave] = valor
        guardado = _guardar(datos)
        search.indexar(sid)
        return guardado


def listar(incluir_archivadas: bool = False, workspace: str | None = None) -> list:
    salida = []
    vistos = set()
    for fila in store.listar_indice():
        sid = str(fila.get("id") or "")
        if not sid or sid in vistos:
            continue
        if store.esta_eliminada(sid):
            continue
        datos = obtener(sid) or fila
        if not isinstance(datos, dict):
            continue
        if datos.get("archived") and not incluir_archivadas:
            continue
        if workspace and str(datos.get("workspace") or "") != str(workspace):
            continue
        vistos.add(sid)
        salida.append(datos)
    for sid in store.listar_ids():
        if sid in vistos:
            continue
        if store.esta_eliminada(sid):
            continue
        datos = obtener(sid)
        if not isinstance(datos, dict):
            continue
        if datos.get("archived") and not incluir_archivadas:
            continue
        if workspace and str(datos.get("workspace") or "") != str(workspace):
            continue
        salida.append(datos)
    salida.sort(key=lambda s: float(s.get("updated_at") or s.get("created_at") or 0),
                reverse=True)
    return salida


def mensajes(sid) -> list:
    try:
        return store.leer_jsonl(store.ruta(sid, store.MESSAGES_NAME))
    except (OSError, ValueError):
        return []


def escribir_mensajes(sid, mensajes_nuevos) -> bool:
    sid = store.sid_seguro(sid)
    limpios = _normalizar_mensajes(mensajes_nuevos)
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.escribir_jsonl(store.ruta(sid, store.MESSAGES_NAME), limpios)
        stats = dict(datos.get("stats") or {})
        stats["mensajes"] = len(limpios)
        datos["stats"] = stats
        if limpios:
            datos["last_preview"] = str(limpios[-1].get("texto") or "")[:240]
        _guardar(datos)
    if store.ruta_db().exists():
        search.indexar(sid)
    return True


def agregar_mensaje(sid, rol: str, texto: str, tipo: str = "",
                    canal: str = "chat", ts=None, **extra) -> bool:
    sid = store.sid_seguro(sid)
    mensaje = {
        "rol": str(rol or "sistema"),
        "texto": str(texto or ""),
        "tipo": str(tipo or rol or "sistema"),
        "canal": str(canal or "chat"),
        "ts": ts or time.time(),
    }
    mensaje.update(extra)
    limpio = _normalizar_mensaje(mensaje)
    if limpio is None:
        return False
    actuales = mensajes(sid)
    actuales.append(limpio)
    return escribir_mensajes(sid, actuales)


def actualizar_ultimo_mensaje(sid, texto: str, rol: str = "ia") -> bool:
    actuales = mensajes(sid)
    for mensaje in reversed(actuales):
        if str(mensaje.get("rol") or "") == rol:
            mensaje["texto"] = _limpiar_texto(texto)
            return escribir_mensajes(sid, actuales)
    return agregar_mensaje(sid, rol, texto, tipo=rol)


def limpiar_mensajes(sid) -> bool:
    return escribir_mensajes(sid, [])


def guardar_plan(sid, plan) -> bool:
    sid = store.sid_seguro(sid)
    datos_plan = plan.to_dict() if hasattr(plan, "to_dict") else dict(plan or {})
    datos_plan["actualizado"] = time.time()
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.escribir_json_seguro(store.ruta(sid, store.PLAN_NAME), datos_plan)
        datos["plan"] = datos_plan
        _guardar(datos)
        search.indexar(sid)
    return True


def guardar_notas(sid, notas: dict) -> bool:
    sid = store.sid_seguro(sid)
    notas = dict(notas or {})
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.escribir_json_seguro(store.ruta(sid, store.NOTES_NAME), notas)
        datos["notes_count"] = len(notas)
        _guardar(datos)
        search.indexar(sid)
    return True


def guardar_archivos(sid, archivos, rutas=None) -> bool:
    sid = store.sid_seguro(sid)
    lista = []
    for archivo in archivos or []:
        archivo = str(archivo).replace("\\", "/").strip("/")
        if archivo and archivo not in lista:
            lista.append(archivo)
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.escribir_json_seguro(store.ruta(sid, store.FILES_NAME), list(rutas or {}))
        datos["files"] = lista
        stats = dict(datos.get("stats") or {})
        stats["archivos"] = len(lista)
        datos["stats"] = stats
        _guardar(datos)
    return True


def guardar_checkpoint(sid, checkpoint: dict) -> bool:
    sid = store.sid_seguro(sid)
    checkpoint = dict(checkpoint or {})
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.escribir_json_seguro(store.ruta(sid, store.CHECKPOINT_NAME), checkpoint)
        datos["checkpoint"] = {
            "estado": checkpoint.get("estado"),
            "pendiente": bool(checkpoint.get("pendiente")),
            "actualizado": checkpoint.get("actualizado"),
        }
        _guardar(datos)
    return True


def guardar_resumen(sid, resumen: str, motivo: str = "incremental",
                    tokens: int = 0, fase: str = "") -> bool:
    sid = store.sid_seguro(sid)
    texto = _limpiar_texto(resumen).strip()
    if not texto:
        return False
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        archivo = store.ruta(sid, store.SUMMARIES_NAME)
        resumenes = store.leer_json(archivo, {}) or {}
        if not isinstance(resumenes, dict):
            resumenes = {}
        items = list(resumenes.get("items") or [])
        anterior = resumenes.get("actual") or {}
        if str(anterior.get("texto") or "") != texto:
            item = {
                "id": uuid.uuid4().hex,
                "ts": time.time(),
                "motivo": str(motivo or "incremental"),
                "fase": str(fase or ""),
                "texto": texto,
                "tokens": int(tokens or 0),
            }
            items.append(item)
            resumenes = {"version": 1, "actual": item, "items": items}
            store.escribir_json_seguro(archivo, resumenes)
            datos["summary_id"] = item["id"]
            datos["last_summary"] = texto
        _guardar(datos)
    if store.ruta_db().exists():
        search.indexar(sid)
    return True


def guardar_pensamiento(sid, texto: str) -> bool:
    sid = store.sid_seguro(sid)
    texto = _limpiar_texto(texto).strip()[:1200]
    if not texto:
        return False
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        datos["last_thought"] = texto
        _guardar(datos)
    guardar_evento(sid, "pensamiento", texto=texto)
    return True


def guardar_evento(sid, tipo: str, **datos_evento) -> bool:
    sid = store.sid_seguro(sid)
    evento = {"tipo": str(tipo or "evento"), "ts": time.time()}
    evento.update(datos_evento or {})
    completo = evento.pop("resultado_completo", None)
    resultado = evento.get("resultado")
    texto_resultado = completo if isinstance(completo, str) else resultado
    if isinstance(texto_resultado, str) and len(texto_resultado) > 2000:
        referencia = store.guardar_tool_result(sid, texto_resultado)
        evento["resultado_ref"] = referencia["relativa"]
        evento["resultado"] = texto_resultado[:2000]
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        store.agregar_jsonl(store.ruta(sid, store.EVENTS_NAME), evento)
        stats = dict(datos.get("stats") or {})
        if tipo == "tool_fin":
            stats["tools"] = int(stats.get("tools") or 0) + 1
        datos["stats"] = stats
        if tipo == "archivo" and evento.get("nombre"):
            archivos = list(datos.get("files") or [])
            nombre = str(evento["nombre"]).replace("\\", "/").strip("/")
            if nombre and nombre not in archivos:
                archivos.append(nombre)
            datos["files"] = archivos
        if tipo == "plan" and isinstance(evento.get("items"), list):
            datos["plan"] = {"items": evento["items"]}
        _guardar(datos)
    return True


def guardar_usage(sid, usage: dict, estimado: int = 0) -> bool:
    sid = store.sid_seguro(sid)
    usage = dict(usage or {})
    with store.lock_sesion(sid):
        datos = asegurar(sid)
        stats = dict(datos.get("stats") or {})
        real = int(usage.get("prompt_tokens") or 0)
        stats["tokens_reales"] = int(stats.get("tokens_reales") or 0) + real
        if estimado:
            stats["tokens_estimados"] = int(estimado)
        datos["stats"] = stats
        _guardar(datos)
    guardar_evento(sid, "usage", usage=usage, estimado=estimado)
    return True


def fijar(sid, valor: bool = True) -> dict:
    return actualizar(sid, pinned=bool(valor))


def archivar(sid, valor: bool = True) -> dict:
    return actualizar(sid, archived=bool(valor), status="archivada" if valor else "pausada")


def renombrar(sid, titulo: str) -> dict:
    return actualizar(sid, title=str(titulo or "").strip()[:120])


def etiquetar(sid, tags) -> dict:
    if isinstance(tags, str):
        tags = [t.strip() for t in re.split(r"[,;]+", tags) if t.strip()]
    return actualizar(sid, tags=list(dict.fromkeys(tags or []))[:20])


def eliminar(sid) -> bool:
    sid = store.sid_seguro(sid)
    with store.lock_sesion(sid):
        store.marcar_eliminada(sid)
        ok = store.borrar_sesion(sid)
        store.quitar_del_indice(sid)
    try:
        from services.tools import cache_proyecto
        cache_proyecto.olvidar_sesion(sid)
    except Exception:
        pass
    return ok


def _resumen_actual(sid) -> dict:
    datos = store.leer_json(store.ruta(sid, store.SUMMARIES_NAME), {}) or {}
    if isinstance(datos, dict):
        actual = datos.get("actual")
        if isinstance(actual, dict):
            return actual
    return {}


def _leer_plan(sid):
    datos = store.leer_json(store.ruta(sid, store.PLAN_NAME), {}) or {}
    return datos if isinstance(datos, dict) else {}


def _leer_notas(sid):
    datos = store.leer_json(store.ruta(sid, store.NOTES_NAME), {}) or {}
    return datos if isinstance(datos, dict) else {}


def _leer_files(sid):
    datos = store.leer_json(store.ruta(sid, store.FILES_NAME), {}) or {}
    return datos if isinstance(datos, dict) else {}


def _leer_checkpoint(sid):
    datos = store.leer_json(store.ruta(sid, store.CHECKPOINT_NAME), {}) or {}
    return datos if isinstance(datos, dict) else {}


def _restaurar_contexto(sid, datos, resumen: dict):
    workspace = _workspace() or str(datos.get("workspace") or "")
    if not workspace:
        return
    try:
        from utils.atomic_store import escribir_json
        carpeta = Path(workspace) / "cache" / "context" / store.sid_seguro(sid)
        carpeta.mkdir(parents=True, exist_ok=True)
        escribir_json(carpeta / "estado.json", {
            "resumen": str((resumen or {}).get("texto") or ""),
            "firma": "",
            "turnos": 0,
            "factor": float(datos.get("token_factor") or 1.0),
            "actualizado": time.time(),
        })
    except Exception:
        pass


def retomar(sid, modo: str = "exacto") -> dict:
    sid = store.sid_seguro(sid)
    datos = obtener(sid)
    if not datos:
        return {}
    todos = mensajes(sid)
    modo = str(modo or "exacto").lower()
    if modo in ("resumido", "resumen"):
        seleccionados = []
    elif modo in ("plan", "solo_plan"):
        seleccionados = []
    else:
        seleccionados = list(todos)
    plan = _leer_plan(sid)
    notas = _leer_notas(sid)
    checkpoint = _leer_checkpoint(sid)
    resumen = _resumen_actual(sid)
    try:
        from services.tools import cache_proyecto
        cache_proyecto.importar_sesion(sid, datos=datos, mensajes=todos,
                                       plan=plan, notas=notas,
                                       checkpoint=checkpoint)
        activada = cache_proyecto.retomar_sesion(sid)
        if isinstance(activada, dict):
            datos = {**datos, **activada}
    except Exception:
        pass
    _restaurar_contexto(sid, datos, resumen)
    datos = dict(datos)
    datos.update({
        "mensajes": seleccionados,
        "mensajes_modelo": (list(todos[-20:]) if modo == "exacto" else []),
        "mensajes_todos": list(todos),
        "resumen": str((resumen or {}).get("texto") or ""),
        "plan": plan,
        "notas": notas,
        "archivos": list(datos.get("files") or []),
        "checkpoint": checkpoint,
        "modo": modo,
        "id": sid,
    })
    try:
        actualizar(sid, status="activa", last_resumed_at=time.time())
    except Exception:
        pass
    return datos


def bifurcar(sid, hasta: int | None = None, titulo: str = "") -> dict:
    sid = store.sid_seguro(sid)
    origen = obtener(sid)
    if not origen:
        return {}
    todos = mensajes(sid)
    if hasta is None:
        hasta = len(todos)
    try:
        hasta = max(0, min(len(todos), int(hasta)))
    except (TypeError, ValueError):
        hasta = len(todos)
    nuevo = crear(
        titulo=titulo or ("Copia de " + str(origen.get("title") or "Sesión")),
        objetivo=origen.get("objective") or "",
        workspace=origen.get("workspace") or _workspace(),
        perfil=origen.get("profile") or "",
        provider=origen.get("provider") or "",
        model=origen.get("model") or "",
        parent_id=sid,
        forked_from={"session_id": sid, "message_count": hasta},
    )
    nuevo_id = nuevo["id"]
    escribir_mensajes(nuevo_id, todos[:hasta])
    guardar_plan(nuevo_id, _leer_plan(sid))
    guardar_notas(nuevo_id, _leer_notas(sid))
    guardar_archivos(nuevo_id, origen.get("files") or [], _leer_files(sid))
    guardar_checkpoint(nuevo_id, _leer_checkpoint(sid))
    resumen = _resumen_actual(sid)
    if resumen:
        guardar_resumen(nuevo_id, resumen.get("texto") or "",
                        motivo="fork", tokens=resumen.get("tokens") or 0)
    try:
        carpeta_origen = store.carpeta(sid, crear=False)
        carpeta_nuevo = store.carpeta(nuevo_id)
        eventos = store.leer_jsonl(carpeta_origen / store.EVENTS_NAME)
        if eventos:
            store.escribir_jsonl(carpeta_nuevo / store.EVENTS_NAME, eventos)
        origen_tools = carpeta_origen / store.TOOLS_DIR
        destino_tools = carpeta_nuevo / store.TOOLS_DIR
        if origen_tools.is_dir() and not destino_tools.exists():
            shutil.copytree(origen_tools, destino_tools)
        resumenes = store.leer_json(carpeta_origen / store.SUMMARIES_NAME, {}) or {}
        if isinstance(resumenes, dict):
            store.escribir_json_seguro(carpeta_nuevo / store.SUMMARIES_NAME, resumenes)
        artefactos = store.leer_json(carpeta_origen / store.ARTIFACTS_NAME, []) or []
        store.escribir_json_seguro(carpeta_nuevo / store.ARTIFACTS_NAME, artefactos)
    except Exception:
        pass
    return obtener(nuevo_id) or nuevo


def exportar_json(sid) -> dict:
    sid = store.sid_seguro(sid)
    datos = obtener(sid) or {}
    carpeta = store.carpeta(sid, crear=False)
    return {
        "session": datos,
        "messages": mensajes(sid),
        "events": store.leer_jsonl(carpeta / store.EVENTS_NAME),
        "summaries": store.leer_json(carpeta / store.SUMMARIES_NAME, {}) or {},
        "plan": _leer_plan(sid),
        "notes": _leer_notas(sid),
        "files": _leer_files(sid),
        "checkpoint": _leer_checkpoint(sid),
    }


def detalle(sid) -> dict:
    sid = store.sid_seguro(sid)
    datos = obtener(sid) or {}
    if not datos:
        return {}
    resumen = _resumen_actual(sid)
    return {
        "session": datos,
        "messages": mensajes(sid),
        "summary": str((resumen or {}).get("texto") or ""),
        "plan": _leer_plan(sid),
        "notes": _leer_notas(sid),
        "files": _leer_files(sid),
        "checkpoint": _leer_checkpoint(sid),
    }


def exportar_markdown(sid) -> str:
    datos = obtener(sid) or {}
    if not datos:
        return ""
    partes = [
        f"# {datos.get('title') or sid}",
        "",
        f"- ID: {sid}",
        f"- Workspace: {datos.get('workspace') or ''}",
        f"- Estado: {datos.get('status') or ''}",
        f"- Creada: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(float(datos.get('created_at') or 0)))}",
        "",
    ]
    resumen = _resumen_actual(sid)
    if resumen.get("texto"):
        partes += ["## Resumen", "", str(resumen["texto"]), ""]
    plan = _leer_plan(sid)
    if _plan_items(plan):
        partes += ["## Plan", ""]
        for item in _plan_items(plan):
            marca = "x" if item.get("hecho") else " "
            partes.append(f"- [{marca}] {item.get('texto', '')}")
        partes.append("")
    notas = _leer_notas(sid)
    if notas:
        partes += ["## Notas", ""]
        for clave, valor in notas.items():
            texto = valor.get("valor") if isinstance(valor, dict) else valor
            partes.append(f"- **{clave}**: {texto}")
        partes.append("")
    partes += ["## Conversación", ""]
    for mensaje in mensajes(sid):
        rol = "Tú" if mensaje.get("rol") == "usuario" else "Zerai"
        partes += [f"### {rol}", "", str(mensaje.get("texto") or ""), ""]
    return "\n".join(partes).strip() + "\n"


def importar(datos: dict, sid=None) -> dict:
    if not isinstance(datos, dict):
        raise ValueError("Formato de sesión inválido")
    base = datos.get("session") if isinstance(datos.get("session"), dict) else datos
    base = dict(base or {})
    base_id = store.sid_seguro(sid or base.get("id") or _nuevo_id())
    if obtener(base_id):
        base_id = _nuevo_id()
    base["id"] = base_id
    store.desmarcar_eliminada(base_id)
    base.setdefault("created_at", time.time())
    base["updated_at"] = time.time()
    nuevo = crear(
        titulo=base.get("title") or base.get("titulo") or "Sesión importada",
        objetivo=base.get("objective") or "",
        workspace=base.get("workspace") or _workspace(),
        perfil=base.get("profile") or "",
        provider=base.get("provider") or "",
        model=base.get("model") or "",
        sid=base_id,
    )
    for clave in ("pinned", "archived", "tags", "status", "token_factor", "last_thought"):
        if clave in base:
            nuevo[clave] = base[clave]
    _guardar(nuevo)
    escribir_mensajes(base_id, datos.get("messages") or base.get("messages") or [])
    guardar_plan(base_id, datos.get("plan") or {})
    guardar_notas(base_id, datos.get("notes") or {})
    guardar_archivos(base_id, base.get("files") or [],
                     datos.get("files") if isinstance(datos.get("files"), dict) else {})
    guardar_checkpoint(base_id, datos.get("checkpoint") or {})
    resumenes = datos.get("summaries") or {}
    if isinstance(resumenes, dict) and isinstance(resumenes.get("actual"), dict):
        actual = resumenes["actual"]
        guardar_resumen(base_id, actual.get("texto") or "",
                        motivo=actual.get("motivo") or "importado",
                        tokens=actual.get("tokens") or 0)
    return obtener(base_id) or nuevo


def buscar(texto: str, incluir_archivadas: bool = True) -> list:
    resultados = search.buscar(texto)
    if incluir_archivadas:
        return resultados
    permitidos = {str(s.get("id")) for s in listar(incluir_archivadas=False)}
    return [r for r in resultados if str(r.get("id")) in permitidos]


def migrar_legacy(workspace: str | None = None, forzar: bool = False) -> int:
    workspace = str(workspace or _workspace() or "")
    if not workspace:
        return 0
    base = Path(workspace) / "cache"
    if not base.is_dir():
        return 0
    sesiones_path = base / "sesiones.json"
    try:
        legacy = json.loads(sesiones_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        legacy = {}
    if not isinstance(legacy, dict):
        legacy = {}
    try:
        activa = (base / "sesion_activa.txt").read_text(encoding="utf-8").strip()
    except OSError:
        activa = ""
    if not legacy:
        antigua = store.leer_json(base / "sesion.json", {}) or {}
        if isinstance(antigua, dict) and (antigua.get("archivos") or antigua.get("objetivo")):
            sid = activa or time.strftime("%Y%m%d_%H%M%S")
            legacy = {sid: {
                "titulo": antigua.get("objetivo_proyecto") or antigua.get("objetivo") or "Sesión importada",
                "objetivo_proyecto": antigua.get("objetivo_proyecto") or antigua.get("objetivo") or "",
                "archivos": antigua.get("archivos") or [],
                "resumen": antigua.get("resumen") or "",
                "plan": antigua.get("plan") or {},
                "ts_inicio": antigua.get("ts") or time.time(),
                "ts_ultimo": antigua.get("ts") or time.time(),
            }}
    total = 0
    for sid, registro in legacy.items():
        try:
            sid = store.sid_seguro(sid)
        except ValueError:
            continue
        if obtener(sid) and not forzar:
            continue
        if store.esta_eliminada(sid) and not forzar:
            continue
        registro = registro if isinstance(registro, dict) else {}
        mensajes_legacy = store.leer_json(base / "mensajes" / f"{sid}.json", []) or []
        plan = registro.get("plan") if isinstance(registro.get("plan"), dict) else {}
        notas = {}
        if sid == activa:
            plan = store.leer_json(base / "plan.json", plan) or plan
            notas = store.leer_json(base / "notas.json", {}) or {}
        checkpoint = store.leer_json(base / "checkpoints" / f"{sid}.json", {}) or {}
        contexto = store.leer_json(base / "context" / sid / "estado.json", {}) or {}
        datos = crear(
            sid=sid,
            titulo=registro.get("titulo") or registro.get("objetivo_proyecto") or "Sesión migrada",
            objetivo=registro.get("objetivo_proyecto") or registro.get("objetivo") or "",
            workspace=workspace,
        )
        datos["created_at"] = float(registro.get("ts_inicio") or datos.get("created_at") or time.time())
        datos["updated_at"] = float(registro.get("ts_ultimo") or time.time())
        datos["files"] = list(registro.get("archivos") or [])
        datos["status"] = "pausada"
        _guardar(datos)
        escribir_mensajes(sid, mensajes_legacy)
        if plan:
            guardar_plan(sid, plan)
        if notas:
            guardar_notas(sid, notas)
        if registro.get("archivos"):
            guardar_archivos(sid, registro.get("archivos") or [], registro.get("rutas") or {})
        if checkpoint:
            guardar_checkpoint(sid, checkpoint)
        if isinstance(contexto, dict) and contexto.get("resumen"):
            guardar_resumen(sid, contexto.get("resumen") or "", motivo="migrado",
                            tokens=int(contexto.get("tokens") or 0))
        total += 1
    return total


def comprimir_antiguas(dias: int | None = None, config: dict | None = None) -> int:
    if config is None:
        try:
            from model.config_manager import cargar_configuracion
            config = cargar_configuracion()
        except Exception:
            config = {}
    reglas = dict((config or {}).get("sessions") or {})
    if dias is None:
        try:
            dias = int(reglas.get("compress_after_days", 30))
        except (TypeError, ValueError):
            dias = 30
    total = 0
    activa = ""
    try:
        from services.tools import cache_proyecto
        activa = cache_proyecto.sesion_activa_id()
    except Exception:
        pass
    for datos in listar(incluir_archivadas=True):
        sid = str(datos.get("id") or "")
        if not sid or sid == activa or datos.get("pinned"):
            continue
        total += store.comprimir_sesion(
            sid, dias=dias,
            incluir_tools=bool(reglas.get("compress_tool_results", True)),
            solo_inactivas=bool(reglas.get("compress_inactive_only", True)),
        )
    return total


def iniciar(workspace: str | None = None) -> dict:
    activar(True)
    migradas = 0
    try:
        migradas = migrar_legacy(workspace)
    except Exception:
        pass
    comprimidas = 0
    try:
        comprimidas = comprimir_antiguas()
    except Exception:
        pass
    return {"migradas": migradas, "comprimidas": comprimidas}
