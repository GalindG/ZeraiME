import os
import queue
import threading
import time
import tkinter as tk
import customtkinter as ctk
from model.config_manager import cargar_configuracion, guardar_configuracion
from view.tooltip import aplicar as aplicar_tooltip
from view.tabs.general_tab import GeneralTab
from view.tabs.programs_tab import ProgramsTab
from view.tabs.chat_tab import ChatTab
from view.cuadro_rapido import CuadroRapido
from view.temas import aplicar_chat, obtener_tema
import ctypes
from services.voice.voice_input import iniciar_grabacion, detener_grabacion, procesar_audio
from view.loading_dialog import DialogoCarga
from services.voice.voice_model_downloader import (
    modelo_ya_existe,
    descargar_modelo_voz,
    ErrorDescargaModelo,
)
from services.piston_launcher import iniciar_piston, piston_ya_listo, docker_disponible, ErrorPiston
from utils.paths_utils import aviso_docker_ya_visto
from view.dialogo_docker_faltante import DialogoDockerFaltante
from services.voice.voice_output import establecer_callbacks_animacion
from services.voice.wake_word import es_comando_repetible
from view.avatar_widget import VentanaAvatar, TAMANO_AVATAR, PROFUNDIDAD_TASKBAR_PX

try:
    ctk.deactivate_automatic_dpi_awareness()
except Exception:
    pass
ctk.set_widget_scaling(1.0)
ctk.set_window_scaling(1.0)

ctk.set_appearance_mode("dark")

_RUTA_TEMA_FUCSIA = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "theme", "fuchsia_theme.json"
)
try:
    if os.path.isfile(_RUTA_TEMA_FUCSIA):
        ctk.set_default_color_theme(_RUTA_TEMA_FUCSIA)
    else:
        ctk.set_default_color_theme("blue")
except Exception:
    ctk.set_default_color_theme("blue")


COLOR_INDICADOR_VOZ_ON = "#3BA55D"
COLOR_INDICADOR_VOZ_OFF = "#C0392B"
COLOR_FONDO = "#14101B"
COLOR_BORDE = "#3A2C4E"
COLOR_ACENTO = "#C2438D"
COLOR_ACENTO_HOVER = "#9E3577"
COLOR_ACENTO_SUAVE = "#F4A9CF"
COLOR_MORADO_SUAVE = "#AC8FE8"
COLOR_TEXTO = "#EFE8F6"
COLOR_TEXTO_TENUE = "#A79BB8"
COLOR_PESTANA_FONDO = "#1C1626"
COLOR_PESTANA_BORDE = COLOR_ACENTO
COLOR_PESTANA_TEXTO = COLOR_TEXTO
COLOR_PESTANA_TEXTO_ACTIVO = "#FFFFFF"
COLOR_TRANSPARENTE = "#010102"
COLOR_ESCUCHA_FONDO_OFF = "#241C31"
COLOR_BOTON_OSCURO = "#241C31"
COLOR_BOTON_BORDE_SUAVE = "#4A3A5E"

ANIMACION_PASO_MS = 10
ANIMACION_INCREMENTO = 8
DOBLE_CLIC_MS = 260
INTERVALO_HOVER_MS = 100

RADIO_PESTANA = 16
ANCHO_PESTANA_LATERAL = 46
ALTO_PESTANA_LATERAL = 158
ANCHO_PESTANA_INFERIOR = 128
ALTO_PESTANA_INFERIOR = 62

GWL_HWNDPARENT = -8
GWL_EXSTYLE = -20
GW_OWNER = 4
GW_HWNDPREV = 3
_HWND_TOPMOST = -1
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020

WS_EX_LAYERED = 0x00080000
LWA_COLORKEY = 0x00000001
LWA_ALPHA = 0x00000002


def _desvincular_propietario(hwnd: int):
    try:
        ctypes.windll.user32.SetWindowLongPtrW(hwnd, GWL_HWNDPARENT, 0)
    except Exception:
        try:
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_HWNDPARENT, 0)
        except Exception:
            pass


def _forzar_topmost_real(hwnd: int):
    try:
        ctypes.windll.user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE
        )
    except Exception:
        pass


def _obtener_alto_trabajo(alto_pantalla: int) -> int:
    try:
        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        rect = RECT()
        SPI_GETWORKAREA = 0x0030
        ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
        if rect.bottom > 0:
            return rect.bottom
    except Exception:
        pass
    return alto_pantalla - 48


def _obtener_factor_escala() -> float:
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
        return round(dpi / 96.0, 3)
    except Exception:
        try:
            hdc = ctypes.windll.user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
            ctypes.windll.user32.ReleaseDC(0, hdc)
            return round(dpi / 96.0, 3)
        except Exception:
            return 1.0


class CajonDeslizante:
    def __init__(self, root, borde: str, titulo: str,
                 constructor_contenido, ancho: int, alto: int, escala: float = 1.0,
                 con_indicador: bool = False, indicador_inicial: bool = True):
        self.root = root
        self.borde = borde
        self.titulo = titulo
        self.ancho = ancho
        self.alto = alto
        self.escala = escala
        self.con_indicador = con_indicador
        self._indicador_activo = indicador_inicial

        self.expandido = False
        self.visible_globalmente = True
        self.maximizado = False
        self._geo_antes = None
        self._pos_actual = 0.0
        self._pos_objetivo = 0.0
        self._animando = False

        if self.borde in ("left", "right"):
            self.tab_w, self.tab_h = self._e(ANCHO_PESTANA_LATERAL), self._e(ALTO_PESTANA_LATERAL)
        else:
            self.tab_w, self.tab_h = self._e(ANCHO_PESTANA_INFERIOR), self._e(ALTO_PESTANA_INFERIOR)

        self.tab_canvas = tk.Canvas(
            root, width=self.tab_w, height=self.tab_h,
            bg=COLOR_TRANSPARENTE, highlightthickness=0, bd=0,
            cursor="hand2"
        )
        self._dibujar_pestana(resaltado=False)

        self.frame_panel = ctk.CTkFrame(
            root, width=ancho, height=alto, fg_color=COLOR_FONDO, corner_radius=self._e(16),
            border_width=1, border_color=COLOR_BORDE
        )
        self.frame_panel.pack_propagate(False)

        cabecera = ctk.CTkFrame(self.frame_panel, fg_color="transparent", height=self._e(38))
        cabecera.pack(fill="x", padx=self._e(10), pady=(self._e(8), 0))
        cabecera.pack_propagate(False)

        ctk.CTkLabel(
            cabecera, text=self.titulo,
            font=ctk.CTkFont(size=self._e(14), weight="bold"), text_color=COLOR_TEXTO,
        ).pack(side="left", padx=(self._e(4), 0))

        self.btn_maximizar = ctk.CTkButton(
            cabecera, text="⧉", width=self._e(26), height=self._e(26),
            corner_radius=self._e(13), fg_color="transparent",
            hover_color=COLOR_BORDE,
            border_width=0, font=ctk.CTkFont(size=self._e(13), weight="bold"),
            text_color=COLOR_TEXTO_TENUE, cursor="hand2",
            command=self.alternar_maximizado,
        )
        self.btn_maximizar.pack(side="right", padx=(0, self._e(6)))
        aplicar_tooltip(self.btn_maximizar,
                        "Desacoplar como ventana grande (maximizar). "
                        "Con 🗗 vuelve a la pestaña.")

        self.btn_cerrar_cajon = ctk.CTkButton(
            cabecera, text="✕", width=self._e(26), height=self._e(26),
            corner_radius=self._e(13), fg_color="transparent", hover_color="#8A2D2D",
            border_width=0, font=ctk.CTkFont(size=self._e(11), weight="bold"),
            text_color=COLOR_TEXTO_TENUE, cursor="hand2", command=self.colapsar,
        )
        self.btn_cerrar_cajon.pack(side="right")
        aplicar_tooltip(self.btn_cerrar_cajon, f"Ocultar panel {self.titulo}")

        cuerpo = ctk.CTkFrame(self.frame_panel, fg_color="transparent")
        cuerpo.pack(fill="both", expand=True, padx=self._e(6), pady=(0, self._e(6)))
        self.contenido = constructor_contenido(cuerpo)
        self.contenido.pack(fill="both", expand=True)

        self._colocar_pestana()

    def _e(self, valor):
        return int(round(valor * self.escala))

    def _dibujar_pestana(self, resaltado: bool):
        c = self.tab_canvas
        c.delete("all")

        w, h = self.tab_w, self.tab_h
        r = self._e(RADIO_PESTANA)

        fondo = COLOR_ACENTO if resaltado else COLOR_PESTANA_FONDO
        borde_color = COLOR_ACENTO_HOVER if resaltado else COLOR_PESTANA_BORDE
        texto_color = COLOR_PESTANA_TEXTO_ACTIVO if resaltado else COLOR_PESTANA_TEXTO
        acento_color = "#FFFFFF" if resaltado else COLOR_ACENTO

        puntos = [
            r, 0, w - r, 0, w, 0, w, r,
            w, h - r, w, h, w - r, h, r, h,
            0, h, 0, h - r, 0, r, 0, 0,
                  ]

        c.create_polygon(
            puntos, smooth=True, fill=fondo, outline=borde_color, width=1
        )

        margen = self._e(14)
        grosor_linea = max(1, self._e(3))

        if self.borde == "left":
            x_linea = w - self._e(8)
            c.create_line(
                x_linea, margen, x_linea, h - margen, fill=acento_color,
                width=grosor_linea, capstyle="round"
            )
            c.create_text(
                w / 2 + self._e(2), h / 2, text=self.titulo,
                font=("Segoe UI", self._e(11), "bold"), fill=texto_color, angle=90
            )

        elif self.borde == "right":
            x_linea = self._e(8)
            c.create_line(
                x_linea, margen, x_linea, h - margen, fill=acento_color,
                width=grosor_linea, capstyle="round"
            )
            c.create_text(
                w / 2 - self._e(2), h / 2, text=self.titulo,
                font=("Segoe UI", self._e(11), "bold"), fill=texto_color, angle=270
            )

        else:
            y_linea = self._e(9)
            c.create_line(
                w / 2 - margen, y_linea, w / 2 + margen, y_linea, fill=acento_color,
                width=grosor_linea, capstyle="round"
            )
            c.create_text(
                w / 2, h / 2 + self._e(2), text=self.titulo,
                font=("Segoe UI", self._e(10), "bold"), fill=texto_color
            )

        if self.con_indicador and self._indicador_activo:
            radio = max(2, self._e(4))
            if self.borde == "left":
                x_punto, y_punto = w - self._e(8), self._e(8)
            elif self.borde == "right":
                x_punto, y_punto = self._e(8), self._e(8)
            else:
                x_punto, y_punto = w - self._e(13), h / 2
            c.create_oval(
                x_punto - radio, y_punto - radio, x_punto + radio, y_punto + radio,
                fill=COLOR_ACENTO_SUAVE, outline="",
            )

    def set_indicador(self, activo: bool):
        self._indicador_activo = activo
        self._dibujar_pestana(resaltado=self.expandido)

    def actualizar_hover_por_posicion(self, x: int, y: int):
        if not self.visible_globalmente or self.maximizado:
            return
        dentro = self._punto_dentro(self.tab_canvas, x, y) or self._punto_dentro(self.frame_panel, x, y)
        if dentro and not self.expandido:
            self.expandido = True
            self._dibujar_pestana(resaltado=True)
            self._animar_hacia(1.0)
        elif not dentro and self.expandido:
            self.expandido = False
            self._dibujar_pestana(resaltado=False)
            self._animar_hacia(0.0)

    @staticmethod
    def _punto_dentro(widget, x: int, y: int) -> bool:
        try:
            if not widget.winfo_ismapped():
                return False
            wx = widget.winfo_rootx()
            wy = widget.winfo_rooty()
            return wx <= x <= wx + widget.winfo_width() and wy <= y <= wy + widget.winfo_height()
        except Exception:
            return False

    def _colocar_pestana(self):
        if not self.visible_globalmente:
            self.tab_canvas.place_forget()
            return

        r = self._e(RADIO_PESTANA)
        if self.borde == "left":
            self.tab_canvas.place(x=-r, rely=0.5, anchor="w")
        elif self.borde == "right":
            ancho_pantalla = self.root._ancho_pantalla
            self.tab_canvas.place(x=ancho_pantalla - self.tab_w + r, rely=0.5, anchor="w")
        else:
            self.tab_canvas.place(relx=0.5, rely=1.0, y=r, anchor="s")

        self.tab_canvas.tk.call('raise', self.tab_canvas._w)

    def _colocar_panel(self, fraccion: float):
        # place() ACUMULA opciones: sin limpiar, un 'y' residual de la
        # colocación anterior sumaba con rely y mandaba el panel fuera de la
        # pantalla al maximizar (la ventana "desaparecía").
        self.frame_panel.place_forget()
        if self.maximizado:
            # Modo ventana: panel grande centrado, sin animación de borde.
            # relwidth/relheight: proporcional a la pantalla → inmune a
            # escalados DPI de CustomTkinter.
            relw, relh = getattr(self, "_rel_max", (0.97, 0.94))
            self.frame_panel.place(relx=0.5, rely=0.5, x=0, y=0,
                                   relwidth=relw, relheight=relh,
                                   anchor="center")
            self.frame_panel.lift()
            return
        ancho_pantalla = self.root._ancho_pantalla
        alto_pantalla = self.root._alto_pantalla

        if self.borde == "left":
            x = -self.ancho + int(self.ancho * fraccion)
            self.frame_panel.place(x=x, rely=0.5, anchor="w")
        elif self.borde == "right":
            x = ancho_pantalla + self.ancho - int(self.ancho * fraccion)
            self.frame_panel.place(x=x, rely=0.5, anchor="e")
        else:
            y = alto_pantalla + self.alto - int(self.alto * fraccion)
            self.frame_panel.place(relx=0.5, y=y, anchor="s")

        self.frame_panel.lift()

    def _animar_hacia(self, objetivo: float):
        self._pos_objetivo = objetivo
        if not self._animando:
            self._animando = True
            self._paso_animacion()

    def _paso_animacion(self):
        diferencia = self._pos_objetivo - self._pos_actual
        incremento = ANIMACION_INCREMENTO / 100.0

        if abs(diferencia) <= incremento:
            self._pos_actual = self._pos_objetivo
        else:
            self._pos_actual += incremento if diferencia > 0 else -incremento

        if self._pos_actual <= 0.001:
            self.frame_panel.place_forget()
        else:
            self._colocar_panel(self._pos_actual)

        if abs(self._pos_objetivo - self._pos_actual) > 0.001:
            self.root.after(ANIMACION_PASO_MS, self._paso_animacion)
        else:
            self._animando = False

    def set_visible_global(self, visible: bool):
        self.visible_globalmente = visible
        if visible:
            self._colocar_pestana()
        else:
            if self.maximizado:
                self._restaurar_de_ventana()
            self.tab_canvas.place_forget()
            self.expandido = False
            self._pos_actual = 0.0
            self._pos_objetivo = 0.0
            self.frame_panel.place_forget()

    # ------------------------------------------------- modo ventana (maximizar)

    def alternar_maximizado(self):
        """Desacopla el panel como ventana grande centrada (⧉) o lo devuelve
        a su pestaña de borde (🗗). Sin reparentar widgets: se redimensiona y
        recoloca el mismo panel, así nada de estado se pierde."""
        if self.maximizado:
            self._restaurar_de_ventana()
        else:
            self._abrir_como_ventana()

    def _abrir_como_ventana(self):
        self._geo_antes = {"ancho": self.ancho, "alto": self.alto}
        self.maximizado = True
        self.expandido = True
        self._pos_actual = 1.0
        self._pos_objetivo = 1.0
        margen = self._e(28)
        ancho_p = max(1, self.root._ancho_pantalla)
        alto_p = max(1, self.root._alto_pantalla)
        self.ancho = max(self.ancho, ancho_p - margen * 2)
        self.alto = max(self.alto, alto_p - margen * 2)
        self._rel_max = (min(1.0, (ancho_p - margen * 2) / ancho_p),
                         min(1.0, (alto_p - margen * 2) / alto_p))
        try:
            self.frame_panel.configure(width=self.ancho, height=self.alto)
        except Exception:
            pass
        self.tab_canvas.place_forget()   # "separado" de la pestaña
        try:
            self.btn_maximizar.configure(text="🗗")
        except Exception:
            pass
        self._colocar_panel(1.0)

    def _restaurar_de_ventana(self):
        self.maximizado = False
        geo = self._geo_antes or {}
        self.ancho = int(geo.get("ancho", self.ancho))
        self.alto = int(geo.get("alto", self.alto))
        try:
            self.frame_panel.configure(width=self.ancho, height=self.alto)
            self.btn_maximizar.configure(text="⧉")
        except Exception:
            pass
        self.expandido = False
        self._pos_actual = 0.0
        self._pos_objetivo = 0.0
        self._dibujar_pestana(resaltado=False)
        self._colocar_pestana()
        self.frame_panel.place_forget()

    def colapsar(self):
        if self.maximizado:
            # ✕ en modo ventana = devolver a la pestaña (cerrada).
            self._restaurar_de_ventana()
            return
        if not self.expandido:
            return
        self.expandido = False
        self._dibujar_pestana(resaltado=False)
        self._animar_hacia(0.0)

class InterfazZerai(ctk.CTk):
    def __init__(self):
        super().__init__()

        try:
            from services.ai_agent import registrar_reescritor_busqueda
            registrar_reescritor_busqueda()
        except Exception:
            pass

        try:
            from services.websearch import rank as _rank_busqueda
            _rank_busqueda.precalentar()
        except Exception:
            pass

        try:
            self.overrideredirect(True)
            print("[Root] overrideredirect OK")
        except Exception as e:
            print(f"[Root] ¡Falló overrideredirect! {e}")
        try:
            self.attributes("-topmost", True)
            print("[Root] topmost OK")
        except Exception as e:
            print(f"[Root] ¡Falló topmost! {e}")

        try:
            self.configure(fg_color=COLOR_TRANSPARENTE)
            self.attributes("-transparentcolor", COLOR_TRANSPARENTE)
            print(f"[Root] Transparencia configurada OK (color={COLOR_TRANSPARENTE})")
        except Exception as e:
            print(f"[Root] ¡Falló la transparencia de la ventana raíz! {e}")

        self.escala = _obtener_factor_escala()

        ancho_pantalla = self.winfo_screenwidth()
        alto_pantalla = _obtener_alto_trabajo(self.winfo_screenheight())
        self.geometry(f"{ancho_pantalla}x{alto_pantalla}+0+0")

        self._ancho_pantalla = ancho_pantalla
        self._alto_pantalla = alto_pantalla

        self.config = cargar_configuracion()

        self._drawers_visibles = True
        self._minimizado = False
        self._pos_boton_antes_minimizar = None
        self._avatar_visible = True
        self._microfono_activo = False
        self._escucha_activa = bool(self.config.get("escucha_continua_activa", True))
        self._estado_wake = "inactivo"
        self.listener = None
        self._cola_ui = queue.Queue()
        self._paso_click = 0
        self._click_pendiente_job = None
        self._arrastre = {"activo": False, "x0": 0, "y0": 0, "cont_x0": 0, "cont_y0": 0}

        self._construir_cajones()
        self._construir_boton_maestro()
        self._construir_boton_restaurar()
        self._construir_caja_rapida()
        self._construir_avatar()
        if self._escucha_activa:
            self._iniciar_escucha()

        self.after(INTERVALO_HOVER_MS, self._monitorear_hover)
        self.after(50, self._drenar_cola_ui)

        self.deiconify()
        self.update_idletasks()
        self.lift()

        if hasattr(self, "avatar"):
            self.avatar.ventana.lift()
            self.avatar.ventana.attributes("-topmost", True)
        if hasattr(self, "caja_rapida"):
            self.caja_rapida.ventana.lift()
            self.caja_rapida.ventana.attributes("-topmost", True)

    def esc(self, valor):
        return int(round(valor * self.escala))

    def _preparar_piston(self):
        if piston_ya_listo():
            return

        if not docker_disponible():
            if not aviso_docker_ya_visto():
                DialogoDockerFaltante(self)
            return

        dialogo = DialogoCarga(
            self, titulo="Configurando verificador de código",
            mensaje_inicial="Preparando Docker y Piston..."
        )

        def _tarea():
            try:
                iniciar_piston(callback_progreso=lambda msg: dialogo.actualizar_progreso(None, msg))
                dialogo.cerrar()
            except ErrorPiston as e:
                dialogo.actualizar_progreso(0, f"Error: {e}")
                self.after(4000, dialogo.cerrar)

        threading.Thread(target=_tarea, daemon=True).start()

    def _monitorear_hover(self):
        from services.screen_capture import ventana_activa
        activa = ventana_activa()
        if activa:
            self.ultima_ventana_externa = activa
        self._actualizar_geometria()
        x, y = self.winfo_pointerxy()
        for cajon in self._cajones:
            cajon.actualizar_hover_por_posicion(x, y)
        if hasattr(self, "avatar") and self._avatar_visible:
            self.avatar.actualizar_mirada(x, y)
        self.after(INTERVALO_HOVER_MS, self._monitorear_hover)

    def _actualizar_geometria(self):
        ancho_pantalla = self.winfo_screenwidth()
        alto_pantalla = _obtener_alto_trabajo(self.winfo_screenheight())

        if ancho_pantalla == self._ancho_pantalla and alto_pantalla == self._alto_pantalla:
            return

        self._ancho_pantalla = ancho_pantalla
        self._alto_pantalla = alto_pantalla
        self.geometry(f"{ancho_pantalla}x{alto_pantalla}+0+0")

        for cajon in self._cajones:
            cajon._colocar_pestana()
            if cajon.expandido:
                cajon._colocar_panel(cajon._pos_actual)

        ancho_widget = self.contenedor_boton.winfo_width() or self.esc(130)
        alto_widget = self.contenedor_boton.winfo_height() or self.esc(180)
        x = min(self.contenedor_boton.winfo_x(), ancho_pantalla - ancho_widget)
        y = min(self.contenedor_boton.winfo_y(), alto_pantalla - alto_widget)
        self.contenedor_boton.place(x=max(0, x), y=max(0, y))

    def _construir_cajones(self):
        alto_chat = max(self.esc(360), min(self.esc(480), self._alto_pantalla - self.esc(160)))

        self.chat_tab_ref = None

        def _crear_chat_tab(master):
            self.chat_tab_ref = ChatTab(
                master, self.config,
                on_voz_cambiada=self._on_voz_cambiada,
                on_hablar_ahora=self._alternar_grabacion_manual,
            )
            return self.chat_tab_ref

        self._cajones = [
            CajonDeslizante(
                self, borde="left", titulo="General",
                constructor_contenido=lambda master: GeneralTab(
                    master, self.config, on_avatar_cambiado=lambda nombre: self.avatar.cambiar_avatar(nombre),
                    on_escucha_cambiada=self._on_escucha_cambiada,
                    listener_getter=lambda: self.listener,
                ),
                ancho=self.esc(440), alto=self.esc(680), escala=self.escala,
            ),
            CajonDeslizante(
                self, borde="right", titulo="Programas",
                constructor_contenido=lambda master: ProgramsTab(master, self.config),
                ancho=self.esc(440), alto=self.esc(560), escala=self.escala,
            ),
            CajonDeslizante(
                self, borde="bottom", titulo="Chat",
                constructor_contenido=_crear_chat_tab,
                ancho=self.esc(1000), alto=alto_chat, escala=self.escala,
                con_indicador=True, indicador_inicial=True,
            ),
        ]

        self.cajon_chat = self._cajones[2]
        if self.chat_tab_ref is not None:
            self.cajon_chat.set_indicador(self.chat_tab_ref.voz_activada)

    def _on_voz_cambiada(self, activo: bool):
        if hasattr(self, "cajon_chat"):
            self.cajon_chat.set_indicador(activo)

    def _construir_boton_maestro(self):
        self.contenedor_boton = ctk.CTkFrame(
            self, fg_color=COLOR_FONDO, corner_radius=self.esc(28),
            border_width=2, border_color=COLOR_BORDE
        )

        self.frame_botones_superiores = ctk.CTkFrame(self.contenedor_boton, fg_color="transparent")
        self.frame_botones_superiores.pack(padx=self.esc(12), pady=(self.esc(10), 0), fill="x")

        self.boton_microfono = ctk.CTkButton(
            self.frame_botones_superiores, text="🎙", width=self.esc(30), height=self.esc(30),
            corner_radius=self.esc(15), fg_color=COLOR_BOTON_OSCURO, hover_color=COLOR_ACENTO_HOVER,
            border_width=1, border_color=COLOR_BORDE,
            font=ctk.CTkFont(size=self.esc(16)), text_color=COLOR_TEXTO_TENUE,
            cursor="hand2", command=self._alternar_escucha
        )
        self.boton_microfono.pack(side="left")
        aplicar_tooltip(
            self.boton_microfono,
            "Escucha continua: di \"Zerai\" + tu mensaje (clic para pausar/reanudar)",
        )

        separador = ctk.CTkFrame(
            self.frame_botones_superiores, width=self.esc(1), height=self.esc(18),
            fg_color=COLOR_BORDE,
        )
        separador.pack(side="left", padx=(self.esc(6), self.esc(2)))
        separador.pack_propagate(False)

        self.boton_minimizar = ctk.CTkButton(
            self.frame_botones_superiores, text="➖", width=self.esc(24), height=self.esc(24),
            corner_radius=self.esc(12), fg_color=COLOR_BOTON_OSCURO, hover_color=COLOR_ACENTO_HOVER,
            border_width=1, border_color=COLOR_BORDE,
            font=ctk.CTkFont(size=self.esc(11)), text_color=COLOR_TEXTO_TENUE,
            cursor="hand2", command=self._minimizar_todo
        )
        self.boton_minimizar.pack(side="left", padx=(6, 0))
        aplicar_tooltip(self.boton_minimizar, "Minimizar todo")

        self.boton_cerrar = ctk.CTkButton(
            self.frame_botones_superiores, text="✕", width=self.esc(24), height=self.esc(24),
            corner_radius=self.esc(12), fg_color=COLOR_BOTON_OSCURO, hover_color="#8A2D2D",
            border_width=1, border_color="#4A2626",
            font=ctk.CTkFont(size=self.esc(11)), text_color=COLOR_TEXTO_TENUE,
            cursor="hand2", command=self._cerrar_aplicacion
        )
        self.boton_cerrar.pack(side="right")
        aplicar_tooltip(self.boton_cerrar, "Cerrar ZeraiME")
        try:
            self.protocol("WM_DELETE_WINDOW", self._cerrar_aplicacion)
        except Exception:
            pass

        self.boton_maestro = ctk.CTkButton(
            self.contenedor_boton, text="✳", width=self.esc(58), height=self.esc(58),
            corner_radius=self.esc(29), fg_color=COLOR_ACENTO, hover_color=COLOR_ACENTO_HOVER,
            border_width=2, border_color="#E875B5",
            font=ctk.CTkFont(size=self.esc(22), weight="bold"), text_color="#FFFFFF",
            cursor="hand2"
        )
        self.boton_maestro.pack(padx=self.esc(12), pady=(0, self.esc(12)))
        aplicar_tooltip(
            self.boton_maestro,
            "Clic: mostrar/ocultar • Doble clic: avatar",
        )

        ancho_pantalla = self._ancho_pantalla
        alto_pantalla = self._alto_pantalla
        offset = self.esc(190)
        x_inicial = ancho_pantalla - offset
        y_inicial = alto_pantalla - offset

        self.contenedor_boton.place(x=x_inicial, y=y_inicial)
        self.contenedor_boton.lift()

        for widget in (self.contenedor_boton,):
            widget.bind("<Button-1>", self._iniciar_arrastre, add="+")
            widget.bind("<B1-Motion>", self._arrastrar_boton, add="+")
            widget.bind("<ButtonRelease-1>", self._soltar_arrastre, add="+")

        self.boton_maestro.bind("<Button-1>", self._iniciar_arrastre, add="+")
        self.boton_maestro.bind("<B1-Motion>", self._arrastrar_boton, add="+")
        self.boton_maestro.bind("<ButtonRelease-1>", self._soltar_boton_maestro, add="+")

    def _construir_caja_rapida(self):
        ancho_pantalla = self._ancho_pantalla
        alto_pantalla = self._alto_pantalla
        x_inicial = ancho_pantalla - self.esc(340)
        y_inicial = alto_pantalla - self.esc(280)

        self.caja_rapida = CuadroRapido(self, self.chat_tab_ref, x_inicial, y_inicial)
        self.chat_tab_ref.caja_rapida_externa = self.caja_rapida
        self.aplicar_tema(self.config.get("tema_interfaz", "Morado"), guardar=False)

    def aplicar_tema(self, nombre, guardar=True):
        self.config["tema_interfaz"] = nombre
        tema = obtener_tema(self.config)
        ctk.set_appearance_mode("light" if tema.claro else "dark")
        self.caja_rapida.aplicar_tema()
        for cajon in self._cajones:
            aplicar_chat(cajon.frame_panel, tema)
        avatar = getattr(self, "avatar", None)
        if avatar and avatar._globo is not None:
            avatar._globo.configure(fg_color=tema.superficie)
            avatar._globo_texto.configure(fg_color=tema.acento, text_color=tema.sobre_acento)
        if guardar:
            guardar_configuracion(self.config)

    def _construir_boton_restaurar(self):
        self.boton_restaurar = ctk.CTkButton(
            self, text="⤴ Restaurar", width=self.esc(150), height=self.esc(40),
            corner_radius=self.esc(20), fg_color=COLOR_FONDO, hover_color=COLOR_ACENTO_HOVER,
            border_width=1, border_color=COLOR_ACENTO,
            font=ctk.CTkFont(size=self.esc(12), weight="bold"), text_color=COLOR_TEXTO,
            cursor="hand2", command=self._restaurar_todo,
        )
        self.boton_restaurar.place_forget()

    def _minimizar_todo(self):
        if self._minimizado:
            return

        self._minimizado = True
        self._pos_boton_antes_minimizar = (
            self.contenedor_boton.winfo_x(), self.contenedor_boton.winfo_y()
        )

        self._set_drawers_visibles(False)
        self._set_avatar_visible(False)

        if hasattr(self, "caja_rapida"):
            self.caja_rapida.ocultar()

        self.contenedor_boton.place_forget()

        x, y = self._pos_boton_antes_minimizar
        ancho_boton = self.boton_restaurar.winfo_reqwidth() or self.esc(150)
        alto_boton = self.boton_restaurar.winfo_reqheight() or self.esc(40)

        x = max(0, min(x, self._ancho_pantalla - ancho_boton))
        y = max(0, min(y, self._alto_pantalla - alto_boton))

        self.boton_restaurar.place(x=x, y=y)
        self.boton_restaurar.lift()
        self.boton_restaurar.update_idletasks()

        self.lift()
        _forzar_topmost_real(self.winfo_id())

    def _restaurar_todo(self):
        if not self._minimizado:
            return

        self._minimizado = False
        self.boton_restaurar.place_forget()

        x, y = self._pos_boton_antes_minimizar or (
            self._ancho_pantalla - self.esc(190),
            self._alto_pantalla - self.esc(190)
        )

        ancho_widget = self.contenedor_boton.winfo_width() or self.esc(130)
        alto_widget = self.contenedor_boton.winfo_height() or self.esc(180)

        x = max(0, min(x, self._ancho_pantalla - ancho_widget))
        y = max(0, min(y, self._alto_pantalla - alto_widget))

        self.contenedor_boton.place(x=x, y=y)
        self.contenedor_boton.lift()

        self._set_drawers_visibles(True)
        self._set_avatar_visible(True)

        if hasattr(self, "caja_rapida"):
            self.caja_rapida.mostrar()

        self._paso_click = 0
        self._drawers_visibles = True
        self._avatar_visible = True
        self.update_idletasks()

    def _construir_avatar(self):
        ancho_pantalla = self._ancho_pantalla
        alto_pantalla = self._alto_pantalla
        x_inicial = ancho_pantalla - self.esc(260)
        y_inicial = alto_pantalla - self.esc(TAMANO_AVATAR) + self.esc(
            PROFUNDIDAD_TASKBAR_PX)

        self.avatar = VentanaAvatar(
            self, nombre_avatar=self.config.get("avatar_activo"),
            x_inicial=x_inicial, y_inicial=y_inicial,
        )

        self.avatar.canvas.bind("<Button-3>", lambda _: self.caja_rapida.menu_acciones())
        self.avatar.canvas.bind("<Double-Button-1>", lambda _: self.caja_rapida.mostrar())
        self.btn_preguntar = ctk.CTkButton(
            self.contenedor_boton, text="Preguntar", width=self.esc(88), height=self.esc(23),
            command=self.caja_rapida.mostrar)
        self.btn_preguntar.place(relx=0.5, rely=1, y=-self.esc(4), anchor="s")
        establecer_callbacks_animacion(
            on_inicio=lambda: self.after(0, self.avatar.hablar_iniciar),
            on_fin=lambda: self.after(0, self.avatar.hablar_detener),
        )

    def _iniciar_arrastre(self, event):
        self._arrastre["activo"] = False
        self._arrastre["x0"] = event.x_root
        self._arrastre["y0"] = event.y_root
        self._arrastre["cont_x0"] = self.contenedor_boton.winfo_x()
        self._arrastre["cont_y0"] = self.contenedor_boton.winfo_y()

    def _arrastrar_boton(self, event):
        dx = event.x_root - self._arrastre["x0"]
        dy = event.y_root - self._arrastre["y0"]
        if abs(dx) > 4 or abs(dy) > 4:
            self._arrastre["activo"] = True

        nuevo_x = self._arrastre["cont_x0"] + dx
        nuevo_y = self._arrastre["cont_y0"] + dy

        ancho_pantalla = self._ancho_pantalla
        alto_pantalla = self._alto_pantalla
        ancho_widget = self.contenedor_boton.winfo_width() or self.esc(130)
        alto_widget = self.contenedor_boton.winfo_height() or self.esc(180)

        nuevo_x = max(0, min(nuevo_x, ancho_pantalla - ancho_widget))
        nuevo_y = max(0, min(nuevo_y, alto_pantalla - alto_widget))

        self.contenedor_boton.place(x=nuevo_x, y=nuevo_y)

    def _soltar_arrastre(self, event):
        pass

    def _soltar_boton_maestro(self, event):
        if self._arrastre.get("activo"):
            return

        if self._click_pendiente_job is not None:
            self.after_cancel(self._click_pendiente_job)
            self._click_pendiente_job = None
            self._alternar_avatar()
            return

        self._click_pendiente_job = self.after(DOBLE_CLIC_MS, self._ejecutar_clic_simple)

    def _ejecutar_clic_simple(self):
        self._click_pendiente_job = None
        self._ciclo_visibilidad()

    def _ciclo_visibilidad(self):
        paso = self._paso_click
        if paso == 0:
            self._set_avatar_visible(False)
        elif paso == 1:
            self._set_drawers_visibles(False)
        else:
            self._set_drawers_visibles(True)
            self._set_avatar_visible(True)
        self._paso_click = (paso + 1) % 3

    def _set_drawers_visibles(self, visible: bool):
        self._drawers_visibles = visible
        for cajon in self._cajones:
            cajon.set_visible_global(visible)

    def _set_avatar_visible(self, visible: bool):
        self._avatar_visible = visible
        if hasattr(self, "avatar"):
            self.avatar.set_visible(visible)

    def _alternar_avatar(self):
        self._set_avatar_visible(not self._avatar_visible)

    def _cerrar_aplicacion(self):
        self.caja_rapida.cerrar()
        if self.chat_tab_ref is not None:
            self.chat_tab_ref._cancelar_actual()

        from services.tools.ejecutar import detener_todos
        detener_todos(incluir_persistentes=True)
        try:
            from services.websearch import fetcher as _fetcher
            _fetcher.cerrar_navegador()
        except Exception:
            pass
        try:
            self.quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def _alternar_grabacion_manual(self, boton=None):
        if boton is None:
            boton = self.boton_microfono
        self._microfono_activo = not self._microfono_activo

        if self._microfono_activo:
            boton.configure(fg_color=COLOR_ACENTO, text_color="white")
            threading.Thread(target=iniciar_grabacion, daemon=True).start()
            return

        boton.configure(fg_color=COLOR_BOTON_OSCURO, text_color=COLOR_TEXTO_TENUE)
        audio = detener_grabacion()

        try:
            if audio is None or getattr(audio, "size", 0) == 0:
                return
        except Exception:
            return

        if modelo_ya_existe():
            threading.Thread(target=self._procesar_grabacion, args=(audio,), daemon=True).start()
        else:
            self._descargar_modelo_y_luego_procesar(audio)

    # ------------------------------------------------- escucha continua

    def _despachar_ui(self, funcion, *args):
        try:
            self._cola_ui.put((funcion, args))
        except Exception:
            pass

    def _drenar_cola_ui(self):
        try:
            while True:
                funcion, args = self._cola_ui.get_nowait()
                try:
                    funcion(*args)
                except Exception:
                    pass
        except queue.Empty:
            pass
        try:
            self.after(50, self._drenar_cola_ui)
        except Exception:
            pass

    def _toast_escucha(self, texto: str):
        if self.chat_tab_ref is not None:
            self.chat_tab_ref._mostrar_toast(texto)

    def _iniciar_escucha(self):
        if self.listener is not None or not self._escucha_activa:
            return
        try:
            from services.voice.wake_word import WakeWordListener
        except Exception as e:
            print(f"[ESCUCHA] Módulo de wake word no disponible: {e}")
            return

        self.listener = WakeWordListener(
            on_comando=self._wake_comando_hilo,
            on_confirmar=self._wake_confirmar_hilo,
            on_estado=self._wake_estado_hilo,
        )

        try:
            from services.voice.voice_output import suscribirse_a_habla
            suscribirse_a_habla(
                on_inicio=lambda: self._notificar_tts_al_listener(True),
                on_fin=lambda: self._notificar_tts_al_listener(False),
            )
        except Exception as e:
            print(f"[ESCUCHA] No se pudo suscribir al anti-eco: {e}")

        self._pintar_boton_escucha()

        def _progreso(porcentaje, mensaje=None):
            self._despachar_ui(self._toast_escucha, f"🎙 {mensaje}")

        threading.Thread(
            target=lambda: self.listener.iniciar(callback_progreso=_progreso),
            daemon=True,
        ).start()
        self.after(7000, self._avisar_microfono_virtual)

    def _avisar_microfono_virtual(self):
        try:
            if (self.config.get("microfono_dispositivo") is not None
                    or (self.config.get("microfono_nombre") or "").strip()):
                return
            from services.voice.voice_input import nombre_entrada_predeterminada
            nombre = nombre_entrada_predeterminada()
            bajo = (nombre or "").lower()
            if any(k in bajo for k in ("voicemeeter", "virtual", "cable", "vb-audio",
                                       "manycam", "mezcla est", "stereo mix")):
                if self.chat_tab_ref is not None:
                    self.chat_tab_ref._mostrar_toast(
                        "🎙 Tu micro por defecto parece virtual "
                        f"({nombre[:40]}). Elige el tuyo en General → Voz y micrófono")
        except Exception:
            pass

    def _notificar_tts_al_listener(self, hablando: bool):
        try:
            if self.listener is not None:
                self.listener.notificar_tts(hablando)
        except Exception:
            pass

    def _alternar_escucha(self):
        self._escucha_activa = not self._escucha_activa
        self.config["escucha_continua_activa"] = self._escucha_activa
        try:
            guardar_configuracion(self.config)
        except Exception:
            pass
        if self.listener is None and self._escucha_activa:
            self._iniciar_escucha()
        elif self.listener is not None:
            self.listener.set_activo(self._escucha_activa)
        self._pintar_boton_escucha()
        if self.chat_tab_ref is not None:
            estado = "activada 🎙" if self._escucha_activa else "pausada"
            self.chat_tab_ref._mostrar_toast(f"Escucha continua {estado}")

    def _on_escucha_cambiada(self, activo: bool):
        self._escucha_activa = bool(activo)
        if self.listener is None and self._escucha_activa:
            self._iniciar_escucha()
        elif self.listener is not None:
            self.listener.set_activo(self._escucha_activa)
        self._pintar_boton_escucha()

    def _pintar_boton_escucha(self):
        try:
            brillando = self._escucha_activa and self._estado_wake in ("capturando", "despertado")
            self.contenedor_boton.configure(
                border_color=COLOR_ACENTO_SUAVE if brillando else COLOR_BORDE)
            if not self._escucha_activa or self._estado_wake == "inactivo":
                self.boton_microfono.configure(
                    fg_color=COLOR_ESCUCHA_FONDO_OFF, text_color=COLOR_TEXTO_TENUE,
                    border_color=COLOR_BORDE,
                )
            elif self._estado_wake in ("capturando", "despertado"):
                self.boton_microfono.configure(
                    fg_color=COLOR_ACENTO_SUAVE, text_color="#3A1230",
                    border_color=COLOR_ACENTO_SUAVE,
                )
            else:
                self.boton_microfono.configure(
                    fg_color=COLOR_ACENTO, text_color="white",
                    border_color=COLOR_ACENTO_SUAVE,
                )
        except Exception:
            pass

    def _wake_comando_hilo(self, texto: str):
        self._despachar_ui(self._wake_comando_ui, texto)

    def _wake_comando_ui(self, texto: str):
        if self.chat_tab_ref is None:
            return
        ahora = time.monotonic()
        repetible = es_comando_repetible(texto, self.config.get("programas", {}))
        ultimo_texto, ultimo_tiempo = getattr(self, "_ultimo_wake_cmd", ("", 0.0))
        if not repetible and texto == ultimo_texto and (ahora - ultimo_tiempo) < 25.0:
            print(f"[WAKE] Comando repetido ignorado (anti-bucle): {texto!r}")
            return
        self._ultimo_wake_cmd = (texto, ahora)
        self.chat_tab_ref.recibir_texto_de_voz(texto)

    def _wake_confirmar_hilo(self, resultado: dict):
        self._despachar_ui(self._wake_confirmar_ui, resultado)

    def _wake_confirmar_ui(self, resultado: dict):
        if self.chat_tab_ref is None:
            return
        self.chat_tab_ref.solicitar_confirmacion_voz(resultado)

    def _wake_estado_hilo(self, estado: str, detalle: str = ""):
        self._despachar_ui(self._wake_estado_ui, estado, detalle)

    def _wake_estado_ui(self, estado: str, detalle: str = ""):
        self._estado_wake = estado
        self._pintar_boton_escucha()

        if self.chat_tab_ref is not None:
            try:
                self.chat_tab_ref.set_estado_escucha(estado)
            except Exception:
                pass
            nombre = (self.config.get("palabra_activacion") or "").strip()
            if not nombre:
                nombre = (self.config.get("nombre_ia") or "Zerai").strip() or "Zerai"
            if estado == "capturando":
                self.chat_tab_ref._mostrar_toast(f"🎙 Te escucho… dicta tu mensaje")
            elif estado == "interrumpido":
                self.chat_tab_ref._mostrar_toast("🤫 Me detuve: te escucho")
            elif estado == "escuchando" and detalle == "timeout":
                self.chat_tab_ref._mostrar_toast(f"⏳ No te escuché, di \"{nombre}\" + tu mensaje")
            elif estado == "escuchando" and detalle == "vacio":
                self.chat_tab_ref._mostrar_toast("🔇 No capté audio, intenta de nuevo")
            elif estado == "cargando_modelo":
                self.chat_tab_ref._mostrar_toast("🎙 Preparando escucha continua…")
            elif estado == "error_modelo":
                self.chat_tab_ref._mostrar_toast("⚠️ Escucha continua no disponible")

    def _descargar_modelo_y_luego_procesar(self, audio):
        dialogo = DialogoCarga(
            self, titulo="Configurando reconocimiento de voz",
            mensaje_inicial="Preparando modelo de voz..."
        )

        def _tarea_descarga():
            try:
                descargar_modelo_voz(callback_progreso=dialogo.actualizar_progreso)
                dialogo.cerrar()
                self._procesar_grabacion(audio)
            except ErrorDescargaModelo as e:
                dialogo.actualizar_progreso(0, f"Error: {e}")
                self.after(3000, dialogo.cerrar)

        threading.Thread(target=_tarea_descarga, daemon=True).start()

    def _procesar_grabacion(self, audio):
        resultado = procesar_audio(audio)

        if not resultado or not resultado.get("texto"):
            return

        if self.chat_tab_ref is None:
            return

        if resultado["estado"] == "confirmar":
            self.after(0, lambda: self.chat_tab_ref.solicitar_confirmacion_voz(resultado))
        else:
            self.after(0, lambda: self.chat_tab_ref.recibir_texto_de_voz(resultado["texto"]))
