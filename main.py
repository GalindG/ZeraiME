import ctypes


def _activar_dpi_awareness():
    """Evita que Windows escale la ventana con un bitmap borroso en vez de
    dejarnos dibujarla a resolucion nativa. Se intenta primero el modo mas
    moderno y robusto (Per-Monitor V2, Windows 10 1703+); si el sistema es
    mas viejo o falla, se cae a Per-Monitor V1 y despues a System DPI Aware.
    Debe llamarse ANTES de importar tkinter/customtkinter."""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# Se activa ANTES de cualquier import de tkinter/customtkinter (via
# view.app_window), para que Tk se inicialice ya sabiendo la escala real.
_activar_dpi_awareness()

from view.app_window import InterfazZerai
from services.ollama_launcher import asegurar_ollama_activo

# NOTA: a diferencia de Ollama, la verificación/instalación de Piston
# (Docker + paquetes de lenguaje) NO se hace aquí. Necesita poder mostrar
# un diálogo de carga (DialogoCarga) si es la primera vez que se instala
# algo, y ese diálogo necesita una ventana ya creada como padre -- por eso
# InterfazZerai la dispara sola en su __init__ (ver app_window.py).


def iniciar_app():
    print("Iniciando ZeraiME...")

    print("[SISTEMA] Verificando motor de IA...")
    asegurar_ollama_activo()

    app = InterfazZerai()
    app.mainloop()


if __name__ == "__main__":
    iniciar_app()