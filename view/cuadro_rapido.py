"""Cuadro de escritorio, conectado a la misma ejecución que el chat."""
from pathlib import Path
import os
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from model.config_manager import guardar_configuracion
from view.atajo_global import AtajoGlobal
from view.markdown_view import mostrar_markdown
from view.temas import TEMAS, obtener_tema


class CuadroRapido:
    def __init__(self, root, chat, x, y):
        self.root = root
        self.chat = chat
        self.config = root.config
        self.adjuntos = []
        self.respuesta = ""
        self.traza = []
        self.atajo = None
        self.pantalla = None
        self.orden = None
        self.oculto = True
        self.ventana = ctk.CTkToplevel(root)
        self.ventana.withdraw()
        self.ventana.title("ZeraiME · Cuadro rápido")
        self.ventana.geometry(f"540x300+{max(0, x - 200)}+{max(0, y - 65)}")
        self.ventana.minsize(440, 270)
        self.ventana.attributes("-topmost", True)
        self.ventana.protocol("WM_DELETE_WINDOW", self.ocultar)
        self.ventana.bind("<Escape>", lambda _: self.ocultar())

        self.cuerpo = ctk.CTkFrame(self.ventana, border_width=1)
        self.cuerpo.pack(fill="both", expand=True, padx=8, pady=8)
        self.encabezado = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.encabezado.pack(fill="x", padx=12, pady=(9, 3))
        self.titulo = ctk.CTkLabel(self.encabezado,
            text=self.config.get("nombre_ia") or "ZeraiME",
            font=ctk.CTkFont(size=17, weight="bold"))
        self.titulo.pack(side="left")
        self.estado_label = ctk.CTkLabel(self.encabezado, text="Listo")
        self.estado_label.pack(side="left", padx=10)
        self._botones = []
        self._boton(self.encabezado, "Ajustes", self.ajustes, side="right")
        self._boton(self.encabezado, "Plegar", self.ocultar, side="right")

        modos = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        modos.pack(fill="x", padx=12, pady=3)
        self.modo = ctk.CTkComboBox(modos, values=["Chat", "Código"], state="readonly",
                                     command=self._actualizar_modo, width=90)
        self.modo.set("Chat")
        self.modo.pack(side="left")
        self.api = ctk.BooleanVar(value=bool(self.config.get("modo_api_chat")))
        self.api_switch = ctk.CTkSwitch(modos, text="API", variable=self.api,
                                        command=self._cambiar_api, width=64)
        self.api_switch.pack(side="left", padx=10)
        self.submodo = ctk.CTkSegmentedButton(modos, values=["Simple", "Constructor"],
                                             command=self._actualizar_modo)
        self.submodo.set("Simple")
        self._boton(modos, "Acciones", self.menu_acciones, side="right")

        self.proyecto = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.ruta = ctk.CTkLabel(self.proyecto, text="", anchor="w")
        self.ruta.pack(side="left", fill="x", expand=True)
        self._boton(self.proyecto, "Proyecto…", self.elegir_proyecto, side="right")
        self._boton(self.proyecto, "Sesiones", self.menu_sesiones, side="right")
        self._boton(self.proyecto, "Reanudar", self.reanudar, side="right")

        self.entrada = ctk.CTkTextbox(self.cuerpo, height=65, wrap="word")
        self.entrada.pack(fill="x", padx=12, pady=(6, 3))
        self.entrada.bind("<Return>", self._enter)
        self.chips = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.chips.pack(fill="x", padx=12)
        pie = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        pie.pack(fill="x", padx=12, pady=(3, 9))
        self._boton(pie, "Adjuntar…", self.adjuntar)
        self._boton(pie, "Enviar", self.enviar, side="right")
        self.detener = self._boton(pie, "Detener", chat._detener_generacion, side="right")
        self.detener.configure(state="disabled")
        self.resultado = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        fila = ctk.CTkFrame(self.resultado, fg_color="transparent")
        fila.pack(fill="x", padx=12)
        self._boton(fila, "Copiar Markdown", lambda: self.copiar(self.respuesta))
        self._boton(fila, "Ampliar", self.ampliar)
        self._boton(fila, "Actividad", self.mostrar_actividad)
        self._boton(fila, "Plegar respuesta", self.resultado.pack_forget, side="right")
        self.lectura = ctk.CTkScrollableFrame(self.resultado, fg_color="transparent")
        self.lectura.pack(fill="both", expand=True, padx=6, pady=5)
        self.parcial = None
        self.aplicar_tema()
        self.registrar_atajo(self.config.get("atajo_cuadro") or "Ctrl+Alt+Espacio")
        try:
            import windnd
            windnd.hook_dropfiles(self.ventana, func=self._archivos_soltaban)
        except (ImportError, OSError, tk.TclError):
            pass

    def _boton(self, padre, texto, comando, side="left"):
        boton = ctk.CTkButton(padre, text=texto, width=65, height=26, command=comando)
        boton.pack(side=side, padx=3)
        self._botones.append(boton)
        return boton

    def aplicar_tema(self):
        tema = obtener_tema(self.config)
        self.ventana.configure(fg_color=tema.fondo)
        self.cuerpo.configure(fg_color=tema.superficie, border_color=tema.borde,
                               corner_radius=tema.radio)
        self.entrada.configure(fg_color=tema.fondo, text_color=tema.texto,
                                border_width=1, border_color=tema.borde)
        self.titulo.configure(text_color=tema.texto)
        self.estado_label.configure(text_color=tema.tenue)
        self.ruta.configure(text_color=tema.tenue)
        for boton in self._botones:
            boton.configure(fg_color=tema.acento, text_color=tema.sobre_acento)

    def registrar_atajo(self, texto):
        if self.atajo:
            self.atajo.cerrar()
        self.atajo = AtajoGlobal(texto,
            lambda: self.root._despachar_ui(self.alternar),
            lambda: self.root._despachar_ui(self.estado, "Atajo en uso · cámbialo en Ajustes"))

    def ajustes(self):
        ventana = ctk.CTkToplevel(self.ventana)
        ventana.title("Ajustes del cuadro")
        ventana.transient(self.ventana)
        ventana.attributes("-topmost", True)
        ventana.geometry("370x220")
        ctk.CTkLabel(ventana, text="Tema").pack(anchor="w", padx=16, pady=(12, 0))
        tema = ctk.CTkComboBox(ventana, values=list(TEMAS), state="readonly",
                               command=self.root.aplicar_tema)
        tema.set(self.config.get("tema_interfaz", "Morado"))
        tema.pack(fill="x", padx=16)
        ctk.CTkLabel(ventana, text="Atajo global").pack(anchor="w", padx=16, pady=(9, 0))
        campo = ctk.CTkEntry(ventana)
        campo.insert(0, self.config.get("atajo_cuadro", "Ctrl+Alt+Espacio"))
        campo.pack(fill="x", padx=16)
        aviso = ctk.CTkLabel(ventana, text="")
        aviso.pack()

        def guardar():
            from view.atajo_global import interpretar_atajo
            try:
                texto = campo.get().strip()
                interpretar_atajo(texto)
                self.registrar_atajo(texto)
                self.config["atajo_cuadro"] = texto
                guardar_configuracion(self.config)
                ventana.destroy()
            except ValueError as exc:
                aviso.configure(text=str(exc))
        ctk.CTkButton(ventana, text="Guardar atajo", command=guardar).pack()

    def mostrar(self):
        self.oculto = False
        self.ventana.deiconify()
        self.ventana.lift()
        self.entrada.focus_set()
        avatar = getattr(self.root, "avatar", None)
        if avatar and hasattr(avatar, "gesto"):
            avatar.gesto("abrir")

    def ocultar(self):
        self.oculto = True
        self.ventana.withdraw()

    def alternar(self):
        (self.mostrar if self.oculto else self.ocultar)()

    def cerrar(self):
        if self.atajo:
            self.atajo.cerrar()
        if self.pantalla:
            self.pantalla.cerrar()
        if self.orden:
            self.orden.cerrar()

    def _cambiar_api(self):
        rol = "chat" if self.modo.get() == "Chat" else "codigo"
        self.config["modo_api_" + rol] = bool(self.api.get())
        guardar_configuracion(self.config)
        self.chat._pintar_botones_api()

    def _actualizar_modo(self, _valor=None):
        codigo = self.modo.get() == "Código"
        self.api.set(bool(self.config.get("modo_api_" + ("codigo" if codigo else "chat"))))
        if codigo:
            self.submodo.pack(side="left")
        else:
            self.submodo.pack_forget()
        if codigo and self.submodo.get() == "Constructor":
            from utils.workspace import ruta_base
            self.ruta.configure(text=Path(ruta_base()).name)
            self.proyecto.pack(fill="x", padx=12, before=self.entrada)
        else:
            self.proyecto.pack_forget()

    def modo_elegido(self):
        return "chat" if self.modo.get() == "Chat" else self.submodo.get().lower()

    def _enter(self, event):
        if event.state & 1:
            return None
        self.enviar()
        return "break"

    def enviar(self, texto=None):
        if texto is None:
            texto = self.entrada.get("1.0", "end-1c").strip()
        if self.chat.enviar_turno(texto, self.adjuntos, self.modo_elegido(), api=bool(self.api.get())):
            self.entrada.delete("1.0", "end")
            self.adjuntos.clear()
            self._pintar_adjuntos()

    def adjuntar(self):
        rutas = filedialog.askopenfilenames(parent=self.ventana, title="Adjuntar archivos")
        self.agregar_adjuntos(rutas)

    def _archivos_soltaban(self, rutas):
        self.root._despachar_ui(self.agregar_adjuntos, tuple(os.fsdecode(r) for r in rutas))

    def agregar_adjuntos(self, rutas):
        vistos = {a["ruta"] for a in self.adjuntos}
        for ruta in rutas:
            path = Path(ruta)
            nombre = str(path)
            if nombre in vistos or not path.is_file() or len(self.adjuntos) >= self.chat._MAX_ADJUNTOS:
                continue
            tipo = "img" if path.suffix.lower() in self.chat._EXT_IMAGENES else "doc"
            self.adjuntos.append({"ruta": nombre, "tipo": tipo})
            vistos.add(nombre)
        self._pintar_adjuntos()

    def _pintar_adjuntos(self):
        for hijo in self.chips.winfo_children():
            hijo.destroy()
        for adjunto in self.adjuntos:
            ruta = adjunto["ruta"]
            chip = ctk.CTkFrame(self.chips, fg_color="transparent")
            chip.pack(side="left", padx=2, pady=2)
            if adjunto["tipo"] == "img":
                ctk.CTkButton(chip, text="Vista", width=38, height=22,
                    command=lambda r=ruta: self.previsualizar(r)).pack(side="left")
            ctk.CTkButton(chip, text=Path(ruta).name[:27] + " ×",
                           width=65, height=22, command=lambda r=ruta: self.quitar_adjunto(r)).pack(
                               side="left")

    def previsualizar(self, ruta):
        from PIL import Image
        try:
            with Image.open(ruta) as original:
                original.thumbnail((480, 360))
                imagen = original.copy()
        except (OSError, ValueError) as exc:
            self.estado(f"Imagen no disponible: {exc}")
            return
        ventana = ctk.CTkToplevel(self.ventana)
        ventana.title(Path(ruta).name)
        ventana.transient(self.ventana)
        ventana.attributes("-topmost", True)
        label = ctk.CTkLabel(ventana, text="", image=ctk.CTkImage(imagen, size=imagen.size))
        label.pack(padx=10, pady=10)

    def quitar_adjunto(self, ruta):
        self.adjuntos = [a for a in self.adjuntos if a["ruta"] != ruta]
        self._pintar_adjuntos()

    def elegir_proyecto(self):
        if self.chat._stream_generando:
            return
        ruta = filedialog.askdirectory(parent=self.ventana, title="Carpeta del proyecto")
        if ruta:
            self.config["ruta_archivos"] = ruta
            guardar_configuracion(self.config)
            self.chat._limpiar_chat_visual()
            self.chat._restaurar_sesion_activa()
            self.chat._refrescar_sesiones()
            self._actualizar_modo()

    def menu_sesiones(self):
        if self.chat._stream_generando:
            return
        self.chat._refrescar_sesiones()
        menu = tk.Menu(self.ventana, tearoff=False)
        menu.add_command(label="Nueva sesión", command=lambda: self.elegir_sesion("＋ Nueva sesión"))
        for etiqueta in self.chat._mapa_sesiones:
            menu.add_command(label=etiqueta, command=lambda e=etiqueta: self.elegir_sesion(e))
        menu.tk_popup(self.ventana.winfo_pointerx(), self.ventana.winfo_pointery())

    def elegir_sesion(self, etiqueta):
        self.chat._elegir_sesion(etiqueta)
        mensajes = self.chat._historial_sesion
        ultimo = next((m["texto"] for m in reversed(mensajes) if m["rol"] == "ia"), "")
        self.mostrar_respuesta(ultimo)

    def reanudar(self):
        from services.tools import cache_proyecto
        sid = cache_proyecto.sesion_activa_id()
        if sid and not self.chat._stream_generando:
            cache_proyecto.marcar_continuacion()
            self.enviar("Continúa el trabajo pendiente de esta sesión. Comprueba el estado en disco antes de cambiar archivos.")

    def menu_acciones(self):
        menu = tk.Menu(self.ventana, tearoff=False)
        menu.add_command(label="Preguntar", command=self.mostrar)
        menu.add_command(label="Mirar pantalla", command=self.mirar_pantalla)
        menu.add_command(label="Ordenar carpeta", command=self.ordenar_carpeta)
        from services.orden_carpetas import recuperables
        from utils.paths_utils import carpeta_datos
        for diario in list(recuperables(carpeta_datos("operaciones_carpetas")))[:8]:
            menu.add_command(label=f"Recuperar · {Path(diario[1]['carpeta']).name}",
                             command=lambda d=diario: self.ordenar_carpeta(d))
        menu.add_command(label="Revisar código", command=self.revisar_codigo)
        menu.add_command(label="Ajustes del avatar", command=self.ajustes_avatar)
        menu.add_command(label="Ajustes del cuadro", command=self.ajustes)
        menu.tk_popup(self.ventana.winfo_pointerx(), self.ventana.winfo_pointery())

    def mirar_pantalla(self):
        from view.pantalla_panel import PanelPantalla
        if self.pantalla:
            self.pantalla.ventana.lift()
            return
        self.pantalla = PanelPantalla(self, getattr(self.root, "ultima_ventana_externa", None))

    def ordenar_carpeta(self, diario=None):
        from view.orden_panel import PanelOrden
        if self.orden:
            self.orden.ventana.lift()
            return
        self.orden = PanelOrden(self, diario)

    def revisar_codigo(self):
        self.modo.set("Código")
        self._actualizar_modo()
        self.mostrar()
        self.adjuntar()

    def ajustes_avatar(self):
        from PIL import Image
        from model.avatar_assets import cargar_cuadros, importar_avatar, manifest
        from view.avatar_widget import RUTA_AVATARES_DIR, listar_avatares, ruta_carpeta_avatar

        avatar = self.root.avatar
        ventana = ctk.CTkToplevel(self.ventana)
        ventana.title("Avatar de escritorio")
        ventana.geometry("440x370")
        ventana.attributes("-topmost", True)
        opciones = ctk.CTkComboBox(ventana, values=listar_avatares(), state="readonly")
        opciones.set(avatar.nombre_avatar or "Zerai_Mini")
        opciones.pack(fill="x", padx=14, pady=(12, 4))
        vista = ctk.CTkLabel(ventana, text="")
        vista.pack(pady=4)
        aviso = ctk.CTkLabel(ventana, text="")
        aviso.pack()

        def previsualizar(nombre):
            carpeta = ruta_carpeta_avatar(nombre)
            try:
                datos = manifest(carpeta)
                if datos:
                    imagen = cargar_cuadros(carpeta, datos, "reposo", 120)[0]
                else:
                    with Image.open(Path(carpeta) / "cuerpo.png") as original:
                        original.thumbnail((120, 120))
                        imagen = original.copy()
                vista.configure(image=ctk.CTkImage(imagen, size=imagen.size), text="")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                aviso.configure(text=str(exc))
        opciones.configure(command=previsualizar)
        previsualizar(opciones.get())

        def importar(carpeta=False):
            origen = (filedialog.askdirectory(parent=ventana, title="Carpeta de sprites PNG")
                      if carpeta else filedialog.askopenfilename(parent=ventana, filetypes=[("GIF", "*.gif")]))
            if origen:
                try:
                    nombre = importar_avatar(origen, RUTA_AVATARES_DIR)
                    opciones.configure(values=listar_avatares())
                    opciones.set(nombre)
                    previsualizar(nombre)
                except (ValueError, OSError) as exc:
                    aviso.configure(text=str(exc))
        fila = ctk.CTkFrame(ventana, fg_color="transparent")
        fila.pack(pady=4)
        ctk.CTkButton(fila, text="Importar GIF", command=importar).pack(side="left", padx=4)
        ctk.CTkButton(fila, text="Importar sprites", command=lambda: importar(True)).pack(side="left", padx=4)
        escala = ctk.CTkSlider(ventana, from_=0.55, to=1.4)
        escala.set(self.config.get("avatar_escala", 1))
        escala.pack(fill="x", padx=14, pady=8)
        reducido = ctk.BooleanVar(value=bool(self.config.get("movimiento_reducido")))
        ctk.CTkCheckBox(ventana, text="Movimiento reducido", variable=reducido).pack()

        def aplicar():
            self.config["avatar_activo"] = opciones.get()
            self.config["movimiento_reducido"] = bool(reducido.get())
            avatar.nombre_avatar = opciones.get()
            avatar.escala(escala.get())
            ventana.destroy()
        ctk.CTkButton(ventana, text="Usar avatar", command=aplicar).pack(pady=8)

    def estado(self, texto):
        self.estado_label.configure(text=texto)

    def iniciar(self):
        self.traza = []
        self.detener.configure(state="normal")
        self.parcial = None
        self.estado("Generando")

    def evento(self, ev):
        if ev.get("tipo") in ("tool_inicio", "tool_fin", "verificacion", "plan", "diff", "aviso"):
            self.traza.append(ev)
        avatar = getattr(self.root, "avatar", None)
        if avatar and ev.get("tipo") == "tool_inicio":
            nombre = ev.get("nombre", "")
            avatar.gesto("buscar" if nombre.startswith(("leer", "buscar", "localizar")) else "codigo")

    def mostrar_actividad(self):
        from pprint import pformat
        texto = "\n\n".join(pformat(ev, sort_dicts=False) for ev in self.traza)
        self.ampliar(texto or "Aún no hay actividad de herramientas.")

    def _desplegar_resultado(self):
        if not self.resultado.winfo_manager():
            self.resultado.pack(fill="both", expand=True)
        self.ventana.geometry(f"540x{min(620, self.ventana.winfo_screenheight() - 85)}")

    def actualizar_parcial(self, texto):
        if self.oculto or not texto:
            return
        if self.parcial is None:
            for hijo in self.lectura.winfo_children():
                hijo.destroy()
            self.parcial = ctk.CTkTextbox(self.lectura, wrap="word", height=120)
            self.parcial.pack(fill="both", expand=True)
            self._desplegar_resultado()
        self.parcial.configure(state="normal")
        self.parcial.delete("1.0", "end")
        self.parcial.insert("1.0", texto)
        self.parcial.configure(state="disabled")

    def mostrar_respuesta(self, texto):
        self.respuesta = texto
        self.parcial = None
        self.detener.configure(state="disabled")
        for hijo in self.lectura.winfo_children():
            hijo.destroy()
        if texto:
            mostrar_markdown(self.lectura, texto, self.copiar)
            self._desplegar_resultado()
            avatar = getattr(self.root, "avatar", None)
            if avatar:
                from model.markdown_blocks import bloques_markdown
                codigo = any(b.lenguaje is not None for b in bloques_markdown(texto))
                avatar.gesto("codigo" if codigo else "hablar")
                breve = "El código está listo" if codigo else " ".join(texto.split())
                if len(breve) > 42:
                    breve = breve[:39].rstrip() + "…"
                avatar.decir(breve, self.mostrar)
        else:
            self.resultado.pack_forget()

    def _volver_a_modo_escritura(self):
        self.detener.configure(state="disabled")

    def ampliar(self, texto=None):
        ventana = ctk.CTkToplevel(self.ventana)
        ventana.title("Respuesta de ZeraiME")
        ventana.geometry("760x560")
        ventana.transient(self.ventana)
        ventana.attributes("-topmost", True)
        lectura = ctk.CTkScrollableFrame(ventana)
        lectura.pack(fill="both", expand=True, padx=8, pady=8)
        mostrar_markdown(lectura, self.respuesta if texto is None else texto, self.copiar, ancho=680)

    def copiar(self, texto):
        self.ventana.clipboard_clear()
        self.ventana.clipboard_append(texto)
        self.estado("Copiado")
