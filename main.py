import ctypes
import os as _os
import sys as _sys


def _configurar_salida():
    """Evita crashes de print() con caracteres no-cp1252 (≈, °, emojis).

    En consolas Windows cp1252 un print con '≈' lanzaba UnicodeEncodeError
    dentro de la generación y la respuesta se perdía. Sin consola (pythonw)
    redirige la salida a un log para no perder diagnósticos.
    """
    for nombre in ("stdout", "stderr"):
        flujo = getattr(_sys, nombre)
        if flujo is None:
            try:
                ruta_log = _os.path.join(
                    _os.getenv("APPDATA", _os.path.expanduser("~")),
                    "ZeraiME", "salida_pythonw.log",
                )
                _os.makedirs(_os.path.dirname(ruta_log), exist_ok=True)
                setattr(_sys, nombre, open(ruta_log, "a", encoding="utf-8",
                                           errors="replace"))
            except Exception:
                continue
        else:
            try:
                flujo.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


_configurar_salida()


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
import queue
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
        self.configure(fg_color="#14101B")
        self.attributes("-topmost", True)

        barra_acento = ctk.CTkFrame(self, fg_color="#C2438D", height=3, corner_radius=0)
        barra_acento.pack(fill="x", side="top")

        self.label_titulo = ctk.CTkLabel(
            self, text="✳ ZeraiME", font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#EFE8F6",
        )
        self.label_titulo.pack(pady=(20, 6))

        self.label_estado = ctk.CTkLabel(
            self, text="Verificando motor de IA...", font=ctk.CTkFont(size=12),
            text_color="#A79BB8",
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
    from utils.instancia import instancia_unica

    with instancia_unica() as primera:
        if primera:
            _ejecutar_tk()


def _ejecutar_tk():
    from services.tesseract_runtime import iniciar_preparacion

    print("Iniciando ZeraiME...")

    app = InterfazZerai()
    app.withdraw()

    splash = SplashCarga(app)
    eventos = queue.SimpleQueue()

    def _finalizar(exito):
        splash.cerrar()
        app.deiconify()
        if not exito:
            print("[SISTEMA] Motor local no disponible; la interfaz permite configurar API o corregir Ollama.")

    def _tarea():
        print("[SISTEMA] Verificando motor de IA...")
        from model.config_manager import cargar_configuracion
        cfg = cargar_configuracion()
        if cfg.get("modo_api_chat") and cfg.get("modo_api_codigo"):
            eventos.put(("fin", True))
            return
        try:
            resultado = asegurar_ollama_activo(
                callback_progreso=lambda porcentaje, mensaje: eventos.put(
                    ("progreso", (porcentaje, mensaje))
                )
            )
        except Exception as exc:
            print(f"[SISTEMA] Motor local no disponible: {exc}")
            resultado = False
        eventos.put(("fin", resultado is True))

    def _drenar():
        while not eventos.empty():
            tipo, valor = eventos.get()
            if tipo == "fin":
                _finalizar(valor)
                return
            splash.actualizar(*valor)
        app.after(50, _drenar)

    def _lanzar_hilo():
        iniciar_preparacion()
        threading.Thread(target=_tarea, daemon=True).start()

    splash.after(150, _lanzar_hilo)
    app.after(50, _drenar)
    app.mainloop()


if __name__ == "__main__":
    iniciar_app()
