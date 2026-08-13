import os
import tkinter as tk
from PIL import Image, ImageTk
from math import hypot
from utils.paths_utils import get_appdata_dir

APPDATA_DIR = get_appdata_dir()
RUTA_AVATARES_DIR = os.path.join(APPDATA_DIR, "Avatares")

ARCHIVO_CUERPO = "cuerpo.png"
ARCHIVO_FONDO_OJOS = "fondo_ojos.png"
ARCHIVO_BOCA_ABIERTA = "boca_abierta.png"

TAMANO_AVATAR = 220
PROFUNDIDAD_TASKBAR_PX = 5
RADIO_MOVIMIENTO_PUPILA = 9
DISTANCIA_MIRADA_MAX_PX = 500
INTERVALO_PARPADEO_BOCA_MS = 160
INTERVALO_ANIMACION_PUPILA_MS = 16
FACTOR_SUAVIZADO_PUPILA = 0.25

# Asimetria vertical de la pupila: evita el "efecto zombie" (mostrar
# demasiado blanco del ojo) cuando el cursor esta muy arriba en pantalla.
# Mirar hacia abajo usa el radio completo; mirar hacia arriba se recorta.
FACTOR_PUPILA_ARRIBA = 0.20
FACTOR_PUPILA_ABAJO = 1.0

# Cuerpo: traslacion sutil hacia el cursor ("lean" de escritorio, no
# deformacion). El recorrido vertical es menor que el horizontal porque
# se ve mas natural para un personaje sentado/flotante.
RADIO_MOVIMIENTO_CUERPO_PX = 5
DISTANCIA_INCLINACION_MAX_PX = 700
FACTOR_SUAVIZADO_CUERPO = 0.12
FACTOR_VERTICAL_CUERPO = 0.0

# Cuerpo: inclinacion angular (roll), dominada por el eje horizontal del
# cursor. Se pre-renderiza en pasos discretos (cache) para no llamar a
# PIL en el loop de 60fps: rotar es caro, un dict.get() no.
ANGULO_INCLINACION_MAX_GRADOS = 2
PASO_ANGULO_CACHE_GRADOS = 1
FACTOR_SUAVIZADO_ANGULO = 0.10

# El pivote de rotacion NO va en el centro geometrico de la imagen: con
# arte a sangre completa (pelo/cuerpo llegando a los bordes del PNG),
# rotar desde el centro hace que las puntas del pelo barran un arco
# enorme y se lea como "una imagen girando" en vez de una cabeza que se
# inclina. Bajando el pivote hacia el pecho/hombros, la parte de arriba
# (cabeza, pelo) se inclina colgando de ese punto, con mucho menos
# recorrido en los bordes -- se lee como "lean", no como "spin".
PIVOTE_ROTACION_Y_FACTOR = 0.82

# Bobbing al hablar: resorte amortiguado disparado por cada apertura de
# boca (comparte timer con _paso_boca). No es un seno ciclico: si dejan
# de llegar impulsos, se apaga solo en unos pocos frames.
IMPULSO_BOBBING_PX = 1.0
RIGIDEZ_BOBBING = 0.32
AMORTIGUACION_BOBBING = 0.72

COLOR_TRANSPARENTE_AVATAR = "#020103"

# ============================================================================
# CATÁLOGO DE AVATARES
# ============================================================================
def listar_avatares() -> list:
    if not os.path.isdir(RUTA_AVATARES_DIR):
        return []
    resultado = []
    for nombre in sorted(os.listdir(RUTA_AVATARES_DIR)):
        carpeta = os.path.join(RUTA_AVATARES_DIR, nombre)
        if os.path.isdir(carpeta) and os.path.exists(os.path.join(carpeta, ARCHIVO_CUERPO)):
            resultado.append(nombre)
    return resultado

def ruta_carpeta_avatar(nombre_avatar: str) -> str:
    return os.path.join(RUTA_AVATARES_DIR, nombre_avatar)

# ============================================================================
# VENTANA DEL AVATAR
# ============================================================================
class VentanaAvatar:
    def __init__(self, root, nombre_avatar: str, x_inicial: int, y_inicial: int):
        self.root = root
        self.nombre_avatar = None
        self._tamano = root.esc(TAMANO_AVATAR)
        self._radio_pupila = root.esc(RADIO_MOVIMIENTO_PUPILA)
        self._distancia_max = root.esc(DISTANCIA_MIRADA_MAX_PX)

        self._radio_cuerpo = root.esc(RADIO_MOVIMIENTO_CUERPO_PX)
        self._distancia_inclinacion_max = root.esc(DISTANCIA_INCLINACION_MAX_PX)
        self._impulso_bobbing = root.esc(IMPULSO_BOBBING_PX)
        self._profundidad_taskbar = root.esc(PROFUNDIDAD_TASKBAR_PX)

        # Pivote de rotacion compartido por cuerpo y fondo_ojos: al usar
        # el mismo punto para ambas capas, se rotan "pegadas" sin
        # importar donde este el pivote (ver nota junto a la constante).
        self._pivote_rotacion = (self._tamano / 2, self._tamano * PIVOTE_ROTACION_Y_FACTOR)

        self._hablando = False
        self._boca_abierta_actual = False
        self._after_boca = None
        self._visible = True

        # Caches de rotacion pre-renderizada por capa (angulo_int -> PhotoImage).
        # Se generan una sola vez por avatar en cambiar_avatar(), nunca en
        # el loop de animacion.
        self._cache_cuerpo = {}
        self._cache_fondo_ojos = {}
        self._cache_boca = {}
        self._img_pupilas = None  # las pupilas no rotan (ver nota de diseño abajo)

        # Mirada (pupilas)
        self._offset_pupila_x = 0.0
        self._offset_pupila_y = 0.0
        self._objetivo_pupila_x = 0.0
        self._objetivo_pupila_y = 0.0

        # Traslacion del cuerpo (lean)
        self._offset_cuerpo_x = 0.0
        self._offset_cuerpo_y = 0.0
        self._objetivo_cuerpo_x = 0.0
        self._objetivo_cuerpo_y = 0.0

        # Inclinacion angular del cuerpo (roll)
        self._angulo_actual = 0.0
        self._angulo_objetivo = 0.0

        # Bobbing (resorte amortiguado) al hablar
        self._offset_bobbing_y = 0.0
        self._velocidad_bobbing = 0.0

        self._after_animacion = None

        # 1. Crear ventana pura en Tkinter
        self.ventana = tk.Toplevel(root)
        self.ventana.withdraw()
        self.ventana.overrideredirect(True)
        self.ventana.geometry(f"{self._tamano}x{self._tamano}+{x_inicial}+{y_inicial}")

        # 2. Reforzar el Topmost con Win32
        self.ventana.update_idletasks()
        hwnd = self.ventana.winfo_id()

        from view.app_window import _forzar_topmost_real
        _forzar_topmost_real(hwnd)

        # 3. Aplicar propiedades de Transparencia nativas
        self.ventana.configure(bg=COLOR_TRANSPARENTE_AVATAR)
        self.ventana.attributes("-transparentcolor", COLOR_TRANSPARENTE_AVATAR)
        self.ventana.attributes("-topmost", True)

        # 4. CREAR UN ÚNICO CANVAS (La clave para superponer PNGs transparentes)
        self.canvas = tk.Canvas(
            self.ventana, width=self._tamano, height=self._tamano,
            bg=COLOR_TRANSPARENTE_AVATAR, bd=0, highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        # 5. Crear los items de imagen en el orden correcto (de abajo hacia arriba)
        self.id_fondo_ojos = self.canvas.create_image(0, 0, anchor="nw")
        self.id_pupilas = self.canvas.create_image(0, 0, anchor="nw")
        self.id_cuerpo = self.canvas.create_image(0, 0, anchor="nw")
        self.id_boca = self.canvas.create_image(0, 0, anchor="nw")

        # 6. Eventos de arrastre aplicados al Canvas
        self._arrastre = {"x0": 0, "y0": 0, "v_x0": 0, "v_y0": 0}
        self.canvas.bind("<Button-1>", self._iniciar_arrastre)
        self.canvas.bind("<B1-Motion>", self._arrastrar)

        # 7. Mostrar y cargar
        self.ventana.deiconify()
        self.cambiar_avatar(nombre_avatar)
        self._animar_avatar()

    def _actualizar_capa_canvas(self, item_id, imagen):
        """Helper para actualizar una capa del canvas o esconderla si no hay imagen."""
        if imagen:
            self.canvas.itemconfig(item_id, image=imagen, state="normal")
        else:
            self.canvas.itemconfig(item_id, state="hidden")

    def cambiar_avatar(self, nombre_avatar: str):
        self.nombre_avatar = nombre_avatar
        carpeta = ruta_carpeta_avatar(nombre_avatar) if nombre_avatar else None
        print(f"[Avatar] Cambiando a '{nombre_avatar}' -> carpeta: {carpeta}")

        if not carpeta or not os.path.isdir(carpeta):
            print(f"[Avatar] ¡La carpeta no existe o no es un directorio! {carpeta}")
            self._cache_cuerpo = {}
            self._cache_fondo_ojos = {}
            self._cache_boca = {}
            self._img_pupilas = None

            self._actualizar_capa_canvas(self.id_cuerpo, None)
            self._actualizar_capa_canvas(self.id_fondo_ojos, None)
            self._actualizar_capa_canvas(self.id_pupilas, None)
            self._actualizar_capa_canvas(self.id_boca, None)
            return

        # Capas rigidas (rotan juntas): se pre-renderiza el abanico de
        # angulos una sola vez aqui, NO en el loop de 60fps.
        self._cache_cuerpo = self._generar_cache_rotaciones(carpeta, ARCHIVO_CUERPO)
        self._actualizar_capa_canvas(self.id_cuerpo, self._cache_cuerpo.get(0))

        self._cache_fondo_ojos = self._generar_cache_rotaciones(carpeta, ARCHIVO_FONDO_OJOS)
        self._actualizar_capa_canvas(self.id_fondo_ojos, self._cache_fondo_ojos.get(0))

        self._cache_boca = self._generar_cache_rotaciones(carpeta, ARCHIVO_BOCA_ABIERTA)

        # Las pupilas no rotan: a este angulo maximo (pocos grados) el
        # desfase visual contra la cuenca del ojo es imperceptible, y
        # evita tener que recalcular su offset de mirada contra un ojo
        # rotado. Simplificacion deliberada, no un descuido.
        self._img_pupilas = self._cargar(carpeta, "pupilas.png")
        self._actualizar_capa_canvas(self.id_pupilas, self._img_pupilas)

        # Reset de todos los sistemas de movimiento al cambiar de avatar
        self._offset_pupila_x = self._offset_pupila_y = 0.0
        self._objetivo_pupila_x = self._objetivo_pupila_y = 0.0
        self._offset_cuerpo_x = self._offset_cuerpo_y = 0.0
        self._objetivo_cuerpo_x = self._objetivo_cuerpo_y = 0.0
        self._angulo_actual = self._angulo_objetivo = 0.0
        self._offset_bobbing_y = 0.0
        self._velocidad_bobbing = 0.0

        self.canvas.coords(self.id_pupilas, 0, 0)
        self.canvas.coords(self.id_cuerpo, 0, 0)
        self.canvas.coords(self.id_fondo_ojos, 0, 0)
        self.canvas.coords(self.id_boca, 0, 0)

        self._boca_abierta_actual = False
        self._refrescar_capa_boca()

    def _cargar(self, carpeta: str, archivo: str):
        ruta = os.path.join(carpeta, archivo)
        if not os.path.exists(ruta):
            print(f"[Avatar] No existe: {ruta}")
            return None
        try:
            img = Image.open(ruta).convert("RGBA")
            img = img.resize((self._tamano, self._tamano), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception as e:
            print(f"[Avatar] Error al abrir '{ruta}': {e}")
            return None

    def _generar_cache_rotaciones(self, carpeta: str, archivo: str) -> dict:
        """Genera {angulo_entero: PhotoImage} pre-rotado en pasos de
        PASO_ANGULO_CACHE_GRADOS. Se llama una vez por avatar (no por
        frame): el costo de PIL se paga al cargar, no en el loop de 60fps.
        fillcolor transparente explicito para evitar el borde oscuro que
        PIL puede dejar en RGBA al rotar con resample bicubico."""
        ruta = os.path.join(carpeta, archivo)
        if not os.path.exists(ruta):
            print(f"[Avatar] No existe: {ruta}")
            return {}
        try:
            base = Image.open(ruta).convert("RGBA").resize(
                (self._tamano, self._tamano), Image.Resampling.LANCZOS
            )
        except Exception as e:
            print(f"[Avatar] Error al abrir '{ruta}': {e}")
            return {}

        cache = {}
        for angulo in range(
                -ANGULO_INCLINACION_MAX_GRADOS,
                ANGULO_INCLINACION_MAX_GRADOS + 1,
                PASO_ANGULO_CACHE_GRADOS,
        ):
            rotada = base.rotate(
                angulo, resample=Image.Resampling.BICUBIC,
                expand=False, fillcolor=(0, 0, 0, 0),
                center=self._pivote_rotacion,
            )
            cache[angulo] = ImageTk.PhotoImage(rotada)
        return cache

    def _angulo_cacheado(self, angulo_float: float) -> int:
        angulo = int(round(angulo_float / PASO_ANGULO_CACHE_GRADOS)) * PASO_ANGULO_CACHE_GRADOS
        return max(-ANGULO_INCLINACION_MAX_GRADOS, min(ANGULO_INCLINACION_MAX_GRADOS, angulo))

    def actualizar_mirada(self, cursor_x: int, cursor_y: int):
        """Calcula, a partir de la misma posicion de cursor, el objetivo
        de las pupilas Y el objetivo de traslacion/inclinacion del cuerpo.
        Ya no depende de que exista pupilas.png: el cuerpo debe poder
        inclinarse aunque el avatar no tenga capa de pupilas."""
        cx = self.ventana.winfo_x() + self._tamano // 2
        cy = self.ventana.winfo_y() + self._tamano // 2
        dx, dy = cursor_x - cx, cursor_y - cy
        distancia = hypot(dx, dy)

        if distancia == 0:
            self._objetivo_pupila_x = self._objetivo_pupila_y = 0.0
            self._objetivo_cuerpo_x = self._objetivo_cuerpo_y = 0.0
            self._angulo_objetivo = 0.0
            return

        dir_x, dir_y = dx / distancia, dy / distancia

        # --- Pupilas: radio vertical asimetrico para evitar el "efecto
        # zombie" cuando el cursor esta muy arriba ---
        if self._img_pupilas is not None:
            factor_pupila = min(distancia, self._distancia_max) / self._distancia_max
            radio_y = self._radio_pupila * (FACTOR_PUPILA_ARRIBA if dy < 0 else FACTOR_PUPILA_ABAJO)
            self._objetivo_pupila_x = dir_x * factor_pupila * self._radio_pupila
            self._objetivo_pupila_y = dir_y * factor_pupila * radio_y
        else:
            self._objetivo_pupila_x = self._objetivo_pupila_y = 0.0

        # --- Cuerpo: traslacion sutil (lean), menos recorrido vertical ---
        factor_cuerpo = min(distancia, self._distancia_inclinacion_max) / self._distancia_inclinacion_max
        self._objetivo_cuerpo_x = dir_x * factor_cuerpo * self._radio_cuerpo
        self._objetivo_cuerpo_y = dir_y * factor_cuerpo * self._radio_cuerpo * FACTOR_VERTICAL_CUERPO

        # --- Cuerpo: angulo (roll), dominado por el eje horizontal ---
        # PIL.rotate() usa positivo = sentido antihorario. Si el cursor
        # esta a la derecha (dx > 0) queremos que la cabeza se incline
        # HACIA la derecha (sentido horario), asi que se invierte el
        # signo aqui -- si no, el avatar se aleja del cursor en vez de
        # acercarse a el.
        proporcion_x = max(-1.0, min(1.0, dx / self._distancia_inclinacion_max))
        self._angulo_objetivo = -proporcion_x * ANGULO_INCLINACION_MAX_GRADOS

    def _animar_avatar(self):
        """Unico loop de 16ms que gobierna los 4 sistemas de movimiento:
        pupilas, traslacion de cuerpo, angulo de inclinacion y bobbing.
        Todo se aplica en el mismo tick para que las capas nunca se
        desincronicen entre si."""
        # Suavizado (lerp) de cada sistema hacia su objetivo
        self._offset_pupila_x += (self._objetivo_pupila_x - self._offset_pupila_x) * FACTOR_SUAVIZADO_PUPILA
        self._offset_pupila_y += (self._objetivo_pupila_y - self._offset_pupila_y) * FACTOR_SUAVIZADO_PUPILA

        self._offset_cuerpo_x += (self._objetivo_cuerpo_x - self._offset_cuerpo_x) * FACTOR_SUAVIZADO_CUERPO
        self._offset_cuerpo_y += (self._objetivo_cuerpo_y - self._offset_cuerpo_y) * FACTOR_SUAVIZADO_CUERPO

        self._angulo_actual += (self._angulo_objetivo - self._angulo_actual) * FACTOR_SUAVIZADO_ANGULO

        # Bobbing: integrador de resorte amortiguado. Sin impulsos nuevos
        # (boca cerrada / avatar callado), offset_bobbing_y converge a 0
        # solo, sin necesidad de resetearlo a mano.
        fuerza = -RIGIDEZ_BOBBING * self._offset_bobbing_y
        self._velocidad_bobbing = (self._velocidad_bobbing + fuerza) * AMORTIGUACION_BOBBING
        self._offset_bobbing_y += self._velocidad_bobbing

        total_offset_x = self._offset_cuerpo_x
        total_offset_y = self._offset_cuerpo_y + self._offset_bobbing_y

        angulo_cache = self._angulo_cacheado(self._angulo_actual)

        # Cuerpo y fondo de ojos: misma imagen rotada, misma posicion.
        if self._cache_cuerpo:
            self.canvas.itemconfig(self.id_cuerpo, image=self._cache_cuerpo[angulo_cache])
        self.canvas.coords(self.id_cuerpo, total_offset_x, total_offset_y)

        if self._cache_fondo_ojos:
            self.canvas.itemconfig(self.id_fondo_ojos, image=self._cache_fondo_ojos[angulo_cache])
        self.canvas.coords(self.id_fondo_ojos, total_offset_x, total_offset_y)

        # Pupilas: heredan el offset de cuerpo y le suman su propio
        # offset de mirada. Asi nunca "flotan" respecto a la cara.
        if self._img_pupilas is not None:
            self.canvas.coords(
                self.id_pupilas,
                total_offset_x + self._offset_pupila_x,
                total_offset_y + self._offset_pupila_y,
                )

        # Boca: se refresca la imagen (angulo) en CADA frame mientras esta
        # visible, no solo al alternar en _paso_boca -- si no, se quedaria
        # con el angulo congelado del instante en que se abrio y se vería
        # desalineada del resto de la cara mientras el cuerpo sigue
        # inclinandose.
        if self._boca_abierta_actual and self._cache_boca:
            self.canvas.itemconfig(self.id_boca, image=self._cache_boca[angulo_cache])
        self.canvas.coords(self.id_boca, total_offset_x, total_offset_y)

        self._after_animacion = self.ventana.after(INTERVALO_ANIMACION_PUPILA_MS, self._animar_avatar)

    def hablar_iniciar(self):
        if self._hablando or not self._cache_boca:
            return
        self._hablando = True
        self._paso_boca()

    def hablar_detener(self):
        self._hablando = False
        if self._after_boca is not None:
            try:
                self.ventana.after_cancel(self._after_boca)
            except Exception:
                pass
            self._after_boca = None
        self._boca_abierta_actual = False
        self._refrescar_capa_boca()
        # El bobbing NO se resetea a mano aqui: el resorte ya en marcha
        # se apaga solo en unos pocos frames, dando un "aterrizaje" suave
        # en vez de un corte seco al terminar de hablar.

    def _paso_boca(self):
        if not self._hablando:
            return
        self._boca_abierta_actual = not self._boca_abierta_actual
        if self._boca_abierta_actual:
            # Impulso del resorte de bobbing en cada apertura de boca:
            # el cuerpo "rebota" al ritmo real del habla, no a un seno fijo.
            self._velocidad_bobbing -= self._impulso_bobbing
        self._refrescar_capa_boca()
        self._after_boca = self.ventana.after(INTERVALO_PARPADEO_BOCA_MS, self._paso_boca)

    def _refrescar_capa_boca(self):
        """Solo controla visibilidad (normal/hidden). La imagen (angulo
        rotado) la actualiza _animar_avatar en cada frame mientras esta
        visible -- ver comentario ahi."""
        if self._boca_abierta_actual and self._cache_boca:
            self.canvas.itemconfig(self.id_boca, state="normal")
        else:
            self.canvas.itemconfig(self.id_boca, state="hidden")

    def set_visible(self, visible: bool):
        self._visible = visible
        if visible:
            self.ventana.deiconify()
        else:
            self.ventana.withdraw()

    def es_visible(self) -> bool:
        return self._visible

    def _iniciar_arrastre(self, event):
        self._arrastre["x0"] = event.x_root
        self._arrastre["y0"] = event.y_root
        self._arrastre["v_x0"] = self.ventana.winfo_x()
        self._arrastre["v_y0"] = self.ventana.winfo_y()

    def _arrastrar(self, event):
        dx = event.x_root - self._arrastre["x0"]
        nuevo_x = self._arrastre["v_x0"] + dx

        ancho_pantalla = self.root._ancho_pantalla
        alto_pantalla = self.root._alto_pantalla
        nuevo_x = max(0, min(nuevo_x, ancho_pantalla - self._tamano))
        nuevo_y = alto_pantalla - self._tamano + self._profundidad_taskbar

        self.ventana.geometry(f"{self._tamano}x{self._tamano}+{nuevo_x}+{nuevo_y}")