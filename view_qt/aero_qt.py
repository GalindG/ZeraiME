"""Widgets glossy Frutiger Aero con QPainter (brillos/degradados que QSS no hace)."""

import math

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import (QPainter, QColor, QLinearGradient, QRadialGradient,
                           QPen, QFont)
from PySide6.QtWidgets import QPushButton, QGraphicsDropShadowEffect

from view_qt.temas_qt import mezclar


def _sombra(widget, color="#000000", blur=14, dy=2):
    ef = QGraphicsDropShadowEffect(widget)
    ef.setBlurRadius(blur)
    ef.setOffset(0, dy)
    ef.setColor(QColor(color))
    ef.setColor(QColor(0, 0, 0, 90))
    widget.setGraphicsEffect(ef)


def _pintar_gloss(p, rect, color, radio, estado):
    base = color
    if estado == "hover":
        base = mezclar(base, "#FFFFFF", 0.12)
    elif estado == "pressed":
        base = mezclar(base, "#000000", 0.15)
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    g.setColorAt(0.0, QColor(mezclar(base, "#FFFFFF", 0.75)))
    g.setColorAt(0.45, QColor(mezclar(base, "#FFFFFF", 0.25)))
    g.setColorAt(0.5, QColor(base))
    g.setColorAt(1.0, QColor(mezclar(base, "#000000", 0.35)))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(rect, radio, radio)
    # brillo especular superior
    cap = QRectF(rect.x(), rect.y(), rect.width(), rect.height() * 0.5)
    cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
    cg.setColorAt(0, QColor(255, 255, 255, 170))
    cg.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(cg)
    p.drawRoundedRect(cap, radio, radio)
    # rim
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(mezclar(base, "#000000", 0.5)), 1))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)


class BotonGloss(QPushButton):
    def __init__(self, texto, color, parent=None, alto=28, size=11):
        super().__init__(texto, parent)
        self._color = color
        self._alto = alto
        self._size = size
        self.setFixedHeight(alto)
        self.setCursor(Qt.PointingHandCursor)
        _sombra(self)

    def set_color(self, c):
        self._color = c
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        estado = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        _pintar_gloss(p, rect, self._color, rect.height() / 2, estado)
        p.setPen(QColor("#FFFFFF"))
        f = QFont("Segoe UI", self._size, QFont.Bold)
        p.setFont(f)
        p.drawText(rect, Qt.AlignCenter, self.text())
        p.end()


class Orbe(QPushButton):
    def __init__(self, kind, color, parent=None, d=30):
        super().__init__(parent)
        self._kind = kind
        self._color = color
        self.setFixedSize(d, d)
        self.setCursor(Qt.PointingHandCursor)
        _sombra(self, blur=10, dy=1)

    def set_color(self, c):
        self._color = c
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        d = min(self.width(), self.height())
        rect = QRectF(1, 1, d - 2, d - 2)
        estado = "pressed" if self.isDown() else ("hover" if self.underMouse() else "normal")
        base = self._color
        if estado == "hover":
            base = mezclar(base, "#FFFFFF", 0.14)
        elif estado == "pressed":
            base = mezclar(base, "#000000", 0.16)
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0, QColor(mezclar(base, "#FFFFFF", 0.8)))
        g.setColorAt(0.5, QColor(base))
        g.setColorAt(1, QColor(mezclar(base, "#000000", 0.45)))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(rect)
        hl = QRadialGradient(rect.center().x(), rect.y() + rect.height() * 0.25,
                             rect.width() * 0.5)
        hl.setColorAt(0, QColor(255, 255, 255, 160))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(hl)
        p.drawEllipse(rect)
        p.setPen(QPen(QColor(mezclar(base, "#000000", 0.55)), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(rect)
        self._icono(p, rect.center(), d * 0.5)
        p.end()

    def _icono(self, p, c, s):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        k = self._kind
        if k == "left":
            p.drawPolygon([_pt(c.x() + s * .35, c.y() - s * .5), _pt(c.x() - s * .4, c.y()), _pt(c.x() + s * .35, c.y() + s * .5)])
        elif k == "right":
            p.drawPolygon([_pt(c.x() - s * .35, c.y() - s * .5), _pt(c.x() + s * .4, c.y()), _pt(c.x() - s * .35, c.y() + s * .5)])
        elif k == "close":
            pen = QPen(QColor("#FFFFFF"), max(2, s * .22))
            p.setPen(pen)
            p.drawLine(c.x() - s * .4, c.y() - s * .4, c.x() + s * .4, c.y() + s * .4)
            p.drawLine(c.x() - s * .4, c.y() + s * .4, c.x() + s * .4, c.y() - s * .4)
        elif k == "min":
            p.setPen(QPen(QColor("#FFFFFF"), max(2, s * .22)))
            p.drawLine(c.x() - s * .45, c.y(), c.x() + s * .45, c.y())
        elif k == "mic":
            p.drawRoundedRect(QRectF(c.x() - s * .18, c.y() - s * .5, s * .36, s * .6), s * .18, s * .18)
            p.setPen(QPen(QColor("#FFFFFF"), max(2, s * .14)))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(c.x() - s * .35, c.y() - s * .25, s * .7, s * .6), 0, 180 * 16)
            p.drawLine(c.x(), c.y() + s * .35, c.x(), c.y() + s * .55)
        elif k == "star":
            pts = []
            for i in range(16):
                r = s * .55 if i % 2 == 0 else s * .22
                a = math.pi * i / 8
                pts.append(_pt(c.x() + r * math.sin(a), c.y() - r * math.cos(a)))
            p.drawPolygon(pts)


def _pt(x, y):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)