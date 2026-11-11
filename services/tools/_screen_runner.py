"""Captura aislada; el padre impone timeout y mata únicamente este proceso."""
import json
from pathlib import Path
import sys

# Ejecución directa, sin depender del cwd del proyecto generado.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.tools.verificador_visual import _capturar_pantalla_local


def capturar_region(destino, origen, hwnd, pid):
    from PIL import ImageGrab
    if origen == "escritorio":
        imagen = ImageGrab.grab(all_screens=True)
    elif origen == "ventana" or (origen == "monitor" and hwnd):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        handle = wintypes.HWND(hwnd)
        actual_pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(handle, ctypes.byref(actual_pid))
        if not hwnd or not pid or actual_pid.value != pid or user32.IsIconic(handle):
            raise ValueError("La ventana seleccionada se cerró o está minimizada.")
        if origen == "ventana":
            imagen = ImageGrab.grab(window=hwnd)
        else:
            class MonitorInfo(ctypes.Structure):
                _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                            ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
            user32.MonitorFromWindow.restype = wintypes.HANDLE
            monitor = user32.MonitorFromWindow(handle, 2)
            info = MonitorInfo()
            info.size = ctypes.sizeof(info)
            if not user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
                raise ValueError("No se pudo identificar el monitor seleccionado.")
            r = info.monitor
            imagen = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    elif origen == "monitor":
        imagen = ImageGrab.grab()
    else:
        raise ValueError("Origen de captura inválido.")
    with imagen:
        imagen.save(destino, "PNG")

if __name__ == '__main__':
    import services.tools.verificador_visual as visual
    if len(sys.argv) > 2:
        try:
            capturar_region(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
            ok, error = True, ""
        except Exception as exc:
            ok, error = False, str(exc)
    else:
        ok = _capturar_pantalla_local(sys.argv[1])
        error = visual._ULTIMO_ERROR_CAPTURA
    print(json.dumps({'ok': ok, 'error': error}, ensure_ascii=True))
    raise SystemExit(0 if ok else 1)
