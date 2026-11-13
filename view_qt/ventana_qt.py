"""Ventana base flotante: frameless, translúcida, acrílico y arrastre nativo."""

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QWidget, QVBoxLayout

from view_qt import acrilico_qt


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
        self.raiz.setContentsMargins(10, 10, 10, 10)
        self.raiz.setSpacing(6)

    def showEvent(self, e):
        super().showEvent(e)
        acrilico_qt.aplicar_acrilico(self, self.tema.get("claro", False))
        acrilico_qt.modo_oscuro(self, not self.tema.get("claro", False))

    def set_tema(self, tema):
        self.tema = tema
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.rect().adjusted(1, 1, -1, -1)
        pen = QPen(QColor(self.tema["borde"]))
        pen.setWidth(2)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, self.tema["radio"], self.tema["radio"])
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