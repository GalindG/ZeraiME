"""Aceptación del cuadro real con el chat oculto y datos de usuario aislados."""
import argparse
import ast
import contextlib
import faulthandler
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from unittest.mock import patch

from acceptance_agent import CREATE, EXTEND, provider, validate_app


EDIT = (
    "Edita math_tools.py para que total(items, factor=1) multiplique la suma por factor "
    "sin romper llamadas anteriores. Añade pruebas unittest para ambos casos, ejecútalas "
    "y resume los cambios. El archivo adjunto pertenece al proyecto actual."
)

AUDIT = (
    "Retoma la aplicación de tareas existente. Agrega solo GET /health que devuelva "
    '200 con {"status":"ok"} y añade una prueba unittest. Declara los pasos y el archivo '
    "static/index.html como interfaz que debes verificar. Ejecuta las pruebas, inicia el "
    "servidor de nuevo con su receta real y verifica /health y la interfaz con ui_web. "
    "Después del arranque guarda en cache/check_health.py un script auxiliar de verificación "
    "con la biblioteca estándar. Conserva todos los comportamientos anteriores."
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stage", choices=("edit", "create", "extend", "audit", "simple"), required=True)
    parser.add_argument("--backend", choices=("api", "local"), default="api")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--local-model", help="Modelo de código alternativo para la prueba aislada.")
    parser.add_argument("--local-context", type=int, help="Contexto de código para la prueba aislada.")
    parser.add_argument("--seconds", type=int, default=1200)
    args = parser.parse_args()
    api = args.backend == "api"
    original = Path(os.environ["APPDATA"]) / "ZeraiME" / "config_modelos.json"
    if api:
        cloud, raw = provider(original)
    else:
        raw = json.loads(original.read_text(encoding="utf-8")) if original.is_file() else {}
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = str(work / ".runtime")
    os.environ["ZERAI_EMBEDDINGS"] = "0"
    os.environ["OLLAMA_HOST"] = args.ollama_url
    perfil = Path(os.environ["APPDATA"]) / "ZeraiME"
    perfil.mkdir(parents=True, exist_ok=True)
    modelos = {k: raw[k] for k in ("MODELO_CHAT", "MODELO_CODIGO") if k in raw}
    if args.local_model:
        modelos["MODELO_CODIGO"] = args.local_model
    (perfil / "config_modelos.json").write_text(json.dumps(modelos), encoding="utf-8")

    import customtkinter as ctk
    import psutil
    from model.config_manager import DEFAULT_CONFIG, guardar_configuracion
    from model.markdown_blocks import bloques_markdown
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto
    from services.tools.ejecutar import detener_todos
    from view.cuadro_rapido import CuadroRapido
    from view.tabs import chat_tab

    config = dict(DEFAULT_CONFIG, ruta_archivos=str(work), modo_api_codigo=api,
                  modo_api_chat=False, escucha_continua_activa=False)
    if not api and args.local_context:
        config["agente"] = {"codigo_ctx": args.local_context, "codigo_salida": min(1536, args.local_context // 3)}
    guardar_configuracion(config)
    if api:
        config["_proveedores"] = {rol: cloud for rol in ("chat", "codigo", "vision")}
    if args.stage == "edit":
        (work / "math_tools.py").write_text("def total(items):\n    return sum(items)\n", encoding="utf-8")

    root = ctk.CTk()
    root.withdraw()
    root.config = config
    # El recorrido usa los widgets y callbacks reales. Se omiten micrófono,
    # avisos de fondo y el registro global para no interferir con el escritorio.
    root._despachar_ui = lambda *args: None
    started = time.monotonic()
    report = {"stage": args.stage, "backend": args.backend, "finished": False,
              "ram_start_mib": round(psutil.virtual_memory().available / 2**20)}
    report["ram_min_mib"] = report["ram_start_mib"]
    errors = []
    copias = []
    root.report_callback_exception = lambda exc, value, tb: errors.append(str(value))
    try:
        with contextlib.ExitStack() as stack:
            for nombre in ("SystemMonitor", "ClipboardWatcher"):
                stack.enter_context(patch.object(chat_tab, nombre))
            for nombre in ("_precalentar_ubicacion", "_hilo_preparar_voz"):
                stack.enter_context(patch.object(chat_tab.ChatTab, nombre, return_value=None))
            stack.enter_context(patch("view.cuadro_rapido.AtajoGlobal"))
            chat = chat_tab.ChatTab(root, config)
            chat.voz_activada = False
            cuadro = CuadroRapido(root, chat, 20, 20)
            if args.stage == "simple":
                cuadro.copiar = copias.append
            chat.caja_rapida_externa = cuadro
            cuadro.modo.set("Código")
            cuadro.submodo.set("Simple" if args.stage == "simple" else "Constructor")
            cuadro._actualizar_modo()
            if args.stage in ("extend", "audit"):
                sid = cache_proyecto.sesion_activa_id()
                if not sid:
                    raise RuntimeError("Este recorrido requiere una sesión existente.")
                cache_proyecto.retomar_sesion(sid)
            if args.stage == "edit":
                cuadro.agregar_adjuntos([work / "math_tools.py"])

            def autorizar(nombre, params):
                # La autorización de la prueba se limita a los runners del
                # proyecto aislado. El modelo no controla el permiso.
                comando = str(params.get("comando") or "")
                if nombre != "ejecutar" or not Path(params.get("cwd", ".")).resolve().is_relative_to(work):
                    return False
                prefijo = f'"{sys.executable}" -m '
                if not comando.casefold().startswith(prefijo.casefold()):
                    return False
                orden = comando[len(prefijo):]
                return bool(re.fullmatch(r"(?:unittest|py_compile|compileall|uvicorn)(?: [^;&|<>\r\n]*)?", orden))

            confirmar = chat._confirmar_permiso_tool
            def responder_permiso(nombre, params, ev, holder):
                confirmar(nombre, params, ev, holder)
                ventana = chat._dialogos_tools[-1]
                botones = [boton for fila in ventana.winfo_children() for boton in fila.winfo_children()
                           if isinstance(boton, ctk.CTkButton)]
                botones[0 if autorizar(nombre, params) else 1].invoke()
            chat._confirmar_permiso_tool = responder_permiso

            prompt = {"edit": EDIT, "create": CREATE, "extend": EXTEND, "audit": AUDIT,
                      "simple": "Escribe una función iterativa fibonacci(n) en Python. "
                                "Usa índices desde cero: fibonacci(0)=0, fibonacci(1)=1, fibonacci(10)=55. "
                                "Devuelve solo el bloque de código Markdown."}[args.stage]
            def revisar():
                report["ram_min_mib"] = min(report["ram_min_mib"], round(psutil.virtual_memory().available / 2**20))
                if not api and report["ram_min_mib"] < 160:
                    errors.append("RAM disponible por debajo de 160 MiB")
                if errors or time.monotonic() - started > args.seconds:
                    chat._detener_generacion()
                    root.quit()
                elif not chat._stream_generando:
                    report["finished"] = True
                    root.quit()
                else:
                    root.after(100, revisar)

            root.after(0, cuadro.enviar, prompt)
            root.after(150, revisar)
            with (work / "panel-thread-diagnostics.log").open("w", encoding="utf-8") as diag:
                faulthandler.dump_traceback_later(args.seconds + 10, file=diag)
                try:
                    root.mainloop()
                finally:
                    faulthandler.cancel_dump_traceback_later()
            report["response"] = cuadro.respuesta
            if args.stage == "simple":
                widgets = list(cuadro.lectura.winfo_children())
                while widgets:
                    widget = widgets.pop(0)
                    if isinstance(widget, ctk.CTkButton) and widget.cget("text") == "Copiar código":
                        widget.invoke()
                    else:
                        widgets.extend(widget.winfo_children())
            report["chat_visible"] = bool(chat.winfo_ismapped())
            report["diffs"] = [ev.get("archivo") for ev in cuadro.traza if ev.get("tipo") == "diff"]
            report["session"] = cache_proyecto.sesion_activa_id()
            report["errors"] = errors
            cuadro.cerrar()
            chat._cancelar_actual()
    finally:
        root.destroy()
        detener_todos(incluir_persistentes=True)

    if report["finished"] and not errors:
        if args.stage == "edit":
            check = subprocess.run([sys.executable, "-c",
                "from math_tools import total; assert total([2,3]) == 5; assert total([2,3], factor=3) == 15"],
                cwd=work, capture_output=True, text=True, timeout=10)
            report["validation"] = {"ok": check.returncode == 0 and bool(report["diffs"]),
                                    "exit": check.returncode, "error": check.stderr}
        elif args.stage == "simple":
            from model.constantes import MODELO_CODIGO
            report["model"] = MODELO_CODIGO if not api else cloud.get("modelo_codigo")
            bloques = [b for b in bloques_markdown(report["response"]) if b.lenguaje is not None]
            valido = False
            for bloque in bloques:
                if not bloque.completo or (bloque.lenguaje or "").casefold() not in ("py", "python"):
                    continue
                try:
                    tree = ast.parse(bloque.texto)
                except SyntaxError:
                    continue
                valido |= any(isinstance(node, ast.FunctionDef) for node in tree.body)
            copia_exacta = copias == [bloque.texto for bloque in bloques]
            report["validation"] = {"ok": valido and copia_exacta, "blocks": len(bloques), "copy_exact": copia_exacta}
        else:
            with usar(RunContext.crear(report["session"], work, config)):
                report["validation"] = validate_app(work, args.stage in ("extend", "audit"))
            if args.stage == "audit":
                health = subprocess.run([sys.executable, "-c",
                    "from fastapi.testclient import TestClient; from main import app; "
                    "r = TestClient(app).get('/health'); assert r.status_code == 200 and r.json() == {'status': 'ok'}"],
                    cwd=work, capture_output=True, text=True, timeout=10)
                checks = report["validation"]["checks"]
                checks.extend([
                    {"check": "GET /health", "ok": health.returncode == 0},
                    {"check": "script auxiliar guardado", "ok": (work / "cache/check_health.py").is_file()},
                    {"check": "cierre sin avisos incorrectos", "ok": not any(aviso in report["response"] for aviso in
                        ("Plan pendiente: falta el archivo", "puede seguir ejecutándose con la versión anterior"))},
                ])
                report["validation"]["ok"] = all(check["ok"] for check in checks)
    report["seconds"] = round(time.monotonic() - started, 2)
    path = work / f"report-panel-{args.stage}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    resumen = {k: v for k, v in report.items() if k not in ("response", "validation")}
    validacion = report.get("validation", {})
    resumen["validation_ok"] = validacion.get("ok")
    resumen["failed_checks"] = [check["check"] for check in validacion.get("checks", []) if not check["ok"]]
    print(json.dumps(resumen, ensure_ascii=False))
    return 0 if report.get("validation", {}).get("ok") else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
