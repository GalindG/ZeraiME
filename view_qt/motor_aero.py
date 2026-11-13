"""Motor visual Frutiger Aero (nuevo, desde cero).

Replica las referencias del escritorio: pestañas de cristal pegadas al borde con
orbe superior, texto rotado, protuberancia con chevron e iconos inferiores;
maestro de cristal teal con orbes y pills gel; destellos (lens flare) estáticos.
Todo QPainter, sin animación continua. Tokens centralizados aquí.
"""

import math
from functools import lru_cache

from PySide6.QtCore import Qt, QRectF, QPointF, QSize, Signal
from PySide6.QtGui import (QPainter, QColor, QLinearGradient, QRadialGradient,
                           QPen, QFont, QPainterPath, QPolygonF)
from PySide6.QtWidgets import QWidget, QPushButton

RADIO_VENTANA = 14

TEMAS = {
    "Frutiger Aero": dict(
        tab="#1b86e0", tab_hi="#8fd6ff", tab_lo="#0d5a9e", orb="#2ea8e6",
        master_a="#0f8f80", master_b="#0a3f46", pill_a="#2f6fd0", pill_b="#19b8a6",
        texto="#0e3a5c", tab_texto="#ffffff", borde_ext="#cfeaff", borde_int="#0d3a5c",
        flare="#ffffff", vidrio=(27, 134, 224), claro=True),
    "Aero Dark": dict(
        tab="#1f8a3d", tab_hi="#8fe8a0", tab_lo="#0c4a1e", orb="#2ecc5e",
        master_a="#0c4a24", master_b="#04160b", pill_a="#0e3a2a", pill_b="#19b8a6",
        texto="#eafff0", tab_texto="#ffffff", borde_ext="#c9f5d2", borde_int="#062b12",
        flare="#d8ffe0", vidrio=(31, 138, 61), claro=False),
    "Aero Violet": dict(
        tab="#7a3fbf", tab_hi="#d7b0ff", tab_lo="#3a1f6e", orb="#9a5fe0",
        master_a="#4a2a7a", master_b="#160b2a", pill_a="#6a3fbf", pill_b="#b04fd0",
        texto="#f4ecff", tab_texto="#ffffff", borde_ext="#e6d2ff", borde_int="#2a1450",
        flare="#f0e0ff", vidrio=(122, 63, 191), claro=False),
}


def tok(tema):
    return TEMAS.get(tema, TEMAS["Frutiger Aero"])


def _c(hexstr, a=255):
    h = hexstr.lstrip("#")
    return QColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def flare(p, x, y, s, color="#ffffff"):
    p.save()
    p.setPen(Qt.NoPen)
    g = QRadialGradient(x, y, s)
    g.setColorAt(0, _c(color, 230))
    g.setColorAt(0.3, _c(color, 90))
    g.setColorAt(1, _c(color, 0))
    p.setBrush(g)
    p.drawEllipse(QPointF(x, y), s, s)
    p.setBrush(_c(color, 240))
    v = QPolygonF([QPointF(x, y - s), QPointF(x + s * 0.12, y), QPointF(x, y + s), QPointF(x - s * 0.12, y)])
    hz = QPolygonF([QPointF(x - s, y), QPointF(x, y + s * 0.12), QPointF(x + s, y), QPointF(x, y - s * 0.12)])
    p.drawPolygon(v)
    p.drawPolygon(hz)
    p.restore()


def orb_paint(p, rect, color, estado="normal"):
    base = _c(color)
    if estado == "hover":
        base = base.lighter(115)
    elif estado == "pressed":
        base = base.darker(115)
    p.save()
    p.setPen(Qt.NoPen)
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, base.lighter(170))
    g.setColorAt(0.45, base)
    g.setColorAt(1, base.darker(180))
    p.setBrush(g)
    p.drawEllipse(rect)
    hl = QRadialGradient(rect.center().x() - rect.width() * 0.15,
                         rect.y() + rect.height() * 0.22, rect.width() * 0.5)
    hl.setColorAt(0, QColor(255, 255, 255, 220))
    hl.setColorAt(0.5, QColor(255, 255, 255, 60))
    hl.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(hl)
    p.drawEllipse(rect)
    p.setPen(QPen(base.darker(200), 1))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
    p.setPen(QPen(QColor(255, 255, 255, 120), 1))
    p.drawEllipse(rect.adjusted(1.5, 1.5, -1.5, -1.5))
    p.restore()


def icon(p, kind, cx, cy, s, color="#ffffff"):
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(_c(color))
    pen = QPen(_c(color), max(1.5, s * 0.16))
    if kind == "mic":
        p.drawRoundedRect(QRectF(cx - s * 0.16, cy - s * 0.45, s * 0.32, s * 0.55), s * 0.16, s * 0.16)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(cx - s * 0.3, cy - s * 0.2, s * 0.6, s * 0.5), 0, 180 * 16)
        p.drawLine(QPointF(cx, cy + s * 0.3), QPointF(cx, cy + s * 0.45))
    elif kind == "play":
        p.drawPolygon(QPolygonF([QPointF(cx - s * 0.2, cy - s * 0.35), QPointF(cx + s * 0.3, cy), QPointF(cx - s * 0.2, cy + s * 0.35)]))
        p.drawRect(QRectF(cx + s * 0.35, cy - s * 0.3, s * 0.12, s * 0.6))
    elif kind == "gear":
        for i in range(8):
            a = math.pi * i / 4
            p.drawEllipse(QPointF(cx + s * 0.35 * math.cos(a), cy + s * 0.35 * math.sin(a)), s * 0.13, s * 0.13)
        p.drawEllipse(QPointF(cx, cy), s * 0.28, s * 0.28)
        p.setBrush(_c(color, 0))
        p.setPen(QPen(_c(color), s * 0.12))
        p.drawEllipse(QPointF(cx, cy), s * 0.12, s * 0.12)
    elif kind == "close":
        p.setPen(QPen(_c(color), max(2, s * 0.22)))
        p.drawLine(QPointF(cx - s * 0.35, cy - s * 0.35), QPointF(cx + s * 0.35, cy + s * 0.35))
        p.drawLine(QPointF(cx - s * 0.35, cy + s * 0.35), QPointF(cx + s * 0.35, cy - s * 0.35))
    elif kind == "left":
        p.drawPolygon(QPolygonF([QPointF(cx + s * 0.3, cy - s * 0.4), QPointF(cx - s * 0.35, cy), QPointF(cx + s * 0.3, cy + s * 0.4)]))
    elif kind == "right":
        p.drawPolygon(QPolygonF([QPointF(cx - s * 0.3, cy - s * 0.4), QPointF(cx + s * 0.35, cy), QPointF(cx - s * 0.3, cy + s * 0.4)]))
    elif kind == "star":
        pts = []
        for i in range(16):
            r = s * 0.5 if i % 2 == 0 else s * 0.18
            a = math.pi * i / 8
            pts.append(QPointF(cx + r * math.sin(a), cy - r * math.cos(a)))
        p.drawPolygon(QPolygonF(pts))
    elif kind == "chat":
        p.drawRoundedRect(QRectF(cx - s * 0.4, cy - s * 0.3, s * 0.8, s * 0.5), s * 0.12, s * 0.12)
        p.drawPolygon(QPolygonF([QPointF(cx - s * 0.15, cy + s * 0.15), QPointF(cx - s * 0.05, cy + s * 0.4), QPointF(cx + s * 0.1, cy + s * 0.15)]))
        p.setPen(QPen(_c(color, 0), 1))
    elif kind == "win":
        p.setBrush(_c("#f65314")); p.drawRect(QRectF(cx - s * 0.4, cy - s * 0.4, s * 0.36, s * 0.36))
        p.setBrush(_c("#7cbb00")); p.drawRect(QRectF(cx + 0.04 * s, cy - s * 0.4, s * 0.36, s * 0.36))
        p.setBrush(_c("#00a1f1")); p.drawRect(QRectF(cx - s * 0.4, cy + 0.04 * s, s * 0.36, s * 0.36))
        p.setBrush(_c("#ffbb00")); p.drawRect(QRectF(cx + 0.04 * s, cy + 0.04 * s, s * 0.36, s * 0.36))
    elif kind == "globe":
        p.setBrush(_c("#2ea8e6")); p.drawEllipse(QPointF(cx, cy), s * 0.4, s * 0.4)
        p.setBrush(_c("#7cd34f")); p.drawEllipse(QPointF(cx - s * 0.1, cy - s * 0.1), s * 0.18, s * 0.14)
    elif kind == "stop":
        p.drawRect(QRectF(cx - s * 0.3, cy - s * 0.3, s * 0.6, s * 0.6))
    elif kind == "speaker":
        p.drawPolygon(QPolygonF([QPointF(cx - s * 0.35, cy - s * 0.15), QPointF(cx - s * 0.1, cy - s * 0.15), QPointF(cx + s * 0.2, cy - s * 0.4), QPointF(cx + s * 0.2, cy + s * 0.4), QPointF(cx - s * 0.1, cy + s * 0.15), QPointF(cx - s * 0.35, cy + s * 0.15)]))
        p.setPen(QPen(_c(color), max(1.5, s * 0.12))); p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(cx + s * 0.15, cy - s * 0.3, s * 0.5, s * 0.6), -60 * 16, 120 * 16)
    elif kind == "clip":
        p.setPen(QPen(_c(color), max(1.5, s * 0.16))); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(cx - s * 0.2, cy - s * 0.4, s * 0.4, s * 0.7), s * 0.2, s * 0.2)
        p.drawLine(QPointF(cx, cy - s * 0.25), QPointF(cx, cy + s * 0.15))
    elif kind == "panel":
        p.drawRect(QRectF(cx - s * 0.4, cy - s * 0.3, s * 0.8, s * 0.6))
        p.setPen(QPen(_c(color), max(1.5, s * 0.1))); 
        p.drawLine(QPointF(cx - s * 0.05, cy - s * 0.3), QPointF(cx - s * 0.05, cy + s * 0.3))
    elif kind == "expand":
        p.setPen(QPen(_c(color), max(1.5, s * 0.16))); p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(cx - s * 0.35, cy - s * 0.1), QPointF(cx - s * 0.35, cy - s * 0.35))
        p.drawLine(QPointF(cx - s * 0.35, cy - s * 0.35), QPointF(cx - s * 0.1, cy - s * 0.35))
        p.drawLine(QPointF(cx + s * 0.35, cy + s * 0.1), QPointF(cx + s * 0.35, cy + s * 0.35))
        p.drawLine(QPointF(cx + s * 0.35, cy + s * 0.35), QPointF(cx + s * 0.1, cy + s * 0.35))
    p.restore()


def pill_paint(p, rect, a, b, texto, estado="normal", size=11):
    top, bot = _c(a), _c(b)
    if estado == "hover":
        top, bot = top.lighter(112), bot.lighter(112)
    elif estado == "pressed":
        top, bot = bot, top
    p.save()
    p.setPen(Qt.NoPen)
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, top.lighter(140))
    g.setColorAt(0.5, top)
    g.setColorAt(0.52, bot)
    g.setColorAt(1, bot.darker(120))
    p.setBrush(g)
    r = rect.height() / 2
    p.drawRoundedRect(rect, r, r)
    cap = QRectF(rect.x() + 2, rect.y() + 1, rect.width() - 4, rect.height() * 0.45)
    cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
    cg.setColorAt(0, QColor(255, 255, 255, 170))
    cg.setColorAt(1, QColor(255, 255, 255, 20))
    p.setBrush(cg)
    p.drawRoundedRect(cap, r, r)
    p.setPen(QPen(bot.darker(180), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r, r)
    p.setPen(QColor(0, 0, 0, 90))
    p.setFont(QFont("Segoe UI", size, QFont.Bold))
    p.drawText(rect.adjusted(0, 1, 0, 1), Qt.AlignCenter, texto)
    p.setPen(QColor("#ffffff"))
    p.drawText(rect, Qt.AlignCenter, texto)
    p.restore()


class Orbe(QPushButton):
    def __init__(self, kind, color, d=34, parent=None):
        super().__init__(parent)
        self._kind, self._color = kind, color
        self.setFixedSize(d, d)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;border:none;")

    def set_color(self, c):
        self._color = c; self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        est = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        orb_paint(p, r, self._color, est)
        icon(p, self._kind, r.center().x(), r.center().y(), r.width() * 0.5)
        p.end()


class Pill(QPushButton):
    def __init__(self, texto, a, b, parent=None, alto=30, size=11):
        super().__init__(texto, parent)
        self._a, self._b, self._size = a, b, size
        self.setFixedHeight(alto)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;border:none;")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        est = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        pill_paint(p, r, self._a, self._b, self.text(), est, self._size)
        p.end()


def glass_panel(p, rect, t, radio=RADIO_VENTANA, vidrio=None):
    """Cristal: tinte translúcido + degradado + reflejo + borde doble + destellos."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    v = vidrio or t["vidrio"]
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, QColor(v[0], v[1], v[2], 150))
    g.setColorAt(0.5, QColor(v[0], v[1], v[2], 110))
    g.setColorAt(1, QColor(v[0], v[1], v[2], 150))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRect(rect)
    clip = QPainterPath(); clip.addRoundedRect(rect, radio, radio)
    p.setClipPath(clip)
    ell = QRectF(rect.x() - rect.width() * 0.25, rect.y() - rect.height() * 0.6,
                 rect.width() * 1.5, rect.height() * 1.15)
    rg = QLinearGradient(ell.topLeft(), ell.bottomLeft())
    rg.setColorAt(0, QColor(255, 255, 255, 77))
    rg.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(rg)
    p.drawEllipse(ell)
    p.setClipping(False)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(_c(t["borde_ext"], 178), 1))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
    p.setPen(QPen(_c(t["borde_int"], 70), 1))
    p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radio - 1, radio - 1)
    p.setPen(QPen(QColor(255, 255, 255, 102), 1))
    p.drawLine(QPointF(rect.x() + radio, rect.y() + 2), QPointF(rect.right() - radio, rect.y() + 2))
    p.restore()


class TabLateral(QWidget):
    """Pestaña de cristal pegada al borde: orbe arriba, texto rotado, chevron, iconos."""

    clic = Signal()

    def __init__(self, texto, lado, t, parent=None, alto=560):
        super().__init__(parent)
        self._texto, self._lado, self._t = texto, lado, t
        self.setFixedSize(84, alto)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;")

    def mousePressEvent(self, e):
        self.clic.emit()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        inner = 26  # margen del lado pegado al borde (queda fuera de pantalla)
        if self._lado == "left":
            body = QRectF(-inner, 0, w + inner - 14, h)
        else:
            body = QRectF(14, 0, w + inner - 14, h)
        g = QLinearGradient(body.left(), 0, body.right(), 0)
        g.setColorAt(0, _c(t["tab_hi"], 230))
        g.setColorAt(0.5, _c(t["tab"], 200))
        g.setColorAt(1, _c(t["tab_lo"], 230))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(body, 16, 16)
        # protuberancia con chevron en el borde interior
        cy = h / 2
        px = body.right() if self._lado == "left" else body.left()
        dirn = 1 if self._lado == "left" else -1
        notch = QPolygonF([QPointF(px, cy - 26), QPointF(px + 14 * dirn, cy - 12),
                           QPointF(px + 14 * dirn, cy + 12), QPointF(px, cy + 26)])
        p.setBrush(_c(t["tab"], 220))
        p.drawPolygon(notch)
        p.setPen(QPen(_c(t["borde_ext"], 160), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        # orbe superior
        orb_paint(p, QRectF(w / 2 - 20 + (-6 if self._lado == "left" else 6), 14, 40, 40), t["orb"])
        # texto rotado centrado
        p.save()
        p.translate(w / 2 + (-6 if self._lado == "left" else 6), h / 2)
        p.rotate(-90 if self._lado == "left" else 90)
        p.setPen(_c(t.get("tab_texto", t["texto"])))
        p.setFont(QFont("Segoe UI", 13, QFont.Bold))
        p.drawText(QRectF(-h / 2, -14, h, 28), Qt.AlignCenter, self._texto.upper())
        p.restore()
        # iconos inferiores
        bx = w / 2 + (-6 if self._lado == "left" else 6)
        icon(p, "win", bx, h - 96, 26)
        icon(p, "globe", bx, h - 56, 26)
        icon(p, "gear", bx, h - 24, 24)
        # chevron
        p.setPen(QPen(_c(t["texto"]), 2.5))
        if self._lado == "left":
            p.drawLine(QPointF(px + 4, cy - 6), QPointF(px + 10, cy))
            p.drawLine(QPointF(px + 10, cy), QPointF(px + 4, cy + 6))
        else:
            p.drawLine(QPointF(px - 4, cy - 6), QPointF(px - 10, cy))
            p.drawLine(QPointF(px - 10, cy), QPointF(px - 4, cy + 6))
        # destellos
        flare(p, body.right() - 4 if self._lado == "left" else body.left() + 4, 18, 12, t["flare"])
        flare(p, px + 10 * dirn, cy - 20, 9, t["flare"])
        flare(p, body.right() - 6 if self._lado == "left" else body.left() + 6, h - 8, 10, t["flare"])
        p.end()


class TabInferior(QWidget):
    clic = Signal()

    def __init__(self, texto, t, parent=None):
        super().__init__(parent)
        self._texto, self._t = texto, t
        self.setFixedSize(200, 46)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;")

    def mousePressEvent(self, e):
        self.clic.emit()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        body = QRectF(0, 6, w, h + 20)
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0, _c(t["tab_hi"], 235))
        g.setColorAt(0.5, _c(t["tab"], 210))
        g.setColorAt(1, _c(t["tab_lo"], 235))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(body, 14, 14)
        cap = QRectF(4, 8, w - 8, 16)
        cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        cg.setColorAt(0, QColor(255, 255, 255, 180))
        cg.setColorAt(1, QColor(255, 255, 255, 20))
        p.setBrush(cg)
        p.drawRoundedRect(cap, 8, 8)
        p.setPen(QPen(_c(t["borde_ext"], 170), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        icon(p, "chat", 34, 26, 22)
        p.setPen(_c(t.get("tab_texto", t["texto"])))
        p.setFont(QFont("Segoe UI", 12, QFont.Bold))
        p.drawText(QRectF(52, 6, w - 60, 40), Qt.AlignVCenter | Qt.AlignLeft, self._texto)
        p.end()


_ACTUAL = "Frutiger Aero"


def set_tema(nombre):
    global _ACTUAL
    _ACTUAL = nombre


def actual():
    return tok(_ACTUAL)


class BotonGel(Pill):
    def __init__(self, texto, color, parent=None, alto=28, size=11, peligro=False):
        if peligro:
            a, b = "#e08a88", "#B94A48"
        else:
            a, b = _c(color).lighter(160).name(), color
        super().__init__(texto, a, b, parent, alto, size)


def titulo_glow(texto, size=14):
    from PySide6.QtWidgets import QLabel, QGraphicsDropShadowEffect
    l = QLabel(texto)
    l.setStyleSheet(f"font-size:{size}px;font-weight:bold;background:transparent;color:{actual()['texto']};")
    ef = QGraphicsDropShadowEffect(l)
    ef.setBlurRadius(6)
    ef.setOffset(0, 0)
    ef.setColor(_c(actual()["flare"], 200))
    l.setGraphicsEffect(ef)
    return l


class TarjetaCristal(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")

    def paintEvent(self, e):
        t = actual()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        p.setPen(QPen(_c(t["borde_ext"], 153), 1))
        p.setBrush(QColor(255, 255, 255, 40 if t["claro"] else 20))
        p.drawRoundedRect(r, 10, 10)
        p.end()


def qss(nombre):
    t = tok(nombre)
    claro = t["claro"]
    fondo_ed = "rgba(255,255,255,190)" if claro else "rgba(10,20,16,190)"
    texto = t["texto"]
    return f"""
    QWidget {{ color:{texto}; font-family:'Segoe UI'; font-size:12px; background:transparent; }}
    QLabel {{ background:transparent; color:{texto}; font-size:12px; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
        background:{fondo_ed}; color:{texto}; font-size:12px;
        border:1px solid {t['borde_ext']}; border-radius:6px; padding:4px 8px;
        selection-background-color:{t['tab']};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{ border:2px solid {t['orb']}; }}
    QComboBox::drop-down {{ border:none; width:20px; }}
    QComboBox QAbstractItemView {{ background:{'#eaf6ff' if claro else '#10201a'}; color:{texto};
        selection-background-color:{t['tab']}; font-size:12px; }}
    QTextBrowser {{ background:{'rgba(255,255,255,160)' if claro else 'rgba(255,255,255,26)'};
        border:1px solid {t['borde_ext']}; border-radius:8px; font-size:12px; }}
    QSlider::groove:horizontal {{ height:6px; background:rgba(0,0,0,60); border:1px solid {t['borde_int']}; border-radius:3px; }}
    QSlider::handle:horizontal {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {t['tab_hi']},stop:1 {t['tab']});
        width:14px; height:14px; margin:-5px 0; border-radius:7px; border:1px solid {t['borde_int']}; }}
    QSlider::sub-page:horizontal {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {t['tab_hi']},stop:1 {t['tab']}); border-radius:3px; }}
    QProgressBar {{ background:rgba(0,0,0,60); border:1px solid {t['borde_int']}; border-radius:4px; height:8px; color:transparent; }}
    QProgressBar::chunk {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {t['tab_hi']},stop:0.5 {t['tab']},stop:1 {t['tab']}); border-radius:4px; }}
    QScrollArea {{ border:none; background:transparent; }}
    QScrollBar:vertical {{ background:transparent; width:6px; }}
    QScrollBar::handle:vertical {{ background:{t['borde_ext']}; border-radius:3px; min-height:24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
    QScrollBar:horizontal {{ background:transparent; height:6px; }}
    QScrollBar::handle:horizontal {{ background:{t['borde_ext']}; border-radius:3px; min-width:24px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width:0; }}
    QCheckBox, QRadioButton {{ color:{texto}; background:transparent; font-size:12px; }}
    QToolTip {{ background:{'#eaf6ff' if claro else '#10201a'}; color:{texto}; border:1px solid {t['borde_ext']}; font-size:11px; }}
    """