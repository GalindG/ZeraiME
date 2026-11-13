"""Verifica esquinas redondeadas reales del acrílico sobre fondo oscuro y claro."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QVBoxLayout
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPalette

app = QApplication(sys.argv)
from view_qt import acrilico_qt, temas_qt
acrilico_qt.instalar_filtro(app)
from view_qt.ventana_qt import VentanaAero

fondo = QWidget()
fondo.setWindowFlags(Qt.FramelessWindowHint)
fondo.showFullScreen()

panel = VentanaAero(temas_qt.TEMAS["Frutiger Aero"])
panel.raiz.addWidget(QLabel("Panel de prueba de esquinas"))
panel.resize(420, 300)
panel.move(400, 300)
panel.show()

from PIL import ImageGrab


def set_fondo(color):
    pal = fondo.palette()
    pal.setColor(QPalette.Window, QColor(color))
    fondo.setPalette(pal)
    fondo.setAutoFillBackground(True)
    fondo.update()


for _ in range(10):
    app.processEvents(); time.sleep(0.05)

set_fondo("#000000")
for _ in range(10):
    app.processEvents(); time.sleep(0.05)
ImageGrab.grab().save(sys.argv[1] if len(sys.argv) > 1 else "corners_dark.png")

set_fondo("#ffffff")
for _ in range(10):
    app.processEvents(); time.sleep(0.05)
ImageGrab.grab().save((sys.argv[1] if len(sys.argv) > 1 else "corners_dark.png").replace("dark", "light"))
print("corners captured")
os._exit(0)