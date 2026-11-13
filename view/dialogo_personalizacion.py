"""Panel de personalización sencilla de la interfaz (sin programar)."""

import customtkinter as ctk

from model.config_manager import guardar_configuracion
from view.temas import TEMAS, aplicar_chat, obtener_tema


class DialogoPersonalizacion(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.config = app.config
        self.title("Personalizar interfaz")
        self.geometry("380x430")
        self.resizable(False, False)
        tema = obtener_tema(self.config)
        from view import acrilico
        try:
            self.configure(fg_color=acrilico.COLOR_HUECO)
            self.attributes("-transparentcolor", acrilico.COLOR_HUECO)
        except Exception:
            pass
        acrilico.aplicar_acrilico(
            self, tinte=acrilico.tinte_desde_config(tema, self.config), activar=True)

        cuerpo = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                        border_width=2, border_color=tema.borde,
                                        corner_radius=16)
        cuerpo.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(cuerpo, text="Tema", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w")
        self.option_tema = ctk.CTkOptionMenu(
            cuerpo, values=list(TEMAS) + ["Personalizado"], command=self._cambiar_tema)
        self.option_tema.set(self.config.get("tema_interfaz", "Frutiger Aero"))
        self.option_tema.pack(fill="x", pady=(4, 12))

        from view.temas import es_aero
        self.switch_acrilico = ctk.CTkSwitch(
            cuerpo, text="Acrílico Aero (transparencia de Windows)",
            command=self._cambiar_acrilico)
        if self.config.get("acrilico_activado", es_aero(tema)):
            self.switch_acrilico.select()
        else:
            self.switch_acrilico.deselect()
        self.switch_acrilico.pack(anchor="w", pady=(0, 12))

        ctk.CTkLabel(cuerpo, text="Transparencia",
                     font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w")
        self.slider_trans = ctk.CTkSlider(
            cuerpo, from_=0.60, to=1.0, number_of_steps=8,
            command=self._cambiar_transparencia)
        self.slider_trans.set(float(self.config.get("transparencia", 0.96)))
        self.slider_trans.pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(cuerpo, text="Tamaño de pestañas",
                     font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w")
        self.slider_tabs = ctk.CTkSlider(
            cuerpo, from_=0.7, to=1.4, number_of_steps=7, command=self._cambiar_tabs)
        self.slider_tabs.set(float(self.config.get("tamano_pestanas", 1.0)))
        self.slider_tabs.pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(cuerpo, text="Velocidad de animación",
                     font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w")
        self.slider_anim = ctk.CTkSlider(
            cuerpo, from_=0.10, to=0.50, number_of_steps=8, command=self._cambiar_anim)
        self.slider_anim.set(float(self.config.get("duracion_animacion", 0.22)))
        self.slider_anim.pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(
            cuerpo, text="Los cambios se guardan automáticamente.",
            font=ctk.CTkFont(size=11)).pack(anchor="w", pady=(4, 10))
        ctk.CTkButton(cuerpo, text="Cerrar", command=self.destroy).pack(fill="x")

        aplicar_chat(self, tema)
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass

    def _guardar(self):
        guardar_configuracion(self.config)

    def _cambiar_tema(self, nombre):
        self.app.aplicar_tema(nombre, guardar=True)
        aplicar_chat(self, obtener_tema(self.config))

    def _cambiar_acrilico(self):
        self.config["acrilico_activado"] = bool(self.switch_acrilico.get())
        self.app._aplicar_acrilico(obtener_tema(self.config))
        self._guardar()

    def _cambiar_tabs(self, valor):
        factor = round(float(valor), 2)
        self.config["tamano_pestanas"] = factor
        for cajon in getattr(self.app, "_cajones", []):
            cajon._cambiar_tamano_pestana(factor)
        self._guardar()

    def _cambiar_anim(self, valor):
        self.config["duracion_animacion"] = round(float(valor), 2)
        self._guardar()

    def _cambiar_transparencia(self, valor):
        self.config["transparencia"] = round(float(valor), 2)
        self.app._aplicar_acrilico(obtener_tema(self.config))
        self._guardar()