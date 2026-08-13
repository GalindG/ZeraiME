import ctypes


def _activar_dpi_awareness():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_activar_dpi_awareness()

import threading
import customtkinter as ctk
from view.app_window import InterfazZerai
from services.ollama_launcher import asegurar_ollama_activo


class SplashCarga(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.overrideredirect(True)
        self.update_idletasks()
        ancho_pantalla = self.winfo_screenwidth()
        alto_pantalla = self.winfo_screenheight()
        ancho, alto = 420, 140
        x = (ancho_pantalla - ancho) // 2
        y = (alto_pantalla - alto) // 2
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.configure(fg_color="#121417")
        self.attributes("-topmost", True)

        self.label_titulo = ctk.CTkLabel(
            self, text="Iniciando ZeraiME", font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#D7DCE2",
        )
        self.label_titulo.pack(pady=(24, 6))

        self.label_estado = ctk.CTkLabel(
            self, text="Verificando motor de IA...", font=ctk.CTkFont(size=12),
            text_color="#8A93A1",
        )
        self.label_estado.pack(pady=(0, 12))

        self.barra = ctk.CTkProgressBar(self, width=340, mode="indeterminate")
        self.barra.pack(pady=(0, 10))
        self.barra.start()

    def actualizar(self, porcentaje, mensaje):
        if mensaje:
            self.label_estado.configure(text=mensaje)
        if porcentaje is not None:
            self.barra.stop()
            self.barra.configure(mode="determinate")
            self.barra.set(max(0.0, min(1.0, porcentaje / 100.0)))
        self.update_idletasks()

    def cerrar(self):
        try:
            self.barra.stop()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


def iniciar_app():
    print("Iniciando ZeraiME...")

    app = InterfazZerai()
    app.withdraw()

    splash = SplashCarga(app)

    def _finalizar(exito):
        splash.cerrar()
        if exito:
            app.deiconify()
        else:
            app.destroy()

    def _tarea():
        print("[SISTEMA] Verificando motor de IA...")
        resultado = asegurar_ollama_activo(
            callback_progreso=lambda porcentaje, mensaje: splash.after(
                0, splash.actualizar, porcentaje, mensaje
            )
        )
        splash.after(0, _finalizar, bool(resultado))

    def _lanzar_hilo():
        threading.Thread(target=_tarea, daemon=True).start()

    splash.after(150, _lanzar_hilo)
    app.mainloop()


if __name__ == "__main__":
    iniciar_app()