"""Captura seleccionada de Windows y seguimiento con tiempo acotado."""
from ctypes import wintypes
from dataclasses import dataclass
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from services.run_context import comunicar, comprobar, usar


@dataclass(frozen=True)
class Ventana:
    hwnd: int
    pid: int
    titulo: str


def ventana_activa():
    if os.name != "nt":
        return None
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if pid.value == os.getpid():
        return None
    titulo = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(wintypes.HWND(hwnd), titulo, len(titulo))
    return Ventana(hwnd, pid.value, titulo.value or "Ventana seleccionada")


def capturar_en_subproceso(destino, origen, ventana, timeout=12):
    from services.tools.ejecutar import _matar_arbol
    from services.tools.verificador_visual import imagen_valida

    comprobar()
    runner = Path(__file__).parent / "tools" / "_screen_runner.py"
    args = [sys.executable, str(runner), str(destino), origen,
            str(ventana.hwnd if ventana else 0), str(ventana.pid if ventana else 0)]
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        salida, _ = comunicar(proc, timeout, _matar_arbol)
        if proc.returncode == 0 and imagen_valida(destino):
            return
        try:
            detalle = json.loads(salida.decode("utf-8").splitlines()[-1]).get("error")
        except (ValueError, IndexError):
            detalle = None
        raise RuntimeError(detalle or "No se obtuvo una captura válida.")
    finally:
        if proc.poll() is None:
            _matar_arbol(proc)


def observar_pantalla(run, origen, ventana, pregunta, perfil, publicar, *, seguir=False):
    from services.image_vision import analizar_imagen_elegida

    limite = time.monotonic() + 60
    anterior = None
    with usar(run), tempfile.TemporaryDirectory(prefix="zerai-pantalla-") as tmp:
        ruta = Path(tmp) / "pantalla.png"
        while not run.cancel_event.is_set():
            inicio = time.monotonic()
            capturar_en_subproceso(ruta, origen, ventana)
            identidad = hashlib.sha256(ruta.read_bytes()).digest()
            if identidad != anterior:
                anterior = identidad
                respuesta = analizar_imagen_elegida(str(ruta), pregunta, perfil)
                comprobar()
                publicar(respuesta)
            if not seguir or time.monotonic() >= limite:
                break
            espera = max(0, min(inicio + 3, limite) - time.monotonic())
            if run.cancel_event.wait(espera) or time.monotonic() >= limite:
                break
