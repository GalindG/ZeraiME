"""Ventana base flotante: frameless, translúcida, acrílico y esquinas reales.

El fondo es transparente (deja ver el acrílico DWM). NO se pinta un rectángulo
redondeado propio como fondo: el recorte redondeado real lo hace SetWindowRgn +
DWMWCP_ROUND sobre la ventana completa (incluido el blur).
"""

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (QPainter, QColor, QLinearGradient, QRadialGradient,
                           QPainterPath, QPen)
from PySide6.QtWidgets import QWidget, QVBoxLayout, QApplication

from view_qt import acrilico_qt
from view_qt.temas_qt import aero


class VentanaAero(QWidget):
    def __init__(self, tema, parent=None, stays_on_top=True):
        super().__init__(parent)
        self.tema = tema
        self._drag_pos = None
        flags = Qt.FramelessWindowHint | Qt.Tool
        if stays_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(12, 12, 12, 12)
        self.raiz.setSpacing(6)

    def showEvent(self, e):
        super().showEvent(e)
        acrilico_qt.preparar_nativa(self, self.tema.get("claro", False))
        acrilico_qt.modo_oscuro(self, not self.tema.get("claro", False))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        acrilico_qt.redondear_region(self, self.tema.get("radio", 14))

    def set_tema(self, tema):
        self.tema = tema
        acrilico_qt.redondear_region(self, tema.get("radio", 14))
        self.update()

    def paintEvent(self, e):
        a = aero(self.tema)
        r = self.rect()
        radio = self.tema.get("radio", 14)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        # Cristal: degradado vertical sutil sobre el acrílico.
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(*a["vidrio_top"]))
        g.setColorAt(1, QColor(*a["vidrio_bot"]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRect(r)
        # Reflejo de cristal: elipse grande recortada en la mitad superior.
        clip = QPainterPath()
        clip.addRect(QRectF(r))
        p.setClipPath(clip)
        ell = QRectF(r.x() - r.width() * 0.2, r.y() - r.height() * 0.55,
                     r.width() * 1.4, r.height() * 1.1)
        rg = QLinearGradient(ell.topLeft(), ell.bottomLeft())
        rg.setColorAt(0, QColor(*a["reflejo"]))
        rg.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(rg)
        p.drawEllipse(ell)
        p.setClipping(False)
        # Burbujas/orbes estáticos de ambiente (opacidad baja).
        for cx, cy, rad in ((r.width() * 0.9, r.height() * 0.12, 26),
                            (r.width() * 0.08, r.height() * 0.85, 18),
                            (r.width() * 0.85, r.height() * 0.9, 12)):
            bg = QRadialGradient(cx, cy, rad)
            bg.setColorAt(0, QColor(255, 255, 255, min(255, a["burbuja"][3] + 30)))
            bg.setColorAt(0.7, QColor(*a["burbuja"]))
            bg.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(bg)
            p.drawEllipse(QPointF(cx, cy), rad, rad)
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawEllipse(QPointF(cx - rad * 0.3, cy - rad * 0.3), rad * 0.18, rad * 0.18)
        # Borde doble: exterior blanco 70% + interior azul oscuro 25%.
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(*a["borde_ext"]), 1))
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), radio, radio)
        p.setPen(QPen(QColor(*a["borde_int"]), 1))
        p.drawRoundedRect(QRectF(r).adjusted(1.5, 1.5, -1.5, -1.5), radio - 1, radio - 1)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self.windowHandle()
            if wh is not None:
                try:
                    wh.startSystemMove()
                    return
                except Exception:
                    pass
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)