"""Burbuja de traza del agente, DENTRO del chat (estilo Claude Code).

Todo se mueve con UN solo `after` (~10 fps). El worker NUNCA toca widgets:
chat_tab marshalea los eventos al hilo UI y llama a ``agregar_evento``.
Incluye el panel de código en vivo (cursor, líneas, tok/s) para que el
usuario VEA escribirse el código dentro del chat.
"""

import time

import customtkinter as ctk

from model.code_editor import extraer_bloque_incompleto

# Paleta oficial (no inventar colores).
FONDO = "#1C1626"
BORDE = "#3A2C4E"
BORDE_ACTIVO = "#F4A9CF"
ROSA = "#F4A9CF"
TEXTO = "#EFE8F6"
TENUE = "#A79BB8"
VERDE = "#3CB371"
ROJO = "#B94A48"
AMBAR = "#E0B84B"
MORADO = "#AC8FE8"
CODE_BG = "#1A1424"
DIFF_BG_ADD = "#1E3A2A"
DIFF_FG_ADD = "#8FE0AE"
DIFF_BG_DEL = "#3A2020"
DIFF_FG_DEL = "#E89A9A"

_SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class BurbujaTraza(ctk.CTkFrame):
    def __init__(self, master, on_detener=None):
        super().__init__(master, fg_color=FONDO, corner_radius=14,
                         border_width=1, border_color=BORDE)
        self._on_detener = on_detener
        self._inicio = time.time()
        self._paso = 0
        self._spin = 0
        self._colapsado = False
        self._job = None
        self._respiro = False
        self._tool_actual = {}
        self._lineas_pintadas = 0
        self._chars_stream = 0
        self._ultimo_pintado = 0.0

        # Header
        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=12, pady=(8, 4))

        self.lbl_titulo = ctk.CTkLabel(
            cab, text="🛠️ Agente Zerai · paso 1",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=ROSA)
        self.lbl_titulo.pack(side="left")

        self.lbl_estado = ctk.CTkLabel(
            cab, text="", font=ctk.CTkFont(size=11), text_color=TENUE)
        self.lbl_estado.pack(side="left", padx=(8, 0))

        self.lbl_tiempo = ctk.CTkLabel(
            cab, text="⏱ 0.0s", font=ctk.CTkFont(size=11), text_color=TENUE)
        self.lbl_tiempo.pack(side="right")

        ctk.CTkButton(
            cab, text="▾", width=22, height=18, corner_radius=4,
            fg_color="transparent", border_width=1, border_color=BORDE,
            text_color=TENUE, hover_color=BORDE,
            command=self._alternar_colapso).pack(side="right", padx=(4, 0))

        if on_detener is not None:
            ctk.CTkButton(
                cab, text="⏹", width=22, height=18, corner_radius=4,
                fg_color="transparent", border_width=1, border_color=BORDE,
                text_color=TENUE, hover_color=BORDE,
                command=on_detener).pack(side="right", padx=(4, 0))

        # Contenido (filas)
        self.contenido = ctk.CTkFrame(self, fg_color="transparent")
        self.contenido.pack(fill="x", padx=8, pady=(0, 4))

        # Panel de código en vivo
        self.panel = ctk.CTkFrame(self, fg_color=CODE_BG, corner_radius=8)
        self.lbl_codigo = ctk.CTkLabel(
            self.panel, text="", font=ctk.CTkFont(size=10), text_color=TENUE,
            anchor="w")
        self.lbl_codigo.pack(fill="x", padx=10, pady=(6, 2))
        self.txt_codigo = ctk.CTkTextbox(
            self.panel, height=120, wrap="none",
            font=ctk.CTkFont(family="Consolas", size=11), fg_color=CODE_BG,
            text_color=TEXTO)
        self.txt_codigo.pack(fill="x", padx=8, pady=(0, 8))
        self.txt_codigo.configure(state="disabled")
        self.panel.pack_forget()   # oculto hasta que haya código

        self._tick()

    # ------------------------------------------------------------- animación

    def _tick(self):
        try:
            if not self.winfo_exists():
                return
            self._spin = (self._spin + 1) % len(_SPINNER)
            self.lbl_estado.configure(text=f"{_SPINNER[self._spin]} trabajando…")
            self.lbl_tiempo.configure(text=f"⏱ {time.time() - self._inicio:.1f}s")
            self._respiro = not self._respiro
            self.configure(border_color=BORDE_ACTIVO if self._respiro else BORDE)
            self._job = self.after(100, self._tick)
        except Exception:
            self._job = None

    def detener_animaciones(self):
        job = getattr(self, "_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
            self._job = None
        try:
            self.configure(border_color=BORDE)
            self.lbl_estado.configure(text="✔ listo")
        except Exception:
            pass

    def _alternar_colapso(self):
        self._colapsado = not self._colapsado
        try:
            if self._colapsado:
                self.contenido.pack_forget()
                self.panel.pack_forget()
            else:
                self.contenido.pack(fill="x", padx=8, pady=(0, 4))
                if self._lineas_pintadas:
                    self.panel.pack(fill="x", padx=10, pady=(0, 8))
        except Exception:
            pass

    # --------------------------------------------------------------- filas

    def _fila(self, texto: str, color: str = TEXTO):
        lbl = ctk.CTkLabel(
            self.contenido, text=texto, font=ctk.CTkFont(size=11),
            text_color=color, anchor="w", justify="left", wraplength=760)
        lbl.pack(fill="x", pady=1)
        return lbl

    def _fila_mono(self, texto: str, color: str = TEXTO):
        lbl = ctk.CTkLabel(
            self.contenido, text=texto, font=ctk.CTkFont(family="Consolas", size=11),
            text_color=color, anchor="w", justify="left", wraplength=760)
        lbl.pack(fill="x", pady=1)
        return lbl

    def agregar_evento(self, ev: dict):
        tipo = (ev or {}).get("tipo", "")
        try:
            self._agregar(tipo, ev)
        except Exception:
            pass

    def _agregar(self, tipo, ev):
        if tipo == "pensamiento":
            txt = (ev.get("texto") or "").strip()
            if txt:
                self._fila("🧠 " + txt.replace("\n", " ")[:400], TENUE)
        elif tipo == "tool_inicio":
            self._paso = max(self._paso, ev.get("paso", self._paso))
            args = ", ".join(f"{k}={str(v)[:40]}"
                             for k, v in (ev.get("params") or {}).items())
            lbl = self._fila(f"🔧 {ev.get('nombre')}({args})  ⏳", AMBAR)
            self._tool_actual[ev.get("nombre")] = lbl
        elif tipo == "tool_fin":
            lbl = self._tool_actual.pop(ev.get("nombre"), None)
            marca = "✅" if ev.get("ok") else "❌"
            color = VERDE if ev.get("ok") else ROJO
            txt = (ev.get("resultado") or "").replace("\n", " ")
            if lbl is not None:
                try:
                    lbl.configure(
                        text=f"🔧 {ev.get('nombre')}  {marca} "
                             f"({ev.get('segundos', 0)}s)",
                        text_color=color)
                except Exception:
                    pass
            self._fila(f"   ↳ {txt[:200]}", TENUE)
        elif tipo == "diff":
            self._fila(f"✏️ {ev.get('archivo', '')}", MORADO)
            for linea in (ev.get("lineas") or [])[:40]:
                pref = linea[:2]
                if pref == "+ ":
                    self._fila_mono(linea, DIFF_FG_ADD)
                elif pref == "- ":
                    self._fila_mono(linea, DIFF_FG_DEL)
                else:
                    self._fila_mono(linea, TENUE)
        elif tipo == "verificacion":
            marca = "✅" if ev.get("ok") else "❌"
            color = VERDE if ev.get("ok") else ROJO
            self._fila(f"🩺 {marca} {(ev.get('detalle') or '')[:200]}", color)
        elif tipo == "iteracion":
            self._fila(f"🔁 Iteración {ev.get('numero')} — "
                       f"{(ev.get('detalle') or '')[:160]}", AMBAR)
        elif tipo == "plan":
            self._fila("📋 Plan:", ROSA)
            for it in (ev.get("items") or []):
                marca = "x" if it.get("hecho") else " "
                self._fila_mono(f"   [{marca}] {it.get('texto')}", TEXTO)
        elif tipo == "fase":
            txt = (ev.get("texto") or "").strip()
            if txt:
                self._fila(txt, TENUE)
        elif tipo == "contexto":
            self._fila("🧭 Contexto reinyectado", MORADO)
        elif tipo == "aviso":
            self._fila(f"🔁 {ev.get('texto', '')}", AMBAR)
        elif tipo == "fin":
            self.detener_animaciones()

    # ------------------------------------------------ panel de código en vivo

    def actualizar_stream(self, texto_crudo: str):
        """Pinta el código en vivo a partir del snapshot crudo del stream."""
        try:
            info = extraer_bloque_incompleto(texto_crudo or "")
            if not info:
                return
            _antes, lenguaje, codigo, _ = info
            self._chars_stream = len(texto_crudo or "")
            lineas = codigo.count("\n") + 1
            seg = max(0.001, time.time() - self._inicio)
            tok_s = int((self._chars_stream / 4) / seg)
            lang = lenguaje or "código"
            self.lbl_codigo.configure(
                text=f"✍️ escribiendo… · {lang} · {lineas} líneas · {tok_s} tok/s")
            self._pintar_codigo(codigo + " ▌")
            if not self.panel.winfo_manager() and not self._colapsado:
                self.panel.pack(fill="x", padx=10, pady=(0, 8))
        except Exception:
            pass

    def finalizar(self, texto_final: str):
        try:
            info = extraer_bloque_incompleto(texto_final or "")
            if info:
                _antes, lenguaje, codigo, _ = info
                self.lbl_codigo.configure(
                    text=f"⚠️ código incompleto · {lenguaje or 'código'}")
                self._pintar_codigo(codigo)
        except Exception:
            pass
        self.detener_animaciones()

    def _pintar_codigo(self, texto: str):
        # Throttle: pinta como mucho ~10 veces/s.
        ahora = time.time()
        if ahora - self._ultimo_pintado < 0.08:
            return
        self._ultimo_pintado = ahora
        try:
            self.txt_codigo.configure(state="normal")
            self.txt_codigo.delete("1.0", "end")
            self.txt_codigo.insert("1.0", texto)
            self.txt_codigo.see("end")
            self.txt_codigo.configure(state="disabled")
            self._lineas_pintadas = texto.count("\n") + 1
        except Exception:
            pass
