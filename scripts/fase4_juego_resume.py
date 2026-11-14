"""Reanuda el Constructor del juego API desde el checkpoint y verifica artefactos."""
import json
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from model.config_manager import cargar_configuracion, guardar_configuracion

SNAP = dict(cargar_configuracion())
BASE = Path(os.environ.get(
    "JUEGO_DIR",
    r"C:\Users\galin\AppData\Local\Temp\zeraime_fase4_juego_fq3ffw8s"))
SID = os.environ.get("JUEGO_SID", "20261113_180241")
REPORTE = {"inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "proyecto": str(BASE), "sid": SID}
LOG = ROOT / "docs" / "capturas_qt" / "fase4_juego_resume.log"


def log(*partes):
    texto = " ".join(str(p) for p in partes)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto, flush=True)


cfg = dict(SNAP)
cfg["ruta_archivos"] = str(BASE)
cfg["modo_api_codigo"] = True
cfg["modo_api_chat"] = True
cfg["escucha_continua_activa"] = False
guardar_configuracion(cfg)

from services import ai_agent
from services.confirmaciones import confirmaciones
from services.run_context import RunContext, usar
from services.tools import cache_proyecto

sid = SID or cache_proyecto.sesion_activa_id()
cache_proyecto.marcar_continuacion()
run = RunContext.crear(sid, str(BASE), cfg)
eventos = []
final = {}
vencido = {"si": False}


def cancelar():
    vencido["si"] = True
    run.cancel()


vig = threading.Timer(360, cancelar)
vig.daemon = True
vig.start()
t0 = time.time()
try:
    with usar(run), confirmaciones(lambda n, d: True):
        final["texto"] = ai_agent.invocar_ia(
            "Continúa el trabajo pendiente de esta sesión. Faltan game.js, la base "
            "SQLite records.db y la verificación en navegador. Termina el juego, "
            "ejecuta el servidor, verifica /api/records, guarda una captura y cierra "
            "el proceso; no repitas escrituras ya confirmadas.",
            modo_codigo=True, permiso_cb=lambda n, d: True,
            traza_cb=eventos.append)
finally:
    vig.cancel()
REPORTE["segundos"] = round(time.time() - t0, 1)
REPORTE["cancelado_por_limite"] = vencido["si"]
REPORTE["respuesta"] = (final.get("texto") or "")[:2000]
REPORTE["herramientas"] = sorted({e.get("nombre") for e in eventos
                                  if isinstance(e, dict) and e.get("nombre")})
log("respuesta:", REPORTE["respuesta"][:500])

archivos = [p.relative_to(BASE).as_posix() for p in BASE.rglob("*")
            if p.is_file() and not any(x in p.parts for x in ("cache", ".venv", "__pycache__"))]
html = [a for a in archivos if a.lower().endswith((".html", ".htm"))]
js = [a for a in archivos if a.lower().endswith(".js")]
py = [a for a in archivos if a.lower().endswith(".py")]
bds = [a for a in archivos if a.lower().endswith((".db", ".sqlite", ".sqlite3"))]
capturas = [p.relative_to(BASE).as_posix() for p in BASE.rglob("*.png")]
esquema = {}
for rel in bds:
    try:
        con = sqlite3.connect(BASE / rel)
        tablas = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table'").fetchall()]
        esquema[rel] = {
            "tablas": tablas,
            "columnas": {t: [r[1] for r in con.execute(f"pragma table_info('{t}')").fetchall()]
                         for t in tablas}}
        con.close()
    except Exception as exc:
        esquema[rel] = {"error": str(exc)}
REPORTE["verificacion"] = {"archivos": archivos[:80], "html": html, "js": js, "py": py,
                           "sqlite": bds, "esquema": esquema, "capturas": capturas[:20]}
if capturas:
    import shutil
    shutil.copyfile(BASE / capturas[0], ROOT / "docs" / "capturas_qt" / "fase4_juego_captura.png")
log("verificacion:", json.dumps(REPORTE["verificacion"], ensure_ascii=False)[:1200])

REPORTE["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
(ROOT / "docs" / "capturas_qt" / "fase4_juego_resume.json").write_text(
    json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
guardar_configuracion(SNAP)
os._exit(0)
