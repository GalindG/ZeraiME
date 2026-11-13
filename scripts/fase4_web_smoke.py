"""Recorrido web Fase 4: app FastAPI+SQLite, corte y reanudación con prioridades/filtros."""
import hashlib
import json
import os
import shutil
import sqlite3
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
LOG = ROOT / "docs" / "capturas_qt" / "fase4_web_smoke.log"


def log(*partes):
    texto = " ".join(str(p) for p in partes)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(texto + "\n")
    print(texto, flush=True)


def arbol(base: Path):
    h = hashlib.sha256()
    for ruta in sorted(base.rglob("*")):
        if not ruta.is_file() or "cache" in ruta.parts or "__pycache__" in ruta.parts:
            continue
        h.update(ruta.relative_to(base).as_posix().encode())
        h.update(ruta.read_bytes())
    return h.hexdigest()


def ejecutar(prompt, limite, proyecto, sid, eventos, titulo):
    from services import ai_agent
    from services.confirmaciones import confirmaciones
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto

    cfg = cargar_configuracion()
    cfg["_interaccion"] = "constructor"
    cfg["modo_api_codigo"] = True
    cfg["modo_api_chat"] = True
    cfg["ruta_archivos"] = str(proyecto)
    cfg["escucha_continua_activa"] = False
    guardar_configuracion(cfg)
    sid = sid or cache_proyecto.nueva_sesion(titulo, "constructor")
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
                prompt, modo_codigo=True, permiso_cb=lambda n, d: True,
                traza_cb=lambda ev: eventos.append(ev))
    finally:
        vigilante.cancel()
    return {"sid": sid, "respuesta": respuesta, "segundos": round(time.time() - t0, 1),
            "cancelado": vencido["si"]}


def bases_sqlite(proyecto: Path):
    return [p for p in proyecto.rglob("*") if p.suffix.lower() in (".db", ".sqlite", ".sqlite3")]


def esquema(proyecto: Path):
    datos = {}
    for bd in bases_sqlite(proyecto):
        try:
            con = sqlite3.connect(bd)
            tablas = [r[0] for r in con.execute(
                "select name from sqlite_master where type='table'").fetchall()]
            cols = {}
            for t in tablas:
                cols[t] = [r[1] for r in con.execute(f"pragma table_info('{t}')").fetchall()]
            datos[bd.name] = {"tablas": tablas, "columnas": cols}
            con.close()
        except Exception as exc:
            datos[bd.name] = {"error": str(exc)}
    return datos


def main():
    proyecto = Path(tempfile.mkdtemp(prefix="zeraime_fase4_web_"))
    REPORTE["proyecto"] = str(proyecto)
    log("proyecto web:", proyecto)

    eventos1 = []
    antes = arbol(proyecto)
    t1 = ejecutar(
        "Crea en este proyecto una aplicación web de tareas con FastAPI y SQLite: "
        "crear, listar y completar tareas, una página HTML sencilla, requirements.txt y "
        "una prueba automática. Ejecútala, verifícala en el navegador, guarda una captura "
        "y cierra el proceso al terminar.",
        420, proyecto, "", eventos1, "Fase4 web tareas")
    despues = arbol(proyecto)
    pngs = list(proyecto.rglob("*.png"))
    REPORTE["creacion"] = {
        "segundos": t1["segundos"], "cancelado": t1["cancelado"],
        "respuesta": (t1["respuesta"] or "")[:1000],
        "cambio_archivos": antes != despues,
        "archivos": [p.relative_to(proyecto).as_posix() for p in sorted(proyecto.rglob("*"))
                     if p.is_file() and "cache" not in p.parts][:40],
        "capturas": [p.relative_to(proyecto).as_posix() for p in pngs][:10],
        "sqlite": esquema(proyecto),
    }
    log("creacion:", json.dumps(REPORTE["creacion"], ensure_ascii=False)[:900])

    eventos2 = []
    corte = ejecutar(
        "Añade prioridad alta, media y baja a las tareas y filtros por estado y prioridad. "
        "Incluye migración de la base existente sin borrar tareas.", 30, proyecto, t1["sid"],
        eventos2, "Fase4 web prioridad")
    from services import session_checkpoint as scp
    from services.run_context import RunContext, usar
    chk = RunContext.crear(t1["sid"], str(proyecto), cargar_configuracion())
    with usar(chk):
        estado_corte = scp.cargar()
    REPORTE["corte"] = {"cancelado": corte["cancelado"], "segundos": corte["segundos"],
                        "estado": estado_corte.get("estado"),
                        "pendiente": bool(estado_corte.get("pendiente")),
                        "respuesta": (corte["respuesta"] or "")[:400]}
    log("corte:", REPORTE["corte"])

    from services.tools import cache_proyecto
    cache_proyecto.marcar_continuacion()
    eventos3 = []
    reanuda = ejecutar(
        "Continúa el trabajo pendiente de esta sesión: termina prioridad y filtros con "
        "migración, verifica en el navegador y confirma la persistencia tras reiniciar.",
        300, proyecto, t1["sid"], eventos3, "Fase4 web reanuda")
    codigo = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                       for p in proyecto.rglob("*")
                       if p.is_file() and p.suffix in (".py", ".html", ".js", ".sql")
                       and "cache" not in p.parts)
    with usar(chk):
        estado_final = scp.cargar()
    REPORTE["reanudacion"] = {
        "segundos": reanuda["segundos"], "cancelado": reanuda["cancelado"],
        "respuesta": (reanuda["respuesta"] or "")[:1000],
        "prioridad_en_codigo": any(k in codigo.lower() for k in ("prioridad", "priority")),
        "filtro_en_codigo": any(k in codigo.lower() for k in ("filtrar", "filter")),
        "migracion": any(k in codigo.upper() for k in ("ALTER TABLE", "PRAGMA TABLE_INFO")),
        "sqlite": esquema(proyecto),
        "capturas": [p.relative_to(proyecto).as_posix()
                     for p in proyecto.rglob("*.png")][:10],
        "estado_final": estado_final.get("estado"),
        "run_id_actualizado": estado_final.get("run_id") != estado_corte.get("run_id"),
    }
    log("reanudacion:", json.dumps(REPORTE["reanudacion"], ensure_ascii=False)[:900])

    if pngs:
        shutil.copyfile(pngs[0], ROOT / "docs" / "capturas_qt" / "fase4_web_capture.png")
    REPORTE["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    salida = ROOT / "docs" / "capturas_qt" / "fase4_web_smoke.json"
    salida.write_text(json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
    log("informe:", salida)


try:
    main()
except Exception as exc:
    import traceback
    traceback.print_exc()
    REPORTE["error"] = f"{type(exc).__name__}: {exc}"
    (ROOT / "docs" / "capturas_qt" / "fase4_web_smoke.json").write_text(
        json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
finally:
    cfg = cargar_configuracion()
    cfg.clear()
    cfg.update(SNAPSHOT)
    guardar_configuracion(cfg)
