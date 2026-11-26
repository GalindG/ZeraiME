"""Control de apps de escritorio para probarlas de verdad.

Usa ``pygetwindow`` + ``pyautogui`` para abrir/enfocar/click/teclado y
``pywinauto`` solo cuando el agente pide controles accesibles. Solo actúa
sobre ventanas que abrió el agente y cierra todo al terminar (rápido, sin
bloquearse esperando a una ventana que no responde).
"""

from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import tempfile
import time
import uuid

from utils import workspace
from services.confirmaciones import autorizar
from services.run_context import actual, comprobar, OperacionCancelada
from services.tools.result import ResultadoHerramienta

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
    cwd = str(cwd or ".")
    if os.path.isabs(cwd):
        ruta, base = cwd, workspace.ruta_base()
    else:
        ruta, base = workspace.resolver_seguro(cwd)
    if not ruta or not os.path.isdir(ruta):
        raise _ErrorGUI("el 'cwd' no existe dentro del workspace")
    raiz = os.path.normcase(os.path.realpath(base))
    real = os.path.realpath(ruta)
    if not workspace._esta_dentro(raiz, real):
        raise _ErrorGUI("el 'cwd' apunta fuera del workspace")
    return real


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
        ctypes.windll.user32.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)  # WM_CLOSE
    except Exception:
        pass


def _pid_ventana(win):
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(
        wintypes.HWND(_hwnd(win)), ctypes.byref(pid))
    return pid.value


def _procesos(sesion):
    import psutil

    raiz = sesion["proc"]
    procesos = sesion["procesos"]
    if raiz.poll() is None:
        try:
            procesos.update({p.pid: p for p in psutil.Process(raiz.pid).children(recursive=True)})
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return {pid for pid, p in procesos.items() if p.is_running()} | (
        {raiz.pid} if raiz.poll() is None else set())


def _ventana_propia(sesion, titulo=""):
    gw = _pygetwindow()
    if gw is None:
        raise _ErrorGUI("pygetwindow no está disponible")
    pids = _procesos(sesion)
    candidatas = []
    for win in gw.getAllWindows():
        if (win.visible and not win.isMinimized and _pid_ventana(win) in pids
                and _titulo_coincide(win.title, titulo)):
            if _hwnd(win) == sesion.get("hwnd"):
                return win
            candidatas.append(win)
    return candidatas[0] if candidatas else None


def _ventana_sesion(sesion: dict):
    win = _ventana_propia(sesion)
    if win is None:
        raise _ErrorGUI(_detalle_proceso(sesion, "la ventana de la app se cerró"))
    return win


def _activar(ventana) -> None:
    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(_hwnd(ventana))
    user32.GetForegroundWindow.restype = wintypes.HWND
    if user32.GetForegroundWindow() != hwnd.value:
        user32.SetForegroundWindow(hwnd)
        _esperar(_RETARDO)
    if user32.GetForegroundWindow() != hwnd.value:
        raise _ErrorGUI("Windows no dio el foco a la ventana de la app")


def _ventana_accesible(win):
    Application = _pywinauto()
    try:
        if Application is not None:
            app = Application(backend="uia").connect(handle=_hwnd(win), timeout=3)
            return app.window(handle=_hwnd(win))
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


def _rect_cliente(win):
    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(_hwnd(win))
    origen, rect = wintypes.POINT(), wintypes.RECT()
    if not (user32.GetClientRect(hwnd, ctypes.byref(rect))
            and user32.ClientToScreen(hwnd, ctypes.byref(origen))):
        raise _ErrorGUI("no pude localizar el área de la captura dentro de la ventana")
    return origen.x, origen.y, rect.right, rect.bottom


@contextmanager
def _dpi(contexto):
    user32 = ctypes.windll.user32
    user32.SetThreadDpiAwarenessContext.restype = wintypes.HANDLE
    anterior = user32.SetThreadDpiAwarenessContext(wintypes.HANDLE(contexto))
    if not anterior:
        raise _ErrorGUI("Windows no permitió resolver la escala de la ventana")
    try:
        yield
    finally:
        user32.SetThreadDpiAwarenessContext(wintypes.HANDLE(anterior))


def _punto_ventana(win, relativo=None):
    user32 = ctypes.windll.user32
    hwnd = wintypes.HWND(_hwnd(win))
    user32.GetWindowDpiAwarenessContext.restype = wintypes.HANDLE
    # Pillow captura a la escala propia de la app. El ratón usa píxeles físicos.
    with _dpi(user32.GetWindowDpiAwarenessContext(hwnd)):
        left, top, ancho, alto = _rect_cliente(win)
    rel_x, rel_y = relativo if relativo is not None else (ancho // 2, alto // 2)
    if not (0 <= rel_x < ancho and 0 <= rel_y < alto):
        raise _ErrorGUI("las coordenadas están fuera de la ventana")
    punto = wintypes.POINT(left + rel_x, top + rel_y)
    if not user32.LogicalToPhysicalPointForPerMonitorDPI(hwnd, ctypes.byref(punto)):
        raise _ErrorGUI("no pude convertir las coordenadas de la captura")
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.restype = wintypes.HWND
    objetivo = user32.WindowFromPoint(punto)
    if user32.GetAncestor(wintypes.HWND(objetivo), 2) != hwnd.value:
        raise _ErrorGUI("otra ventana ocupa el punto indicado")
    return punto.x, punto.y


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


def _esperar(segundos):
    contexto = actual()
    if contexto:
        contexto.cancel_event.wait(segundos)
        comprobar()
    else:
        time.sleep(segundos)


def _capturar(nombre: str, win) -> str:
    from services.screen_capture import Ventana, capturar_en_subproceso
    from services.tools.verificador_visual import _carpeta_capturas

    etiqueta = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(nombre))[:50]
    ruta = os.path.join(_carpeta_capturas(), f"gui_{etiqueta}_{uuid.uuid4().hex}.png")
    capturar_en_subproceso(ruta, "ventana", Ventana(_hwnd(win), _pid_ventana(win), win.title))
    return ruta


def _cerrar_sesion(sesion: dict, espera: float = 1.0) -> None:
    if not sesion:
        return
    from services.tools.ejecutar import _matar_arbol

    proc = sesion["proc"]
    try:
        win = _ventana_propia(sesion)
        if win:
            _cerrar_ventana(win)
            try:
                proc.wait(timeout=espera)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            _matar_arbol(proc)
        for child in sesion["procesos"].values():
            try:
                if child.is_running():
                    child.kill()
            except Exception:
                pass
        _SESIONES.pop(sesion["id"], None)
        sesion["temporal"].cleanup()


def _detalle_proceso(sesion, motivo):
    from services.tools.ejecutar import _decodificar, _redactar

    codigo = sesion["proc"].poll()
    if codigo is not None:
        motivo += f" (código de salida {codigo})"
    with open(sesion["log"], "rb") as log:
        log.seek(max(0, os.fstat(log.fileno()).st_size - 5000))
        salida = _redactar(_decodificar(log.read())).strip()
    return motivo + (f"\n{salida}" if salida else "")


def _comprobar_respuesta(win):
    # WM_NULL prueba que el proceso atiende su cola de mensajes sin enviarle entrada.
    resultado = ctypes.c_size_t()
    if not ctypes.windll.user32.SendMessageTimeoutW(
            wintypes.HWND(_hwnd(win)), 0, 0, 0, 2, 1000, ctypes.byref(resultado)):
        raise _ErrorGUI("la ventana se abrió pero no responde")


def _datos_arranque(accion):
    from services.tools.ejecutar import (
        _detalles_autorizacion, comando_denegado, evaluar_riesgo,
        resolver_python)

    comando = str(accion.get("comando") or accion.get("exe") or "").strip()
    if not comando:
        raise _ErrorGUI("falta 'comando' para abrir la app")
    cwd = _resolver_cwd(accion.get("cwd"))
    comando = resolver_python(comando, cwd)
    if comando_denegado(comando, cwd):
        raise _ErrorGUI("comando bloqueado por la política del ejecutor")
    riesgo = evaluar_riesgo(comando, cwd)
    if riesgo.get("critico"):
        from services.confirmaciones import autorizar
        if not autorizar("ejecutar",
                         _detalles_autorizacion(comando, cwd, "cmd", riesgo),
                         obligatoria=True):
            raise _ErrorGUI("el usuario no autorizó ejecutar el comando")
    return {**accion, "comando": comando, "cwd": cwd}


def _abrir(accion: dict) -> dict:
    from services.tools.ejecutar import _argv, _entorno_base

    comando, cwd = accion["comando"], accion["cwd"]
    titulo = str(accion.get("titulo") or "").strip()
    esperar = max(0.8, min(float(accion.get("esperar") or 8), _ESPERA_MAX))
    temporal = tempfile.TemporaryDirectory(prefix="zerai-gui-", ignore_cleanup_errors=True)
    log = os.path.join(temporal.name, "app.log")
    try:
        with open(log, "wb") as salida:
            proc = subprocess.Popen(
                _argv(comando, "cmd"), cwd=cwd, env=_entorno_base(),
                stdin=subprocess.DEVNULL, stdout=salida,
                stderr=subprocess.STDOUT, creationflags=_CREATE_NO_WINDOW)
    except Exception:
        temporal.cleanup()
        raise
    sid = uuid.uuid4().hex[:8]
    sesion = _SESIONES[sid] = {
        "id": sid, "proc": proc, "procesos": {}, "log": log, "titulo": titulo,
        "temporal": temporal, "alias": accion.get("sesion"),
        "run_id": actual().run_id if actual() else None,
    }
    try:
        limite = time.monotonic() + esperar
        while time.monotonic() < limite:
            comprobar()
            ventana = _ventana_propia(sesion, titulo)
            if ventana:
                _comprobar_respuesta(ventana)
                sesion["hwnd"] = _hwnd(ventana)
                return {"sesion": sid, "pid": _pid_ventana(ventana),
                        "titulo": ventana.title, "ventana": _datos_ventana(ventana)}
            if not _procesos(sesion):
                raise _ErrorGUI(_detalle_proceso(sesion, "el proceso terminó antes de abrir una ventana"))
            _esperar(0.15)
        raise _ErrorGUI(_detalle_proceso(sesion, f"no apareció una ventana propia en {esperar:g} s"))
    except BaseException:
        try:
            _cerrar_sesion(sesion)
        finally:
            raise


def _resolver_sesion(accion: dict) -> dict:
    disponibles = {key: value for key, value in _SESIONES.items()
                   if value.get("run_id") == (actual().run_id if actual() else None)}
    sid = str(accion.get("sesion") or accion.get("id") or "").strip()
    if sid:
        sesion = disponibles.get(sid) or next((s for s in reversed(list(disponibles.values()))
                                               if s.get("alias") == sid), None)
        if sesion is None:
            raise _ErrorGUI("La sesión de escritorio no pertenece a esta ejecución")
        return sesion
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
    if "abrir" in accion:
        return {"accion": "abrir", **_abrir(accion["abrir"])}
    if accion.get("comando"):
        return {"accion": "abrir", **_abrir(accion)}
    sesion = _resolver_sesion(accion)
    if "close" in accion:
        _cerrar_sesion(sesion)
        return {"accion": "close"}
    if "wait" in accion:
        espera = accion["wait"]
        if isinstance(espera, dict):
            espera = (float(espera["ms"]) / 1000 if "ms" in espera else espera.get("segundos", 0))
        segundos = max(0, min(float(espera), 10.0))
        _esperar(segundos)
        return {"accion": "wait", "segundos": segundos}
    win = _ventana_sesion(sesion)
    if "focus" in accion:
        _activar(win)
        return {"accion": "focus", "titulo": win.title}
    if "screenshot" in accion:
        _comprobar_respuesta(win)
        detalle = _detalle_proceso(sesion, "la app falló durante la ejecución")
        if "Traceback (most recent call last):" in detalle:
            raise _ErrorGUI(detalle)
        ruta = _capturar(accion.get("screenshot") or "estado", win)
        return {"accion": "screenshot", "captura": ruta}
    if "assert_title" in accion:
        esperado = str(accion["assert_title"])
        real = ""
        try:
            real = win.window_text()
        except Exception:
            real = getattr(win, "title", "")
        if not esperado or esperado.lower() not in str(real).lower():
            raise AssertionError(f"título {real!r} no contiene {esperado!r}")
        return {"accion": "assert_title", "titulo": real}
    if "assert_text" in accion:
        datos = accion["assert_text"] or {}
        esperado = str(datos.get("texto", datos.get("text", ""))
                       if isinstance(datos, dict) else datos)
        real = ""
        win_pw = _ventana_accesible(win)
        if win_pw is not None:
            try:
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
        if not esperado or esperado.lower() not in str(real).lower():
            raise AssertionError(f"texto {real!r} no contiene {esperado!r}")
        return {"accion": "assert_text", "texto": esperado}
    if "listar_controles" in accion:
        win_pw = _ventana_accesible(win)
        if win_pw is None:
            return {"accion": "listar_controles", "controles": [],
                    "nota": "pywinauto no disponible para esta ventana"}
        controles = []
        try:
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
        if isinstance(datos, dict) and "x" in datos and "y" in datos:
            pyautogui = _pyautogui()
            with _dpi(-4):  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
                x, y = _punto_ventana(win, (int(datos["x"]), int(datos["y"])))
                pyautogui.click(x, y)
            return {"accion": "click", "x": x, "y": y}
        win_pw = _ventana_accesible(win)
        if win_pw is not None:
            try:
                control = _control(win_pw, datos if isinstance(datos, dict) else {})
                if control is not None:
                    control.invoke()
                    return {"accion": "click", "control": datos}
            except Exception:
                pass
        raise _ErrorGUI("indica coordenadas x/y (rápido) o un control")
    if "type" in accion:
        datos = accion["type"]
        texto = (datos.get("texto", datos.get("text", ""))
                 if isinstance(datos, dict) else datos)
        pyautogui = _pyautogui()
        if len(str(texto)) > 1000:
            raise _ErrorGUI("máximo 1000 caracteres por acción type")
        for caracter in str(texto):
            comprobar()
            _activar(win)
            pyautogui.write(caracter)
        return {"accion": "type", "texto": str(texto)[:80]}
    if "press" in accion:
        datos = accion["press"]
        tecla = (datos.get("tecla", datos.get("key"))
                 if isinstance(datos, dict) else datos)
        duracion = max(0, min(float(datos.get("segundos", 0)), 5)) if isinstance(datos, dict) else 0
        _activar(win)
        pyautogui = _pyautogui()
        tecla = str(tecla).lower()
        if tecla == "return":
            tecla = "enter"
        if tecla not in pyautogui.KEYBOARD_KEYS:
            raise _ErrorGUI(f"tecla desconocida: {tecla!r}")
        if duracion:
            pyautogui.keyDown(tecla)
            try:
                _esperar(duracion)
            finally:
                pyautogui.keyUp(tecla, _pause=False)
        else:
            pyautogui.press(tecla)
        return {"accion": "press", "tecla": tecla}
    if "scroll" in accion:
        datos = accion["scroll"]
        cantidad = int(datos if not isinstance(datos, dict)
                       else datos.get("y", 600))
        _activar(win)
        pyautogui = _pyautogui()
        with _dpi(-4):
            x, y = _punto_ventana(win)
            pyautogui.scroll(cantidad, x=x, y=y)
        return {"accion": "scroll", "y": cantidad}
    raise _ErrorGUI("acción no reconocida (focus, click, type, press, "
                    "screenshot, assert_title, assert_text, close)")


def ejecutar_ui(p: dict, *, verificacion=False) -> ResultadoHerramienta:
    acciones = p.get("acciones")
    if isinstance(acciones, str) and acciones.strip():
        try:
            acciones = json.loads(acciones)
        except ValueError:
            return ResultadoHerramienta(False, "ERROR: 'acciones' debe ser una lista JSON.", "invalido")
    if isinstance(acciones, dict):
        acciones = [acciones]
    if not acciones and p.get("comando"):
        acciones = [{"abrir": {**p, "esperar": _ESPERA_MAX}},
                    {"wait": 0.5}, {"screenshot": "inicio"}, {"close": True}]
    if not acciones:
        return ResultadoHerramienta(False, "ERROR: indica 'acciones' o 'comando'.", "invalido")
    if not isinstance(acciones, list):
        return ResultadoHerramienta(False, "ERROR: 'acciones' debe ser una lista JSON.", "invalido")
    if len(acciones) > 30:
        return ResultadoHerramienta(False, "ERROR: máximo 30 acciones por prueba de escritorio.", "invalido")

    mantener = str(p.get("mantener_abierta", "false")).strip().lower() in (
        "1", "true", "si", "sí", "yes", "on")
    preparadas = []
    resultados = []
    estado = "completo"
    pregunta = str(p.get("pregunta") or "").strip()
    perfil = None
    nota_visual = ""
    try:
        for accion in acciones:
            if not isinstance(accion, dict):
                raise _ErrorGUI("acción inválida")
            if "abrir" in accion or accion.get("comando"):
                abrir = accion.get("abrir", accion)
                if abrir is True:
                    abrir = {}
                elif not isinstance(abrir, dict):
                    abrir = {"comando": str(abrir)}
                abrir = {**abrir, "comando": abrir.get("comando") or abrir.get("exe") or p.get("comando"),
                         "cwd": abrir.get("cwd") or p.get("cwd"), "titulo": abrir.get("titulo") or p.get("titulo"),
                         "sesion": abrir.get("sesion") or p.get("sesion")}
                accion = {"abrir": _datos_arranque(abrir)}
            elif p.get("sesion"):
                accion = {"sesion": p["sesion"], **accion}
            preparadas.append(accion)
        detalles = {"acciones": json.dumps(preparadas, ensure_ascii=False),
                    "cerrar_al_terminar": not mantener}
        if pregunta and any("screenshot" in accion for accion in preparadas):
            from model.config_manager import cargar_configuracion
            from services.image_vision import preparar_vision
            try:
                perfil = preparar_vision("codigo", bool(cargar_configuracion().get("modo_api_codigo")))
                proveedor = (perfil.get("modelo_vision") or perfil.get("modelo_chat")) if perfil else "local"
                detalles["análisis de la última captura"] = f"{proveedor} · {pregunta}"
            except ValueError as exc:
                nota_visual = str(exc)
        if not autorizar("ui_escritorio", detalles, obligatoria=verificacion):
            return ResultadoHerramienta(False, "FALLÓ UI escritorio · permiso no concedido.", "denegado")
    except OperacionCancelada as exc:
        return ResultadoHerramienta(False, f"CANCELADO UI escritorio · {exc}", "cancelado")
    except Exception as exc:
        return ResultadoHerramienta(False, f"ERROR UI escritorio · {exc}", "invalido")
    try:
        limite = time.monotonic() + 90
        for i, accion in enumerate(preparadas, 1):
            comprobar()
            if time.monotonic() >= limite:
                raise subprocess.TimeoutExpired("ui_escritorio", 90)
            datos = _ejecutar_accion(accion)
            resultados.append(datos)
            _esperar(_RETARDO)
    except Exception as exc:
        estado = ("cancelado" if isinstance(exc, OperacionCancelada) else
                  "timeout" if isinstance(exc, subprocess.TimeoutExpired) else "error")
        resultados.append({"accion": f"paso {i}", "error": str(exc)[-1600:]})
    finally:
        if not mantener or estado != "completo":
            cerrar_todos()

    ok = estado == "completo"
    lineas = [("OK" if ok else "FALLÓ") + " UI escritorio · "
              + f"{len(resultados)} paso(s)"]
    capturas = []
    for r in resultados:
        etiqueta = "ERROR" if r.get("error") else "OK"
        extra = (r.get("titulo") or r.get("texto") or r.get("tecla")
                 or r.get("captura") or r.get("sesion") or "")
        error = (": " + r["error"]) if r.get("error") else ""
        lineas.append(f"- {etiqueta} {r['accion']} {extra}{error}")
        if r.get("ventana"):
            lineas.append(f"  sesión {r['sesion']} · ventana {r['ventana']}")
        if r.get("accion") == "click" and "x" in r:
            lineas[-1] += f" ({r['x']}, {r['y']})"
        if r.get("controles") is not None:
            lineas.append(json.dumps(r["controles"], ensure_ascii=False))
        if r.get("nota"):
            lineas.append(r["nota"])
        if r.get("captura"):
            capturas.append(os.path.relpath(r["captura"], workspace.ruta_base()).replace("\\", "/"))
            lineas.append("  captura: " + capturas[-1])
    if pregunta and capturas and ok:
        if not nota_visual:
            from services.image_vision import analizar_imagen_elegida
            ruta = next(r["captura"] for r in reversed(resultados) if r.get("captura"))
            try:
                if perfil:
                    perfil = {**perfil, "timeout": min(20, perfil.get("timeout") or 20)}
                respuesta = analizar_imagen_elegida(ruta, pregunta, perfil)
                comprobar()
                lineas.append("Análisis visual: " + respuesta)
            except OperacionCancelada as exc:
                return ResultadoHerramienta(False, f"CANCELADO UI escritorio · {exc}", "cancelado", tuple(capturas))
            except Exception as exc:
                nota_visual = str(exc)
        if nota_visual:
            lineas.append("Análisis visual pendiente: " + nota_visual)
    return ResultadoHerramienta(ok, "\n".join(lineas), estado, tuple(capturas))


def _h_ui_escritorio(p: dict) -> str:
    return str(ejecutar_ui(p))


def cerrar_todos() -> None:
    for sesion in list(_SESIONES.values()):
        if sesion.get("run_id") != (actual().run_id if actual() else None):
            continue
        try:
            _cerrar_sesion(sesion, espera=0.8)
        except Exception:
            pass
