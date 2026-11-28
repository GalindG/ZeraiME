"""Cache del proyecto: plan + notas + última sesión, en <carpeta de trabajo>/cache/.

Es la memoria de trabajo del agente: lo que planeó, lo que aprendió y lo que
tocó. Se persiste en JSON dentro del workspace designado para que el modelo
pueda retomar el mismo proyecto entre conversaciones (se le reinyecta por
prompt y puede consultarlo con las tools plan_leer / notas_leer).

No toca Tkinter. Nunca lanza: todo fallo se degrada a dict vacío / False.
"""

import json
import os
import shutil
import threading
import time
import functools
import re
from services.run_context import actual
from utils.atomic_store import escribir_json, escribir_texto

CARPETA_CACHE = "cache"

ARCHIVO_PLAN = "plan.json"
ARCHIVO_NOTAS = "notas.json"
ARCHIVO_SESION = "sesion.json"

MAX_NOTAS = 60
MAX_VALOR_NOTA = 2000
MAX_CLAVE_NOTA = 80

_lock = threading.RLock()


def ruta_cache(crear: bool = True) -> str:
    """Devuelve <workspace>/cache (creándola si hace falta)."""
    from utils.workspace import ruta_base
    ruta = os.path.join(ruta_base(), CARPETA_CACHE)
    if crear:
        try:
            os.makedirs(ruta, exist_ok=True)
        except OSError:
            pass
    return ruta


def _ruta_archivo(nombre: str) -> str:
    return os.path.join(ruta_cache(), nombre)


def _hook(tipo: str, valor, sid=None) -> None:
    try:
        from services.sessions import hooks
        sid = sid or _leer_sesion_activa_id()
        if tipo == "plan":
            hooks.plan(sid, valor)
        elif tipo == "notas":
            hooks.notas(sid, valor)
        elif tipo == "mensajes":
            hooks.mensajes(sid, valor)
        elif tipo == "archivos":
            hooks.archivos(sid, valor)
        elif tipo == "pensamiento":
            hooks.pensamiento(sid, valor)
        elif tipo == "nueva":
            hooks.crear_desde_cache(
                sid, titulo=(valor or {}).get("titulo") or "",
                objetivo=(valor or {}).get("objetivo_proyecto") or "",
                workspace=(valor or {}).get("workspace") or "")
        elif tipo == "sesion":
            hooks.sincronizar_cache(valor, sid=sid)
    except Exception:
        pass


def _leer_json(nombre: str):
    try:
        with open(_ruta_archivo(nombre), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _escribir_json(nombre, datos):
    with _lock:
        try:
            if actual() and nombre in (ARCHIVO_PLAN, ARCHIVO_SESION) and actual().session_id != _leer_sesion_activa_id_archivo():
                return True
            if nombre in (ARCHIVO_PLAN, ARCHIVO_SESION) and isinstance(datos, dict):
                datos = {**datos, 'version': 2}
            escribir_json(_ruta_archivo(nombre), datos, backup=True)
            return True
        except (OSError, ValueError, TypeError):
            return False



# --------------------------------------------------------------------- plan

def guardar_plan(plan) -> bool:
    """Persiste un objeto Plan (o su dict) en cache/plan.json."""
    try:
        datos = plan.to_dict() if hasattr(plan, "to_dict") else dict(plan or {})
        datos["actualizado"] = time.time()
        ok = _escribir_json(ARCHIVO_PLAN, datos)
        if ok:
            _hook("plan", datos)
        return ok
    except Exception:
        return False


def cargar_plan_dict():
    """Devuelve el dict del plan persistido (o None)."""
    run = actual()
    if run and run.session_id != _leer_sesion_activa_id_archivo():
        datos = (_leer_sesiones_dict().get(run.session_id) or {}).get("plan")
    else:
        datos = _leer_json(ARCHIVO_PLAN)
    if isinstance(datos, dict) and datos.get("items"):
        return datos
    return None


def borrar_plan() -> bool:
    return _escribir_json(ARCHIVO_PLAN, {"items": [], "pendientes": 0,
                                         "actualizado": time.time()})


# -------------------------------------------------------------------- notas

def _cargar_notas_brutas() -> dict:
    datos = _leer_json(ARCHIVO_NOTAS)
    return datos if isinstance(datos, dict) else {}


def cargar_notas() -> dict:
    """Devuelve las notas del proyecto y el resumen de la investigación de esta sesión."""
    notas = _cargar_notas_brutas()
    sesion = _leer_sesion_activa_id()
    if sesion:
        from services.web_summarizer import nota_de_sesion
        notas.pop("research_notes", None)
        investigacion = nota_de_sesion(ruta_cache(crear=False), sesion)
        if investigacion:
            notas["research_notes"] = investigacion
    return notas


def guardar_nota(clave: str, valor: str) -> bool:
    clave = str(clave or "").strip()[:MAX_CLAVE_NOTA]
    if not clave:
        return False
    notas = _cargar_notas_brutas()
    notas[clave] = {"valor": str(valor or "")[:MAX_VALOR_NOTA],
                    "ts": time.time()}
    # poda: conserva las MAX_NOTAS más recientes
    if len(notas) > MAX_NOTAS:
        recientes = sorted(notas.items(), key=lambda kv: kv[1].get("ts", 0),
                           reverse=True)[:MAX_NOTAS]
        notas = dict(recientes)
    ok = _escribir_json(ARCHIVO_NOTAS, notas)
    if ok:
        _hook("notas", notas)
    return ok


def leer_nota(clave: str = ""):
    notas = cargar_notas()
    clave = str(clave or "").strip().lower()
    if clave:
        entrada = notas.get(clave)
        if entrada is None:
            for k, v in notas.items():
                if k.lower() == clave:
                    entrada = v
                    break
        return entrada
    return notas


def eliminar_nota(clave: str) -> bool:
    notas = _cargar_notas_brutas()
    bajas = [k for k in notas if k.lower() == str(clave or "").strip().lower()]
    if not bajas:
        return False
    for k in bajas:
        notas.pop(k, None)
    ok = _escribir_json(ARCHIVO_NOTAS, notas)
    if ok:
        _hook("notas", notas)
    return ok


# ------------------------------------------------- rendimiento (presupuesto)

ARCHIVO_RENDIMIENTO = "rendimiento.json"


def cargar_rendimiento() -> dict:
    """{"equipo_lento": bool, "generaciones_lentas": int, "ultima_s": float}.

    Estado del equipo medido por el bucle: permite ajustar presupuestos de
    asistencia (candidatos, ticks del arnés) sin volver a medir.
    """
    datos = _leer_json(ARCHIVO_RENDIMIENTO)
    return datos if isinstance(datos, dict) else {}


def registrar_rendimiento(segundos: float, umbral_lento: float) -> dict:
    """Registra la duración de UNA generación.

    ``equipo_lento`` se marca solo tras 2 generaciones lentas seguidas (una
    generación rápida reinicia el contador: la lentitud puntual por prompt
    grande no condena al equipo). El marcado persiste hasta reset.
    """
    try:
        datos = cargar_rendimiento()
        lentas = int(datos.get("generaciones_lentas", 0))
        if float(segundos) > float(umbral_lento):
            lentas += 1
        else:
            lentas = 0
        nuevo = {
            "equipo_lento": bool(datos.get("equipo_lento")) or lentas >= 2,
            "generaciones_lentas": lentas,
            "ultima_s": round(float(segundos), 2),
            "ts": time.time(),
        }
        _escribir_json(ARCHIVO_RENDIMIENTO, nuevo)
        return nuevo
    except Exception:
        return {}


def resetear_rendimiento() -> bool:
    """Borra el marcado de equipo lento (reset manual tras mejorar hardware,
    cerrar programas pesados, etc.)."""
    return _escribir_json(ARCHIVO_RENDIMIENTO, {"equipo_lento": False,
                                                 "generaciones_lentas": 0,
                                                 "ts": time.time()})


# ------------------------------------------------------------------ sesión

def guardar_sesion(resumen: dict) -> bool:
    """Guarda el resumen del último turno del agente (cache/sesion.json)."""
    try:
        datos = dict(resumen or {})
        previo = cargar_sesion() or {}
        # No perder la lista de archivos del proyecto si este turno falló antes
        # de tocar nada: sin ella, el siguiente "corrígelo" trabajaría a ciegas.
        # Fusionar archivos: un turno de continuación no debe borrar la
        # lista del proyecto; además se descartan los archivos ya eliminados.
        union = []
        for a in list(previo.get("archivos") or []) + list(
                datos.get("archivos") or []):
            a = str(a).replace("\\", "/").strip("/")
            if a and a not in union:
                union.append(a)
        if union:
            try:
                from utils.workspace import resolver_seguro
                existentes = []
                for a in union:
                    ruta, _b = resolver_seguro(a)
                    if ruta and os.path.exists(ruta):
                        existentes.append(a)
                datos["archivos"] = existentes or union
            except Exception:
                datos["archivos"] = union
        if (not datos.get("ultimo_pensamiento")
                and previo.get("ultimo_pensamiento")):
            datos["ultimo_pensamiento"] = previo["ultimo_pensamiento"]
        # Conservar el objetivo REAL del proyecto: no pisarlo con follow-ups
        # cortos como "corrígelo" (sirve para retomar con contexto).
        objetivo = (datos.get("objetivo") or "").strip()
        objetivo_prev = (previo.get("objetivo_proyecto")
                         or previo.get("objetivo") or "").strip()
        if objetivo_prev and len(objetivo) < 40:
            datos["objetivo_proyecto"] = objetivo_prev
        else:
            datos["objetivo_proyecto"] = objetivo or objetivo_prev
        datos["ts"] = time.time()
        ok = _escribir_json(ARCHIVO_SESION, datos)
        # Guardado AUTOMÁTICO en el historial de sesiones (para el combobox).
        try:
            sid = _registrar_en_sesiones(datos)
            _hook("sesion", datos, sid=sid)
        except Exception:
            pass
        return ok
    except Exception:
        return False


def cargar_sesion():
    if actual() and actual().session_id != _leer_sesion_activa_id_archivo():
        return (_leer_sesiones_dict().get(actual().session_id) or {})
    datos = _leer_json(ARCHIVO_SESION)
    return datos if isinstance(datos, dict) else {}



# ------------------------------------------------ historial de sesiones

ARCHIVO_SESIONES = "sesiones.json"
ARCHIVO_SESION_ACTIVA = "sesion_activa.txt"
CARPETA_MENSAJES = "mensajes"
MAX_SESIONES = 60
MAX_MENSAJES_SESION = 400


def _leer_sesiones_dict() -> dict:
    datos = _leer_json(ARCHIVO_SESIONES)
    return datos if isinstance(datos, dict) else {}


def _migrar_sesion_actual_si_hace_falta() -> dict:
    """Si no hay historial pero sí cache/sesion.json, lo registra como sesión.

    Así el combobox muestra el proyecto en curso desde el primer arranque.
    """
    d = _leer_sesiones_dict()
    if d:
        return d
    actual = cargar_sesion()
    if not actual or not (actual.get("archivos") or actual.get("objetivo")):
        return d
    sid = time.strftime("%Y%m%d_%H%M%S")
    reg = {
        "titulo": (actual.get("objetivo_proyecto") or actual.get("objetivo")
                   or "Sesión")[:120],
        "objetivo_proyecto": (actual.get("objetivo_proyecto")
                              or actual.get("objetivo") or ""),
        "archivos": list(actual.get("archivos") or []),
        "resumen": actual.get("resumen") or "",
        "plan": {},
        "ts_inicio": actual.get("ts") or time.time(),
        "ts_ultimo": actual.get("ts") or time.time(),
        "workspace": _workspace_actual(),
    }
    try:
        from utils.workspace import resolver_seguro
        rutas = {}
        for a in reg["archivos"]:
            ruta, _b = resolver_seguro(str(a))
            if ruta:
                rutas[str(a)] = ruta
        reg["rutas"] = rutas
    except Exception:
        reg["rutas"] = {}
    d[sid] = reg
    _escribir_json(ARCHIVO_SESIONES, d)
    _escribir_sesion_activa_id(sid)
    return d


def _leer_sesion_activa_id_archivo() -> str:
    try:
        ruta = _ruta_archivo(ARCHIVO_SESION_ACTIVA)
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as f:
                return f.read().strip()
    except Exception:
        pass
    return ""


def _escribir_sesion_activa_id(sid):
    try:
        if actual() and str(sid) != actual().session_id:
            return False
        escribir_texto(_ruta_archivo(ARCHIVO_SESION_ACTIVA), str(sid or ''))
        return True
    except OSError:
        return False



def _workspace_actual() -> str:
    try:
        from utils.workspace import ruta_base
        return ruta_base()
    except Exception:
        return ""


def _podar_sesiones(d: dict) -> None:
    if len(d) <= MAX_SESIONES:
        return
    orden = sorted(d.items(),
                   key=lambda kv: (kv[1] or {}).get("ts_ultimo", 0),
                   reverse=True)
    for sid, _ in orden[MAX_SESIONES:]:
        d.pop(sid, None)


def _nuevo_id_sesion(d: dict) -> str:
    base = time.strftime("%Y%m%d_%H%M%S")
    sid = base
    n = 1
    while sid in d:
        sid = f"{base}_{n}"
        n += 1
    return sid


def _registrar_en_sesiones(datos: dict) -> str:
    """Actualiza (o crea) la sesión activa del historial con este turno."""
    d = _migrar_sesion_actual_si_hace_falta()
    sid = _leer_sesion_activa_id()
    if not sid or sid not in d:
        sid = sid or _nuevo_id_sesion(d)
        d[sid] = {"ts_inicio": time.time(), "workspace": _workspace_actual()}
        _escribir_sesion_activa_id(sid)
    reg = d[sid]
    objetivo = (datos.get("objetivo") or "").strip()
    objetivo_proyecto = (datos.get("objetivo_proyecto") or "").strip()
    if objetivo_proyecto:
        reg["objetivo_proyecto"] = objetivo_proyecto
    elif objetivo and not reg.get("objetivo_proyecto"):
        reg["objetivo_proyecto"] = objetivo
    if datos.get("archivos"):
        actuales = list(reg.get("archivos") or [])
        for a in datos["archivos"]:
            a = str(a).replace("\\", "/").strip("/")
            if a and a not in actuales:
                actuales.append(a)
        try:
            from utils.workspace import resolver_seguro
            existentes = []
            for a in actuales:
                ruta, _b = resolver_seguro(a)
                if ruta and os.path.exists(ruta):
                    existentes.append(a)
            reg["archivos"] = existentes or actuales
        except Exception:
            reg["archivos"] = actuales
    if datos.get("resumen"):
        reg["resumen"] = datos["resumen"]
    if datos.get("plan"):
        reg["plan"] = datos["plan"]
    if "agotado" in datos:
        reg["agotado"] = bool(datos["agotado"])
    if datos.get("ultimo_pensamiento"):
        reg["ultimo_pensamiento"] = str(
            datos["ultimo_pensamiento"])[:1200]
    reg["ts_ultimo"] = time.time()
    reg["workspace"] = _workspace_actual()
    if not reg.get("titulo") or reg.get("titulo") == "Nueva sesión":
        reg["titulo"] = (reg.get("objetivo_proyecto") or objetivo
                         or "Sesión")[:120]
    # Rutas ABSOLUTAS de los archivos del proyecto (para retomar con contexto).
    try:
        from utils.workspace import resolver_seguro
        rutas = {}
        for a in reg.get("archivos") or []:
            ruta, _b = resolver_seguro(str(a))
            if ruta:
                rutas[str(a)] = ruta
        reg["rutas"] = rutas
    except Exception:
        pass
    _podar_sesiones(d)
    _escribir_json(ARCHIVO_SESIONES, d)
    return sid


def _ruta_mensajes(sid: str) -> str:
    carpeta = os.path.join(ruta_cache(), CARPETA_MENSAJES)
    try:
        os.makedirs(carpeta, exist_ok=True)
    except OSError:
        pass
    if not re.fullmatch(r"[\w-]{1,80}", str(sid)):
        raise ValueError("Identificador de sesión inválido")
    return os.path.join(carpeta, f"{sid}.json")


def guardar_mensajes_sesion(sid, mensajes: list) -> bool:
    """Persiste la conversación de una sesión (archivo aparte del índice)."""
    if not sid:
        return False
    limpios = []
    for m in (mensajes or []):
        if not isinstance(m, dict):
            continue
        texto = str(m.get("texto") or "")
        if not texto:
            continue
        limpios.append({
            "rol": str(m.get("rol") or "sistema"),
            "texto": texto,
            "tipo": str(m.get("tipo") or m.get("rol") or "sistema"),
            "canal": str(m.get("canal") or "chat"),
            "ts": m.get("ts") or time.time(),
            **({"meta": m["meta"]} if isinstance(m.get("meta"), dict) else {}),
        })
    with _lock:
        try:
            ruta_cache()
            ruta = _ruta_mensajes(str(sid))
            escribir_json(ruta, limpios, backup=True)
            _hook("mensajes", limpios, sid=str(sid))
            return True
        except Exception:
            return False


def cargar_mensajes_sesion(sid) -> list:
    if not sid:
        return []
    try:
        with open(_ruta_mensajes(str(sid)), "r", encoding="utf-8") as f:
            datos = json.load(f)
        if isinstance(datos, list) and datos:
            return datos
    except Exception:
        pass
    try:
        from services.sessions import manager
        return manager.mensajes(sid) if manager.esta_activo() else []
    except (OSError, ValueError):
        return []


def agregar_mensaje_sesion(sid, rol: str, texto: str, tipo: str = "",
                           canal: str = "chat", ts=None, *, meta=None) -> bool:
    if not sid or not str(texto or "").strip():
        return False
    mensajes = cargar_mensajes_sesion(sid)
    if meta and meta.get("operacion") and any(
            (m.get("meta") or {}).get("operacion") == meta["operacion"] for m in mensajes):
        return False
    mensajes.append({
        "rol": str(rol or "sistema"),
        "texto": str(texto),
        "tipo": str(tipo or rol or "sistema"),
        "canal": str(canal or "chat"),
        "ts": ts or time.time(),
        **({"meta": meta} if meta else {}),
    })
    return guardar_mensajes_sesion(sid, mensajes)


def actualizar_ultimo_mensaje_sesion(sid, texto: str, rol: str = "ia") -> bool:
    if not sid:
        return False
    mensajes = cargar_mensajes_sesion(sid)
    for m in reversed(mensajes):
        if str(m.get("rol") or "") == rol:
            m["texto"] = str(texto)
            return guardar_mensajes_sesion(sid, mensajes)
    return agregar_mensaje_sesion(sid, rol, texto, tipo=rol)


def limpiar_mensajes_sesion(sid) -> bool:
    return guardar_mensajes_sesion(sid, [])


def registrar_archivo_sesion(rel: str) -> bool:
    """Anota un archivo en la sesión activa en cuanto se crea.

    Así, si el turno se corta, el historial de la sesión no queda vacío.
    """
    sid = _leer_sesion_activa_id()
    rel = str(rel or "").replace("\\", "/").strip("/")
    if not sid or not rel:
        return False
    d = _leer_sesiones_dict()
    reg = d.get(sid)
    if not isinstance(reg, dict):
        return False
    archivos = list(reg.get("archivos") or [])
    if rel not in archivos:
        archivos.append(rel)
    reg["archivos"] = archivos
    reg["ts_ultimo"] = time.time()
    try:
        from utils.workspace import resolver_seguro
        ruta, _b = resolver_seguro(rel)
        if ruta:
            rutas = dict(reg.get("rutas") or {})
            rutas[rel] = ruta
            reg["rutas"] = rutas
    except Exception:
        pass
    _escribir_json(ARCHIVO_SESIONES, d)
    actual = _leer_json(ARCHIVO_SESION)
    if isinstance(actual, dict):
        actual["archivos"] = archivos
        actual["ts"] = time.time()
        _escribir_json(ARCHIVO_SESION, actual)
    _hook("archivos", archivos, sid=sid)
    return True


def actualizar_plan_sesion(plan) -> bool:
    """Guarda el plan EN LA SESIÓN en cuanto cambia (no espera al final)."""
    try:
        datos = plan.to_dict() if hasattr(plan, "to_dict") else dict(plan or {})
    except Exception:
        return False
    sid = _leer_sesion_activa_id()
    if not sid:
        return False
    d = _leer_sesiones_dict()
    reg = d.get(sid)
    if isinstance(reg, dict):
        reg["plan"] = datos
        reg["ts_ultimo"] = time.time()
        _escribir_json(ARCHIVO_SESIONES, d)
    actual = _leer_json(ARCHIVO_SESION)
    if isinstance(actual, dict):
        actual["plan"] = datos
        actual["ts"] = time.time()
        _escribir_json(ARCHIVO_SESION, actual)
    _hook("plan", datos, sid=sid)
    return True


def guardar_pensamiento_sesion(texto: str) -> bool:
    """Resumen corto del último pensamiento, guardado con la sesión."""
    texto = str(texto or "").strip()[:1200]
    if not texto:
        return False
    sid = _leer_sesion_activa_id()
    if not sid:
        return False
    d = _leer_sesiones_dict()
    reg = d.get(sid)
    if isinstance(reg, dict):
        reg["ultimo_pensamiento"] = texto
        reg["ts_ultimo"] = time.time()
        _escribir_json(ARCHIVO_SESIONES, d)
    actual = _leer_json(ARCHIVO_SESION)
    if isinstance(actual, dict):
        actual["ultimo_pensamiento"] = texto
        actual["ts"] = time.time()
        _escribir_json(ARCHIVO_SESION, actual)
    _hook("pensamiento", texto, sid=sid)
    return True


def cargar_pensamiento_sesion(sid=None) -> str:
    if sid:
        reg = cargar_sesion_por_id(sid) or {}
        return str(reg.get("ultimo_pensamiento") or "")
    actual = cargar_sesion() or {}
    return str(actual.get("ultimo_pensamiento") or "")


def nueva_sesion(objetivo: str = "", canal: str = "chat") -> str:
    """Crea una sesión nueva y la marca como activa."""
    d = _leer_sesiones_dict()
    sid = _nuevo_id_sesion(d)
    titulo = (objetivo or "Nueva sesión").strip()[:120] or "Nueva sesión"
    d[sid] = {
        "titulo": titulo,
        "objetivo_proyecto": (objetivo or "").strip(),
        "archivos": [],
        "resumen": "",
        "plan": {},
        "ultimo_pensamiento": "",
        "rutas": {},
        "ts_inicio": time.time(),
        "ts_ultimo": time.time(),
        "workspace": _workspace_actual(),
    }
    _podar_sesiones(d)
    _escribir_json(ARCHIVO_SESIONES, d)
    _escribir_sesion_activa_id(sid)
    _escribir_json(ARCHIVO_SESION, {'objetivo': objetivo, 'archivos': [], 'plan': {}, 'resumen': ''})
    borrar_plan()
    _hook("nueva", d[sid], sid=sid)
    if (objetivo or "").strip():
        guardar_mensajes_sesion(sid, [{
            "rol": "usuario",
            "texto": (objetivo or "").strip(),
            "tipo": "usuario",
            "canal": canal or "chat",
            "ts": time.time(),
        }])
    else:
        guardar_mensajes_sesion(sid, [])
    return sid


def listar_sesiones() -> list:
    """Sesiones guardadas, la más reciente primero."""
    d = _migrar_sesion_actual_si_hace_falta()
    activa = _leer_sesion_activa_id()
    salida = []
    for sid, s in d.items():
        if not isinstance(s, dict):
            continue
        salida.append({
            "id": sid,
            "titulo": (s.get("titulo") or s.get("objetivo_proyecto")
                       or s.get("objetivo") or "Sesión")[:120],
            "objetivo": s.get("objetivo_proyecto") or s.get("objetivo") or "",
            "archivos": list(s.get("archivos") or []),
            "rutas": dict(s.get("rutas") or {}),
            "resumen": s.get("resumen") or "",
            "workspace": s.get("workspace") or "",
            "ts": s.get("ts_ultimo") or s.get("ts_inicio") or 0,
            "activa": sid == activa,
        })
    salida.sort(key=lambda x: x["ts"], reverse=True)
    return salida


def cargar_sesion_por_id(sid):
    d = _leer_sesiones_dict()
    s = d.get(str(sid))
    if isinstance(s, dict):
        resultado = dict(s)
        resultado["id"] = str(sid)
        return resultado
    return None


def sesion_activa_id() -> str:
    return _leer_sesion_activa_id()


def olvidar_sesion(sid) -> bool:
    """Elimina una sesión del cache del workspace, no solo del índice global."""
    sid = str(sid or "")
    if not re.fullmatch(r"[\w-]{1,80}", sid):
        return False
    d = _leer_sesiones_dict()
    d.pop(sid, None)
    _escribir_json(ARCHIVO_SESIONES, d)
    try:
        ruta_mensajes = _ruta_mensajes(sid)
        if os.path.exists(ruta_mensajes):
            os.remove(ruta_mensajes)
    except Exception:
        pass
    try:
        carpeta_contexto = os.path.join(ruta_cache(), "context", sid)
        if os.path.isdir(carpeta_contexto):
            shutil.rmtree(carpeta_contexto, ignore_errors=True)
    except Exception:
        pass
    try:
        ruta_checkpoint = os.path.join(ruta_cache(), "checkpoints", f"{sid}.json")
        if os.path.exists(ruta_checkpoint):
            os.remove(ruta_checkpoint)
    except Exception:
        pass
    if _leer_sesion_activa_id_archivo() == sid:
        _escribir_sesion_activa_id("")
        _escribir_json(ARCHIVO_SESION, {
            "objetivo": "", "archivos": [], "plan": {}, "resumen": "",
        })
        _escribir_json(ARCHIVO_PLAN, {
            "items": [], "pendientes": 0, "actualizado": time.time(),
        })
    return True


def importar_sesion(sid, datos=None, mensajes=None, plan=None,
                    notas=None, checkpoint=None) -> bool:
    """Importa una sesión global al cache del workspace actual."""
    sid = str(sid or "")
    if not re.fullmatch(r"[\w-]{1,80}", sid):
        return False
    s = dict(datos or {})
    archivos = list(s.get("files") or s.get("archivos") or [])
    resumen = str(s.get("last_summary") or s.get("resumen") or "")
    titulo = str(s.get("title") or s.get("titulo")
                 or s.get("objective") or "Sesión")[:120]
    objetivo = str(s.get("objective") or s.get("objetivo_proyecto")
                   or s.get("objetivo") or "")
    now = time.time()
    reg = {
        "titulo": titulo,
        "objetivo_proyecto": objetivo,
        "archivos": archivos,
        "resumen": resumen,
        "plan": plan if isinstance(plan, dict) else {},
        "ultimo_pensamiento": str(s.get("last_thought") or ""),
        "rutas": {},
        "ts_inicio": s.get("created_at") or now,
        "ts_ultimo": now,
        "workspace": _workspace_actual(),
        "agotado": bool(s.get("agotado") or False),
    }
    d = _leer_sesiones_dict()
    d[sid] = reg
    _escribir_json(ARCHIVO_SESIONES, d)
    _escribir_sesion_activa_id(sid)
    actual = {
        "objetivo": objetivo,
        "objetivo_proyecto": objetivo,
        "archivos": archivos,
        "resumen": resumen,
        "plan": reg["plan"],
        "ultimo_pensamiento": reg["ultimo_pensamiento"],
        "agotado": reg["agotado"],
        "ts": now,
    }
    _escribir_json(ARCHIVO_SESION, actual)
    if plan is not None:
        _escribir_json(ARCHIVO_PLAN, plan if isinstance(plan, dict) else {})
    if notas is not None:
        _escribir_json(ARCHIVO_NOTAS, notas if isinstance(notas, dict) else {})
    if mensajes is not None:
        guardar_mensajes_sesion(sid, mensajes)
    if isinstance(checkpoint, dict) and checkpoint:
        try:
            carpeta = os.path.join(ruta_cache(), "checkpoints")
            os.makedirs(carpeta, exist_ok=True)
            escribir_json(os.path.join(carpeta, f"{sid}.json"), checkpoint,
                          backup=True)
        except Exception:
            pass
    return True


def retomar_sesion(sid) -> dict:
    """Activa una sesión pasada y restaura su contexto en cache/.

    Deja cache/sesion.json y cache/plan.json apuntando a esa sesión, de modo
    que el siguiente turno la inyecte automáticamente. Devuelve la sesión.
    """
    s = cargar_sesion_por_id(sid)
    if not s:
        return {}
    from services.session_checkpoint import cargar as cargar_checkpoint
    s["checkpoint"] = cargar_checkpoint(_workspace_actual(), str(sid))
    _escribir_sesion_activa_id(str(sid))
    actual = {
        "objetivo": s.get("objetivo_proyecto") or s.get("objetivo") or "",
        "objetivo_proyecto": s.get("objetivo_proyecto") or "",
        "archivos": list(s.get("archivos") or []),
        "resumen": s.get("resumen") or "",
        "agotado": bool(s.get("agotado") or s["checkpoint"].get("estado") in ("pendiente", "interrumpido")),
        "ts": time.time(),
    }
    _escribir_json(ARCHIVO_SESION, actual)
    _escribir_json(ARCHIVO_PLAN, s.get("plan") or {})
    marcar_continuacion()
    s["mensajes"] = cargar_mensajes_sesion(str(sid))
    return s


ARCHIVO_CONTINUAR = "continuar.txt"


def marcar_continuacion() -> bool:
    """Marca que el SIGUIENTE turno debe continuar la sesión elegida."""
    try:
        ruta_cache()
        with open(_ruta_archivo(ARCHIVO_CONTINUAR), "w",
                  encoding="utf-8") as f:
            f.write(str(time.time()))
        return True
    except Exception:
        return False


def consumir_marcador_continuacion(max_edad_s: float = 7200) -> bool:
    """True si el usuario acaba de retomar una sesión (y consume la marca)."""
    try:
        ruta = _ruta_archivo(ARCHIVO_CONTINUAR)
        if not os.path.exists(ruta):
            return False
        with open(ruta, "r", encoding="utf-8") as f:
            ts = float((f.read() or "0").strip() or 0)
        try:
            os.remove(ruta)
        except OSError:
            pass
        return 0 <= (time.time() - ts) <= max_edad_s
    except Exception:
        return False


# ------------------------------------------------- resumen para el prompt

def resumen_para_prompt(max_chars: int = 1800,
                        incluir_sin_sesion: bool = True) -> str:
    """Texto compacto con plan+notas+última sesión para reinyectar al modelo.

    ``incluir_sin_sesion=False`` evita que un chat nuevo vea notas o
    proyectos de sesiones anteriores. El modo código y las continuaciones
    explícitas siguen incluyendo la memoria del proyecto.

    Devuelve "" si no hay nada guardado todavía.
    """
    sesion = cargar_sesion() or {}
    if (not incluir_sin_sesion
            and not (sesion.get("objetivo") or sesion.get("archivos"))):
        return ""
    partes = []
    plan = cargar_plan_dict()
    if plan and plan.get("items"):
        lineas = [f"[{'x' if it.get('hecho') else ' '}] {it.get('texto', '')}"
                  for it in plan["items"][:20]]
        partes.append("PLAN GUARDADO (cache/plan.json):\n" + "\n".join(lineas))

    sesion = cargar_sesion()
    if sesion:
        objetivo = (sesion.get("objetivo_proyecto")
                    or sesion.get("objetivo") or "")
        archivos = sesion.get("archivos") or []
        resumen = sesion.get("resumen") or ""
        pieza = "ÚLTIMA SESIÓN (proyecto a retomar):"
        if objetivo:
            pieza += f" objetivo={objetivo[:200]}"
        if archivos:
            pieza += "; archivos: " + ", ".join(str(a) for a in archivos[:10])
        if resumen:
            pieza += f"; último avance: {resumen[:400]}"
        partes.append(pieza)

    notas = cargar_notas()
    if notas:
        recientes = sorted(notas.items(), key=lambda kv: kv[1].get("ts", 0),
                           reverse=True)[:12]
        lineas = [f"- {k}: {str(v.get('valor', ''))[:160]}" for k, v in recientes]
        partes.append("NOTAS DEL PROYECTO (cache/notas.json):\n" + "\n".join(lineas))

    texto = "\n\n".join(partes)
    if len(texto) > max_chars:
        texto = texto[:max_chars] + "\n[...resumen recortado...]"
    return texto


def _leer_sesion_activa_id():
    return actual().session_id if actual() else _leer_sesion_activa_id_archivo()


def _transaccion(function):
    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        with _lock:
            from services.session_checkpoint import es_vigente
            if actual() and not es_vigente():
                return False
            return function(*args, **kwargs)
    return wrapped


for _name in ('guardar_nota', 'eliminar_nota', 'guardar_sesion', '_registrar_en_sesiones',
              'guardar_mensajes_sesion', 'agregar_mensaje_sesion', 'actualizar_ultimo_mensaje_sesion',
              'registrar_archivo_sesion', 'actualizar_plan_sesion', 'guardar_pensamiento_sesion',
              'nueva_sesion', 'retomar_sesion'):
    globals()[_name] = _transaccion(globals()[_name])
