"""Reproducción de sprites con caché de secuencias por orientación."""
from collections import OrderedDict
import time

from PIL import ImageTk

from model.avatar_assets import cargar_cuadros

LADO_DERECHA = "derecha"
LADO_IZQUIERDA = "izquierda"
UMBRAL_CAMBIO_LADO = 0.4
UMBRAL_GIRO_CABEZA = 0.5


class SpriteAvatar:
    def __init__(self, carpeta, datos, canvas, item, tamano):
        self.carpeta = carpeta
        self.datos = datos
        self.canvas = canvas
        self.item = item
        self.tamano = tamano
        self.cache = OrderedDict()
        self._bboxes = {}
        self.bbox = None
        self.lado = LADO_DERECHA
        self.accion = "reposo"
        self.ultimo = None
        self.inicio = time.monotonic()
        self.intervalo = 1 / max(1, min(5, int(datos.get("fps", 5))))
        self._cuadros("reposo")

    def _cuadros(self, accion, lado=None):
        lado = lado or self.lado
        key = "reposo" if self.datos["tipo"] == "gif" else accion
        cache_key = (key, lado)
        if cache_key not in self.cache:
            frames = cargar_cuadros(self.carpeta, self.datos, key, self.tamano,
                                    lado=lado)
            self._bboxes[cache_key] = (
                frames[0].getchannel("A").getbbox()
                or (0, 0, self.tamano, self.tamano)
            )
            self.cache[cache_key] = [
                ImageTk.PhotoImage(frame, master=self.canvas) for frame in frames
            ]
        self.cache.move_to_end(cache_key)
        while len(self.cache) > 6:
            anterior, _ = self.cache.popitem(last=False)
            self._bboxes.pop(anterior, None)
        self.bbox = self._bboxes[cache_key]
        return self.cache[cache_key]

    def gesto(self, accion):
        self.accion = accion
        self.inicio = time.monotonic()

    def actualizar(self, mirada, reducido=False, hablando=False):
        accion = "reposo" if reducido else self.accion
        if not reducido and accion == "reposo" and self.datos.get("mirada"):
            if mirada < -UMBRAL_CAMBIO_LADO:
                self.lado = LADO_IZQUIERDA
            elif mirada > UMBRAL_CAMBIO_LADO:
                self.lado = LADO_DERECHA
        cuadros = self._cuadros(accion)
        transcurrido = time.monotonic() - self.inicio
        indice = int(transcurrido / self.intervalo)
        if accion == "caminar":
            indice %= len(cuadros)
        elif accion != "reposo" and indice >= len(cuadros):
            self.gesto("hablar" if hablando else "reposo")
            return self.actualizar(mirada, reducido, hablando)
        if reducido:
            indice = min(1, len(cuadros) - 1)
        elif accion == "reposo" and self.datos.get("mirada") and len(cuadros) >= 4:
            if mirada < -UMBRAL_GIRO_CABEZA:
                indice = self.datos.get("cuadro_mirada_izquierda", 0)
            elif mirada > UMBRAL_GIRO_CABEZA:
                indice = self.datos.get("cuadro_mirada_derecha", 3)
            else:
                indice = 2 if transcurrido % 4.3 > 4.1 else 1
        imagen = cuadros[indice % len(cuadros)]
        if imagen is not self.ultimo:
            self.canvas.itemconfigure(self.item, image=imagen, state="normal")
            self.ultimo = imagen
