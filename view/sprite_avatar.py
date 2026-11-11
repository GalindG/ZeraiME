"""Reproducción de sprites con un máximo de dos secuencias residentes."""
from collections import OrderedDict
import time

from PIL import ImageTk

from model.avatar_assets import cargar_cuadros


class SpriteAvatar:
    def __init__(self, carpeta, datos, canvas, item, tamano):
        self.carpeta = carpeta
        self.datos = datos
        self.canvas = canvas
        self.item = item
        self.tamano = tamano
        self.cache = OrderedDict()
        self.accion = "reposo"
        self.ultimo = None
        self.inicio = time.monotonic()
        self.intervalo = 1 / max(1, min(5, int(datos.get("fps", 5))))
        self._cuadros("reposo")

    def _cuadros(self, accion):
        key = "reposo" if self.datos["tipo"] == "gif" else accion
        if key not in self.cache:
            frames = cargar_cuadros(self.carpeta, self.datos, key, self.tamano)
            self.cache[key] = [ImageTk.PhotoImage(frame, master=self.canvas) for frame in frames]
        self.cache.move_to_end(key)
        while len(self.cache) > 2:
            self.cache.popitem(last=False)
        return self.cache[key]

    def gesto(self, accion):
        self.accion = accion
        self.inicio = time.monotonic()

    def actualizar(self, mirada, reducido=False, hablando=False):
        accion = "reposo" if reducido else self.accion
        cuadros = self._cuadros(accion)
        transcurrido = time.monotonic() - self.inicio
        indice = int(transcurrido / self.intervalo)
        if accion != "reposo" and indice >= len(cuadros):
            self.gesto("hablar" if hablando else "reposo")
            return self.actualizar(mirada, reducido, hablando)
        if reducido:
            indice = min(1, len(cuadros) - 1)
        elif accion == "reposo" and self.datos.get("mirada") and len(cuadros) >= 4:
            indice = 2 if transcurrido % 4.3 > 4.1 else (0 if mirada < -1 else 3 if mirada > 1 else 1)
        imagen = cuadros[indice % len(cuadros)]
        if imagen is not self.ultimo:
            self.canvas.itemconfigure(self.item, image=imagen, state="normal")
            self.ultimo = imagen
