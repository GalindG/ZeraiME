"""Abre el cuadro rápido y su menú en línea, mueve el mouse y captura.

Verifica que no queden botones/textos fantasma ni contenido ajeno al mover el mouse.
Uso: python scripts/check_quick.py <salida.png>
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
salida = sys.argv[1] if len(sys.argv) > 1 else "check_quick.png"

from model.config_manager import cargar_configuracion, guardar_configuracion
cfg = cargar_configuracion()
cfg["tema_interfaz"] = "Frutiger Aero"
guardar_configuracion(cfg)

from view.app_window import InterfazZerai
app = InterfazZerai()
app.deiconify()
app.update()

app.caja_rapida.mostrar()
entrada = app.caja_rapida.entrada_avatar
entrada.mostrar()
entrada.abrir_menu()
for _ in range(10):
    app.update(); time.sleep(0.05)

import pyautogui
x, y = entrada.ventana.winfo_rootx(), entrada.ventana.winfo_rooty()
pyautogui.moveTo(x + 100, y + 60); time.sleep(0.3)
entrada._abrir_menu_avanzado()
for _ in range(10):
    app.update(); time.sleep(0.05)
pyautogui.moveTo(x + 120, y + 120); time.sleep(0.3)
pyautogui.moveTo(x + 60, y + 160); time.sleep(0.3)
for _ in range(10):
    app.update(); time.sleep(0.05)

from PIL import ImageGrab
ImageGrab.grab().save(salida)
print("captured quick")
os._exit(0)