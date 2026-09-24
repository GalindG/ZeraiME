"""Tooltips ligeros y reutilizables para botones de icono."""

import customtkinter as ctk

COLOR_FONDO_TIP = "#241C31"
COLOR_BORDE_TIP = "#E875B5"
COLOR_TEXTO_TIP = "#EFE8F6"


class Tooltip:
    def __init__(self, widget, texto: str = "", demora_ms: int = 450):
        self.widget = widget
        self.texto = texto or ""
        self.demora_ms = demora_ms
        self._ventana = None
        self._job = None
        self._enlazado = False

    def enlazar(self):
        if self._enlazado:
            return
        self._enlazado = True
        try:
            self.widget.bind("<Enter>", self._programar, add="+")
            self.widget.bind("<Leave>", self._ocultar, add="+")
            self.widget.bind("<ButtonPress>", self._ocultar, add="+")
        except Exception:
            pass

    def actualizar_texto(self, texto: str):
        self.texto = texto or ""

    def _programar(self, _event=None):
        self._cancelar()
        try:
            self._job = self.widget.after(self.demora_ms, self._mostrar)
        except Exception:
            pass

    def _cancelar(self):
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _mostrar(self):
        self._job = None
        if not self.texto:
            return
        try:
            x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
            self._ventana = ctk.CTkToplevel(self.widget)
            self._ventana.withdraw()
            self._ventana.overrideredirect(True)
            self._ventana.attributes("-topmost", True)
            marco = ctk.CTkFrame(
                self._ventana, fg_color=COLOR_FONDO_TIP, corner_radius=8,
                border_width=1, border_color=COLOR_BORDE_TIP,
            )
            marco.pack(fill="both", expand=True)
            ctk.CTkLabel(
                marco, text=self.texto, font=ctk.CTkFont(size=11),
                text_color=COLOR_TEXTO_TIP,
            ).pack(padx=10, pady=6)
            self._ventana.update_idletasks()
            ancho = self._ventana.winfo_reqwidth()
            self._ventana.geometry(f"+{max(0, x - ancho // 2)}+{y}")
            self._ventana.deiconify()
        except Exception:
            pass

    def _ocultar(self, _event=None):
        self._cancelar()
        if self._ventana is not None:
            try:
                self._ventana.destroy()
            except Exception:
                pass
            self._ventana = None


_TOOLTIPS = {}


def aplicar(widget, texto: str, demora_ms: int = 450) -> Tooltip:
    """Crea o reutiliza el tooltip de un widget (evita cajas superpuestas)."""
    tip = _TOOLTIPS.get(widget)
    if tip is None:
        tip = Tooltip(widget, texto, demora_ms)
        tip.enlazar()
        _TOOLTIPS[widget] = tip
    else:
        tip.actualizar_texto(texto)
    return tip
