"""Ventana base flotante: frameless, translúcida, acrílico y esquinas reales.

Fondo transparente (deja ver el acrílico DWM). El cristal/reflejo/borde doble los
pinta motor_aero.glass_panel. Esquinas reales vía SetWindowRgn + DWMWCP_ROUND.
Al hacer clic activa el foco para que las entradas reciban teclado (fix 0.4).
"""

from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout

from view_qt import acrilico_qt, motor_aero


class VentanaAero(QWidget):
    movida = Signal()

    def __init__(self, nombre_tema="Frutiger Aero", parent=None, stays_on_top=True, tool=True):
        super().__init__(parent)
        self._nombre_tema = nombre_tema
        self._vidrio = None
        self._drag_pos = None
        flags = Qt.FramelessWindowHint | (Qt.Tool if tool else Qt.Window)
        if stays_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(7, 7, 7, 7)
        self.raiz.setSpacing(4)

    @property
    def claro(self):
        return motor_aero.tok(self._nombre_tema)["claro"]

    def showEvent(self, e):
        super().showEvent(e)
        acrilico_qt.preparar_nativa(self, self.claro)
        acrilico_qt.modo_oscuro(self, not self.claro)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        acrilico_qt.redondear_region(self, motor_aero.RADIO_VENTANA)

    def set_tema(self, nombre):
        self._nombre_tema = nombre
        if self.isVisible():
            acrilico_qt.preparar_nativa(self, self.claro)
            acrilico_qt.modo_oscuro(self, not self.claro)
        acrilico_qt.redondear_region(self, motor_aero.RADIO_VENTANA)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        motor_aero.glass_panel(p, QRectF(self.rect()).adjusted(1, 1, -1, -1),
                               motor_aero.tok(self._nombre_tema), vidrio=self._vidrio,
                               transparencia=getattr(self, "transparencia", .5))
        p.end()

    def mousePressEvent(self, e):
        self.activateWindow()
        self.raise_()
        self.setFocus()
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

    def moveEvent(self, e):
        super().moveEvent(e)
        self.movida.emit()
