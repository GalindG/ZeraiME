"""Recorrido Fase 4: juego Mario Kart HTML + servidor Python + SQLite por API.

Abre el Chat Qt con panel de agente, ejecuta Simple y Constructor, captura el
panel y verifica archivos, base de datos y navegador. Restaura la configuraciÃ³n.
"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from model.config_manager import cargar_configuracion, guardar_configuracion

SNAP = dict(cargar_configuracion())
PROY = Path(tempfile.mkdtemp(prefix="zeraime_fase4_juego_"))
LOG = ROOT / "docs" / "capturas_qt" / "fase4_juego_api.log"
REPORTE = {"inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "proyecto": str(PROY)}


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

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

app = QApplication(sys.argv)
from view_qt import acrilico_qt
acrilico_qt.instalar_filtro(app)
from view_qt.app_window_qt import ZeraiApp
from PIL import ImageGrab

z = ZeraiApp()
DPR = app.primaryScreen().devicePixelRatio()
z._autorizar_todo = True
z.toggle("chat")
v, chat = z.cajones["chat"]
chat.set_proyecto(str(PROY))
traza = []
respuestas = []
z.puente.traza.connect(traza.append)
z.puente.respuesta.connect(respuestas.append)


def pump(segundos):
    fin = time.time() + segundos
    while time.time() < fin:
        app.processEvents()
        time.sleep(0.03)


def capturar(nombre):
    x, y, w, h = v.x(), v.y(), v.width(), v.height()
    img = ImageGrab.grab()
    img.crop((int(x * DPR) - 8, int(y * DPR) - 8,
              int((x + w) * DPR) + 8, int((y + h) * DPR) + 8)).save(
        ROOT / "docs" / "capturas_qt" / nombre)


def esperar(limite, nombre):
    t0 = time.time()
    ultimo = 0
    while not respuestas and time.time() - t0 < limite:
        pump(0.5)
        transcurrido = int(time.time() - t0)
        if transcurrido - ultimo >= 30:
            ultimo = transcurrido
            capturar(f"fase4_juego_{nombre}_{transcurrido:03d}.png")
    if respuestas:
        return respuestas.pop(0)
    z._detener()
    pump(2)
    return "[TIMEOUT]"


def resumen_panel():
    p = chat.panel_agente
    return {
        "etapas": p.lbl_etapas.toPlainText()[:600],
        "actividad": p.txt_actividad.toPlainText()[-1200:],
        "diffs": p.txt_diffs.toPlainText()[-800:],
        "archivos_widgets": p.lst_archivos.count(),
        "capturas_widgets": p.lst_capturas.count(),
        "estado": p.lbl_estado.text(),
    }


def esquema_db():
    datos = {}
    for db in PROY.rglob("*"):
        if db.suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
            continue
        try:
            con = sqlite3.connect(db)
            tablas = [r[0] for r in con.execute(
                "select name from sqlite_master where type='table'").fetchall()]
            cols = {t: [r[1] for r in con.execute(f"pragma table_info('{t}')").fetchall()]
                    for t in tablas}
            datos[db.name] = {"tablas": tablas, "columnas": cols}
            con.close()
        except Exception as exc:
            datos[db.name] = {"error": str(exc)}
    return datos


def verificar():
    archivos = [p.relative_to(PROY).as_posix() for p in PROY.rglob("*")
                if p.is_file() and "cache" not in p.parts and ".venv" not in p.parts
                and "__pycache__" not in p.parts]
    html = [a for a in archivos if a.lower().endswith((".html", ".htm"))]
    js = [a for a in archivos if a.lower().endswith(".js")]
    py = [a for a in archivos if a.lower().endswith(".py")]
    bds = [a for a in archivos if a.lower().endswith((".db", ".sqlite", ".sqlite3"))]
    capturas = [p.relative_to(PROY).as_posix() for p in PROY.rglob("*.png")]
    return {"archivos": archivos[:60], "html": html, "js": js, "py": py,
            "sqlite": bds, "capturas": capturas[:20], "esquema": esquema_db()}


try:
    chat.combo_modo.setCurrentText("CÃ³digo")
    chat.combo_submodo.setCurrentText("Simple")
    chat.append_user("Genera un ejemplo breve de ordenamiento en Python, solo markdown copiable.")
    z._enviar_chat("Genera un ejemplo breve de ordenamiento en Python, solo markdown copiable.",
                   True, [], "simple")
    simple = esperar(90, "simple")
    REPORTE["simple"] = {"respuesta": simple[:800], "panel": resumen_panel(),
                         "archivos_antes": len(list(PROY.rglob("*")))}
    log("simple:", simple[:200])

    chat.combo_submodo.setCurrentText("Constructor")
    prompt = (
        "Crea en esta carpeta un juego de carreras estilo Mario Kart jugable en HTML5 "
        "canvas (autos, pista, vueltas, controles y rÃ©cords). Incluye una base de datos "
        "SQLite real en un archivo records.db para guardar los mejores tiempos, y un "
        "servidor Python mÃ­nimo (stdlib http.server o FastAPI) que sirva el juego y "
        "exponga /api/records usando sqlite3. Ejecuta el servidor, verifica el juego en "
        "el navegador, guarda una captura y cierra el proceso al terminar.")
    chat.append_user(prompt)
    z._enviar_chat(prompt, True, [], "constructor")
    final = esperar(480, "constructor")
    capturar("fase4_juego_final.png")
    ver = verificar()
    REPORTE["constructor"] = {"respuesta": final[:2000], "panel": resumen_panel(),
                              "verificacion": ver}
    log("constructor:", final[:300])
    log("archivos:", json.dumps(ver, ensure_ascii=False)[:1200])
except Exception as exc:
    import traceback
    traceback.print_exc()
    REPORTE["error"] = f"{type(exc).__name__}: {exc}"
finally:
    capturar("fase4_juego_cierre.png")
    REPORTE["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (ROOT / "docs" / "capturas_qt" / "fase4_juego_api.json").write_text(
        json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
    guardar_configuracion(SNAP)
    os._exit(0)

