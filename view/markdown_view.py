"""Tarjetas seleccionables con una copia independiente por bloque."""
import customtkinter as ctk

from model.markdown_blocks import bloques_markdown
from view.temas import TEMAS


def mostrar_markdown(padre, texto, copiar, *, ancho=430, tema=None):
    tema = tema or TEMAS["Morado"]
    labels = []
    for bloque in bloques_markdown(texto):
        if bloque.lenguaje is None:
            if bloque.texto.strip():
                label = ctk.CTkLabel(padre, text=bloque.texto.strip(), wraplength=ancho,
                                     justify="left", anchor="w", text_color=tema.texto)
                label._roles_tema = {"text_color": "texto"}
                label.pack(fill="x", padx=10, pady=(4, 8))
                labels.append(label)
            continue
        tarjeta = ctk.CTkFrame(padre, fg_color=tema.fondo, border_width=1, border_color=tema.borde)
        tarjeta._roles_tema = {"fg_color": "fondo", "border_color": "borde"}
        tarjeta.pack(fill="x", padx=8, pady=5)
        cabecera = ctk.CTkFrame(tarjeta, fg_color="transparent")
        cabecera.pack(fill="x", padx=6, pady=(4, 0))
        titulo = (bloque.lenguaje or "Código") + (" · parcial" if not bloque.completo else "")
        label = ctk.CTkLabel(cabecera, text=titulo, text_color=tema.texto)
        label._roles_tema = {"text_color": "texto"}
        label.pack(side="left", padx=5)
        boton = ctk.CTkButton(cabecera, text="Copiar código", width=96, height=24,
            fg_color=tema.acento, hover_color=tema.acento, text_color=tema.sobre_acento,
            command=lambda codigo=bloque.texto: copiar(codigo))
        boton._roles_tema = {"fg_color": "acento", "hover_color": "acento", "text_color": "sobre_acento"}
        boton.pack(side="right")
        lineas = max(2, min(18, len(bloque.texto.splitlines())))
        caja = ctk.CTkTextbox(tarjeta, height=lineas * 18 + 10, wrap="none",
                             font=ctk.CTkFont(family="Consolas", size=12),
                             fg_color=tema.superficie, text_color=tema.texto)
        caja._roles_tema = {"fg_color": "superficie", "text_color": "texto",
                           "scrollbar_button_color": "borde", "scrollbar_button_hover_color": "tenue"}
        caja.pack(fill="x", padx=5, pady=5)
        caja.insert("1.0", bloque.texto)
        caja.configure(state="disabled")
    return labels
