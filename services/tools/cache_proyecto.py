"""Cache del proyecto: plan + notas + última sesión, en <carpeta de trabajo>/cache/.

Es la memoria de trabajo del agente: lo que planeó, lo que aprendió y lo que
tocó. Se persiste en JSON dentro del workspace designado para que el modelo
pueda retomar el mismo proyecto entre conversaciones (se le reinyecta por
prompt y puede consultarlo con las tools plan_leer / notas_leer).

No toca Tkinter. Nunca lanza: todo fallo se degrada a dict vacío / False.
"""

import json
import os
import threading
import time

CARPETA_CACHE = "cache"

ARCHIVO_PLAN = "plan.json"
ARCHIVO_NOTAS = "notas.json"
ARCHIVO_SESION = "sesion.json"

MAX_NOTAS = 60
MAX_VALOR_NOTA = 2000
MAX_CLAVE_NOTA = 80

_lock = threading.Lock()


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


def _leer_json(nombre: str):
    try:
        with open(_ruta_archivo(nombre), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _escribir_json(nombre: str, datos) -> bool:
    with _lock:
        try:
            ruta_cache()
            temporal = _ruta_archivo(nombre) + ".tmp"
            with open(temporal, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2)
            os.replace(temporal, _ruta_archivo(nombre))
            return True
        except Exception:
            return False


# --------------------------------------------------------------------- plan

def guardar_plan(plan) -> bool:
    """Persiste un objeto Plan (o su dict) en cache/plan.json."""
    try:
        datos = plan.to_dict() if hasattr(plan, "to_dict") else dict(plan or {})
        datos["actualizado"] = time.time()
        return _escribir_json(ARCHIVO_PLAN, datos)
    except Exception:
        return False


def cargar_plan_dict():
    """Devuelve el dict del plan persistido (o None)."""
    datos = _leer_json(ARCHIVO_PLAN)
    if isinstance(datos, dict) and datos.get("items"):
        return datos
    return None


def borrar_plan() -> bool:
    return _escribir_json(ARCHIVO_PLAN, {"items": [], "pendientes": 0,
                                         "actualizado": time.time()})


# -------------------------------------------------------------------- notas

def cargar_notas() -> dict:
    """{"clave": {"valor": str, "ts": float}} — dict vacío si no existe."""
    datos = _leer_json(ARCHIVO_NOTAS)
    return datos if isinstance(datos, dict) else {}


def guardar_nota(clave: str, valor: str) -> bool:
    clave = str(clave or "").strip()[:MAX_CLAVE_NOTA]
    if not clave:
        return False
    notas = cargar_notas()
    notas[clave] = {"valor": str(valor or "")[:MAX_VALOR_NOTA],
                    "ts": time.time()}
    # poda: conserva las MAX_NOTAS más recientes
    if len(notas) > MAX_NOTAS:
        recientes = sorted(notas.items(), key=lambda kv: kv[1].get("ts", 0),
                           reverse=True)[:MAX_NOTAS]
        notas = dict(recientes)
    return _escribir_json(ARCHIVO_NOTAS, notas)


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
    notas = cargar_notas()
    bajas = [k for k in notas if k.lower() == str(clave or "").strip().lower()]
    if not bajas:
        return False
    for k in bajas:
        notas.pop(k, None)
    return _escribir_json(ARCHIVO_NOTAS, notas)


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
        datos["ts"] = time.time()
        return _escribir_json(ARCHIVO_SESION, datos)
    except Exception:
        return False


def cargar_sesion():
    datos = _leer_json(ARCHIVO_SESION)
    return datos if isinstance(datos, dict) else None


# ------------------------------------------------- resumen para el prompt

def resumen_para_prompt(max_chars: int = 1800) -> str:
    """Texto compacto con plan+notas+última sesión para reinyectar al modelo.

    Devuelve "" si no hay nada guardado todavía.
    """
    partes = []
    plan = cargar_plan_dict()
    if plan and plan.get("items"):
        lineas = [f"[{'x' if it.get('hecho') else ' '}] {it.get('texto', '')}"
                  for it in plan["items"][:20]]
        partes.append("PLAN GUARDADO (cache/plan.json):\n" + "\n".join(lineas))

    sesion = cargar_sesion()
    if sesion:
        objetivo = sesion.get("objetivo") or ""
        archivos = sesion.get("archivos") or []
        resumen = sesion.get("resumen") or ""
        pieza = "ÚLTIMA SESIÓN:"
        if objetivo:
            pieza += f" objetivo={objetivo[:200]}"
        if archivos:
            pieza += "; archivos tocados: " + ", ".join(str(a) for a in archivos[:10])
        if resumen:
            pieza += f"; {resumen[:400]}"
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
