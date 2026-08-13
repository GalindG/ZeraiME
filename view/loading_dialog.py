"""
view/loading_dialog.py

Ventana modal simple con barra de progreso, para operaciones que tardan
(como la descarga del modelo de voz) y que un usuario común SÍ debe poder
ver -- no solo un print en una consola que probablemente ni tiene abierta
porque está corriendo el .exe.

Pensada para crearse desde el hilo PRINCIPAL (el de la ventana). Si quien
reporta el progreso corre en otro hilo (como la descarga), ese hilo debe
actualizar la barra a través de after(0, ...), nunca tocando el widget
directamente -- por eso actualizar_progreso() ya lo hace así internamente.

Soporta dos modos:
  - determinado: porcentaje es un int 0-100 (barra fija, con "%" visible).
  - indeterminado: porcentaje es None (barra animada en bucle, útil cuando
    no se puede saber el avance real -- como con faster-whisper, que
    descarga varios archivos internamente sin exponer un progreso total).
"""

import customtkinter as ctk


class DialogoCarga(ctk.CTkToplevel):
    def __init__(self, parent, titulo: str, mensaje_inicial: str = "Preparando..."):
        super().__init__(parent)
        self.title(titulo)
        self.geometry("380x140")
        self.resizable(False, False)

        # Modal: bloquea la ventana principal mientras dura la descarga,
        # para que no se puedan disparar dos descargas a la vez ni
        # interactuar con una app a medio configurar.
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", lambda: None)  # no se puede cerrar a la fuerza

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
        """Seguro de llamar desde CUALQUIER hilo: siempre agenda la
        actualización real en el hilo principal con after(0, ...).

        Si porcentaje es None, la barra pasa a modo "indeterminado"
        (animación continua) en vez de mostrar un valor fijo."""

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
        """También seguro de llamar desde otro hilo."""
        self.after(0, self.destroy)