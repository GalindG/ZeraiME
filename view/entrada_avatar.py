"""Campo de una sola línea junto al avatar, ampliable para borradores largos."""
import ctypes
from ctypes import wintypes
import os
import threading
import time
import tkinter as tk

import customtkinter as ctk

from services import windows_actions
from services.confirmaciones import confirmaciones
from services.run_context import RunContext, usar
from view.temas import aplicar_chat, obtener_tema


_MASCARA = "#010203"
_ESPERA_SALIDA = 0.25


class EntradaAvatar:
    def __init__(self, root, avatar, cuadro):
        self.root, self.avatar, self.cuadro = root, avatar, cuadro
        self.config = root.config
        self.codigo = False
        self.accion = None
        self.run = None
        self.visible = False
        self._bloquear_hover = False
        self._forzada = False
        self._ultimo_hover = 0
        self._permiso = None
        self._posicion = None
        self._ajuste = None

        self.ventana = ctk.CTkToplevel(avatar.ventana)
        self.ventana.withdraw()
        self.ventana.title("ZeraiME · Escribir a Zerai")
        self.ventana.overrideredirect(True)
        self.ventana.attributes("-topmost", True)
        self.ventana.attributes("-transparentcolor", _MASCARA)
        self.ventana.configure(fg_color=_MASCARA)
        self.ventana.bind("<Escape>", self._escape)

        from view import acrilico
        _tema_ini = obtener_tema(self.config)
        self.cuerpo = ctk.CTkFrame(self.ventana, border_width=1,
                                   bg_color=acrilico.color_hueco(_tema_ini),
                                   border_color=_tema_ini.borde)
        self.cuerpo.pack(fill="both", expand=True)
        acrilico.preparar_ventana_acrilico(self.ventana, _tema_ini, self.config)
        self.cabecera = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        ctk.CTkButton(self.cabecera, text="×", width=25, height=22,
                      command=self.ocultar).pack(side="right")
        self.entrada = ctk.CTkTextbox(self.cuerpo, wrap="word", height=33, border_width=1)
        self.entrada.pack(fill="x", padx=9, pady=(8, 3))
        self.entrada.bind("<Return>", self._enter)
        self.entrada.bind("<<Modified>>", self._editado)
        self.pista = ctk.CTkLabel(self.entrada, text="Escríbele a Zerai", height=22, anchor="w")
        self.pista.bind("<Button-1>", lambda _: self.entrada.focus_set())

        self.pie = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.pie.pack(fill="x", padx=9, pady=(2, 8))
        self.modo = self._boton(self.pie, "Chat", self._alternar_modo, "left")
        self.proveedor = self._boton(self.pie, "Local", self._alternar_api, "right")
        self.btn_accion = self._boton(self.pie, "Acción", self.abrir_menu, "right")
        self._aero_pie = [self.modo, self.proveedor, self.btn_accion]
        self.aviso = ctk.CTkLabel(self.cuerpo, text="", anchor="w", justify="left")
        self.opciones = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.aplicar_tema()
        self.sincronizar_proveedor()
        self._ajustar_altura()

    def _boton(self, padre, texto, comando, lado):
        from view.aero import BotonAero
        tema = obtener_tema(self.config)
        boton = BotonAero(padre, texto=texto, w=65, h=24, color=tema.acento,
                          command=comando, size=10, bg_transparent=tema.superficie)
        boton.pack(side=lado, padx=(0, 4) if lado == "left" else (4, 0))
        return boton

    @property
    def rol(self):
        return "codigo" if self.codigo else "chat"

    def sincronizar_proveedor(self):
        self.proveedor.configure(text="API" if self._usa_api() else "Local")

    def _usa_api(self):
        return bool(self.config.get("modo_api_" + self.rol))

    def _alternar_api(self):
        if not self.run:
            self._cancelar_permiso()
            self.cuadro.establecer_api(self.rol, not self._usa_api())

    def _alternar_modo(self):
        if self.run:
            return
        self.codigo = not self.codigo
        self.modo.configure(text="Código" if self.codigo else "Chat")
        self.sincronizar_proveedor()
        self._elegir(None, enfocar=False)

    def aplicar_tema(self, tema=None):
        tema = tema or obtener_tema(self.config)
        self.cuerpo.configure(corner_radius=tema.radio)
        aplicar_chat(self.ventana, tema)
        from view import acrilico
        acrilico.retintar_ventana(self.ventana, tema, self.config)
        for b in getattr(self, "_aero_pie", []):
            b.set_color(tema.acento)

    def _texto(self):
        return self.entrada.get("1.0", "end-1c")

    def _editado(self, _evento):
        texto = self.entrada._textbox
        if texto.edit_modified():
            texto.edit_modified(False)
            if self._ajuste is None:
                self._ajuste = self.ventana.after_idle(self._ajustar_altura)

    def _ajustar_altura(self):
        self._ajuste = None
        texto = self._texto()
        conteo = self.entrada._textbox.count("1.0", "end-1c", "displaylines")
        lineas = max(texto.count("\n") + 1, (conteo or (0,))[0] + 1)
        self.entrada.configure(height=33 + 18 * (min(lineas, 6) - 1))
        if lineas > 1:
            self.cabecera.pack(fill="x", padx=9, pady=(4, 0), before=self.entrada)
        else:
            self.cabecera.pack_forget()
        if texto:
            self.pista.place_forget()
        else:
            self.pista.place(x=7, rely=0.5, anchor="w")
            self.pista.lift()
        if self.visible:
            self._colocar()

    def _rect_avatar(self):
        ventana = self.avatar.ventana
        ancho, alto = ventana.winfo_width(), ventana.winfo_height()
        sprite = self.avatar._sprite
        if sprite and sprite.bbox:
            x0, y0, x1, y1 = sprite.bbox
        else:
            x0, y0, x1, y1 = ancho // 5, 0, 4 * ancho // 5, alto
        x, y = ventana.winfo_rootx(), ventana.winfo_rooty()
        return x + x0, y + y0, x + x1, y + y1

    def _colocar(self):
        x0, y0, x1, _ = self._rect_avatar()
        ancho = min(self.root.esc(330), self.root._ancho_pantalla)
        alto = min(self.cuerpo.winfo_reqheight(), self.root._alto_pantalla)
        margen = self.root.esc(9)
        x = x1 + margen if x1 + margen + ancho <= self.root._ancho_pantalla else x0 - ancho - margen
        x = max(0, min(x, self.root._ancho_pantalla - ancho))
        y = max(0, min(y0 + margen, self.root._alto_pantalla - alto))
        geometria = (ancho, alto, x, y)
        if geometria != self._posicion:
            self.ventana.geometry(f"{ancho}x{alto}+{x}+{y}")
            self._posicion = geometria

    @staticmethod
    def _dentro(x, y, rect):
        x0, y0, x1, y1 = rect
        return x0 <= x < x1 and y0 <= y < y1

    def actualizar_hover(self, x, y):
        if not self.avatar.es_visible():
            if self.visible:
                self.ocultar(manual=False)
            return
        sobre_avatar = self._dentro(x, y, self._rect_avatar())
        if not sobre_avatar:
            self._bloquear_hover = False
        if not self.visible:
            if sobre_avatar and not self._bloquear_hover:
                self.mostrar()
            return
        self._colocar()
        ancho, alto, cx, cy = self._posicion
        sobre_campo = self._dentro(x, y, (cx, cy, cx + ancho, cy + alto))
        if sobre_avatar or sobre_campo:
            self._ultimo_hover = time.monotonic()
        enfocado = self.ventana.focus_get()
        escribiendo = enfocado is not None and enfocado.winfo_toplevel() == self.ventana
        if not (escribiendo or self._texto() or self.run or self._permiso or self._forzada):
            if time.monotonic() - self._ultimo_hover > _ESPERA_SALIDA:
                self.ocultar(manual=False)

    def mostrar(self):
        self.sincronizar_proveedor()
        self._ultimo_hover = time.monotonic()
        if self.visible:
            return
        self.visible = True
        self.ventana.update_idletasks()
        self._colocar()
        if os.name == "nt":
            # Evita activar la ventana al mostrarla. El clic posterior sí puede
            # darle foco para escribir.
            user32 = ctypes.windll.user32
            user32.GetAncestor.restype = wintypes.HWND
            hwnd = user32.GetAncestor(wintypes.HWND(self.ventana.winfo_id()), 2)
            if hwnd:
                hwnd = wintypes.HWND(hwnd)
                estilo = user32.GetWindowLongW(hwnd, -20)
                user32.SetWindowLongW(hwnd, -20, estilo | 0x08000000)
                try:
                    self.ventana.deiconify()
                    self.ventana.update_idletasks()
                finally:
                    user32.SetWindowLongW(hwnd, -20, estilo)
            else:
                self.ventana.deiconify()
        else:
            self.ventana.deiconify()
        self._ajustar_altura()

    def ocultar(self, manual=True):
        self._bloquear_hover = manual and self._dentro(
            *self.root.winfo_pointerxy(), self._rect_avatar())
        self._cancelar_permiso()
        self._forzada = False
        self.visible = False
        self.opciones.pack_forget()
        self.ventana.withdraw()

    def cerrar(self):
        if self.run:
            self.run.cancel()
        if self._ajuste is not None:
            self.ventana.after_cancel(self._ajuste)
        self.ventana.destroy()

    def _escape(self, _evento):
        self.ocultar()
        return "break"

    def _enter(self, evento):
        if evento.state & 1:
            return None
        self.enviar()
        return "break"

    def acciones_principales(self, codigo):
        if codigo:
            return [
                ("Revisar archivo", lambda: self._abrir_codigo("Simple", adjuntar=True)),
                ("Constructor", lambda: self._abrir_codigo("Constructor")),
                ("Investigar con API", lambda: self.activar("investigar", codigo=True)),
            ]
        return [
            ("Volumen", lambda: self.activar("volumen", codigo=False)),
            ("Mirar pantalla", lambda: self.activar("pantalla", codigo=False)),
            ("Ajustes", lambda: self._abrir_completo(
                self.cuadro.root._abrir_personalizacion)),
        ]

    def abrir_menu(self):
        if self.run:
            return
        estaba_abierto = bool(self.opciones.winfo_manager())
        self._cancelar_permiso()
        self.mostrar()
        if estaba_abierto:
            self.opciones.pack_forget()
            self._forzada = False
            self._ajustar_altura()
            return
        opciones = self.acciones_principales(self.codigo)
        if not self.codigo:
            opciones.append(("Más acciones", self._abrir_menu_avanzado))
        self._mostrar_opciones(opciones)

    def _mostrar_opciones(self, opciones):
        from view.aero import BotonAero
        tema = obtener_tema(self.config)
        for hijo in self.opciones.winfo_children():
            hijo.destroy()
        for texto, comando in opciones:
            BotonAero(self.opciones, texto=texto, color=tema.acento,
                      w=212, h=28, command=comando, size=11,
                      bg_transparent=tema.superficie).pack(fill="x", pady=2)
        self.opciones.pack(fill="x", padx=9, pady=(0, 8))
        self._forzada = True
        self._ajustar_altura()
        from view import acrilico
        acrilico.forzar_repintado(self.ventana)

    def _abrir_menu_avanzado(self):
        self._mostrar_opciones(self._categorias())

    def _categorias(self):
        return [
            ("Archivos", lambda: self._sub("archivos")),
            ("Sistema", lambda: self._sub("sistema")),
            ("Internet", lambda: self._sub("internet")),
            ("Herramientas", lambda: self._sub("herramientas")),
            ("Código", lambda: self._sub("codigo")),
            ("Ajustes", lambda: self._abrir_completo(
                self.cuadro.root._abrir_personalizacion)),
            ("Volver", lambda: self.abrir_menu()),
        ]

    def _sub(self, cat):
        c = self.cuadro
        ops = {
            "archivos": [
                ("Buscar archivos", lambda: self._abrir_completo(
                    lambda: c.abrir_acciones("Buscar nombre"))),
                ("Organizar carpetas", lambda: self._abrir_completo(c.menu_carpetas)),
            ],
            "sistema": [
                ("Volumen", lambda: self.activar("volumen", codigo=False)),
                ("Diagnóstico", lambda: self._abrir_completo(
                    lambda: c.abrir_acciones("Diagnóstico"))),
                ("Config. Windows", lambda: self._sub("config")),
                ("Adaptador de red", lambda: self._abrir_completo(
                    lambda: c.abrir_acciones("Adaptador de red"))),
            ],
            "config": [(et, lambda a=ac: self._config(a)) for et, ac in (
                ("WiFi", "wifi"), ("Bluetooth", "bluetooth"), ("Batería", "bateria"),
                ("Pantalla", "pantalla"), ("Sonido", "sonido"),
                ("Windows Update", "windowsupdate"))],
            "internet": [
                ("Buscar web", self._buscar_web),
                ("Investigar con API", lambda: self.activar("investigar", codigo=True)),
            ],
            "herramientas": [
                ("Recordatorios", lambda: self._abrir_completo(
                    lambda: c.abrir_acciones("Recordatorio"))),
                ("Mirar pantalla", lambda: self._abrir_completo(c.mirar_pantalla)),
                ("CMD literal", lambda: self._abrir_completo(
                    lambda: c.abrir_acciones("CMD literal"))),
                ("Liberar memoria", lambda: self._abrir_completo(c.liberar_memoria)),
            ],
            "codigo": [
                ("Constructor", lambda: self._abrir_codigo("Constructor")),
                ("Revisar archivo", lambda: self._abrir_codigo("Simple", adjuntar=True)),
            ],
        }
        lista = list(ops.get(cat, []))
        lista.append(("Volver", self._abrir_menu_avanzado))
        self._mostrar_opciones(lista)

    def _config(self, accion):
        from services.tools import control_equipo
        self.ocultar()
        control_equipo._h_control_sistema({"accion": accion})

    def _buscar_web(self):
        import webbrowser
        from urllib.parse import quote_plus
        from tkinter import simpledialog
        consulta = simpledialog.askstring("Buscar web", "Consulta:",
                                          parent=self.ventana)
        if consulta:
            self.ocultar()
            webbrowser.open("https://www.google.com/search?q=" + quote_plus(consulta))

    def _abrir_completo(self, abrir):
        self.ocultar()
        abrir()

    def _abrir_codigo(self, submodo, adjuntar=False):
        texto = self._texto()
        if texto.strip():
            anterior = self.cuadro.entrada.get("1.0", "end-1c").strip()
            self.cuadro.entrada.insert("end-1c", ("\n\n" if anterior else "") + texto)
            self.entrada.delete("1.0", "end")
        self._elegir(None, enfocar=False)
        self.cuadro.modo.set("Código")
        self.cuadro.submodo.set(submodo)
        self.cuadro._actualizar_modo()
        self._abrir_completo(self.cuadro.mostrar)
        if adjuntar:
            self.cuadro.adjuntar()

    def activar(self, accion, codigo):
        if self.run:
            return
        if self.codigo != codigo:
            self._alternar_modo()
        self.mostrar()
        self._elegir(accion)
        if accion == "investigar" and self._texto().strip():
            self.enviar()

    def _elegir(self, accion, enfocar=True):
        self._cancelar_permiso()
        self.accion = accion
        self._forzada = bool(accion)
        self.opciones.pack_forget()
        self.pista.configure(text={
            "volumen": "Nivel 40, +10 o -10",
            "pantalla": "¿Qué quieres que revise?",
            "investigar": "¿Qué quieres investigar con API?",
        }.get(accion, "Escríbele a Zerai"))
        self._mostrar_aviso("")
        if enfocar:
            self.entrada.focus_set()

    def _mostrar_aviso(self, texto):
        self.aviso.configure(text=texto, wraplength=self.root.esc(300))
        if texto:
            self.aviso.pack(fill="x", padx=9, pady=(0, 6))
        else:
            self.aviso.pack_forget()
        self._ajustar_altura()

    def enviar(self):
        if self.run or self._permiso:
            return
        texto = self._texto().strip()
        try:
            orden = (windows_actions.interpretar_volumen(texto, solo_cantidad=self.accion == "volumen")
                     if self.accion == "volumen" or (not self.codigo and self.accion is None) else None)
            if orden is not None:
                self._volumen(orden)
                return
            if self.accion == "pantalla":
                self._pedir_captura(texto)
                return
        except ValueError as exc:
            self._mostrar_aviso(str(exc))
            return
        if not texto:
            return
        if self.accion == "investigar":
            enviado = self.cuadro.chat.enviar_investigacion_api(texto)
        else:
            enviado = self.cuadro.chat.enviar_turno(
                texto, [], "simple" if self.codigo else "chat", api=self._usa_api())
        if enviado:
            self._enviado()
        else:
            self._mostrar_aviso("Zerai está atendiendo otra petición.")

    def _enviado(self):
        self.entrada.delete("1.0", "end")
        self._elegir(None, enfocar=False)
        self.ocultar()

    def _trabajo(self, run, tarea, resultado, estado):
        self.avatar.reiniciar_globo()
        self.run = run
        self.entrada.configure(state="disabled")
        self._mostrar_aviso(estado)

        def terminar(valor, error):
            if self.run is not run or run.cancel_event.is_set():
                return
            self.run = None
            self.entrada.configure(state="normal")
            if error:
                self._mostrar_aviso(error)
                return
            self._enviado()
            resultado(valor)

        def ejecutar():
            try:
                with usar(run):
                    valor = tarea()
                self.root._despachar_ui(terminar, valor, "")
            except Exception as exc:
                self.root._despachar_ui(terminar, None, str(exc))

        threading.Thread(target=ejecutar, daemon=True, name="ZeraiME acción rápida").start()

    def _volumen(self, orden):
        from utils.workspace import ruta_base
        parametros = windows_actions.validar_volumen(orden)
        run = RunContext.crear("volumen-rapido", ruta_base(), {**self.config, "_proveedores": {}})

        def tarea():
            # Enter autoriza solo la acción y los parámetros que acaba de enviar el usuario.
            with confirmaciones(lambda nombre, datos: nombre == "volumen" and datos == parametros):
                return windows_actions.ejecutar("volumen", parametros)

        def responder(valor):
            nivel = valor["volumen"]
            self.avatar.gesto("volumen")
            texto = "Volumen ajustado." if nivel is None else f"Volumen al {nivel:.0%}."
            self.avatar.decir(texto, self.cuadro.mostrar)

        self._trabajo(run, tarea, responder, "Ajustando volumen…")

    def _pedir_captura(self, pregunta):
        from model.runtime_settings import obtener_ajustes
        from services.image_vision import preparar_vision
        from utils.workspace import ruta_base

        objetivo = getattr(self.root, "ultima_ventana_externa", None)
        if not objetivo:
            self._mostrar_aviso("Activa la ventana que quieres revisar o elige otro origen.")
            self._mostrar_opciones([("Opciones de pantalla", self._pantalla_completa)])
            return
        api, rol = self._usa_api(), self.rol
        run = RunContext.crear("captura-rapida", ruta_base(), self.config)
        with usar(run):
            if api:
                perfil = preparar_vision(rol, True)
                proveedor = "API · " + perfil["modelo_vision"]
            else:
                if not obtener_ajustes()["vision_local"]:
                    raise ValueError("Activa la visión local en Recursos del agente o elige API.")
                perfil = None
                proveedor = "Modelo local"
        self._permiso = run
        self.entrada.configure(state="disabled")
        self._mostrar_aviso(f"Una captura de {objetivo.titulo}\n{proveedor}")
        self._mostrar_opciones([
            ("Autorizar", lambda: self._capturar(run, objetivo, pregunta, perfil, rol)),
            ("Cancelar", self._cancelar_permiso),
            ("Opciones de pantalla", self._pantalla_completa),
        ])

    def _capturar(self, run, objetivo, pregunta, perfil, rol):
        if self._permiso is not run:
            return
        self._permiso = None
        self.opciones.pack_forget()

        def tarea():
            from services.image_vision import preparar_vision
            from services.screen_capture import observar_pantalla
            modelo = perfil if perfil is not None else preparar_vision(rol, False)
            respuesta = []
            observar_pantalla(run, "ventana", objetivo, pregunta, modelo, respuesta.append)
            if not respuesta:
                raise ValueError("No se recibió el análisis de la captura.")
            return respuesta[0]

        self._trabajo(run, tarea, self.cuadro.mostrar_respuesta, "Analizando pantalla…")

    def _pantalla_completa(self):
        pregunta = self._texto()
        self.cuadro.modo.set("Código" if self.codigo else "Chat")
        self.cuadro._actualizar_modo()
        self._abrir_completo(self.cuadro.mirar_pantalla)
        panel = self.cuadro.pantalla
        if panel and not panel.run:
            panel.describir()
            if pregunta:
                panel.pregunta.delete(0, "end")
                panel.pregunta.insert(0, pregunta)

    def _cancelar_permiso(self):
        if self._permiso:
            self._permiso.cancel()
            self._permiso = None
            self.entrada.configure(state="normal")
            self._forzada = bool(self.accion)
            self.opciones.pack_forget()
            self._mostrar_aviso("")
