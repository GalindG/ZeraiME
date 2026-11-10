"""Automatización REAL de UI web con Playwright.

Abre la página en un navegador de verdad, hace clic/rellena/teclea, comprueba
asserts, captura errores de consola y de red, y guarda screenshots. Sirve para
verificar que los botones responden, no solo que la página "se ve".
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from services.tools.ejecutar import _matar_arbol
from services.run_context import comunicar, comprobar, OperacionCancelada
from utils import workspace

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class _Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        try:
            self.send_header("Cache-Control", "no-store")
        except Exception:
            pass
        super().end_headers()


def _servir(base: str):
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: _Handler(
        *a, directory=base, **k))
    servidor.daemon_threads = True
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    return servidor, servidor.server_address[1]


def _runner() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "_playwright_runner.py")


def _ejecutar_runner(cfg: dict, base: str, timeout: int) -> dict:
    comprobar()
    ruta_cfg = ""
    proc = None
    try:
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False)
            ruta_cfg = f.name
        proc = subprocess.Popen(
            [sys.executable, _runner(), ruta_cfg],
            cwd=base, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW)
        salida, errores = comunicar(proc, timeout, _matar_arbol)
    except (subprocess.TimeoutExpired, OperacionCancelada):
        _matar_arbol(proc)
        return {"ok": False, "error": "Playwright excedió el tiempo límite"}
    except Exception as e:
        return {"ok": False, "error": f"no pude iniciar Playwright: {e}"}
    finally:
        if ruta_cfg:
            try:
                os.remove(ruta_cfg)
            except OSError:
                pass
    texto = (salida or b"").decode("utf-8", "replace")
    err = (errores or b"").decode("utf-8", "replace")
    marca = "__ZERAI_RESULT__"
    if marca not in texto:
        return {"ok": False,
                "error": ("Playwright no devolvió resultado. "
                          + (err[-800:] or texto[-800:]))}
    crudo = texto.split(marca, 1)[1].strip()
    try:
        return json.loads(crudo.splitlines()[0])
    except Exception:
        try:
            return json.loads(crudo)
        except Exception as e:
            return {"ok": False, "error": f"resultado inválido: {e}"}


def _analizar(capturas: list[str], pregunta: str, limite: int = 3) -> list[dict]:
    salida = []
    try:
        from services.image_vision import analizar_con_pregunta
    except Exception:
        return salida
    for ruta in capturas[:limite]:
        try:
            texto = analizar_con_pregunta(
                ruta, pregunta or "Describe la pantalla y cualquier error visible.")
            salida.append({"captura": ruta, "analisis": str(texto or "")[:1200]})
        except Exception as e:
            salida.append({"captura": ruta, "error": str(e)[:200]})
    return salida


def ejecutar_ui(archivo: str = "", url: str = "", acciones=None,
                pregunta: str = "", analizar: bool = False,
                navegador: str = "chromium", headless: bool = True,
                timeout: int = 120, capturas: bool = True) -> dict:
    comprobar()
    from services.local_model import preparar_herramienta_pesada
    preparar_herramienta_pesada()
    base = workspace.ruta_base()
    servidor = None
    try:
        if archivo:
            ruta_html, _base = workspace.resolver_seguro(archivo)
            if not ruta_html or not os.path.isfile(ruta_html):
                return {"ok": False,
                        "error": f"no encontré el HTML '{archivo}' en el workspace"}
            servidor, puerto = _servir(base)
            rel = os.path.relpath(ruta_html, base).replace("\\", "/")
            url = (f"http://127.0.0.1:{puerto}/"
                   + urllib.parse.quote(rel))
        elif not url:
            candidato = os.path.join(base, "index.html")
            if not os.path.isfile(candidato):
                return {"ok": False,
                        "error": "indica 'archivo' o 'url' (no hay index.html)"}
            servidor, puerto = _servir(base)
            url = f"http://127.0.0.1:{puerto}/index.html"

        if not str(url).lower().startswith(("http://", "https://")):
            return {"ok": False,
                    "error": "la URL debe ser http(s) o un archivo del workspace"}

        carpeta = os.path.join(base, "cache", "capturas")
        os.makedirs(carpeta, exist_ok=True)
        cfg = {
            "url": url,
            "acciones": acciones if acciones is not None else [{"auto": True}],
            "navegador": (navegador or "chromium").lower(),
            "headless": bool(headless),
            "capturas": bool(capturas),
            "screenshot_dir": carpeta,
            "timeout_ms": 20000,
        }
        resultado = _ejecutar_runner(cfg, base, max(10, min(int(timeout), 300)))
        if pregunta or analizar:
            resultado["vision"] = _analizar(
                resultado.get("capturas") or [], pregunta)
        return resultado
    finally:
        if servidor is not None:
            try:
                servidor.shutdown()
                servidor.server_close()
            except Exception:
                pass


def _rel(ruta: str) -> str:
    try:
        return os.path.relpath(ruta, workspace.ruta_base()).replace("\\", "/")
    except Exception:
        return str(ruta)


def _h_ui_web(p: dict) -> str:
    archivo = str(p.get("archivo") or p.get("html") or p.get("pagina")
                  or "").strip()
    url = str(p.get("url") or "").strip()
    from services.tools.protocolo import parsear_acciones
    acciones, error_acciones = parsear_acciones(p.get("acciones"))
    if error_acciones:
        return ("ERROR: " + error_acciones + ". Ejemplo: "
                "[{\"click\": \"#boton\"}, {\"fill\": {\"selector\": "
                "\"#campo\", \"valor\": \"hola\"}}, "
                "{\"assert_text\": {\"selector\": \"#salida\", "
                "\"texto\": \"hola\"}}]")
    if isinstance(acciones, dict):
        acciones = [acciones]
    if acciones is not None and not acciones:
        acciones = [{"auto": True}]

    navegador = str(p.get("navegador") or "chromium").lower()
    if navegador not in ("chromium", "firefox", "webkit"):
        navegador = "chromium"
    headless = str(p.get("headless", "true")).strip().lower() not in (
        "0", "false", "no", "off")
    capturas = str(p.get("capturas", "true")).strip().lower() not in (
        "0", "false", "no", "off")
    analizar = str(p.get("analizar", "false")).strip().lower() in (
        "1", "true", "si", "sí", "yes", "on")
    pregunta = str(p.get("pregunta") or p.get("consulta") or "").strip()
    timeout = p.get("timeout")
    try:
        timeout = int(timeout) if timeout not in (None, "") else 120
    except (TypeError, ValueError):
        timeout = 120

    datos = ejecutar_ui(archivo, url, acciones, pregunta, analizar,
                        navegador, headless, timeout, capturas)
    if not datos.get("ok") and datos.get("error"):
        return f"ERROR de UI web: {datos['error']}"
    pasos = datos.get("pasos") or []
    fallos = [p for p in pasos if not p.get("ok")]
    lineas = [
        ("OK" if datos.get("ok") else "FALLÓ")
        + " UI web · " + str(datos.get("titulo") or "(sin título)")
        + f" · {len(pasos)} paso(s)",
        f"URL: {datos.get('url')}",
    ]
    for paso in pasos:
        estado = "OK" if paso.get("ok") else "ERROR"
        detalle = (paso.get("selector") or paso.get("detalle")
                   or paso.get("texto") or paso.get("url") or "")
        error = (": " + paso["error"]) if paso.get("error") else ""
        lineas.append(f"- {estado} {paso.get('accion', '?')} {detalle}{error}")
    consola = [c for c in (datos.get("consola") or [])
               if c.get("tipo") in ("error", "warning")]
    if consola:
        lineas.append("Consola:")
        for c in consola[:6]:
            lineas.append(f"  [{c.get('tipo')}] {str(c.get('texto'))[:240]}")
    if datos.get("page_errors"):
        lineas.append("Errores de página:")
        for e in datos["page_errors"][:5]:
            lineas.append("  - " + str(e)[:240])
    reqs = [r for r in (datos.get("requests_fallidos") or [])
            if "favicon" not in str(r.get("url", "")).lower()]
    if reqs:
        lineas.append("Requests fallidos:")
        for r in reqs[:5]:
            lineas.append(f"  - {r.get('metodo')} {r.get('url')} "
                          f"({r.get('error')})")
    if datos.get("capturas"):
        lineas.append("Capturas: " + ", ".join(
            _rel(c) for c in datos["capturas"][-6:]))
    for v in (datos.get("vision") or [])[:2]:
        if v.get("analisis"):
            lineas.append(f"Visión ({_rel(v.get('captura', ''))}): "
                          f"{v['analisis'][:500]}")
    if fallos:
        lineas.append(f"Pasos fallidos: {len(fallos)} de {len(pasos)}")
    return "\n".join(lineas)
