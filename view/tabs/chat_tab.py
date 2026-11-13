from services.run_context import RunContext, actual, usar, cancelado
from services.ui_dispatch import ColaUI, trabajo_ui
from model.markdown_blocks import bloques_markdown
from view.markdown_view import mostrar_markdown
from view.temas import aplicar_chat, aplicar_estado, colores_tema, obtener_tema
import os
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
import re
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image
from view.tooltip import aplicar as aplicar_tooltip
from services.voice.voice_output import hablar, detener_habla, asegurar_piper_y_voz_default
from services.voice.voice_input import separar_marcador_dictado
from utils.file_reader import extraer_texto_archivo
from services.ai_agent import (
    invocar_ia, reiniciar_memoria, liberar_vram, precargar_modelo_chat,
    deshacer_ultimo_turno, editar_ultimo_mensaje_ia,
    generar_investigacion_profunda, es_peticion_investigacion_texto,
    descargar_modelo_local, invalidar_cache_llm, _debe_usar_tools,
    _es_pregunta_factual,
)
from view.tabs.panel_agente import PanelAgente
from services.web_search import verificar_conexion
from model.constantes import (
    MODELO_CHAT, MODELO_CODIGO, obtener_config_api,
    api_key_configurada, guardar_config_api,
)
from model.config_manager import guardar_configuracion
from services.background_monitor import SystemMonitor
from services.image_vision import generar_descripcion_visual, PROMPT_ARTE
from services.context_injector import inyectar_identidad_oculta
from services.file_search_engine import (
    FileIndexer, interpretar_consulta, buscar_por_nombre,
    ejecutar_filtro, calcular_estructura_carpetas, formatear_tamano,
    MODELO_CHAT_DEFAULT, MODELO_CODIGO_DEFAULT,
)
from tkinter import ttk, Menu
from model.code_verifier import verificar_codigo
from model.code_editor import extraer_codigo, extraer_bloque_incompleto
from services.tools.protocolo import limpiar_bloques as _limpiar_bloques_tool
from utils.workspace import (
    crear_archivo_ws, resolver_seguro, ruta_base,
    detectar_peticion_build_save,
)
from view.floating_bubble import ClipboardWatcher
import difflib

COLOR_BG_CHAT = "#17121F"
COLOR_TEXTO = "#EFE8F6"
# Paleta oficial de diffs y código (única permitida para la traza).
COLOR_DIFF_BG_AGREGADO = "#1E3A2A"
COLOR_DIFF_FG_AGREGADO = "#8FE0AE"
COLOR_DIFF_BG_ELIMINADO = "#3A2020"
COLOR_DIFF_FG_ELIMINADO = "#E89A9A"
COLOR_BUBBLE_USUARIO = "#2A2440"
COLOR_BUBBLE_IA = "#2E1B2E"
COLOR_BUBBLE_SISTEMA = "#2E2417"
COLOR_ACCENT_USUARIO = "#C4B0F5"
COLOR_ACCENT_IA = "#F4A9CF"
COLOR_ACCENT_SISTEMA = "#E0B84B"
COLOR_TEXTO_HORA = "#8D8299"
COLOR_AVATAR_USUARIO = "#5A4A8A"
COLOR_AVATAR_IA = "#A83A80"
COLOR_ROSA_SUAVE = "#F4A9CF"
COLOR_MORADO_SUAVE = "#AC8FE8"
COLOR_PILL_FONDO = "#241C31"
COLOR_PILL_BORDE = "#3A2C4E"
COLOR_ICONO_FONDO = "#241C31"
COLOR_ICONO_HOVER = "#3A2C4E"
COLOR_ICONO_TEXTO = "#CFC2DA"
COLOR_CODE_BG = "#1A1424"
COLOR_BTN_DESPERTAR = "#C2438D"
COLOR_BTN_DESPERTAR_HOVER = "#9E3577"
COLOR_BTN_ADJUNTAR = "#7A5C9E"
COLOR_BTN_ADJUNTAR_HOVER = "#5E4880"
COLOR_BUBBLE_INVESTIGACION = "#241F3E"
COLOR_ACCENT_INVESTIGACION = "#C4B0F5"
COLOR_MENU_FONDO = "#241C31"
COLOR_MENU_TEXTO = "#EFE8F6"


MARGEN_BURBUJA_PX = 160
WRAPLENGTH_MINIMO_PX = 220

class ChatTab(ctk.CTkFrame):
    def __init__(self, master, config: dict, on_voz_cambiada=None, on_hablar_ahora=None):
        self._ui_thread = threading.get_ident()
        self._after_jobs = set()
        self._cerrado = False
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.archivo_adjunto = None
        self.archivos_adjuntos: list = []   # [{"ruta": str, "tipo": "doc"|"img"}]
        self._dnd_activo = False
        self._run_actual = None
        self._cola_ui_trabajo = ColaUI()
        self._dialogos_tools = []
        self._sesion_autorizada = None
        self.after(30, self._bombear_ui_trabajo)
        self.generacion_abortada = False
        self._bubble_labels: list = []
        self._resize_after_id = None
        self._on_hablar_ahora = on_hablar_ahora
        self._var_modo_codigo = tk.BooleanVar(value=False)
        self._submodo_codigo = "simple"
        self._cola_voz_pendiente: list = []

        self.transcript_lines: list[str] = []
        self._mensajes: list[dict] = []
        # Historial estructurado de la sesión (se persiste y se restaura).
        self._historial_sesion: list[dict] = []
        self._canal_sesion = "chat"
        self._cargando_sesion = False
        # Estado del streaming de respuesta (texto progresivo).
        self._cola_stream = queue.Queue()
        self._cola_reasoning = queue.Queue()
        self._reasoning_texto = ""
        self._stream_item = None
        self._stream_texto = ""
        self._stream_generando = False
        self._stream_bombeando = False
        self._stream_sesion = 0
        self._guardado_pendiente = None
        # Traza del agente (panel lateral fijo).
        self._traza = None
        self._traza_cola = queue.Queue()
        self._traza_bombeando = False
        self._tarjetas_archivo = set()
        # Estado del indicador animado ("pensando"/"investigando").
        self._estado_actual = "dormido"
        self._anim_estado_job = None
        self._anim_estado_base = ""
        self._anim_estado_color = COLOR_ACCENT_SISTEMA
        self._anim_estado_paso = 0
        # Burbuja "pensando" animada dentro del propio chat.
        self._think_item = None
        self._think_job = None
        self._think_activo = False
        self._think_paso = 0
        self.ultimo_mensaje_usuario = ""
        self.ultimo_texto_adjunto = ""
        self.ultimo_modo_codigo = False
        self.ultimo_modo_investigacion = False
        self.voz_activada = bool(self.config.get("voz_activada", True))
        self._on_voz_cambiada = on_voz_cambiada
        self._construir_widgets()
        self._desbloquear_ui()
        self.btn_despertar.configure(state="normal")
        self._set_estado_modelo("dormido")
        self.monitor = SystemMonitor(self._mostrar_alerta_autonoma)

        threading.Thread(target=self._precalentar_ubicacion, daemon=True).start()
        self.caja_rapida_externa = None
        self.clipboard_watcher = ClipboardWatcher(on_click_callback=self._abrir_reparacion_rapida)
        self.clipboard_watcher.start()

        self.scroll_chat.bind("<Configure>", self._on_chat_resize, add="+")
        self.after(0, self._fijar_tamano_minimo_ventana)
        self._hero_widget = None
        self._mostrar_hero()
        self.after(350, self._restaurar_sesion_activa)

    _PATRON_LENGUAJE_JAVA = re.compile(r"\b(public\s+class|System\.out|void\s+main|package\s+\w+)\b")
    _PATRON_LENGUAJE_PYTHON = re.compile(r"\b(def\s+\w+\s*\(|import\s+\w+|print\s*\()")
    _PATRON_LENGUAJE_CPP = re.compile(r"#include|std::|cout\s*<<")
    _PATRON_LENGUAJE_CSHARP = re.compile(r"\busing\s+System\b|\bnamespace\s+\w+")
    _PATRON_LENGUAJE_SQLITE = re.compile(r'\b(SELECT\s+.*\s+FROM|INSERT\s+INTO|CREATE\s+TABLE|PRAGMA)\b', re.IGNORECASE)

    def _autodetectar_lenguaje(self, codigo: str) -> str:
        if self._PATRON_LENGUAJE_PYTHON.search(codigo):
            return "python"
        if self._PATRON_LENGUAJE_CSHARP.search(codigo):
            return "csharp"
        if self._PATRON_LENGUAJE_CPP.search(codigo):
            return "cpp"
        if self._PATRON_LENGUAJE_JAVA.search(codigo):
            return "java"
        if self._PATRON_LENGUAJE_SQLITE.search(codigo):
            return "sqlite3"
        return "java"

    def _abrir_reparacion_rapida(self, codigo_copiado: str):
        lenguaje_detectado = self._autodetectar_lenguaje(codigo_copiado)

        ventana = ctk.CTkToplevel(self)
        ventana.title("Reparar codigo rapido")
        ventana.geometry("560x650")
        ventana.minsize(460, 560)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()

        ctk.CTkLabel(ventana, text="Instrucción:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(15, 5))
        entry_instruccion = ctk.CTkEntry(ventana)
        entry_instruccion.pack(fill="x", padx=20, pady=(0, 10))
        entry_instruccion.insert(0, "Analiza el siguiente código, encuentra los errores y dame la solución:")

        ctk.CTkLabel(ventana, text="Lenguaje:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(5, 5))
        combo_lenguaje = ctk.CTkComboBox(ventana, values=["java", "python", "cpp", "csharp", "sqlite3"])
        combo_lenguaje.pack(anchor="w", padx=20, pady=(0, 10))
        combo_lenguaje.set(lenguaje_detectado)

        ctk.CTkLabel(ventana, text="Código copiado:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(5, 5))
        txt_codigo = ctk.CTkTextbox(ventana, wrap="none", height=180)
        txt_codigo.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        txt_codigo.insert("1.0", codigo_copiado)
        txt_codigo.configure(state="disabled")

        ctk.CTkLabel(ventana, text="Diagnóstico (editable):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(5, 5))
        txt_error = ctk.CTkTextbox(ventana, wrap="word", height=140)
        txt_error.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        txt_error.insert("1.0", "Cargando diagnóstico de Piston...")

        def hilo_diagnostico():
            mensaje_markdown = f"```{combo_lenguaje.get()}\n{codigo_copiado}\n```"
            try:
                resultado = verificar_codigo(mensaje_markdown)
            except Exception as e:
                resultado = f"[Aviso del Verificador: fallo al diagnosticar: {str(e)}]"

            texto_final = resultado.strip() if resultado and resultado.strip() else "No se encontraron errores reportados por Piston."

            def actualizar():
                txt_error.delete("1.0", "end")
                txt_error.insert("1.0", texto_final)

            ventana.after(0, actualizar)

        threading.Thread(target=hilo_diagnostico, daemon=True).start()

        def ensamblar_y_enviar():
            instruccion = entry_instruccion.get().strip() or "Analiza el siguiente código, encuentra los errores y dame la solución:"
            lenguaje = combo_lenguaje.get()
            error_actual = txt_error.get("1.0", "end").strip()

            mensaje_final = (
                f"{instruccion}\n\n"
                f"```{lenguaje}\n{codigo_copiado}\n```\n\n"
                f"Diagnóstico:\n{error_actual}"
            )

            ventana.destroy()

            self._var_modo_codigo.set(True)
            self._sincronizar_chip_codigo()
            self._agregar_burbuja("Tú", mensaje_final, tipo="usuario")
            self._bloquear_ui(procesando=True)

            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            self.ultimo_modo_codigo = True

            threading.Thread(
                target=self._obtener_respuesta,
                kwargs={"ejecucion": self._crear_ejecucion()},
                args=(mensaje_final, False, "", True),
                daemon=True,
            ).start()

        ctk.CTkButton(ventana, text="Enviar al asistente el código", command=ensamblar_y_enviar).pack(pady=(0, 20))

    def _crear_boton_icono(self, parent, texto: str, comando, tooltip: str = "", ancho: int = 34):
        btn = ctk.CTkButton(
            parent, text=texto, width=ancho, height=30, corner_radius=8,
            fg_color=COLOR_ICONO_FONDO, hover_color=COLOR_ICONO_HOVER,
            border_width=1, border_color=COLOR_PILL_BORDE,
            font=ctk.CTkFont(size=14), text_color=COLOR_ICONO_TEXTO,
            cursor="hand2", command=comando,
        )
        btn.pack(side="left", padx=(0, 6))
        if tooltip:
            aplicar_tooltip(btn, tooltip)
        return btn

    def _crear_menu_oscuro(self):
        return Menu(
            self, tearoff=0, bg=COLOR_MENU_FONDO, fg=COLOR_MENU_TEXTO,
            activebackground=COLOR_BTN_DESPERTAR, activeforeground="white",
            borderwidth=0,
        )

    def _construir_widgets(self):
        barra_superior = ctk.CTkFrame(self, fg_color="transparent")
        barra_superior.pack(fill="x", padx=14, pady=(14, 8))

        grupo_izq = ctk.CTkFrame(barra_superior, fg_color="transparent")
        grupo_izq.pack(side="left")

        self.pill_estado = ctk.CTkFrame(
            grupo_izq, fg_color=COLOR_PILL_FONDO, corner_radius=12,
            border_width=1, border_color=COLOR_PILL_BORDE,
        )
        self.pill_estado.pack(side="left", padx=(0, 8))
        self.lbl_estado = ctk.CTkLabel(
            self.pill_estado, text="⚪ Dormido",
            font=ctk.CTkFont(size=12), text_color="#A79BB8"
        )
        self.lbl_estado.pack(padx=10, pady=4)
        aplicar_tooltip(self.pill_estado, "Estado del modelo de chat")
        aplicar_tooltip(self.lbl_estado, "Estado del modelo de chat")

        self.pill_escucha = ctk.CTkFrame(
            grupo_izq, fg_color=COLOR_PILL_FONDO, corner_radius=12,
            border_width=1, border_color=COLOR_PILL_BORDE,
        )
        self.pill_escucha.pack(side="left", padx=(0, 8))
        self.lbl_escucha = ctk.CTkLabel(
            self.pill_escucha, text="🎙 Escuchando",
            font=ctk.CTkFont(size=12), text_color=COLOR_ROSA_SUAVE
        )
        self.lbl_escucha.pack(padx=10, pady=4)
        aplicar_tooltip(self.pill_escucha, "Escucha continua: di \"Zerai\" + tu mensaje")
        aplicar_tooltip(self.lbl_escucha, "Escucha continua: di \"Zerai\" + tu mensaje")

        self.btn_despertar = self._crear_boton_icono(
            grupo_izq, "⚡", self._despertar_modelo, "Despertar modelo (cargarlo en memoria)")
        self.btn_apagar = self._crear_boton_icono(
            grupo_izq, "💤", self._apagar_modelo, "Apagar modelo (liberar memoria)")
        self.btn_detener = self._crear_boton_icono(
            grupo_izq, "⏹", self._detener_generacion, "Detener generación")
        self.btn_detener.configure(state="disabled")
        self.btn_liberar_ram = self._crear_boton_icono(
            grupo_izq, "🧹", self._liberar_ram_manual, "Liberar RAM/VRAM")

        self.btn_toggle_voz = self._crear_boton_icono(
            grupo_izq, "🔊", self._alternar_voz, "Voz de Zerai activada (clic para silenciar)")
        self._pintar_boton_voz()

        self.btn_api_chat = self._crear_boton_icono(
            grupo_izq, "🌐", self._alternar_api_chat,
            "Modo API — chat (reemplaza Gemma por la API)", ancho=40)
        self.btn_api_code = self._crear_boton_icono(
            grupo_izq, "🧩", self._alternar_api_code,
            "Modo API — código (reemplaza Qwen por la API)", ancho=40)
        self.btn_config_api = self._crear_boton_icono(
            grupo_izq, "⚙", self._abrir_config_api,
            "Configuración del Modo API (opciones y credenciales)", ancho=40)
        self._pintar_botones_api()

        grupo_der = ctk.CTkFrame(barra_superior, fg_color="transparent")
        grupo_der.pack(side="right")

        self.btn_overflow = self._crear_boton_icono(
            grupo_der, "⋯", self._abrir_menu_overflow, "Más acciones del chat")

        # Historial de sesiones (se guardan solas al terminar cada turno).
        self._mapa_sesiones = {}
        self.combo_sesiones = ctk.CTkComboBox(
            grupo_der, values=["＋ Nueva sesión"], width=210, height=30,
            corner_radius=8, fg_color=COLOR_PILL_FONDO,
            border_width=1, border_color=COLOR_PILL_BORDE,
            button_color=COLOR_PILL_BORDE, button_hover_color=COLOR_ROSA_SUAVE,
            dropdown_fg_color=COLOR_PILL_FONDO,
            dropdown_hover_color=COLOR_PILL_BORDE,
            text_color="#EFE8F6", dropdown_text_color="#EFE8F6",
            font=ctk.CTkFont(size=11), dropdown_font=ctk.CTkFont(size=11),
            command=self._elegir_sesion,
        )
        self.combo_sesiones.pack(side="right", padx=(0, 8))
        aplicar_tooltip(self.combo_sesiones,
                        "Sesiones guardadas: elige una para retomarla")
        self._refrescar_sesiones()

        # Área de chat: conversación a la izquierda + panel FIJO del agente a
        # la derecha (pensamiento, etapas y código en vivo; nunca se mueve con
        # el scroll del chat).
        self.zona_chat = ctk.CTkFrame(self, fg_color="transparent")
        self.zona_chat.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        self.scroll_chat = ctk.CTkScrollableFrame(
            self.zona_chat, fg_color=COLOR_BG_CHAT, corner_radius=12)
        self.scroll_chat.pack(side="left", fill="both", expand=True)

        self.columna_panel = ctk.CTkFrame(self.zona_chat, fg_color="transparent")
        self.columna_panel.pack(side="right", fill="y", padx=(8, 0))

        self.btn_panel_agente = ctk.CTkButton(
            self.columna_panel, text="🛠️", width=32, height=32, corner_radius=8,
            fg_color=COLOR_PILL_FONDO, hover_color=COLOR_PILL_BORDE,
            border_width=1, border_color=COLOR_PILL_BORDE,
            text_color=COLOR_ROSA_SUAVE, font=ctk.CTkFont(size=14),
            command=self._alternar_panel_agente)
        self.btn_panel_agente.pack(side="right", anchor="n", pady=(2, 0))
        aplicar_tooltip(self.btn_panel_agente,
                        "Mostrar/ocultar panel del agente (pensamiento y etapas)")

        self.panel_agente = PanelAgente(
            self.columna_panel, on_detener=self._detener_generacion)
        self.panel_agente.pack(side="right", fill="y", padx=(0, 6))
        self.panel_agente.pack_forget()   # oculto hasta la primera generación
        self._panel_visible = False

        self.lbl_toast = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=11), text_color="#7E7191")
        self.lbl_toast.pack(fill="x", padx=18)

        frame_inferior = ctk.CTkFrame(self, fg_color="transparent")
        frame_inferior.pack(fill="x", padx=14, pady=(4, 14))
        frame_inferior.grid_columnconfigure(0, weight=1)

        # ── Fila 0: chips de adjuntos + modo código (solo si hay algo) ──
        self.fila_chips = ctk.CTkFrame(frame_inferior, fg_color="transparent")
        # se grida en _render_chips_adjuntos() cuando hay chips

        # ── Fila 1: barra de entrada compacta  📎 | entrada | 🎙 | ⋯ | ➤ ──
        barra_entrada = ctk.CTkFrame(frame_inferior, fg_color=COLOR_PILL_FONDO,
                                     corner_radius=14, border_width=1,
                                     border_color=COLOR_PILL_BORDE)
        barra_entrada.grid(row=1, column=0, sticky="ew")
        barra_entrada.grid_columnconfigure(1, weight=1)
        self.barra_entrada = barra_entrada

        self.btn_adjuntar = ctk.CTkButton(
            barra_entrada, text="📎", width=38, height=34, corner_radius=10,
            fg_color="transparent", hover_color=COLOR_ICONO_HOVER,
            text_color=COLOR_ICONO_TEXTO, font=ctk.CTkFont(size=16),
            cursor="hand2",
            command=self._adjuntar_archivo
        )
        self.btn_adjuntar.grid(row=0, column=0, padx=(8, 2), pady=4)
        aplicar_tooltip(self.btn_adjuntar,
                        "Adjuntar documentos o imágenes (varios a la vez). "
                        "También puedes ARRASTRARLOS sobre el chat.")

        self.entry_mensaje = ctk.CTkEntry(
            barra_entrada, corner_radius=10, height=36, border_width=0,
            fg_color=COLOR_BG_CHAT, text_color=COLOR_TEXTO,
            placeholder_text="Escríbeme… · arrastra imágenes o archivos aquí 📎"
        )
        self.entry_mensaje.grid(row=0, column=1, sticky="ew", padx=(4, 4), pady=4)
        self.entry_mensaje.bind("<Return>", lambda _evento: self._enviar_mensaje())

        self.btn_mic_manual = ctk.CTkButton(
            barra_entrada, text="🎙", width=38, height=34, corner_radius=10,
            fg_color="transparent", hover_color=COLOR_ICONO_HOVER,
            text_color=COLOR_ICONO_TEXTO, font=ctk.CTkFont(size=15),
            cursor="hand2",
            command=self._hablar_ahora_manual
        )
        self.btn_mic_manual.grid(row=0, column=2, padx=(2, 2), pady=4)
        aplicar_tooltip(self.btn_mic_manual, "Hablar ahora (grabar y soltar para transcribir)")

        self.btn_extra = ctk.CTkButton(
            barra_entrada, text="⋯", width=38, height=34, corner_radius=10,
            fg_color="transparent", hover_color=COLOR_ICONO_HOVER,
            text_color=COLOR_ICONO_TEXTO, font=ctk.CTkFont(size=16, weight="bold"),
            cursor="hand2",
            command=self._abrir_menu_extra
        )
        self.btn_extra.grid(row=0, column=3, padx=(2, 2), pady=4)
        aplicar_tooltip(self.btn_extra,
                        "Más: modo código, buscar en internet, enviar imagen, "
                        "buscador de archivos, depurador")

        self.btn_enviar = ctk.CTkButton(
            barra_entrada, text="➤", width=46, height=34, corner_radius=10,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            font=ctk.CTkFont(size=15, weight="bold"), text_color="white",
            cursor="hand2",
            command=self._enviar_mensaje
        )
        self.btn_enviar.grid(row=0, column=4, padx=(2, 8), pady=4)
        aplicar_tooltip(self.btn_enviar, "Enviar mensaje")

        # Zona de resaltado para drag & drop sobre toda el área de entrada.
        self._dnd_activo = False
        try:
            self.after(400, self._registrar_drag_and_drop)
        except Exception:
            pass

        self._sincronizar_chip_codigo()

    def _fijar_tamano_minimo_ventana(self):
        try:
            self.winfo_toplevel().minsize(960, 640)
        except Exception:
            pass

    def _precalentar_ubicacion(self):
        try:
            from utils.system_tools import obtener_ubicacion_actual
            obtener_ubicacion_actual()
        except Exception:
            pass

    def _hilo_preparar_voz(self):
        asegurar_piper_y_voz_default(
            callback_progreso=lambda msg: self.after(0, lambda: self._mostrar_toast(f"🔊 {msg}"))
        )

    def _calcular_wraplength(self) -> int:
        ancho = self.scroll_chat.winfo_width()
        if ancho < 100:
            ancho = self.winfo_toplevel().winfo_width() or 900
        return max(WRAPLENGTH_MINIMO_PX, ancho - MARGEN_BURBUJA_PX)

    def _on_chat_resize(self, event=None):
        if self._resize_after_id is not None:
            self.after_cancel(self._resize_after_id)
        self._resize_after_id = self.after(120, self._reajustar_burbujas)

    def _reajustar_burbujas(self):
        self._resize_after_id = None
        nuevo_wrap = self._calcular_wraplength()
        for label in self._bubble_labels:
            try:
                label.configure(wraplength=nuevo_wrap)
            except Exception:
                pass

    def _abrir_menu_overflow(self):
        menu = self._crear_menu_oscuro()
        ocupado = self._stream_generando or self.btn_enviar.cget("state") == "disabled"
        estado = "disabled" if ocupado else "normal"
        menu.add_command(label="📝  Nuevo chat", command=self._nuevo_chat, state=estado)
        menu.add_command(label="📋  Copiar chat completo", command=self._copiar_chat_completo)
        menu.add_command(label="↻  Regenerar última respuesta", command=self._regenerar_ultima_respuesta, state=estado)
        if self._sesion_autorizada:
            menu.add_separator()
            menu.add_command(label="Volver a pedir permisos", command=self.revocar_permisos_sesion)
        try:
            x = self.btn_overflow.winfo_rootx()
            y = self.btn_overflow.winfo_rooty() + self.btn_overflow.winfo_height() + 6
            menu.tk_popup(x, y)
        except Exception:
            pass

    def _sincronizar_chip_codigo(self):
        self._render_chips_adjuntos()

    def _elegir_submodo(self, modo):
        self._submodo_codigo = modo
        self._var_modo_codigo.set(True)
        self._sincronizar_chip_codigo()

    def _hablar_ahora_manual(self):
        if self._on_hablar_ahora is not None:
            try:
                self._on_hablar_ahora(self.btn_mic_manual)
            except Exception:
                pass
        else:
            self._mostrar_toast("Grabación manual no disponible")

    def _pintar_boton_voz(self):
        try:
            if self.voz_activada:
                self.btn_toggle_voz.configure(text="🔊")
                aplicar_tooltip(self.btn_toggle_voz, "Voz de Zerai activada (clic para silenciar)")
            else:
                self.btn_toggle_voz.configure(text="🔇")
                aplicar_tooltip(self.btn_toggle_voz, "Voz de Zerai silenciada (clic para activar)")
        except Exception:
            pass

    # -------------------------------------------------- Modo API

    def _pintar_boton_api(self, boton, activo: bool, tooltip: str):
        try:
            tema = obtener_tema(self.config)
            if activo:
                boton.configure(fg_color=tema.acento, text_color=tema.sobre_acento,
                                border_color=tema.acento)
                aplicar_tooltip(boton, f"{tooltip} — ACTIVO")
            else:
                boton.configure(fg_color=tema.superficie, text_color=tema.texto,
                                border_color=tema.borde)
                aplicar_tooltip(boton, f"{tooltip} — apagado")
        except Exception:
            pass

    def _pintar_botones_api(self):
        try:
            api_chat = bool(self.config.get("modo_api_chat", False))
            api_code = bool(self.config.get("modo_api_codigo", False))
        except Exception:
            api_chat = api_code = False
        self._pintar_boton_api(
            self.btn_api_chat, api_chat,
            "Modo API — chat (reemplaza Gemma por la API)")
        self._pintar_boton_api(
            self.btn_api_code, api_code,
            "Modo API — código (reemplaza Qwen por la API)")
        cuadro = getattr(self, "caja_rapida_externa", None)
        if cuadro:
            cuadro.sincronizar_proveedor()

    def _puede_activar_api(self, mostrar_aviso: bool = True, rol=None) -> bool:
        from model.provider_config import api_disponible
        try:
            available = api_disponible(obtener_config_api(rol))
        except ValueError:
            available = False
        if not available and mostrar_aviso:
            self._mostrar_toast("Configura tu proveedor en ⚙ antes de activar el Modo API")
        return available

    def _guardar_config_perfil(self) -> bool:
        try:
            guardar_configuracion(self.config)
            return True
        except Exception as e:
            print(f"[MODO API] No se pudo guardar la configuración: {e}")
            self._mostrar_toast("No se pudo guardar la configuración")
            return False

    def _activar_modo_api(self, clave: str) -> None:
        self.config[clave] = True
        self._guardar_config_perfil()
        try:
            invalidar_cache_llm()
        except Exception:
            pass
        modelo_local = MODELO_CHAT if clave == "modo_api_chat" else MODELO_CODIGO
        threading.Thread(
            target=descargar_modelo_local, args=(modelo_local,), daemon=True
        ).start()

    def _alternar_modo_api(self, clave: str, etiqueta: str) -> None:
        if not bool(self.config.get(clave, False)):
            if not self._puede_activar_api(rol="codigo" if clave == "modo_api_codigo" else "chat"):
                return
            self._activar_modo_api(clave)
            self._mostrar_toast(f"Modo API ({etiqueta}) activado")
        else:
            self.config[clave] = False
            self._guardar_config_perfil()
            try:
                invalidar_cache_llm()
            except Exception:
                pass
            self._mostrar_toast(f"Modo API ({etiqueta}) desactivado")
        self._pintar_botones_api()

    def _alternar_api_chat(self):
        self._alternar_modo_api("modo_api_chat", "chat")

    def _alternar_api_code(self):
        self._alternar_modo_api("modo_api_codigo", "código")

    def _on_switch_api(self, clave: str, switch) -> None:
        deseado = bool(switch.get())
        if deseado and clave in ("modo_api_chat", "modo_api_codigo"):
            if not self._puede_activar_api(rol="codigo" if clave == "modo_api_codigo" else "chat"):
                switch.deselect()
                return
            self._activar_modo_api(clave)
        else:
            self.config[clave] = deseado
            self._guardar_config_perfil()
            try:
                invalidar_cache_llm()
            except Exception:
                pass
        self._pintar_botones_api()

    def _abrir_config_api(self):
        from view.api_settings import abrir_config_api
        return abrir_config_api(self)

    def set_estado_escucha(self, estado: str):
        mapa = {
            "inactivo": ("🎙 Pausado", "tenue", "borde"),
            "escuchando": ("🎙 Escuchando", "texto", "borde"),
            "capturando": ("🎙 Te escucho…", "texto", "acento"),
            "interrumpido": ("🤫 Te escucho", "texto", "acento"),
            "despertado": ("✨ ¡Zerai!", "texto", "acento"),
            "cargando_modelo": ("🎙 Preparando…", "tenue", "borde"),
            "error_modelo": ("🎙 No disponible", "error", "borde"),
        }
        texto, rol, borde = mapa.get(estado, mapa["escuchando"])
        tema = obtener_tema(self.config)
        try:
            aplicar_estado(self.lbl_escucha, tema, texto, rol)
            self.pill_escucha._roles_tema = {"fg_color": "superficie", "border_color": borde}
            self.pill_escucha.configure(border_color=getattr(tema, borde))
        except Exception:
            pass

    def _abrir_menu_codigo(self):
        ventana_codigo = ctk.CTkToplevel(self)
        ventana_codigo.title("Depurador de Código")
        ventana_codigo.geometry("520x570")
        ventana_codigo.minsize(420, 500)
        ventana_codigo.transient(self.winfo_toplevel())
        ventana_codigo.grab_set()

        ctk.CTkLabel(ventana_codigo, text="Instrucción:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(15, 5))
        entry_instruccion = ctk.CTkEntry(ventana_codigo)
        entry_instruccion.pack(fill="x", padx=20, pady=(0, 10))
        entry_instruccion.insert(0, "Analiza el siguiente código, encuentra los errores y dame la solución:")

        ctk.CTkLabel(ventana_codigo, text="Lenguaje:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(5, 5))
        combo_lenguaje = ctk.CTkComboBox(ventana_codigo, values=["java", "python", "cpp", "csharp"])
        combo_lenguaje.pack(anchor="w", padx=20, pady=(0, 10))
        combo_lenguaje.set("java")

        ctk.CTkLabel(ventana_codigo, text="Pega tu código aquí:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(5, 5))
        txt_codigo = ctk.CTkTextbox(ventana_codigo, wrap="none")
        txt_codigo.pack(fill="both", expand=True, padx=20, pady=(0, 15))

        def ensamblar_y_enviar():
            instruccion = entry_instruccion.get().strip()
            lenguaje = combo_lenguaje.get()
            codigo_crudo = txt_codigo.get("1.0", "end").strip()

            if not codigo_crudo:
                return

            mensaje_final = f"{instruccion}\n\n```{lenguaje}\n{codigo_crudo}\n```"
            ventana_codigo.destroy()

            self._var_modo_codigo.set(True)
            self._sincronizar_chip_codigo()
            self._agregar_burbuja("Tú", mensaje_final, tipo="usuario")
            self._bloquear_ui(procesando=True)

            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            self.ultimo_modo_codigo = True

            threading.Thread(
                target=self._obtener_respuesta,
                kwargs={"ejecucion": self._crear_ejecucion()},
                args=(mensaje_final, False, "", True),
                daemon=True,
            ).start()

        ctk.CTkButton(ventana_codigo, text="🚀 Enviar a Zerai", command=ensamblar_y_enviar).pack(pady=(0, 20))


    def _abrir_menu_imagen(self):
        ventana_imagen = ctk.CTkToplevel(self)
        ventana_imagen.title("Enviar imagen")
        ventana_imagen.geometry("420x520")
        ventana_imagen.minsize(380, 460)
        ventana_imagen.transient(self.winfo_toplevel())
        ventana_imagen.grab_set()

        estado = {"ruta": None}

        ctk.CTkLabel(ventana_imagen, text="Mensaje (opcional):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(15, 5))
        entry_instruccion = ctk.CTkEntry(ventana_imagen)
        entry_instruccion.pack(fill="x", padx=20, pady=(0, 10))
        entry_instruccion.insert(0, "Te comparto una imagen, dime qué opinas:")

        lbl_preview = ctk.CTkLabel(
            ventana_imagen, text="Ninguna imagen seleccionada",
            text_color="#A79BB8", fg_color="transparent"
        )
        lbl_preview.pack(fill="both", expand=True, padx=20, pady=(5, 10))

        def elegir_archivo():
            ruta = filedialog.askopenfilename(
                title="Selecciona una imagen",
                filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.webp *.bmp")]
            )
            if not ruta:
                return
            estado["ruta"] = ruta
            try:
                imagen_pil = Image.open(ruta)
                imagen_pil.thumbnail((300, 300))
                imagen_ctk = ctk.CTkImage(light_image=imagen_pil, dark_image=imagen_pil, size=imagen_pil.size)
                lbl_preview.configure(image=imagen_ctk, text="")
                lbl_preview.image = imagen_ctk
            except Exception:
                nombre_archivo = ruta.replace("\\", "/").split("/")[-1]
                lbl_preview.configure(image=None, text=f"Seleccionada: {nombre_archivo}")

        ctk.CTkButton(ventana_imagen, text="📁 Elegir imagen...", command=elegir_archivo).pack(pady=(0, 10))

        def ensamblar_y_enviar():
            ruta = estado["ruta"]
            if not ruta:
                return

            instruccion = entry_instruccion.get().strip() or "Te comparto una imagen, dime qué opinas:"

            ventana_imagen.destroy()

            self._agregar_burbuja("Tú", f"{instruccion} 📷 (imagen adjunta)", tipo="usuario")

            self._bloquear_ui(procesando=True)
            self._set_estado_modelo("pensando")
            self.lbl_estado.configure(text="🖼️ Analizando imagen (esto puede tardar si se descarga el modelo)...", text_color=COLOR_ACCENT_SISTEMA)

            threading.Thread(
                target=self._hilo_procesar_imagen,
                args=(ruta, instruccion),
                daemon=True
            ).start()

        ctk.CTkButton(ventana_imagen, text="🚀 Enviar a Zerai", command=ensamblar_y_enviar).pack(pady=(0, 20))

    @trabajo_ui
    def _hilo_procesar_imagen(self, ruta: str, instruccion: str):
        try:
            en_modo_codigo = bool(getattr(self, "ultimo_modo_codigo", False))
            descripcion_visual = generar_descripcion_visual(
                ruta,
                # En modo código la imagen es una REFERENCIA de arte: se
                # analiza como director de arte (paleta, estilo, composición).
                prompt=(PROMPT_ARTE if en_modo_codigo else None),
                callback_progreso=lambda prog, msg: self.after(0, lambda: self.lbl_estado.configure(text=f"🖼️ {msg}", text_color=COLOR_ACCENT_SISTEMA))
            )

            if descripcion_visual.strip().startswith("**[No se pudo analizar"):
                self.after(0, self._finalizar_respuesta, "⚠️ Error de Visión", descripcion_visual)
                return

            mensaje_final = f"{instruccion}\n\n{descripcion_visual}"

            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            # NO se fuerza modo chat: si el usuario está en modo código, la
            # referencia visual se usa para construir (Fase 2, moodboard).
            self.ultimo_modo_codigo = en_modo_codigo

            self.after(0, lambda: self._set_estado_modelo("pensando"))

            self._obtener_respuesta(mensaje_final)

        except Exception as e:
            self.after(0, self._finalizar_respuesta, "⚠️ Error de Visión", f"Fallo al procesar la imagen: {str(e)}")

    def _abrir_menu_buscador_archivos(self):
        ruta_raiz = self.config.get("ruta_archivos") or os.path.expanduser("~/Downloads")
        indexador = FileIndexer()
        estado = {"ruta": ruta_raiz, "pesos": {}, "archivos_directos": {}, "subcarpetas": {}, "expandidos": set()}

        ventana = ctk.CTkToplevel(self)
        ventana.title("🔍 Buscador de Archivos")
        ventana.geometry("880x600")
        ventana.minsize(700, 480)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()

        barra = ctk.CTkFrame(ventana, fg_color="transparent")
        barra.pack(fill="x", padx=16, pady=(14, 8))

        lbl_ruta = ctk.CTkLabel(barra, text=f"📁 {ruta_raiz}", font=ctk.CTkFont(size=12), text_color="#CFC2DA")
        lbl_ruta.pack(side="left")

        lbl_estado_indice = ctk.CTkLabel(barra, text="Sin indexar todavía", font=ctk.CTkFont(size=11), text_color="#7E7191")
        lbl_estado_indice.pack(side="left", padx=(16, 0))

        def elegir_carpeta():
            nueva = filedialog.askdirectory(title="Selecciona la carpeta a indexar")
            if nueva:
                estado["ruta"] = nueva
                lbl_ruta.configure(text=f"📁 {nueva}")

        ctk.CTkButton(barra, text="Cambiar carpeta", width=120, corner_radius=8,
                      fg_color="transparent", border_width=1, border_color="#3A2C4E",
                      command=elegir_carpeta).pack(side="right")
        btn_reindexar = ctk.CTkButton(barra, text="🔄 Reindexar", width=110, corner_radius=8,
                                      fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
                                      command=lambda: reindexar())
        btn_reindexar.pack(side="right", padx=(0, 8))

        estilo = ttk.Style()
        estilo.theme_use("default")
        estilo.configure("Buscador.Treeview", background="#241C31", fieldbackground="#241C31",
                         foreground="white", rowheight=26, borderwidth=0)
        estilo.configure("Buscador.Treeview.Heading", background="#2A2138", foreground="#CFC2DA", borderwidth=0)
        estilo.map("Buscador.Treeview", background=[("selected", "#C2438D")])

        frame_tabla = ctk.CTkFrame(ventana, fg_color="transparent")
        frame_tabla.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        tree = ttk.Treeview(frame_tabla, columns=("tamano", "info"), show="tree headings", style="Buscador.Treeview")
        tree.heading("#0", text="Nombre")
        tree.heading("tamano", text="Tamaño")
        tree.heading("info", text="Detalle")
        tree.column("#0", width=420)
        tree.column("tamano", width=100, anchor="e")
        tree.column("info", width=250, anchor="w")

        scrollbar = ttk.Scrollbar(frame_tabla, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        def _hijos_ordenados(carpeta: str) -> list:
            carpeta = os.path.normpath(carpeta)
            entradas = []
            for sc in estado["subcarpetas"].get(carpeta, ()):
                peso = estado["pesos"].get(sc, {"tamano_bytes": 0, "num_archivos": 0})
                entradas.append(("carpeta", os.path.basename(sc), peso["tamano_bytes"],
                                 f"{peso['num_archivos']} archivo(s)", sc))
            for a in estado["archivos_directos"].get(carpeta, ()):
                entradas.append(("archivo", a["nombre"], a["tamano_bytes"], "", a["ruta"]))
            entradas.sort(key=lambda e: e[2], reverse=True)
            return entradas

        def _insertar_nodo(parent_iid: str, carpeta: str, tipo: str, nombre: str, tam: int, detalle: str, ruta_real: str):
            iid = tree.insert(parent_iid, "end", iid=ruta_real, text=f"{'📁' if tipo == 'carpeta' else '📄'} {nombre}",
                              values=(formatear_tamano(tam), detalle), tags=(tipo,))
            if tipo == "carpeta":
                tree.insert(iid, "end", iid=f"{ruta_real}::dummy", text="")
            return iid

        def poblar_arbol_raiz():
            tree.delete(*tree.get_children())
            estado["expandidos"].clear()
            for tipo, nombre, tam, detalle, ruta_real in _hijos_ordenados(estado["ruta"]):
                _insertar_nodo("", estado["ruta"], tipo, nombre, tam, detalle, ruta_real)

        def expandir_nodo(_evento=None):
            item = tree.focus()
            if not item or item in estado["expandidos"] or "::dummy" in item:
                return
            hijos = tree.get_children(item)
            if hijos and "::dummy" in hijos[0]:
                tree.delete(hijos[0])
            for tipo, nombre, tam, detalle, ruta_real in _hijos_ordenados(item):
                _insertar_nodo(item, item, tipo, nombre, tam, detalle, ruta_real)
            estado["expandidos"].add(item)

        tree.bind("<<TreeviewOpen>>", expandir_nodo)

        def doble_clic(_evento=None):
            item = tree.focus()
            if not item or "::dummy" in item:
                return
            if "archivo" in tree.item(item, "tags"):
                try:
                    os.startfile(os.path.dirname(item))
                except Exception:
                    pass

        tree.bind("<Double-1>", doble_clic)
        def abrir_en_explorador(ruta: str):
            try:
                os.startfile(ruta)
            except Exception:
                pass

        def mostrar_menu_contextual(evento):
            item = tree.identify_row(evento.y)
            if not item or "::dummy" in item:
                return
            tree.selection_set(item)
            tree.focus(item)

            es_carpeta = "carpeta" in tree.item(item, "tags")
            ruta_a_abrir = item if es_carpeta else os.path.dirname(item)

            menu = Menu(ventana, tearoff=0, bg="#241C31", fg="#EFE8F6",
                        activebackground="#C2438D", activeforeground="white", borderwidth=0)
            etiqueta = "📂 Abrir esta carpeta" if es_carpeta else "📂 Abrir carpeta contenedora"
            menu.add_command(label=etiqueta, command=lambda: abrir_en_explorador(ruta_a_abrir))
            menu.add_command(label="📋 Copiar ruta", command=lambda: self._copiar_texto(item, "Ruta copiada"))
            menu.tk_popup(evento.x_root, evento.y_root)

        tree.bind("<Button-3>", mostrar_menu_contextual)

        SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        estado["spinner_after_id"] = None
        estado["spinner_indice"] = 0

        overlay = ctk.CTkFrame(frame_tabla, fg_color=COLOR_CODE_BG, corner_radius=0)
        lbl_spinner = ctk.CTkLabel(overlay, text="", font=ctk.CTkFont(size=30))
        lbl_spinner.pack(expand=True)
        lbl_spinner_texto = ctk.CTkLabel(overlay, text="Cargando...", font=ctk.CTkFont(size=13), text_color="#CFC2DA")
        lbl_spinner_texto.pack(pady=(0, 50))

        def _animar_spinner():
            estado["spinner_indice"] = (estado["spinner_indice"] + 1) % len(SPINNER_FRAMES)
            lbl_spinner.configure(text=SPINNER_FRAMES[estado["spinner_indice"]])
            estado["spinner_after_id"] = ventana.after(80, _animar_spinner)

        def mostrar_carga(texto: str = "Cargando..."):
            lbl_spinner_texto.configure(text=texto)
            overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
            overlay.lift()
            if estado["spinner_after_id"] is None:
                _animar_spinner()

        def ocultar_carga():
            if estado["spinner_after_id"] is not None:
                ventana.after_cancel(estado["spinner_after_id"])
                estado["spinner_after_id"] = None
            overlay.place_forget()

        def iniciar_calculo_estructura(mensaje: str = "Calculando pesos de carpetas..."):
            mostrar_carga(mensaje)
            btn_reindexar.configure(state="disabled")
            threading.Thread(target=hilo_calcular_estructura, daemon=True).start()

        def hilo_calcular_estructura():
            pesos, archivos_directos, subcarpetas = calcular_estructura_carpetas(indexador.archivos, estado["ruta"])

            def terminar():
                estado["pesos"], estado["archivos_directos"], estado["subcarpetas"] = pesos, archivos_directos, subcarpetas
                poblar_arbol_raiz()
                ocultar_carga()
                btn_reindexar.configure(state="normal")

            ventana.after(0, terminar)

        def reindexar():
            mostrar_carga("Indexando disco...")
            btn_reindexar.configure(state="disabled")
            threading.Thread(target=hilo_reindexar, daemon=True).start()

        def hilo_reindexar():
            resultado = indexador.reindexar([estado["ruta"]])
            ventana.after(0, lambda: lbl_estado_indice.configure(
                text=f"{resultado['total_archivos']} archivos indexados en {resultado['segundos']}s"))
            ventana.after(0, lambda: iniciar_calculo_estructura("Calculando pesos de carpetas..."))

        def iniciar_carga_inicial():
            mostrar_carga("Cargando índice...")
            threading.Thread(target=hilo_carga_inicial, daemon=True).start()

        def hilo_carga_inicial():
            tiene_cache = indexador.cargar_cache()
            if tiene_cache:
                ventana.after(0, lambda: lbl_estado_indice.configure(text=f"{len(indexador.archivos)} archivos (caché)"))
                ventana.after(0, lambda: iniciar_calculo_estructura("Calculando pesos de carpetas..."))
            else:
                ventana.after(0, ocultar_carga)
                ventana.after(0, reindexar)

        iniciar_carga_inicial()

        frame_inferior = ctk.CTkFrame(ventana, fg_color="transparent")
        frame_inferior.pack(fill="x", padx=16, pady=(0, 14))

        def poblar_resultados_planos(lista: list, limite: int = 200):
            tree.delete(*tree.get_children())
            estado["expandidos"].clear()
            for a in lista[:limite]:
                tree.insert("", "end", iid=a["ruta"], text=f"📄 {a['nombre']}",
                            values=(formatear_tamano(a["tamano_bytes"]),
                                    datetime.fromtimestamp(a["modificado"]).strftime("%Y-%m-%d %H:%M")),
                            tags=("archivo",))

        fila_rapida = ctk.CTkFrame(frame_inferior, fg_color="transparent")
        fila_rapida.pack(fill="x", pady=(0, 8))
        entry_rapido = ctk.CTkEntry(fila_rapida, placeholder_text="Filtro rápido por nombre (instantáneo, sin IA)...")
        entry_rapido.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def filtrar_rapido(_evento=None):
            texto = entry_rapido.get().strip()
            if texto:
                poblar_resultados_planos(buscar_por_nombre(indexador.archivos, texto))
            else:
                poblar_arbol_raiz()

        entry_rapido.bind("<Return>", filtrar_rapido)
        ctk.CTkButton(fila_rapida, text="Filtrar", width=80, command=filtrar_rapido).pack(side="left", padx=(0, 8))
        ctk.CTkButton(fila_rapida, text="🌳 Árbol", width=80, command=poblar_arbol_raiz).pack(side="left")

        fila_ia = ctk.CTkFrame(frame_inferior, fg_color="transparent")
        fila_ia.pack(fill="x")
        entry_ia = ctk.CTkEntry(fila_ia, placeholder_text="Pídeselo a la IA: 'fotos de agosto', 'archivos mayores a 500MB'...")
        entry_ia.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry_ia.bind("<Return>", lambda _e: buscar_con_ia())

        combo_modelo = ctk.CTkComboBox(fila_ia, values=["Modelo Código (Qwen)", "Modelo Chat (Gemma)"], width=170)
        combo_modelo.set("Modelo Código (Qwen)")
        combo_modelo.pack(side="left", padx=(0, 8))

        lbl_estado_ia = ctk.CTkLabel(frame_inferior, text="", font=ctk.CTkFont(size=11), text_color="#7E7191")
        lbl_estado_ia.pack(anchor="w", pady=(4, 0))

        def buscar_con_ia():
            consulta = entry_ia.get().strip()
            if not consulta or not indexador.archivos:
                return
            modelo = MODELO_CODIGO_DEFAULT if "Código" in combo_modelo.get() else MODELO_CHAT_DEFAULT
            lbl_estado_ia.configure(text="Pensando...")
            threading.Thread(target=hilo_buscar_ia, args=(consulta, modelo), daemon=True).start()

        def hilo_buscar_ia(consulta: str, modelo: str):
            filtro = interpretar_consulta(consulta, modelo=modelo)
            print(f"[DEBUG BUSCADOR] Filtro resuelto: {filtro}")
            if not filtro or not filtro.get("tipo"):
                ventana.after(0, lambda: lbl_estado_ia.configure(text="No entendí la búsqueda, intenta reformular."))
                return
            try:
                coincidencias = ejecutar_filtro(indexador.archivos, filtro)
            except Exception as e:
                print(f"[ERROR BUSCADOR] Filtro inválido {filtro}: {e}")
                ventana.after(0, lambda: lbl_estado_ia.configure(text="Ocurrió un error interpretando el filtro."))
                return
            coincidencias.sort(key=lambda a: a["modificado"], reverse=True)
            ventana.after(0, lambda: poblar_resultados_planos(coincidencias))
            ventana.after(0, lambda: lbl_estado_ia.configure(text=f"{len(coincidencias)} resultado(s) — filtro: {filtro.get('tipo')}"))

        ctk.CTkButton(fila_ia, text="🔍 Buscar con IA", width=130,
                      fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
                      command=buscar_con_ia).pack(side="left")

    _PATRON_BLOQUE_CODIGO = re.compile(r"```(\w*)\n?(.*?)```", re.DOTALL)

    def _extraer_bloque_codigo(self, texto: str):
        # Elige el bloque de código MÁS GRANDE (no el primero): evita que un
        # bloque corto al inicio deje el código real "fuera" del recuadro.
        mejor = None
        for m in self._PATRON_BLOQUE_CODIGO.finditer(texto or ""):
            if mejor is None or len(m.group(2) or "") > len(mejor.group(2) or ""):
                mejor = m
        if mejor is None:
            return None

        lenguaje = (mejor.group(1) or "").strip()
        codigo = (mejor.group(2) or "").strip("\n")
        texto_antes = texto[:mejor.start()].strip()
        texto_despues = texto[mejor.end():].strip()

        return texto_antes, lenguaje, codigo, texto_despues

    def _extraer_bloque_codigo_incompleto(self, texto: str):
        """Bloque de código sin cerca de cierre (respuesta cortada).

        Delega en ``model.code_editor``; se usa solo cuando no hay ningún
        bloque cerrado, para que el markdown no quede como texto plano.
        """
        return extraer_bloque_incompleto(texto)

    def _obtener_codigo_original_para_diff(self) -> str:
        if not self.ultimo_mensaje_usuario:
            return ""
        resultado = self._extraer_bloque_codigo(self.ultimo_mensaje_usuario)
        if not resultado:
            return ""
        _, _, codigo_original, _ = resultado
        return codigo_original

    def _pintar_diff(self, txt_diff: ctk.CTkTextbox, codigo_viejo: str, codigo_nuevo: str):
        COLOR_BG_AGREGADO = COLOR_DIFF_BG_AGREGADO
        COLOR_FG_AGREGADO = COLOR_DIFF_FG_AGREGADO
        COLOR_BG_ELIMINADO = COLOR_DIFF_BG_ELIMINADO
        COLOR_FG_ELIMINADO = COLOR_DIFF_FG_ELIMINADO

        lineas_viejo = codigo_viejo.splitlines()
        lineas_nuevo = codigo_nuevo.splitlines()
        resultado_diff = difflib.ndiff(lineas_viejo, lineas_nuevo)

        widget_interno = txt_diff._textbox
        widget_interno.tag_config("agregado", background=COLOR_BG_AGREGADO, foreground=COLOR_FG_AGREGADO)
        widget_interno.tag_config("eliminado", background=COLOR_BG_ELIMINADO, foreground=COLOR_FG_ELIMINADO)

        txt_diff.configure(state="normal")
        txt_diff.delete("1.0", "end")

        for linea in resultado_diff:
            prefijo = linea[:2]
            if prefijo == "? ":
                continue

            contenido = linea[2:] if len(linea) >= 2 else linea

            if prefijo == "+ ":
                txt_diff.insert("end", contenido + "\n", ("agregado",))
            elif prefijo == "- ":
                txt_diff.insert("end", contenido + "\n", ("eliminado",))
            else:
                txt_diff.insert("end", contenido + "\n")

        txt_diff.configure(state="disabled")

        total_lineas = int(txt_diff.index("end-1c").split(".")[0])
        alto_final = max(6, min(total_lineas, 26))
        txt_diff.configure(height=alto_final * 20)

    def _mostrar_hero(self):
        self._ocultar_hero()
        try:
            nombre = (self.config.get("nombre_ia") or "Zerai").strip() or "Zerai"
            hero = ctk.CTkFrame(self.scroll_chat, fg_color="transparent")
            hero.pack(fill="both", expand=True, padx=20, pady=24)
            tarjeta = ctk.CTkFrame(
                hero, fg_color=COLOR_PILL_FONDO, corner_radius=18,
                border_width=1, border_color=COLOR_PILL_BORDE,
            )
            tarjeta.pack(expand=True)
            ctk.CTkLabel(
                tarjeta, text="✳", font=ctk.CTkFont(size=44, weight="bold"),
                text_color=COLOR_ROSA_SUAVE,
            ).pack(pady=(22, 2))
            ctk.CTkLabel(
                tarjeta, text=f"Hola, soy {nombre}",
                font=ctk.CTkFont(size=19, weight="bold"), text_color="#EFE8F6",
            ).pack()
            ctk.CTkLabel(
                tarjeta, text="Escríbeme abajo o dime mi nombre + tu mensaje 🎙",
                font=ctk.CTkFont(size=12), text_color="#A79BB8",
            ).pack(pady=(2, 8))
            fila = ctk.CTkFrame(tarjeta, fg_color="transparent")
            fila.pack(pady=(0, 20))
            for sugerencia in ("🎙 Di «Zerai…»", "💻 Modo código", "🔍 Busca archivos"):
                ctk.CTkLabel(
                    fila, text=sugerencia, font=ctk.CTkFont(size=11),
                    text_color="#CFC2DA", fg_color="#2A2138", corner_radius=10,
                ).pack(side="left", padx=5, ipadx=8, ipady=4)
            self._hero_widget = hero
        except Exception:
            pass

    def _ocultar_hero(self):
        if self._hero_widget is not None:
            try:
                self._hero_widget.destroy()
            except Exception:
                pass
            self._hero_widget = None

    def _refrescar_sesiones(self):
        """Rellena el combobox con las sesiones guardadas (más reciente primero)."""
        try:
            from services.tools import cache_proyecto
            sesiones = cache_proyecto.listar_sesiones()
        except Exception:
            sesiones = []
        self._mapa_sesiones = {}
        valores = ["＋ Nueva sesión"]
        activo = "＋ Nueva sesión"
        for s in sesiones[:40]:
            try:
                fecha = datetime.fromtimestamp(
                    s.get("ts") or 0).strftime("%d/%m %H:%M")
            except Exception:
                fecha = ""
            titulo = (s.get("titulo") or "Sesión").replace("\n", " ").strip()[:46]
            marca = "● " if s.get("activa") else "   "
            texto = f"{marca}{titulo} · {fecha}"
            base = texto
            n = 2
            while texto in self._mapa_sesiones:
                texto = f"{base} ({n})"
                n += 1
            self._mapa_sesiones[texto] = s
            valores.append(texto)
            if s.get("activa"):
                activo = texto
        try:
            self.combo_sesiones.configure(values=valores)
            self.combo_sesiones.set(activo)
        except Exception:
            pass

    def _limpiar_chat_visual(self, *, conservar_permisos=False):
        """Borra las burbujas actuales sin tocar la sesión ni el modelo."""
        if not conservar_permisos:
            self._sesion_autorizada = None
        for widget in self.scroll_chat.winfo_children():
            try:
                widget.destroy()
            except Exception:
                pass
        self._hero_widget = None
        self.transcript_lines.clear()
        self._bubble_labels.clear()
        self._mensajes.clear()
        self._tarjetas_archivo = set()
        self._stream_item = None
        try:
            self.panel_agente.pack_forget()
            self._panel_visible = False
        except Exception:
            pass

    def _cargar_sesion_en_chat(self, s: dict):
        """Re-renderiza los mensajes guardados y restaura el historial del modelo."""
        from services.tools import cache_proyecto
        from utils.workspace import ruta_base
        mensajes = s.get("mensajes")
        if not mensajes:
            mensajes = cache_proyecto.cargar_mensajes_sesion(s.get("id"))
        identidad = (os.path.realpath(ruta_base()), s.get("id"))
        self._limpiar_chat_visual(conservar_permisos=self._sesion_autorizada == identidad)
        self._historial_sesion = []
        self._cargando_sesion = True
        try:
            for m in mensajes or []:
                if not isinstance(m, dict) or not str(m.get("texto") or ""):
                    continue
                rol = str(m.get("rol") or "ia")
                tipo = str(m.get("tipo") or
                           ("usuario" if rol == "usuario"
                            else "sistema" if rol == "sistema" else "ia"))
                if tipo == "interrumpido":
                    tipo = "ia"
                autor = ("Tú" if tipo == "usuario"
                         else "Sistema" if tipo == "sistema"
                         else self.config.get("nombre_ia", "ZeraiME"))
                self._agregar_burbuja(
                    autor, str(m.get("texto") or ""), tipo=tipo,
                    persistir=False)
                self._historial_sesion.append(dict(m))
                if tipo == "usuario":
                    self.ultimo_mensaje_usuario = str(m.get("texto") or "")
        finally:
            self._cargando_sesion = False
        if not mensajes:
            self._cargando_sesion = True
            try:
                self._agregar_burbuja(
                    "Sistema",
                    "Esta sesión es anterior y no tiene mensajes guardados; "
                    "solo se restauró el proyecto y sus archivos.",
                    tipo="sistema", persistir=False)
            finally:
                self._cargando_sesion = False
        try:
            from services.ai_agent import restaurar_historial_sesion
            restaurar_historial_sesion(self._historial_sesion)
        except Exception:
            pass
        self._canal_sesion = (
            "tecnico"
            if any(str(m.get("canal") or "") == "tecnico" for m in mensajes)
            else "chat")
        self.ultimo_modo_codigo = (self._canal_sesion == "tecnico")
        from services.session_checkpoint import cargar as cargar_checkpoint
        checkpoint = s.get('checkpoint') or cargar_checkpoint(ruta_base(), s.get('id'))
        modo = checkpoint.get('modo')
        if not modo and checkpoint.get('objetivo_proyecto') and (checkpoint.get('paso') or checkpoint.get('plan')):
            modo = "constructor"
        if modo in ("chat", "simple", "constructor"):
            self._submodo_codigo = modo if modo != "chat" else "simple"
            self._var_modo_codigo.set(modo != "chat")
            self._sincronizar_chip_codigo()
            if self.caja_rapida_externa is not None:
                self.caja_rapida_externa.restaurar_modo(modo)
        if checkpoint.get('estado') not in (None, 'terminado'):
            self._agregar_burbuja('Sistema', 'Sesión recuperada: ' + checkpoint.get('estado', 'pendiente') + '. Revisa los pendientes y continúa desde los archivos guardados.', tipo='sistema', persistir=False)
            parcial = checkpoint.get('respuesta_parcial')
            if parcial and not any(m.get('rol') == 'ia' and m.get('texto') == parcial for m in self._historial_sesion):
                self._agregar_burbuja('Parcial recuperado', parcial, tipo='ia', persistir=False)
        plan = s.get("plan") or {}
        pensamiento = s.get("ultimo_pensamiento") or ""
        if plan.get("items") or pensamiento:
            try:
                self.panel_agente.cargar_contexto(
                    plan.get("items") or [], pensamiento)
                self._mostrar_panel_agente()
            except Exception:
                pass

    def _restaurar_sesion_activa(self):
        """Al abrir la app, muestra los mensajes de la sesión activa."""
        if self._stream_generando:
            return
        try:
            from services.tools import cache_proyecto
            run = getattr(self, "_run_actual", None)
            sid = run.session_id if run else cache_proyecto.sesion_activa_id()
            if not sid:
                return
            mensajes = cache_proyecto.cargar_mensajes_sesion(sid)
            s = cache_proyecto.cargar_sesion_por_id(sid) or {}
            s["id"] = sid
            s["mensajes"] = mensajes
            self._cargar_sesion_en_chat(s)
            self._refrescar_sesiones()
        except Exception:
            pass

    def _elegir_sesion(self, valor):
        self._cancelar_actual()

        """Retoma una sesión pasada y restaura su conversación."""
        try:
            from services.tools import cache_proyecto
            from services.ai_agent import reiniciar_memoria
            if valor == "＋ Nueva sesión":
                cache_proyecto.nueva_sesion("", canal="chat")
                reiniciar_memoria()
                self._limpiar_chat_visual()
                try:
                    self.panel_agente.reiniciar()
                    self.panel_agente.cargar_contexto([], "")
                except Exception:
                    pass
                self._historial_sesion.clear()
                self._canal_sesion = "chat"
                self.ultimo_modo_codigo = False
                self.ultimo_mensaje_usuario = ""
                self._agregar_burbuja(
                    "Sistema", "Sesión nueva iniciada.", tipo="sistema",
                    persistir=False)
                self._mostrar_hero()
                try:
                    self.lbl_toast.configure(text="Sesión nueva iniciada.")
                except Exception:
                    pass
                self._refrescar_sesiones()
                return
            s = self._mapa_sesiones.get(valor)
            if not s:
                return
            s = cache_proyecto.retomar_sesion(s["id"]) or s
            self._cargar_sesion_en_chat(s)
            archivos = s.get("archivos") or []
            detalle = (("\nArchivos: " + ", ".join(str(a) for a in archivos[:8]))
                       if archivos else "")
            texto = f"Sesión retomada: {s.get('titulo', '')[:80]}{detalle}"
            try:
                self.lbl_toast.configure(
                    text="🔁 Sesión retomada; escribe qué sigue.")
            except Exception:
                pass
            self._agregar_burbuja(
                "Sistema", texto, tipo="sistema", persistir=False)
            self._refrescar_sesiones()
        except Exception as e:
            try:
                self.lbl_toast.configure(
                    text=f"No pude retomar la sesión: {e}")
            except Exception:
                pass

    def _persistir_mensaje(self, rol: str, texto: str, tipo: str):
        """Guarda el mensaje en la sesión activa (archivo por sesión)."""
        if self._cargando_sesion or not str(texto or "").strip():
            return
        try:
            from services.tools import cache_proyecto
            run = getattr(self, '_run_actual', None)
            sid = run.session_id if run else cache_proyecto.sesion_activa_id()
            if not sid:
                sid = cache_proyecto.nueva_sesion(
                    "", canal=self._canal_sesion)
            if run and run.cancel_event.is_set() and rol == "ia":
                tipo = "interrumpido"
            if not cache_proyecto.agregar_mensaje_sesion(
                    sid, rol, texto, tipo, self._canal_sesion):
                self._mostrar_toast("No se pudo persistir el mensaje; conserva una copia del texto")
            self._historial_sesion.append({
                "rol": rol, "texto": texto, "tipo": tipo,
                "canal": self._canal_sesion, "ts": time.time(),
            })
        except Exception:
            pass

    def _agregar_burbuja(self, autor: str, texto: str, tipo: str = "ia",
                         registrar_transcript: bool = True,
                         persistir: bool = True):
        hora_str = datetime.now().strftime("%H:%M")

        # Con registrar_transcript=False la burbuja es un lienzo temporal
        # (streaming): el transcript se escribe al finalizar con el texto
        # real, no con el marcador inicial.
        if registrar_transcript:
            self.transcript_lines.append(f"[{hora_str}] {autor}: {texto}")
            indice_transcript = len(self.transcript_lines) - 1
        else:
            indice_transcript = -1

        if tipo != "sistema":
            self._ocultar_hero()

        if tipo == "sistema":
            pill = ctk.CTkFrame(self.scroll_chat, fg_color=COLOR_BUBBLE_SISTEMA, corner_radius=14)
            pill.pack(anchor="center", padx=10, pady=6)
            ctk.CTkLabel(
                pill, text=f"⚙ {texto}", font=ctk.CTkFont(size=11),
                text_color=COLOR_ACCENT_SISTEMA
            ).pack(padx=14, pady=6)
            aplicar_chat(pill, obtener_tema(self.config))
            self._auto_scroll()
            return

        es_usuario = (tipo == "usuario")
        color_fondo = COLOR_BUBBLE_USUARIO if es_usuario else COLOR_BUBBLE_IA
        color_autor = COLOR_ACCENT_USUARIO if es_usuario else COLOR_ACCENT_IA
        color_avatar = COLOR_AVATAR_USUARIO if es_usuario else COLOR_AVATAR_IA
        color_borde = "#4A3F6E" if es_usuario else "#6E2A52"
        alineacion = "e" if es_usuario else "w"
        inicial = "T" if es_usuario else (autor[:1].upper() if autor else "IA")

        es_burbuja_ancha = tipo == "ia" and any(
            bloque.lenguaje is not None for bloque in bloques_markdown(texto))

        contenedor = ctk.CTkFrame(self.scroll_chat, fg_color="transparent")
        if es_burbuja_ancha:
            contenedor.pack(fill="x", padx=(10, 10), pady=5)
        else:
            contenedor.pack(
                anchor=alineacion,
                padx=(60, 10) if es_usuario else (10, 60),
                pady=5,
                fill="none",
            )

        fila = ctk.CTkFrame(contenedor, fg_color="transparent")
        if es_burbuja_ancha:
            fila.pack(fill="x")
        else:
            fila.pack(anchor=alineacion)

        avatar = ctk.CTkLabel(
            fila, text=inicial, width=28, height=28, corner_radius=14,
            fg_color=color_avatar, text_color="white", font=ctk.CTkFont(size=12, weight="bold")
        )

        burbuja = ctk.CTkFrame(
            fila, fg_color=color_fondo, corner_radius=14,
            border_width=1, border_color=color_borde,
        )

        if es_usuario:
            if es_burbuja_ancha:
                burbuja.pack(side="left", fill="x", expand=True)
            else:
                burbuja.pack(side="left")
            avatar.pack(side="left", padx=(8, 0))
        else:
            avatar.pack(side="left")
            if es_burbuja_ancha:
                burbuja.pack(side="left", fill="x", expand=True, padx=(8, 0))
            else:
                burbuja.pack(side="left", padx=(8, 0))

        header = ctk.CTkFrame(burbuja, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(8, 0))

        ctk.CTkLabel(
            header, text=autor, font=ctk.CTkFont(size=11, weight="bold"), text_color=color_autor
        ).pack(side="left")

        ctk.CTkLabel(
            header, text=hora_str, font=ctk.CTkFont(size=9), text_color=COLOR_TEXTO_HORA
        ).pack(side="left", padx=(6, 0))

        item = {
            "tipo": tipo, "autor": autor, "texto": texto,
            "contenedor": contenedor, "burbuja": burbuja,
            "label": None, "indice_transcript": indice_transcript,
            "_editando": False,
        }
        self._mensajes.append(item)
        if persistir:
            self._persistir_mensaje(
                "usuario" if tipo == "usuario" else "ia", texto, tipo)

        # El botón copiar lee item["texto"] al pulsarlo (no el texto de
        # creación), así sigue copiando bien tras streaming o ediciones.
        ctk.CTkButton(
            header, text="⧉", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="#7E7191", hover_color="#3A2C4E",
            font=ctk.CTkFont(size=11),
            command=lambda item=item: self._copiar_texto(
                item["texto"], "Mensaje copiado")
        ).pack(side="right")

        ctk.CTkButton(
            header, text="REPETIR", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="#7E7191", hover_color="#3A2C4E",
            font=ctk.CTkFont(size=11),
            command=lambda item=item: self._repetir_en_voz_alta(item)
        ).pack(side="right", padx=(0, 4))

        ctk.CTkButton(
            header, text="EDITAR MENSAJE", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="#7E7191", hover_color="#3A2C4E",
            font=ctk.CTkFont(size=11),
            command=lambda item=item: self._iniciar_edicion_burbuja(item)
        ).pack(side="right", padx=(0, 4))

        if not es_burbuja_ancha:
            label_texto = ctk.CTkLabel(
                burbuja, text=texto, justify="left", wraplength=self._calcular_wraplength(), anchor="w"
            )
            label_texto.pack(fill="x", padx=12, pady=(2, 10))
            self._bubble_labels.append(label_texto)
            item["label"] = label_texto

        else:
            labels = mostrar_markdown(burbuja, texto, self._copiar_texto,
                                      ancho=self._calcular_wraplength(),
                                      tema=obtener_tema(self.config))
            self._bubble_labels.extend(labels)
            if labels:
                item["label"] = labels[-1]
            else:
                item["label"] = ctk.CTkLabel(burbuja, text="", height=1)

        aplicar_chat(contenedor, obtener_tema(self.config))
        self._auto_scroll()

    def _auto_scroll(self):
        self.scroll_chat.update_idletasks()
        self.after(10, self._hacer_scroll_abajo)

    def _hacer_scroll_abajo(self):
        try:
            self.scroll_chat._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    # ------------------------------------------- streaming de respuesta

    def _iniciar_pensando(self, item=None, autor=None):
        """Muestra (o reutiliza) una burbuja con animación de 'pensando'."""
        self._detener_pensando()
        if item is None:
            autor = autor or self.config.get("nombre_ia", "ZeraiME")
            self._agregar_burbuja(autor, "", tipo="ia", registrar_transcript=False)
            item = self._mensajes[-1] if self._mensajes else None
        self._think_item = item
        self._think_paso = 0
        self._think_activo = True
        self._animar_pensando()

    def _animar_pensando(self):
        if not self._think_activo:
            return
        item = self._think_item
        if not isinstance(item, dict) or item.get("label") is None:
            self._think_activo = False
            return
        simbolos = ("✳", "✧", "✦", "✧")
        paso = self._think_paso
        try:
            simbolo = simbolos[paso % len(simbolos)]
            puntos = "." * (1 + (paso % 3))
            item["label"].configure(text=f"{simbolo} Pensando{puntos}",
                                    text_color=COLOR_ACCENT_IA)
        except Exception:
            pass
        self._think_paso = paso + 1
        try:
            self._think_job = self.after(420, self._animar_pensando)
        except Exception:
            self._think_job = None

    def _detener_pensando(self):
        self._think_activo = False
        job = getattr(self, "_think_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
            self._think_job = None

    def _retirar_pensando(self):
        """Quita la burbuja de 'pensando' (para investigación)."""
        item = self._think_item
        self._detener_pensando()
        self._think_item = None
        if not isinstance(item, dict):
            return
        try:
            if item in self._mensajes:
                self._mensajes.remove(item)
        except Exception:
            pass
        try:
            lbl = item.get("label")
            if lbl is not None and lbl in self._bubble_labels:
                self._bubble_labels.remove(lbl)
        except Exception:
            pass
        try:
            item.get("contenedor").destroy()
        except Exception:
            pass

    def _vaciar_cola_stream(self):
        for cola in (self._cola_stream, self._cola_reasoning):
            try:
                while True:
                    cola.get_nowait()
            except queue.Empty:
                pass
            except Exception:
                pass
        self._reasoning_texto = ""

    # ------------------------------------------- traza del agente (chat)

    def _vaciar_cola_traza(self):
        try:
            while True:
                self._traza_cola.get_nowait()
        except queue.Empty:
            pass
        except Exception:
            pass

    def _alternar_panel_agente(self):
        if self._panel_visible:
            try:
                self.panel_agente.pack_forget()
            except Exception:
                pass
            self._panel_visible = False
        else:
            self._mostrar_panel_agente()

    def _mostrar_panel_agente(self):
        try:
            if not self._panel_visible:
                self.panel_agente.pack(side="right", fill="y", padx=(0, 6),
                                       before=self.btn_panel_agente)
                self._panel_visible = True
        except Exception:
            pass

    def _crear_traza(self, sesion=None):
        """La traza ya no es una burbuja dentro del chat: es el panel lateral
        fijo (no se queda atrás cuando la respuesta crece)."""
        if sesion is not None and sesion != self._stream_sesion:
            return
        try:
            self.panel_agente.reiniciar()
            self._mostrar_panel_agente()
            self._traza = self.panel_agente
        except Exception:
            self._traza = None
            return
        self._vaciar_cola_traza()
        if not self._traza_bombeando:
            self._traza_bombeando = True
            try:
                self.after(90, self._bombear_traza)
            except Exception:
                self._traza_bombeando = False

    def _bombear_traza(self):
        try:
            traza = self._traza
            if traza is None:
                self._traza_bombeando = False
                return
            while True:
                ses, ev = self._traza_cola.get_nowait()
                if ses == self._stream_sesion:
                    traza.agregar_evento(ev)
                    if (ev or {}).get("tipo") == "pensamiento":
                        try:
                            from services.tools import cache_proyecto
                            cache_proyecto.guardar_pensamiento_sesion(
                                ev.get("texto") or "")
                        except Exception:
                            pass
                    # Tarjeta de archivo entregable DENTRO del chat.
                    if (ev or {}).get("tipo") == "archivo":
                        clave = (ev.get("nombre"), ev.get("accion"))
                        if clave not in self._tarjetas_archivo:
                            self._tarjetas_archivo.add(clave)
                            self.after(0, self._agregar_tarjeta_archivo,
                                       ev.get("nombre", ""),
                                       ev.get("accion", ""))
        except queue.Empty:
            pass
        except Exception:
            pass
        if self._traza is not None:
            try:
                self.after(90, self._bombear_traza)
            except Exception:
                self._traza_bombeando = False
        else:
            self._traza_bombeando = False

    def _cerrar_traza(self, texto_final: str = None):
        traza = self._traza
        self._traza = None
        if traza is None:
            return
        try:
            if texto_final is not None:
                traza.finalizar(texto_final)
        except Exception:
            pass
        try:
            traza.detener_animaciones()
        except Exception:
            pass

    def _preparar_burbuja_stream(self, autor: str, sesion=None):
        """Crea la burbuja temporal del streaming (siempre en hilo UI)."""
        try:
            if sesion is not None and sesion != self._stream_sesion:
                return
            self._stream_texto = ""
            self._stream_item = None
            self._agregar_burbuja(autor, "", tipo="ia",
                                  registrar_transcript=False)
            if self._mensajes:
                self._stream_item = self._mensajes[-1]
        except Exception:
            self._stream_item = None
            return
        self._iniciar_pensando(self._stream_item)
        if not self._stream_bombeando:
            self._stream_bombeando = True
            try:
                self.after(80, self._bombear_stream)
            except Exception:
                self._stream_bombeando = False

    def _bombear_stream(self):
        """Pasa los fragmentos a la burbuja unas 12 veces por segundo."""
        try:
            if not self._stream_generando:
                self._vaciar_cola_stream()
                self._stream_bombeando = False
                return
            self._drenar_cola_reasoning()
            self._drenar_cola_stream()
        except Exception:
            pass
        finally:
            if self._stream_generando:
                try:
                    self.after(80, self._bombear_stream)
                except Exception:
                    self._stream_bombeando = False
            else:
                self._stream_bombeando = False

    def _drenar_cola_reasoning(self):
        """Muestra en vivo la cadena de pensamiento del modelo (CoT)."""
        acumulado = None
        try:
            while True:
                ses, trozo = self._cola_reasoning.get_nowait()
                if ses == self._stream_sesion and trozo:
                    acumulado = (acumulado or "") + trozo
        except queue.Empty:
            pass
        except Exception:
            return
        if not acumulado:
            return
        self._reasoning_texto = (self._reasoning_texto or "") + acumulado
        if self._traza is not None:
            try:
                self._traza.actualizar_pensamiento(self._reasoning_texto)
            except Exception:
                pass

    def _drenar_cola_stream(self):
        """Pinta el último texto visible recibido (snapshot completo).

        El backend ya envía el texto corregido completo en cada emisión, así
        que basta quedarse con el más reciente de la cola.
        """
        item = self._stream_item
        if not isinstance(item, dict):
            return
        sesion = self._stream_sesion
        ultimo = None
        try:
            while True:
                ses, trozo = self._cola_stream.get_nowait()
                if ses == sesion and trozo is not None:
                    ultimo = trozo
        except queue.Empty:
            pass
        except Exception:
            return
        if ultimo is None:
            return
        # Nunca mostrar bloques [TOOL] crudos: se limpian y se pone placeholder.
        try:
            raw = ultimo or ""
            if self._traza is not None:
                try:
                    self._traza.actualizar_stream(raw)
                except Exception:
                    pass
            limpio = _limpiar_bloques_tool(raw)
            if "[TOOL" in raw.upper():
                limpio = (limpio.rstrip() + "\n\n🔧 usando herramienta…"
                          if limpio.strip() else "🔧 usando herramienta…")
            # Si el modelo NO expone razonamiento (p. ej. local), mostramos su
            # texto en vivo en la burbuja de pensamiento para no parecer colgado.
            if (self._traza is not None and limpio.strip()
                    and not self._reasoning_texto):
                try:
                    self._traza.actualizar_pensamiento(limpio)
                except Exception:
                    pass
            ultimo = limpio
        except Exception:
            pass
        # Llegó contenido real: se apaga la animación de "pensando".
        self._detener_pensando()
        self._stream_texto = ultimo
        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.actualizar_parcial(ultimo)
        try:
            item["texto"] = ultimo
            self._pintar_stream_incremental(item, ultimo)
        except Exception:
            pass

    # ------------------------------------------------------------------ stream

    def _pintar_stream_incremental(self, item: dict, texto: str):
        """Pinta el snapshot del stream con APPEND incremental (sin parpadeo).

        Antes se reconfiguraba un CTkLabel con TODO el texto cada 80 ms (y se
        forzaba scroll al fondo siempre): relayout completo = parpadeo. Ahora
        el cuerpo es un CTkTextbox y solo se inserta lo nuevo; el scroll solo
        sigue si el usuario ya estaba abajo.
        """
        caja = item.get("stream_box")
        if caja is None:
            try:
                burbuja = item.get("burbuja")
                label = item.get("label")
                if burbuja is None:
                    return
                # La burbuja de streaming se vuelve ancha (como las de código)
                # para dar espacio al texto que viene.
                cont = item.get("contenedor")
                if cont is not None:
                    try:
                        cont.pack_configure(fill="x", padx=(10, 10), pady=5)
                        fila = cont.winfo_children()[0]
                        fila.pack_configure(fill="x")
                        burbuja.pack_configure(side="left", fill="x",
                                               expand=True, padx=(8, 0))
                    except Exception:
                        pass
                caja = ctk.CTkTextbox(
                    burbuja, wrap="word", height=34,
                    font=ctk.CTkFont(size=13), fg_color=COLOR_BUBBLE_IA,
                    text_color=COLOR_TEXTO, border_width=0,
                    activate_scrollbars=False)
                caja.pack(fill="x", padx=12, pady=(2, 10))
                if label is not None:
                    label.pack_forget()
                item["stream_box"] = caja
                item["_stream_pintado"] = ""
            except Exception:
                return
        pintado = item.get("_stream_pintado", "")
        if texto == pintado:
            return
        cerca_del_final = True
        try:
            pos = self.scroll_chat._parent_canvas.yview()
            cerca_del_final = pos[1] >= 0.92
        except Exception:
            pass
        try:
            caja.configure(state="normal")
            if not pintado:
                caja.delete("1.0", "end")
                caja.insert("1.0", texto)
            elif texto.startswith(pintado):
                caja.insert("end", texto[len(pintado):])
            else:
                prefijo = os.path.commonprefix([pintado, texto])
                linea = prefijo.count("\n")
                col = len(prefijo) - (prefijo.rfind("\n") + 1)
                caja.delete(f"1.0 + {linea} lines + {col} chars", "end")
                caja.insert("end", texto[len(prefijo):])
            caja.configure(state="disabled")
            item["_stream_pintado"] = texto
            try:
                caja.see("end")
            except Exception:
                pass
        except Exception:
            try:
                caja.configure(state="disabled")
            except Exception:
                pass
            return
        # Altura en pasos (no por píxel) para no hacer relayout en cada bomba.
        try:
            lineas_visibles = texto.count("\n") + 1
            alto_deseado = min(34 + (lineas_visibles + 1) * 20, 420)
            alto_actual = int(caja.cget("height") or 34)
            if abs(alto_deseado - alto_actual) >= 20:
                caja.configure(height=alto_deseado)
        except Exception:
            pass
        if cerca_del_final:
            try:
                self.scroll_chat.update_idletasks()
                self.scroll_chat._parent_canvas.yview_moveto(1.0)
            except Exception:
                pass

    def _retirar_burbuja_stream(self):
        """Quita la burbuja temporal (p. ej. para reconstruirla con código)."""
        item = self._stream_item
        self._stream_item = None
        if self._think_item is item:
            self._think_item = None
        self._detener_pensando()
        if not isinstance(item, dict):
            return
        try:
            if item in self._mensajes:
                self._mensajes.remove(item)
        except Exception:
            pass
        try:
            for lbl in [item.get("label")] + list(item.get("labels_extra") or []):
                if lbl is not None and lbl in self._bubble_labels:
                    self._bubble_labels.remove(lbl)
        except Exception:
            pass
        try:
            item.get("contenedor").destroy()
        except Exception:
            pass

    def _finalizar_burbuja_stream(self, autor: str, texto_final: str):
        """Fija el texto final limpio en la burbuja del streaming.

        Sin bloque de código se reutiliza la burbuja ya pintada; con código
        se reconstruye con el render completo. Siempre deja transcript e
        item coherentes para copiar/repetir/editar.
        """
        item = self._stream_item
        self._stream_item = None
        if self._think_item is item:
            self._think_item = None
        self._detener_pensando()
        self._stream_texto = ""
        self._vaciar_cola_stream()
        _tiene_codigo = any(b.lenguaje is not None for b in bloques_markdown(texto_final or ""))
        if isinstance(item, dict) and not _tiene_codigo:
            try:
                item["texto"] = texto_final
                caja = item.pop("stream_box", None)
                if caja is not None:
                    # Vuelve al label normal (una sola vez, sin parpadeo).
                    try:
                        caja.destroy()
                    except Exception:
                        pass
                item.pop("_stream_pintado", None)
                if item.get("label") is not None:
                    item["label"].configure(text=texto_final,
                                            text_color=COLOR_TEXTO)
                    if not item["label"].winfo_manager():
                        item["label"].pack(fill="x", padx=12, pady=(2, 10))
                hora_str = datetime.now().strftime("%H:%M")
                self.transcript_lines.append(
                    f"[{hora_str}] {autor}: {texto_final}")
                item["indice_transcript"] = len(self.transcript_lines) - 1
                self._persistir_mensaje("ia", texto_final, "ia")
                self._auto_scroll()
                return
            except Exception:
                pass
        # Con código (o si algo falló): reconstrucción idéntica a la de hoy.
        self._retirar_burbuja_stream()
        self._agregar_burbuja(autor, texto_final, tipo="ia")
    def _repetir_en_voz_alta(self, item: dict):
        hablar(
            item["texto"], self.config.get("voz_tts"),
            self.config.get("voz_velocidad", 1.0),
            self.config.get("voz_tono", 0.0),
            self.config.get("voz_dinamismo", 0.0),
        )

    def _iniciar_edicion_burbuja(self, item: dict):
        if item.get("_editando"):
            return
        item["_editando"] = True

        label = item["label"]
        burbuja = item["burbuja"]
        texto_actual = item["texto"]

        label.pack_forget()

        caja_edicion = ctk.CTkTextbox(
            burbuja, height=90, wrap="word",
            fg_color=COLOR_CODE_BG, corner_radius=8
        )
        caja_edicion.pack(fill="x", padx=12, pady=(2, 6))
        caja_edicion.insert("1.0", texto_actual)
        caja_edicion.focus_set()

        fila_botones = ctk.CTkFrame(burbuja, fg_color="transparent")
        fila_botones.pack(fill="x", padx=12, pady=(0, 10))

        def guardar():
            nuevo_texto = caja_edicion.get("1.0", "end").strip()
            if not nuevo_texto:
                nuevo_texto = texto_actual
            self._aplicar_edicion_burbuja(item, nuevo_texto)
            caja_edicion.destroy()
            fila_botones.destroy()
            label.pack(fill="x", padx=12, pady=(2, 10))
            item["_editando"] = False

        def cancelar():
            caja_edicion.destroy()
            fila_botones.destroy()
            label.pack(fill="x", padx=12, pady=(2, 10))
            item["_editando"] = False

        ctk.CTkButton(
            fila_botones, text="✓ Guardar", width=90, height=26, corner_radius=6,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=guardar
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            fila_botones, text="✕ Cancelar", width=90, height=26, corner_radius=6,
            fg_color="transparent", border_width=1, border_color="#3A2C4E", text_color="#CFC2DA",
            hover_color="#3A2C4E",
            command=cancelar
        ).pack(side="left")

    def _aplicar_edicion_burbuja(self, item: dict, nuevo_texto: str):
        item["texto"] = nuevo_texto
        item["label"].configure(text=nuevo_texto)

        idx = item["indice_transcript"]
        if 0 <= idx < len(self.transcript_lines):
            linea_anterior = self.transcript_lines[idx]
            hora_str = linea_anterior.split("]", 1)[0].strip("[") if "]" in linea_anterior else datetime.now().strftime("%H:%M")
            self.transcript_lines[idx] = f"[{hora_str}] {item['autor']}: {nuevo_texto} (editado)"

        ultimas_ia = [m for m in self._mensajes if m["tipo"] == "ia"]
        es_la_ultima_ia = bool(ultimas_ia) and ultimas_ia[-1] is item
        if es_la_ultima_ia:
            editar_ultimo_mensaje_ia(nuevo_texto)

        self._mostrar_toast("✎ Mensaje editado")
    def _regenerar_ultima_respuesta(self):
        if self.btn_enviar.cget("state") == "disabled":
            return

        ultimas_ia = [m for m in self._mensajes if m["tipo"] == "ia"]
        if not ultimas_ia:
            self._mostrar_toast("No hay ninguna respuesta de Zerai para regenerar")
            return

        if not self.ultimo_mensaje_usuario:
            self._mostrar_toast("No tengo el mensaje original para regenerar")
            return

        ultimo_item = ultimas_ia[-1]

        try:
            ultimo_item["contenedor"].destroy()
        except Exception:
            pass

        if ultimo_item in self._mensajes:
            self._mensajes.remove(ultimo_item)

        labels_a_quitar = [ultimo_item.get("label")] + list(
            ultimo_item.get("labels_extra", [])
        )

        for lbl in labels_a_quitar:
            if lbl is not None and lbl in self._bubble_labels:
                self._bubble_labels.remove(lbl)

        idx = ultimo_item["indice_transcript"]
        if 0 <= idx < len(self.transcript_lines):
            self.transcript_lines[idx] = ""

        if not self.ultimo_modo_investigacion:
            deshacer_ultimo_turno()

        self._agregar_burbuja("Sistema", "Regenerando respuesta...", tipo="sistema")
        self._bloquear_ui(procesando=True)

        if self.ultimo_modo_investigacion:
            threading.Thread(
                target=self._hilo_investigacion,
                args=(self.ultimo_mensaje_usuario,),
                daemon=True,
            ).start()
        else:
            threading.Thread(
                target=self._obtener_respuesta,
                kwargs={"ejecucion": self._crear_ejecucion()},
                args=(
                    self.ultimo_mensaje_usuario,
                    False,
                    self.ultimo_texto_adjunto,
                    self.ultimo_modo_codigo
                ),
                daemon=True,
            ).start()

    def _enviar_investigacion(self):
        if self.btn_enviar.cget("state") == "disabled":
            return

        mensaje_crudo = self.entry_mensaje.get().strip()

        if not mensaje_crudo:
            self._mostrar_toast("Escribe primero el tema que quieres investigar")
            return

        self._iniciar_investigacion(mensaje_crudo)

    def enviar_investigacion_api(self, consulta):
        """Comparte la sesión y la cancelación del cuadro sin mostrar la pestaña."""
        if not consulta.strip() or self._stream_generando or self.btn_enviar.cget("state") == "disabled":
            return False
        self.generacion_abortada = False
        self._guardado_pendiente = None
        self._canal_sesion = "chat"
        run = self._crear_ejecucion()
        self._agregar_burbuja("Tú", f"Investigación: {consulta}", tipo="usuario")
        self._bloquear_ui(procesando=True)
        self._set_estado_modelo("investigando")
        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.iniciar()
            self.caja_rapida_externa.estado("Investigando con API")
        threading.Thread(target=self._investigar_desde_cuadro, args=(consulta,),
                         kwargs={"ejecucion": run}, daemon=True).start()
        return True

    @trabajo_ui
    def _investigar_desde_cuadro(self, consulta):
        run = actual()

        def fase(texto):
            if self.caja_rapida_externa is not None:
                self._encolar_ui(run.run_id, self.caja_rapida_externa.estado, texto)

        try:
            resultado = generar_investigacion_profunda(consulta, callback_progreso=fase, api=True)
            texto = (self._formatear_investigacion_texto(resultado) if resultado.get("ok")
                     else resultado.get("mensaje") or "No se pudo completar la investigación.")
        except Exception as exc:
            resultado = {}
            texto = f"Error de investigación: {exc}"
        if not run.cancel_event.is_set():
            self._encolar_ui(run.run_id, self._finalizar_respuesta,
                             run.config.get("nombre_ia", "Zerai"), texto, run.run_id,
                             resultado.get("respuesta_voz") or texto)

    def _iniciar_investigacion(self, mensaje_crudo: str):
        mensaje = inyectar_identidad_oculta(mensaje_crudo)

        self._agregar_burbuja(
            "Tú",
            f"🧠 Investigación: {mensaje}",
            tipo="usuario"
        )

        self.entry_mensaje.delete(0, "end")
        self._quitar_archivo()

        self.ultimo_mensaje_usuario = mensaje
        self.ultimo_texto_adjunto = ""
        self.ultimo_modo_codigo = False
        self.ultimo_modo_investigacion = True

        self._bloquear_ui(procesando=True)
        self._set_estado_modelo("investigando")
        # Burbuja "pensando" animada dentro del chat durante la investigación.
        self._iniciar_pensando(autor=self.config.get("nombre_ia", "ZeraiME"))

        threading.Thread(
            target=self._hilo_investigacion,
            args=(mensaje,),
            daemon=True
        ).start()

    def _hilo_investigacion(self, mensaje: str):
        try:
            print(f"[CHAT] Lanzando investigación profunda: {mensaje}")

            def _progreso(fase: str):
                try:
                    self.after(0, self._set_fase_investigacion, fase)
                except Exception:
                    pass

            resultado = generar_investigacion_profunda(
                mensaje, callback_progreso=_progreso)
        except Exception as e:
            resultado = {
                "ok": False,
                "mensaje": f"Excepción en investigación: {str(e)}"
            }

        self.after(0, self._finalizar_investigacion, resultado)

    def _finalizar_investigacion(self, resultado: dict):
        self._retirar_pensando()
        if self.generacion_abortada:
            self.generacion_abortada = False
            if self.caja_rapida_externa is not None:
                self.caja_rapida_externa._volver_a_modo_escritura()
            return

        autor = self.config.get("nombre_ia", "ZeraiME")

        if not resultado.get("ok"):
            mensaje_error = (
                    resultado.get("mensaje")
                    or resultado.get("error")
                    or "No pude completar la investigación."
            )

            self._agregar_burbuja(autor, mensaje_error, tipo="ia")
            self._desbloquear_ui()

            if self.caja_rapida_externa is not None:
                self.caja_rapida_externa.mostrar_respuesta(mensaje_error)

            if self.voz_activada:
                hablar(
                    mensaje_error,
                    self.config.get("voz_tts"),
                    self.config.get("voz_velocidad", 1.0),
                    self.config.get("voz_tono", 0.0),
                    self.config.get("voz_dinamismo", 0.0),
                )
            return

        self._agregar_burbuja_investigacion(resultado)
        self._desbloquear_ui()

        texto_voz = resultado.get("respuesta_voz", "Investigación completada.")

        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.mostrar_respuesta(self._formatear_investigacion_texto(resultado))

        if self.voz_activada:
            hablar(
                texto_voz,
                self.config.get("voz_tts"),
                self.config.get("voz_velocidad", 1.0),
                self.config.get("voz_tono", 0.0),
                self.config.get("voz_dinamismo", 0.0),
            )

    def _formatear_investigacion_texto(self, resultado: dict) -> str:
        datos = resultado.get("datos", {})
        fuentes = resultado.get("fuentes", [])

        lineas = []

        titulo = datos.get("titulo", "Investigación")
        lineas.append(titulo)
        lineas.append("")

        if datos.get("nivel_confianza"):
            lineas.append(f"Confianza: {datos.get('nivel_confianza')}")
            lineas.append("")

        if datos.get("resumen"):
            lineas.append("Resumen:")
            lineas.append(datos["resumen"])
            lineas.append("")

        if datos.get("notacion_matematica"):
            lineas.append("Definición formal / Fórmula:")
            lineas.append(datos["notacion_matematica"])
            lineas.append("")

        if datos.get("ejemplo_practico"):
            lineas.append("Ejemplo práctico paso a paso:")
            lineas.append(datos["ejemplo_practico"])
            lineas.append("")

        if datos.get("ejemplo_codigo"):
            lineas.append("Ejemplo de código:")
            lineas.append(datos["ejemplo_codigo"])
            lineas.append("")

        if datos.get("puntos_clave"):
            lineas.append("Puntos clave:")
            for punto in datos["puntos_clave"]:
                lineas.append(f"- {punto}")
            lineas.append("")

        if datos.get("aplicaciones"):
            lineas.append("Aplicaciones prácticas:")
            for app in datos["aplicaciones"]:
                lineas.append(f"→ {app}")
            lineas.append("")

        if datos.get("mejores_practicas"):
            lineas.append("Mejores prácticas:")
            for practica in datos["mejores_practicas"]:
                lineas.append(f"✓ {practica}")
            lineas.append("")

        if datos.get("analisis"):
            lineas.append("Análisis:")
            lineas.append(datos["analisis"])
            lineas.append("")

        if datos.get("contexto_general"):
            lineas.extend(("Contexto general del modelo", datos["contexto_general"], ""))

        if datos.get("conclusion"):
            lineas.append("Conclusión:")
            lineas.append(datos["conclusion"])
            lineas.append("")

        if fuentes:
            lineas.append("Fuentes consultadas:")
            for fuente in fuentes:
                titulo_fuente = fuente.get("titulo") or fuente.get("dominio", "")
                url = fuente.get("url", "")
                fid = fuente.get("id", "?")
                lineas.append(f"[{fid}] {titulo_fuente}")
                if url:
                    lineas.append(url)
            lineas.append("")

        return "\n".join(lineas).strip()

    def _agregar_burbuja_investigacion(self, resultado: dict):
        autor = self.config.get("nombre_ia", "Zerai")
        hora_str = datetime.now().strftime("%H:%M")

        datos = resultado.get("datos", {})
        fuentes = resultado.get("fuentes", [])

        texto_plano = self._formatear_investigacion_texto(resultado)

        self.transcript_lines.append(
            f"[{hora_str}] {autor}: {texto_plano}"
        )
        indice_transcript = len(self.transcript_lines) - 1

        contenedor = ctk.CTkFrame(self.scroll_chat, fg_color="transparent")
        contenedor.pack(fill="x", padx=10, pady=5)

        burbuja = ctk.CTkFrame(
            contenedor,
            fg_color=COLOR_BUBBLE_INVESTIGACION,
            corner_radius=14
        )
        burbuja.pack(fill="x")

        header = ctk.CTkFrame(burbuja, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(8, 0))

        ctk.CTkLabel(
            header,
            text=f"🧠 {autor} • Investigación",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLOR_ACCENT_INVESTIGACION
        ).pack(side="left")

        ctk.CTkLabel(
            header,
            text=hora_str,
            font=ctk.CTkFont(size=9),
            text_color=COLOR_TEXTO_HORA
        ).pack(side="left", padx=(6, 0))

        ctk.CTkButton(
            header,
            text="⧉",
            width=20,
            height=18,
            corner_radius=4,
            fg_color="transparent",
            text_color="#7E7191",
            hover_color="#3A2C4E",
            font=ctk.CTkFont(size=11),
            command=lambda t=texto_plano: self._copiar_texto(
                t,
                "Investigación copiada"
            )
        ).pack(side="right")

        contenido = ctk.CTkFrame(burbuja, fg_color="transparent")
        contenido.pack(fill="x", padx=12, pady=(2, 10))

        wrap = self._calcular_wraplength()
        labels_extra = []

        def agregar_seccion(titulo_seccion: str, texto_seccion: str):
            if not texto_seccion:
                return

            lbl_titulo = ctk.CTkLabel(
                contenido,
                text=titulo_seccion,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLOR_ACCENT_IA,
                anchor="w",
                justify="left"
            )
            lbl_titulo.pack(fill="x", pady=(8, 0))
            labels_extra.append(lbl_titulo)
            self._bubble_labels.append(lbl_titulo)

            lbl_texto = ctk.CTkLabel(
                contenido,
                text=texto_seccion,
                justify="left",
                wraplength=wrap,
                anchor="w"
            )
            lbl_texto.pack(fill="x")
            labels_extra.append(lbl_texto)
            self._bubble_labels.append(lbl_texto)

        def agregar_seccion_monoespaciada(titulo_seccion: str, texto_seccion: str):
            if not texto_seccion:
                return

            lbl_titulo = ctk.CTkLabel(
                contenido,
                text=titulo_seccion,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLOR_ACCENT_IA,
                anchor="w",
                justify="left"
            )
            lbl_titulo.pack(fill="x", pady=(8, 0))
            labels_extra.append(lbl_titulo)
            self._bubble_labels.append(lbl_titulo)

            frame_codigo = ctk.CTkFrame(
                contenido,
                fg_color=COLOR_CODE_BG,
                corner_radius=8
            )
            frame_codigo.pack(fill="x", pady=(0, 8))

            lbl_codigo = ctk.CTkLabel(
                frame_codigo,
                text=texto_seccion,
                justify="left",
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color="#EFE8F6",
                anchor="w"
            )
            lbl_codigo.pack(fill="x", padx=12, pady=8)
            labels_extra.append(lbl_codigo)
            self._bubble_labels.append(lbl_codigo)

        if datos.get("titulo"):
            lbl_titulo_principal = ctk.CTkLabel(
                contenido,
                text=datos["titulo"],
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=COLOR_ACCENT_INVESTIGACION,
                justify="left",
                wraplength=wrap,
                anchor="w"
            )
            lbl_titulo_principal.pack(fill="x", pady=(2, 6))
            labels_extra.append(lbl_titulo_principal)
            self._bubble_labels.append(lbl_titulo_principal)

        confianza = datos.get("nivel_confianza", "media")
        color_confianza = {
            "alta": "#2F855A",
            "media": "#B7791F",
            "baja": "#B83A3A",
        }.get(confianza, "#B7791F")

        pill_confianza = ctk.CTkFrame(
            contenido,
            fg_color=color_confianza,
            corner_radius=8
        )
        pill_confianza.pack(anchor="w", pady=(0, 6))

        lbl_confianza = ctk.CTkLabel(
            pill_confianza,
            text=f"Confianza: {confianza}",
            font=ctk.CTkFont(size=11),
            text_color="white"
        )
        lbl_confianza.pack(padx=8, pady=2)
        labels_extra.append(lbl_confianza)

        if datos.get("resumen"):
            agregar_seccion("Resumen", datos["resumen"])

        if datos.get("notacion_matematica"):
            agregar_seccion_monoespaciada(
                "Definición formal / Fórmula",
                datos["notacion_matematica"]
            )

        if datos.get("ejemplo_practico"):
            agregar_seccion_monoespaciada(
                "Ejemplo práctico paso a paso",
                datos["ejemplo_practico"]
            )

        if datos.get("ejemplo_codigo"):
            agregar_seccion_monoespaciada(
                "Ejemplo de código",
                datos["ejemplo_codigo"]
            )

        if datos.get("puntos_clave"):
            lbl_puntos_titulo = ctk.CTkLabel(
                contenido,
                text="Puntos clave",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLOR_ACCENT_IA,
                anchor="w",
                justify="left"
            )
            lbl_puntos_titulo.pack(fill="x", pady=(8, 0))
            labels_extra.append(lbl_puntos_titulo)
            self._bubble_labels.append(lbl_puntos_titulo)

            for punto in datos["puntos_clave"]:
                lbl_punto = ctk.CTkLabel(
                    contenido,
                    text=f"• {punto}",
                    justify="left",
                    wraplength=wrap,
                    anchor="w"
                )
                lbl_punto.pack(fill="x")
                labels_extra.append(lbl_punto)
                self._bubble_labels.append(lbl_punto)

        if datos.get("aplicaciones"):
            lbl_apps_titulo = ctk.CTkLabel(
                contenido,
                text="Aplicaciones prácticas",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLOR_ACCENT_IA,
                anchor="w",
                justify="left"
            )
            lbl_apps_titulo.pack(fill="x", pady=(8, 0))
            labels_extra.append(lbl_apps_titulo)
            self._bubble_labels.append(lbl_apps_titulo)

            for app in datos["aplicaciones"]:
                lbl_app = ctk.CTkLabel(
                    contenido,
                    text=f"→ {app}",
                    justify="left",
                    wraplength=wrap,
                    anchor="w"
                )
                lbl_app.pack(fill="x")
                labels_extra.append(lbl_app)
                self._bubble_labels.append(lbl_app)

        if datos.get("analisis"):
            agregar_seccion("Análisis", datos["analisis"])

        if datos.get("conclusion"):
            agregar_seccion("Conclusión", datos["conclusion"])

        if fuentes:
            lbl_fuentes_titulo = ctk.CTkLabel(
                contenido,
                text="Fuentes consultadas",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=COLOR_ACCENT_SISTEMA,
                anchor="w",
                justify="left"
            )
            lbl_fuentes_titulo.pack(fill="x", pady=(10, 0))
            labels_extra.append(lbl_fuentes_titulo)
            self._bubble_labels.append(lbl_fuentes_titulo)

            for fuente in fuentes:
                titulo_fuente = fuente.get("titulo") or fuente.get("dominio", "")
                url = fuente.get("url", "")
                fid = fuente.get("id", "?")

                texto_fuente = f"[{fid}] {titulo_fuente}"
                if url:
                    texto_fuente += f"\n{url}"

                lbl_fuente = ctk.CTkLabel(
                    contenido,
                    text=texto_fuente,
                    justify="left",
                    wraplength=wrap,
                    anchor="w",
                    font=ctk.CTkFont(size=11),
                    text_color="#CFC2DA"
                )
                lbl_fuente.pack(fill="x", pady=(2, 0))
                labels_extra.append(lbl_fuente)
                self._bubble_labels.append(lbl_fuente)

        item = {
            "tipo": "ia",
            "autor": autor,
            "texto": texto_plano,
            "contenedor": contenedor,
            "burbuja": burbuja,
            "label": labels_extra[0] if labels_extra else None,
            "labels_extra": labels_extra,
            "indice_transcript": indice_transcript,
            "_editando": False,
        }

        self._mensajes.append(item)
        self._auto_scroll()

    def _copiar_texto(self, texto: str, mensaje_toast: str = "Copiado"):
        self.clipboard_clear()
        self.clipboard_append(texto)
        self.update()
        self._mostrar_toast(f"📋 {mensaje_toast}")

    def _copiar_chat_completo(self):
        self._drenar_cola_stream()
        lineas = [linea for linea in self.transcript_lines if linea]
        if self._stream_generando and self._stream_texto:
            autor = self.config.get("nombre_ia") or "ZeraiME"
            lineas.append(f"{autor} (en curso): {self._stream_texto}")
        if not lineas:
            self._mostrar_toast("No hay nada que copiar todavía")
            return

        texto_completo = "\n\n".join(lineas)
        self._copiar_texto(texto_completo, "Chat completo copiado al portapapeles")

    def _mostrar_toast(self, texto: str):
        try:
            self.lbl_toast.configure(text=texto)
        except Exception:
            return

        def _limpiar():
            try:
                if self.winfo_exists():
                    self.lbl_toast.configure(text="")
            except Exception:
                pass

        try:
            self.after(2500, _limpiar)
        except Exception:
            pass

    def _set_estado_modelo(self, estado: str):
        mapa = {
            "dormido": ("⚪ Dormido", "#A79BB8", COLOR_PILL_BORDE),
            "despertando": ("🟡 Despertando…", COLOR_ACCENT_SISTEMA, COLOR_ACCENT_SISTEMA),
            "listo": ("🟢 Listo", COLOR_ROSA_SUAVE, COLOR_BTN_DESPERTAR),
            "pensando": ("Pensando", COLOR_ACCENT_SISTEMA, COLOR_ACCENT_SISTEMA),
            "investigando": ("Investigando", COLOR_MORADO_SUAVE, COLOR_MORADO_SUAVE),
            "generando": ("Generando", COLOR_ACCENT_SISTEMA, COLOR_ACCENT_SISTEMA),
            "ejecutando herramienta": ("Ejecutando herramienta", COLOR_ACCENT_SISTEMA, COLOR_ACCENT_SISTEMA),
            "esperando permiso": ("Esperando tu decisión", COLOR_MORADO_SUAVE, COLOR_MORADO_SUAVE),
            "reconectando": ("Reconectando", COLOR_ACCENT_SISTEMA, COLOR_ACCENT_SISTEMA),
            "interrumpido": ("Interrumpido · guardado", "#A79BB8", COLOR_PILL_BORDE),
            "terminado": ("Terminado", COLOR_ROSA_SUAVE, COLOR_BTN_DESPERTAR),
            "pendiente": ("Pendiente · guardado", "#A79BB8", COLOR_PILL_BORDE),
        }
        texto, color, borde = mapa.get(estado, ("⚪ Dormido", "#A79BB8", COLOR_PILL_BORDE))
        tema = obtener_tema(self.config)
        colores = colores_tema(tema)
        color = colores["aviso"] if color == COLOR_ACCENT_SISTEMA else (
            tema.tenue if color == "#A79BB8" else tema.texto)
        borde = tema.borde if borde == COLOR_PILL_BORDE else tema.acento
        self._estado_actual = estado
        cuadro = getattr(self, "caja_rapida_externa", None)
        if cuadro is not None:
            cuadro.estado(texto)
        self._detener_animacion_estado()
        try:
            self.pill_estado.configure(border_color=borde)
        except Exception:
            pass
        # Estados "en curso": animación de asterisco + puntos suspensivos en la
        # paleta del programa. El resto son estáticos.
        if estado in ("pensando", "investigando"):
            self._anim_estado_base = texto
            self._anim_estado_color = color
            self._anim_estado_paso = 0
            self._animar_estado()
            return
        try:
            self.lbl_estado.configure(text=texto, text_color=color)
        except Exception:
            pass

    def _detener_animacion_estado(self):
        job = getattr(self, "_anim_estado_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
            self._anim_estado_job = None

    def _animar_estado(self):
        simbolos = ("✳", "✧", "✦", "✧")
        paso = getattr(self, "_anim_estado_paso", 0)
        base = getattr(self, "_anim_estado_base", "")
        color = getattr(self, "_anim_estado_color", COLOR_ACCENT_SISTEMA)
        try:
            simbolo = simbolos[paso % len(simbolos)]
            puntos = "." * (1 + (paso % 3))
            self.lbl_estado.configure(text=f"{simbolo} {base}{puntos}", text_color=color)
        except Exception:
            pass
        self._anim_estado_paso = paso + 1
        try:
            self._anim_estado_job = self.after(420, self._animar_estado)
        except Exception:
            self._anim_estado_job = None

    def _set_fase_investigacion(self, texto: str):
        """Actualiza el subtítulo de la animación de investigación en vivo."""
        if getattr(self, "_estado_actual", "") != "investigando":
            return
        try:
            self._anim_estado_base = (texto or "Investigando")[:60]
        except Exception:
            pass

    def _mostrar_fase_pill(self, texto: str):
        """Fase de búsqueda/progreso en el pill animado (pensando/investigando)."""
        try:
            if getattr(self, "_estado_actual", "") in ("pensando", "investigando"):
                base = (texto or "Pensando").replace("🔎 ", "").strip() or "Pensando"
                self._anim_estado_base = base[:60]
        except Exception:
            pass

    def _apagar_modelo(self):
        self._bloquear_ui(procesando=False)
        self._set_estado_modelo("dormido")
        self._agregar_burbuja("Sistema", "Orden enviada para liberar VRAM. Interfaz bloqueada.", tipo="sistema")
        threading.Thread(target=liberar_vram, daemon=True).start()

    def _liberar_ram_manual(self):
        self.btn_liberar_ram.configure(state="disabled")
        self._agregar_burbuja("Sistema", "Liberando RAM/VRAM...", tipo="sistema")
        self._set_estado_modelo("dormido")
        threading.Thread(target=self._hilo_liberar_ram, daemon=True).start()

    def _alternar_voz(self):
        self.voz_activada = not self.voz_activada
        self.config["voz_activada"] = self.voz_activada
        guardar_configuracion(self.config)
        if not self.voz_activada:
            detener_habla()
        else:
            threading.Thread(target=self._hilo_preparar_voz, daemon=True).start()

        self._pintar_boton_voz()

        if self._on_voz_cambiada:
            self._on_voz_cambiada(self.voz_activada)

    def _hilo_liberar_ram(self):
        exito = liberar_vram()

        mensaje = (
            "RAM liberada. El próximo mensaje recargará el modelo (tardará un poco más esa vez)."
            if exito else
            "No se pudo liberar la RAM. Revisa que Ollama esté corriendo."
        )

        self.after(0, lambda: self._agregar_burbuja("Sistema", mensaje, tipo="sistema"))
        self.after(0, lambda: self.btn_liberar_ram.configure(state="normal"))

    def _despertar_modelo(self):
        self._set_estado_modelo("despertando")
        self._agregar_burbuja("Sistema", "Despertando modelo (warmup)...", tipo="sistema")
        self.btn_despertar.configure(state="disabled")
        threading.Thread(target=self._hilo_despertar, daemon=True).start()

    def _hilo_despertar(self):
        exito = precargar_modelo_chat()

        if exito:
            self.after(0, lambda: self._agregar_burbuja("Sistema", "Modelo en memoria. Iniciando saludo...", tipo="sistema"))
            self.after(0, lambda: self._bloquear_ui(procesando=True))
            self.after(0, lambda: self._set_estado_modelo("pensando"))

            from utils.system_tools import elevar_prioridad_ollama
            threading.Thread(target=lambda: print(f"[PRIORIDAD] {elevar_prioridad_ollama()}"), daemon=True).start()

            comando_oculto = "[SISTEMA]: El usuario te acaba de encender. Salúdalo proactivamente de forma natural reconociendo que ya estás despierta."
            threading.Thread(target=self._obtener_respuesta, args=(comando_oculto, True), daemon=True).start()
        else:
            self.after(0, lambda: self._set_estado_modelo("dormido"))
            self.after(0, lambda: self._agregar_burbuja("Sistema", "Fallo al cargar el modelo en VRAM.", tipo="sistema"))
            self.after(0, lambda: self.btn_despertar.configure(state="normal"))

    def _detener_generacion(self):
        self.generacion_abortada = True
        self._drenar_cola_stream()
        if self.caja_rapida_externa is not None and self._stream_texto:
            self.caja_rapida_externa.mostrar_respuesta(self._stream_texto)
        self._cancelar_actual()
        self._detener_pensando()
        self._cerrar_traza(None)
        self._agregar_burbuja('Sistema', 'Generación detenida; el trabajo quedó guardado.', tipo='sistema')
        self._set_estado_modelo('interrumpido')
        self._desbloquear_ui()
        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa._volver_a_modo_escritura()

    def _bloquear_ui(self, procesando=True):
        self.entry_mensaje.configure(state="disabled")
        self.btn_enviar.configure(state="disabled")
        self.btn_adjuntar.configure(state="disabled")
        self.btn_mic_manual.configure(state="disabled")
        self.btn_extra.configure(state="disabled")
        self.btn_liberar_ram.configure(state="disabled")

        if procesando:
            self.btn_apagar.configure(state="disabled")
            self.btn_despertar.configure(state="disabled")
            self.btn_detener.configure(state="normal")
            self._set_estado_modelo("pensando")
            self.generacion_abortada = False
        else:
            self.btn_apagar.configure(state="disabled")
            self.btn_despertar.configure(state="normal")
            self.btn_detener.configure(state="disabled")

    def _desbloquear_ui(self):
        self.entry_mensaje.configure(state="normal")
        self.btn_enviar.configure(state="normal")
        self.btn_adjuntar.configure(state="normal")
        self.btn_mic_manual.configure(state="normal")
        self.btn_extra.configure(state="normal")
        self.btn_apagar.configure(state="normal")
        self.btn_despertar.configure(state="disabled")
        self.btn_detener.configure(state="disabled")
        self.btn_liberar_ram.configure(state="normal")

        if self._estado_actual in ("pensando", "investigando", "despertando"):
            self._set_estado_modelo("listo")

        if self._cola_voz_pendiente:
            pendiente = self._cola_voz_pendiente.pop(0)
            self.after(400, lambda: self.recibir_texto_de_voz(pendiente))

    # Extensiones reconocidas para adjuntos (documentos + imágenes + código).
    _EXT_IMAGENES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
    _EXT_DOCS = (".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".py", ".js",
                 ".ts", ".html", ".htm", ".css", ".sql", ".xml", ".yaml",
                 ".yml", ".log", ".xlsx", ".java", ".c", ".cpp", ".cs", ".ini",
                 ".toml", ".sh", ".bat", ".ps1")
    _MAX_ADJUNTOS = 8

    def _adjuntar_archivo(self):
        rutas = filedialog.askopenfilenames(
            title="Selecciona archivos o imágenes (puedes elegir varios)",
            filetypes=[
                ("Todo lo soportado",
                 "*.pdf *.docx *.txt *.md *.csv *.json *.xlsx *.py *.js *.html "
                 "*.css *.sql *.xml *.yaml *.png *.jpg *.jpeg *.gif *.webp *.bmp"),
                ("Documentos", "*.pdf *.docx *.txt *.md *.csv *.json *.xlsx"),
                ("Imágenes", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"),
                ("Código", "*.py *.js *.html *.css *.sql *.json *.xml *.yaml"),
            ]
        )
        if rutas:
            self._agregar_adjuntos(list(rutas))

    def _agregar_adjuntos(self, rutas):
        agregados = 0
        for ruta in rutas:
            ruta = str(ruta)
            if not ruta or any(a["ruta"] == ruta for a in self.archivos_adjuntos):
                continue
            if len(self.archivos_adjuntos) >= self._MAX_ADJUNTOS:
                self._mostrar_toast(f"Máximo {self._MAX_ADJUNTOS} adjuntos a la vez")
                break
            ext = os.path.splitext(ruta)[1].lower()
            tipo = "img" if ext in self._EXT_IMAGENES else "doc"
            self.archivos_adjuntos.append({"ruta": ruta, "tipo": tipo})
            agregados += 1
        self.archivo_adjunto = (self.archivos_adjuntos[0]["ruta"]
                                if self.archivos_adjuntos else None)
        self._render_chips_adjuntos()
        if agregados:
            self._mostrar_toast(f"📎 {agregados} archivo(s) adjuntado(s)")

    def _quitar_adjunto(self, ruta):
        self.archivos_adjuntos = [a for a in self.archivos_adjuntos
                                  if a["ruta"] != ruta]
        self.archivo_adjunto = (self.archivos_adjuntos[0]["ruta"]
                                if self.archivos_adjuntos else None)
        self._render_chips_adjuntos()

    def _quitar_archivo(self):
        """Limpia TODOS los adjuntos (API existente)."""
        self.archivos_adjuntos = []
        self.archivo_adjunto = None
        self._render_chips_adjuntos()

    def _render_chips_adjuntos(self):
        """Fila de chips: adjuntos (📄/🖼 con ✕) + chip de modo código."""
        try:
            for w in self.fila_chips.winfo_children():
                w.destroy()
            modo_codigo = bool(self._var_modo_codigo.get())
            if not self.archivos_adjuntos and not modo_codigo:
                self.fila_chips.grid_forget()
                return
            self.fila_chips.grid(row=0, column=0, sticky="w", pady=(0, 6))
            for adj in self.archivos_adjuntos:
                chip = ctk.CTkFrame(self.fila_chips, fg_color="#2A2138",
                                    corner_radius=9)
                chip.pack(side="left", padx=(0, 6))
                icono = "🖼" if adj.get("tipo") == "img" else "📄"
                nombre = os.path.basename(adj["ruta"])
                if len(nombre) > 24:
                    nombre = nombre[:12] + "…" + nombre[-8:]
                ctk.CTkLabel(chip, text=f"{icono} {nombre}",
                             font=ctk.CTkFont(size=11),
                             text_color=COLOR_TEXTO).pack(side="left",
                                                          padx=(8, 2), pady=4)
                ctk.CTkButton(
                    chip, text="✕", width=18, height=18, corner_radius=5,
                    fg_color="transparent", text_color="#E89A9A",
                    hover_color="#3A2222", font=ctk.CTkFont(size=10),
                    cursor="hand2",
                    command=lambda r=adj["ruta"]: self._quitar_adjunto(r),
                ).pack(side="left", padx=(0, 6))
            # Chip conmutable de modo código
            chip_codigo = ctk.CTkFrame(
                self.fila_chips, corner_radius=9, cursor="hand2",
                fg_color=(COLOR_ROSA_SUAVE if modo_codigo else "#2A2138"))
            chip_codigo.pack(side="left", padx=(0, 6))
            lbl_codigo = ctk.CTkLabel(
                chip_codigo, text="💻 código",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=("#1C1626" if modo_codigo else COLOR_ROSA_SUAVE))
            lbl_codigo.pack(padx=8, pady=4)

            def _toggle_codigo(_evento=None):
                self._var_modo_codigo.set(not self._var_modo_codigo.get())
                self._sincronizar_chip_codigo()
            chip_codigo.bind("<Button-1>", _toggle_codigo)
            lbl_codigo.bind("<Button-1>", _toggle_codigo)
            aplicar_tooltip(chip_codigo,
                            "Modo código: usa el modelo de código con "
                            "herramientas (crear/editar archivos)")
        except Exception:
            pass

    # ------------------------------------------------------- drag & drop

    def _registrar_drag_and_drop(self):
        """Engancha el arrastrar-y-soltar de Windows sobre la ventana."""
        try:
            import windnd
        except Exception as e:
            print(f"[DND] windnd no disponible ({e}): arrastrar desactivado")
            return
        try:
            windnd.hook_dropfiles(self.winfo_toplevel(),
                                  func=self._on_drop_archivos)
            self._dnd_activo = True
            print("[DND] Drag & drop activo sobre la ventana")
        except Exception as e:
            print(f"[DND] no se pudo registrar: {e}")

    def _on_drop_archivos(self, rutas_crudas):
        try:
            rutas = []
            for r in rutas_crudas or []:
                if isinstance(r, bytes):
                    try:
                        r = r.decode("utf-8")
                    except UnicodeDecodeError:
                        r = r.decode("mbcs", "ignore")
                r = str(r).strip().strip('"')
                if r and os.path.isfile(r):
                    rutas.append(r)
            if rutas:
                self.after(0, lambda: self._agregar_adjuntos(rutas))
        except Exception as e:
            print(f"[DND] error procesando drop: {e}")

    def _abrir_menu_extra(self):
        menu = self._crear_menu_oscuro()
        menu.add_checkbutton(
            label="💻  Modo código", variable=self._var_modo_codigo,
            command=self._sincronizar_chip_codigo,
        )
        menu.add_separator()
        menu.add_command(label="Código simple", command=lambda: self._elegir_submodo("simple"))
        menu.add_command(label="Constructor", command=lambda: self._elegir_submodo("constructor"))
        menu.add_command(label="🔎  Buscar en internet (investigación)",
                         command=self._enviar_investigacion)
        menu.add_command(label="🖼  Enviar imagen…", command=self._abrir_menu_imagen)
        menu.add_command(label="🔍  Buscador de archivos…",
                         command=self._abrir_menu_buscador_archivos)
        menu.add_command(label="🛠  Depurador de código…",
                         command=self._abrir_menu_codigo)
        try:
            x = self.btn_extra.winfo_rootx()
            y = self.btn_extra.winfo_rooty() - 170
            menu.tk_popup(x, y)
        except Exception:
            pass

    def _abrir_menu_herramientas(self):
        # Compatibilidad: ahora todo vive en el menú ⋯ de la barra de entrada.
        self._abrir_menu_extra()

    def _nuevo_chat(self):
        self._cancelar_actual()

        try:
            from services.tools import cache_proyecto
            cache_proyecto.nueva_sesion("", canal="chat")
        except Exception:
            pass
        reiniciar_memoria()
        self._limpiar_chat_visual()
        try:
            self.panel_agente.reiniciar()
            self.panel_agente.cargar_contexto([], "")
        except Exception:
            pass
        self._historial_sesion.clear()
        self._canal_sesion = "chat"
        self.ultimo_mensaje_usuario = ""
        self.ultimo_texto_adjunto = ""
        self.ultimo_modo_codigo = False
        self.ultimo_modo_investigacion = False

        self._agregar_burbuja("Sistema", "Historial limpiado. Contexto en cero.",
                              tipo="sistema", persistir=False)
        self._mostrar_hero()
        try:
            self._refrescar_sesiones()
        except Exception:
            pass

    def solicitar_confirmacion_voz(self, resultado: dict):
        texto_completo = resultado.get("texto", "")
        palabra_dudosa = resultado.get("palabra_dudosa", "")
        sugerencia = resultado.get("sugerencia")

        ventana = ctk.CTkToplevel(self)
        ventana.title("Confirmar palabra")
        ventana.geometry("440x260")
        ventana.minsize(400, 240)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()

        texto_pregunta = "No entendí bien esta palabra, ¿es correcta?"
        if sugerencia:
            texto_pregunta = f'¿Dijiste "{sugerencia}"? No estoy segura.'

        ctk.CTkLabel(
            ventana,
            text=texto_pregunta,
            font=ctk.CTkFont(size=13)
        ).pack(anchor="w", padx=20, pady=(20, 4))

        entry_palabra = ctk.CTkEntry(ventana, font=ctk.CTkFont(size=14))
        entry_palabra.pack(fill="x", padx=20, pady=(0, 4))
        entry_palabra.insert(0, sugerencia if sugerencia else palabra_dudosa)
        entry_palabra.focus_set()
        entry_palabra.select_range(0, "end")

        if sugerencia:
            ctk.CTkLabel(
                ventana,
                text=f'Whisper transcribió: "{palabra_dudosa}"',
                font=ctk.CTkFont(size=10),
                text_color="#7E7191"
            ).pack(anchor="w", padx=20, pady=(0, 6))

        ctk.CTkLabel(
            ventana,
            text=f'Mensaje completo: "{texto_completo}"',
            font=ctk.CTkFont(size=11),
            text_color="#A79BB8",
            wraplength=390,
            justify="left"
        ).pack(fill="x", padx=20, pady=(0, 16))

        fila_botones = ctk.CTkFrame(ventana, fg_color="transparent")
        fila_botones.pack(pady=(0, 16))

        def confirmar_y_enviar():
            palabra_final = entry_palabra.get().strip()
            texto_final = texto_completo
            palabra_dudosa_limpia = palabra_dudosa.strip(",.!¿?").lower()

            if palabra_final and palabra_final.lower() != palabra_dudosa_limpia:
                texto_final = texto_completo.replace(palabra_dudosa, palabra_final)

                try:
                    from services.voice.voice_input import guardar_correccion_vocabulario
                    guardar_correccion_vocabulario(palabra_final)
                except Exception:
                    pass

            ventana.destroy()
            self.recibir_texto_de_voz(texto_final)

        def cancelar():
            ventana.destroy()
            self._mostrar_toast("Mensaje de voz descartado")

        ctk.CTkButton(
            fila_botones,
            text="✓ Enviar",
            width=110,
            corner_radius=8,
            fg_color=COLOR_BTN_DESPERTAR,
            hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=confirmar_y_enviar
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            fila_botones,
            text="✕ Cancelar",
            width=110,
            corner_radius=8,
            fg_color="transparent",
            border_width=1,
            border_color="#3A2C4E",
            text_color="#CFC2DA",
            hover_color="#3A2C4E",
            command=cancelar
        ).pack(side="left")

        ventana.bind("<Return>", lambda _e: confirmar_y_enviar())

    def recibir_texto_de_voz(self, texto: str):
        if self.btn_enviar.cget("state") == "disabled":
            self._cola_voz_pendiente.append(texto)
            self._mostrar_toast("🎙 Te escuché, lo envío en cuanto termine")
            return

        texto, dudoso = separar_marcador_dictado(texto or "")
        self._de_voz = True
        self._voz_dudosa = dudoso
        self.entry_mensaje.delete(0, "end")
        self.entry_mensaje.insert(0, texto)
        self._enviar_mensaje()

    def after(self, ms, func=None, *args):
        if self._cerrado:
            return None
        if func is not None and threading.get_ident() != self._ui_thread:
            run = actual()
            def vigente():
                if run and (run.cancel_event.is_set() or self._stream_sesion != run.run_id):
                    return
                func(*args)
            self._encolar_ui(run.run_id if run else None, self.after, ms, vigente)
            return None
        if func is None:
            return super().after(ms)
        holder = {}
        def call():
            self._after_jobs.discard(holder.get('id'))
            if not self._cerrado:
                func(*args)
        job = super().after(ms, call)
        holder['id'] = job
        self._after_jobs.add(job)
        return job

    def after_cancel(self, job):
        if threading.get_ident() != self._ui_thread:
            run = actual()
            self._encolar_ui(run.run_id if run else None, self.after_cancel, job)
            return
        self._after_jobs.discard(job)
        return super().after_cancel(job)

    def destroy(self):
        if self._cerrado:
            return
        self._cancelar_actual()
        self._cerrado = True
        for job in list(self._after_jobs):
            try:
                super().after_cancel(job)
            except Exception:
                pass
        self._after_jobs.clear()
        if hasattr(self, 'monitor'):
            self.monitor.corriendo = False
        if hasattr(self, 'clipboard_watcher'):
            self.clipboard_watcher.stop()
        super().destroy()

    def _encolar_ui(self, run_id, callback, *args):
        self._cola_ui_trabajo.enviar(run_id, callback, *args)

    def _bombear_ui_trabajo(self):
        try:
            self._cola_ui_trabajo.drenar(self._stream_sesion)
        except Exception as exc:
            print('[UI] Error de callback:', type(exc).__name__)
        if self.winfo_exists():
            self.after(30, self._bombear_ui_trabajo)

    def _cancelar_actual(self):
        run = getattr(self, '_run_actual', None)
        if run:
            run.cancel()
            from services.session_checkpoint import actualizar
            if self._stream_generando:
                with usar(run):
                    actualizar(estado="interrumpido")
            if self._stream_generando:
                self._drenar_cola_stream()
                if self._stream_texto:
                    self._finalizar_burbuja_stream(self.config.get('nombre_ia', 'Zerai'), self._stream_texto + '\n(interrumpido)')
        for window in list(self._dialogos_tools):
            try:
                window.destroy()
            except Exception:
                pass
        self._dialogos_tools.clear()
        self._stream_generando = False
        self._stream_sesion = None
        self._run_actual = None

    def _crear_ejecucion(self, config=None):
        self._cancelar_actual()
        from services.tools import cache_proyecto
        from utils.workspace import ruta_base
        sid = cache_proyecto.sesion_activa_id() or cache_proyecto.nueva_sesion()
        run = RunContext.crear(sid, ruta_base(), config if config is not None else self.config)
        if self._sesion_autorizada != (run.workspace, run.session_id):
            self._sesion_autorizada = None
        self._run_actual = run
        self._stream_sesion = run.run_id
        self._stream_generando = True
        self._stream_texto = ''
        self._stream_item = None
        self._vaciar_cola_stream()
        self._vaciar_cola_traza()
        self._tarjetas_archivo = set()
        return run

    def _iniciar_trabajo(self, function, args, kwargs):
        run = self._crear_ejecucion()
        def worker():
            with usar(run):
                function(self, *args, **kwargs)
        threading.Thread(target=worker, daemon=True).start()

    def _enviar_mensaje(self):
        if self.btn_enviar.cget("state") == "disabled":
            return

        de_voz = bool(getattr(self, "_de_voz", False))
        dictado_dudoso = bool(getattr(self, "_voz_dudosa", False))
        self._de_voz = False
        self._voz_dudosa = False

        mensaje_crudo = self.entry_mensaje.get().strip()
        adjuntos = list(self.archivos_adjuntos)

        if not mensaje_crudo and not adjuntos:
            return

        modo = self._submodo_codigo if self._var_modo_codigo.get() else "chat"
        if self.enviar_turno(mensaje_crudo, adjuntos, modo, de_voz=de_voz,
                             dictado_dudoso=dictado_dudoso):
            self.entry_mensaje.configure(state="normal")
            self.entry_mensaje.delete(0, "end")
            self.entry_mensaje.configure(state="disabled")
            self._quitar_archivo()

    def enviar_turno(self, texto, adjuntos, modo, *, api=None, de_voz=False, dictado_dudoso=False):
        """Envía desde cualquiera de los dos cuadros sin cambiar de pestaña."""
        if self._stream_generando or self.btn_enviar.cget("state") == "disabled":
            return False
        adjuntos = [dict(a) for a in adjuntos]
        if not texto.strip() and not adjuntos:
            return False
        self._guardado_pendiente = None
        codigo = modo != "chat"
        self._canal_sesion = "tecnico" if codigo else "chat"
        config = {**self.config, "_interaccion": modo}
        if api is not None:
            config["modo_api_codigo" if codigo else "modo_api_chat"] = api
        ejecucion = self._crear_ejecucion(config)
        texto_burbuja = texto
        if adjuntos:
            nombres = ", ".join(os.path.basename(a["ruta"]) for a in adjuntos)
            texto_burbuja += "\nAdjuntos: " + nombres
        self._agregar_burbuja("Tú", texto_burbuja.strip(), tipo="usuario")
        self._bloquear_ui(procesando=True)
        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.iniciar()
        threading.Thread(target=self._hilo_extraccion_e_inferencia,
            kwargs={"ejecucion": ejecucion},
            args=(texto, adjuntos, codigo, de_voz, dictado_dudoso),
            daemon=True).start()
        return True

    @trabajo_ui
    def _hilo_extraccion_e_inferencia(self, mensaje: str, adjuntos, modo_codigo: bool,
                                      de_voz: bool = False, dictado_dudoso: bool = False):
        """Extrae texto de TODOS los documentos adjuntos y analiza TODAS las
        imágenes adjuntas (descripción visual real); lo entrega junto al
        mensaje al agente."""
        adjuntos = adjuntos or []
        partes = []
        docs = [a for a in adjuntos if a.get("tipo") != "img"]
        imagenes = [a for a in adjuntos if a.get("tipo") == "img"]

        for a in docs:
            try:
                texto = extraer_texto_archivo(a["ruta"])
                if texto and texto.strip():
                    nombre = os.path.basename(a["ruta"])
                    if modo_codigo:
                        base = actual().workspace
                        try:
                            candidato = os.path.relpath(a["ruta"], base)
                        except ValueError:
                            candidato = ""
                        if candidato and resolver_seguro(candidato)[0]:
                            nombre = candidato.replace("\\", "/")
                    partes.append(
                        f"=== ARCHIVO ADJUNTO: {nombre} ===\n"
                        f"{texto}")
            except Exception as e:
                self._encolar_ui(actual().run_id, self._finalizar_respuesta, "⚠️ Error I/O",
                           f"Fallo al procesar {os.path.basename(a['ruta'])}: {e}", actual().run_id)
                return

        perfil_vision = None
        if imagenes:
            from services.image_vision import analizar_imagen_elegida, preparar_vision
            rol = "codigo" if modo_codigo else "chat"
            try:
                perfil_vision = preparar_vision(rol, actual().config.get("modo_api_" + rol))
            except Exception as exc:
                self._encolar_ui(actual().run_id, self._finalizar_respuesta,
                                  "⚠️ Visión", str(exc), actual().run_id)
                return
        for i, a in enumerate(imagenes):
            nombre = os.path.basename(a["ruta"])
            try:
                if len(imagenes) > 1:
                    self._encolar_ui(actual().run_id, self._mostrar_toast,
                               f"🖼 Analizando imagen {i + 1}/{len(imagenes)}…")
                descripcion = analizar_imagen_elegida(a["ruta"], mensaje, perfil_vision)
                if descripcion and descripcion.strip():
                    partes.append(
                        f"=== IMAGEN ADJUNTA: {nombre} (descripción visual "
                        f"real generada por el modelo de visión) ===\n"
                        f"{descripcion}")
            except Exception as e:
                self._encolar_ui(actual().run_id, self._finalizar_respuesta,
                    "⚠️ Visión", f"No se pudo analizar {nombre}: {e}", actual().run_id)
                return

        texto_extraido = "\n\n".join(partes)

        if cancelado():
            return
        self.ultimo_mensaje_usuario = mensaje
        self.ultimo_texto_adjunto = texto_extraido
        self.ultimo_modo_codigo = modo_codigo
        self.ultimo_modo_investigacion = False

        self._obtener_respuesta(
            mensaje,
            es_saludo_oculto=False,
            texto_adjunto=texto_extraido,
            modo_codigo=modo_codigo,
            de_voz=de_voz,
            dictado_dudoso=dictado_dudoso,
        )

    @trabajo_ui
    def _obtener_respuesta(self, mensaje: str, es_saludo_oculto: bool = False, texto_adjunto: str = "",
                           modo_codigo: bool = False, de_voz: bool = False,
                           dictado_dudoso: bool = False):
        run = actual()
        autor = run.config.get('nombre_ia', 'ZeraiME')
        sesion = run.run_id
        _usar_tools = False
        try:
            _usar_tools = _debe_usar_tools(self.config, modo_codigo, mensaje)
        except Exception:
            _usar_tools = False
        _es_busqueda = False
        try:
            _es_busqueda = _es_pregunta_factual(mensaje)
        except Exception:
            _es_busqueda = False
        if _usar_tools or _es_busqueda:
            try:
                self._encolar_ui(actual().run_id, self._crear_traza, sesion)
            except Exception:
                pass

        try:
            self._encolar_ui(actual().run_id, self._preparar_burbuja_stream, autor, sesion)
        except Exception:
            pass

        last_checkpoint = [0.0]
        def _al_token(fragmento: str):
            if run.cancel_event.is_set():
                return
            if time.monotonic() - last_checkpoint[0] >= 1:
                from services.session_checkpoint import actualizar
                actualizar(respuesta_parcial=fragmento)
                last_checkpoint[0] = time.monotonic()
            try:
                self._cola_stream.put_nowait((sesion, fragmento))
            except Exception:
                pass

        def _al_reasoning(fragmento: str):
            try:
                self._cola_reasoning.put_nowait((sesion, fragmento))
            except Exception:
                pass

        trace_ready = [_usar_tools or _es_busqueda]
        def _al_evento(ev: dict):
            if run.cancel_event.is_set():
                return
            if ev.get("tipo") == "gesto":
                cuadro = self.caja_rapida_externa
                if cuadro:
                    self._encolar_ui(run.run_id, cuadro.evento, ev)
                return
            if not trace_ready[0]:
                self._encolar_ui(run.run_id, self._crear_traza, run.run_id)
                trace_ready[0] = True
            cuadro = self.caja_rapida_externa
            if cuadro is not None:
                self._encolar_ui(run.run_id, cuadro.evento, ev)
            kind = ev.get('tipo')
            state = 'ejecutando herramienta' if kind == 'tool_inicio' else 'generando'
            if kind == 'fase' and 'reconectando' in ev.get('texto', ''):
                state = 'reconectando'
            self._encolar_ui(run.run_id, self._set_estado_modelo, state)
            try:
                self._traza_cola.put_nowait((sesion, ev))
            except Exception:
                pass

        def _al_progreso(texto: str):
            # Fase visible en la traza (dentro del chat) y en el pill animado.
            try:
                if texto:
                    self._traza_cola.put_nowait(
                        (sesion, {"tipo": "fase", "texto": texto}))
            except Exception:
                pass
            try:
                self._encolar_ui(run.run_id, self._mostrar_fase_pill, texto)
            except Exception:
                pass

        try:
            respuesta = invocar_ia(
                mensaje,
                texto_adjunto=texto_adjunto,
                modo_codigo=modo_codigo,
                de_voz=de_voz,
                dictado_dudoso=dictado_dudoso,
                on_token=_al_token,
                permiso_cb=self._pedir_permiso_tool,
                traza_cb=_al_evento,
                progreso_cb=_al_progreso,
                revisar_visual_cb=self._revisar_visual,
                on_reasoning_cb=_al_reasoning,
                debe_detenerse=run.cancel_event.is_set,
                ejecucion=run,
            )
        except Exception as e:
            autor = "⚠️ Sistema"
            respuesta = f"Excepción en LLM: {str(e)}"

        self._encolar_ui(actual().run_id, self._finalizar_respuesta, autor, respuesta, sesion)

    def _finalizar_respuesta(self, autor: str, respuesta: str, sesion=None, texto_voz=None):
        # Respuesta de una generación vieja ya superada: se ignora para no
        # contaminar la burbuja actual.
        if sesion is not None and sesion != self._stream_sesion:
            return
        try:
            self._refrescar_sesiones()
        except Exception:
            pass
        if sesion is not None:
            self._stream_generando = False
        if self.generacion_abortada:
            self.generacion_abortada = False
            self._guardado_pendiente = None
            self._cerrar_traza(None)
            # Se conserva lo ya pintado como texto final del parcial.
            if sesion is not None:
                try:
                    self._drenar_cola_stream()
                except Exception:
                    pass
                item = self._stream_item
                self._stream_item = None
                if self._think_item is item:
                    self._think_item = None
                self._detener_pensando()
                self._stream_texto = ""
                self._vaciar_cola_stream()
                if isinstance(item, dict):
                    try:
                        parcial = item.get("texto", "") or ""
                        if not parcial and item.get("label") is not None:
                            parcial = "(generación detenida)"
                            item["label"].configure(
                                text=parcial, text_color=COLOR_TEXTO)
                        hora_str = datetime.now().strftime("%H:%M")
                        self.transcript_lines.append(
                            f"[{hora_str}] {autor}: {parcial} (interrumpido)")
                        item["indice_transcript"] = len(
                            self.transcript_lines) - 1
                    except Exception:
                        pass

            if self.caja_rapida_externa is not None:
                self.caja_rapida_externa._volver_a_modo_escritura()
            return

        if sesion is not None:
            self._finalizar_burbuja_stream(autor, respuesta)
        else:
            self._agregar_burbuja(autor, respuesta, tipo="ia")
        self._cerrar_traza(respuesta)
        self._desbloquear_ui()
        from services.session_checkpoint import cargar as cargar_checkpoint
        run = self._run_actual
        status = cargar_checkpoint(run.workspace, run.session_id).get("estado") if run else None
        self._set_estado_modelo(status if status in ("pendiente", "interrumpido") else "terminado")
        # Si el agente ya creó archivos (tarjetas entregadas), el diálogo
        # viejo de "guardar código" sobraría: crearía duplicados.
        if not self._tarjetas_archivo:
            self._procesar_guardado_pendiente(respuesta)

        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.mostrar_respuesta(respuesta)

        if self.voz_activada and not autor.startswith("⚠️"):
            hablar(
                respuesta if texto_voz is None else texto_voz,
                self.config.get("voz_tts"),
                self.config.get("voz_velocidad", 1.0),
                self.config.get("voz_tono", 0.0),
                self.config.get("voz_dinamismo", 0.0),
            )

    def _mostrar_alerta_autonoma(self, texto: str):
        autor = self.config.get("nombre_ia", "IA")

        self.after(0, self._agregar_burbuja, autor, texto, "ia")

        if self.voz_activada:
            self.after(0, lambda: hablar(
                texto,
                self.config.get("voz_tts"),
                self.config.get("voz_velocidad", 1.0),
                self.config.get("voz_tono", 0.0),
                self.config.get("voz_dinamismo", 0.0),
            ))

    # ------------------------------------------- archivos (workspace)

    def _ultimo_bloque_codigo_ia(self) -> str:
        for item in reversed(self._mensajes):
            if item.get("tipo") == "ia":
                cand = extraer_codigo(item.get("texto", "") or "")
                if cand and cand.strip():
                    return cand
        return ""

    def _agregar_tarjeta_archivo(self, nombre: str, accion: str = ""):
        """Tarjeta de archivo DENTRO del chat: el agente entrega el archivo.

        Aparece cuando el bucle agéntico crea/edita un archivo en la carpeta
        de trabajo (evento 'archivo' de la traza). Da acceso directo con
        Abrir / Abrir carpeta — antes el archivo se guardaba en silencio y el
        usuario no recibía nada.
        """
        if not nombre:
            return
        try:
            self._ocultar_hero()
        except Exception:
            pass
        verbos = {"crear": "creado", "editar": "editado", "agregar": "actualizado",
                  "mover": "movido", "renombrar": "renombrado",
                  "mkdir": "carpeta creada"}
        verbo = verbos.get(accion, accion or "listo")
        try:
            ruta, base = resolver_seguro(nombre)
        except Exception:
            ruta, base = None, None
        existe = bool(ruta) and os.path.exists(ruta)
        detalle = ""
        if existe:
            try:
                kb = max(1, os.path.getsize(ruta) // 1024)
                detalle = f" · {kb} KB" if kb > 1 else " · <1 KB"
            except OSError:
                pass

        contenedor = ctk.CTkFrame(self.scroll_chat, fg_color="transparent")
        contenedor.pack(anchor="w", padx=(10, 60), pady=4, fill="none")
        tarjeta = ctk.CTkFrame(contenedor, fg_color=COLOR_BUBBLE_IA,
                               corner_radius=12, border_width=1,
                               border_color=COLOR_ACCENT_IA)
        tarjeta.pack(anchor="w")
        ctk.CTkLabel(
            tarjeta, text=f"📄 {nombre} — {verbo}{detalle}",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=COLOR_TEXTO,
            anchor="w", justify="left",
        ).pack(fill="x", padx=12, pady=(8, 2))
        if ruta:
            ctk.CTkLabel(
                tarjeta, text=ruta, font=ctk.CTkFont(size=10),
                text_color=COLOR_TEXTO_HORA, anchor="w", justify="left",
                wraplength=self._calcular_wraplength(),
            ).pack(fill="x", padx=12)

        fila = ctk.CTkFrame(tarjeta, fg_color="transparent")
        fila.pack(fill="x", padx=10, pady=(6, 8))

        def _abrir():
            if existe:
                try:
                    os.startfile(ruta)  # nosec: ruta validada en el sandbox
                except OSError as e:
                    self._mostrar_toast(f"No pude abrirlo: {e}")

        def _abrir_carpeta():
            import subprocess
            if existe:
                try:
                    subprocess.Popen(
                        ["explorer", "/select,", os.path.normpath(ruta)])
                except OSError:
                    pass

        if existe:
            ctk.CTkButton(
                fila, text="📂 Abrir", height=26, corner_radius=8, width=100,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color=COLOR_BTN_DESPERTAR,
                hover_color=COLOR_BTN_DESPERTAR_HOVER,
                command=_abrir).pack(side="left", padx=(2, 6))
            ctk.CTkButton(
                fila, text="🗀 Abrir carpeta", height=26, corner_radius=8,
                width=120, font=ctk.CTkFont(size=11),
                fg_color="transparent", border_width=1,
                border_color=COLOR_PILL_BORDE, text_color=COLOR_ROSA_SUAVE,
                hover_color=COLOR_PILL_BORDE,
                command=_abrir_carpeta).pack(side="left")
        self._auto_scroll()

    def _revisar_visual(self, ruta_png, critica):
        run = actual()
        ev, holder = threading.Event(), {'ok': False, 'motivo': 'Revisión no confirmada'}
        def open_dialog():
            if run and run.cancel_event.is_set():
                ev.set(); return
            self._set_estado_modelo('esperando permiso')
            try:
                self._confirmar_revision_visual(ruta_png, critica, ev, holder)
            except Exception:
                ev.set()
        self._encolar_ui(run.run_id if run else self._stream_sesion, open_dialog)
        while not ev.wait(0.1):
            if run and run.cancel_event.is_set():
                return False, 'Revisión cancelada'
        return bool(holder['ok']), holder['motivo']


    def _confirmar_revision_visual(self, ruta_png, critica, ev, holder):
        ventana = ctk.CTkToplevel(self)
        self._dialogos_tools.append(ventana)
        ventana.title("¿Te gusta cómo quedó?")
        ventana.geometry("660x700")
        ventana.minsize(580, 600)
        ventana.transient(self.winfo_toplevel())
        ventana.configure(fg_color=COLOR_BG_CHAT)
        try:
            ventana.attributes("-topmost", True)
        except Exception:
            pass
        try:
            ventana.lift()
            ventana.focus_force()
        except Exception:
            pass
        try:
            ventana.grab_set()
        except Exception:
            pass

        ctk.CTkLabel(
            ventana, text="🖼️ ¿Te gusta cómo quedó?",
            font=ctk.CTkFont(size=16, weight="bold"), text_color="#EFE8F6",
        ).pack(anchor="w", padx=20, pady=(16, 8))

        lbl_img = ctk.CTkLabel(ventana, text="(sin imagen)", text_color="#8A7C9A")
        lbl_img.pack(padx=20, pady=(0, 10))
        try:
            if ruta_png and os.path.exists(ruta_png):
                img = Image.open(ruta_png)
                img.thumbnail((580, 360))
                ctk_img = ctk.CTkImage(light_image=img, dark_image=img,
                                       size=img.size)
                lbl_img.configure(image=ctk_img, text="")
                lbl_img.image = ctk_img
        except Exception:
            pass

        if critica:
            caja = ctk.CTkTextbox(
                ventana, height=80, font=ctk.CTkFont(size=12),
                fg_color=COLOR_CODE_BG, wrap="word",
            )
            caja.pack(fill="x", padx=20, pady=(0, 8))
            caja.insert("1.0", critica)
            caja.configure(state="disabled")

        ctk.CTkLabel(
            ventana,
            text="Escribe «sí» para aprobar, o qué debo corregir y lo haré:",
            text_color="#CFC2DA", anchor="w",
        ).pack(fill="x", padx=20, pady=(4, 4))
        entrada = ctk.CTkEntry(
            ventana,
            placeholder_text="sí / qué quieres que cambie…")
        entrada.pack(fill="x", padx=20, pady=(0, 4))
        lbl_aviso = ctk.CTkLabel(ventana, text="", text_color="#FFB4B4",
                                 anchor="w")
        lbl_aviso.pack(fill="x", padx=20)

        def _cerrar(ok, motivo=""):
            holder["ok"] = bool(ok)
            holder["motivo"] = motivo or ""
            try:
                ev.set()
            except Exception:
                pass
            try:
                ventana.destroy()
            except Exception:
                pass

        def _aprobar():
            _cerrar(True, "")

        def _enviar():
            txt = entrada.get().strip()
            if not txt:
                lbl_aviso.configure(
                    text="Escribe «sí» para aprobar o qué debo corregir.")
                return
            low = txt.lower().strip(" .!¡?¿")
            si = ("si", "sí", "ok", "okay", "vale", "yes", "claro",
                  "me gusta", "aprobado", "aprueba", "perfecto", "bien",
                  "esta bien", "está bien")
            if low in si:
                _cerrar(True, "")
            else:
                _cerrar(False, txt)

        fila = ctk.CTkFrame(ventana, fg_color="transparent")
        fila.pack(pady=(10, 16))

        ctk.CTkButton(
            fila, text="✓ Aprobar", width=150, corner_radius=8,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=_aprobar,
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            fila, text="✕ Enviar", width=170, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="#3A2C4E",
            text_color="#CFC2DA", hover_color="#3A2C4E",
            command=_enviar,
        ).pack(side="left")

        entrada.bind("<Return>", lambda _e: _enviar())
        ventana.protocol("WM_DELETE_WINDOW", lambda: _cerrar(False, "Revisión cerrada sin aprobación"))
        try:
            entrada.focus_set()
        except Exception:
            pass

    def revocar_permisos_sesion(self):
        self._sesion_autorizada = None
        self._mostrar_toast("Zerai volverá a pedir permisos en esta sesión.")

    def _pedir_permiso_tool(self, nombre, params):
        run = actual()
        ev, holder = threading.Event(), {'ok': False}
        vence = time.monotonic() + 90

        def open_dialog():
            if ev.is_set() or time.monotonic() >= vence or (run and run.cancel_event.is_set()):
                ev.set()
                return
            if run and self._sesion_autorizada == (run.workspace, run.session_id):
                holder['ok'] = True
                ev.set()
                return
            self._set_estado_modelo('esperando permiso')
            try:
                self._confirmar_permiso_tool(nombre, params, ev, holder, run=run, vence=vence)
            except Exception:
                ev.set()
        self._encolar_ui(run.run_id if run else self._stream_sesion, open_dialog)
        while not ev.wait(0.1):
            if (run and run.cancel_event.is_set()) or time.monotonic() >= vence:
                ev.set()
                return False
        return bool(holder['ok']) and not (run and run.cancel_event.is_set())


    def _confirmar_permiso_tool(self, nombre, params, ev, holder, *, padre=None, run=None, vence=None):
        vence = vence if vence is not None else time.monotonic() + 90
        ventana = ctk.CTkToplevel(self)
        self._dialogos_tools.append(ventana)
        ventana.title("Permiso de herramienta")
        ventana.geometry("480x330" if run else "480x300")
        ventana.minsize(440, 260)
        cuadro = self.caja_rapida_externa
        if padre is None:
            padre = cuadro.ventana if cuadro is not None and not cuadro.oculto else self.winfo_toplevel()
        ventana.transient(padre)
        if padre is not self.winfo_toplevel():
            ventana.attributes("-topmost", True)
        ventana.lift()
        ventana.grab_set()
        ventana.configure(fg_color=COLOR_BG_CHAT)

        ctk.CTkLabel(
            ventana, text="🛠️ Zerai quiere usar una herramienta",
            font=ctk.CTkFont(size=15, weight="bold"), text_color="#EFE8F6",
        ).pack(anchor="w", padx=20, pady=(18, 6))

        ctk.CTkLabel(
            ventana, text=f"Herramienta: {nombre}",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=COLOR_ROSA_SUAVE,
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 6))

        detalle = "\n".join(f"{k}: {v}" for k, v in (params or {}).items())
        if detalle:
            caja = ctk.CTkTextbox(
                ventana, height=110, font=ctk.CTkFont(family="Consolas", size=11),
                fg_color=COLOR_CODE_BG, wrap="word",
            )
            caja.pack(fill="x", padx=20, pady=(0, 8))
            caja.insert("1.0", detalle)
            caja.configure(state="disabled")

        if run:
            ctk.CTkLabel(
                ventana, text="Autorizar todo aprueba también los comandos de esta sesión hasta que salgas o revoques el permiso.",
                wraplength=400, justify="left", anchor="w",
            ).pack(fill="x", padx=20)

        fila = ctk.CTkFrame(ventana, fg_color="transparent")
        fila.pack(pady=(8, 16))

        def decidir(ok, todo=False):
            vigente = run is None or (self._run_actual is run and not run.cancel_event.is_set())
            if not ev.is_set():
                holder["ok"] = ok and vigente and time.monotonic() < vence
                if holder["ok"] and todo:
                    self._sesion_autorizada = (run.workspace, run.session_id)
                    self._mostrar_toast("Permisos automáticos para esta sesión.")
                ev.set()
            ventana.destroy()

        ctk.CTkButton(
            fila, text="✓ Autorizar", width=120, corner_radius=8,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=lambda: decidir(True),
        ).pack(side="left", padx=(0, 10))
        if run:
            ctk.CTkButton(
                fila, text="Autorizar todo", width=130, corner_radius=8,
                command=lambda: decidir(True, todo=True),
            ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            fila, text="✕ Denegar", width=120, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="#3A2C4E",
            text_color="#CFC2DA", hover_color="#3A2C4E",
            command=lambda: decidir(False),
        ).pack(side="left")

        ventana.bind("<Escape>", lambda _e: decidir(False))
        ventana.protocol("WM_DELETE_WINDOW", lambda: decidir(False))
        timeout = ventana.after(max(1, round((vence - time.monotonic()) * 1000)), lambda: decidir(False))

        def al_cerrar(evento):
            if evento.widget is ventana:
                ventana.after_cancel(timeout)
                self._dialogos_tools.remove(ventana)
                ev.set()

        ventana.bind("<Destroy>", al_cerrar, add="+")
        return ventana

    def _procesar_guardado_pendiente(self, respuesta: str):
        """Tras responder en modo código, ofrece guardar si el usuario lo pidió."""
        pendiente = getattr(self, "_guardado_pendiente", None)
        self._guardado_pendiente = None
        if not pendiente:
            return
        codigo = ""
        try:
            codigo = extraer_codigo(respuesta or "")
        except Exception:
            codigo = ""
        if not (codigo and codigo.strip()):
            self._mostrar_toast(
                "No encontré código para guardar; no se creó el archivo")
            return
        nombre = pendiente.get("sugerencia") or "archivo.txt"
        self._iniciar_guardado_archivo(
            nombre, f"guárdalo como {nombre}", registrar_usuario=False)

    def _iniciar_guardado_archivo(self, nombre: str, mensaje_usuario: str,
                                  registrar_usuario: bool = True):
        autor = self.config.get("nombre_ia", "ZeraiME")
        if registrar_usuario:
            self._agregar_burbuja("Tú", mensaje_usuario, tipo="usuario")

        codigo = self._ultimo_bloque_codigo_ia()

        if not codigo.strip():
            self._agregar_burbuja(
                autor,
                "No veo un bloque de código reciente para guardar. Genera el "
                "código primero y luego dime «guárdalo como archivo.ext».",
                tipo="ia")
            return

        ruta, base = resolver_seguro(nombre)
        if ruta is None:
            self._agregar_burbuja(
                autor,
                f"No puedo guardar en «{nombre}»: usa un nombre dentro de tu "
                f"carpeta de trabajo ({base}).",
                tipo="ia")
            return

        existe = os.path.exists(ruta)
        self._confirmar_guardado(nombre, ruta, base, codigo, existe)

    def _confirmar_guardado(self, nombre: str, ruta: str, base: str,
                            codigo: str, existe: bool):
        ventana = ctk.CTkToplevel(self)
        ventana.title("Guardar archivo")
        ventana.geometry("520x300")
        ventana.minsize(460, 280)
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()
        ventana.configure(fg_color=COLOR_BG_CHAT)

        ctk.CTkLabel(
            ventana, text="📄 Guardar archivo en tu carpeta de trabajo",
            font=ctk.CTkFont(size=15, weight="bold"), text_color="#EFE8F6",
        ).pack(anchor="w", padx=20, pady=(18, 8))

        try:
            rel = os.path.relpath(ruta, base)
        except Exception:
            rel = nombre

        ctk.CTkLabel(
            ventana, text=f"Nombre: {rel}",
            font=ctk.CTkFont(size=12), text_color=COLOR_ROSA_SUAVE,
            anchor="w", justify="left", wraplength=470,
        ).pack(fill="x", padx=20, pady=(0, 4))

        ctk.CTkLabel(
            ventana, text=f"Carpeta: {base}",
            font=ctk.CTkFont(size=11), text_color="#A79BB8",
            anchor="w", justify="left", wraplength=470,
        ).pack(fill="x", padx=20, pady=(0, 4))

        ctk.CTkLabel(
            ventana, text=f"Tamaño: {len(codigo)} caracteres",
            font=ctk.CTkFont(size=11), text_color="#A79BB8", anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 4))

        if existe:
            ctk.CTkLabel(
                ventana, text="⚠️ Ya existe un archivo con ese nombre. Se "
                              "sobrescribirá si continúas.",
                font=ctk.CTkFont(size=11), text_color="#E0B84B",
                anchor="w", justify="left", wraplength=470,
            ).pack(fill="x", padx=20, pady=(0, 4))

        fila = ctk.CTkFrame(ventana, fg_color="transparent")
        fila.pack(pady=(14, 16))

        def confirmar():
            ventana.destroy()
            res = crear_archivo_ws(nombre, codigo, sobrescribir=True)
            if res.get("ok"):
                self._mostrar_toast("Archivo guardado")
                # Tarjeta entregable con Abrir / Abrir carpeta.
                self._agregar_tarjeta_archivo(res.get("rel") or nombre,
                                              "crear")
            else:
                self._agregar_burbuja(
                    "Sistema",
                    f"No se pudo guardar: {res.get('error', 'error desconocido')}",
                    tipo="sistema")

        def cancelar():
            ventana.destroy()
            self._mostrar_toast("Guardado cancelado")

        ctk.CTkButton(
            fila, text="✓ Guardar", width=130, corner_radius=8,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=confirmar,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            fila, text="✕ Cancelar", width=130, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="#3A2C4E",
            text_color="#CFC2DA", hover_color="#3A2C4E", command=cancelar,
        ).pack(side="left")

        ventana.bind("<Return>", lambda _e: confirmar())
        ventana.bind("<Escape>", lambda _e: cancelar())
        ventana.protocol("WM_DELETE_WINDOW", cancelar)
