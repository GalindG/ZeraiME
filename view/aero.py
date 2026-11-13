"""Motor de pieles Frutiger Aero: gloss real, orbes, vidrio y pestañas.

Genera con Pillow gradientes especulares estilo Web2.0/Aero (brillo superior,
rim oscuro, glow inferior) y los hornea en imágenes para botones, orbes,
paneles de vidrio y pestañas. Las flechas se dibujan como vectores (no glifos
de fuente) para que nunca aparezcan como "?".
"""

import math
import tkinter as tk

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageTk

_CACHE_PHOTO = {}


def hx(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mezclar(a, b, t):
    a = hx(a) if isinstance(a, str) else a
    b = hx(b) if isinstance(b, str) else b
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def aclarar(c, t):
    return mezclar(c, (255, 255, 255), t)


def oscurecer(c, t):
    return mezclar(c, (0, 0, 0), t)


def _fuente(size, bold=False):
    for nombre in (("segoeuib.ttf" if bold else "segoeui.ttf"),
                   ("arialbd.ttf" if bold else "arial.ttf")):
        try:
            return ImageFont.truetype(nombre, int(size))
        except OSError:
            continue
    return ImageFont.load_default()


def _gradiente(w, h, paradas):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(paradas) - 1):
            p0, c0 = paradas[i]
            p1, c1 = paradas[i + 1]
            if p0 <= t <= p1:
                lt = (t - p0) / max(1e-6, (p1 - p0))
                d.line([(0, y), (w, y)], fill=mezclar(c0, c1, lt))
                break
    return img


def _mascara_redonda(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


def pill(w, h, texto, color, estado="normal", size=12, bold=True, radio=None):
    w, h = max(8, int(w)), max(8, int(h))
    radio = radio if radio is not None else h // 2
    base = hx(color)
    if estado == "hover":
        base = aclarar(base, 0.12)
    elif estado == "pressed":
        base = oscurecer(base, 0.15)
    grad = _gradiente(w, h, [
        (0.0, aclarar(base, 0.75)), (0.45, aclarar(base, 0.25)),
        (0.5, base), (1.0, oscurecer(base, 0.35))])
    img = grad.convert("RGBA")
    cap_h = max(1, int(h * 0.5))
    cap = Image.new("RGBA", (w, cap_h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cap)
    for y in range(cap_h):
        a = int(190 * (1 - y / cap_h) ** 1.4)
        cd.line([(0, y), (w, y)], fill=(255, 255, 255, a))
    img.alpha_composite(cap, (0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radio,
                        outline=oscurecer(base, 0.5), width=1)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=max(1, radio - 1),
                        outline=aclarar(base, 0.7), width=1)
    if texto:
        f = _fuente(size, bold)
        bb = d.textbbox((0, 0), texto, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx, ty = (w - tw) / 2 - bb[0], (h - th) / 2 - bb[1]
        d.text((tx, ty + 1), texto, font=f, fill=oscurecer(base, 0.6))
        d.text((tx, ty), texto, font=f, fill=(255, 255, 255))
    img.putalpha(_mascara_redonda(w, h, radio))
    return img


def _dibujar_icono(d, kind, cx, cy, s, color=(255, 255, 255)):
    if kind == "left":
        d.polygon([(cx + s * 0.35, cy - s * 0.5), (cx - s * 0.4, cy),
                   (cx + s * 0.35, cy + s * 0.5)], fill=color)
    elif kind == "right":
        d.polygon([(cx - s * 0.35, cy - s * 0.5), (cx + s * 0.4, cy),
                   (cx - s * 0.35, cy + s * 0.5)], fill=color)
    elif kind == "close":
        d.line([(cx - s * 0.4, cy - s * 0.4), (cx + s * 0.4, cy + s * 0.4)],
               fill=color, width=max(2, int(s * 0.22)))
        d.line([(cx - s * 0.4, cy + s * 0.4), (cx + s * 0.4, cy - s * 0.4)],
               fill=color, width=max(2, int(s * 0.22)))
    elif kind == "min":
        d.line([(cx - s * 0.45, cy), (cx + s * 0.45, cy)],
               fill=color, width=max(2, int(s * 0.22)))
    elif kind == "mic":
        d.rounded_rectangle([cx - s * 0.18, cy - s * 0.5, cx + s * 0.18, cy + s * 0.1],
                            radius=s * 0.18, fill=color)
        d.arc([cx - s * 0.35, cy - s * 0.25, cx + s * 0.35, cy + s * 0.35],
              start=0, end=180, fill=color, width=max(2, int(s * 0.14)))
        d.line([(cx, cy + s * 0.35), (cx, cy + s * 0.55)], fill=color,
               width=max(2, int(s * 0.14)))
    elif kind == "star":
        pts = []
        for i in range(16):
            r = s * 0.55 if i % 2 == 0 else s * 0.22
            a = math.pi * i / 8
            pts.append((cx + r * math.sin(a), cy - r * math.cos(a)))
        d.polygon(pts, fill=color)
    elif kind == "gear":
        d.ellipse([cx - s * 0.2, cy - s * 0.2, cx + s * 0.2, cy + s * 0.2], fill=color)
        for i in range(8):
            a = math.pi * i / 4
            x, y = cx + s * 0.4 * math.cos(a), cy + s * 0.4 * math.sin(a)
            d.ellipse([x - s * 0.12, y - s * 0.12, x + s * 0.12, y + s * 0.12], fill=color)
    elif kind == "folder":
        d.rounded_rectangle([cx - s * 0.45, cy - s * 0.25, cx + s * 0.45, cy + s * 0.35],
                            radius=s * 0.08, fill=color)
        d.rounded_rectangle([cx - s * 0.45, cy - s * 0.4, cx - s * 0.05, cy - s * 0.15],
                            radius=s * 0.08, fill=color)
    elif kind == "chat":
        d.rounded_rectangle([cx - s * 0.45, cy - s * 0.35, cx + s * 0.45, cy + s * 0.2],
                            radius=s * 0.2, fill=color)
        d.polygon([(cx - s * 0.15, cy + s * 0.15), (cx - s * 0.05, cy + s * 0.45),
                   (cx + s * 0.1, cy + s * 0.15)], fill=color)


def orb(d, kind, color, estado="normal"):
    d = max(8, int(d))
    base = hx(color)
    if estado == "hover":
        base = aclarar(base, 0.14)
    elif estado == "pressed":
        base = oscurecer(base, 0.16)
    img = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    grad = _gradiente(d, d, [
        (0.0, aclarar(base, 0.8)), (0.4, aclarar(base, 0.2)),
        (0.55, base), (1.0, oscurecer(base, 0.45))]).convert("RGBA")
    mask = Image.new("L", (d, d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, d - 1, d - 1], fill=255)
    img.paste(grad, (0, 0), mask)
    hl = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.ellipse([d * 0.16, d * 0.06, d * 0.84, d * 0.5], fill=(255, 255, 255, 150))
    hl = hl.filter(ImageFilter.GaussianBlur(d * 0.05))
    img.alpha_composite(hl)
    dd = ImageDraw.Draw(img)
    dd.ellipse([0, 0, d - 1, d - 1], outline=oscurecer(base, 0.55), width=1)
    dd.ellipse([1, 1, d - 2, d - 2], outline=aclarar(base, 0.6), width=1)
    _dibujar_icono(dd, kind, d / 2, d / 2, d * 0.5)
    return img


def glass(w, h, tinte, radio=16, alpha=200, borde=None):
    w, h = max(8, int(w)), max(8, int(h))
    base = hx(tinte)
    grad = _gradiente(w, h, [
        (0.0, aclarar(base, 0.5)), (0.35, aclarar(base, 0.15)),
        (1.0, oscurecer(base, 0.1))]).convert("RGBA")
    grad.putalpha(alpha)
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    for y in range(max(1, int(h * 0.4))):
        a = int(70 * (1 - y / (h * 0.4)))
        sd.line([(0, y), (w, y)], fill=(255, 255, 255, a))
    grad.alpha_composite(sheen)
    d = ImageDraw.Draw(grad)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radio,
                        outline=borde or aclarar(base, 0.6), width=1)
    grad.putalpha(ImageChops.multiply(grad.getchannel("A"),
                                      _mascara_redonda(w, h, radio)))
    return grad


def tab(w, h, texto, icono, color, activo=False, borde="left", size=11):
    w, h = max(8, int(w)), max(8, int(h))
    base = hx(color)
    if activo:
        grad = _gradiente(w, h, [(0, aclarar(base, 0.6)), (0.5, base),
                                 (1, oscurecer(base, 0.3))])
    else:
        grad = _gradiente(w, h, [(0, aclarar(base, 0.85)), (0.5, aclarar(base, 0.4)),
                                 (1, oscurecer(base, 0.05))])
    img = grad.convert("RGBA")
    r = min(w, h) // 3
    if borde == "left":
        pts = [(0, 0), (w - r, 0), (w, r), (w, h - r), (w - r, h), (0, h)]
    elif borde == "right":
        pts = [(r, 0), (w, 0), (w, h), (r, h), (0, h - r), (0, r)]
    else:
        pts = [(0, r), (r, 0), (w - r, 0), (w, r), (w, h), (0, h)]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    d.line(pts + [pts[0]], fill=oscurecer(base, 0.4), width=1)
    txt_col = (255, 255, 255) if activo else oscurecer(base, 0.7)
    if borde in ("left", "right"):
        _dibujar_icono(d, icono, w / 2, h * 0.16, w * 0.5, txt_col)
        f = _fuente(size, True)
        vert = Image.new("RGBA", (h, w), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vert)
        bb = vd.textbbox((0, 0), texto, font=f)
        vd.text(((h - (bb[2] - bb[0])) / 2 - bb[0], (w - (bb[3] - bb[1])) / 2 - bb[1]),
                texto, font=f, fill=txt_col)
        vert = vert.rotate(90 if borde == "left" else 270, expand=True)
        img.alpha_composite(vert, (0, int(h * 0.28)))
    else:
        _dibujar_icono(d, icono, w * 0.16, h / 2, h * 0.45, txt_col)
        f = _fuente(size, True)
        bb = d.textbbox((0, 0), texto, font=f)
        d.text((w * 0.3, (h - (bb[3] - bb[1])) / 2 - bb[1]), texto, font=f, fill=txt_col)
    return img


def photo(img):
    key = id(img)
    if key not in _CACHE_PHOTO:
        _CACHE_PHOTO[key] = ImageTk.PhotoImage(img)
    return _CACHE_PHOTO[key]


class BotonAero(tk.Label):
    """Botón glossy con texto/icono horneado en la imagen (sin glifos '?')."""

    def __init__(self, master, texto="", kind=None, color="#176C9A",
                 w=120, h=30, orb_d=None, command=None, size=12,
                 bg_transparent="#010102", radio=None, **kw):
        self._color = color
        self._texto = texto
        self._kind = kind
        self._ancho = orb_d or w
        self._alto = orb_d or h
        self._orb = orb_d is not None
        self._command = command
        self._size = size
        self._radio = radio
        self._estado = "normal"
        super().__init__(master, bg=bg_transparent, highlightthickness=0,
                         bd=0, cursor="hand2", **kw)
        self._render()
        self.bind("<Enter>", lambda e: self._set("hover"))
        self.bind("<Leave>", lambda e: self._set("normal"))
        self.bind("<ButtonPress-1>", lambda e: self._set("pressed"))
        self.bind("<ButtonRelease-1>", self._soltar)

    def _render(self):
        if self._orb:
            img = orb(self._ancho, self._kind or "star", self._color, self._estado)
        else:
            img = pill(self._ancho, self._alto, self._texto, self._color,
                       self._estado, self._size, radio=self._radio)
        self._img = img
        self.configure(image=photo(img))
        try:
            from view import acrilico
            acrilico.forzar_repintado(self.winfo_toplevel())
        except Exception:
            pass

    def _set(self, estado):
        if estado != self._estado:
            self._estado = estado
            self._render()

    def _soltar(self, e):
        self._set("hover")
        if self._command:
            self._command()

    def set_color(self, color):
        self._color = color
        self._render()

    def set_text(self, texto):
        self._texto = texto
        self._render()

    def configure(self, cnf=None, **kw):
        if "fg_color" in kw:
            self.set_color(kw.pop("fg_color"))
        if "text" in kw:
            self.set_text(kw.pop("text"))
        for k in ("text_color", "hover_color", "border_color", "border_width",
                  "corner_radius", "font", "text_color_disabled"):
            kw.pop(k, None)
        return super().configure(cnf, **kw)

    config = configure