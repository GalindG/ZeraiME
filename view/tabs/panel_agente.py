"""Panel lateral del agente (estilo opencode / Claude Code).

Va FIJO a la derecha dentro del área del chat: nunca se mueve con el scroll
de la conversación, así el pensamiento y las etapas no "se quedan atrás".

Muestra:
  💭 burbuja de pensamiento   — lo que el modelo va razonando (en su lugar)
  📋 etapas                   — checklist del plan: ✓ hecha / ◌ activa / ○ pendiente
  ⚙ actividad                 — tools con su resultado y verificaciones
  ✍️ código en vivo           — append incremental (sin parpadeo)
  📄 archivos                 — tarjetas con Abrir / Abrir carpeta

Todo se mueve con UN solo `after` (~8 fps) y solo mientras hay generación.
El worker NUNCA toca widgets: chat_tab marshalea eventos por cola y llama a
``agregar_evento``. Mantiene la API de la antigua BurbujaTraza
(agregar_evento / actualizar_stream / finalizar / detener_animaciones).
"""

import os
import subprocess
import time

import customtkinter as ctk

from model.code_editor import extraer_bloque_incompleto

# Paleta oficial del tema (idéntica a agent_trace, no inventar colores).
FONDO = "#1C1626"
FONDO_SUAVE = "#241D31"
BORDE = "#3A2C4E"
ROSA = "#F4A9CF"
TEXTO = "#EFE8F6"
TENUE = "#A79BB8"
VERDE = "#3CB371"
ROJO = "#B94A48"
AMBAR = "#E0B84B"
MORADO = "#AC8FE8"
CODE_BG = "#1A1424"

_SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_FASES = ("◐", "◓", "◑", "◒")

ANCHO_PANEL = 330
MAX_FILAS_ACTIVIDAD = 40


class PanelAgente(ctk.CTkFrame):
    """Panel estático del agente, a la derecha del chat."""

    def __init__(self, master, on_detener=None, on_cerrar=None):
        super().__init__(master, fg_color=FONDO, corner_radius=14,
                         border_width=1, border_color=BORDE, width=ANCHO_PANEL)
        self.pack_propagate(False)
        self._on_detener = on_detener
        self._on_cerrar = on_cerrar
        self._inicio = time.time()
        self._spin = 0
        self._fase = 0
        self._activo = False
        self._job = None
        self._colapsado = False
        self._filas_tool = {}
        self._etapas = []          # [{"texto", "hecho", "fila", "icono"}]
        self._archivos_vistos = set()
        self._codigo_pintado = ""
        self._chars_stream = 0
        self._ultimo_codigo_ts = 0.0
        self._mostrar_razonamiento = True
        self._chars_reasoning = 0

        self._construir()

    # ------------------------------------------------------------ construcción

    def _construir(self):
        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=12, pady=(10, 6))

        self.lbl_titulo = ctk.CTkLabel(
            cab, text="🛠️ Agente Zerai",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=ROSA)
        self.lbl_titulo.pack(side="left")

        self.lbl_tiempo = ctk.CTkLabel(
            cab, text="", font=ctk.CTkFont(size=11), text_color=TENUE)
        self.lbl_tiempo.pack(side="right")

        if self._on_detener is not None:
            ctk.CTkButton(
                cab, text="⏹", width=24, height=20, corner_radius=5,
                fg_color="transparent", border_width=1, border_color=BORDE,
                text_color=TENUE, hover_color=BORDE,
                command=self._on_detener).pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            cab, text="▾", width=24, height=20, corner_radius=5,
            fg_color="transparent", border_width=1, border_color=BORDE,
            text_color=TENUE, hover_color=BORDE,
            command=self._alternar_colapso).pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            cab, text="🔍", width=24, height=20, corner_radius=5,
            fg_color="transparent", border_width=1, border_color=BORDE,
            text_color=TENUE, hover_color=BORDE,
            command=self._alternar_razonamiento).pack(side="right", padx=(4, 0))

        self.lbl_estado = ctk.CTkLabel(
            self, text="⏸ detenido", font=ctk.CTkFont(size=11), text_color=TENUE,
            anchor="w")
        self.lbl_estado.pack(fill="x", padx=14)

        # Cuerpo scrolleable propio (independiente del scroll del chat).
        self.cuerpo = ctk.CTkScrollableFrame(self, fg_color=FONDO)
        self.cuerpo.pack(fill="both", expand=True, padx=8, pady=(4, 10))

        # 💭 Burbuja de pensamiento
        self.burbuja_pensamiento = ctk.CTkFrame(
            self.cuerpo, fg_color=FONDO_SUAVE, corner_radius=12,
            border_width=1, border_color=BORDE)
        self.burbuja_pensamiento.pack(fill="x", padx=2, pady=(2, 6))
        self.lbl_pensamiento_titulo = ctk.CTkLabel(
            self.burbuja_pensamiento, text="💭 Contexto",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=MORADO,
            anchor="w")
        self.lbl_pensamiento_titulo.pack(fill="x", padx=10, pady=(6, 0))
        self.lbl_pensamiento = ctk.CTkLabel(
            self.burbuja_pensamiento, text="",
            font=ctk.CTkFont(size=11), text_color=TENUE,
            anchor="w", justify="left", wraplength=ANCHO_PANEL - 60)
        self.lbl_pensamiento.pack(fill="x", padx=10, pady=(2, 8))

        # 📋 Etapas
        self.marco_etapas = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.lbl_etapas_titulo = ctk.CTkLabel(
            self.marco_etapas, text="📋 ETAPAS",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=ROSA,
            anchor="w")
        self.lbl_etapas_titulo.pack(fill="x", padx=4, pady=(2, 2))
        self.filas_etapas = ctk.CTkFrame(self.marco_etapas, fg_color="transparent")
        self.filas_etapas.pack(fill="x")

        # ⚙ Actividad
        self.marco_actividad = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.lbl_actividad_titulo = ctk.CTkLabel(
            self.marco_actividad, text="⚙ ACTIVIDAD",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=ROSA,
            anchor="w")
        self.lbl_actividad_titulo.pack(fill="x", padx=4, pady=(8, 2))
        self.filas_actividad = ctk.CTkFrame(self.marco_actividad,
                                            fg_color="transparent")
        self.filas_actividad.pack(fill="x")

        # ✍️ Código en vivo (oculto hasta que hay código)
        self.panel_codigo = ctk.CTkFrame(self.cuerpo, fg_color=CODE_BG,
                                         corner_radius=8)
        self.lbl_codigo = ctk.CTkLabel(
            self.panel_codigo, text="", font=ctk.CTkFont(size=10),
            text_color=TENUE, anchor="w")
        self.lbl_codigo.pack(fill="x", padx=10, pady=(6, 2))
        self.txt_codigo = ctk.CTkTextbox(
            self.panel_codigo, height=150, wrap="none",
            font=ctk.CTkFont(family="Consolas", size=11), fg_color=CODE_BG,
            text_color=TEXTO)
        self.txt_codigo.pack(fill="x", padx=8, pady=(0, 8))
        self.txt_codigo.configure(state="disabled")

        # 📄 Archivos
        self.marco_archivos = ctk.CTkFrame(self.cuerpo, fg_color="transparent")
        self.lbl_archivos_titulo = ctk.CTkLabel(
            self.marco_archivos, text="📄 ARCHIVOS",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=ROSA,
            anchor="w")
        self.lbl_archivos_titulo.pack(fill="x", padx=4, pady=(8, 2))
        self.filas_archivos = ctk.CTkFrame(self.marco_archivos,
                                           fg_color="transparent")
        self.filas_archivos.pack(fill="x")

    # ------------------------------------------------------------------ ciclo

    def reiniciar(self):
        """Limpia el panel para una nueva generación y lo deja activo."""
        self._inicio = time.time()
        self._activo = True
        self._filas_tool = {}
        self._etapas = []
        self._archivos_vistos = set()
        self._codigo_pintado = ""
        self._chars_stream = 0
        self._chars_reasoning = 0
        try:
            for cont in (self.filas_etapas, self.filas_actividad,
                         self.filas_archivos):
                for w in cont.winfo_children():
                    w.destroy()
            self.marco_etapas.pack_forget()
            self.marco_actividad.pack_forget()
            self.marco_archivos.pack_forget()
            self.panel_codigo.pack_forget()
            self.lbl_pensamiento.configure(text="")
            self.lbl_pensamiento_titulo.configure(text="💭 Pensando…")
            self.lbl_estado.configure(text="")
            self.txt_codigo.configure(state="normal")
            self.txt_codigo.delete("1.0", "end")
            self.txt_codigo.configure(state="disabled")
        except Exception:
            pass
        self._iniciar_tick()

    def cargar_contexto(self, plan_items=None, pensamiento: str = ""):
        """Repinta el plan/último pensamiento sin reanudar la generación."""
        try:
            if plan_items:
                self._pintar_etapas(list(plan_items))
            if pensamiento:
                texto = " ".join(str(pensamiento or "").split())
                if texto:
                    self.lbl_pensamiento.configure(
                        text=("Contexto: " + texto)[:420])
            if plan_items or pensamiento:
                self.lbl_pensamiento_titulo.configure(
                    text="Contexto de la sesión.")
            else:
                self.lbl_pensamiento_titulo.configure(text="💭 Contexto")
                self.lbl_pensamiento.configure(text="")
            self.detener_animaciones("⏸ detenido")
        except Exception:
            pass

    def _iniciar_tick(self):
        if self._job is None:
            try:
                self._job = self.after(120, self._tick)
            except Exception:
                self._job = None

    def _tick(self):
        """Único bucle de animación: spinner de cabecera + etapa activa."""
        self._job = None
        try:
            if not self.winfo_exists():
                return
            if self._activo:
                self._spin = (self._spin + 1) % len(_SPINNER)
                self._fase = (self._fase + 1) % len(_FASES)
                seg = int(time.time() - self._inicio)
                if self._chars_reasoning:
                    self.lbl_estado.configure(
                        text=f"🧠 razonando… {self._chars_reasoning} car")
                else:
                    self.lbl_estado.configure(
                        text=f"{_SPINNER[self._spin]} trabajando…")
                self.lbl_tiempo.configure(text=f"⏱ {seg}s")
                # spinner solo en la primera etapa pendiente
                for i, et in enumerate(self._etapas):
                    activo = not et["hecho"] and all(
                        e["hecho"] for e in self._etapas[:i])
                    if activo:
                        et["icono"].configure(text=_FASES[self._fase],
                                              text_color=AMBAR)
                        break
                self._job = self.after(120, self._tick)
        except Exception:
            self._job = None

    def detener_animaciones(self, texto="✔ listo"):
        self._activo = False
        job = self._job
        self._job = None
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        try:
            self.lbl_estado.configure(text=texto)
            self.lbl_tiempo.configure(text="")
            for et in self._etapas:
                if not et["hecho"]:
                    et["icono"].configure(text="○", text_color=TENUE)
        except Exception:
            pass

    def _alternar_colapso(self):
        self._colapsado = not self._colapsado
        try:
            if self._colapsado:
                self.cuerpo.pack_forget()
            else:
                self.cuerpo.pack(fill="both", expand=True, padx=8, pady=(4, 10))
        except Exception:
            pass

    def _alternar_razonamiento(self):
        """Muestra/oculta la cadena de pensamiento en vivo."""
        self._mostrar_razonamiento = not self._mostrar_razonamiento
        try:
            if self._mostrar_razonamiento:
                self.lbl_pensamiento_titulo.configure(text="💭 Razonando…")
            else:
                self.lbl_pensamiento_titulo.configure(
                    text="💭 Razonamiento (oculto)")
                self.lbl_pensamiento.configure(text="")
        except Exception:
            pass

    def actualizar_pensamiento(self, texto_crudo: str):
        """Muestra en vivo el razonamiento/lo que va pensando el modelo."""
        if not self._mostrar_razonamiento:
            return
        try:
            txt = " ".join((texto_crudo or "").split())
            if not txt:
                return
            self._chars_reasoning = len(texto_crudo or "")
            if not self._activo:
                self._activo = True
                self._iniciar_tick()
            self.lbl_pensamiento_titulo.configure(text="💭 Razonando…")
            self.lbl_pensamiento.configure(text="…" + txt[-600:])
        except Exception:
            pass

    # ----------------------------------------------------------------- filas

    def _fila_actividad(self, texto, color=TEXTO, clave=None):
        try:
            if not self.marco_actividad.winfo_manager():
                self.marco_actividad.pack(fill="x", padx=2)
            lbl = ctk.CTkLabel(
                self.filas_actividad, text=texto, font=ctk.CTkFont(size=11),
                text_color=color, anchor="w", justify="left",
                wraplength=ANCHO_PANEL - 56)
            lbl.pack(fill="x", pady=1)
            if clave:
                self._filas_tool[clave] = lbl
            # poda: no acumular filas infinitas
            hijos = self.filas_actividad.winfo_children()
            if len(hijos) > MAX_FILAS_ACTIVIDAD:
                for w in hijos[:len(hijos) - MAX_FILAS_ACTIVIDAD]:
                    w.destroy()
            return lbl
        except Exception:
            return None

    def _pintar_etapas(self, items):
        """(Re)construye el checklist de etapas a partir del plan."""
        try:
            for w in self.filas_etapas.winfo_children():
                w.destroy()
            self._etapas = []
            if not items:
                self.marco_etapas.pack_forget()
                return
            if not self.marco_etapas.winfo_manager():
                # etapas arriba de todo (antes de actividad)
                if self.marco_actividad.winfo_manager():
                    self.marco_etapas.pack(fill="x", padx=2,
                                           before=self.marco_actividad)
                else:
                    self.marco_etapas.pack(fill="x", padx=2)
            for i, it in enumerate(items):
                hecho = bool(it.get("hecho"))
                fila = ctk.CTkFrame(self.filas_etapas, fg_color="transparent")
                fila.pack(fill="x", pady=1)
                icono = ctk.CTkLabel(
                    fila, text="✓" if hecho else "○", width=16,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    text_color=VERDE if hecho else TENUE)
                icono.pack(side="left", padx=(2, 4))
                txt = ctk.CTkLabel(
                    fila, text=f"{i + 1}. {it.get('texto', '')}",
                    font=ctk.CTkFont(size=11),
                    text_color=TENUE if hecho else TEXTO,
                    anchor="w", justify="left", wraplength=ANCHO_PANEL - 80)
                txt.pack(side="left", fill="x", expand=True)
                self._etapas.append({"texto": it.get("texto", ""),
                                     "hecho": hecho, "icono": icono,
                                     "label": txt})
        except Exception:
            pass

    def _agregar_archivo(self, nombre, accion=""):
        if not nombre or nombre in self._archivos_vistos:
            return
        self._archivos_vistos.add(nombre)
        try:
            if not self.marco_archivos.winfo_manager():
                self.marco_archivos.pack(fill="x", padx=2)
            tarjeta = ctk.CTkFrame(self.filas_archivos, fg_color=FONDO_SUAVE,
                                   corner_radius=8, border_width=1,
                                   border_color=BORDE)
            tarjeta.pack(fill="x", pady=2)
            verbo = {"crear": "creado", "editar": "editado",
                     "agregar": "actualizado", "mover": "movido",
                     "renombrar": "renombrado", "mkdir": "carpeta creada"
                     }.get(accion, accion or "listo")
            ctk.CTkLabel(
                tarjeta, text=f"📄 {nombre}\n{verbo}",
                font=ctk.CTkFont(size=11), text_color=TEXTO,
                anchor="w", justify="left").pack(fill="x", padx=8, pady=(6, 2))
            fila_btn = ctk.CTkFrame(tarjeta, fg_color="transparent")
            fila_btn.pack(fill="x", padx=6, pady=(0, 6))
            ctk.CTkButton(
                fila_btn, text="📂 Abrir", height=22, corner_radius=6,
                font=ctk.CTkFont(size=10), fg_color=BORDE, hover_color="#4A3A62",
                text_color=TEXTO,
                command=lambda n=nombre: self._abrir_archivo(n)).pack(
                    side="left", padx=2)
            ctk.CTkButton(
                fila_btn, text="🗀 Carpeta", height=22, corner_radius=6,
                font=ctk.CTkFont(size=10), fg_color="transparent",
                border_width=1, border_color=BORDE, hover_color=BORDE,
                text_color=TENUE,
                command=lambda n=nombre: self._abrir_carpeta(n)).pack(
                    side="left", padx=2)
        except Exception:
            pass

    # ------------------------------------------------------------- acciones

    @staticmethod
    def _resolver(nombre):
        try:
            from utils.workspace import resolver_seguro
            ruta, _base = resolver_seguro(nombre)
            return ruta
        except Exception:
            return None

    def _abrir_archivo(self, nombre):
        ruta = self._resolver(nombre)
        if ruta and os.path.exists(ruta):
            try:
                os.startfile(ruta)  # nosec: ruta validada dentro del sandbox
            except OSError:
                pass

    def _abrir_carpeta(self, nombre):
        ruta = self._resolver(nombre)
        if ruta and os.path.exists(ruta):
            try:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(ruta)])
            except OSError:
                pass
        elif ruta:
            carpeta = os.path.dirname(ruta)
            if os.path.isdir(carpeta):
                try:
                    os.startfile(carpeta)  # nosec
                except OSError:
                    pass

    # --------------------------------------------------------------- eventos

    def agregar_evento(self, ev: dict):
        tipo = (ev or {}).get("tipo", "")
        try:
            self._agregar(tipo, ev)
        except Exception:
            pass

    def _agregar(self, tipo, ev):
        if tipo == "pensamiento":
            txt = " ".join((ev.get("texto") or "").split())
            if txt:
                if not self._activo:
                    self._activo = True
                    self._iniciar_tick()
                self.lbl_pensamiento.configure(text=txt[:400])
        elif tipo == "plan":
            self._pintar_etapas(ev.get("items") or [])
        elif tipo == "tool_inicio":
            nombre = ev.get("nombre", "?")
            params = ev.get("params") or {}
            detalle = ""
            for k in ("nombre", "archivo", "consulta", "patron", "url"):
                if params.get(k):
                    detalle = str(params[k])[:36]
                    break
            clave = f"{ev.get('paso')}:{nombre}:{detalle}"
            self._fila_actividad(
                f"🔧 {nombre}({detalle}) ⏳" if detalle else f"🔧 {nombre} ⏳",
                AMBAR, clave=clave)
        elif tipo == "tool_fin":
            marca = "✅" if ev.get("ok") else "❌"
            color = VERDE if ev.get("ok") else ROJO
            seg = ev.get("segundos", 0)
            fila = None
            for k in list(self._filas_tool.keys()):
                if k.split(":", 2)[1] == ev.get("nombre"):
                    fila = self._filas_tool.pop(k, None)
            resultado = " ".join((ev.get("resultado") or "").split())[:160]
            if fila is not None:
                try:
                    fila.configure(text=f"🔧 {fila.cget('text').split(' ⏳')[0].replace('🔧 ', '')} {marca} {seg}s",
                                   text_color=color)
                except Exception:
                    pass
            if not ev.get("ok") or resultado.lower().startswith("error"):
                self._fila_actividad(f"   ↳ {resultado}", ROJO if not ev.get("ok") else TENUE)
        elif tipo == "diff":
            lineas = ev.get("lineas") or []
            mas = sum(1 for l in lineas if l.startswith("+"))
            menos = sum(1 for l in lineas if l.startswith("-"))
            self._fila_actividad(f"✏️ {ev.get('archivo', '')}  +{mas} −{menos}",
                                 MORADO)
        elif tipo == "archivo":
            self._agregar_archivo(ev.get("nombre", ""), ev.get("accion", ""))
        elif tipo == "verificacion":
            marca = "✅" if ev.get("ok") else "❌"
            color = VERDE if ev.get("ok") else ROJO
            detalle = " ".join((ev.get("detalle") or "").split())[:160]
            icono = "🩺"
            bajo = detalle.lower()
            if "node" in bajo or "ejecución simulada" in bajo:
                icono = "🧪"   # verificación REAL (ejecución con Node)
            elif "python corrigió" in bajo or "python unió" in bajo:
                icono = "🛡️"  # asistencia automática de Python
            self._fila_actividad(f"{icono} {marca} {detalle}", color)
        elif tipo == "iteracion":
            n = ev.get("numero")
            if n:
                try:
                    self.lbl_titulo.configure(text=f"🛠️ Agente Zerai · paso {n}")
                except Exception:
                    pass
        elif tipo == "contexto":
            self._fila_actividad("🧭 contexto reinyectado", MORADO)
        elif tipo == "aviso":
            texto_aviso = str(ev.get("texto", ""))
            if texto_aviso.startswith("Python"):
                # Asistencia automática de Python (autocorrecciones, ensamblado
                # de archivos, canvas): sección visual propia, en morado.
                self._fila_actividad(f"🛡️ {texto_aviso}", MORADO)
            else:
                self._fila_actividad(f"🔁 {texto_aviso}", AMBAR)
        elif tipo == "fase":
            txt = (ev.get("texto") or "").strip()
            if txt:
                self._fila_actividad(txt, TENUE)
        elif tipo == "fin":
            self.detener_animaciones()

    # ------------------------------------------------- panel de código en vivo

    def actualizar_stream(self, texto_crudo: str):
        """Pinta el código en vivo con append incremental (sin parpadeo)."""
        try:
            info = extraer_bloque_incompleto(texto_crudo or "")
            if not info:
                return
            _antes, lenguaje, codigo, _ = info
            self._chars_stream = len(texto_crudo or "")
            ahora = time.time()
            if ahora - self._ultimo_codigo_ts < 0.08:
                # throttled: guarda el último para pintar en el siguiente tick
                self._codigo_pendiente = codigo
                return
            self._ultimo_codigo_ts = ahora
            self._codigo_pendiente = None
            lineas = codigo.count("\n") + 1
            seg = max(0.001, ahora - self._inicio)
            tok_s = int((self._chars_stream / 4) / seg)
            lang = lenguaje or "código"
            self.lbl_codigo.configure(
                text=f"✍️ escribiendo… · {lang} · {lineas} líneas · {tok_s} tok/s ▌")
            self._pintar_codigo_incremental(codigo)
            if not self.panel_codigo.winfo_manager() and not self._colapsado:
                self.panel_codigo.pack(fill="x", padx=2, pady=(6, 2))
        except Exception:
            pass

    def _pintar_codigo_incremental(self, codigo: str):
        """Append-only cuando el nuevo texto extiende al anterior."""
        try:
            anterior = self._codigo_pintado
            self.txt_codigo.configure(state="normal")
            if codigo.startswith(anterior) and anterior:
                self.txt_codigo.insert("end", codigo[len(anterior):])
            elif not anterior:
                self.txt_codigo.insert("end", codigo)
            else:
                # reescritura (edición): repintado completo, poco frecuente
                prefijo = os.path.commonprefix([anterior, codigo])
                linea = prefijo.count("\n")
                col = len(prefijo) - (prefijo.rfind("\n") + 1)
                self.txt_codigo.delete(f"1.0 + {linea} lines + {col} chars",
                                       "end")
                self.txt_codigo.insert("end", codigo[len(prefijo):])
            self.txt_codigo.see("end")
            self.txt_codigo.configure(state="disabled")
            self._codigo_pintado = codigo
        except Exception:
            try:
                self.txt_codigo.configure(state="disabled")
            except Exception:
                pass

    def finalizar(self, texto_final: str = None):
        try:
            if texto_final:
                info = extraer_bloque_incompleto(texto_final)
                if info:
                    _antes, lenguaje, codigo, _ = info
                    self.lbl_codigo.configure(
                        text=f"⚠️ código incompleto · {lenguaje or 'código'}")
                    self._codigo_pintado = ""
                    self.txt_codigo.configure(state="normal")
                    self.txt_codigo.delete("1.0", "end")
                    self.txt_codigo.configure(state="disabled")
                    self._pintar_codigo_incremental(codigo)
            if self._activo:
                self.lbl_pensamiento_titulo.configure(text="💭 Razonamiento")
        except Exception:
            pass
        self.detener_animaciones()
