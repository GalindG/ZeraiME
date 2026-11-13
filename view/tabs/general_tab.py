import threading
import time
import customtkinter as ctk
from tkinter import filedialog
from model.config_manager import (
    guardar_configuracion,
    listar_perfiles,
    obtener_perfil_activo,
    establecer_perfil_activo,
    cargar_configuracion,
    crear_perfil,
    crear_perfil_heredando,
    eliminar_perfil,
)
from model.memory_manager import cargar_memoria, agregar_nota, eliminar_nota
from services.voice.voice_input import (
    enrolar_voz_usuario,
    listar_microfonos,
    reiniciar_microfono,
    dispositivo_en_uso,
)
from services.voice.voice_output import (
    hablar, listar_voces_disponibles, asegurar_piper_y_voz_default, RUTA_VOCES_DIR,
    voces_incompletas, reparar_voces_incompletas,
)
from view.avatar_widget import (
    ESCALA_AVATAR_MAX, ESCALA_AVATAR_MIN, RUTA_AVATARES_DIR,
    limitar_escala_avatar, listar_avatares,
)
from view.temas import aplicar_chat, aplicar_estado, obtener_tema

class GeneralTab(ctk.CTkFrame):
    def __init__(self, master, config: dict, on_avatar_cambiado=None, on_escucha_cambiada=None,
                 listener_getter=None):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.on_avatar_cambiado = on_avatar_cambiado
        self.on_escucha_cambiada = on_escucha_cambiada
        self.listener_getter = listener_getter
        self._vu_job = None
        self._vu_ultima_senal = time.monotonic()
        self._construir_widgets()

    def _crear_tarjeta(self, parent, titulo: str):
        tarjeta = ctk.CTkFrame(
            parent, fg_color="#1C1626", corner_radius=12,
            border_width=1, border_color="#3A2C4E",
        )
        tarjeta.pack(fill="x", padx=10, pady=(0, 12))
        ctk.CTkLabel(
            tarjeta, text=titulo, anchor="w",
            font=ctk.CTkFont(size=13, weight="bold"), text_color="#EFE8F6",
        ).pack(fill="x", padx=12, pady=(10, 2))
        return tarjeta

    def _construir_widgets(self):
        if self._vu_job is not None:
            try:
                self.after_cancel(self._vu_job)
            except Exception:
                pass
            self._vu_job = None
        for widget in self.winfo_children():
            widget.destroy()

        scroll = ctk.CTkScrollableFrame(self, fg_color="#14101B")
        scroll.pack(fill="both", expand=True, padx=0, pady=0)
        self._scroll_principal = scroll

        ctk.CTkLabel(
            scroll, text="Perfil activo", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(15, 2))

        ctk.CTkLabel(
            scroll,
            text="Cada perfil tiene su propio nombre, personalidad y tono. Cambiar aquí actualiza al asistente al instante.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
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

        from view.aero import BotonAero
        tema = obtener_tema(self.config)
        self._aero_perfil = [
            BotonAero(botones_perfil, texto="Nuevo", w=80, h=26, color=tema.acento,
                      command=self._nuevo_perfil, size=11,
                      bg_transparent=tema.superficie),
            BotonAero(botones_perfil, texto="Duplicar", w=90, h=26, color=tema.acento,
                      command=self._duplicar_perfil, size=11,
                      bg_transparent=tema.superficie),
            BotonAero(botones_perfil, texto="Eliminar", w=90, h=26, color="#B94A48",
                      command=self._eliminar_perfil_actual, size=11,
                      bg_transparent=tema.superficie),
        ]
        for b in self._aero_perfil:
            b.pack(side="left", padx=(0, 6))

        self.lbl_estado_perfil = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_perfil.pack(fill="x", padx=10, pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkLabel(
            scroll, text="Avatar", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text=f"Crea una carpeta con el nombre del avatar dentro de:\n{RUTA_AVATARES_DIR}\ncon sus imágenes (cuerpo.png, fondo_ojos.png, pupilas.png, boca_*.png).",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 6))

        avatares = listar_avatares()
        self.combo_avatar = ctk.CTkComboBox(
            scroll, values=avatares or ["(sin avatares)"], command=self._on_avatar_seleccionado
        )
        self.combo_avatar.set(self.config.get("avatar_activo") or (avatares[0] if avatares else "(sin avatares)"))
        self.combo_avatar.pack(fill="x", padx=10, pady=(0, 8))

        fila_tamano = ctk.CTkFrame(scroll, fg_color="transparent")
        fila_tamano.pack(fill="x", padx=10)
        ctk.CTkLabel(fila_tamano, text="Tamaño del avatar").pack(side="left")
        self.lbl_tamano_avatar = ctk.CTkLabel(fila_tamano, text="")
        self.lbl_tamano_avatar.pack(side="right")
        self.slider_tamano_avatar = ctk.CTkSlider(
            scroll, from_=ESCALA_AVATAR_MIN, to=ESCALA_AVATAR_MAX, number_of_steps=21,
            command=self._mostrar_tamano_avatar,
        )
        self.slider_tamano_avatar.pack(fill="x", padx=10, pady=(2, 15))
        self.slider_tamano_avatar.bind("<ButtonRelease-1>", self._guardar_tamano_avatar)
        self.slider_tamano_avatar.bind("<MouseWheel>", self._guardar_tamano_avatar)
        self.sincronizar_tamano_avatar()

        ctk.CTkLabel(
            scroll, text="Nombre de la IA", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        self.entry_nombre = ctk.CTkEntry(scroll, placeholder_text="Ej. Zerai")
        self.entry_nombre.insert(0, self.config.get("nombre_ia", ""))
        self.entry_nombre.pack(fill="x", padx=10, pady=(0, 15))
        self.entry_nombre.bind("<FocusOut>", self._guardar_identidad, add="+")
        self.entry_nombre.bind("<Return>", self._guardar_identidad, add="+")

        ctk.CTkLabel(
            scroll, text="Tu nombre", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        self.entry_nombre_usuario = ctk.CTkEntry(scroll, placeholder_text="¿Cómo te llamas?")
        self.entry_nombre_usuario.insert(0, self.config.get("nombre_usuario", ""))
        self.entry_nombre_usuario.pack(fill="x", padx=10, pady=(0, 15))
        self.entry_nombre_usuario.bind("<FocusOut>", self._guardar_identidad, add="+")
        self.entry_nombre_usuario.bind("<Return>", self._guardar_identidad, add="+")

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

        ctk.CTkLabel(
            scroll, text="Personalidad", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text="Describe solo cómo es su forma de ser. El nombre se maneja arriba.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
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
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 4))

        self.entry_tono = ctk.CTkEntry(scroll, placeholder_text="Ej. tierna")
        self.entry_tono.insert(0, self.config.get("tono_respuesta", ""))
        self.entry_tono.pack(fill="x", padx=10, pady=(0, 15))

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(15, 10))

        ctk.CTkLabel(
            scroll, text="Mensajes automáticos por defecto", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll, text="Estos mensajes aparecerán AL INSTANTE sin esperar a que la IA piense.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11)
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

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

        frame_titulo_tts = ctk.CTkFrame(scroll, fg_color="transparent")
        frame_titulo_tts.pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            frame_titulo_tts, text="Voz de la IA (para que hable)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left")

        self.btn_actualizar_voces = ctk.CTkButton(
            frame_titulo_tts, text="Actualizar voces", width=120, height=24,
            command=lambda: self._refrescar_voces_tts(descargar=True),
        )
        self.btn_actualizar_voces.pack(side="right")

        self.btn_reparar_voces = ctk.CTkButton(
            frame_titulo_tts, text="🔧 Reparar", width=90, height=24,
            fg_color="#8A5F2B", hover_color="#6E4A20",
            command=self._reparar_voces_incompletas
        )
        self.btn_reparar_voces.pack(side="right", padx=(0, 6))

        ctk.CTkLabel(
            scroll,
            text=f"Voces offline (Piper). Para agregar más, descarga el par .onnx + .onnx.json "
                 f"de la voz que quieras y ponlos en:\n{RUTA_VOCES_DIR}",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.combo_voz_tts = ctk.CTkComboBox(scroll, values=[], command=self._on_voz_tts_seleccionada)
        self.combo_voz_tts.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_voces_incompletas = ctk.CTkLabel(
            scroll, text="", anchor="w", text_color="#E0B84B",
            font=ctk.CTkFont(size=11), wraplength=480, justify="left"
        )
        self.lbl_voces_incompletas.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_estado_tts = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_tts.pack(pady=(0, 5))

        self._refrescar_voces_tts()

        ctk.CTkFrame(
            scroll,
            height=1,
            fg_color="#3A2C4E"
        ).pack(fill="x", padx=10, pady=(4, 10))

        ctk.CTkLabel(
            scroll,
            text="Tono y velocidad de la voz",
            anchor="w",
            font=ctk.CTkFont(size=12, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 6))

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
            text_color="#A79BB8",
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
            text_color="#A79BB8",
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

        fila_dinamismo = ctk.CTkFrame(scroll, fg_color="transparent")
        fila_dinamismo.pack(fill="x", padx=10, pady=(0, 2))
        fila_dinamismo.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            fila_dinamismo,
            text="Dinamismo de la voz (0 = normal, más alto = más expresiva)",
            anchor="w",
            font=ctk.CTkFont(size=11)
        ).grid(row=0, column=0, sticky="w")

        self.lbl_valor_dinamismo = ctk.CTkLabel(
            fila_dinamismo,
            text="0.00",
            text_color="#A79BB8",
            font=ctk.CTkFont(size=11)
        )
        self.lbl_valor_dinamismo.grid(row=0, column=1, sticky="e")

        valor_dinamismo_inicial = self.config.get("voz_dinamismo", 0.0)
        self.slider_dinamismo = ctk.CTkSlider(
            scroll,
            from_=0.0,
            to=1.5,
            number_of_steps=30,
            command=self._on_cambio_dinamismo
        )
        self.slider_dinamismo.set(valor_dinamismo_inicial)
        self.slider_dinamismo.pack(fill="x", padx=10, pady=(2, 4))
        self.lbl_valor_dinamismo.configure(text=f"{valor_dinamismo_inicial:.2f}")

        ctk.CTkLabel(
            scroll,
            text="El tono necesita ffmpeg instalado en el sistema (no lo detectamos, así que ahora mismo no hace nada). La velocidad y el dinamismo funcionan siempre: el dinamismo añade un vibrato leve a la voz.",
            anchor="w",
            text_color="#7E7191",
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

        tarjeta_wake = self._crear_tarjeta(scroll, "🎙 Voz y micrófono")
        ctk.CTkLabel(
            tarjeta_wake,
            text="Di el nombre de la IA + tu mensaje (ej. \"Zerai, ¿qué hora es?\"). "
                 "Si solo dices su nombre, te pedirá que dictes el comando. "
                 "La escucha se pausa sola mientras Zerai habla.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=440, justify="left"
        ).pack(fill="x", padx=12, pady=(0, 8))

        self.switch_escucha = ctk.CTkSwitch(
            tarjeta_wake, text="Escucha continua activada",
            command=self._on_toggle_escucha,
        )
        if self.config.get("escucha_continua_activa", True):
            self.switch_escucha.select()
        else:
            self.switch_escucha.deselect()
        self.switch_escucha.pack(anchor="w", padx=12, pady=(0, 8))

        fila_wake = ctk.CTkFrame(tarjeta_wake, fg_color="transparent")
        fila_wake.pack(fill="x", padx=12, pady=(0, 4))
        fila_wake.grid_columnconfigure(0, weight=1)

        nombre_wake = (self.config.get("palabra_activacion") or "").strip()
        if not nombre_wake:
            nombre_wake = (self.config.get("nombre_ia") or "Zerai").strip() or "Zerai"
        ctk.CTkLabel(
            fila_wake, text=f"Palabra de activación: {nombre_wake}",
            font=ctk.CTkFont(size=11), text_color="#CFC2DA",
        ).grid(row=0, column=0, sticky="w")

        self.combo_sensibilidad = ctk.CTkComboBox(
            fila_wake, values=["Baja", "Media", "Alta"], width=110,
            command=self._on_sensibilidad,
        )
        sens_actual = str(self.config.get("sensibilidad_wake", "media")).capitalize()
        if sens_actual not in ("Baja", "Media", "Alta"):
            sens_actual = "Media"
        self.combo_sensibilidad.set(sens_actual)
        self.combo_sensibilidad.grid(row=0, column=1, sticky="e")

        fila_wake2 = ctk.CTkFrame(tarjeta_wake, fg_color="transparent")
        fila_wake2.pack(fill="x", padx=12, pady=(0, 4))
        fila_wake2.grid_columnconfigure(0, weight=1)

        self.entry_wake = ctk.CTkEntry(
            fila_wake2, placeholder_text="Palabra propia (vacío = nombre de la IA)…")
        self.entry_wake.insert(0, (self.config.get("palabra_activacion") or "").strip())
        self.entry_wake.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.entry_wake.bind("<Return>", lambda _e: self._guardar_palabra_wake())
        self.entry_wake.bind("<FocusOut>", lambda _e: self._guardar_palabra_wake())
        ctk.CTkButton(
            fila_wake2, text="💾", width=36, command=self._guardar_palabra_wake
        ).grid(row=0, column=1)

        self.lbl_wake_efectiva = ctk.CTkLabel(
            tarjeta_wake, text="", font=ctk.CTkFont(size=11), text_color="#CFC2DA",
            anchor="w", justify="left",
        )
        self.lbl_wake_efectiva.pack(fill="x", padx=12, pady=(0, 4))
        self._actualizar_wake_efectiva()

        fila_pruebas = ctk.CTkFrame(tarjeta_wake, fg_color="transparent")
        fila_pruebas.pack(fill="x", padx=12, pady=(0, 4))
        self.btn_prueba_mic = ctk.CTkButton(
            fila_pruebas, text="🎚 Probar micrófono (4s)",
            command=self._probar_microfono,
        )
        self.btn_prueba_mic.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            fila_pruebas, text="✨ Probar activación (10s)",
            command=self._probar_activacion,
        ).pack(side="left")

        self.lbl_prueba_mic = ctk.CTkLabel(
            tarjeta_wake, text="", font=ctk.CTkFont(size=11), text_color="#CFC2DA",
            anchor="w", justify="left", wraplength=440,
        )
        self.lbl_prueba_mic.pack(fill="x", padx=12, pady=(0, 4))

        self.lbl_estado_wake = ctk.CTkLabel(tarjeta_wake, text="")
        self.lbl_estado_wake.pack(padx=12, pady=(0, 6))

        ctk.CTkFrame(tarjeta_wake, height=1, fg_color="#3A2C4E").pack(
            fill="x", padx=12, pady=(2, 8))

        ctk.CTkLabel(
            tarjeta_wake, text="Micrófono de entrada", anchor="w",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#EFE8F6",
        ).pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(
            tarjeta_wake,
            text="Se usa para la escucha continua, el botón 🎙 y tu perfil de voz. "
                 "El cambio se aplica al instante.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=440, justify="left"
        ).pack(fill="x", padx=12, pady=(0, 6))

        fila_mic = ctk.CTkFrame(tarjeta_wake, fg_color="transparent")
        fila_mic.pack(fill="x", padx=12, pady=(0, 4))
        fila_mic.grid_columnconfigure(0, weight=1)

        self._mapa_mics = {}
        self.combo_microfono = ctk.CTkComboBox(
            fila_mic, values=["Buscando micrófonos..."],
            command=self._on_microfono_seleccionado,
        )
        self.combo_microfono.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(
            fila_mic, text="🔄", width=36, command=self._refrescar_microfonos
        ).grid(row=0, column=1)

        self.lbl_mic_estado = ctk.CTkLabel(
            tarjeta_wake, text="", font=ctk.CTkFont(size=11), text_color="#CFC2DA",
            anchor="w", justify="left", wraplength=440,
        )
        self.lbl_mic_estado.pack(fill="x", padx=12, pady=(0, 4))

        fila_vu = ctk.CTkFrame(tarjeta_wake, fg_color="transparent")
        fila_vu.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(
            fila_vu, text="Nivel:", font=ctk.CTkFont(size=11), text_color="#A79BB8",
        ).pack(side="left")
        self.barra_vu = ctk.CTkProgressBar(fila_vu, width=220)
        self.barra_vu.pack(side="left", padx=(8, 0))
        self.barra_vu.set(0)

        self.lbl_vu_aviso = ctk.CTkLabel(
            tarjeta_wake, text="", font=ctk.CTkFont(size=11), text_color="#E0B84B",
            anchor="w", justify="left", wraplength=440,
        )
        self.lbl_vu_aviso.pack(fill="x", padx=12, pady=(0, 10))

        self._refrescar_microfonos()
        self._vu_ultima_senal = time.monotonic()
        self._actualizar_vu()

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            scroll, text="Carpeta de trabajo (Archivos)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll, text="Ruta que usará para organizar, borrar o renombrar archivos.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11)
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

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            scroll, text="Perfil de voz (micrófono)", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 2))

        ctk.CTkLabel(
            scroll,
            text="Graba una muestra de tu voz para que el asistente sepa distinguir cuando eres tú "
                 "quien habla por micrófono. Habla normal durante los 6 segundos de grabación.",
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
            wraplength=480, justify="left"
        ).pack(fill="x", padx=10, pady=(0, 8))

        self.btn_configurar_voz = ctk.CTkButton(
            scroll, text="🎙 Configurar mi voz", command=self._configurar_voz
        )
        self.btn_configurar_voz.pack(padx=10, pady=(0, 4))

        self.lbl_estado_voz = ctk.CTkLabel(scroll, text="")
        self.lbl_estado_voz.pack(pady=(0, 5))

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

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
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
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

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkButton(
            scroll, text="Guardar Cambios", command=self._guardar
        ).pack(pady=(0, 20))

        ctk.CTkFrame(scroll, height=2, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 15))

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
            anchor="w", text_color="#A79BB8", font=ctk.CTkFont(size=11),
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
        tema = obtener_tema(self.config)
        aplicar_chat(self, tema)
        self.aplicar_fondo(tema)

    def aplicar_fondo(self, tema):
        try:
            self._scroll_principal.configure(fg_color=tema.fondo)
        except Exception:
            pass
        botones = getattr(self, "_aero_perfil", [])
        for i, b in enumerate(botones):
            b.set_color("#B94A48" if i == len(botones) - 1 else tema.acento)

    def _guardar_identidad(self, _event=None):
        try:
            nombre_ia = self.entry_nombre.get().strip()
            nombre_usuario = self.entry_nombre_usuario.get().strip()
        except Exception:
            return
        cambio = (
            self.config.get("nombre_ia") != nombre_ia
            or self.config.get("nombre_usuario") != nombre_usuario
        )
        if not cambio:
            return
        self.config["nombre_ia"] = nombre_ia
        self.config["nombre_usuario"] = nombre_usuario
        guardar_configuracion(self.config)
        self._mostrar_estado_perfil("Identidad guardada")

    def _on_avatar_seleccionado(self, nombre_avatar: str):
        if nombre_avatar == "(sin avatares)":
            return
        self.config["avatar_activo"] = nombre_avatar
        guardar_configuracion(self.config)
        if self.on_avatar_cambiado:
            self.on_avatar_cambiado(nombre_avatar)

    def _mostrar_tamano_avatar(self, escala):
        self.lbl_tamano_avatar.configure(text=f"{escala:.0%}")

    def sincronizar_tamano_avatar(self):
        escala = limitar_escala_avatar(self.config.get("avatar_escala"))
        self.slider_tamano_avatar.set(escala)
        self._mostrar_tamano_avatar(escala)

    def _guardar_tamano_avatar(self, _evento):
        escala = round(self.slider_tamano_avatar.get(), 2)
        if escala == limitar_escala_avatar(self.config.get("avatar_escala")):
            return
        self.config["avatar_escala"] = escala
        guardar_configuracion(self.config)
        if self.on_avatar_cambiado:
            self.on_avatar_cambiado(self.config.get("avatar_activo"))

    def _mostrar_estado_perfil(self, texto: str, rol: str = "exito"):
        aplicar_estado(self.lbl_estado_perfil, obtener_tema(self.config), texto, rol)
        self.after(2500, lambda: self.lbl_estado_perfil.configure(text=""))

    def _on_perfil_seleccionado(self, nombre_perfil: str):
        establecer_perfil_activo(nombre_perfil)
        self._cargar_perfil_en_vista(nombre_perfil)
        self._mostrar_estado_perfil(f"Perfil '{nombre_perfil}' activado")

    def _cargar_perfil_en_vista(self, nombre_perfil):
        nueva_config = cargar_configuracion(nombre_perfil)

        self.config.clear()
        self.config.update(nueva_config)

        try:
            from services.ai_agent import invalidar_cache_llm
            invalidar_cache_llm()
        except Exception:
            pass

        self._construir_widgets()
        if self.on_avatar_cambiado:
            self.on_avatar_cambiado(self.config.get("avatar_activo"))

    def _nuevo_perfil(self):
        dialogo = ctk.CTkInputDialog(text="Nombre del nuevo perfil:", title="Nuevo perfil")
        nombre = dialogo.get_input()
        if not nombre or not nombre.strip():
            return

        crear_perfil_heredando(nombre.strip(), self.config)
        establecer_perfil_activo(nombre.strip())
        self._cargar_perfil_en_vista(nombre.strip())
        self._mostrar_estado_perfil(
            f"Perfil '{nombre.strip()}' creado (heredó tu nombre, voz y micro)")

    def _duplicar_perfil(self):
        perfil_actual = self.combo_perfil.get()
        dialogo = ctk.CTkInputDialog(
            text=f"Nombre para la copia de '{perfil_actual}':", title="Duplicar perfil"
        )
        nombre = dialogo.get_input()
        if not nombre or not nombre.strip():
            return

        crear_perfil(nombre.strip(), basado_en=self.config)
        establecer_perfil_activo(nombre.strip())
        self._cargar_perfil_en_vista(nombre.strip())
        self._mostrar_estado_perfil(f"Perfil '{nombre.strip()}' creado a partir de '{perfil_actual}'")

    def _eliminar_perfil_actual(self):
        perfil_actual = self.combo_perfil.get()
        if len(listar_perfiles()) <= 1:
            self._mostrar_estado_perfil("No puedes borrar el único perfil que queda", "error")
            return

        eliminar_perfil(perfil_actual)
        nuevo_activo = obtener_perfil_activo()
        self._cargar_perfil_en_vista(nuevo_activo)
        self._mostrar_estado_perfil(f"Perfil '{perfil_actual}' eliminado, ahora activo: '{nuevo_activo}'")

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

        try:
            from services.ai_agent import invalidar_cache_llm
            invalidar_cache_llm()
        except Exception:
            pass

        aplicar_estado(self.lbl_estado, obtener_tema(self.config), "¡Guardado y aplicado!", "exito")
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
        texto = ("Perfil de voz guardado correctamente." if exito
                 else "No se pudo grabar. Revisa que tu micrófono esté conectado.")
        aplicar_estado(self.lbl_estado_voz, obtener_tema(self.config), texto, "exito" if exito else "error")
        self.after(3000, lambda: self.lbl_estado_voz.configure(text=""))

    def _mostrar_estado_tts(self, texto: str, rol: str = "exito"):
        aplicar_estado(self.lbl_estado_tts, obtener_tema(self.config), texto, rol)
        self.after(2500, lambda: self.lbl_estado_tts.configure(text=""))

    def _refrescar_voces_tts(self, descargar=False):
        voces = listar_voces_disponibles()
        voz_guardada = self.config.get("voz_tts", "")

        self._avisar_voces_incompletas()

        if not voces:
            mensaje = "Descargando voz…" if descargar else "Sin voces instaladas"
            self.combo_voz_tts.configure(values=[mensaje])
            self.combo_voz_tts.set(mensaje)
            self.combo_voz_tts.configure(state="disabled")
            if descargar:
                self.btn_actualizar_voces.configure(state="disabled")
                threading.Thread(target=self._hilo_forzar_descarga_default, daemon=True).start()
            return

        self.combo_voz_tts.configure(state="normal", values=voces)
        if voz_guardada in voces:
            self.combo_voz_tts.set(voz_guardada)
        else:
            self.combo_voz_tts.set(voces[0])
            self.config["voz_tts"] = voces[0]
            guardar_configuracion(self.config)

    def _avisar_voces_incompletas(self):
        try:
            incompletas = voces_incompletas()
        except Exception:
            incompletas = []
        try:
            if incompletas:
                nombres = ", ".join(incompletas[:6])
                self.lbl_voces_incompletas.configure(
                    text=(f"⚠️ Estas voces están incompletas y no se pueden usar "
                          f"(les falta el .onnx.json): {nombres}\n"
                          f"Pulsa «🔧 Reparar» para descargar el archivo que falta."))
            else:
                self.lbl_voces_incompletas.configure(text="")
        except Exception:
            pass
        try:
            self.btn_reparar_voces.configure(
                state="normal" if incompletas else "disabled")
        except Exception:
            pass

    def _reparar_voces_incompletas(self):
        if not voces_incompletas():
            return
        self.btn_reparar_voces.configure(state="disabled", text="Reparando...")
        self.lbl_voces_incompletas.configure(
            text="Descargando los archivos .json que faltan...", text_color="#E0B84B")
        threading.Thread(target=self._hilo_reparar_voces, daemon=True).start()

    def _hilo_reparar_voces(self):
        resultados = {}
        try:
            resultados = reparar_voces_incompletas(
                callback_progreso=lambda msg: self.after(
                    0, lambda: self._mostrar_estado_tts(f"🔊 {msg}"))
            )
        except Exception as e:
            self.after(0, lambda mensaje=str(e): self._mostrar_estado_tts(f"No se pudo reparar: {mensaje}", "error"))

        def _finalizar():
            self.btn_reparar_voces.configure(text="🔧 Reparar")
            self._refrescar_voces_tts()
            if resultados and all(resultados.values()):
                self._mostrar_estado_tts("Voces reparadas correctamente.")
            elif resultados:
                fallidas = [n for n, ok in resultados.items() if not ok]
                self._mostrar_estado_tts(
                    f"No se pudieron reparar: {', '.join(fallidas)}", "error")

        self.after(0, _finalizar)

    def _hilo_forzar_descarga_default(self):
        ok = asegurar_piper_y_voz_default(
            callback_progreso=lambda msg: self.after(0, lambda: self._mostrar_estado_tts(f"🔊 {msg}"))
        )

        def finalizar():
            self.btn_actualizar_voces.configure(state="normal")
            self._refrescar_voces_tts()
            if not ok:
                self._mostrar_estado_tts("No se pudo descargar la voz.", "error")

        self.after(0, finalizar)

    def _on_voz_tts_seleccionada(self, nombre_voz: str):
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

    def _on_cambio_dinamismo(self, valor):
        self.lbl_valor_dinamismo.configure(text=f"{valor:.2f}")
        self.config["voz_dinamismo"] = round(valor, 2)
        self._guardar_ajuste_voz_debounced()

    def _guardar_ajuste_voz_debounced(self):
        if getattr(self, "_guardado_voz_after_id", None):
            self.after_cancel(self._guardado_voz_after_id)
        self._guardado_voz_after_id = self.after(400, lambda: guardar_configuracion(self.config))

    def _probar_voz(self):
        hablar(
            "Hola, así sueno con esta velocidad, este tono y este dinamismo.",
            self.config.get("voz_tts"),
            self.config.get("voz_velocidad", 1.0),
            self.config.get("voz_tono", 0.0),
            self.config.get("voz_dinamismo", 0.0),
        )

    def _mostrar_estado_wake(self, texto: str, rol: str = "exito"):
        aplicar_estado(self.lbl_estado_wake, obtener_tema(self.config), texto, rol)
        self.after(2500, lambda: self.lbl_estado_wake.configure(text=""))

    def _on_toggle_escucha(self):
        activo = bool(self.switch_escucha.get())
        self.config["escucha_continua_activa"] = activo
        guardar_configuracion(self.config)
        if self.on_escucha_cambiada:
            try:
                self.on_escucha_cambiada(activo)
            except Exception:
                pass
        self._mostrar_estado_wake(
            "Escucha continua activada 🎙" if activo else "Escucha continua pausada")

    def _on_sensibilidad(self, valor: str):
        self.config["sensibilidad_wake"] = valor.lower()
        guardar_configuracion(self.config)
        self._mostrar_estado_wake(f"Sensibilidad: {valor}")

    def _obtener_listener(self):
        try:
            if self.listener_getter is not None:
                return self.listener_getter()
        except Exception:
            pass
        return None

    def _palabra_efectiva(self) -> str:
        efectiva = (self.config.get("palabra_activacion") or "").strip()
        if not efectiva:
            efectiva = (self.config.get("nombre_ia") or "Zerai").strip() or "Zerai"
        return efectiva

    def _actualizar_wake_efectiva(self):
        efectiva = self._palabra_efectiva()
        personalizada = bool((self.config.get("palabra_activacion") or "").strip())
        texto = f"Escuchando: {efectiva}" + ("" if personalizada else " (nombre de la IA)")
        try:
            self.lbl_wake_efectiva.configure(text=texto)
        except Exception:
            pass

    def _guardar_palabra_wake(self):
        try:
            valor = self.entry_wake.get().strip()
        except Exception:
            return
        self.config["palabra_activacion"] = valor
        guardar_configuracion(self.config)
        self._actualizar_wake_efectiva()
        self._mostrar_estado_wake(
            f"Palabra de activación: {valor or '(nombre de la IA)'}")

    def _actualizar_vu(self):
        self._vu_job = None
        try:
            nivel = 0.0
            listener = self._obtener_listener()
            if listener is not None:
                try:
                    nivel = float(listener.nivel_actual() or 0.0)
                except Exception:
                    nivel = 0.0
            if hasattr(self, "barra_vu"):
                try:
                    self.barra_vu.set(max(0.0, min(1.0, nivel * 6.0)))
                except Exception:
                    pass
            ahora = time.monotonic()
            if nivel >= 0.004:
                self._vu_ultima_senal = ahora
            if hasattr(self, "lbl_vu_aviso"):
                escucha = bool(self.config.get("escucha_continua_activa", True))
                sin_senal = (ahora - self._vu_ultima_senal) > 5.0
                if escucha and sin_senal:
                    self.lbl_vu_aviso.configure(
                        text="⚠️ No está llegando audio de este micrófono. "
                             "Revisa el micro seleccionado, su ganancia y el volumen de Windows.")
                else:
                    self.lbl_vu_aviso.configure(text="")
        except Exception:
            pass
        try:
            self._vu_job = self.after(200, self._actualizar_vu)
        except Exception:
            self._vu_job = None

    def _probar_microfono(self):
        try:
            self.btn_prueba_mic.configure(state="disabled")
            self.lbl_prueba_mic.configure(
                text="🎙 Habla ahora… grabando 4 segundos.", text_color="#CFC2DA")
        except Exception:
            pass
        threading.Thread(target=self._hilo_probar_microfono, daemon=True).start()

    def _hilo_probar_microfono(self):
        from services.voice.voice_input import grabar_muestra, transcribir_segmento
        import numpy as np
        audio = grabar_muestra(4.0)
        if audio is None or getattr(audio, "size", 0) == 0:
            self.after(0, self._fin_prueba_mic,
                       "⚠️ No se pudo grabar. Revisa que el micrófono esté conectado.", "#E06666")
            return
        pico = float(np.abs(audio).max())
        rms = float(np.sqrt(np.mean(np.square(audio))))
        self.after(0, lambda: self.lbl_prueba_mic.configure(
            text=f"Nivel OK (RMS {rms:.4f})… transcribiendo…", text_color="#CFC2DA"))
        try:
            texto = (transcribir_segmento(audio).get("texto") or "").strip()
        except Exception:
            texto = ""
        if rms < 0.006:
            veredicto = (f"🔇 Nivel muy bajo (RMS {rms:.4f}, pico {pico:.3f}). "
                         "Sube la ganancia del micro o acércate.")
            color = "#E0B84B"
        else:
            veredicto = f"✅ Nivel OK (RMS {rms:.4f}, pico {pico:.3f})."
            color = "#3CB371"
        if texto:
            veredicto += f"\nEscuché: «{texto}»"
        else:
            veredicto += "\nNo se transcribió nada (¿silencio?)."
        self.after(0, self._fin_prueba_mic, veredicto, color)

    def _fin_prueba_mic(self, texto: str, color: str):
        try:
            self.btn_prueba_mic.configure(state="normal")
            self.lbl_prueba_mic.configure(text=texto, text_color=color)
        except Exception:
            pass

    def _probar_activacion(self):
        from services.voice.wake_word import WakeWordListener
        principal = self._obtener_listener()
        if principal is None or not principal.esta_listo():
            self._mostrar_estado_wake(
                "La escucha continua aún no está lista, espera unos segundos",
                rol="aviso")
            return
        try:
            principal.set_activo(False)
        except Exception:
            pass

        efectiva = self._palabra_efectiva()
        ventana = ctk.CTkToplevel(self)
        ventana.title("Probar activación por voz")
        ventana.geometry("460x360")
        ventana.minsize(420, 330)
        ventana.transient(self.winfo_toplevel())

        estado = {"restante": 10, "veredicto": None, "cerrada": False,
                  "timer": None, "cierre": None, "listener": None}

        ctk.CTkLabel(
            ventana, text=f"Di en voz alta: «{efectiva}»",
            font=ctk.CTkFont(size=15, weight="bold"), text_color="#EFE8F6",
            wraplength=420, justify="center",
        ).pack(padx=20, pady=(18, 2))
        ctk.CTkLabel(
            ventana, text="Puedes decirla sola o con un comando detrás.",
            font=ctk.CTkFont(size=11), text_color="#A79BB8",
        ).pack(padx=20, pady=(0, 8))

        lbl_cuenta = ctk.CTkLabel(
            ventana, text="10…", font=ctk.CTkFont(size=26, weight="bold"),
            text_color="#F4A9CF",
        )
        lbl_cuenta.pack(pady=(0, 4))
        barra = ctk.CTkProgressBar(ventana, width=380)
        barra.pack(pady=(0, 10))
        barra.set(1.0)

        lbl_oido = ctk.CTkLabel(
            ventana, text="Escuchando…", font=ctk.CTkFont(size=12),
            text_color="#CFC2DA", wraplength=420, justify="center",
        )
        lbl_oido.pack(fill="x", padx=20, pady=(0, 6))
        lbl_veredicto = ctk.CTkLabel(
            ventana, text="", font=ctk.CTkFont(size=13, weight="bold"),
            wraplength=420, justify="center",
        )
        lbl_veredicto.pack(fill="x", padx=20, pady=(0, 8))

        def veredicto_ok(texto: str):
            if estado["cerrada"]:
                return
            if estado["veredicto"] is None:
                estado["veredicto"] = True
            if texto:
                lbl_veredicto.configure(
                    text=f"✅ ¡Detectada! Comando: «{texto}»", text_color="#3CB371")
            elif estado["veredicto"] is True and not lbl_veredicto.cget("text"):
                lbl_veredicto.configure(text="✅ ¡Detectada!", text_color="#3CB371")
            programar_cierre()

        def mostrar_oido(texto: str, ratio: float, detectado: bool):
            if estado["cerrada"]:
                return
            pct = int(round((ratio or 0.0) * 100))
            marca = "✓" if detectado else "·"
            lbl_oido.configure(text=f"{marca} Oí: «{texto}» — coincidencia {pct}%")

        def mostrar_estado(ns: str, _det: str = ""):
            if estado["cerrada"]:
                return
            if ns == "capturando":
                lbl_oido.configure(text="¡Te detecté! Di tu comando…")
                veredicto_ok("")

        def on_comando_hilo(texto: str):
            ventana.after(0, veredicto_ok, texto or "")

        def on_oido_hilo(texto: str, ratio: float, detectado: bool):
            ventana.after(0, mostrar_oido, texto, ratio, detectado)

        def on_estado_hilo(ns: str, det: str = ""):
            ventana.after(0, mostrar_estado, ns, det)

        def tick():
            estado["timer"] = None
            if estado["cerrada"]:
                return
            estado["restante"] -= 1
            restante = max(0, estado["restante"])
            try:
                lbl_cuenta.configure(text=f"{restante}…" if restante else "¡Tiempo!")
                barra.set(restante / 10.0)
            except Exception:
                pass
            if restante <= 0:
                if estado["veredicto"] is None:
                    estado["veredicto"] = False
                    try:
                        lbl_veredicto.configure(
                            text="✗ No se detectó. Revisa el micro seleccionado, "
                                 "la ganancia y que digas la palabra tal cual.",
                            text_color="#E06666")
                    except Exception:
                        pass
                programar_cierre()
            else:
                try:
                    estado["timer"] = ventana.after(1000, tick)
                except Exception:
                    pass

        def programar_cierre():
            if estado["cierre"] is None and not estado["cerrada"]:
                try:
                    estado["cierre"] = ventana.after(3000, cerrar)
                except Exception:
                    pass

        def cerrar():
            if estado["cerrada"]:
                return
            estado["cerrada"] = True
            for clave in ("timer", "cierre"):
                job = estado.get(clave)
                if job is not None:
                    try:
                        ventana.after_cancel(job)
                    except Exception:
                        pass
                    estado[clave] = None
            temp = estado.get("listener")
            if temp is not None:
                try:
                    temp.detener()
                except Exception:
                    pass
            try:
                cfg = cargar_configuracion()
                principal.set_activo(bool(cfg.get("escucha_continua_activa", True)))
            except Exception:
                pass
            try:
                ventana.destroy()
            except Exception:
                pass

        ctk.CTkButton(ventana, text="Cerrar", width=120, command=cerrar).pack(pady=(0, 16))
        ventana.protocol("WM_DELETE_WINDOW", cerrar)

        temp = WakeWordListener(
            on_comando=on_comando_hilo,
            on_estado=on_estado_hilo,
            on_transcripcion=on_oido_hilo,
        )
        estado["listener"] = temp
        temp.iniciar(forzar_activo=True)
        try:
            estado["timer"] = ventana.after(1000, tick)
        except Exception:
            pass

    def _refrescar_microfonos(self):
        try:
            mics = listar_microfonos()
        except Exception:
            mics = []
        self._mapa_mics = {"🎧 Predeterminado del sistema": None}
        valores = ["🎧 Predeterminado del sistema"]
        for m in mics:
            nombre = m.get("nombre", "")
            if not nombre or nombre in self._mapa_mics:
                continue
            self._mapa_mics[nombre] = m.get("indice")
            valores.append(nombre)

        if not mics:
            self.combo_microfono.configure(values=["(sin micrófonos detectados)"], state="disabled")
            self.combo_microfono.set("(sin micrófonos detectados)")
            self.lbl_mic_estado.configure(text="No se detectó ningún micrófono.")
            return

        self.combo_microfono.configure(values=valores, state="normal")
        guardado = (self.config.get("microfono_nombre") or "").strip()
        if guardado and guardado in self._mapa_mics:
            self.combo_microfono.set(guardado)
        else:
            self.combo_microfono.set(valores[0])
        self._mostrar_mic_en_uso()

    def _mostrar_mic_en_uso(self):
        try:
            en_uso = dispositivo_en_uso()
            nombre = en_uso.get("nombre") or "Predeterminado del sistema"
            self.lbl_mic_estado.configure(text=f"En uso: {nombre}")
        except Exception:
            pass

    def _on_microfono_seleccionado(self, visible: str):
        indice = self._mapa_mics.get(visible, None)
        self.config["microfono_dispositivo"] = indice
        self.config["microfono_nombre"] = "" if indice is None else visible
        guardar_configuracion(self.config)
        self.lbl_mic_estado.configure(text="Cambiando de micrófono…")
        threading.Thread(target=self._hilo_cambiar_microfono, daemon=True).start()

    def _hilo_cambiar_microfono(self):
        try:
            en_uso = reiniciar_microfono()
            nombre = en_uso.get("nombre") or "Predeterminado del sistema"
            self.after(0, lambda: self.lbl_mic_estado.configure(text=f"En uso: {nombre}"))
        except Exception as e:
            self.after(0, lambda: self.lbl_mic_estado.configure(
                text=f"No se pudo cambiar: {e}"))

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
        tema = obtener_tema(self.config)

        if not memoria:
            ctk.CTkLabel(
                self.frame_memoria, text="Todavía no hay datos guardados.",
                text_color="#A79BB8"
            ).grid(row=0, column=0, pady=10)
            aplicar_chat(self.frame_memoria, tema)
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
                texto, text=texto_valor, font=ctk.CTkFont(size=11), text_color="#A79BB8",
                anchor="w", justify="left", wraplength=350
            ).pack(fill="x")

            ctk.CTkButton(
                fila, text="Eliminar", width=80, fg_color="#B94A48",
                hover_color="#933b3a",
                command=lambda clave=clave: self._eliminar_dato(clave)
            ).grid(row=0, column=1, padx=10)
        aplicar_chat(self.frame_memoria, tema)

    def _eliminar_dato(self, clave: str):
        eliminar_nota(clave)
        self._refrescar_memoria()

    def _mostrar_estado_vocab(self, texto: str, rol: str = "exito"):
        aplicar_estado(self.lbl_estado_vocab, obtener_tema(self.config), texto, rol)
        self.after(2500, lambda: self.lbl_estado_vocab.configure(text=""))

    def _refrescar_vocabulario(self):
        for widget in self.frame_vocabulario.winfo_children():
            widget.destroy()

        vocabulario = self.config.get("vocabulario_extra", [])
        tema = obtener_tema(self.config)

        if not vocabulario:
            ctk.CTkLabel(
                self.frame_vocabulario, text="Todavía no hay palabras aprendidas.",
                text_color="#A79BB8"
            ).grid(row=0, column=0, pady=10)
            aplicar_chat(self.frame_vocabulario, tema)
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
        aplicar_chat(self.frame_vocabulario, tema)

    def _agregar_palabra_vocab(self):
        palabra = self.entry_palabra_vocab.get().strip()
        if not palabra:
            return

        vocabulario = self.config.get("vocabulario_extra", [])
        if palabra.lower() in [v.lower() for v in vocabulario]:
            self._mostrar_estado_vocab(f"'{palabra}' ya estaba en la lista", "error")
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
