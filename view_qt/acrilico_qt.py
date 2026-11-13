"""Acrílico real de Windows para ventanas Qt (DWM).

Siempre activo: DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE=38, valor 3).
Si el SO no lo soporta, degrada a ACCENT_ENABLE_ACRYLICBLURBEHIND (sigue siendo
acrílico, nunca "solo transparente"). Todo vía ctypes sobre int(winId()).
"""

import ctypes
import sys

DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
DWMSBT_ACRYLIC = 3

ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19


class _MARGINS(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class _WCA_DATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(_ACCENT_POLICY)),
                ("SizeOfData", ctypes.c_size_t)]


def _hwnd(widget):
    try:
        return int(widget.winId())
    except Exception:
        return 0


def _fallback_acrylic(hwnd, claro):
    try:
        user32 = ctypes.windll.user32
        set_wca = user32.SetWindowCompositionAttribute
        set_wca.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WCA_DATA)]
        set_wca.restype = ctypes.c_int
        a = 0x90
        base = (0xFF, 0xFF, 0xFF) if claro else (0x10, 0x14, 0x18)
        color = (a << 24) | (base[2] << 16) | (base[1] << 8) | base[0]
        policy = _ACCENT_POLICY(ACCENT_ENABLE_ACRYLICBLURBEHIND, 0, color, 0)
        data = _WCA_DATA(WCA_ACCENT_POLICY, ctypes.pointer(policy), ctypes.sizeof(policy))
        return bool(set_wca(ctypes.c_void_p(hwnd), ctypes.byref(data)))
    except Exception:
        return False


def aplicar_acrilico(widget, claro=True):
    """Aplica acrílico DWM a la ventana Qt. Devuelve True si lo logró."""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    try:
        dwm = ctypes.windll.dwmapi
        # Extender el marco al área cliente para que el backdrop cubra todo.
        m = _MARGINS(-1, -1, -1, -1)
        dwm.DwmExtendFrameIntoClientArea(ctypes.c_void_p(hwnd), ctypes.byref(m))
        valor = ctypes.c_int(DWMSBT_ACRYLIC)
        ok = dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_SYSTEMBACKDROP_TYPE,
            ctypes.byref(valor), ctypes.sizeof(valor)) == 0
        try:
            esquina = ctypes.c_int(DWMWCP_ROUND)
            dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(esquina), ctypes.sizeof(esquina))
        except Exception:
            pass
        if ok:
            return True
    except Exception:
        pass
    return _fallback_acrylic(hwnd, claro)


def modo_oscuro(widget, oscuro):
    try:
        hwnd = _hwnd(widget)
        valor = ctypes.c_int(1 if oscuro else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(valor), ctypes.sizeof(valor))
    except Exception:
        pass