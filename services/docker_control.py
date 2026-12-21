"""Arranque oculto de Docker Desktop y ejecución de contenedores."""
import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_lock = threading.Lock()
_estado = {"comprobado": 0.0, "ok": False}
_iniciando = False


def _ejecutar(cmd, timeout=15):
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        return None


def docker_disponible(timeout=6):
    r = _ejecutar(["docker", "info", "--format", "{{.ServerVersion}}"], timeout)
    return bool(r and r.returncode == 0)


def _rutas_docker_desktop():
    candidatos = [
        r"C:\Program Files\Docker\Docker\Docker Desktop.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Docker", "Docker Desktop.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "DockerDesktop", "Docker Desktop.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Docker", "Docker", "Docker Desktop.exe"),
    ]
    return [p for p in candidatos if p and os.path.isfile(p)]


def _ocultar_ventanas():
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def callback(hwnd, _):
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            titulo = buf.value.lower()
            if "docker desktop" not in titulo and titulo not in ("docker", "docker desktop"):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                proceso = kernel32.OpenProcess(0x1000, False, pid.value)
                if not proceso:
                    return True
                ruta = ctypes.create_unicode_buffer(1024)
                tam = wintypes.DWORD(1024)
                kernel32.QueryFullProcessImageNameW(
                    proceso, 0, ruta, ctypes.byref(tam))
                kernel32.CloseHandle(proceso)
                if "docker desktop" not in ruta.value.lower():
                    return True
            except Exception:
                return True
            user32.ShowWindow(hwnd, 6)
            user32.ShowWindow(hwnd, 0)
            return True

        user32.EnumWindows(EnumProc(callback), 0)
    except Exception:
        pass


def _iniciar_desktop():
    r = _ejecutar(["docker", "desktop", "start"], timeout=20)
    if r and r.returncode == 0:
        return True
    for exe in _rutas_docker_desktop():
        try:
            subprocess.Popen([exe], creationflags=CREATE_NO_WINDOW)
            return True
        except Exception:
            continue
    return False


def asegurar_docker(progreso=None, timeout=90):
    global _iniciando
    with _lock:
        if docker_disponible():
            return True
        if _iniciando:
            return False
        _iniciando = True
    try:
        if progreso:
            try:
                progreso("Iniciando Docker…")
            except Exception:
                pass
        if not _iniciar_desktop():
            if progreso:
                try:
                    progreso("No pude iniciar Docker Desktop")
                except Exception:
                    pass
            return False
        inicio = time.monotonic()
        while time.monotonic() - inicio < timeout:
            _ocultar_ventanas()
            if docker_disponible(3):
                _ocultar_ventanas()
                if progreso:
                    try:
                        progreso("Docker listo")
                    except Exception:
                        pass
                return True
            time.sleep(2)
        return False
    finally:
        _iniciando = False


def iniciar_en_segundo_plano(progreso=None):
    def trabajo():
        try:
            asegurar_docker(progreso)
        except Exception:
            pass
    threading.Thread(target=trabajo, daemon=True, name="ZeraiME Docker").start()


def ejecutar_docker(args, timeout=120, input_texto=None):
    try:
        return subprocess.run(
            ["docker", *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            input=input_texto, creationflags=CREATE_NO_WINDOW,
        )
    except Exception as e:
        return None
