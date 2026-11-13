"""Acrílico real de Windows (DWM) para las ventanas de ZeraiME.

Usa SetWindowCompositionAttribute con ACCENT_ENABLE_ACRYLICBLURBEHIND para
lograr el efecto translúcido estilo Aero/Vista-7. Si el sistema no lo soporta,
degrada a blur behind o a transparencia simple (-alpha). Todo es API local de
Windows; no intervienen URLs ni proxies.
"""

import ctypes
import sys

ACCENT_DISABLED = 0
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class _WCA_DATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY),),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _hwnd(widget):
    try:
        hwnd = widget.winfo_id()
        user32 = ctypes.windll.user32
        padre = user32.GetParent(hwnd)
        return padre or hwnd
    except Exception:
        return None


def _color_acrilico(tinte):
    tinte = (tinte or "#40FFFFFF").lstrip("#")
    if len(tinte) == 6:
        tinte = "40" + tinte
    try:
        a = int(tinte[0:2], 16)
        r = int(tinte[2:4], 16)
        g = int(tinte[4:6], 16)
        b = int(tinte[6:8], 16)
    except ValueError:
        a, r, g, b = 0x40, 0xFF, 0xFF, 0xFF
    return (a << 24) | (b << 16) | (g << 8) | r


def aplicar_acrilico(widget, tinte="#40FFFFFF", activar=True):
    """Aplica acrílico DWM a la ventana de ``widget``. Devuelve True si lo logró."""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        set_wca = user32.SetWindowCompositionAttribute
        set_wca.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WCA_DATA)]
        set_wca.restype = ctypes.c_int
        estado = ACCENT_ENABLE_ACRYLICBLURBEHIND if activar else ACCENT_DISABLED
        policy = _ACCENT_POLICY(estado, 0, _color_acrilico(tinte) if activar else 0, 0)
        data = _WCA_DATA(WCA_ACCENT_POLICY, ctypes.pointer(policy), ctypes.sizeof(policy))
        ok = set_wca(ctypes.c_void_p(hwnd), ctypes.byref(data))
        if ok:
            return True
        if activar:
            policy.AccentState = ACCENT_ENABLE_BLURBEHIND
            ok = set_wca(ctypes.c_void_p(hwnd), ctypes.byref(data))
            return bool(ok)
        return False
    except Exception:
        return False


def aplicar_transparencia_fallback(widget, alpha=0.92):
    try:
        widget.attributes("-alpha", alpha)
        return True
    except Exception:
        return False


COLOR_HUECO = "#010203"


def color_hueco(tema):
    # El color "hueco" debe parecerse al tinte del vidrio para que los bordes
    # antialias de texto/botones se fundan con el acrílico y no dejen halo negro.
    return "#F0F8FF" if getattr(tema, "claro", False) else "#0A0E0C"


def tinte_desde_config(tema, config):
    t = float((config or {}).get("transparencia", 0.5))
    t = max(0.0, min(1.0, t))
    a = int(0xC0 - t * 0x60)
    base = "FFFFFF" if getattr(tema, "claro", False) else "101418"
    return f"#{a:02X}{base}"


def preparar_ventana_acrilico(win, tema, config=None, color_hueco=None):
    """Ventana con fondo 'hueco' (transparentcolor) + acrílico DWM real.

    El fondo pintado con el color hueco se vuelve transparente y el DWM muestra
    el blur detrás; los controles opacos se dibujan encima y reciben clics.
    """
    hueco = color_hueco or globals()["color_hueco"](tema)
    try:
        win.overrideredirect(True)
    except Exception:
        pass
    try:
        win.attributes("-topmost", True)
    except Exception:
        pass
    try:
        win.configure(fg_color=hueco)
        win.attributes("-transparentcolor", hueco)
    except Exception:
        pass
    try:
        win.update_idletasks()
    except Exception:
        pass
    return aplicar_acrilico(win, tinte=tinte_desde_config(tema, config), activar=True)


def retintar_ventana(win, tema, config=None):
    return aplicar_acrilico(win, tinte=tinte_desde_config(tema, config), activar=True)


def forzar_repintado(win):
    """Fuerza el repintado completo de una ventana layered (borra fantasmas)."""
    try:
        hwnd = _hwnd(win)
        if hwnd:
            ctypes.windll.user32.RedrawWindow(
                ctypes.c_void_p(hwnd), None, None, 0x1 | 0x4 | 0x80 | 0x100)
    except Exception:
        pass


def boton_glossy(boton, tema, colores):
    """Aproxima un botón glossy Vista/7: acento con borde claro y hover suave."""
    try:
        from view.temas import _mezclar
        base = colores.get("acento", tema.acento)
        brillo = _mezclar(base, "#FFFFFF", 0.22)
        boton.configure(
            fg_color=base,
            hover_color=brillo,
            border_color=_mezclar(base, "#FFFFFF", 0.45),
            border_width=1,
            text_color=colores.get("sobre_acento", tema.sobre_acento),
            corner_radius=tema.radio,
        )
        return True
    except Exception:
        return False