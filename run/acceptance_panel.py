"""Aceptación del cuadro real con el chat oculto y datos de usuario aislados."""
import argparse
import contextlib
import faulthandler
import json
import os
from pathlib import Path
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stage", choices=("edit", "create", "extend", "simple"), required=True)
    parser.add_argument("--backend", choices=("api", "local"), default="api")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--seconds", type=int, default=1200)
    args = parser.parse_args()
    original = Path(os.environ["APPDATA"]) / "ZeraiME" / "config_modelos.json"
    cloud, raw = provider(original)
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = str(work / ".runtime")
    os.environ["ZERAI_EMBEDDINGS"] = "0"
    os.environ["OLLAMA_HOST"] = args.ollama_url
    perfil = Path(os.environ["APPDATA"]) / "ZeraiME"
    perfil.mkdir(parents=True, exist_ok=True)
    (perfil / "config_modelos.json").write_text(json.dumps(
        {k: raw[k] for k in ("MODELO_CHAT", "MODELO_CODIGO") if k in raw}), encoding="utf-8")

    import customtkinter as ctk
    import psutil
    from model.config_manager import DEFAULT_CONFIG, guardar_configuracion
    from model.markdown_blocks import bloques_markdown
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto
    from view.cuadro_rapido import CuadroRapido
    from view.tabs import chat_tab

    api = args.backend == "api"
    config = dict(DEFAULT_CONFIG, ruta_archivos=str(work), modo_api_codigo=api,
                  modo_api_chat=False, escucha_continua_activa=False)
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
            chat.caja_rapida_externa = cuadro
            cuadro.modo.set("Código")
            cuadro.submodo.set("Simple" if args.stage == "simple" else "Constructor")
            cuadro._actualizar_modo()
            if args.stage == "extend":
                sid = cache_proyecto.sesion_activa_id()
                if not sid:
                    raise RuntimeError("La fase extend requiere la sesión de create.")
                cache_proyecto.retomar_sesion(sid)
            if args.stage == "edit":
                cuadro.agregar_adjuntos([work / "math_tools.py"])

            def autorizar(nombre, params):
                # Los tests tienen permiso para comandos del proyecto de prueba.
                # Se usa la misma tarjeta y su callback para autorizar.
                comando = str(params.get("comando") or "").lower()
                return nombre in ("ejecutar", "probar") and not any(
                    texto in comando for texto in ("pip install", "git ", "netsh", "del ", "remove-item"))

            confirmar = chat._confirmar_permiso_tool
            def responder_permiso(nombre, params, ev, holder):
                confirmar(nombre, params, ev, holder)
                ventana = chat._dialogos_tools[-1]
                botones = [boton for fila in ventana.winfo_children() for boton in fila.winfo_children()
                           if isinstance(boton, ctk.CTkButton)]
                botones[0 if autorizar(nombre, params) else 1].invoke()
            chat._confirmar_permiso_tool = responder_permiso

            prompt = {"edit": EDIT, "create": CREATE, "extend": EXTEND,
                      "simple": "Escribe una función Fibonacci iterativa en Python. Da el código completo en Markdown."}[args.stage]
            def revisar():
                report["ram_min_mib"] = min(report["ram_min_mib"], round(psutil.virtual_memory().available / 2**20))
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
            report["chat_visible"] = bool(chat.winfo_ismapped())
            report["diffs"] = [ev.get("archivo") for ev in cuadro.traza if ev.get("tipo") == "diff"]
            report["session"] = cache_proyecto.sesion_activa_id()
            report["errors"] = errors
            cuadro.cerrar()
            chat._cancelar_actual()
    finally:
        root.destroy()

    if report["finished"] and not errors:
        if args.stage == "edit":
            check = subprocess.run([sys.executable, "-c",
                "from math_tools import total; assert total([2,3]) == 5; assert total([2,3], factor=3) == 15"],
                cwd=work, capture_output=True, text=True, timeout=10)
            report["validation"] = {"ok": check.returncode == 0 and bool(report["diffs"]),
                                    "exit": check.returncode, "error": check.stderr}
        elif args.stage == "simple":
            bloques = [b for b in bloques_markdown(report["response"]) if b.lenguaje is not None]
            report["validation"] = {"ok": any(b.completo and "def " in b.texto for b in bloques)}
        else:
            with usar(RunContext.crear(report["session"], work, config)):
                report["validation"] = validate_app(work, args.stage == "extend")
    report["seconds"] = round(time.monotonic() - started, 2)
    path = work / f"report-panel-{args.stage}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "response"}, ensure_ascii=False))
    return 0 if report.get("validation", {}).get("ok") else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
