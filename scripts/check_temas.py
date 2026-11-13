"""Abre TODAS las ventanas de ZeraiME y captura la pantalla para un tema dado.

Uso: python scripts/check_temas.py "<Tema>" <salida.png>
Sirve para monitorear legibilidad, bordes y acrílico en cada estilo.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

tema = sys.argv[1] if len(sys.argv) > 1 else "Frutiger Aero"
salida = sys.argv[2] if len(sys.argv) > 2 else "check_tema.png"

from model.config_manager import cargar_configuracion, guardar_configuracion
cfg = cargar_configuracion()
cfg["tema_interfaz"] = tema
guardar_configuracion(cfg)

import customtkinter as ctk
from view.app_window import InterfazZerai
from view.dialogo_personalizacion import DialogoPersonalizacion

app = InterfazZerai()
app.deiconify()
app.update_idletasks()
app.update()

for cajon in getattr(app, "_cajones", []):
    cajon.expandido = True
    cajon._colocar_panel(1.0)
    cajon._dibujar_pestana(True)

try:
    app.caja_rapida.mostrar()
except Exception:
    pass

try:
    dlg = DialogoPersonalizacion(app)
    dlg.update_idletasks()
except Exception:
    pass

for _ in range(20):
    app.update()
    time.sleep(0.05)

from PIL import ImageGrab
ImageGrab.grab().save(salida)
print("captured", tema, "->", salida)
os._exit(0)