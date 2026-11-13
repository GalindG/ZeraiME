"""Avatar flotante PySide6: QLabel + QPixmap + QTimer (sin hilos)."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QWidget, QVBoxLayout

from model.config_manager import cargar_configuracion

RAIZ_AVATARES = Path(__file__).resolve().parents[1] / "resources" / "avatars"


class AvatarQt(QWidget):
    clic = Signal()
    doble_clic = Signal()
    clic_derecho = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setAttribute(Qt.WA_TranslucentBackground, True)
        lay.addWidget(self.label)
        self._tam = 220
        self._frames = []
        self._idx = 0
        self._hablando = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._drag = None
        self.cargar()
        self._timer.start(120)

    def cargar(self):
        cfg = cargar_configuracion()
        nombre = cfg.get("avatar_activo") or cfg.get("avatar") or "Zerai_Mini"
        carpeta = RAIZ_AVATARES / nombre
        cuerpo = carpeta / "cuerpo.png"
        if not cuerpo.is_file():
            cuerpo = RAIZ_AVATARES / "Zerai_Mini" / "cuerpo.png"
        pm = QPixmap(str(cuerpo))
        if pm.isNull():
            self.label.setText("Zerai")
            return
        self._pm = pm.scaledToHeight(self._tam, Qt.SmoothTransformation)
        self.label.setPixmap(self._pm)
        self.resize(self._pm.size())

    def escala(self, pct):
        self._tam = max(80, int(220 * pct / 100))
        self.cargar()

    def hablar_iniciar(self):
        self._hablando = True

    def hablar_detener(self):
        self._hablando = False

    def _tick(self):
        if not self.isVisible():
            return
        self._idx += 1
        dy = 2 if (self._idx % 4) < 2 else 0
        if self._hablando:
            dy = 3 if (self._idx % 2) else 0
        self.label.setContentsMargins(0, dy, 0, 0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        elif e.button() == Qt.RightButton:
            self.clic_derecho.emit()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.clic.emit()
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.doble_clic.emit()
        super().mouseDoubleClickEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        if not self._timer.isActive():
            self._timer.start(120)
        super().showEvent(e)