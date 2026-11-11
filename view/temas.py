"""Colores y medidas de los estilos de la aplicación."""
from dataclasses import dataclass

import customtkinter as ctk


@dataclass(frozen=True)
class Tema:
    fondo: str
    superficie: str
    texto: str
    tenue: str
    acento: str
    sobre_acento: str
    borde: str
    radio: int
    claro: bool = False


TEMAS = {
    "Morado": Tema("#171224", "#241C35", "#F4ECFF", "#C5B7DC", "#8050BE", "#FFFFFF", "#4F3A69", 16),
    "Aero azul": Tema("#E7F5FF", "#F6FCFF", "#14344D", "#405E72", "#176C9A", "#FFFFFF", "#96C5DE", 20, True),
    "Oscuro minimalista": Tema("#121416", "#1C2024", "#EDF1F4", "#B4BEC7", "#3E596D", "#FFFFFF", "#3E464D", 8),
}


def obtener_tema(config):
    if config.get("tema_interfaz") == "Personalizado":
        from model import paleta_usuario
        try:
            return paleta_usuario.validar(paleta_usuario.cargar(), TEMAS)[1]
        except (ValueError, TypeError):
            pass
    return TEMAS.get(config.get("tema_interfaz"), TEMAS["Morado"])


# Los widgets del chat anterior todavía declaran colores literales. Conservar
# su rol permite aplicar el tema incluso a una conversación ya dibujada.
_ROLES = {
    "#17121f": "fondo", "#14101b": "fondo",
    "#2e1b2e": "superficie", "#26203a": "superficie", "#1a1424": "superficie",
    "#1c1626": "superficie", "#241c31": "superficie", "#191523": "superficie",
    "#efe8f6": "texto", "#a79bb8": "tenue", "#cfc2da": "tenue",
    "#3a2c4e": "borde", "#4a3f6e": "borde", "#6e2a52": "borde",
    "#c2438d": "acento", "#9e3577": "acento",
    "#f4a9cf": "texto", "#ac8fe8": "texto",
}


def aplicar_chat(widget, tema):
    if isinstance(widget, (ctk.CTkFrame, ctk.CTkLabel, ctk.CTkButton,
                           ctk.CTkTextbox, ctk.CTkEntry)):
        roles = getattr(widget, "_roles_tema", None)
        if roles is None:
            roles = {}
            for nombre in ("fg_color", "text_color", "border_color", "hover_color"):
                try:
                    valor = widget.cget(nombre)
                    if isinstance(valor, (list, tuple)):
                        valor = valor[-1]
                    rol = _ROLES.get(str(valor).lower())
                    if rol:
                        roles[nombre] = rol
                except (ValueError, AttributeError):
                    pass
            if roles.get("fg_color") == "acento" and "text_color" in roles:
                roles["text_color"] = "sobre_acento"
            widget._roles_tema = roles
        if roles:
            widget.configure(**{nombre: getattr(tema, rol) for nombre, rol in roles.items()})
    for hijo in widget.winfo_children():
        aplicar_chat(hijo, tema)
