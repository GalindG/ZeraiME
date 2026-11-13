"""Widgets Frutiger Aero auténticos: botones gel, orbes, tarjetas y títulos glow.

Todo con QPainter/QSS (sin imágenes pesadas ni animaciones continuas).
Los colores/valores viven en temas_qt.aero().
"""

import math

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (QPainter, QColor, QLinearGradient, QRadialGradient,
                           QPen, QFont)
from PySide6.QtWidgets import (QPushButton, QLabel, QFrame,
                               QGraphicsDropShadowEffect)

from view_qt import temas_qt
from view_qt.temas_qt import mezclar, aero

TEMA_ACTUAL = temas_qt.TEMAS["Frutiger Aero"]


def set_tema_actual(t):
    global TEMA_ACTUAL
    TEMA_ACTUAL = t


def _sombra(widget, blur=12, dy=2, color=QColor(0, 0, 0, 90)):
    ef = QGraphicsDropShadowEffect(widget)
    ef.setBlurRadius(blur)
    ef.setOffset(0, dy)
    ef.setColor(color)
    widget.setGraphicsEffect(ef)


def titulo_glow(texto, size=14):
    l = QLabel(texto)
    l.setStyleSheet(f"font-size:{size}px; font-weight:bold; background:transparent;")
    a = aero(TEMA_ACTUAL)
    ef = QGraphicsDropShadowEffect(l)
    ef.setBlurRadius(6)
    ef.setOffset(0, 0)
    ef.setColor(QColor(*a["titulo_glow"]))
    l.setGraphicsEffect(ef)
    return l


class TarjetaCristal(QFrame):
    """Sección en tarjeta de cristal propia (blanco 25%, borde blanco 60%, radio 10)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        _sombra(self, blur=10, dy=1, color=QColor(0, 0, 0, 50))

    def paintEvent(self, e):
        a = aero(TEMA_ACTUAL)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        p.setPen(QPen(QColor(*a["tarjeta_borde"]), 1))
        p.setBrush(QColor(*a["tarjeta_fondo"]))
        p.drawRoundedRect(r, 10, 10)
        p.end()


class BotonGloss(QPushButton):
    """Botón gel: degradado claro→intenso, media luna blanca, borde y sombra."""

    def __init__(self, texto, color, parent=None, alto=28, size=11, peligro=False):
        super().__init__(texto, parent)
        self._color = color
        self._peligro = peligro
        self._alto = alto
        self._size = size
        self.setFixedHeight(alto)
        self.setCursor(Qt.PointingHandCursor)
        _sombra(self, blur=8, dy=1)

    def set_color(self, c):
        self._color = c
        self.update()

    def paintEvent(self, e):
        a = aero(TEMA_ACTUAL)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -3)
        radio = rect.height() / 2
        hover = self.underMouse()
        pressed = self.isDown()
        if self._peligro:
            top, bot, borde = "#e08a88", "#B94A48", "#7a2d2c"
        else:
            top, bot, borde = a["gel_top"], a["gel_bot"], a["gel_borde"]
        if hover and not pressed:
            top = mezclar(top, "#FFFFFF", 0.2)
            bot = mezclar(bot, "#FFFFFF", 0.12)
        # resplandor exterior en hover
        if hover and not pressed:
            p.setPen(QPen(QColor(a["glow"]), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(-1.5, -1.5, 1.5, 1.5), radio + 1, radio + 1)
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        if pressed:
            g.setColorAt(0, QColor(bot))
            g.setColorAt(1, QColor(top))
        else:
            g.setColorAt(0, QColor(top))
            g.setColorAt(0.5, QColor(mezclar(top, bot, 0.5)))
            g.setColorAt(1, QColor(bot))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(rect, radio, radio)
        # media luna blanca translúcida (reflejo glossy)
        cap = QRectF(rect.x() + 2, rect.y() + 1, rect.width() - 4, rect.height() * 0.5)
        cg = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        cg.setColorAt(0, QColor(255, 255, 255, 160 if not pressed else 60))
        cg.setColorAt(1, QColor(255, 255, 255, 10))
        p.setBrush(cg)
        p.drawRoundedRect(cap, radio, radio)
        p.setPen(QPen(QColor(borde), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
        # texto blanco con sombra suave
        f = QFont("Segoe UI", self._size, QFont.Bold)
        p.setFont(f)
        p.setPen(QColor(0, 0, 0, 70))
        p.drawText(rect.adjusted(0, 1, 0, 1), Qt.AlignCenter, self.text())
        p.setPen(QColor("#FFFFFF"))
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
        base = self._color
        if self.underMouse():
            base = mezclar(base, "#FFFFFF", 0.14)
        if self.isDown():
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
            p.drawPolygon([QPointF(c.x() + s * .35, c.y() - s * .5), QPointF(c.x() - s * .4, c.y()), QPointF(c.x() + s * .35, c.y() + s * .5)])
        elif k == "right":
            p.drawPolygon([QPointF(c.x() - s * .35, c.y() - s * .5), QPointF(c.x() + s * .4, c.y()), QPointF(c.x() - s * .35, c.y() + s * .5)])
        elif k == "close":
            p.setPen(QPen(QColor("#FFFFFF"), max(2, s * .22)))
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
                ang = math.pi * i / 8
                pts.append(QPointF(c.x() + r * math.sin(ang), c.y() - r * math.cos(ang)))
            p.drawPolygon(pts)