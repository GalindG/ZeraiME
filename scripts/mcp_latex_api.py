"""Prueba API: el agente crea un PDF LaTeX y luego cambia margen/autor."""
import json
import os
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
PROY = Path(tempfile.mkdtemp(prefix="zeraime_mcp_latex_"))
LOG = ROOT / "docs" / "capturas_qt" / "mcp_latex_api.log"
REPORTE = {"proyecto": str(PROY)}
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

sid = cache_proyecto.nueva_sesion("MCP PDF LaTeX", "constructor")
REPORTE["sid"] = sid


def log(*a):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")


def turno(prompt, limite=240):
    run = RunContext.crear(sid, str(PROY), cfg)
    final, eventos = {}, []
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
            "tools": sorted({e.get("nombre") for e in eventos
                             if isinstance(e, dict) and e.get("nombre")})}


try:
    r1 = turno(
        "Crea en este proyecto un PDF real con LaTeX usando la herramienta pdf_latex_crear. "
        "Título: 'Informe MCP', autor: 'Ana', portada sí, márgenes 2.5cm, dos secciones: "
        "Introducción y Conclusión. No inventes una portada con otra herramienta. "
        "Guarda el PDF como informe_mcp.pdf y comprueba que existe.", 240)
    REPORTE["creacion"] = r1
    log("creacion", r1)
    pdf = PROY / "informe_mcp.pdf"
    tex = PROY / "informe_mcp.tex"
    REPORTE["pdf_creado"] = pdf.exists()
    REPORTE["tex_creado"] = tex.exists()
    if pdf.exists() and tex.exists():
        r2 = turno(
            "Edita el PDF LaTeX informe_mcp.pdf con pdf_latex_editar: cambia el autor a "
            "'Beatriz' y los márgenes a 3cm. Recompila y confirma el PDF actualizado.", 240)
        REPORTE["edicion"] = r2
        log("edicion", r2)
        try:
            import pymupdf
            doc = pymupdf.open(pdf)
            REPORTE["texto_pdf"] = doc[0].get_text()[:400]
            REPORTE["paginas"] = len(doc)
            doc.close()
        except Exception as exc:
            REPORTE["texto_pdf_error"] = str(exc)
    REPORTE["archivos"] = [p.name for p in PROY.iterdir() if p.is_file()]
except Exception as exc:
    import traceback
    traceback.print_exc()
    REPORTE["error"] = f"{type(exc).__name__}: {exc}"
finally:
    (ROOT / "docs" / "capturas_qt" / "mcp_latex_api.json").write_text(
        json.dumps(REPORTE, ensure_ascii=False, indent=2), encoding="utf-8")
    guardar_configuracion(SNAP)
    os._exit(0)
