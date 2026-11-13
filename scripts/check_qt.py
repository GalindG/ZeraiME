"""Abre todas las ventanas Qt y captura por tema; mide RAM real.

Uso: python scripts/check_qt.py "<Tema>" <salida.png>
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tema = sys.argv[1] if len(sys.argv) > 1 else "Frutiger Aero"
salida = sys.argv[2] if len(sys.argv) > 2 else "check_qt.png"

from model.config_manager import cargar_configuracion, guardar_configuracion
cfg = cargar_configuracion()
cfg["tema_interfaz"] = tema
guardar_configuracion(cfg)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication(sys.argv)
from view_qt import acrilico_qt
acrilico_qt.instalar_filtro(app)
from view_qt.app_window_qt import ZeraiApp
z = ZeraiApp()
for nombre in ("general", "programas", "chat"):
    z.toggle(nombre)
z.quick_show()
z.personalizar_show()
for _ in range(15):
    app.processEvents()
    time.sleep(0.05)

import psutil
mi = psutil.Process().memory_info()
ram = mi.rss / 1e6
priv = getattr(mi, "private", 0) / 1e6
from PIL import ImageGrab
ImageGrab.grab().save(salida)
with open(salida + ".ram.txt", "w") as f:
    f.write(f"rss={ram:.1f} private={priv:.1f}")
print(f"RAM rss={ram:.1f} private={priv:.1f} tema={tema}")
os._exit(0)