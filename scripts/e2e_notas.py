"""Prueba manual de notas contra el perfil API de código configurado."""

import argparse
import json
import os
import sys
import tempfile
import threading
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PETICION = """Haz una aplicación local de notas para reemplazar mis tareas en Microsoft To Do.
Trabaja en el workspace actual y crea index.html, styles.css y app.js con las herramientas de archivos.
Implementa altas, marcado como completadas, filtros y persistencia en localStorage.
Usa un plan de creación, verificación y apertura. Guarda una prueba funcional Playwright en
test_notas.py. La prueba debe comprobar las cuatro funciones y emitir un resultado observable.
Ejecuta ese archivo con ejecutar, interprete python y verificacion playwright, en el workspace.
Confirma los pasos con actualizar_plan y su tipo correspondiente. Abre index.html para el usuario.
Si falta una dependencia, indícala y conserva el paso pendiente.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, help="Destino vacío para la aplicación y su evidencia.")
    parser.add_argument("--segundos", type=int, default=240, help="Límite total de la prueba.")
    args = parser.parse_args()

    from model.config_manager import cargar_configuracion
    from model.provider_config import api_disponible, obtener_config_api

    perfil = obtener_config_api("codigo")
    if not api_disponible(perfil):
        parser.error("Configura un perfil API de código válido.")
    configuracion = cargar_configuracion()
    raiz = (args.workspace or Path(tempfile.mkdtemp(prefix="zerai-notas-api-"))).resolve()
    raiz.mkdir(parents=True, exist_ok=True)
    if any(raiz.iterdir()):
        parser.error("El workspace de prueba debe estar vacío.")
    print(f"Workspace de la prueba: {raiz}", flush=True)
    os.environ["APPDATA"] = str(raiz / "cache" / "runtime")
    os.environ["ZERAIME_SESSIONS_DIR"] = str(raiz / "cache" / "sessions")
    os.environ["ZERAI_EMBEDDINGS"] = "0"

    from services.ai_agent import invocar_ia
    from services.run_context import RunContext
    from services.session_checkpoint import cargar

    agente = dict(configuracion.get("agente") or {})
    agente.update(pasos_api=59, revision_visual=False, vision_local=False,
                  clasificar_intencion=False)
    configuracion.update(ruta_archivos=str(raiz), modo_api_codigo=True,
                         modo_api_chat=True, _interaccion="constructor",
                         agente=agente, _proveedores={r: perfil for r in ("codigo", "chat", "vision")})
    run = RunContext.crear("e2e-notas-" + uuid.uuid4().hex[:10], raiz, configuracion)

    eventos = []
    pasos = 0

    def evento(ev):
        nonlocal pasos
        eventos.append(ev)
        if ev.get("tipo") == "iteracion":
            pasos += 1
            print(f"Paso {pasos}", flush=True)
            if pasos >= 59:
                run.cancel()
        elif ev.get("tipo") in ("tool_fin", "loop_guard"):
            print(ev.get("nombre") or ev["tipo"], ev.get("ok", ev.get("nivel")), flush=True)

    def permiso(nombre, datos):
        if nombre not in ("ejecutar", "probar", "abrir"):
            return False
        texto = str(datos.get("comando") or "").lower()
        return not any(p in texto for p in ("install", "winget", "git ", "curl ", "invoke-webrequest"))

    reloj = threading.Timer(max(1, args.segundos), run.cancel)
    reloj.daemon = True
    reloj.start()
    try:
        respuesta = invocar_ia(PETICION, modo_codigo=True, permiso_cb=permiso,
                               traza_cb=evento, ejecucion=run)
    finally:
        reloj.cancel()
    checkpoint = cargar(str(raiz), run.session_id)
    plan = (checkpoint.get("plan") or {}).get("items") or []
    tipos = {p.get("tipo") for p in plan if p.get("hecho") and p.get("evidencia")}
    archivos = [n for n in ("index.html", "styles.css", "app.js", "test_notas.py")
                if (raiz / n).is_file() and (raiz / n).stat().st_size]
    resultado = {"pasos": pasos, "workspace": str(raiz), "archivos": archivos,
                 "tipos_completados": sorted(tipos), "estado": checkpoint.get("estado"),
                 "respuesta": str(respuesta)}
    resultado["ok"] = (0 < pasos < 60 and len(archivos) == 4
                       and tipos == {"creacion", "verificacion", "apertura"}
                       and resultado["estado"] == "terminado")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
