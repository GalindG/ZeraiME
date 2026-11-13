"""Permiso de captura y estado visible del seguimiento de pantalla."""
import threading
import time

import customtkinter as ctk

from model.provider_config import perfil_vision_api
from services.run_context import RunContext, usar
from services.screen_capture import observar_pantalla
from utils.workspace import ruta_base
from view.markdown_view import mostrar_markdown
from view.temas import obtener_tema


class PanelPantalla:
    ORIGENES = {"Ventana activa": "ventana", "Monitor": "monitor", "Escritorio completo": "escritorio"}

    def __init__(self, cuadro, objetivo):
        self.cuadro = cuadro
        self.objetivo = objetivo
        self.run = None
        self.cerrado = False
        self.permiso = None
        self.ventana = cuadro.panel_accion("Mira mi pantalla", self.cerrar)
        self.origen = ctk.CTkComboBox(self.ventana, values=list(self.ORIGENES),
                                      state="readonly", command=self.describir)
        self.origen.set("Ventana activa" if objetivo else "Monitor")
        self.origen.pack(anchor="w", padx=12, pady=(12, 4))
        self.detalle = ctk.CTkLabel(self.ventana, text="", wraplength=470, justify="left")
        self.detalle.pack(fill="x", padx=12)
        self.pregunta = ctk.CTkEntry(self.ventana, placeholder_text="¿Qué quieres que revise?")
        self.pregunta.pack(fill="x", padx=12, pady=7)
        fila = ctk.CTkFrame(self.ventana, fg_color="transparent")
        fila.pack(fill="x", padx=12)
        self.una = ctk.CTkButton(fila, text="Capturar y analizar", command=lambda: self.iniciar(False))
        self.una.pack(side="left")
        self.seguir = ctk.CTkButton(fila, text="Seguir 60 s", command=lambda: self.iniciar(True))
        self.seguir.pack(side="left", padx=5)
        self.detener = ctk.CTkButton(fila, text="Detener", width=76, state="disabled", command=self.parar)
        self.detener.pack(side="right")
        self.estado = ctk.CTkLabel(self.ventana, text="Elige el origen y confirma la captura.")
        self.estado.pack()
        self.resultado = ctk.CTkScrollableFrame(self.ventana, height=150)
        self.resultado.pack(fill="both", expand=True, padx=12, pady=(2, 12))
        self.describir()

    def describir(self, _=None):
        rol = "chat" if self.cuadro.modo_elegido() == "chat" else "codigo"
        if self.cuadro.api.get():
            cfg = perfil_vision_api(rol)
            proveedor = "API · " + cfg["modelo_vision"] if cfg else "API · sin modelo visual configurado"
        else:
            proveedor = "Modelo local"
        alcance = self.origen.get()
        if self.objetivo and alcance != "Escritorio completo":
            alcance += " · " + self.objetivo.titulo
        self.detalle.configure(text=f"{alcance}\n{proveedor}")

    def iniciar(self, seguir):
        if self.run:
            return
        from services.image_vision import preparar_vision

        origen = self.ORIGENES[self.origen.get()]
        if origen == "ventana" and self.objetivo is None:
            self.estado.configure(text="Activa la ventana que quieres revisar y vuelve a abrir este panel.")
            return
        rol = "chat" if self.cuadro.modo_elegido() == "chat" else "codigo"
        api = bool(self.cuadro.api.get())
        self.run = run = RunContext.crear("pantalla", ruta_base(), self.cuadro.config)
        with usar(run):
            self.describir()
        pregunta = self.pregunta.get()
        self.una.configure(state="disabled")
        self.seguir.configure(state="disabled")
        self.origen.configure(state="disabled")
        self.detener.configure(state="normal")
        self.estado.configure(text="Esperando confirmación")
        permiso, decision = threading.Event(), {"ok": False}
        self.permiso = self.cuadro.chat._confirmar_permiso_tool(
            "Seguir pantalla" if seguir else "Capturar pantalla",
            {"origen y proveedor": self.detalle.cget("text"),
             "duración": "60 s, una captura cada 3 s como máximo" if seguir else "Una captura"},
            permiso, decision, padre=self.cuadro.ventana)

        def publicar(texto):
            self.cuadro.root._despachar_ui(self.presentar, run, texto)

        def trabajo():
            limite = time.monotonic() + 90
            while not permiso.wait(0.1) and not run.cancel_event.is_set() and time.monotonic() < limite:
                pass
            if not decision["ok"] or run.cancel_event.is_set():
                error = "" if run.cancel_event.is_set() else "Captura denegada."
                self.cuadro.root._despachar_ui(self.finalizar, run, error)
                return
            self.cuadro.root._despachar_ui(self._capturando, run, seguir)
            timer = threading.Timer(60, run.cancel) if seguir else None
            if timer:
                timer.daemon = True
                timer.start()
            error = ""
            try:
                with usar(run):
                    perfil = preparar_vision(rol, api)
                observar_pantalla(run, origen, self.objetivo, pregunta, perfil, publicar, seguir=seguir)
            except Exception as exc:
                if not run.cancel_event.is_set():
                    error = str(exc)
            finally:
                if timer:
                    timer.cancel()
                self.cuadro.root._despachar_ui(self.finalizar, run, error)

        threading.Thread(target=trabajo, daemon=True, name="ZeraiME pantalla").start()

    def _capturando(self, run, seguir):
        if not self.cerrado and self.run is run and not run.cancel_event.is_set():
            self.estado.configure(text="Seguimiento activo · 60 s" if seguir else "Capturando y analizando")
            self.cuadro.estado("Seguimiento de pantalla" if seguir else "Analizando pantalla")

    def presentar(self, run, texto):
        if self.cerrado or self.run is not run or run.cancel_event.is_set():
            return
        for hijo in self.resultado.winfo_children():
            hijo.destroy()
        mostrar_markdown(self.resultado, texto, self.cuadro.copiar,
                         tema=obtener_tema(self.cuadro.config))

    def finalizar(self, run, error):
        if self.cerrado or self.run is not run:
            return
        self.run = None
        self.una.configure(state="normal")
        self.seguir.configure(state="normal")
        self.origen.configure(state="readonly")
        self.detener.configure(state="disabled")
        self.estado.configure(text=error or ("Captura detenida" if run.cancel_event.is_set() else "Análisis terminado"))
        self.cuadro.estado("Listo")

    def parar(self):
        if self.run:
            self.run.cancel()
            self.estado.configure(text="Deteniendo…")
        if self.permiso is not None and self.permiso.winfo_exists():
            self.permiso.destroy()

    def cerrar(self):
        self.parar()
        self.cerrado = True
        self.cuadro.pantalla = None
        self.ventana.destroy()
