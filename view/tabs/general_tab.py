import threading
import customtkinter as ctk
from tkinter import filedialog
from model.config_manager import (
    guardar_configuracion,
    listar_perfiles,
    obtener_perfil_activo,
    establecer_perfil_activo,
    cargar_configuracion,
    crear_perfil,
    eliminar_perfil,
)
from model.memory_manager import cargar_memoria, agregar_nota, eliminar_nota
from services.voice.voice_input import enrolar_voz_usuario
from services.voice.voice_output import (
    hablar, listar_voces_disponibles, asegurar_piper_y_voz_default, RUTA_VOCES_DIR,
)
from view.avatar_widget import listar_avatares, RUTA_AVATARES_DIR

class GeneralTab(ctk.CTkFrame):
    def __init__(self, master, config: dict, on_avatar_cambiado=None):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.on_avatar_cambiado = on_avatar_cambiado
        self._construir_widgets()

    def _construir_widgets(self):
        # Si ya habia widgets (ej. venimos de un cambio de perfil que
        # reconstruye todo), los tiramos primero para no duplicar.
        for widget in self.winfo_children():
            widget.destroy()

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=0, pady=0)

        # --- SELECTOR DE PERFIL ---
        ctk.CTkLabel(
            scroll, text="Perfil activo", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(15, 2))

        ctk.CTkLabel(
            scroll,
            text="Cada perfil tiene su propio nombre, personalidad y tono. Cambiar aquí actualiza al asistente al instante.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 6))

        frame_perfil = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_perfil.pack(fill="x", padx=10, pady=(0, 15))
        frame_perfil.grid_columnconfigure(0, weight=1)

        self.combo_perfil = ctk.CTkComboBox(
            frame_perfil, values=listar_perfiles(), command=self._on_perfil_seleccionado
        )
        self.combo_perfil.set(obtener_perfil_activo())
        self.combo_perfil.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        botones_perfil = ctk.CTkFrame(frame_perfil, fg_color="transparent")
        botones_perfil.grid(row=0, column=1)

        ctk.CTkButton(
            botones_perfil, text="➕ Nuevo", width=80, command=self._nuevo_perfil
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            botones_perfil, text="📋 Duplicar", width=90, command=self._duplicar_perfil
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            botones_perfil, text="🗑 Eliminar", width=90, fg_color="#B94A48",
            hover_color="#933b3a", command=self._eliminar_perfil_actual
        ).pack(side="left")

        self.lbl_estado_perfil = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_perfil.pack(fill="x", padx=10, pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 15))
        # --- FIN SELECTOR DE PERFIL ---

        ctk.CTkLabel(
            scroll, text="Avatar", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text=f"Crea una carpeta con el nombre del avatar dentro de:\n{RUTA_AVATARES_DIR}\ncon sus imágenes (cuerpo.png, fondo_ojos.png, pupilas.png, boca_*.png).",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 6))

        avatares = listar_avatares()
        self.combo_avatar = ctk.CTkComboBox(
            scroll, values=avatares or ["(sin avatares)"], command=self._on_avatar_seleccionado
        )
        self.combo_avatar.set(self.config.get("avatar_activo") or (avatares[0] if avatares else "(sin avatares)"))
        self.combo_avatar.pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkLabel(
            scroll, text="Nombre de la IA", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        self.entry_nombre = ctk.CTkEntry(scroll, placeholder_text="Ej. Zerai")
        self.entry_nombre.insert(0, self.config.get("nombre_ia", ""))
        self.entry_nombre.pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkLabel(
            scroll, text="Tu nombre", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        self.entry_nombre_usuario = ctk.CTkEntry(scroll, placeholder_text="¿Cómo te llamas?")
        self.entry_nombre_usuario.insert(0, self.config.get("nombre_usuario", ""))
        self.entry_nombre_usuario.pack(fill="x", padx=10, pady=(0, 15))

        # --- SECCIÓN: GÉNEROS ---
        frame_generos = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_generos.pack(fill="x", padx=10, pady=(0, 15))
        frame_generos.grid_columnconfigure(0, weight=1)
        frame_generos.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            frame_generos, text="Sexo de la Asistente", anchor="w",
            font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.combo_sexo_ia = ctk.CTkComboBox(frame_generos, values=["Femenino", "Masculino"])
        self.combo_sexo_ia.set(self.config.get("sexo_ia", "Femenino"))
        self.combo_sexo_ia.grid(row=1, column=0, sticky="ew", padx=(0, 5))

        ctk.CTkLabel(
            frame_generos, text="Sexo del Usuario", anchor="w",
            font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=1, sticky="ew")
        self.combo_sexo_usuario = ctk.CTkComboBox(frame_generos, values=["Masculino", "Femenino"])
        self.combo_sexo_usuario.set(self.config.get("sexo_usuario", "Masculino"))
        self.combo_sexo_usuario.grid(row=1, column=1, sticky="ew")
        # -----------------------------

        ctk.CTkLabel(
            scroll, text="Personalidad", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text="Describe solo cómo es su forma de ser. El nombre se maneja arriba.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 4))

        self.txt_personalidad = ctk.CTkTextbox(scroll, height=140)
        self.txt_personalidad.insert("1.0", self.config.get("personalidad", ""))
        self.txt_personalidad.pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkLabel(
            scroll, text="Tono de sus respuestas", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text="Una palabra o frase corta que describa CÓMO reacciona (ej. 'tierna', 'grosera pero agradable', 'sarcástica').",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 4))

        self.entry_tono = ctk.CTkEntry(scroll, placeholder_text="Ej. tierna")
        self.entry_tono.insert(0, self.config.get("tono_respuesta", ""))
        self.entry_tono.pack(fill="x", padx=10, pady=(0, 15))

        # --- SECCIÓN: MENSAJES AUTOMÁTICOS ---
        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(15, 10))

        ctk.CTkLabel(
            scroll, text="Mensajes automáticos por defecto", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll, text="Estos mensajes aparecerán AL INSTANTE sin esperar a que la IA piense.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11)
        ).pack(fill="x", padx=10, pady=(0, 8))

        ctk.CTkLabel(
            scroll, text="Al completar una acción (Ej. volumen, abrir app):",
            anchor="w", font=ctk.CTkFont(size=11)
        ).pack(fill="x", padx=10, pady=(0, 2))
        self.entry_msg_exito = ctk.CTkEntry(scroll, placeholder_text="Ej. ¡Listo, tarea completada!")
        self.entry_msg_exito.insert(0, self.config.get("mensaje_exito", ""))
        self.entry_msg_exito.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            scroll, text="Alerta de batería baja:",
            anchor="w", font=ctk.CTkFont(size=11)
        ).pack(fill="x", padx=10, pady=(0, 2))
        self.entry_msg_bateria = ctk.CTkEntry(scroll, placeholder_text="Ej. ¡Batería baja, conéctame!")
        self.entry_msg_bateria.insert(0, self.config.get("mensaje_bateria", ""))
        self.entry_msg_bateria.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            scroll, text="Alerta de recordatorio (Cronómetros):",
            anchor="w", font=ctk.CTkFont(size=11)
        ).pack(fill="x", padx=10, pady=(0, 2))
        self.entry_msg_rec = ctk.CTkEntry(scroll, placeholder_text="Ej. ¡Es hora de tu recordatorio!")
        self.entry_msg_rec.insert(0, self.config.get("mensaje_recordatorio", ""))
        self.entry_msg_rec.pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 10))

        # --- SECCIÓN: VOZ DE LA IA (TTS, para que Zerai hable) ---
        frame_titulo_tts = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_titulo_tts.pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            frame_titulo_tts, text="Voz de la IA (para que hable)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        ctk.CTkButton(
            frame_titulo_tts, text="🔄 Actualizar lista", width=120, height=24,
            command=self._refrescar_voces_tts
        ).pack(side="right")

        ctk.CTkLabel(
            scroll,
            text=f"Voces offline (Piper). Para agregar más, descarga el par .onnx + .onnx.json "
                 f"de la voz que quieras y ponlos en:\n{RUTA_VOCES_DIR}",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.combo_voz_tts = ctk.CTkComboBox(scroll, values=[], command=self._on_voz_tts_seleccionada)
        self.combo_voz_tts.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_estado_tts = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_tts.pack(pady=(0, 5))

        self._refrescar_voces_tts()

        ctk.CTkFrame(
            scroll,
            height=1,
            fg_color="gray25"
        ).pack(fill="x", padx=10, pady=(4, 10))

        ctk.CTkLabel(
            scroll,
            text="Tono y velocidad de la voz",
            anchor="w",
            font=ctk.CTkFont(size=12, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 6))

        # --- Velocidad ---
        fila_velocidad = ctk.CTkFrame(scroll, fg_color="transparent")
        fila_velocidad.pack(fill="x", padx=10, pady=(0, 2))
        fila_velocidad.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            fila_velocidad,
            text="Velocidad",
            anchor="w",
            font=ctk.CTkFont(size=11)
        ).grid(row=0, column=0, sticky="w")

        self.lbl_valor_velocidad = ctk.CTkLabel(
            fila_velocidad,
            text="1.0x",
            text_color="gray60",
            font=ctk.CTkFont(size=11)
        )
        self.lbl_valor_velocidad.grid(row=0, column=1, sticky="e")

        valor_velocidad_inicial = self.config.get("voz_velocidad", 1.0)
        self.slider_velocidad = ctk.CTkSlider(
            scroll,
            from_=0.5,
            to=2.0,
            number_of_steps=30,
            command=self._on_cambio_velocidad
        )
        self.slider_velocidad.set(valor_velocidad_inicial)
        self.slider_velocidad.pack(fill="x", padx=10, pady=(2, 10))
        self.lbl_valor_velocidad.configure(text=f"{valor_velocidad_inicial:.1f}x")

        # --- Tono ---
        fila_tono = ctk.CTkFrame(scroll, fg_color="transparent")
        fila_tono.pack(fill="x", padx=10, pady=(0, 2))
        fila_tono.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            fila_tono,
            text="Tono (grave ↔ agudo)",
            anchor="w",
            font=ctk.CTkFont(size=11)
        ).grid(row=0, column=0, sticky="w")

        self.lbl_valor_tono = ctk.CTkLabel(
            fila_tono,
            text="0 st",
            text_color="gray60",
            font=ctk.CTkFont(size=11)
        )
        self.lbl_valor_tono.grid(row=0, column=1, sticky="e")

        valor_tono_inicial = self.config.get("voz_tono", 0.0)
        self.slider_tono = ctk.CTkSlider(
            scroll,
            from_=-6,
            to=6,
            number_of_steps=24,
            command=self._on_cambio_tono
        )
        self.slider_tono.set(valor_tono_inicial)
        self.slider_tono.pack(fill="x", padx=10, pady=(2, 4))
        self.lbl_valor_tono.configure(text=f"{valor_tono_inicial:+.0f} st")

        ctk.CTkLabel(
            scroll,
            text="El tono necesita ffmpeg instalado en el sistema. Si no lo detecta, se ignora sin dar error (la velocidad sí funciona siempre).",
            anchor="w",
            text_color="gray50",
            font=ctk.CTkFont(size=10),
            wraplength=480,
            justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        ctk.CTkButton(
            scroll,
            text="▶ Probar voz",
            width=120,
            command=self._probar_voz
        ).pack(padx=10, pady=(0, 15))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 10))
        # --- FIN SECCIÓN TTS ---

        # --- SELECTOR DE CARPETA ---
        ctk.CTkLabel(
            scroll, text="Carpeta de trabajo (Archivos)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll, text="Ruta que usará para organizar, borrar o renombrar archivos.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11)
        ).pack(fill="x", padx=10, pady=(0, 4))

        frame_ruta = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_ruta.pack(fill="x", padx=10, pady=(0, 10))
        frame_ruta.grid_columnconfigure(0, weight=1)

        self.entry_ruta = ctk.CTkEntry(frame_ruta, placeholder_text="Ruta para organizar archivos...")
        self.entry_ruta.insert(0, self.config.get("ruta_archivos", ""))
        self.entry_ruta.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            frame_ruta, text="Examinar...", width=90, command=self._seleccionar_carpeta
        ).grid(row=0, column=1)

        self.lbl_estado = ctk.CTkLabel(scroll, text="")
        self.lbl_estado.pack(pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 10))

        # --- SECCIÓN: PERFIL DE VOZ (para el micrófono) ---
        ctk.CTkLabel(
            scroll, text="Perfil de voz (micrófono)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text="Graba una muestra de tu voz para que el asistente sepa distinguir cuando eres tú "
                 "quien habla por micrófono. Habla normal durante los 6 segundos de grabación.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.btn_configurar_voz = ctk.CTkButton(
            scroll, text="🎙 Configurar mi voz", command=self._configurar_voz
        )
        self.btn_configurar_voz.pack(padx=10, pady=(0, 4))

        self.lbl_estado_voz = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_voz.pack(pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 10))
        # --- FIN SECCIÓN DE VOZ ---

        # --- SECCIÓN: VOCABULARIO APRENDIDO (voz) ---
        frame_titulo_vocab = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_titulo_vocab.pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            frame_titulo_vocab, text="Vocabulario aprendido (voz)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        ctk.CTkButton(
            frame_titulo_vocab, text="🔄 Actualizar lista", width=120, height=24,
            command=self._refrescar_vocabulario
        ).pack(side="right")

        ctk.CTkLabel(
            scroll,
            text="Palabras raras o nombres propios que el micrófono aprendió tras tus correcciones "
                 "(o que agregues aquí a mano), para reconocerlas mejor la próxima vez.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.frame_vocabulario = ctk.CTkScrollableFrame(scroll, height=140)
        self.frame_vocabulario.pack(fill="both", expand=False, padx=10, pady=(0, 10))
        self.frame_vocabulario.grid_columnconfigure(0, weight=1)

        frame_form_vocab = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_form_vocab.pack(fill="x", padx=10, pady=(0, 10))
        frame_form_vocab.grid_columnconfigure(0, weight=1)

        self.entry_palabra_vocab = ctk.CTkEntry(frame_form_vocab, placeholder_text="Ej. Lilligant")
        self.entry_palabra_vocab.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            frame_form_vocab, text="➕ Agregar", width=90, command=self._agregar_palabra_vocab
        ).grid(row=0, column=1)

        self.lbl_estado_vocab = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_vocab.pack(pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 10))
        # --- FIN SECCIÓN VOCABULARIO ---

        ctk.CTkButton(
            scroll, text="Guardar Cambios", command=self._guardar
        ).pack(pady=(0, 20))

        ctk.CTkFrame(scroll, height=2, fg_color="gray30").pack(fill="x", padx=10, pady=(0, 15))

        # --- SECCIÓN DE MEMORIA ---
        frame_titulo_memoria = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_titulo_memoria.pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            frame_titulo_memoria, text="Lo que recuerda de ti", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        ctk.CTkButton(
            frame_titulo_memoria, text="🔄 Actualizar lista", width=120, height=24,
            command=self._refrescar_memoria
        ).pack(side="right")

        ctk.CTkLabel(
            scroll,
            text="Estos datos se guardan solos cuando los mencionas en el chat o a mano aquí.",
            anchor="w", text_color="gray60", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.frame_memoria = ctk.CTkScrollableFrame(scroll, height=180)
        self.frame_memoria.pack(fill="both", expand=False, padx=10, pady=(0, 10))
        self.frame_memoria.grid_columnconfigure(0, weight=1)

        frame_form = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_form.pack(fill="x", padx=10, pady=(0, 10))
        frame_form.grid_columnconfigure(0, weight=1)
        frame_form.grid_columnconfigure(1, weight=1)

        self.entry_clave = ctk.CTkEntry(frame_form, placeholder_text="Dato (ej. trabajo)")
        self.entry_clave.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.entry_valor = ctk.CTkEntry(frame_form, placeholder_text="Valor (ej. ingeniero)")
        self.entry_valor.grid(row=0, column=1, sticky="ew")

        ctk.CTkButton(
            scroll, text="➕ Agregar dato", command=self._agregar_dato_manual
        ).pack(pady=(0, 20))

        self._refrescar_memoria()
        self._refrescar_vocabulario()

    def _on_avatar_seleccionado(self, nombre_avatar: str):
        if nombre_avatar == "(sin avatares)":
            return
        self.config["avatar_activo"] = nombre_avatar
        guardar_configuracion(self.config)
        if self.on_avatar_cambiado:
            self.on_avatar_cambiado(nombre_avatar)

    # ========================================================================
    # PERFILES
    # ========================================================================
    def _mostrar_estado_perfil(self, texto: str, color: str = "#3CB371"):
        self.lbl_estado_perfil.configure(text=texto, text_color=color)
        self.after(2500, lambda: self.lbl_estado_perfil.configure(text=""))

    def _on_perfil_seleccionado(self, nombre_perfil: str):
        establecer_perfil_activo(nombre_perfil)
        nueva_config = cargar_configuracion(nombre_perfil)

        # Mutamos el MISMO dict en vez de reasignar self.config, para que
        # Programas y Chat (que reciben esta misma referencia) vean el
        # cambio de perfil sin tener que reiniciar la app.
        self.config.clear()
        self.config.update(nueva_config)

        self._construir_widgets()
        self._mostrar_estado_perfil(f"Perfil '{nombre_perfil}' activado")

    def _nuevo_perfil(self):
        dialogo = ctk.CTkInputDialog(text="Nombre del nuevo perfil:", title="Nuevo perfil")
        nombre = dialogo.get_input()
        if not nombre or not nombre.strip():
            return

        crear_perfil(nombre.strip())
        establecer_perfil_activo(nombre.strip())
        nueva_config = cargar_configuracion(nombre.strip())

        self.config.clear()
        self.config.update(nueva_config)

        self._construir_widgets()
        self._mostrar_estado_perfil(f"Perfil '{nombre.strip()}' creado")

    def _duplicar_perfil(self):
        perfil_actual = self.combo_perfil.get()
        dialogo = ctk.CTkInputDialog(
            text=f"Nombre para la copia de '{perfil_actual}':", title="Duplicar perfil"
        )
        nombre = dialogo.get_input()
        if not nombre or not nombre.strip():
            return

        # basado_en usa la config YA guardada (self._guardar la deja al dia
        # cada vez que el usuario guarda cambios en este perfil).
        crear_perfil(nombre.strip(), basado_en=self.config)
        establecer_perfil_activo(nombre.strip())
        nueva_config = cargar_configuracion(nombre.strip())

        self.config.clear()
        self.config.update(nueva_config)

        self._construir_widgets()
        self._mostrar_estado_perfil(f"Perfil '{nombre.strip()}' creado a partir de '{perfil_actual}'")

    def _eliminar_perfil_actual(self):
        perfil_actual = self.combo_perfil.get()
        if len(listar_perfiles()) <= 1:
            self._mostrar_estado_perfil("No puedes borrar el único perfil que queda", color="#B94A48")
            return

        eliminar_perfil(perfil_actual)
        nuevo_activo = obtener_perfil_activo()
        nueva_config = cargar_configuracion(nuevo_activo)

        self.config.clear()
        self.config.update(nueva_config)

        self._construir_widgets()
        self._mostrar_estado_perfil(f"Perfil '{perfil_actual}' eliminado, ahora activo: '{nuevo_activo}'")

    # ========================================================================
    # CONFIG GENERAL / MEMORIA (sin cambios de comportamiento)
    # ========================================================================
    def _seleccionar_carpeta(self):
        ruta = filedialog.askdirectory(title="Selecciona la carpeta para organizar")
        if ruta:
            self.entry_ruta.delete(0, "end")
            self.entry_ruta.insert(0, ruta)

    def _guardar(self):
        self.config["nombre_ia"] = self.entry_nombre.get().strip()
        self.config["nombre_usuario"] = self.entry_nombre_usuario.get().strip()

        self.config["sexo_ia"] = self.combo_sexo_ia.get()
        self.config["sexo_usuario"] = self.combo_sexo_usuario.get()

        self.config["personalidad"] = self.txt_personalidad.get("1.0", "end-1c").strip()
        self.config["tono_respuesta"] = self.entry_tono.get().strip()
        self.config["mensaje_exito"] = self.entry_msg_exito.get().strip()
        self.config["mensaje_bateria"] = self.entry_msg_bateria.get().strip()
        self.config["mensaje_recordatorio"] = self.entry_msg_rec.get().strip()
        self.config["ruta_archivos"] = self.entry_ruta.get().strip()
        self.config["voz_tts"] = self.combo_voz_tts.get()

        guardar_configuracion(self.config)

        self.lbl_estado.configure(text="¡Guardado correctamente!", text_color="#3CB371")
        self.after(2000, lambda: self.lbl_estado.configure(text=""))

    def _configurar_voz(self):
        self.btn_configurar_voz.configure(state="disabled", text="🎙 Grabando... habla ahora")
        self.lbl_estado_voz.configure(text="")
        threading.Thread(target=self._hilo_configurar_voz, daemon=True).start()

    def _hilo_configurar_voz(self):
        exito = enrolar_voz_usuario(segundos=6.0)
        self.after(0, lambda: self._finalizar_configurar_voz(exito))

    def _finalizar_configurar_voz(self, exito: bool):
        self.btn_configurar_voz.configure(state="normal", text="🎙 Configurar mi voz")
        if exito:
            self.lbl_estado_voz.configure(text="Perfil de voz guardado correctamente.", text_color="#3CB371")
        else:
            self.lbl_estado_voz.configure(
                text="No se pudo grabar. Revisa que tu micrófono esté conectado.", text_color="#B94A48"
            )
        self.after(3000, lambda: self.lbl_estado_voz.configure(text=""))

    # ========================================================================
    # VOZ DE LA IA (TTS)
    # ========================================================================
    def _mostrar_estado_tts(self, texto: str, color: str = "#3CB371"):
        self.lbl_estado_tts.configure(text=texto, text_color=color)
        self.after(2500, lambda: self.lbl_estado_tts.configure(text=""))

    def _refrescar_voces_tts(self):
        voces = listar_voces_disponibles()
        voz_guardada = self.config.get("voz_tts", "")

        if not voces:
            self.combo_voz_tts.configure(values=["(sin voces, descargando...)"])
            self.combo_voz_tts.set("(sin voces, descargando...)")
            self.combo_voz_tts.configure(state="disabled")
            threading.Thread(target=self._hilo_forzar_descarga_default, daemon=True).start()
            return

        self.combo_voz_tts.configure(state="normal", values=voces)
        if voz_guardada in voces:
            self.combo_voz_tts.set(voz_guardada)
        else:
            self.combo_voz_tts.set(voces[0])
            self.config["voz_tts"] = voces[0]
            guardar_configuracion(self.config)

    def _hilo_forzar_descarga_default(self):
        asegurar_piper_y_voz_default(
            callback_progreso=lambda msg: self.after(0, lambda: self._mostrar_estado_tts(f"🔊 {msg}"))
        )
        self.after(0, self._refrescar_voces_tts)

    def _on_voz_tts_seleccionada(self, nombre_voz: str):
        # Se guarda al instante -- es una preferencia, no queremos que el
        # usuario tenga que acordarse de tocar "Guardar Cambios" aparte.
        self.config["voz_tts"] = nombre_voz
        guardar_configuracion(self.config)
        self._mostrar_estado_tts(f"Voz '{nombre_voz}' activada")

    def _on_cambio_velocidad(self, valor):
        self.lbl_valor_velocidad.configure(text=f"{valor:.1f}x")
        self.config["voz_velocidad"] = round(valor, 2)
        self._guardar_ajuste_voz_debounced()

    def _on_cambio_tono(self, valor):
        self.lbl_valor_tono.configure(text=f"{valor:+.0f} st")
        self.config["voz_tono"] = round(valor, 1)
        self._guardar_ajuste_voz_debounced()

    def _guardar_ajuste_voz_debounced(self):
        # Igual que el resize de ChatTab: guarda 400ms después del último
        # movimiento del slider, no en cada pixel arrastrado.
        if getattr(self, "_guardado_voz_after_id", None):
            self.after_cancel(self._guardado_voz_after_id)
        self._guardado_voz_after_id = self.after(400, lambda: guardar_configuracion(self.config))

    def _probar_voz(self):
        hablar(
            "Hola, así sueno con esta velocidad y este tono.",
            self.config.get("voz_tts"),
            self.config.get("voz_velocidad", 1.0),
            self.config.get("voz_tono", 0.0),
        )

    def _agregar_dato_manual(self):
        clave = self.entry_clave.get().strip()
        valor = self.entry_valor.get().strip()
        if not clave or not valor:
            return
        agregar_nota(clave, valor)
        self.entry_clave.delete(0, "end")
        self.entry_valor.delete(0, "end")
        self._refrescar_memoria()

    def _refrescar_memoria(self):
        for widget in self.frame_memoria.winfo_children():
            widget.destroy()

        memoria = cargar_memoria()

        if not memoria:
            ctk.CTkLabel(
                self.frame_memoria, text="Todavía no hay datos guardados.",
                text_color="gray60"
            ).grid(row=0, column=0, pady=10)
            return

        for i, (clave, valor) in enumerate(sorted(memoria.items())):
            texto_valor = ", ".join(valor) if isinstance(valor, list) else str(valor)

            fila = ctk.CTkFrame(self.frame_memoria, corner_radius=8)
            fila.grid(row=i, column=0, sticky="ew", pady=3, padx=2)
            fila.grid_columnconfigure(0, weight=1)

            texto = ctk.CTkFrame(fila, fg_color="transparent")
            texto.grid(row=0, column=0, sticky="ew", padx=10, pady=6)

            ctk.CTkLabel(
                texto, text=clave, font=ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(fill="x")
            ctk.CTkLabel(
                texto, text=texto_valor, font=ctk.CTkFont(size=11), text_color="gray60",
                anchor="w", justify="left", wraplength=350
            ).pack(fill="x")

            ctk.CTkButton(
                fila, text="Eliminar", width=80, fg_color="#B94A48",
                hover_color="#933b3a",
                command=lambda clave=clave: self._eliminar_dato(clave)
            ).grid(row=0, column=1, padx=10)

    def _eliminar_dato(self, clave: str):
        eliminar_nota(clave)
        self._refrescar_memoria()

    # ========================================================================
    # VOCABULARIO APRENDIDO (voz)
    # ========================================================================
    def _mostrar_estado_vocab(self, texto: str, color: str = "#3CB371"):
        self.lbl_estado_vocab.configure(text=texto, text_color=color)
        self.after(2500, lambda: self.lbl_estado_vocab.configure(text=""))

    def _refrescar_vocabulario(self):
        for widget in self.frame_vocabulario.winfo_children():
            widget.destroy()

        vocabulario = self.config.get("vocabulario_extra", [])

        if not vocabulario:
            ctk.CTkLabel(
                self.frame_vocabulario, text="Todavía no hay palabras aprendidas.",
                text_color="gray60"
            ).grid(row=0, column=0, pady=10)
            return

        for i, palabra in enumerate(sorted(vocabulario, key=str.lower)):
            fila = ctk.CTkFrame(self.frame_vocabulario, corner_radius=8)
            fila.grid(row=i, column=0, sticky="ew", pady=3, padx=2)
            fila.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                fila, text=palabra, anchor="w"
            ).grid(row=0, column=0, sticky="ew", padx=10, pady=6)

            ctk.CTkButton(
                fila, text="Eliminar", width=80, fg_color="#B94A48",
                hover_color="#933b3a",
                command=lambda palabra=palabra: self._eliminar_palabra_vocab(palabra)
            ).grid(row=0, column=1, padx=10)

    def _agregar_palabra_vocab(self):
        palabra = self.entry_palabra_vocab.get().strip()
        if not palabra:
            return

        vocabulario = self.config.get("vocabulario_extra", [])
        if palabra.lower() in [v.lower() for v in vocabulario]:
            self._mostrar_estado_vocab(f"'{palabra}' ya estaba en la lista", color="#B94A48")
            return

        vocabulario.append(palabra)
        self.config["vocabulario_extra"] = vocabulario
        guardar_configuracion(self.config)

        self.entry_palabra_vocab.delete(0, "end")
        self._refrescar_vocabulario()
        self._mostrar_estado_vocab(f"'{palabra}' agregada")

    def _eliminar_palabra_vocab(self, palabra: str):
        vocabulario = self.config.get("vocabulario_extra", [])
        vocabulario = [v for v in vocabulario if v.lower() != palabra.lower()]
        self.config["vocabulario_extra"] = vocabulario
        guardar_configuracion(self.config)

        self._refrescar_vocabulario()
        self._mostrar_estado_vocab(f"'{palabra}' eliminada")