"""Prueba Fase 5: app Python con botones, requirements, venv e instalación real."""
import json
import os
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

SNAP = dict(cargar_configuracion())
PROY = Path(tempfile.mkdtemp(prefix="zeraime_fase5_py_"))
REPORTE = {"inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "proyecto": str(PROY)}
LOG = ROOT / "docs" / "capturas_qt" / "fase5_python_app.log"


def log(*partes):
    texto = " ".join(str(p) for p in partes)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto, flush=True)


cfg = dict(SNAP)
cfg["ruta_archivos"] = str(PROY)
cfg["modo_api_codigo"] = True
cfg["modo_api_chat"] = True
cfg["escucha_continua_activa"] = False
guardar_configuracion(cfg)

from services import ai_agent
from services.confirmaciones import confirmaciones
from services.run_context import RunContext, usar
from services.tools import cache_proyecto

sid = cache_proyecto.nueva_sesion("Fase5 app Python botones", "constructor")
REPORTE["sid"] = sid


def ejecutar(prompt, limite):
    run = RunContext.crear(sid, str(PROY), cfg)
    eventos = []
    final = {}
    vencido = {"si": False}

    def cancelar():
        vencido["si"] = True
        run.cancel()

    vig = threading.Timer(limite, cancelar)
    vig.daemon = True
    vig.start()
    t0 = time.time()
    try:
        with usar(run), confirmaciones(lambda n, d: True):
            final["texto"] = ai_agent.invocar_ia(
                prompt, modo_codigo=True, permiso_cb=lambda n, d: True,
                traza_cb=eventos.append)
    finally:
        vig.cancel()
    return {"respuesta": final.get("texto") or "", "segundos": round(time.time() - t0, 1),
            "cancelado": vencido["si"],
            "herramientas": sorted({e.get("nombre") for e in eventos
                                    if isinstance(e, dict) and e.get("nombre")})}


def archivos():
    return [p.relative_to(PROY).as_posix() for p in PROY.rglob("*")
            if p.is_file() and not any(x in p.parts for x in ("cache", "__pycache__"))
            and ".venv/Lib" not in p.as_posix()]


def venv_python():
    for rel in (".venv/Scripts/python.exe", "venv/Scripts/python.exe"):
        p = PROY / rel
        if p.is_file():
            return p
    return None


def paquete_ok(py):
    try:
        r = subprocess.run([str(py), "-c", "import customtkinter as c; print(c.__version__)"],
                           cwd=PROY, capture_output=True, text=True, timeout=40)
        return r.returncode == 0, (r.stdout or r.stderr).strip()[:200]
    except Exception as exc:
        return False, str(exc)


def ventana_y_captura(py):
    proc = subprocess.Popen([str(py), "app.py"], cwd=PROY)
    time.sleep(3)
    titulo = ""
    try:
        import pygetwindow as gw
        ventanas = [w for w in gw.getAllWindows() if w.title and "Contador" in w.title]
        if ventanas:
            w = ventanas[0]
            titulo = w.title
            import pyautogui
            pyautogui.click(w.left + max(20, w.width // 3), w.top + max(40, w.height // 2))
            time.sleep(0.4)
    except Exception:
        pass
    from PIL import ImageGrab
    ImageGrab.grab().save(ROOT / "docs" / "capturas_qt" / "fase5_python_app.png")
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, timeout=20)
    except Exception:
        proc.terminate()
    return titulo


prompt = (
    "Crea en esta carpeta una aplicación de escritorio en Python con interfaz y botones "
    "usando customtkinter (título de ventana 'Contador Fase4', una etiqueta con el número "
    "y botones '+1' y 'Reiniciar'). Crea requirements.txt con customtkinter. Crea el "
    "entorno virtual .venv con python -m venv .venv, instala requirements.txt con "
    ".venv\\Scripts\\python -m pip install -r requirements.txt, ejecuta app.py, prueba el "
    "botón +1, guarda una captura y cierra el proceso. Usa las herramientas entorno, crear, "
    "instalar/ejecutar y ui_escritorio; verifica que el entorno y la app funcionan.")

try:
    primero = ejecutar(prompt, 420)
    REPORTE["primer_turno"] = primero
    log("turno1:", primero["respuesta"][:400])
    py = venv_python()
    ok_pkg, detalle_pkg = paquete_ok(py) if py else (False, "sin .venv")
    if not (py and ok_pkg):
        cache_proyecto.marcar_continuacion()
        segundo = ejecutar(
            "Continúa el trabajo pendiente: completa requirements.txt, crea .venv, instala "
            "las dependencias, ejecuta la app, pulsa +1, guarda captura y cierra el proceso.",
            300)
        REPORTE["segundo_turno"] = segundo
        log("turno2:", segundo["respuesta"][:400])
        py = venv_python()
        ok_pkg, detalle_pkg = paquete_ok(py) if py else (False, "sin .venv")

    arch = archivos()
    app_py = (PROY / "app.py").read_text(encoding="utf-8", errors="ignore") if (PROY / "app.py").exists() else ""
    req = (PROY / "requirements.txt").read_text(encoding="utf-8", errors="ignore") if (PROY / "requirements.txt").exists() else ""
    pngs = [p.relative_to(PROY).as_posix() for p in PROY.rglob("*.png")]
    titulo = ventana_y_captura(py) if py else ""
    REPORTE["verificacion"] = {
        "archivos": arch[:60],
        "app_py": bool(app_py),
        "requirements": req[:300],
        "venv": str(py) if py else "",
        "paquete_customtkinter": {"ok": ok_pkg, "detalle": detalle_pkg},
        "botones_en_codigo": all(x in app_py for x in ("CTkButton", "+1", "Reiniciar")),
        "titulo_ventana": titulo,
        "capturas": pngs[:20],
    }
    log("verificacion:", json.dumps(REPORTE["verificacion"], ensure_ascii=False)[:1200])
except Exception as exc:
    import traceback
    traceback.print_exc()
    REPORTE["error"] = f"{type(exc).__name__}: {exc}"
finally:
    REPORTE["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ROOT / "docs" / "capturas_qt" / "fase5_python_app.json").write_text(
        json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
    guardar_configuracion(SNAP)
    os._exit(0)
