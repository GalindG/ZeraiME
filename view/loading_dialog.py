
import customtkinter as ctk


class DialogoCarga(ctk.CTkToplevel):
    def __init__(self, parent, titulo: str, mensaje_inicial: str = "Preparando..."):
        super().__init__(parent)
        self.title(titulo)
        self.geometry("380x140")
        self.resizable(False, False)

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", lambda: None)  

        self._centrar_sobre(parent)

        self.label_mensaje = ctk.CTkLabel(
            self, text=mensaje_inicial, font=ctk.CTkFont(size=13)
        )
        self.label_mensaje.pack(pady=(24, 10), padx=20)

        self.barra = ctk.CTkProgressBar(self, width=320)
        self.barra.pack(pady=(0, 8), padx=20)
        self.barra.set(0)

        self.label_porcentaje = ctk.CTkLabel(self, text="0%", font=ctk.CTkFont(size=11))
        self.label_porcentaje.pack()

    def _centrar_sobre(self, parent) -> None:
        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() // 2) - 190
        y = parent.winfo_y() + (parent.winfo_height() // 2) - 70
        self.geometry(f"+{x}+{y}")

    def actualizar_progreso(self, porcentaje, mensaje: str = None) -> None:

        def _aplicar():
            if porcentaje is None:
                self.barra.configure(mode="indeterminate")
                self.barra.start()
                self.label_porcentaje.configure(text="")
            else:
                self.barra.stop()
                self.barra.configure(mode="determinate")
                self.barra.set(porcentaje / 100)
                self.label_porcentaje.configure(text=f"{porcentaje}%")
            if mensaje:
                self.label_mensaje.configure(text=mensaje)

        self.after(0, _aplicar)

    def cerrar(self) -> None:
        self.after(0, self.destroy)