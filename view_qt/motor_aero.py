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
                           QPen, QFont, QFontMetrics, QPainterPath, QPolygonF, QCursor)
from PySide6.QtWidgets import QWidget, QPushButton, QToolTip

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
    "Aero Dark Orange": dict(
        tab="#d9731f", tab_hi="#ffc07a", tab_lo="#7a3a08", orb="#f0902e",
        master_a="#242329", master_b="#111218", pill_a="#734322", pill_b="#ba5919",
        texto="#fdeee2", tab_texto="#ffffff", borde_ext="#ffd2a8", borde_int="#3a1a08",
        flare="#ffe0c4", vidrio=(27, 26, 31), claro=False),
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
    fuente = QFont("Segoe UI")
    fuente.setBold(True)
    fuente.setPixelSize(size)
    p.setFont(fuente)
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

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.toolTip():
            QToolTip.showText(QCursor.pos(), self.toolTip(), self, self.rect())

    def leaveEvent(self, e):
        QToolTip.hideText()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        est = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        orb_paint(p, r, self._color, est)
        icon(p, self._kind, r.center().x(), r.center().y(), r.width() * 0.5)
        p.end()


class Pill(QPushButton):
    def __init__(self, texto, a, b, parent=None, alto=23, size=11):
        super().__init__(texto, parent)
        self._a, self._b, self._size = a, b, size
        self.setFixedHeight(alto)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;border:none;")

    def sizeHint(self):
        fuente = QFont("Segoe UI")
        fuente.setBold(True)
        fuente.setPixelSize(self._size)
        return QSize(QFontMetrics(fuente).horizontalAdvance(self.text()) + 16, self.height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.toolTip():
            QToolTip.showText(QCursor.pos(), self.toolTip(), self, self.rect())

    def leaveEvent(self, e):
        QToolTip.hideText()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        est = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        pill_paint(p, r, self._a, self._b, self.text(), est, self._size)
        p.end()


def material(t):
    # Las paletas antiguas usan el acento saturado como vidrio.
    r, g, b = t["vidrio"]
    if max(r, g, b) - min(r, g, b) <= 42:
        return r, g, b
    base = (237, 242, 249) if t["claro"] else (19, 22, 29)
    return tuple(round(.91 * n + .09 * c) for n, c in zip(base, (r, g, b)))


def contraste(fondo, texto):
    def luminancia(color):
        c = QColor(color)
        rgb = [c.redF(), c.greenF(), c.blueF()]
        return sum(w * (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4)
                   for w, x in zip((.2126, .7152, .0722), rgb))
    a, b = luminancia(fondo), luminancia(texto)
    if (max(a, b) + .05) >= 4.5 * (min(a, b) + .05):
        return texto
    return "#ffffff" if a < .179 else "#08090b"


def glass_panel(p, rect, t, radio=RADIO_VENTANA, vidrio=None, transparencia=.5):
    """Cristal: tinte translúcido + degradado + reflejo + borde doble + destellos."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    v = vidrio or material(t)
    alpha = round(240 - 105 * max(0, min(transparencia, 1)))
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0, QColor(*v, alpha))
    g.setColorAt(0.5, QColor(*v, alpha - 20))
    g.setColorAt(1, QColor(*v, alpha + 9))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(rect, radio, radio)
    luz = QRadialGradient(rect.topRight(), max(rect.width(), rect.height()) * .82)
    luz.setColorAt(0, _c(t["tab"], 72))
    luz.setColorAt(.52, _c(t["tab"], 21))
    luz.setColorAt(1, _c(t["tab"], 0))
    p.setBrush(luz)
    p.drawRoundedRect(rect, radio, radio)
    clip = QPainterPath(); clip.addRoundedRect(rect, radio, radio)
    p.setClipPath(clip)
    ell = QRectF(rect.x() - rect.width() * 0.25, rect.y() - rect.height() * 0.6,
                 rect.width() * 1.5, rect.height() * 1.15)
    rg = QLinearGradient(ell.topLeft(), ell.bottomLeft())
    rg.setColorAt(0, QColor(255, 255, 255, 45))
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
    """Pestaña de cristal con orbe, texto rotado y chevron."""

    clic = Signal()

    def __init__(self, texto, lado, t, parent=None, alto=156):
        super().__init__(parent)
        self._texto, self._lado, self._t = texto, lado, t
        self._alto = alto
        self._horizontal = False
        self.setFixedSize(28, alto)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;")

    def set_lado(self, lado):
        self._lado = lado if lado in ("left", "right") else "right"
        self.update()

    def set_horizontal(self, horizontal):
        self._horizontal = bool(horizontal)
        self.setFixedSize(90, 26) if self._horizontal else self.setFixedSize(28, self._alto)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clic.emit()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if self._horizontal:
            body = QRectF(0, 1, w, h + 10)
            g = QLinearGradient(body.topLeft(), body.bottomLeft())
            g.setColorAt(0, _c(t["tab_hi"], 235))
            g.setColorAt(0.5, _c(t["tab"], 210))
            g.setColorAt(1, _c(t["tab_lo"], 235))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(body, 14, 14)
            cap = QRectF(4, 3, w - 8, 8)
            cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
            cg.setColorAt(0, QColor(255, 255, 255, 180))
            cg.setColorAt(1, QColor(255, 255, 255, 20))
            p.setBrush(cg)
            p.drawRoundedRect(cap, 8, 8)
            p.setPen(QPen(_c(t["borde_ext"], 170), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
            icon(p, "chat", 20, 14, 13)
            p.setPen(_c(t.get("tab_texto", t["texto"])))
            fuente = QFont("Segoe UI")
            fuente.setBold(True)
            fuente.setPixelSize(11)
            p.setFont(fuente)
            p.drawText(QRectF(33, 1, w - 39, h - 1),
                       Qt.AlignVCenter | Qt.AlignLeft, self._texto)
            p.end()
            return
        izq = self._lado == "left"
        body = QRectF(-8 if izq else 3, 1, w + 5, h - 2)
        g = QLinearGradient(body.left(), 0, body.right(), 0)
        g.setColorAt(0, _c(t["tab_hi"], 230))
        g.setColorAt(0.5, _c(t["tab"], 200))
        g.setColorAt(1, _c(t["tab_lo"], 230))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(body, 9, 9)
        p.setPen(QPen(_c(t["borde_ext"], 160), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        centro = w / 2 + (-1 if izq else 1)
        orb_paint(p, QRectF(centro - 7, 10, 14, 14), t["orb"])
        p.save()
        p.translate(centro, h / 2)
        p.rotate(-90 if izq else 90)
        p.setPen(_c(t.get("tab_texto", t["texto"])))
        fuente = QFont("Segoe UI")
        fuente.setBold(True)
        fuente.setPixelSize(11)
        p.setFont(fuente)
        p.drawText(QRectF(-h / 2, -9, h, 18), Qt.AlignCenter, self._texto)
        p.restore()
        icon(p, "right" if izq else "left", centro, h - 15, 10)
        flare(p, w - 5 if izq else 5, 9, 6, t["flare"])
        p.end()


class TabInferior(QWidget):
    clic = Signal()

    def __init__(self, texto, t, parent=None):
        super().__init__(parent)
        self._texto, self._t = texto, t
        self._vertical = False
        self._lado = "right"
        self.setFixedSize(90, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background:transparent;")

    def set_vertical(self, vertical, lado="right"):
        self._vertical = bool(vertical)
        self._lado = lado if lado in ("left", "right") else "right"
        if self._vertical:
            self.setFixedSize(28, 156)
        else:
            self.setFixedSize(90, 26)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clic.emit()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if self._vertical:
            izq = self._lado == "left"
            body = QRectF(-8 if izq else 3, 1, w + 5, h - 2)
            g = QLinearGradient(body.left(), 0, body.right(), 0)
            g.setColorAt(0, _c(t["tab_hi"], 230))
            g.setColorAt(0.5, _c(t["tab"], 200))
            g.setColorAt(1, _c(t["tab_lo"], 230))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(body, 9, 9)
            p.setPen(QPen(_c(t["borde_ext"], 160), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
            centro = w / 2 + (-1 if izq else 1)
            orb_paint(p, QRectF(centro - 7, 10, 14, 14), t["orb"])
            p.save()
            p.translate(centro, h / 2)
            p.rotate(-90 if izq else 90)
            p.setPen(_c(t.get("tab_texto", t["texto"])))
            fuente = QFont("Segoe UI")
            fuente.setBold(True)
            fuente.setPixelSize(11)
            p.setFont(fuente)
            p.drawText(QRectF(-h / 2, -9, h, 18), Qt.AlignCenter, self._texto)
            p.restore()
            icon(p, "right" if izq else "left", centro, h - 15, 10)
            flare(p, w - 5 if izq else 5, 9, 6, t["flare"])
            p.end()
            return
        body = QRectF(0, 1, w, h + 10)
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0, _c(t["tab_hi"], 235))
        g.setColorAt(0.5, _c(t["tab"], 210))
        g.setColorAt(1, _c(t["tab_lo"], 235))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(body, 14, 14)
        cap = QRectF(4, 3, w - 8, 8)
        cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        cg.setColorAt(0, QColor(255, 255, 255, 180))
        cg.setColorAt(1, QColor(255, 255, 255, 20))
        p.setBrush(cg)
        p.drawRoundedRect(cap, 8, 8)
        p.setPen(QPen(_c(t["borde_ext"], 170), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        icon(p, "chat", 20, 14, 13)
        p.setPen(_c(t.get("tab_texto", t["texto"])))
        fuente = QFont("Segoe UI")
        fuente.setBold(True)
        fuente.setPixelSize(11)
        p.setFont(fuente)
        p.drawText(QRectF(33, 1, w - 39, h - 1), Qt.AlignVCenter | Qt.AlignLeft, self._texto)
        p.end()


_ACTUAL = "Frutiger Aero"


def set_tema(nombre):
    global _ACTUAL
    _ACTUAL = nombre


def actual():
    return tok(_ACTUAL)


class BotonGel(Pill):
    def __init__(self, texto, color, parent=None, alto=22, size=11, peligro=False):
        if peligro:
            a, b = "#e08a88", "#B94A48"
        else:
            a, b = _c(color).lighter(160).name(), color
        super().__init__(texto, a, b, parent, alto, size)
        self._peligro = peligro


def titulo_glow(texto, size=12):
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
    fondo_ed = "rgba(255,255,255,190)" if claro else "rgba(12,14,20,155)"
    texto = contraste(QColor(*material(t)), t["texto"])
    seleccion = contraste(t["tab"], t["tab_texto"])
    return f"""
    QWidget {{ color:{texto}; font-family:'Segoe UI'; font-size:11px; background:transparent; }}
    QDialog {{ background:{QColor(*material(t)).name()}; }}
    QLabel {{ background:transparent; color:{texto}; font-size:11px; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
        background:{fondo_ed}; color:{texto};
        border:1px solid {t['borde_ext']}; border-radius:5px; padding:2px 5px;
        selection-background-color:{t['tab']}; selection-color:{seleccion};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{ border:2px solid {t['orb']}; }}
    QComboBox::drop-down {{ border:none; width:15px; }}
    QComboBox QAbstractItemView {{ background:{'#eaf6ff' if claro else '#181a22'}; color:{texto};
        selection-background-color:{t['tab']}; selection-color:{seleccion}; }}
    QTextBrowser {{ background:{'rgba(255,255,255,160)' if claro else 'rgba(255,255,255,26)'};
        border:1px solid {t['borde_ext']}; border-radius:6px; }}
    QMenu {{ background:{'#edf7ff' if claro else '#191b22'}; padding:3px;
        border:1px solid {t['borde_ext']}; }}
    QMenu::item {{ padding:4px 16px 4px 8px; }}
    QMenu::item:selected {{ background:{t['tab']}; color:{seleccion}; }}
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
    QCheckBox, QRadioButton {{ color:{texto}; background:transparent; }}
    QToolTip {{ background:#101820; color:#ffffff; border:1px solid #7fc8ff; padding:4px 7px; font-size:11px; }}
    """
