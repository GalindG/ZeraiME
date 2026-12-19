"""Acrílico real + esquinas redondeadas REALES de Windows 11 para ventanas Qt.

Enfoque qframelesswindow: se conservan los estilos nativos (WS_THICKFRAME,
WS_CAPTION, ...) y se quita solo la barra de título con WM_NCCALCSIZE, de modo
que DWM sigue redondeando la ventana y aplicando el backdrop. Encima:
DWMWA_SYSTEMBACKDROP_TYPE=3 (acrílico) y DWMWA_WINDOW_CORNER_PREFERENCE=2.
El fondo Qt es transparente: NO se pinta un rectángulo redondeado propio.
"""

import ctypes
import os
import shutil
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter

DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
DWMSBT_ACRYLIC = 3

GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
SWP_FRAMECHANGED = 0x0020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
WM_NCCALCSIZE = 0x0083

ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19


class _MARGINS(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                ("wParam", wintypes.WPARAM), ("lParam", wintypes.LPARAM),
                ("time", wintypes.DWORD), ("pt", wintypes.POINT)]


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class _WCA_DATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(_ACCENT_POLICY)),
                ("SizeOfData", ctypes.c_size_t)]


class FiltroFrameless(QAbstractNativeEventFilter):
    """Quita la barra de título dejando el marco nativo para que DWM redondee."""

    def nativeEventFilter(self, eventType, message):
        try:
            if eventType not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                return False, 0
            msg = ctypes.cast(int(message), ctypes.POINTER(_MSG)).contents
            if msg.message == WM_NCCALCSIZE and msg.wParam:
                return True, 0
        except Exception:
            pass
        return False, 0


_filtro_instalado = False


def instalar_filtro(app):
    global _filtro_instalado
    if not _filtro_instalado and sys.platform == "win32":
        app.installNativeEventFilter(FiltroFrameless())
        _filtro_instalado = True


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
        a = 0x48
        base = (0xFF, 0xFF, 0xFF) if claro else (0x10, 0x14, 0x18)
        color = (a << 24) | (base[2] << 16) | (base[1] << 8) | base[0]
        policy = _ACCENT_POLICY(ACCENT_ENABLE_ACRYLICBLURBEHIND, 0, color, 0)
        data = _WCA_DATA(WCA_ACCENT_POLICY, ctypes.pointer(policy), ctypes.sizeof(policy))
        return bool(set_wca(ctypes.c_void_p(hwnd), ctypes.byref(data)))
    except Exception:
        return False


def redondear_region(widget, radio):
    """Recorta la ventana (incluido el blur) a un rectángulo redondeado real."""
    if sys.platform != "win32":
        return
    try:
        hwnd = _hwnd(widget)
        dpr = widget.devicePixelRatioF() or 1.0
        w = int(widget.width() * dpr)
        h = int(widget.height() * dpr)
        if not hwnd or w < 4 or h < 4:
            return
        r = int(radio * dpr)
        crear = ctypes.windll.gdi32.CreateRoundRectRgn
        crear.restype = ctypes.c_void_p
        rgn = crear(0, 0, w + 1, h + 1, r * 2, r * 2)
        if rgn and not ctypes.windll.user32.SetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(rgn), True):
            ctypes.windll.gdi32.DeleteObject(ctypes.c_void_p(rgn))
    except Exception:
        pass


def _desenfoque_kwin(widget):
    """Solicitar blur a KWin en X11. Wayland decide el efecto desde el compositor."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtCore import QProcess
    if QGuiApplication.platformName() != "xcb" or "KDE" not in os.getenv("XDG_CURRENT_DESKTOP", "").upper():
        return False
    xprop = shutil.which("xprop")
    if not xprop:
        return False
    wid = int(widget.winId())
    if wid == getattr(widget, "_kwin_blur_id", None):
        return True
    prop = "_KDE_NET_WM_BLUR_BEHIND_REGION"
    ok, _ = QProcess.startDetached(xprop, ["-id", str(wid), "-f", prop, "32c",
                                         "-set", prop, "0, 0, 65535, 65535"])
    if ok:
        widget._kwin_blur_id = wid
    return ok


def preparar_nativa(widget, claro=True):
    """Acrílico siempre activo + esquinas redondeadas reales (región DWM)."""
    if sys.platform.startswith("linux"):
        return _desenfoque_kwin(widget)
    if sys.platform != "win32":
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    dwm = ctypes.windll.dwmapi
    try:
        valor = ctypes.c_int(DWMSBT_ACRYLIC)
        dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_SYSTEMBACKDROP_TYPE,
            ctypes.byref(valor), ctypes.sizeof(valor))
        esquina = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(esquina), ctypes.sizeof(esquina))
    except Exception:
        pass
    ok = _fallback_acrylic(hwnd, claro)
    redondear_region(widget, widget.tema.get("radio", 14) if hasattr(widget, "tema") else 14)
    return ok


def aplicar_acrilico(widget, claro=True):
    return preparar_nativa(widget, claro)


def modo_oscuro(widget, oscuro):
    try:
        hwnd = _hwnd(widget)
        valor = ctypes.c_int(1 if oscuro else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(valor), ctypes.sizeof(valor))
    except Exception:
        pass