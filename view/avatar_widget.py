import os
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageTk
from math import hypot, isfinite
from model.avatar_assets import INCLUIDO, manifest
from utils.paths_utils import get_appdata_dir
from view.sprite_avatar import SpriteAvatar, LADO_DERECHA, LADO_IZQUIERDA

APPDATA_DIR = get_appdata_dir()
RUTA_AVATARES_DIR = os.path.join(APPDATA_DIR, "Avatares")

ARCHIVO_CUERPO = "cuerpo.png"
ARCHIVO_FONDO_OJOS = "fondo_ojos.png"
ARCHIVO_BOCA_ABIERTA = "boca_abierta.png"

TAMANO_AVATAR = 220
ESCALA_AVATAR_MIN = 0.55
ESCALA_AVATAR_MAX = 1.60
PROFUNDIDAD_TASKBAR_PX = 5
RADIO_MOVIMIENTO_PUPILA = 9
DISTANCIA_MIRADA_MAX_PX = 500
INTERVALO_PARPADEO_BOCA_MS = 160
INTERVALO_ANIMACION_PUPILA_MS = 40
FACTOR_SUAVIZADO_PUPILA = 0.25

FACTOR_PUPILA_ARRIBA = 0.20
FACTOR_PUPILA_ABAJO = 1.0

RADIO_MOVIMIENTO_CUERPO_PX = 5
DISTANCIA_INCLINACION_MAX_PX = 700
FACTOR_SUAVIZADO_CUERPO = 0.12
FACTOR_VERTICAL_CUERPO = 0.0

ANGULO_INCLINACION_MAX_GRADOS = 2
PASO_ANGULO_CACHE_GRADOS = 1
FACTOR_SUAVIZADO_ANGULO = 0.10

PIVOTE_ROTACION_Y_FACTOR = 0.82

IMPULSO_BOBBING_PX = 1.0
RIGIDEZ_BOBBING = 0.32
AMORTIGUACION_BOBBING = 0.72

COLOR_TRANSPARENTE_AVATAR = "#020103"
COLOR_TRANSPARENTE_GLOBO = "#010203"

INTERVALO_VIAJE_MS = 60
PASO_VIAJE_PX = 18
PASOS_VIAJE_MIN = 6
PASOS_VIAJE_MAX = 60
MARGEN_INICIO_X = 24
MARGEN_INICIO_INFERIOR = 48


def limitar_escala_avatar(valor):
    try:
        escala = float(valor)
    except (TypeError, ValueError):
        return 1.0
    return max(ESCALA_AVATAR_MIN, min(escala, ESCALA_AVATAR_MAX)) if isfinite(escala) else 1.0


def listar_avatares() -> list:
    resultado = {INCLUIDO.name} if (INCLUIDO / "avatar.json").is_file() else set()
    for carpeta in Path(RUTA_AVATARES_DIR).glob("*"):
        if carpeta.is_dir() and any((carpeta / archivo).is_file()
                                    for archivo in (ARCHIVO_CUERPO, "avatar.json")):
            resultado.add(carpeta.name)
    return sorted(resultado)

def ruta_carpeta_avatar(nombre_avatar: str) -> str:
    if nombre_avatar == INCLUIDO.name and not (Path(RUTA_AVATARES_DIR) / nombre_avatar / "avatar.json").is_file():
        return str(INCLUIDO)
    return os.path.join(RUTA_AVATARES_DIR, nombre_avatar)

class VentanaAvatar:
    def __init__(self, root, nombre_avatar: str, x_inicial: int, y_inicial: int):
        self.root = root
        self.nombre_avatar = None
        self._tamano = root.esc(TAMANO_AVATAR * limitar_escala_avatar(root.config.get("avatar_escala")))
        self._sprite = None
        self._viaje = None
        self._mirada = 0
        self._globo = None
        self._globo_burbuja = None
        self._globo_texto = None
        self._globo_scroll = None
        self._globo_cerrar = None
        self._globo_modo = "label"
        self._globo_silenciado = False
        self._globo_timer = None
        self._radio_pupila = root.esc(RADIO_MOVIMIENTO_PUPILA)
        self._distancia_max = root.esc(DISTANCIA_MIRADA_MAX_PX)

        self._radio_cuerpo = root.esc(RADIO_MOVIMIENTO_CUERPO_PX)
        self._distancia_inclinacion_max = root.esc(DISTANCIA_INCLINACION_MAX_PX)
        self._impulso_bobbing = root.esc(IMPULSO_BOBBING_PX)
        self._profundidad_taskbar = root.esc(PROFUNDIDAD_TASKBAR_PX)

        self._pivote_rotacion = (self._tamano / 2, self._tamano * PIVOTE_ROTACION_Y_FACTOR)

        self._hablando = False
        self._boca_abierta_actual = False
        self._after_boca = None
        self._visible = True
        self._escuchando = False

        self._cache_cuerpo = {}
        self._cache_fondo_ojos = {}
        self._cache_boca = {}
        self._img_pupilas = None  

        self._offset_pupila_x = 0.0
        self._offset_pupila_y = 0.0
        self._objetivo_pupila_x = 0.0
        self._objetivo_pupila_y = 0.0

        self._offset_cuerpo_x = 0.0
        self._offset_cuerpo_y = 0.0
        self._objetivo_cuerpo_x = 0.0
        self._objetivo_cuerpo_y = 0.0

        self._angulo_actual = 0.0
        self._angulo_objetivo = 0.0

        self._offset_bobbing_y = 0.0
        self._velocidad_bobbing = 0.0

        self._after_animacion = None

        self.ventana = tk.Toplevel(root)
        self.ventana.withdraw()
        self.ventana.overrideredirect(True)
        self.ventana.geometry(f"{self._tamano}x{self._tamano}+{x_inicial}+{y_inicial}")

        self.ventana.update_idletasks()
        hwnd = self.ventana.winfo_id()

        from view.app_window import _forzar_topmost_real
        _forzar_topmost_real(hwnd)

        self.ventana.configure(bg=COLOR_TRANSPARENTE_AVATAR)
        self.ventana.attributes("-transparentcolor", COLOR_TRANSPARENTE_AVATAR)
        self.ventana.attributes("-topmost", True)

        self.canvas = tk.Canvas(
            self.ventana, width=self._tamano, height=self._tamano,
            bg=COLOR_TRANSPARENTE_AVATAR, bd=0, highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.id_fondo_ojos = self.canvas.create_image(0, 0, anchor="nw")
        self.id_pupilas = self.canvas.create_image(0, 0, anchor="nw")
        self.id_cuerpo = self.canvas.create_image(0, 0, anchor="nw")
        self.id_boca = self.canvas.create_image(0, 0, anchor="nw")

        self._arrastre = {"x0": 0, "y0": 0, "v_x0": 0, "v_y0": 0}
        self.canvas.bind("<Button-1>", self._iniciar_arrastre)
        self.canvas.bind("<B1-Motion>", self._arrastrar)
        self.canvas.bind("<ButtonRelease-1>", self._guardar_posicion)

        self.ventana.deiconify()
        self.cambiar_avatar(nombre_avatar)
        posicion = self.root.config.get("avatar_posicion")
        if isinstance(posicion, list) and len(posicion) == 2:
            self._ubicar(*posicion)
        self._animar_avatar()

    def _actualizar_capa_canvas(self, item_id, imagen):
        if imagen:
            self.canvas.itemconfig(item_id, image=imagen, state="normal")
        else:
            self.canvas.itemconfig(item_id, image="", state="hidden")

    def cambiar_avatar(self, nombre_avatar: str):
        self.nombre_avatar = nombre_avatar
        carpeta = ruta_carpeta_avatar(nombre_avatar) if nombre_avatar else None
        for item in (self.id_cuerpo, self.id_fondo_ojos, self.id_pupilas, self.id_boca):
            self._actualizar_capa_canvas(item, None)
            self.canvas.coords(item, 0, 0)
        self._sprite = None
        self._viaje = None
        self._cache_cuerpo = {}
        self._cache_fondo_ojos = {}
        self._cache_boca = {}
        self._img_pupilas = None
        print(f"[Avatar] Cambiando a '{nombre_avatar}' -> carpeta: {carpeta}")

        if not carpeta or not os.path.isdir(carpeta):
            print(f"[Avatar] ¡La carpeta no existe o no es un directorio! {carpeta}")
            return

        try:
            datos = manifest(carpeta)
            if datos:
                self._sprite = SpriteAvatar(carpeta, datos, self.canvas, self.id_cuerpo, self._tamano)
                self._sprite.actualizar(self._mirada)
                return
        except (KeyError, OSError, ValueError, TypeError) as exc:
            print(f"[Avatar] No se pudo cargar la animación: {exc}")

        self._cache_cuerpo = self._generar_cache_rotaciones(carpeta, ARCHIVO_CUERPO)
        self._actualizar_capa_canvas(self.id_cuerpo, self._cache_cuerpo.get(0))

        self._cache_fondo_ojos = self._generar_cache_rotaciones(carpeta, ARCHIVO_FONDO_OJOS)
        self._actualizar_capa_canvas(self.id_fondo_ojos, self._cache_fondo_ojos.get(0))

        self._cache_boca = self._generar_cache_rotaciones(carpeta, ARCHIVO_BOCA_ABIERTA)

        self._img_pupilas = self._cargar(carpeta, "pupilas.png")
        self._actualizar_capa_canvas(self.id_pupilas, self._img_pupilas)

        self._offset_pupila_x = self._offset_pupila_y = 0.0
        self._objetivo_pupila_x = self._objetivo_pupila_y = 0.0
        self._offset_cuerpo_x = self._offset_cuerpo_y = 0.0
        self._objetivo_cuerpo_x = self._objetivo_cuerpo_y = 0.0
        self._angulo_actual = self._angulo_objetivo = 0.0
        self._offset_bobbing_y = 0.0
        self._velocidad_bobbing = 0.0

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
        self._mirada = (cursor_x - self.ventana.winfo_rootx() - self._tamano / 2) / max(1, self._tamano / 3)
        if self._sprite or self.root.config.get("movimiento_reducido"):
            return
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

        if self._img_pupilas is not None:
            factor_pupila = min(distancia, self._distancia_max) / self._distancia_max
            radio_y = self._radio_pupila * (FACTOR_PUPILA_ARRIBA if dy < 0 else FACTOR_PUPILA_ABAJO)
            self._objetivo_pupila_x = dir_x * factor_pupila * self._radio_pupila
            self._objetivo_pupila_y = dir_y * factor_pupila * radio_y
        else:
            self._objetivo_pupila_x = self._objetivo_pupila_y = 0.0

        factor_cuerpo = min(distancia, self._distancia_inclinacion_max) / self._distancia_inclinacion_max
        self._objetivo_cuerpo_x = dir_x * factor_cuerpo * self._radio_cuerpo
        self._objetivo_cuerpo_y = dir_y * factor_cuerpo * self._radio_cuerpo * FACTOR_VERTICAL_CUERPO

        proporcion_x = max(-1.0, min(1.0, dx / self._distancia_inclinacion_max))
        self._angulo_objetivo = -proporcion_x * ANGULO_INCLINACION_MAX_GRADOS

    def _animar_avatar(self):
        self._after_animacion = None
        if not self._visible:
            return
        reducido = bool(self.root.config.get("movimiento_reducido"))
        if self._sprite:
            if reducido:
                self._viaje = None
            viajando = bool(self._viaje)
            if viajando:
                origen, destino, paso, total, accion, guardar = self._viaje
                paso += 1
                fraccion = paso / max(1, total)
                self._ubicar(
                    origen[0] + (destino[0] - origen[0]) * fraccion,
                    origen[1] + (destino[1] - origen[1]) * fraccion,
                )
                if paso >= total:
                    self._viaje = None
                    self._sprite.gesto(accion)
                    if guardar:
                        self._guardar_posicion()
                else:
                    self._viaje = (origen, destino, paso, total, accion, guardar)
            self._sprite.actualizar(self._mirada, reducido, self._hablando)
            intervalo = INTERVALO_VIAJE_MS if (viajando and self._viaje) else 200
            self._after_animacion = self.ventana.after(intervalo, self._animar_avatar)
            return
        if reducido:
            self._after_animacion = self.ventana.after(200, self._animar_avatar)
            return
        self._offset_pupila_x += (self._objetivo_pupila_x - self._offset_pupila_x) * FACTOR_SUAVIZADO_PUPILA
        self._offset_pupila_y += (self._objetivo_pupila_y - self._offset_pupila_y) * FACTOR_SUAVIZADO_PUPILA

        self._offset_cuerpo_x += (self._objetivo_cuerpo_x - self._offset_cuerpo_x) * FACTOR_SUAVIZADO_CUERPO
        self._offset_cuerpo_y += (self._objetivo_cuerpo_y - self._offset_cuerpo_y) * FACTOR_SUAVIZADO_CUERPO

        self._angulo_actual += (self._angulo_objetivo - self._angulo_actual) * FACTOR_SUAVIZADO_ANGULO

        fuerza = -RIGIDEZ_BOBBING * self._offset_bobbing_y
        self._velocidad_bobbing = (self._velocidad_bobbing + fuerza) * AMORTIGUACION_BOBBING
        self._offset_bobbing_y += self._velocidad_bobbing

        total_offset_x = self._offset_cuerpo_x
        total_offset_y = self._offset_cuerpo_y + self._offset_bobbing_y

        angulo_cache = self._angulo_cacheado(self._angulo_actual)

        if self._cache_cuerpo:
            self.canvas.itemconfig(self.id_cuerpo, image=self._cache_cuerpo[angulo_cache])
        self.canvas.coords(self.id_cuerpo, total_offset_x, total_offset_y)

        if self._cache_fondo_ojos:
            self.canvas.itemconfig(self.id_fondo_ojos, image=self._cache_fondo_ojos[angulo_cache])
        self.canvas.coords(self.id_fondo_ojos, total_offset_x, total_offset_y)

        if self._img_pupilas is not None:
            self.canvas.coords(
                self.id_pupilas,
                total_offset_x + self._offset_pupila_x,
                total_offset_y + self._offset_pupila_y,
                )

        if self._boca_abierta_actual and self._cache_boca:
            self.canvas.itemconfig(self.id_boca, image=self._cache_boca[angulo_cache])
        self.canvas.coords(self.id_boca, total_offset_x, total_offset_y)

        self._after_animacion = self.ventana.after(INTERVALO_ANIMACION_PUPILA_MS, self._animar_avatar)

    def hablar_iniciar(self):
        if self._sprite:
            self._hablando = True
            self.gesto("hablar")
            return
        if self._hablando or not self._cache_boca:
            return
        self._hablando = True
        self._paso_boca()

    def hablar_detener(self):
        self._hablando = False
        if self._sprite:
            self.gesto("reposo")
        if self._after_boca is not None:
            try:
                self.ventana.after_cancel(self._after_boca)
            except Exception:
                pass
            self._after_boca = None
        self._boca_abierta_actual = False
        self._refrescar_capa_boca()

    def _paso_boca(self):
        if not self._hablando:
            return
        self._boca_abierta_actual = not self._boca_abierta_actual
        if self._boca_abierta_actual:
            self._velocidad_bobbing -= self._impulso_bobbing
        self._refrescar_capa_boca()
        self._after_boca = self.ventana.after(INTERVALO_PARPADEO_BOCA_MS, self._paso_boca)

    def _refrescar_capa_boca(self):
        if self._boca_abierta_actual and self._cache_boca:
            self.canvas.itemconfig(self.id_boca, state="normal")
        else:
            self.canvas.itemconfig(self.id_boca, state="hidden")

    def set_visible(self, visible: bool):
        if self._visible == visible:
            return
        self._visible = visible
        if visible:
            self.ventana.deiconify()
            self._animar_avatar()
        else:
            if self._after_animacion:
                self.ventana.after_cancel(self._after_animacion)
                self._after_animacion = None
            self.ventana.withdraw()
            if self._globo:
                self._globo.withdraw()

    def gesto(self, accion, destino=None, *, guardar=False):
        if not self._sprite or self.root.config.get("movimiento_reducido"):
            return
        if destino is None:
            self._sprite.gesto(accion)
            return
        origen = (self.ventana.winfo_x(), self.ventana.winfo_y())
        destino = (int(destino[0]), int(destino[1]))
        distancia = hypot(destino[0] - origen[0], destino[1] - origen[1])
        if distancia < 1:
            self._sprite.gesto(accion)
            return
        pasos = max(PASOS_VIAJE_MIN,
                    min(PASOS_VIAJE_MAX, int(round(distancia / PASO_VIAJE_PX))))
        if destino[0] < origen[0]:
            self._sprite.lado = LADO_IZQUIERDA
        elif destino[0] > origen[0]:
            self._sprite.lado = LADO_DERECHA
        self._viaje = (origen, destino, 0, pasos, accion, guardar)
        self._sprite.gesto("caminar")

    def caminar_junto_a(self, x, y, ancho, alto, accion="abrir"):
        solape = self.root.esc(12)
        if x - self._tamano + solape >= 0:
            destino_x = x - self._tamano + solape
        else:
            destino_x = x + ancho - solape
        destino_y = y + alto - self._tamano
        destino_x = max(0, min(int(destino_x), self.root._ancho_pantalla - self._tamano))
        destino_y = max(0, min(int(destino_y), self.root._alto_pantalla - self._tamano))
        cerca = self.root.esc(6)
        if (abs(destino_x - self.ventana.winfo_x()) < cerca
                and abs(destino_y - self.ventana.winfo_y()) < cerca):
            self.gesto(accion)
        else:
            self.gesto(accion, (destino_x, destino_y))

    def _posicion_inicio(self):
        x = self.root.esc(MARGEN_INICIO_X)
        y = (self.root._alto_pantalla - self._tamano
             - self.root.esc(MARGEN_INICIO_INFERIOR))
        x = max(0, min(int(x), self.root._ancho_pantalla - self._tamano))
        y = max(0, min(int(y), self.root._alto_pantalla - self._tamano))
        return x, y

    def caminar_a(self, x, y, accion="reposo", *, guardar=False):
        x = max(0, min(int(x), self.root._ancho_pantalla - self._tamano))
        y = max(0, min(int(y), self.root._alto_pantalla - self._tamano))
        if (not self._visible or not self._sprite
                or self.root.config.get("movimiento_reducido")):
            self._ubicar(x, y)
            if guardar:
                self._guardar_posicion()
            return
        self.gesto(accion, (x, y), guardar=guardar)

    def volver_a_inicio(self):
        self.caminar_a(*self._posicion_inicio(), guardar=True)

    def acompanar(self, accion, objetivo=None):
        destino = None
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            rect = wintypes.RECT()
            if accion == "volumen":
                user32.FindWindowW.restype = wintypes.HWND
                barra = user32.FindWindowW("Shell_TrayWnd", None)
                if barra and user32.GetWindowRect(wintypes.HWND(barra), ctypes.byref(rect)):
                    destino = (rect.right - self._tamano - self.root.esc(55), rect.top - self._tamano)
            elif objetivo and user32.GetWindowRect(wintypes.HWND(objetivo.hwnd), ctypes.byref(rect)):
                y = (rect.top + rect.bottom - self._tamano) // 2
                if rect.right + self._tamano <= self.root._ancho_pantalla:
                    destino = (rect.right, y)
                elif rect.left >= self._tamano:
                    destino = (rect.left - self._tamano, y)
        self.gesto(accion, destino)

    def decir(self, texto, abrir):
        if not self._visible or self._globo_silenciado:
            return
        import customtkinter as ctk
        from view.temas import obtener_tema
        tema = obtener_tema(self.root.config)
        if self._globo is None:
            self._globo = ctk.CTkToplevel(self.ventana)
            self._globo.overrideredirect(True)
            self._globo.attributes("-topmost", True)
            self._globo.configure(fg_color=COLOR_TRANSPARENTE_GLOBO)
            self._globo.attributes("-transparentcolor", COLOR_TRANSPARENTE_GLOBO)
            self._globo_burbuja = ctk.CTkFrame(
                self._globo, fg_color=tema.acento, border_width=0,
                corner_radius=tema.radio, cursor="hand2")
            self._globo_burbuja.pack(fill="both", expand=True)
            self._globo_texto = ctk.CTkLabel(
                self._globo_burbuja, text="", fg_color="transparent",
                text_color=tema.sobre_acento, justify="left", anchor="w",
                wraplength=self.root.esc(300), cursor="hand2")
            self._globo_scroll = ctk.CTkTextbox(
                self._globo_burbuja, wrap="word", width=self.root.esc(300),
                fg_color=tema.acento, text_color=tema.sobre_acento,
                border_width=0, corner_radius=0,
                scrollbar_button_color=tema.superficie,
                scrollbar_button_hover_color=tema.borde, state="disabled")
            self._globo_cerrar = ctk.CTkButton(
                self._globo_burbuja, text="✕", width=self.root.esc(24),
                height=self.root.esc(24), corner_radius=self.root.esc(8),
                fg_color=tema.acento, hover_color=tema.superficie,
                text_color=tema.sobre_acento,
                command=lambda: self._ocultar_globo(manual=True))
            self._globo_texto.pack(fill="both", expand=True,
                                   padx=self.root.esc(12), pady=self.root.esc(8))
            self._globo_modo = "label"
            for widget in (self._globo_burbuja, self._globo_texto):
                widget.bind("<Button-1>", lambda _evento: abrir())
        self._globo.configure(fg_color=COLOR_TRANSPARENTE_GLOBO)
        self._globo_burbuja.configure(fg_color=tema.acento, corner_radius=tema.radio)
        self._globo_texto.configure(text=texto, text_color=tema.sobre_acento,
                                    wraplength=self.root.esc(300))
        self._globo.update_idletasks()
        max_alto = min(self.root.esc(420), int(self.root._alto_pantalla * 0.5))
        alto_texto = self._globo_texto.winfo_reqheight() + self.root.esc(16)
        modo = "scroll" if alto_texto > max_alto else "label"
        if modo != self._globo_modo:
            if modo == "label":
                self._globo_scroll.pack_forget()
                self._globo_texto.pack(fill="both", expand=True,
                                       padx=self.root.esc(12), pady=self.root.esc(8))
            else:
                self._globo_texto.pack_forget()
                self._globo_scroll.pack(
                    fill="both", expand=True, padx=self.root.esc(10),
                    pady=(self.root.esc(30), self.root.esc(6)))
            self._globo_modo = modo
        self._globo_cerrar.configure(
            fg_color=tema.acento, hover_color=tema.superficie,
            text_color=tema.sobre_acento)
        if modo == "scroll":
            self._globo_cerrar.place(relx=1.0, x=-self.root.esc(14),
                                     y=self.root.esc(6), anchor="ne")
            self._globo_scroll.configure(
                fg_color=tema.acento, text_color=tema.sobre_acento,
                scrollbar_button_color=tema.superficie,
                scrollbar_button_hover_color=tema.borde,
                height=max_alto - self.root.esc(36))
            self._globo_scroll.configure(state="normal")
            self._globo_scroll.delete("1.0", "end")
            self._globo_scroll.insert("1.0", texto)
            self._globo_scroll.configure(state="disabled")
            self._globo_scroll.see("end")
        else:
            self._globo_cerrar.place_forget()
        self._colocar_globo()
        self._globo.deiconify()
        self._globo.lift()
        if self._globo_timer:
            self.ventana.after_cancel(self._globo_timer)
            self._globo_timer = None
        if modo == "label":
            self._globo_timer = self.ventana.after(8000, self._ocultar_globo)

    def _ocultar_globo(self, manual=False):
        if self._globo_timer:
            try:
                self.ventana.after_cancel(self._globo_timer)
            except Exception:
                pass
            self._globo_timer = None
        if manual:
            self._globo_silenciado = True
        if self._globo is not None:
            self._globo.withdraw()

    def reiniciar_globo(self):
        self._globo_silenciado = False
        self._ocultar_globo()

    def decir_progreso(self, texto, abrir):
        limpio = (texto or "").lstrip()
        if limpio.startswith("["):
            cierre = limpio.find("]")
            if cierre == -1:
                return
            limpio = limpio[cierre + 1:].lstrip()
        if limpio:
            self.decir(limpio, abrir)

    def _colocar_globo(self):
        if self._globo is None:
            return
        self._globo.update_idletasks()
        ancho = max(self.root.esc(150), min(self.root.esc(380),
                                            self._globo_burbuja.winfo_reqwidth()))
        alto = max(self.root.esc(44), self._globo_burbuja.winfo_reqheight())
        if self._sprite is not None and getattr(self._sprite, "bbox", None):
            x0, y0, x1, _y1 = self._sprite.bbox
        else:
            margen = int(self._tamano * 0.30)
            x0, y0, x1 = margen, int(self._tamano * 0.04), self._tamano - margen
        ventana_x = self.ventana.winfo_x()
        ventana_y = self.ventana.winfo_y()
        solape = self.root.esc(8)
        if ventana_x + x1 + ancho - solape <= self.root._ancho_pantalla:
            x = ventana_x + x1 - solape
        else:
            x = ventana_x + x0 - ancho + solape
        cabeza_y = ventana_y + int(y0) + int(self._tamano * 0.18)
        y = cabeza_y - alto
        x = max(0, min(int(x), self.root._ancho_pantalla - int(ancho)))
        y = max(0, min(int(y), self.root._alto_pantalla - int(alto)))
        self._globo.geometry(f"{int(ancho)}x{int(alto)}+{x}+{y}")

    def _ubicar(self, x, y):
        x = max(0, min(int(x), self.root._ancho_pantalla - self._tamano))
        y = max(0, min(int(y), self.root._alto_pantalla - self._tamano))
        self.ventana.geometry(f"{self._tamano}x{self._tamano}+{x}+{y}")
        self._colocar_globo()

    def _guardar_posicion(self, _evento=None):
        from model.config_manager import guardar_configuracion
        self.ventana.update_idletasks()
        posicion = [self.ventana.winfo_x(), self.ventana.winfo_y()]
        if self.root.config.get("avatar_posicion") != posicion:
            self.root.config["avatar_posicion"] = posicion
            guardar_configuracion(self.root.config)

    def escala(self, valor):
        from model.config_manager import guardar_configuracion
        self.root.config["avatar_escala"] = limitar_escala_avatar(valor)
        self.aplicar_configuracion()
        guardar_configuracion(self.root.config)

    def aplicar_configuracion(self):
        config = self.root.config
        nombre = config.get("avatar_activo")
        tamano = self.root.esc(TAMANO_AVATAR * limitar_escala_avatar(config.get("avatar_escala")))
        cambio_tamano = tamano != self._tamano
        if cambio_tamano:
            x = self.ventana.winfo_x()
            pie = self.ventana.winfo_y() + self._tamano
            self._tamano = tamano
            self._pivote_rotacion = (tamano / 2, tamano * PIVOTE_ROTACION_Y_FACTOR)
            self.canvas.configure(width=tamano, height=tamano)
            self._ubicar(x, pie - tamano)
        if cambio_tamano or nombre != self.nombre_avatar:
            self.cambiar_avatar(nombre)

    def set_escuchando(self, activo: bool):
        self._escuchando = bool(activo)

    def pulso_despertar(self):
        pass

    def es_visible(self) -> bool:
        return self._visible

    def _iniciar_arrastre(self, event):
        self._viaje = None
        self._arrastre["x0"] = event.x_root
        self._arrastre["y0"] = event.y_root
        self._arrastre["v_x0"] = self.ventana.winfo_x()
        self._arrastre["v_y0"] = self.ventana.winfo_y()

    def _arrastrar(self, event):
        dx = event.x_root - self._arrastre["x0"]
        dy = event.y_root - self._arrastre["y0"]
        self._ubicar(self._arrastre["v_x0"] + dx, self._arrastre["v_y0"] + dy)
