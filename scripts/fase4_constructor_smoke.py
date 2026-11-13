"""Recorrido Fase 4 del Constructor API, headless y acotado.

Crea un proyecto aislado en Temp con un lanzador que falla, ejecuta los turnos
con el perfil API de código, verifica evidencias y escribe un informe JSON.
No abre la interfaz Qt; restaura la configuración y cierra procesos hijos.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from model.config_manager import cargar_configuracion, guardar_configuracion

SNAPSHOT = dict(cargar_configuracion())
REPORTE = {"inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
LOG = ROOT / "docs" / "capturas_qt" / "fase4_constructor_smoke.log"


def log(*partes):
    texto = " ".join(str(p) for p in partes)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto, flush=True)


def arbol_hash(base: Path):
    h = hashlib.sha256()
    for ruta in sorted(base.rglob("*")):
        if not ruta.is_file() or "cache" in ruta.parts:
            continue
        h.update(ruta.relative_to(base).as_posix().encode())
        h.update(ruta.read_bytes())
    return h.hexdigest()


def traza_texto(eventos):
    return "\n".join(json.dumps(e, ensure_ascii=False, default=str) for e in eventos)


def procesos_app(proyecto: Path):
    import psutil
    vivos = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmd = p.info.get("cmdline") or []
            if any("app.py" in c for c in cmd):
                try:
                    if Path(p.cwd()) == proyecto:
                        vivos.append(p.info["pid"])
                except Exception:
                    pass
        except Exception:
            continue
    return vivos


def ejecutar_turno(prompt, modo, limite, proyecto, sid, eventos, prefijo):
    from services import ai_agent
    from services.confirmaciones import confirmaciones
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto

    cfg = cargar_configuracion()
    cfg["_interaccion"] = modo
    cfg["modo_api_codigo"] = True
    cfg["modo_api_chat"] = True
    cfg["ruta_archivos"] = str(proyecto)
    cfg["escucha_continua_activa"] = False
    guardar_configuracion(cfg)
    if not sid:
        sid = cache_proyecto.nueva_sesion(prefijo, "constructor")

    run = RunContext.crear(sid, str(proyecto), cfg)
    vencido = {"si": False}

    def cancelar():
        vencido["si"] = True
        run.cancel()

    vigilante = threading.Timer(limite, cancelar)
    vigilante.daemon = True
    vigilante.start()
    t0 = time.time()
    try:
        with usar(run), confirmaciones(lambda n, d: True):
            respuesta = ai_agent.invocar_ia(
                prompt, modo_codigo=(modo != "chat"),
                permiso_cb=lambda n, d: True,
                traza_cb=lambda ev: eventos.append(ev))
    finally:
        vigilante.cancel()
    return {
        "sid": sid, "run": run, "respuesta": respuesta,
        "segundos": round(time.time() - t0, 1), "cancelado_por_limite": vencido["si"],
    }


def escribir_proyecto(proyecto: Path):
    (proyecto / "app.py").write_text(
        "import tkinter as tk\n"
        "from config_app import TITULO\n"
        "root = tk.Tk()\n"
        "root.title(TITULO)\n"
        "tk.Button(root, text='Pulsame', command=lambda: root.title('pulso')).pack(padx=40, pady=30)\n"
        "root.mainloop()\n", encoding="utf-8")
    (proyecto / "lanzador.bat").write_text(
        '@echo off\n"' + sys.executable + '" app.py\n', encoding="utf-8")


def main():
    proyecto = Path(tempfile.mkdtemp(prefix="zeraime_fase4_"))
    escribir_proyecto(proyecto)
    REPORTE["proyecto"] = str(proyecto)
    log("proyecto aislado:", proyecto)

    eventos_simple = []
    antes = arbol_hash(proyecto)
    simple = ejecutar_turno(
        "Explica en una sola frase qué es la sucesión de Fibonacci. "
        "No crees ni modifiques archivos.", "simple", 90, proyecto, "", eventos_simple,
        "Fase4 simple Fibonacci")
    despues = arbol_hash(proyecto)
    REPORTE["simple"] = {
        "ok": bool((simple["respuesta"] or "").strip()) and antes == despues,
        "arbol_sin_cambios": antes == despues,
        "respuesta": (simple["respuesta"] or "")[:400],
        "segundos": simple["segundos"],
        "cancelado_por_limite": simple["cancelado_por_limite"],
    }
    log("simple:", REPORTE["simple"])

    eventos = []
    t0 = time.time()
    constructor = ejecutar_turno(
        "El lanzador lanzador.bat de este proyecto falla al abrirse. Abre el lanzador, "
        "captura el error real, corrige el código, vuelve a ejecutar el lanzador hasta "
        "que la ventana abra, prueba una interacción con el botón, guarda una captura "
        "de verificación dentro del proyecto y cierra el proceso al terminar.",
        "constructor", 420, proyecto, simple["sid"], eventos, "Fase4 constructor")
    texto_traza = traza_texto(eventos)
    app_py = (proyecto / "app.py").read_text(encoding="utf-8")
    config_app = (proyecto / "config_app.py").exists()
    pngs = list(proyecto.rglob("*.png"))
    vivos = procesos_app(proyecto)
    REPORTE["constructor"] = {
        "ok": False,
        "segundos": constructor["segundos"],
        "cancelado_por_limite": constructor["cancelado_por_limite"],
        "respuesta": (constructor["respuesta"] or "")[:1200],
        "lanzo_lanzador": "lanzador" in texto_traza.lower(),
        "error_real": any(k in texto_traza for k in ("ModuleNotFoundError", "config_app", "Traceback")),
        "app_py_valido": "config_app" in app_py and "def main" in app_py,
        "config_app_creado": config_app,
        "capturas": [str(p.relative_to(proyecto)) for p in pngs],
        "interaccion": any(k in texto_traza.lower() for k in ("ui_escritorio", "click", "pulsame")),
        "cerro_proceso": not vivos,
        "procesos_vivos": vivos,
        "herramientas": sorted({e.get("nombre") for e in eventos
                                if isinstance(e, dict) and e.get("nombre")}),
    }
    REPORTE["constructor"]["ok"] = bool(
        REPORTE["constructor"]["error_real"]
        and REPORTE["constructor"]["app_py_valido"]
        and REPORTE["constructor"]["config_app_creado"]
        and REPORTE["constructor"]["cerro_proceso"]
        and (REPORTE["constructor"]["capturas"] or REPORTE["constructor"]["interaccion"]))
    if pngs:
        destino = ROOT / "docs" / "capturas_qt" / "fase4_constructor_capture.png"
        shutil.copyfile(pngs[0], destino)
    log("constructor:", json.dumps(REPORTE["constructor"], ensure_ascii=False)[:1200])

    from services import session_checkpoint as scp
    from services.run_context import RunContext, usar

    run_chk = RunContext.crear(constructor["sid"], str(proyecto), cargar_configuracion())
    with usar(run_chk):
        estado1 = scp.cargar()

    eventos_corte = []
    corte = ejecutar_turno(
        "Añade a app.py un botón Contador que incremente un número en pantalla y "
        "mantén el resto del proyecto funcionando.", "constructor", 25, proyecto,
        constructor["sid"], eventos_corte, "Fase4 corte")
    with usar(run_chk):
        estado2 = scp.cargar()
    REPORTE["interrupcion"] = {
        "cancelado_por_limite": corte["cancelado_por_limite"],
        "estado_previo": estado1.get("estado"),
        "estado_tras_corte": estado2.get("estado"),
        "tiene_pendiente": bool(estado2.get("pendiente") or estado2.get("por_revisar")),
        "respuesta": (corte["respuesta"] or "")[:400],
        "segundos": corte["segundos"],
    }
    log("interrupcion:", REPORTE["interrupcion"])

    from services.tools import cache_proyecto
    cache_proyecto.marcar_continuacion()
    eventos_reanuda = []
    reanuda = ejecutar_turno(
        "Continúa el trabajo pendiente de esta sesión. Comprueba el estado en disco "
        "antes de cambiar archivos y termina la tarea interrumpida.",
        "constructor", 240, proyecto, constructor["sid"], eventos_reanuda, "Fase4 reanuda")
    with usar(run_chk):
        estado3 = scp.cargar()
    texto_reanuda = traza_texto(eventos_reanuda)
    REPORTE["reanudacion"] = {
        "ok": bool((reanuda["respuesta"] or "").strip()),
        "segundos": reanuda["segundos"],
        "cancelado_por_limite": reanuda["cancelado_por_limite"],
        "respuesta": (reanuda["respuesta"] or "")[:1200],
        "bloqueo_repeticion": "Operación previa sin resultado confirmado" in texto_reanuda,
        "estado_final": estado3.get("estado"),
        "run_id_actualizado": estado3.get("run_id") != estado2.get("run_id"),
        "conserva_objetivo": bool(estado3.get("objetivo")),
    }
    log("reanudacion:", REPORTE["reanudacion"])

    REPORTE["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    salida = ROOT / "docs" / "capturas_qt" / "fase4_constructor_smoke.json"
    salida.write_text(json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
    log("informe:", salida)


try:
    main()
except Exception as exc:
    import traceback
    traceback.print_exc()
    REPORTE["error"] = f"{type(exc).__name__}: {exc}"
    salida = ROOT / "docs" / "capturas_qt" / "fase4_constructor_smoke.json"
    salida.write_text(json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    cfg = cargar_configuracion()
    cfg.clear()
    cfg.update(SNAPSHOT)
    guardar_configuracion(cfg)
    for pid in procesos_app(Path(REPORTE.get("proyecto", "."))):
        try:
            import psutil
            psutil.Process(pid).kill()
        except Exception:
            pass
