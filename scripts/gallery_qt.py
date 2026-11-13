"""Galería de capturas por tema y estado (Fase 5).

Uso: python scripts/gallery_qt.py [carpeta_salida]
Genera <tema>_<estado>.png para cerrado/paneles/quick/quick_mas/personalizar.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
salida = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "capturas_qt")
os.makedirs(salida, exist_ok=True)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication(sys.argv)
from view_qt import acrilico_qt
acrilico_qt.instalar_filtro(app)
from view_qt.app_window_qt import ZeraiApp
from PIL import ImageGrab
import psutil

z = ZeraiApp()


def snap(nombre):
    for _ in range(12):
        app.processEvents(); time.sleep(0.04)
    ImageGrab.grab().save(os.path.join(salida, nombre + ".png"))


for tema in ("Frutiger Aero", "Aero Dark", "Aero Violet"):
    z.aplicar_tema(tema)
    safe = tema.replace(" ", "_")
    for v, _ in z.cajones.values():
        v.hide()
    z.quick.hide(); z.personalizar.hide()
    snap(safe + "_cerrado")
    for n in ("general", "programas", "chat"):
        z.toggle(n)
    snap(safe + "_paneles")
    for v, _ in z.cajones.values():
        v.hide()
    z.quick_show()
    snap(safe + "_quick")
    z._menu_acciones(z.quick_accion)
    snap(safe + "_quick_mas")
    z._acciones.hide()
    z.quick.hide()
    z.personalizar_show()
    snap(safe + "_personalizar")
    z.personalizar.hide()

mi = psutil.Process().memory_info()
with open(os.path.join(salida, "ram.txt"), "w") as f:
    f.write(f"rss={mi.rss/1e6:.1f} private={getattr(mi,'private',0)/1e6:.1f}")
print("gallery done", salida)
os._exit(0)
