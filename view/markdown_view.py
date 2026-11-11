"""Tarjetas seleccionables con una copia independiente por bloque."""
import customtkinter as ctk

from model.markdown_blocks import bloques_markdown


def mostrar_markdown(padre, texto, copiar, *, ancho=430):
    labels = []
    for bloque in bloques_markdown(texto):
        if bloque.lenguaje is None:
            if bloque.texto.strip():
                label = ctk.CTkLabel(padre, text=bloque.texto.strip(), wraplength=ancho,
                                     justify="left", anchor="w")
                label.pack(fill="x", padx=10, pady=(4, 8))
                labels.append(label)
            continue
        tarjeta = ctk.CTkFrame(padre, fg_color=("#E9EFFA", "#191523"))
        tarjeta.pack(fill="x", padx=8, pady=5)
        cabecera = ctk.CTkFrame(tarjeta, fg_color="transparent")
        cabecera.pack(fill="x", padx=6, pady=(4, 0))
        titulo = (bloque.lenguaje or "Código") + (" · parcial" if not bloque.completo else "")
        ctk.CTkLabel(cabecera, text=titulo).pack(side="left", padx=5)
        ctk.CTkButton(cabecera, text="Copiar código", width=96, height=24,
                      command=lambda codigo=bloque.texto: copiar(codigo)).pack(side="right")
        lineas = max(2, min(18, len(bloque.texto.splitlines())))
        caja = ctk.CTkTextbox(tarjeta, height=lineas * 18 + 10, wrap="none",
                             font=ctk.CTkFont(family="Consolas", size=12))
        caja.pack(fill="x", padx=5, pady=5)
        caja.insert("1.0", bloque.texto)
        caja.configure(state="disabled")
    return labels
