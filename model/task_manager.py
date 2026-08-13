import json
import os
import time
import threading
from utils.paths_utils import get_appdata_dir

TAREAS_PATH = os.path.join(get_appdata_dir(), "tareas.json")
_tareas_lock = threading.Lock()

def cargar_tareas() -> list:
    with _tareas_lock:
        if not os.path.exists(TAREAS_PATH): return []
        try:
            with open(TAREAS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []

def guardar_tareas(tareas: list):
    with _tareas_lock:
        os.makedirs(os.path.dirname(TAREAS_PATH), exist_ok=True)
        with open(TAREAS_PATH, "w", encoding="utf-8") as f:
            json.dump(tareas, f, indent=4, ensure_ascii=False)

def agregar_tarea(descripcion: str, timestamp_limite: float):
    tareas = cargar_tareas()
    nueva = {
        "id": int(time.time() * 1000),
        "descripcion": descripcion,
        "timestamp": timestamp_limite,
        "notificada": False
    }
    tareas.append(nueva)
    guardar_tareas(tareas)

def obtener_tareas_vencidas() -> list:
    tareas = cargar_tareas()
    vencidas = []
    ahora = time.time()
    for t in tareas:
        if not t.get("notificada") and t.get("timestamp", 0) <= ahora:
            vencidas.append(t)
    return vencidas

def marcar_notificada(id_tarea: int):
    tareas = cargar_tareas()
    for t in tareas:
        if t["id"] == id_tarea:
            t["notificada"] = True
    guardar_tareas(tareas)

def formatear_pendientes_texto() -> str:
    tareas = cargar_tareas()
    pendientes = [t for t in tareas if not t.get("notificada")]
    if not pendientes:
        return "No hay tareas pendientes."

    lineas = []
    for t in pendientes:
        fecha_str = time.strftime('%d/%m/%Y %H:%M', time.localtime(t['timestamp']))
        lineas.append(f"- {t['descripcion']} (Para: {fecha_str})")
    return "\n".join(lineas)