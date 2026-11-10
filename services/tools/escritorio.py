"""Control de apps de escritorio para probarlas de verdad.

Usa ``pygetwindow`` + ``pyautogui`` para abrir/enfocar/click/teclado y
``pywinauto`` solo cuando el agente pide controles accesibles. Solo actúa
sobre ventanas que abrió el agente y cierra todo al terminar (rápido, sin
bloquearse esperando a una ventana que no responde).
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import time
import uuid

from utils import workspace
from services.run_context import actual, comprobar, cancelado

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SESIONES: dict[str, dict] = {}
_RETARDO = 0.08
_ESPERA_MAX = 15.0


class _ErrorGUI(Exception):
    pass


def _pyautogui():
    try:
        import pyautogui
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.03
        return pyautogui
    except Exception as e:
        raise _ErrorGUI(f"pyautogui no disponible: {e}")


def _pywinauto():
    try:
        from pywinauto import Application
        return Application
    except Exception:
        return None


def _pygetwindow():
    try:
        import pygetwindow
        return pygetwindow
    except Exception:
        return None


def _resolver_cwd(cwd: str | None) -> str:
    ruta, _base = workspace.resolver_seguro(cwd or ".")
    if not ruta or not os.path.isdir(ruta):
        raise _ErrorGUI("el 'cwd' no existe dentro del workspace")
    return ruta


def _titulo_coincide(titulo: str, esperado: str) -> bool:
    return str(esperado or "").lower() in str(titulo or "").lower()


def _hwnd(win):
    for attr in ("_hWnd", "handle", "hWnd"):
        valor = getattr(win, attr, None)
        if valor:
            try:
                return int(valor)
            except (TypeError, ValueError):
                pass
    return 0


def _cerrar_ventana(win) -> None:
    h = _hwnd(win)
    if not h:
        return
    try:
        ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
    except Exception:
        pass


def _ventana_por_titulo(titulo: str, timeout: float = 8.0):
    gw = _pygetwindow()
    if not gw:
        return None
    limite = time.monotonic() + max(0.8, min(float(timeout or 8), _ESPERA_MAX))
    while time.monotonic() < limite:
        comprobar()
        candidatas = []
        try:
            candidatas = gw.getWindowsWithTitle(titulo)
        except Exception:
            candidatas = []
        if not candidatas:
            try:
                candidatas = [v for v in gw.getAllWindows()
                              if _titulo_coincide(getattr(v, "title", ""),
                                                  titulo)
                              and getattr(v, "visible", True)]
            except Exception:
                candidatas = []
        for ventana in candidatas:
            if _titulo_coincide(getattr(ventana, "title", ""), titulo):
                return ventana
        time.sleep(0.15)
    return None


def _ventana_sesion(sesion: dict):
    win = sesion.get("ventana_gw")
    if win is not None:
        try:
            if getattr(win, "visible", True) and getattr(win, "title", ""):
                return win
        except Exception:
            pass
    titulo = sesion.get("titulo") or ""
    if titulo:
        win = _ventana_por_titulo(titulo, 2.0)
        if win is not None:
            sesion["ventana_gw"] = win
            return win
    return None


def _activar(ventana) -> None:
    if ventana is None:
        raise _ErrorGUI("no encontré la ventana de la app")
    h = _hwnd(ventana)
    if h:
        try:
            ctypes.windll.user32.ShowWindow(h, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(h)
        except Exception:
            pass
    time.sleep(_RETARDO)


def _app_sesion(sesion: dict):
    """Conexión perezosa a pywinauto (solo si se piden controles)."""
    if sesion.get("app") is not None:
        return sesion["app"]
    Application = _pywinauto()
    if Application is None:
        return None
    titulo = sesion.get("titulo") or ""
    try:
        if titulo:
            app = Application(backend="uia").connect(
                title_re=f".*{titulo}.*", timeout=3)
            sesion["app"] = app
            return app
    except Exception:
        pass
    return None


def _control(win, accion: dict):
    if win is None:
        return None
    try:
        kwargs = {}
        if accion.get("auto_id"):
            kwargs["auto_id"] = accion["auto_id"]
        if accion.get("control_type"):
            kwargs["control_type"] = accion["control_type"]
        if accion.get("titulo"):
            kwargs["title_re"] = accion["titulo"]
        if not kwargs:
            return None
        return win.child_window(**kwargs)
    except Exception:
        return None


def _rect(win):
    try:
        rect = win.rectangle()
        return rect.left, rect.top, rect.width(), rect.height()
    except Exception:
        return (int(getattr(win, "left", 0) or 0),
                int(getattr(win, "top", 0) or 0),
                int(getattr(win, "width", 0) or 0),
                int(getattr(win, "height", 0) or 0))


def _datos_ventana(win) -> dict:
    if win is None:
        return {}
    datos = {}
    try:
        datos["titulo"] = win.window_text()
    except Exception:
        datos["titulo"] = getattr(win, "title", "")
    left, top, ancho, alto = _rect(win)
    if ancho or alto:
        datos["rect"] = {"left": left, "top": top,
                         "right": left + ancho, "bottom": top + alto}
        datos["ancho"] = ancho
        datos["alto"] = alto
    return datos


def _capturar(nombre: str) -> str:
    from services.tools import verificador_visual as visual
    ruta = visual.capturar_pantalla_real(nombre)
    if not ruta:
        raise _ErrorGUI(visual._ULTIMO_ERROR_CAPTURA or 'No se obtuvo una captura válida')
    return ruta


def _cerrar_sesion(sesion: dict, espera: float = 1.0) -> None:
    if not sesion:
        return
    _cerrar_ventana(sesion.get("ventana_gw"))
    proc = sesion.get("proc")
    if proc is not None:
        try:
            proc.wait(timeout=max(0.2, espera))
        except Exception:
            pass
        if proc.poll() is None:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=5, creationflags=_CREATE_NO_WINDOW)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
    _SESIONES.pop(sesion.get("id"), None)


def _abrir(accion: dict) -> dict:
    comando = str(accion.get("comando") or accion.get("exe") or "").strip()
    if not comando:
        raise _ErrorGUI("falta 'comando' para abrir la app")
    cwd = _resolver_cwd(accion.get("cwd"))
    titulo = str(accion.get("titulo") or "").strip()
    if not titulo:
        raise _ErrorGUI("indica 'titulo' (parte del título de la ventana)")
    esperar = float(accion.get("esperar") or 8)
    try:
        proc = subprocess.Popen(
            comando, cwd=cwd, shell=(os.name == "nt"),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=_CREATE_NO_WINDOW)
    except Exception as e:
        raise _ErrorGUI(f"no pude abrir la app: {e}")

    ventana = _ventana_por_titulo(titulo, esperar)
    if ventana is None:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5,
                           creationflags=_CREATE_NO_WINDOW)
        except Exception:
            pass
        raise _ErrorGUI(
            f"la app arrancó pero no apareció una ventana con '{titulo}' "
            f"en {esperar:.0f}s")

    sid = uuid.uuid4().hex[:8]
    _SESIONES[sid] = {
        "id": sid, "proc": proc, "pid": proc.pid, "comando": comando,
        "titulo": titulo, "ventana_gw": ventana, "app": None,
        "inicio": time.time(), "run_id": actual().run_id if actual() else None,
    }
    return {"sesion": sid, "pid": proc.pid, "titulo": titulo,
            "ventana": _datos_ventana(ventana)}


def _resolver_sesion(accion: dict) -> dict:
    disponibles = {key: value for key, value in _SESIONES.items()
                   if not actual() or value.get('run_id') == actual().run_id}
    sid = str(accion.get("sesion") or accion.get("id") or "").strip()
    if sid:
        if sid not in disponibles:
            raise _ErrorGUI('La sesión de escritorio no pertenece a esta ejecución')
        return disponibles[sid]
    titulo = str(accion.get("titulo") or "").strip()
    if titulo:
        for sesion in disponibles.values():
            if _titulo_coincide(sesion.get("titulo"), titulo):
                return sesion
    if len(disponibles) == 1:
        return next(iter(disponibles.values()))
    raise _ErrorGUI("indica 'sesion' o 'titulo' de la app abierta")


def _ejecutar_accion(accion: dict) -> dict:
    if not isinstance(accion, dict):
        raise _ErrorGUI("acción inválida")
    if accion.get("abrir") is not None:
        datos_abrir = accion["abrir"]
        if isinstance(datos_abrir, dict):
            return {"accion": "abrir", **_abrir(datos_abrir)}
        return {"accion": "abrir", **_abrir({"comando": str(datos_abrir)})}
    if accion.get("comando"):
        return {"accion": "abrir", **_abrir(accion)}
    sesion = _resolver_sesion(accion)
    win = _ventana_sesion(sesion)
    pyautogui = _pyautogui()

    if "focus" in accion:
        _activar(win)
        return {"accion": "focus", "titulo": sesion.get("titulo")}
    if "wait" in accion:
        time.sleep(min(float(accion["wait"]), 10.0))
        return {"accion": "wait", "ms": accion["wait"]}
    if "screenshot" in accion:
        _activar(win)
        ruta = _capturar(accion.get("screenshot") or "estado")
        return {"accion": "screenshot", "captura": ruta}
    if "assert_title" in accion:
        esperado = str(accion["assert_title"])
        real = ""
        try:
            real = win.window_text()
        except Exception:
            real = getattr(win, "title", "")
        if esperado.lower() not in str(real).lower():
            raise AssertionError(f"título {real!r} no contiene {esperado!r}")
        return {"accion": "assert_title", "titulo": real}
    if "assert_text" in accion:
        datos = accion["assert_text"] or {}
        esperado = str(datos.get("texto", datos.get("text", ""))
                       if isinstance(datos, dict) else datos)
        real = ""
        app = _app_sesion(sesion)
        if app is not None:
            try:
                win_pw = app.window(title_re=f".*{sesion.get('titulo')}.*")
                control = _control(win_pw, datos if isinstance(datos, dict) else {})
                real = (control.window_text() if control is not None
                        else win_pw.window_text())
            except Exception:
                real = ""
        if not real:
            try:
                real = win.window_text()
            except Exception:
                real = getattr(win, "title", "")
        if esperado.lower() not in str(real).lower():
            raise AssertionError(f"texto {real!r} no contiene {esperado!r}")
        return {"accion": "assert_text", "texto": esperado}
    if "listar_controles" in accion:
        app = _app_sesion(sesion)
        if app is None:
            return {"accion": "listar_controles", "controles": [],
                    "nota": "pywinauto no disponible para esta ventana"}
        controles = []
        try:
            win_pw = app.window(title_re=f".*{sesion.get('titulo')}.*")
            for c in win_pw.descendants()[:60]:
                try:
                    controles.append({
                        "tipo": c.element_info.control_type,
                        "texto": c.window_text()[:80],
                        "auto_id": c.element_info.automation_id,
                    })
                except Exception:
                    continue
        except Exception as e:
            return {"accion": "listar_controles", "controles": [],
                    "nota": f"no pude listar: {e}"}
        return {"accion": "listar_controles", "controles": controles}
    if "click" in accion:
        datos = accion["click"]
        _activar(win)
        if isinstance(datos, dict) and (datos.get("x") is not None
                                        or datos.get("y") is not None):
            base_x, base_y, _ancho, _alto = _rect(win)
            x = int(base_x + int(datos.get("x", 0)))
            y = int(base_y + int(datos.get("y", 0)))
            pyautogui.click(x, y)
            return {"accion": "click", "x": x, "y": y}
        app = _app_sesion(sesion)
        if app is not None:
            try:
                win_pw = app.window(title_re=f".*{sesion.get('titulo')}.*")
                control = _control(win_pw, datos if isinstance(datos, dict) else {})
                if control is not None:
                    control.click_input()
                    return {"accion": "click", "control": datos}
            except Exception:
                pass
        raise _ErrorGUI("indica coordenadas x/y (rápido) o un control")
    if "type" in accion:
        datos = accion["type"]
        texto = (datos.get("texto", datos.get("text", ""))
                 if isinstance(datos, dict) else datos)
        _activar(win)
        pyautogui.write(str(texto), interval=0.01)
        return {"accion": "type", "texto": str(texto)[:80]}
    if "press" in accion:
        datos = accion["press"]
        tecla = (datos.get("tecla", datos.get("key"))
                 if isinstance(datos, dict) else datos)
        _activar(win)
        pyautogui.press(str(tecla))
        return {"accion": "press", "tecla": str(tecla)}
    if "scroll" in accion:
        datos = accion["scroll"]
        cantidad = int(datos if not isinstance(datos, dict)
                       else datos.get("y", 600))
        _activar(win)
        pyautogui.scroll(cantidad)
        return {"accion": "scroll", "y": cantidad}
    if "close" in accion:
        _cerrar_sesion(sesion)
        return {"accion": "close"}
    raise _ErrorGUI("acción no reconocida (focus, click, type, press, "
                    "screenshot, assert_title, assert_text, close)")


def _h_ui_escritorio(p: dict) -> str:
    acciones = p.get("acciones")
    if isinstance(acciones, str) and acciones.strip():
        try:
            acciones = json.loads(acciones)
        except ValueError:
            return ("ERROR: 'acciones' debe ser una lista JSON, ej: "
                    "[{\"abrir\": {\"comando\": \"python app.py\", "
                    "\"titulo\": \"Mi App\"}}, {\"click\": {\"x\": 100, "
                    "\"y\": 80}}, {\"screenshot\": \"antes\"}]")
    if isinstance(acciones, dict):
        acciones = [acciones]
    if not acciones:
        return ("ERROR: indica 'acciones'. Para abrir una app: "
                "[{\"abrir\": {\"comando\": \"python app.py\", "
                "\"titulo\": \"Mi App\"}}]")
    if not isinstance(acciones, list):
        return "ERROR: 'acciones' debe ser una lista JSON."

    mantener = str(p.get("mantener_abierta", "false")).strip().lower() in (
        "1", "true", "si", "sí", "yes", "on")
    resultados = []
    try:
        for i, accion in enumerate(acciones, 1):
            try:
                comprobar()
                datos = _ejecutar_accion(accion)
                datos["ok"] = True
                resultados.append(datos)
            except (AssertionError, _ErrorGUI) as e:
                resultados.append({"accion": f"paso {i}", "ok": False,
                                   "error": str(e)[:400]})
                break
            except Exception as e:
                resultados.append({"accion": f"paso {i}", "ok": False,
                                   "error": f"{type(e).__name__}: {e}"[:400]})
                break
            time.sleep(_RETARDO)
    finally:
        if not mantener:
            cerrar_todos()

    fallos = [r for r in resultados if not r.get("ok")]
    lineas = [("OK" if not fallos else "FALLÓ") + " UI escritorio · "
              + f"{len(resultados)} paso(s)"]
    for r in resultados:
        estado = "OK" if r.get("ok") else "ERROR"
        extra = (r.get("titulo") or r.get("texto") or r.get("tecla")
                 or r.get("captura") or r.get("sesion") or "")
        error = (": " + r["error"]) if r.get("error") else ""
        lineas.append(f"- {estado} {r.get('accion')} {extra}{error}")
        if r.get("captura"):
            try:
                lineas.append("  captura: " + os.path.relpath(
                    r["captura"], workspace.ruta_base()).replace("\\", "/"))
            except Exception:
                pass
    return "\n".join(lineas)


def cerrar_todos() -> None:
    for sesion in list(_SESIONES.values()):
        if actual() and sesion.get("run_id") != actual().run_id:
            continue
        try:
            _cerrar_sesion(sesion, espera=0.8)
        except Exception:
            pass
