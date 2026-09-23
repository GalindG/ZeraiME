import re
import threading
import time

import customtkinter as ctk
import pyautogui
import pyperclip

INTERVALO_LECTURA_SEGUNDOS = 0.8
TIEMPO_AUTODESTRUCCION_MS = 4000
OFFSET_X_PX = 30
OFFSET_Y_PX = 30
LIMITE_CARACTERES_CODIGO = 300000
MARGEN_DERECHO_PX = 40
MARGEN_INFERIOR_PX = 140
ANCHO_BURBUJA_PX = 190
ALTO_BURBUJA_PX = 70


_PATRON_LLAVES = re.compile(r"[{}]")
_PATRON_PALABRAS_CLAVE = re.compile(
    r"\b(public\s+class|private\s+class|protected\s+class|def|import|class\s+\w+|"
    r"function|#include|using\s+System|console\.log|System\.out|void\s+main|"
    r"static\s+void|package\s+\w+)\b"
)


def _parece_codigo_fuente(texto: str) -> bool:
    if not texto or len(texto.strip()) < 8:
        return False
    if len(texto) > LIMITE_CARACTERES_CODIGO:
        return False

    tiene_llaves = bool(_PATRON_LLAVES.search(texto))
    tiene_palabra_clave = bool(_PATRON_PALABRAS_CLAVE.search(texto))
    muchos_punto_coma = texto.count(";") >= 2

    return tiene_llaves or tiene_palabra_clave or muchos_punto_coma


class ClipboardWatcher:
    def __init__(self, on_click_callback):
        self.on_click_callback = on_click_callback
        self._ultimo_texto = ""
        self._hilo: threading.Thread | None = None
        self._detener = threading.Event()
        self._bubble: ctk.CTkToplevel | None = None

    def start(self) -> None:
        if self._hilo and self._hilo.is_alive():
            return
        self._detener.clear()
        self._hilo = threading.Thread(target=self._bucle_vigilancia, daemon=True)
        self._hilo.start()

    def stop(self) -> None:
        self._detener.set()

    def _bucle_vigilancia(self) -> None:
        try:
            self._ultimo_texto = pyperclip.paste()
        except Exception:
            self._ultimo_texto = ""

        while not self._detener.is_set():
            time.sleep(INTERVALO_LECTURA_SEGUNDOS)

            try:
                texto_actual = pyperclip.paste()
            except Exception:
                continue

            if not texto_actual or texto_actual == self._ultimo_texto:
                continue

            self._ultimo_texto = texto_actual

            if _parece_codigo_fuente(texto_actual):
                self._mostrar_burbuja(texto_actual)

    def _mostrar_burbuja(self, codigo: str) -> None:
        try:
            self._crear_ventana_burbuja(codigo)
        except Exception:
            pass

    def _calcular_posicion_fija(self) -> tuple[int, int]:

        try:
            ancho_pantalla, alto_pantalla = pyautogui.size()
        except Exception:
            ancho_pantalla, alto_pantalla = 1920, 1080

        x = max(0, ancho_pantalla - ANCHO_BURBUJA_PX - MARGEN_DERECHO_PX)
        y = max(0, alto_pantalla - ALTO_BURBUJA_PX - MARGEN_INFERIOR_PX)
        return x, y

    def _crear_ventana_burbuja(self, codigo: str) -> None:
        if self._bubble is not None:
            self._cerrar_burbuja(self._bubble)

        x, y = self._calcular_posicion_fija()

        bubble = ctk.CTkToplevel()
        bubble.overrideredirect(True)
        bubble.attributes("-topmost", True)
        try:
            bubble.attributes("-alpha", 0.96)
        except Exception:
            pass
        bubble.geometry(f"{ANCHO_BURBUJA_PX}x{ALTO_BURBUJA_PX}+{x}+{y}")

        marco = ctk.CTkFrame(
            bubble, fg_color="#241C31", corner_radius=10,
            border_width=1, border_color="#C2438D",
        )
        marco.pack(fill="both", expand=True, padx=2, pady=2)

        ctk.CTkLabel(
            marco, text="Código detectado", font=ctk.CTkFont(size=10),
            text_color="#F4A9CF"
        ).pack(padx=10, pady=(8, 0))

        def al_hacer_clic():
            self._cerrar_burbuja(bubble)
            try:
                self.on_click_callback(codigo)
            except Exception:
                pass

        boton = ctk.CTkButton(
            marco, text="Pasar a asistente", corner_radius=8,
            fg_color="#C2438D", hover_color="#9E3577",
            command=al_hacer_clic,
        )
        boton.pack(expand=True, padx=10, pady=(4, 8))

        bubble.after(TIEMPO_AUTODESTRUCCION_MS, lambda: self._cerrar_burbuja(bubble))

        self._bubble = bubble

    def _cerrar_burbuja(self, bubble: ctk.CTkToplevel) -> None:
        try:
            bubble.destroy()
        except Exception:
            pass
        if self._bubble is bubble:
            self._bubble = None