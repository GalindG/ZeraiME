"""Colores y medidas de los estilos de la aplicación."""
from dataclasses import dataclass
import tkinter as tk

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
    "Frutiger Aero": Tema("#DFF1FB", "#F2FAFF", "#0E3A5C", "#33607F", "#1E6FD9", "#FFFFFF", "#9CC8E8", 18, True),
    "Aero Dark": Tema("#0D1210", "#16211C", "#E8F6EC", "#9FBFA8", "#2E9E44", "#FFFFFF", "#2E4438", 14),
    "Aero Violet": Tema("#171224", "#241C35", "#F4ECFF", "#C5B7DC", "#8050BE", "#FFFFFF", "#4F3A69", 16),
    "Aero Dark Orange": Tema("#140A05", "#4A2A12", "#FDEEE2", "#D8B49A", "#D9731F", "#FFFFFF", "#FFD2A8", 14),
    "Morado": Tema("#171224", "#241C35", "#F4ECFF", "#C5B7DC", "#8050BE", "#FFFFFF", "#4F3A69", 16),
    "Aero azul": Tema("#E7F5FF", "#F6FCFF", "#14344D", "#405E72", "#176C9A", "#FFFFFF", "#96C5DE", 20, True),
    "Oscuro minimalista": Tema("#121416", "#1C2024", "#EDF1F4", "#B4BEC7", "#3E596D", "#FFFFFF", "#3E464D", 8),
}

TEMAS_AERO = ("Frutiger Aero", "Aero Dark", "Aero Violet", "Aero Dark Orange")


def es_aero(tema):
    return getattr(tema, "_nombre", "") in TEMAS_AERO or tema.acento in (
        "#1E6FD9", "#2E9E44", "#8050BE", "#D9731F")


def obtener_tema(config):
    if config.get("tema_interfaz") == "Personalizado":
        from model import paleta_usuario
        try:
            return paleta_usuario.validar(paleta_usuario.cargar(), TEMAS)[1]
        except (ValueError, TypeError):
            pass
    return TEMAS.get(config.get("tema_interfaz"), TEMAS["Frutiger Aero"])


# Colores anteriores que todavía indican un rol en los paneles existentes.
_ROLES = {
    "#17121f": "fondo", "#14101b": "fondo",
    "#2e1b2e": "superficie", "#26203a": "superficie", "#1a1424": "superficie",
    "#1c1626": "superficie", "#241c31": "superficie", "#191523": "superficie",
    "#efe8f6": "texto", "#a79bb8": "tenue", "#cfc2da": "tenue",
    "#3a2c4e": "borde", "#4a3f6e": "borde", "#6e2a52": "borde",
    "#c2438d": "acento", "#9e3577": "acento",
    "#f4a9cf": "texto", "#ac8fe8": "texto",
    "#2a2440": "seleccion", "#241f3e": "seleccion", "#2a2138": "superficie",
    "#2e2417": "fondo_aviso", "#c4b0f5": "texto", "#7e7191": "tenue",
    "#8d8299": "tenue", "#8a7c9a": "tenue",
    "#5a4a8a": "acento", "#a83a80": "acento", "#7a5c9e": "acento",
    "#5e4880": "acento_hover", "#e875b5": "borde",
    "#e0b84b": "aviso", "#b7791f": "aviso", "#c99a3b": "aviso",
    "#3cb371": "exito", "#8fe0ae": "exito", "#1e3a2a": "fondo_exito",
    "#e06666": "error", "#e89a9a": "error", "#3a2020": "fondo_error",
    "#b94a48": "peligro", "#933b3a": "peligro", "#b83a3a": "peligro",
    "#8a2d2d": "peligro",
}

_MASCARAS = {"#010102", "#010203", "#020103"}
_CAMPO = {"fg_color": "fondo", "border_color": "borde", "text_color": "texto"}
_DESPLEGABLE = {"dropdown_fg_color": "superficie", "dropdown_hover_color": "seleccion",
                 "dropdown_text_color": "texto"}
_TEXTO_CONTROL = {"text_color": "texto", "text_color_disabled": "tenue"}
_BORDE = {"fg_color": "superficie", "border_color": "borde"}
_BARRAS = {"scrollbar_button_color": "borde", "scrollbar_button_hover_color": "tenue"}
_ESTILOS = {
    "CTk": {"fg_color": "fondo"},
    "CTkToplevel": {"fg_color": "fondo"},
    "CTkFrame": _BORDE,
    "CTkLabel": {"fg_color": "superficie", "text_color": "texto"},
    "CTkButton": {"fg_color": "acento", "hover_color": "acento_hover", "border_color": "borde",
                  "text_color": "sobre_acento", "text_color_disabled": "tenue"},
    "CTkEntry": {**_CAMPO, "placeholder_text_color": "tenue"},
    "CTkTextbox": {**_CAMPO, **_BARRAS},
    "CTkComboBox": {**_CAMPO, **_DESPLEGABLE, "button_color": "borde",
                    "button_hover_color": "seleccion", "text_color_disabled": "tenue"},
    "CTkOptionMenu": {**_DESPLEGABLE, "fg_color": "superficie", "button_color": "borde",
                      "button_hover_color": "seleccion", **_TEXTO_CONTROL},
    "CTkCheckBox": {"fg_color": "acento", "border_color": "borde", "hover_color": "acento_hover",
                    "checkmark_color": "sobre_acento", **_TEXTO_CONTROL},
    "CTkRadioButton": {"fg_color": "acento", "border_color": "borde", "hover_color": "acento_hover",
                       **_TEXTO_CONTROL},
    "CTkSwitch": {"fg_color": "borde", "progress_color": "acento", "button_color": "texto",
                   "button_hover_color": "tenue", **_TEXTO_CONTROL},
    "CTkSlider": {"fg_color": "borde", "progress_color": "acento", "button_color": "acento",
                   "button_hover_color": "acento_hover"},
    "CTkProgressBar": {"fg_color": "borde", "progress_color": "acento", "border_color": "borde"},
    "CTkScrollbar": {"fg_color": "superficie", "button_color": "borde", "button_hover_color": "tenue"},
    "CTkSegmentedButton": {"fg_color": "borde", "selected_color": "seleccion",
                            "selected_hover_color": "borde", "unselected_color": "superficie",
                            "unselected_hover_color": "fondo", **_TEXTO_CONTROL},
    "CTkScrollableFrame": {**_BORDE, **_BARRAS, "label_fg_color": "superficie",
                            "label_text_color": "texto"},
}
_TIPOS = {getattr(ctk, nombre): roles for nombre, roles in _ESTILOS.items()}
_CONTENEDORES = (ctk.CTk, ctk.CTkToplevel, ctk.CTkFrame, ctk.CTkScrollableFrame)


def _mezclar(a, b, parte):
    return "#" + "".join(f"{round(x + (y - x) * parte):02x}"
                         for x, y in zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:])))


def _luminancia(color):
    try:
        r, g, b = (x / 255 for x in bytes.fromhex(color[1:]))
    except (ValueError, TypeError):
        return 0.0
    def canal(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = canal(r), canal(g), canal(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    """Razón de contraste WCAG entre dos colores hex (1..21)."""
    try:
        la, lb = _luminancia(a), _luminancia(b)
    except Exception:
        return 21.0
    claro, oscuro = max(la, lb), min(la, lb)
    return (claro + 0.05) / (oscuro + 0.05)


def texto_legible(fondo, tema):
    """Devuelve un color de texto con contraste suficiente sobre ``fondo``."""
    candidatos = [tema.texto, tema.tenue, "#101418", "#F5F8FC"]
    mejor, mejor_ratio = tema.texto, 0.0
    for c in candidatos:
        r = contraste(c, fondo)
        if r > mejor_ratio:
            mejor, mejor_ratio = c, r
    if mejor_ratio >= 4.5:
        return mejor
    return "#101418" if _luminancia(fondo) > 0.4 else "#F5F8FC"


def asegurar_contraste(colores):
    """Garantiza que texto/tenue sean legibles sobre fondo/superficie."""
    colores = dict(colores)
    for base in ("fondo", "superficie"):
        fondo = colores.get(base)
        if not fondo:
            continue
        for rol in ("texto", "tenue"):
            if contraste(colores.get(rol, ""), fondo) < 4.5:
                colores[rol] = texto_legible(fondo, _TemaDesdeColores(colores))
    return colores


class _TemaDesdeColores:
    def __init__(self, colores):
        self.texto = colores.get("texto", "#101418")
        self.tenue = colores.get("tenue", "#405E72")


def colores_tema(tema):
    colores = {
        **vars(tema),
        "seleccion": _mezclar(tema.superficie, tema.acento, 0.14),
        "acento_hover": _mezclar(tema.acento, "#000000", 0.14),
        "exito": "#226B40" if tema.claro else "#8FE0AE",
        "error": "#A4353D" if tema.claro else "#FF9DA5",
        "aviso": "#765512" if tema.claro else "#F2CD79",
        "fondo_exito": "#E1F4E7" if tema.claro else "#1E3A2A",
        "fondo_error": "#FBE7E9" if tema.claro else "#3A2020",
        "fondo_aviso": "#FFF3D3" if tema.claro else "#322819",
        "peligro": "#9C343E",
        "texto_peligro": "#FFFFFF",
    }
    return asegurar_contraste(colores)


def preparar_tema(tema):
    """Configura los valores que heredarán los widgets al crearse."""
    colores = colores_tema(tema)
    ctk.set_appearance_mode("light" if tema.claro else "dark")
    for nombre, roles in _ESTILOS.items():
        predeterminados = ctk.ThemeManager.theme.get(nombre, {})
        predeterminados.update({p: colores[rol] for p, rol in roles.items()
                                if p in predeterminados and predeterminados[p] != "transparent"})
    ctk.ThemeManager.theme["CTkFrame"]["top_fg_color"] = tema.superficie
    ctk.ThemeManager.theme["DropdownMenu"].update(
        fg_color=tema.superficie, hover_color=colores["seleccion"], text_color=tema.texto)


def aplicar_menu(menu, tema):
    menu.configure(bg=tema.superficie, fg=tema.texto,
                   activebackground=tema.acento, activeforeground=tema.sobre_acento)


def aplicar_estado(label, tema, texto, rol):
    label._roles_tema = {"text_color": rol}
    label.configure(text=texto, text_color=colores_tema(tema)[rol])


def aplicar_chat(widget, tema):
    """Actualiza los controles ya creados, incluidas las ventanas abiertas."""
    colores = colores_tema(tema)

    def aplicar(widget):
        if getattr(widget, "_conservar_tema", False):
            return
        if isinstance(widget, tk.Menu):
            aplicar_menu(widget, tema)
        tipo = next((clase for clase in type(widget).__mro__ if clase in _TIPOS), None)
        estilos = _TIPOS.get(tipo)
        roles = getattr(widget, "_roles_tema", None)
        if estilos:
            if roles is None:
                roles = {}
                for nombre, predeterminado in estilos.items():
                    try:
                        valor = widget.cget(nombre)
                    except (ValueError, AttributeError, tk.TclError):
                        # CustomTkinter permite configurar las barras del marco
                        # desplazable aunque no expone todos sus valores en cget.
                        if isinstance(widget, ctk.CTkScrollableFrame) and nombre in _BARRAS:
                            roles[nombre] = predeterminado
                        continue
                    if isinstance(valor, (list, tuple)):
                        valor = valor[-1]
                    valor = str(valor).lower()
                    if valor in _MASCARAS or valor == "transparent":
                        continue
                    if nombre in ("button_hover_color", "dropdown_hover_color"):
                        roles[nombre] = predeterminado
                    else:
                        roles[nombre] = _ROLES.get(valor, predeterminado)
                if not isinstance(widget, (ctk.CTk, ctk.CTkToplevel, ctk.CTkFrame,
                                           ctk.CTkScrollableFrame)):
                    if roles.get("fg_color") in ("acento", "peligro"):
                        roles["text_color"] = "sobre_acento" if roles["fg_color"] == "acento" else "texto_peligro"
                    elif isinstance(widget, ctk.CTkButton) and roles.get("fg_color") != "acento":
                        roles["text_color"] = "texto"
                        if roles.get("hover_color") == "acento_hover":
                            roles["hover_color"] = "seleccion"
                widget._roles_tema = roles
            cambios = {p: colores[rol] for p, rol in roles.items()}
            if es_aero(tema) and isinstance(widget, (ctk.CTk, ctk.CTkToplevel,
                                                     ctk.CTkFrame, ctk.CTkScrollableFrame,
                                                     ctk.CTkLabel)):
                cambios["fg_color"] = "transparent"
            fondo_efectivo = cambios.get("fg_color")
            if not fondo_efectivo or fondo_efectivo == "transparent":
                fondo_efectivo = colores["superficie"]
            texto_actual = cambios.get("text_color")
            if texto_actual and contraste(texto_actual, fondo_efectivo) < 3.0:
                cambios["text_color"] = texto_legible(fondo_efectivo, tema)
            if cambios:
                try:
                    widget.configure(**cambios)
                except (ValueError, tk.TclError):
                    for clave, valor in cambios.items():
                        try:
                            widget.configure(**{clave: valor})
                        except (ValueError, tk.TclError):
                            pass
        if not estilos or tipo in _CONTENEDORES:
            for hijo in widget.winfo_children():
                aplicar(hijo)

    aplicar(widget)
