import os
import threading
from datetime import datetime
import re
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image
from services.voice.voice_output import hablar, detener_habla, asegurar_piper_y_voz_default
from utils.file_reader import extraer_texto_archivo
from services.ai_agent import (
    invocar_ia, reiniciar_memoria, liberar_vram, precargar_modelo_chat,
    deshacer_ultimo_turno, editar_ultimo_mensaje_ia,
    generar_investigacion_profunda,
)
from services.background_monitor import SystemMonitor
from services.image_vision import generar_descripcion_visual
from services.context_injector import inyectar_identidad_oculta
from services.file_search_engine import (
    FileIndexer, interpretar_consulta, buscar_por_nombre,
    ejecutar_filtro, calcular_estructura_carpetas, formatear_tamano,
    MODELO_CHAT_DEFAULT, MODELO_CODIGO_DEFAULT,
)
from tkinter import ttk, Menu
from model.code_verifier import verificar_codigo
from view.floating_bubble import ClipboardWatcher
import difflib

# Paleta de colores para el diseño de ZeraiME
COLOR_BG_CHAT = "#15181C"
COLOR_BUBBLE_USUARIO = "#22303C"
COLOR_BUBBLE_IA = "#16302E"
COLOR_BUBBLE_SISTEMA = "#2B2412"
COLOR_ACCENT_USUARIO = "#7FB3E8"
COLOR_ACCENT_IA = "#4FD1C5"
COLOR_ACCENT_SISTEMA = "#E0B84B"
COLOR_TEXTO_HORA = "#6B7280"
COLOR_AVATAR_USUARIO = "#3B5D7A"
COLOR_AVATAR_IA = "#1F5A55"
COLOR_BTN_LIBERAR = "#4A5568"
COLOR_BTN_LIBERAR_HOVER = "#37424F"
COLOR_BTN_DESPERTAR = "#2B7A78"
COLOR_BTN_DESPERTAR_HOVER = "#1F5A58"
COLOR_BTN_APAGAR = "#8B3A3A"
COLOR_BTN_APAGAR_HOVER = "#6B2C2C"
COLOR_BTN_DETENER = "#B8860B"
COLOR_BTN_DETENER_HOVER = "#8B6508"
COLOR_BTN_ADJUNTAR = "#4682B4"
COLOR_BTN_ADJUNTAR_HOVER = "#315F86"
COLOR_BTN_CODIGO = "#2B7A78"
COLOR_BTN_IMAGEN = "#7A5C2B"
COLOR_BTN_IMAGEN_HOVER = "#5A431F"
COLOR_BTN_INVESTIGAR = "#6B4FA0"
COLOR_BTN_INVESTIGAR_HOVER = "#563F7E"
COLOR_BUBBLE_INVESTIGACION = "#132C3E"
COLOR_ACCENT_INVESTIGACION = "#8AB4F8"


MARGEN_BURBUJA_PX = 160
WRAPLENGTH_MINIMO_PX = 220

class ChatTab(ctk.CTkFrame):
    def __init__(self, master, config: dict):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.archivo_adjunto = None
        self.generacion_abortada = False
        self._bubble_labels: list = []
        self._resize_after_id = None

        self.transcript_lines: list[str] = []
        self._mensajes: list[dict] = []
        self.ultimo_mensaje_usuario = ""
        self.ultimo_texto_adjunto = ""
        self.ultimo_modo_codigo = False
        self.ultimo_modo_investigacion = False
        self.voz_activada = True
        self._construir_widgets()
        self._desbloquear_ui()
        self.btn_despertar.configure(state="normal")
        self._set_estado_modelo("dormido")
        self.monitor = SystemMonitor(self._mostrar_alerta_autonoma)

        self._precalentar_ubicacion()
        threading.Thread(target=self._hilo_preparar_voz, daemon=True).start()
        self.caja_rapida_externa = None
        self.clipboard_watcher = ClipboardWatcher(on_click_callback=self._abrir_reparacion_rapida)
        self.clipboard_watcher.start()

        self.scroll_chat.bind("<Configure>", self._on_chat_resize, add="+")
        self.after(0, self._fijar_tamano_minimo_ventana)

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

            self.chk_modo_codigo.select()
            self._agregar_burbuja("Tú", mensaje_final, tipo="usuario")
            self._bloquear_ui(procesando=True)

            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            self.ultimo_modo_codigo = True

            threading.Thread(
                target=self._obtener_respuesta,
                args=(mensaje_final, False, "", True),
                daemon=True,
            ).start()

        ctk.CTkButton(ventana, text="Enviar al asistente el código", command=ensamblar_y_enviar).pack(pady=(0, 20))

    # ======================================================================
    # CONSTRUCCIÓN DE LA UI
    # ======================================================================
    def _construir_widgets(self):
        # --- BARRA SUPERIOR ---
        barra_superior = ctk.CTkFrame(self, fg_color="transparent")
        barra_superior.pack(fill="x", padx=14, pady=(14, 8))

        grupo_izq = ctk.CTkFrame(barra_superior, fg_color="transparent")
        grupo_izq.pack(side="left")

        self.btn_despertar = ctk.CTkButton(
            grupo_izq, text="⚡ Despertar", width=110, corner_radius=8,
            fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=self._despertar_modelo
        )
        self.btn_despertar.pack(side="left", padx=(0, 8))

        self.btn_apagar = ctk.CTkButton(
            grupo_izq, text="💤 Apagar", width=100, corner_radius=8,
            fg_color=COLOR_BTN_APAGAR, hover_color=COLOR_BTN_APAGAR_HOVER,
            command=self._apagar_modelo
        )
        self.btn_apagar.pack(side="left", padx=(0, 8))

        # Antes había DOS bloques idénticos creando "btn_detener" (el
        # segundo pisaba la referencia del primero, pero ambos quedaban
        # empacados en pantalla -> dos botones visibles). Se deja uno solo.
        self.btn_detener = ctk.CTkButton(
            grupo_izq, text="🛑 Detener", width=90, corner_radius=8,
            fg_color=COLOR_BTN_DETENER, hover_color=COLOR_BTN_DETENER_HOVER, state="disabled",
            command=self._detener_generacion
        )
        self.btn_detener.pack(side="left")

        self.btn_liberar_ram = ctk.CTkButton(
            grupo_izq, text="🧹 Liberar RAM", width=130, corner_radius=8,
            fg_color=COLOR_BTN_LIBERAR, hover_color=COLOR_BTN_LIBERAR_HOVER,
            command=self._liberar_ram_manual
        )
        self.btn_liberar_ram.pack(side="left", padx=(8, 0))

        self.btn_toggle_voz = ctk.CTkButton(
            grupo_izq, text="Voz activada", width=130, corner_radius=8,
            fg_color=COLOR_BTN_LIBERAR, hover_color=COLOR_BTN_LIBERAR_HOVER,
            command=self._alternar_voz
        )
        self.btn_toggle_voz.pack(side="left", padx=(8, 0))

        self.lbl_estado = ctk.CTkLabel(
            barra_superior, text="⚪ Modelo dormido",
            font=ctk.CTkFont(size=12), text_color="gray60"
        )
        self.lbl_estado.pack(side="left", padx=(16, 0))

        grupo_der = ctk.CTkFrame(barra_superior, fg_color="transparent")
        grupo_der.pack(side="right")

        ctk.CTkButton(
            grupo_der, text="Nuevo", width=110, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="gray40", text_color="gray70",
            hover_color="#242424",
            command=self._nuevo_chat
        ).pack(side="right", padx=(8, 0))

        self.btn_copiar_chat = ctk.CTkButton(
            grupo_der, text="Copiar chat", width=120, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="gray40", text_color="gray70",
            hover_color="#242424",
            command=self._copiar_chat_completo
        )
        self.btn_copiar_chat.pack(side="right")

        self.btn_regenerar = ctk.CTkButton(
            grupo_der, text="↻", width=130, corner_radius=8,
            fg_color="transparent", border_width=1, border_color="gray40", text_color="gray70",
            hover_color="#242424",
            command=self._regenerar_ultima_respuesta
        )
        self.btn_regenerar.pack(side="right", padx=(0, 8))

        # --- ÁREA DE CHAT ---
        self.scroll_chat = ctk.CTkScrollableFrame(self, fg_color=COLOR_BG_CHAT, corner_radius=12)
        self.scroll_chat.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        # --- TOAST de feedback ---
        self.lbl_toast = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=11), text_color="gray50")
        self.lbl_toast.pack(fill="x", padx=18)

        # --- BARRA INFERIOR ---
        frame_inferior = ctk.CTkFrame(self, fg_color="transparent")
        frame_inferior.pack(fill="x", padx=14, pady=(4, 14))
        frame_inferior.grid_columnconfigure(1, weight=1)

        self.frame_chip = ctk.CTkFrame(frame_inferior, fg_color="#20262B", corner_radius=8)
        self.lbl_archivo = ctk.CTkLabel(self.frame_chip, text="", font=ctk.CTkFont(size=12))
        self.lbl_archivo.pack(side="left", padx=(10, 4), pady=6)
        ctk.CTkButton(
            self.frame_chip, text="✕", width=24, height=24, corner_radius=6,
            fg_color="transparent", text_color="#E88", hover_color="#3A2222",
            command=self._quitar_archivo
        ).pack(side="left", padx=(0, 8), pady=6)

        fila_controles = ctk.CTkFrame(frame_inferior, fg_color="transparent")
        fila_controles.grid(row=1, column=0, columnspan=5, sticky="ew")
        fila_controles.grid_columnconfigure(2, weight=1)

        self.btn_adjuntar = ctk.CTkButton(
            fila_controles, text="📎", width=40, corner_radius=8,
            fg_color=COLOR_BTN_ADJUNTAR, hover_color=COLOR_BTN_ADJUNTAR_HOVER,
            command=self._adjuntar_archivo
        )
        self.btn_adjuntar.grid(row=0, column=0, padx=(0, 8))

        self.chk_modo_codigo = ctk.CTkCheckBox(
            fila_controles, text="Modo código", font=ctk.CTkFont(size=12),
            width=100, checkbox_width=18, checkbox_height=18,
            fg_color=COLOR_BTN_CODIGO, hover_color=COLOR_BTN_DESPERTAR_HOVER,
        )
        self.chk_modo_codigo.grid(row=0, column=1, padx=(0, 8))

        self.entry_mensaje = ctk.CTkEntry(
            fila_controles, corner_radius=10, height=38,
            placeholder_text="Escribe tu mensaje o instrucción para el archivo..."
        )
        self.entry_mensaje.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        self.entry_mensaje.bind("<Return>", lambda _evento: self._enviar_mensaje())

        self.btn_enviar = ctk.CTkButton(
            fila_controles, text="Enviar", width=80, height=38, corner_radius=10,
            command=self._enviar_mensaje
        )
        self.btn_enviar.grid(row=0, column=3, padx=(0, 8))

        self.btn_codigo = ctk.CTkButton(
            fila_controles, text="💻", width=40, height=38, corner_radius=10,
            fg_color=COLOR_BTN_CODIGO, hover_color=COLOR_BTN_DESPERTAR_HOVER,
            command=self._abrir_menu_codigo
        )
        self.btn_codigo.grid(row=0, column=4, padx=(0, 8))

        self.btn_imagen = ctk.CTkButton(
            fila_controles, text="🖼️", width=40, height=38, corner_radius=10,
            fg_color=COLOR_BTN_IMAGEN, hover_color=COLOR_BTN_IMAGEN_HOVER,
            command=self._abrir_menu_imagen
        )
        self.btn_imagen.grid(row=0, column=5)

        self.btn_buscador = ctk.CTkButton(
            fila_controles, text="🔍", width=40, height=38, corner_radius=10,
            fg_color="#2B5A8B", hover_color="#1F4266",
            command=self._abrir_menu_buscador_archivos
        )
        self.btn_buscador.grid(row=0, column=6, padx=(8, 0))

        self.btn_investigar = ctk.CTkButton(
            fila_controles,
            text="🧠",
            width=40,
            height=38,
            corner_radius=10,
            fg_color=COLOR_BTN_INVESTIGAR,
            hover_color=COLOR_BTN_INVESTIGAR_HOVER,
            command=self._enviar_investigacion
        )
        self.btn_investigar.grid(row=0, column=7, padx=(8, 0))

    # ======================================================================
    # TAMAÑO DE VENTANA / WRAPLENGTH DINÁMICO
    # ======================================================================
    def _fijar_tamano_minimo_ventana(self):
        """Evita que la ventana arranque tan angosta que el chat quede
        cortado -- antes había que estirarla manualmente para ver todo."""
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
        if ancho < 100:  # aún no se ha renderizado (primer frame)
            ancho = self.winfo_toplevel().winfo_width() or 900
        return max(WRAPLENGTH_MINIMO_PX, ancho - MARGEN_BURBUJA_PX)

    def _on_chat_resize(self, event=None):
        # Debounce: solo reajusta 120ms después del último evento de resize,
        # para no recalcular en cada pixel mientras el usuario arrastra.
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

    # ======================================================================
    # MENÚS DE HERRAMIENTAS (código / imagen)
    # ======================================================================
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

            self.chk_modo_codigo.select()
            self._agregar_burbuja("Tú", mensaje_final, tipo="usuario")
            self._bloquear_ui(procesando=True)

            # Se guarda para que "Regenerar" pueda reenviar exactamente lo
            # mismo si el usuario no queda conforme con la respuesta.
            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            self.ultimo_modo_codigo = True

            threading.Thread(
                target=self._obtener_respuesta,
                args=(mensaje_final, False, "", True),
                daemon=True,
            ).start()

        ctk.CTkButton(ventana_codigo, text="🚀 Enviar a Zerai", command=ensamblar_y_enviar).pack(pady=(0, 20))


    # --- INICIO MODIFICACIONES PARA PROCESAMIENTO DE IMAGEN EN HILO ---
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
            text_color="gray60", fg_color="transparent"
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

            # 1. Agregamos la burbuja del usuario inmediatamente
            self._agregar_burbuja("Tú", f"{instruccion} 📷 (imagen adjunta)", tipo="usuario")

            # 2. Bloqueamos la UI y mostramos que estamos procesando la imagen
            self._bloquear_ui(procesando=True)
            self._set_estado_modelo("pensando")
            self.lbl_estado.configure(text="🖼️ Analizando imagen (esto puede tardar si se descarga el modelo)...", text_color=COLOR_ACCENT_SISTEMA)

            # 3. Lanzamos el proceso pesado en un HILO SEPARADO
            threading.Thread(
                target=self._hilo_procesar_imagen,
                args=(ruta, instruccion),
                daemon=True
            ).start()

        ctk.CTkButton(ventana_imagen, text="🚀 Enviar a Zerai", command=ensamblar_y_enviar).pack(pady=(0, 20))

    def _hilo_procesar_imagen(self, ruta: str, instruccion: str):
        """Ejecuta la generación de descripción visual en segundo plano para no congelar Tkinter"""
        try:
            descripcion_visual = generar_descripcion_visual(
                ruta,
                callback_progreso=lambda prog, msg: self.after(0, lambda: self.lbl_estado.configure(text=f"🖼️ {msg}", text_color=COLOR_ACCENT_SISTEMA))
            )

            if descripcion_visual.strip().startswith("**[No se pudo analizar"):
                self.after(0, self._finalizar_respuesta, "⚠️ Error de Visión", descripcion_visual)
                return

            mensaje_final = f"{instruccion}\n\n{descripcion_visual}"

            self.ultimo_mensaje_usuario = mensaje_final
            self.ultimo_texto_adjunto = ""
            self.ultimo_modo_codigo = False

            self.after(0, lambda: self._set_estado_modelo("pensando"))

            self._obtener_respuesta(mensaje_final)

        except Exception as e:
            self.after(0, self._finalizar_respuesta, "⚠️ Error de Visión", f"Fallo al procesar la imagen: {str(e)}")
    # --- FIN MODIFICACIONES ---

    # ======================================================================
    # NUEVO: BUSCADOR DE ARCHIVOS ULTRARRÁPIDO
    # ======================================================================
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

        lbl_ruta = ctk.CTkLabel(barra, text=f"📁 {ruta_raiz}", font=ctk.CTkFont(size=12), text_color="gray70")
        lbl_ruta.pack(side="left")

        lbl_estado_indice = ctk.CTkLabel(barra, text="Sin indexar todavía", font=ctk.CTkFont(size=11), text_color="gray50")
        lbl_estado_indice.pack(side="left", padx=(16, 0))

        def elegir_carpeta():
            nueva = filedialog.askdirectory(title="Selecciona la carpeta a indexar")
            if nueva:
                estado["ruta"] = nueva
                lbl_ruta.configure(text=f"📁 {nueva}")

        ctk.CTkButton(barra, text="Cambiar carpeta", width=120, corner_radius=8,
                      fg_color="transparent", border_width=1, border_color="gray40",
                      command=elegir_carpeta).pack(side="right")
        btn_reindexar = ctk.CTkButton(barra, text="🔄 Reindexar", width=110, corner_radius=8,
                                      fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
                                      command=lambda: reindexar())
        btn_reindexar.pack(side="right", padx=(0, 8))

        estilo = ttk.Style()
        estilo.theme_use("default")
        estilo.configure("Buscador.Treeview", background="#1B1F24", fieldbackground="#1B1F24",
                         foreground="white", rowheight=26, borderwidth=0)
        estilo.configure("Buscador.Treeview.Heading", background="#242A31", foreground="gray80", borderwidth=0)
        estilo.map("Buscador.Treeview", background=[("selected", "#2B5A8B")])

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

        # --- Construcción del árbol (carga perezosa: solo lo que se expande) ---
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
                tree.insert(iid, "end", iid=f"{ruta_real}::dummy", text="")  # placeholder para mostrar la flecha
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

            menu = Menu(ventana, tearoff=0, bg="#1B1F24", fg="white",
                        activebackground="#2B5A8B", activeforeground="white", borderwidth=0)
            etiqueta = "📂 Abrir esta carpeta" if es_carpeta else "📂 Abrir carpeta contenedora"
            menu.add_command(label=etiqueta, command=lambda: abrir_en_explorador(ruta_a_abrir))
            menu.add_command(label="📋 Copiar ruta", command=lambda: self._copiar_texto(item, "Ruta copiada"))
            menu.tk_popup(evento.x_root, evento.y_root)

        tree.bind("<Button-3>", mostrar_menu_contextual)

        # --- Overlay de carga (spinner) ---
        SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        estado["spinner_after_id"] = None
        estado["spinner_indice"] = 0

        overlay = ctk.CTkFrame(frame_tabla, fg_color="#0F1215", corner_radius=0)
        lbl_spinner = ctk.CTkLabel(overlay, text="", font=ctk.CTkFont(size=30))
        lbl_spinner.pack(expand=True)
        lbl_spinner_texto = ctk.CTkLabel(overlay, text="Cargando...", font=ctk.CTkFont(size=13), text_color="gray70")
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

        # --- Indexado + cálculo de estructura (TODO en hilos, con overlay) ---
        def iniciar_calculo_estructura(mensaje: str = "Calculando pesos de carpetas..."):
            mostrar_carga(mensaje)
            btn_reindexar.configure(state="disabled")
            threading.Thread(target=hilo_calcular_estructura, daemon=True).start()

        def hilo_calcular_estructura():
            # Esto es lo que antes se llamaba directo en el hilo principal
            # y congelaba la ventana ("No responde") mientras sumaba los
            # pesos de todas las carpetas de un índice grande (ej. disco
            # C: completo). Ahora corre en segundo plano.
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

        # --- Barra inferior: filtro instantáneo + búsqueda con IA ---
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

        lbl_estado_ia = ctk.CTkLabel(frame_inferior, text="", font=ctk.CTkFont(size=11), text_color="gray50")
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

    # ======================================================================
    # DIFF VISUAL Y BURBUJAS DE CHAT
    # ======================================================================
    _PATRON_BLOQUE_CODIGO = re.compile(r"```(\w*)\n?(.*?)```", re.DOTALL)

    def _extraer_bloque_codigo(self, texto: str):
        """Busca el PRIMER bloque de código markdown en texto."""
        match = self._PATRON_BLOQUE_CODIGO.search(texto)
        if not match:
            return None

        lenguaje = (match.group(1) or "").strip()
        codigo = match.group(2).strip("\n")
        texto_antes = texto[:match.start()].strip()
        texto_despues = texto[match.end():].strip()

        return texto_antes, lenguaje, codigo, texto_despues

    def _obtener_codigo_original_para_diff(self) -> str:
        if not self.ultimo_mensaje_usuario:
            return ""
        resultado = self._extraer_bloque_codigo(self.ultimo_mensaje_usuario)
        if not resultado:
            return ""
        _, _, codigo_original, _ = resultado
        return codigo_original

    def _pintar_diff(self, txt_diff: ctk.CTkTextbox, codigo_viejo: str, codigo_nuevo: str):
        COLOR_BG_AGREGADO = "#1E3A2A"
        COLOR_FG_AGREGADO = "#8FE0AE"
        COLOR_BG_ELIMINADO = "#3A2020"
        COLOR_FG_ELIMINADO = "#E89A9A"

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

    def _agregar_burbuja(self, autor: str, texto: str, tipo: str = "ia"):
        """tipo: 'usuario' | 'ia' | 'sistema'"""
        hora_str = datetime.now().strftime("%H:%M")

        self.transcript_lines.append(f"[{hora_str}] {autor}: {texto}")
        indice_transcript = len(self.transcript_lines) - 1

        if tipo == "sistema":
            pill = ctk.CTkFrame(self.scroll_chat, fg_color=COLOR_BUBBLE_SISTEMA, corner_radius=14)
            pill.pack(anchor="center", padx=10, pady=6)
            ctk.CTkLabel(
                pill, text=f"⚙ {texto}", font=ctk.CTkFont(size=11),
                text_color=COLOR_ACCENT_SISTEMA
            ).pack(padx=14, pady=6)
            self._auto_scroll()
            return

        es_usuario = (tipo == "usuario")
        color_fondo = COLOR_BUBBLE_USUARIO if es_usuario else COLOR_BUBBLE_IA
        color_autor = COLOR_ACCENT_USUARIO if es_usuario else COLOR_ACCENT_IA
        color_avatar = COLOR_AVATAR_USUARIO if es_usuario else COLOR_AVATAR_IA
        alineacion = "e" if es_usuario else "w"
        inicial = "T" if es_usuario else (autor[:1].upper() if autor else "IA")

        # --- Detección temprana: ¿trae un bloque de código? Si sí, la burbuja
        # usa layout ancho (fill/expand) en vez del margen angosto normal,
        # para que el código no se vea apretado y no dependa de scroll horizontal. ---
        segmento_codigo = self._extraer_bloque_codigo(texto) if tipo == "ia" else None
        es_burbuja_ancha = segmento_codigo is not None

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

        burbuja = ctk.CTkFrame(fila, fg_color=color_fondo, corner_radius=14)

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

        ctk.CTkButton(
            header, text="⧉", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="gray50", hover_color="#2A2A2A",
            font=ctk.CTkFont(size=11),
            command=lambda t=texto: self._copiar_texto(t, "Mensaje copiado")
        ).pack(side="right")

        item = {
            "tipo": tipo, "autor": autor, "texto": texto,
            "contenedor": contenedor, "burbuja": burbuja,
            "label": None, "indice_transcript": indice_transcript,
            "_editando": False,
        }
        self._mensajes.append(item)

        ctk.CTkButton(
            header, text="REPETIR", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="gray50", hover_color="#2A2A2A",
            font=ctk.CTkFont(size=11),
            command=lambda item=item: self._repetir_en_voz_alta(item)
        ).pack(side="right", padx=(0, 4))

        ctk.CTkButton(
            header, text="EDITAR MENSAJE", width=20, height=18, corner_radius=4,
            fg_color="transparent", text_color="gray50", hover_color="#2A2A2A",
            font=ctk.CTkFont(size=11),
            command=lambda item=item: self._iniciar_edicion_burbuja(item)
        ).pack(side="right", padx=(0, 4))

        if segmento_codigo is None:
            # Camino normal: texto plano en un CTkLabel
            label_texto = ctk.CTkLabel(
                burbuja, text=texto, justify="left", wraplength=self._calcular_wraplength(), anchor="w"
            )
            label_texto.pack(fill="x", padx=12, pady=(2, 10))
            self._bubble_labels.append(label_texto)
            item["label"] = label_texto

        else:
            texto_antes, _lenguaje, codigo_nuevo, texto_despues = segmento_codigo

            if texto_antes:
                label_antes = ctk.CTkLabel(
                    burbuja, text=texto_antes, justify="left",
                    wraplength=self._calcular_wraplength(), anchor="w"
                )
                label_antes.pack(fill="x", padx=12, pady=(2, 6))
                self._bubble_labels.append(label_antes)
                item["label"] = label_antes

            codigo_viejo = self._obtener_codigo_original_para_diff()

            txt_diff = ctk.CTkTextbox(
                burbuja, wrap="none", font=ctk.CTkFont(family="Consolas", size=12),
                fg_color="#0F1215", corner_radius=8, activate_scrollbars=True,
            )
            txt_diff.pack(fill="both", expand=True, padx=12, pady=(2, 8))
            self._pintar_diff(txt_diff, codigo_viejo, codigo_nuevo)

            ctk.CTkButton(
                burbuja, text="📋 Copiar Solución", corner_radius=8,
                fg_color=COLOR_BTN_DESPERTAR, hover_color=COLOR_BTN_DESPERTAR_HOVER,
                command=lambda c=codigo_nuevo: self._copiar_texto(c, "Código copiado, listo para pegar")
            ).pack(padx=12, pady=(0, 10))

            if texto_despues:
                label_despues = ctk.CTkLabel(
                    burbuja, text=texto_despues, justify="left",
                    wraplength=self._calcular_wraplength(), anchor="w"
                )
                label_despues.pack(fill="x", padx=12, pady=(0, 10))
                self._bubble_labels.append(label_despues)
                item["label"] = label_despues

            if item["label"] is None:
                label_vacia = ctk.CTkLabel(burbuja, text="", height=1)
                label_vacia.pack(fill="x", padx=12, pady=(0, 2))
                self._bubble_labels.append(label_vacia)
                item["label"] = label_vacia

        self._auto_scroll()

    def _auto_scroll(self):
        self.scroll_chat.update_idletasks()
        self.after(10, self._hacer_scroll_abajo)

    def _hacer_scroll_abajo(self):
        try:
            self.scroll_chat._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass
    # ======================================================================
    # NUEVO: EDITAR UNA RESPUESTA DE ZERAI YA EN PANTALLA
    # ======================================================================
    def _repetir_en_voz_alta(self, item: dict):
        hablar(
            item["texto"], self.config.get("voz_tts"),
            self.config.get("voz_velocidad", 1.0),
            self.config.get("voz_tono", 0.0),
        )

    def _iniciar_edicion_burbuja(self, item: dict):
        """Reemplaza temporalmente el texto de una burbuja de Zerai por un
        cuadro editable, para que el usuario corrija a mano errores de la
        respuesta sin tener que regenerarla por completo."""
        if item.get("_editando"):
            return
        item["_editando"] = True

        label = item["label"]
        burbuja = item["burbuja"]
        texto_actual = item["texto"]

        label.pack_forget()

        caja_edicion = ctk.CTkTextbox(
            burbuja, height=90, wrap="word",
            fg_color="#0F1215", corner_radius=8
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
            fg_color="transparent", border_width=1, border_color="gray40", text_color="gray70",
            hover_color="#242424",
            command=cancelar
        ).pack(side="left")

    def _aplicar_edicion_burbuja(self, item: dict, nuevo_texto: str):
        """Actualiza la burbuja/transcripción en pantalla y, si esta era la
        ÚLTIMA respuesta de Zerai en la conversación, también corrige el
        historial interno que usa el modelo (para que el contexto de los
        próximos turnos sea consistente con lo que el usuario aprobó)."""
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
    # ======================================================================
    # NUEVO: REGENERAR LA ÚLTIMA RESPUESTA DE ZERAI
    # ======================================================================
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

        # Investigación profunda NO se guarda en historial de IA normal.
        # Por eso solo deshacemos turno si NO era investigación.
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
                args=(
                    self.ultimo_mensaje_usuario,
                    False,
                    self.ultimo_texto_adjunto,
                    self.ultimo_modo_codigo
                ),
                daemon=True,
            ).start()

    # ======================================================================
    # INVESTIGACIÓN PROFUNDA (BOTÓN 🧠)
    # ======================================================================
    def _enviar_investigacion(self):
        """
        Envía el texto actual del entry como investigación profunda.
        """
        if self.btn_enviar.cget("state") == "disabled":
            return

        mensaje_crudo = self.entry_mensaje.get().strip()

        if not mensaje_crudo:
            self._mostrar_toast("Escribe primero el tema que quieres investigar")
            return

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

        threading.Thread(
            target=self._hilo_investigacion,
            args=(mensaje,),
            daemon=True
        ).start()

    def _hilo_investigacion(self, mensaje: str):
        """
        Hilo que ejecuta la investigación profunda sin congelar la UI.
        """
        try:
            print(f"[CHAT] Lanzando investigación profunda: {mensaje}")
            resultado = generar_investigacion_profunda(mensaje)
        except Exception as e:
            resultado = {
                "ok": False,
                "mensaje": f"Excepción en investigación: {str(e)}"
            }

        self.after(0, self._finalizar_investigacion, resultado)

    def _finalizar_investigacion(self, resultado: dict):
        """
        Callback en hilo principal para mostrar el resultado de investigación.
        """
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
                )
            return

        self._agregar_burbuja_investigacion(resultado)
        self._desbloquear_ui()

        texto_voz = resultado.get("respuesta_voz", "Investigación completada.")

        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.mostrar_respuesta(texto_voz)

        if self.voz_activada:
            hablar(
                texto_voz,
                self.config.get("voz_tts"),
                self.config.get("voz_velocidad", 1.0),
                self.config.get("voz_tono", 0.0),
            )

    def _formatear_investigacion_texto(self, resultado: dict) -> str:
        """
        Convierte la investigación a texto plano para copiar/transcripción.
        Versión mejorada con soporte para campos especializados.
        """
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

        # Notación matemática
        if datos.get("notacion_matematica"):
            lineas.append("Definición formal / Fórmula:")
            lineas.append(datos["notacion_matematica"])
            lineas.append("")

        # Ejemplo práctico
        if datos.get("ejemplo_practico"):
            lineas.append("Ejemplo práctico paso a paso:")
            lineas.append(datos["ejemplo_practico"])
            lineas.append("")

        # Ejemplo de código
        if datos.get("ejemplo_codigo"):
            lineas.append("Ejemplo de código:")
            lineas.append(datos["ejemplo_codigo"])
            lineas.append("")

        if datos.get("puntos_clave"):
            lineas.append("Puntos clave:")
            for punto in datos["puntos_clave"]:
                lineas.append(f"- {punto}")
            lineas.append("")

        # Aplicaciones
        if datos.get("aplicaciones"):
            lineas.append("Aplicaciones prácticas:")
            for app in datos["aplicaciones"]:
                lineas.append(f"→ {app}")
            lineas.append("")

        # Mejores prácticas (programación)
        if datos.get("mejores_practicas"):
            lineas.append("Mejores prácticas:")
            for practica in datos["mejores_practicas"]:
                lineas.append(f"✓ {practica}")
            lineas.append("")

        if datos.get("analisis"):
            lineas.append("Análisis:")
            lineas.append(datos["analisis"])
            lineas.append("")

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
        """
        Burbuja especial para investigación profunda.
        Versión mejorada con soporte para ejemplos matemáticos y código.
        """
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
            text_color="gray50",
            hover_color="#2A2A2A",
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
            """Para código y matemáticas que necesitan alineación fija."""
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

            # Frame con fondo oscuro para código/matemáticas
            frame_codigo = ctk.CTkFrame(
                contenido,
                fg_color="#0F1215",
                corner_radius=8
            )
            frame_codigo.pack(fill="x", pady=(0, 8))

            lbl_codigo = ctk.CTkLabel(
                frame_codigo,
                text=texto_seccion,
                justify="left",
                font=ctk.CTkFont(family="Consolas", size=11),
                text_color="#E0E0E0",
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

        # Notación matemática (con formato especial)
        if datos.get("notacion_matematica"):
            agregar_seccion_monoespaciada(
                "Definición formal / Fórmula",
                datos["notacion_matematica"]
            )

        # Ejemplo práctico (con formato especial)
        if datos.get("ejemplo_practico"):
            agregar_seccion_monoespaciada(
                "Ejemplo práctico paso a paso",
                datos["ejemplo_practico"]
            )

        # Ejemplo de código (con formato especial)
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

        # Aplicaciones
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
                    text_color="gray70"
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

    # ======================================================================
    # COPIAR AL PORTAPAPELES
    # ======================================================================
    def _copiar_texto(self, texto: str, mensaje_toast: str = "Copiado"):
        self.clipboard_clear()
        self.clipboard_append(texto)
        self.update()
        self._mostrar_toast(f"📋 {mensaje_toast}")

    def _copiar_chat_completo(self):
        if not self.transcript_lines:
            self._mostrar_toast("No hay nada que copiar todavía")
            return

        texto_completo = "\n\n".join(linea for linea in self.transcript_lines if linea)
        self._copiar_texto(texto_completo, "Chat completo copiado al portapapeles")

    def _mostrar_toast(self, texto: str):
        self.lbl_toast.configure(text=texto)
        self.after(2500, lambda: self.lbl_toast.configure(text=""))

    # ======================================================================
    # ESTADO DEL MODELO / CONTROLES
    # ======================================================================
    def _set_estado_modelo(self, estado: str):
        mapa = {
            "dormido": ("⚪ Modelo dormido", "gray60"),
            "despertando": ("🟡 Despertando...", COLOR_ACCENT_SISTEMA),
            "listo": ("🟢 Modelo listo", COLOR_ACCENT_IA),
            "pensando": ("🟡 Pensando...", COLOR_ACCENT_SISTEMA),
        }
        texto, color = mapa.get(estado, ("⚪ Modelo dormido", "gray60"))
        self.lbl_estado.configure(text=texto, text_color=color)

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

        if self.voz_activada:
            self.btn_toggle_voz.configure(text="Voz activada", fg_color=COLOR_BTN_LIBERAR)
        else:
            detener_habla()
            self.btn_toggle_voz.configure(text="Voz desactivada", fg_color=COLOR_BTN_APAGAR)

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
        threading.Thread(target=liberar_vram, daemon=True).start()

        self._agregar_burbuja("Sistema", "Generación detenida por el usuario.", tipo="sistema")
        self._set_estado_modelo("dormido")
        self._desbloquear_ui()

        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa._volver_a_modo_escritura()

    def _bloquear_ui(self, procesando=True):
        self.entry_mensaje.configure(state="disabled")
        self.btn_enviar.configure(state="disabled")
        self.btn_adjuntar.configure(state="disabled")
        self.chk_modo_codigo.configure(state="disabled")
        self.btn_codigo.configure(state="disabled")
        self.btn_imagen.configure(state="disabled")
        self.btn_liberar_ram.configure(state="disabled")
        self.btn_regenerar.configure(state="disabled")
        self.btn_investigar.configure(state="disabled")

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
        self.chk_modo_codigo.configure(state="normal")
        self.btn_codigo.configure(state="normal")
        self.btn_imagen.configure(state="normal")
        self.btn_apagar.configure(state="normal")
        self.btn_despertar.configure(state="disabled")
        self.btn_detener.configure(state="disabled")
        self.btn_liberar_ram.configure(state="normal")
        self.btn_regenerar.configure(state="normal")
        self.btn_investigar.configure(state="normal")

        if self.lbl_estado.cget("text") == "🟡 Pensando...":
            self._set_estado_modelo("listo")

    # ======================================================================
    # RAG LIGERO (ADJUNTOS)
    # ======================================================================
    def _adjuntar_archivo(self):
        ruta = filedialog.askopenfilename(
            title="Selecciona un archivo para el RAG",
            filetypes=[("Documentos soportados", "*.pdf *.docx *.txt")]
        )

        if ruta:
            self.archivo_adjunto = ruta
            nombre = os.path.basename(ruta)
            self.lbl_archivo.configure(text=f"📄 {nombre}")
            self.frame_chip.grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 6))

    def _quitar_archivo(self):
        self.archivo_adjunto = None
        self.lbl_archivo.configure(text="")
        self.frame_chip.grid_forget()

    # ======================================================================
    # FLUJO PRINCIPAL DE CHAT
    # ======================================================================
    def _nuevo_chat(self):
        reiniciar_memoria()

        for widget in self.scroll_chat.winfo_children():
            widget.destroy()

        self.transcript_lines.clear()
        self._bubble_labels.clear()
        self._mensajes.clear()

        self.ultimo_mensaje_usuario = ""
        self.ultimo_texto_adjunto = ""
        self.ultimo_modo_codigo = False
        self.ultimo_modo_investigacion = False

        self._agregar_burbuja("Sistema", "Historial limpiado. Contexto en cero.", tipo="sistema")

    def solicitar_confirmacion_voz(self, resultado: dict):
        """
        Muestra un cuadro para confirmar o corregir una palabra que el
        micrófono no transcribió con suficiente confianza.
        """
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
                text_color="gray50"
            ).pack(anchor="w", padx=20, pady=(0, 6))

        ctk.CTkLabel(
            ventana,
            text=f'Mensaje completo: "{texto_completo}"',
            font=ctk.CTkFont(size=11),
            text_color="gray60",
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
            border_color="gray40",
            text_color="gray70",
            hover_color="#242424",
            command=cancelar
        ).pack(side="left")

        ventana.bind("<Return>", lambda _e: confirmar_y_enviar())

    def recibir_texto_de_voz(self, texto: str):
        """
        Se llama desde app_window.py cuando el pipeline de voz ya transcribió
        y etiquetó un mensaje.
        """
        if self.btn_enviar.cget("state") == "disabled":
            self._mostrar_toast("Zerai sigue procesando, espera un momento")
            return

        self.entry_mensaje.delete(0, "end")
        self.entry_mensaje.insert(0, texto)
        self._enviar_mensaje()

    def _enviar_mensaje(self):
        if self.btn_enviar.cget("state") == "disabled":
            return

        mensaje_crudo = self.entry_mensaje.get().strip()
        ruta_adjunto = self.archivo_adjunto

        if not mensaje_crudo and not ruta_adjunto:
            return

        modo_codigo = self.chk_modo_codigo.get() == 1
        mensaje = inyectar_identidad_oculta(mensaje_crudo)

        texto_burbuja = mensaje
        if ruta_adjunto:
            texto_burbuja += f"\n📄 Adjunto: {os.path.basename(ruta_adjunto)}"

        self._agregar_burbuja("Tú", texto_burbuja.strip(), tipo="usuario")

        self.entry_mensaje.delete(0, "end")
        self._quitar_archivo()

        self._bloquear_ui(procesando=True)

        threading.Thread(
            target=self._hilo_extraccion_e_inferencia,
            args=(mensaje, ruta_adjunto, modo_codigo),
            daemon=True,
        ).start()

    def _hilo_extraccion_e_inferencia(self, mensaje: str, ruta_archivo: str, modo_codigo: bool):
        texto_extraido = ""

        if ruta_archivo:
            try:
                texto_extraido = extraer_texto_archivo(ruta_archivo)
            except Exception as e:
                self.after(0, self._finalizar_respuesta, "⚠️ Error I/O", f"Fallo al procesar documento: {str(e)}")
                return

        self.ultimo_mensaje_usuario = mensaje
        self.ultimo_texto_adjunto = texto_extraido
        self.ultimo_modo_codigo = modo_codigo
        self.ultimo_modo_investigacion = False

        self._obtener_respuesta(
            mensaje,
            es_saludo_oculto=False,
            texto_adjunto=texto_extraido,
            modo_codigo=modo_codigo
        )

    def _obtener_respuesta(self, mensaje: str, es_saludo_oculto: bool = False, texto_adjunto: str = "", modo_codigo: bool = False):
        autor = self.config.get("nombre_ia", "ZeraiME")

        try:
            respuesta = invocar_ia(
                mensaje,
                texto_adjunto=texto_adjunto,
                modo_codigo=modo_codigo
            )
        except Exception as e:
            autor = "⚠️ Sistema"
            respuesta = f"Excepción en LLM: {str(e)}"

        self.after(0, self._finalizar_respuesta, autor, respuesta)

    def _finalizar_respuesta(self, autor: str, respuesta: str):
        if self.generacion_abortada:
            self.generacion_abortada = False

            if self.caja_rapida_externa is not None:
                self.caja_rapida_externa._volver_a_modo_escritura()
            return

        self._agregar_burbuja(autor, respuesta, tipo="ia")
        self._desbloquear_ui()

        if self.caja_rapida_externa is not None:
            self.caja_rapida_externa.mostrar_respuesta(respuesta)

        if self.voz_activada and not autor.startswith("⚠️"):
            hablar(
                respuesta,
                self.config.get("voz_tts"),
                self.config.get("voz_velocidad", 1.0),
                self.config.get("voz_tono", 0.0),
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
            ))