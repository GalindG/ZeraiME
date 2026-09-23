import os
from tkinter import filedialog
import customtkinter as ctk
from model.config_manager import agregar_programa, eliminar_programa

class ProgramsTab(ctk.CTkFrame):
    def __init__(self, master, config: dict):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self._construir_formulario()
        self._construir_lista()
        self._refrescar_lista()

    def _construir_formulario(self):
        ctk.CTkLabel(
            self, text="Agregar nuevo programa", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(15, 5))

        self.entry_alias = ctk.CTkEntry(
            self, placeholder_text="Nombre corto (ej. godot, edge, discord)"
        )
        self.entry_alias.pack(fill="x", padx=10, pady=(0, 6))

        frame_ruta = ctk.CTkFrame(self, fg_color="transparent")
        frame_ruta.pack(fill="x", padx=10, pady=(0, 6))
        frame_ruta.grid_columnconfigure(0, weight=1)

        self.entry_ruta = ctk.CTkEntry(
            frame_ruta, placeholder_text="Ruta del ejecutable (.exe)"
        )
        self.entry_ruta.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        ctk.CTkButton(
            frame_ruta, text="Examinar...", width=100, command=self._examinar_archivo
        ).grid(row=0, column=1)

        self.lbl_estado = ctk.CTkLabel(self, text="")
        self.lbl_estado.pack(pady=(0, 4))

        ctk.CTkButton(
            self, text="➕ Agregar Programa", command=self._agregar_programa
        ).pack(pady=(0, 15))

        ctk.CTkFrame(self, height=1, fg_color="#3A2C4E").pack(fill="x", padx=10, pady=(0, 10))

    def _examinar_archivo(self):
        ruta = filedialog.askopenfilename(
            title="Selecciona el ejecutable",
            filetypes=[("Ejecutables", "*.exe"), ("Todos los archivos", "*.*")]
        )
        if not ruta: return
        self.entry_ruta.delete(0, "end")
        self.entry_ruta.insert(0, ruta)
        if not self.entry_alias.get().strip():
            sugerencia = os.path.splitext(os.path.basename(ruta))[0]
            self.entry_alias.insert(0, sugerencia)

    def _agregar_programa(self):
        alias = self.entry_alias.get().strip()
        ruta = self.entry_ruta.get().strip()

        if not alias or not ruta:
            self._mostrar_estado("Completa el nombre y la ruta.", error=True)
            return
        if not os.path.exists(ruta):
            self._mostrar_estado("Esa ruta no existe en el disco.", error=True)
            return

        agregar_programa(self.config, alias, ruta)
        self.entry_alias.delete(0, "end")
        self.entry_ruta.delete(0, "end")
        self._mostrar_estado(f"'{alias}' agregado correctamente.")
        self._refrescar_lista()

    def _mostrar_estado(self, texto: str, error: bool = False):
        self.lbl_estado.configure(text=texto, text_color="#E06666" if error else "#3CB371")
        self.after(2500, lambda: self.lbl_estado.configure(text=""))

    def _construir_lista(self):
        ctk.CTkLabel(
            self, text="Programas configurados", anchor="w",
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(fill="x", padx=10, pady=(0, 5))

        self.frame_lista = ctk.CTkScrollableFrame(self, height=220)
        self.frame_lista.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.frame_lista.grid_columnconfigure(0, weight=1)

    def _refrescar_lista(self):
        for widget in self.frame_lista.winfo_children():
            widget.destroy()
        programas = self.config.get("programas", {})
        if not programas:
            ctk.CTkLabel(
                self.frame_lista, text="Aún no has agregado ningún programa.",
                text_color="#A79BB8"
            ).grid(row=0, column=0, pady=10)
            return

        for i, (nombre, ruta) in enumerate(sorted(programas.items())):
            fila = ctk.CTkFrame(
                self.frame_lista, corner_radius=10,
                border_width=1, border_color="#3A2C4E",
            )
            fila.grid(row=i, column=0, sticky="ew", pady=4, padx=2)
            fila.grid_columnconfigure(1, weight=1)

            inicial = nombre[:1].upper() if nombre else "•"
            ctk.CTkLabel(
                fila, text=inicial, width=30, height=30, corner_radius=15,
                fg_color="#C2438D", text_color="white",
                font=ctk.CTkFont(size=13, weight="bold"),
            ).grid(row=0, column=0, padx=(10, 0), pady=8)

            texto = ctk.CTkFrame(fila, fg_color="transparent")
            texto.grid(row=0, column=1, sticky="ew", padx=10, pady=8)

            ctk.CTkLabel(
                texto, text=nombre, font=ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(fill="x")
            ctk.CTkLabel(
                texto, text=ruta, font=ctk.CTkFont(size=11), text_color="#A79BB8",
                anchor="w", justify="left", wraplength=340
            ).pack(fill="x")

            ctk.CTkButton(
                fila, text="Eliminar", width=80, fg_color="#B94A48",
                hover_color="#933b3a",
                command=lambda nombre=nombre: self._eliminar_programa(nombre)
            ).grid(row=0, column=2, padx=10)

    def _eliminar_programa(self, nombre: str):
        eliminar_programa(self.config, nombre)
        self._refrescar_lista()