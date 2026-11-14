"""Detección y ejecución de servidores LSP para diagnósticos."""
from __future__ import annotations

import shutil
from pathlib import Path

from services.lsp.client import LSPClient, LSPError

SERVIDORES = {
    ".py": [("pyright-langserver", ["--stdio"], "python"), ("pylsp", [], "python")],
    ".pyw": [("pyright-langserver", ["--stdio"], "python")],
    ".ts": [("typescript-language-server", ["--stdio"], "typescript")],
    ".tsx": [("typescript-language-server", ["--stdio"], "typescript")],
    ".js": [("typescript-language-server", ["--stdio"], "javascript")],
    ".jsx": [("typescript-language-server", ["--stdio"], "javascript")],
    ".go": [("gopls", ["serve"], "go")],
    ".rs": [("rust-analyzer", [], "rust")],
}

SEVERIDAD = {1: "ERROR", 2: "WARNING", 3: "INFO", 4: "HINT"}


def _config():
    try:
        from model.config_manager import cargar_configuracion
        return dict(cargar_configuracion().get("lsp") or {})
    except Exception:
        return {}


def _servidor(extension, cfg):
    personalizados = cfg.get("servers") or {}
    for clave, datos in personalizados.items():
        if not isinstance(datos, dict):
            continue
        extensiones = datos.get("extensiones") or []
        if extension in extensiones or clave == extension:
            return (datos.get("command"), list(datos.get("args") or []),
                    datos.get("language") or clave.lstrip("."))
    for comando, args, lenguaje in SERVIDORES.get(extension, []):
        if shutil.which(comando):
            return comando, args, lenguaje
    try:
        from services.lsp import installer
        for candidato in installer.local_candidates(extension):
            if Path(candidato).is_file():
                return str(candidato), [], "python" if extension in (
                    ".py", ".pyw") else "typescript"
    except Exception:
        pass
    return None


def _uri(ruta):
    return Path(ruta).resolve().as_uri()


def diagnosticar(ruta, permiso_cb=None):
    cfg = _config()
    if cfg.get("enabled") is False:
        return {"ok": False, "error": "LSP desactivado en configuración."}
    ruta = Path(ruta)
    if not ruta.is_file():
        return {"ok": False, "error": f"No existe el archivo: {ruta}"}
    servidor = _servidor(ruta.suffix.lower(), cfg)
    if not servidor and cfg.get("auto_install", True):
        try:
            from services.lsp import installer
            lenguaje = ("python" if ruta.suffix.lower() in (".py", ".pyw")
                        else "typescript" if ruta.suffix.lower() in
                        (".ts", ".tsx", ".js", ".jsx") else "")
            if lenguaje:
                def confirmar(detalles):
                    return bool(permiso_cb("instalar_lsp", detalles)) if permiso_cb else True
                instalado = installer.instalar(lenguaje, confirmar)
                if instalado.get("ok"):
                    servidor = _servidor(ruta.suffix.lower(), cfg)
        except Exception:
            servidor = servidor
    if not servidor:
        return {"ok": False,
                "error": ("No hay servidor LSP instalado para "
                          f"{ruta.suffix or 'ese archivo'}. Usa verificar/probar.")}
    comando, args, lenguaje = servidor
    raiz = ruta.parent
    try:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"ok": False, "error": f"No pude leer {ruta}: {exc}"}
    cliente = LSPClient(comando, args, cwd=str(raiz), timeout=cfg.get("timeout", 20))
    try:
        cliente.start()
        cliente.initialize(raiz.as_uri())
        uri = _uri(ruta)
        cliente.did_open(uri, texto, lenguaje)
        diagnosticos = cliente.esperar_diagnosticos(uri)
        return {"ok": True, "server": comando,
                "diagnostics": diagnosticos,
                "texto": formatear(diagnosticos, ruta)}
    except LSPError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        cliente.close()


def _abrir(ruta):
    cfg = _config()
    ruta = Path(ruta)
    if not ruta.is_file():
        raise LSPError(f"No existe el archivo: {ruta}")
    servidor = _servidor(ruta.suffix.lower(), cfg)
    if not servidor:
        raise LSPError(f"No hay LSP instalado para {ruta.suffix}")
    comando, args, lenguaje = servidor
    cliente = LSPClient(comando, args, cwd=str(ruta.parent),
                        timeout=cfg.get("timeout", 20))
    cliente.start()
    cliente.initialize(ruta.parent.as_uri())
    cliente.did_open(_uri(ruta),
                     ruta.read_text(encoding="utf-8", errors="replace"),
                     lenguaje)
    return cliente, ruta


def definicion(ruta, linea, columna):
    try:
        cliente, ruta = _abrir(ruta)
        try:
            resultado = cliente.request("textDocument/definition", {
                "textDocument": {"uri": _uri(ruta)},
                "position": {"line": max(0, int(linea) - 1),
                             "character": max(0, int(columna) - 1)},
            })
        finally:
            cliente.close()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def referencias(ruta, linea, columna):
    try:
        cliente, ruta = _abrir(ruta)
        try:
            resultado = cliente.request("textDocument/references", {
                "textDocument": {"uri": _uri(ruta)},
                "position": {"line": max(0, int(linea) - 1),
                             "character": max(0, int(columna) - 1)},
                "context": {"includeDeclaration": True},
            })
        finally:
            cliente.close()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def hover(ruta, linea, columna):
    try:
        cliente, ruta = _abrir(ruta)
        try:
            resultado = cliente.request("textDocument/hover", {
                "textDocument": {"uri": _uri(ruta)},
                "position": {"line": max(0, int(linea) - 1),
                             "character": max(0, int(columna) - 1)},
            })
        finally:
            cliente.close()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def code_actions(ruta, linea, columna):
    try:
        cliente, ruta = _abrir(ruta)
        try:
            resultado = cliente.request("textDocument/codeAction", {
                "textDocument": {"uri": _uri(ruta)},
                "range": {"start": {"line": max(0, int(linea) - 1),
                                    "character": max(0, int(columna) - 1)},
                          "end": {"line": max(0, int(linea) - 1),
                                  "character": max(0, int(columna) - 1)}},
                "context": {"diagnostics": []},
            })
        finally:
            cliente.close()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def formatear_ediciones(ruta):
    try:
        cliente, ruta = _abrir(ruta)
        try:
            resultado = cliente.request("textDocument/formatting", {
                "textDocument": {"uri": _uri(ruta)},
                "options": {"tabSize": 4, "insertSpaces": True},
            })
        finally:
            cliente.close()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def formatear(diagnosticos, ruta=""):
    if not diagnosticos:
        return f"LSP sin diagnósticos para {Path(ruta).name if ruta else 'el archivo'}."
    lineas = [f"LSP: {len(diagnosticos)} diagnóstico(s)"]
    for item in diagnosticos:
        rango = item.get("range") or {}
        inicio = rango.get("start") or {}
        linea = int(inicio.get("line", 0)) + 1
        columna = int(inicio.get("character", 0)) + 1
        nivel = SEVERIDAD.get(item.get("severity"), "INFO")
        mensaje = str(item.get("message") or "").replace("\n", " ")
        lineas.append(f"- {nivel} {linea}:{columna}: {mensaje[:500]}")
    return "\n".join(lineas)
