"""Propuesta, permiso y resultado de las utilidades de Windows."""
import json
from datetime import datetime
from pathlib import Path
import threading
import time
from tkinter import filedialog

import customtkinter as ctk

from services.confirmaciones import confirmaciones
from services.propuestas import proponer_json
from services.run_context import RunContext, usar
from services import windows_actions as acciones
from utils.workspace import ruta_base
from utils.paths_utils import normalizar_ruta, ruta_peligrosa


class PanelAcciones:
    MODOS = ["Proponer con API", "CMD literal", "Buscar nombre", "Abrir programa",
             "Diagnóstico", "Volumen", "Adaptador de red", "Recordatorio", "Reconectar"]

    def __init__(self, cuadro, modo=None):
        self.cuadro = cuadro
        self.run = None
        self.plan = None
        self.permiso = None
        self.cerrado = False
        self.ultimo_resultado = ""
        self.ventana = cuadro.panel_accion("Acciones de Windows", self.cerrar)
        self.modo = ctk.CTkComboBox(self.ventana, values=self.MODOS, state="readonly",
                                    command=self._cambiar_modo)
        self.modo.set(modo if modo in self.MODOS else self.MODOS[0])
        self.modo.pack(fill="x", padx=12, pady=(12, 4))
        fila = ctk.CTkFrame(self.ventana, fg_color="transparent")
        fila.pack(fill="x", padx=12, pady=4)
        self.carpeta = ctk.StringVar(value=ruta_base())
        ctk.CTkEntry(fila, textvariable=self.carpeta).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(fila, text="Abrir", width=58, command=self.abrir_ruta).pack(side="right", padx=4)
        ctk.CTkButton(fila, text="Carpeta…", width=82, command=self.elegir).pack(side="right", padx=4)
        self.dispositivo = ctk.CTkComboBox(self.ventana, values=[], state="readonly")
        self.solicitud = ctk.CTkEntry(self.ventana)
        self.solicitud.pack(fill="x", padx=12, pady=4)
        self.solicitud.bind("<Return>", lambda _: self.preparar())
        fila = ctk.CTkFrame(self.ventana, fg_color="transparent")
        fila.pack(fill="x", padx=12, pady=4)
        self.preparar_btn = ctk.CTkButton(fila, text="Ejecutar", width=100, command=self.preparar)
        self.preparar_btn.pack(side="left")
        self.detener_btn = ctk.CTkButton(fila, text="Detener", width=72, state="disabled", command=self.parar)
        self.detener_btn.pack(side="right")
        self.estado = ctk.CTkLabel(self.ventana, text="", wraplength=455)
        self.estado.pack(fill="x", padx=12)
        self.salida = ctk.CTkTextbox(self.ventana, height=115, wrap="none", state="disabled")
        self.salida.pack(fill="both", expand=True, padx=12, pady=(3, 8))
        fila_resultado = ctk.CTkFrame(self.ventana, fg_color="transparent")
        fila_resultado.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkButton(fila_resultado, text="Copiar", width=74,
                      command=lambda: cuadro.copiar(self.ultimo_resultado)).pack(side="left")
        self.archivos = ctk.CTkComboBox(fila_resultado, values=[], state="readonly", width=280)
        self.abrir_btn = ctk.CTkButton(fila_resultado, text="Abrir ubicación", state="disabled",
                                      command=self.abrir_ubicacion)
        self.abrir_btn.pack(side="right")
        self._cambiar_modo()

    def _cambiar_modo(self, _=None):
        pistas = {"Proponer con API": "Ej. busca los PDF de octubre en esta carpeta",
                  "CMD literal": "Ej. dir /b", "Buscar nombre": "Parte del nombre",
                  "Abrir programa": "Nombre del programa instalado",
                  "Diagnóstico": ", ".join(acciones.TEMAS), "Volumen": "Nivel de 0 a 100",
                  "Adaptador de red": "activar o desactivar (requiere permisos de administrador)",
                  "Recordatorio": "AAAA-MM-DD HH:MM | qué recordar",
                  "Reconectar": "Usa el adaptador guardado"}
        modo = self.modo.get()
        self.solicitud.configure(placeholder_text=pistas[modo])
        if modo in ("Volumen", "Adaptador de red"):
            try:
                if modo == "Volumen":
                    opciones = list(acciones.dispositivos_salida())
                else:
                    import psutil
                    opciones = list(psutil.net_if_stats())
            except (ImportError, OSError, RuntimeError):
                opciones = [acciones.SALIDA_PREDETERMINADA] if modo == "Volumen" else []
            self.dispositivo.configure(values=opciones)
            self.dispositivo.set(opciones[0] if opciones else "Sin dispositivos disponibles")
            self.dispositivo.pack(fill="x", padx=12, pady=4, before=self.solicitud)
        else:
            self.dispositivo.pack_forget()
        self.plan = None

    def elegir_modo(self, modo, texto):
        self.modo.set(modo)
        self._cambiar_modo()
        self.solicitud.delete(0, "end")
        if texto:
            self.solicitud.insert(0, texto)
        if modo == "Reconectar" or texto:
            self.preparar()
        else:
            self.solicitud.focus_set()

    def elegir(self):
        ruta = filedialog.askdirectory(parent=self.cuadro.ventana, title="Ubicación de la acción")
        if ruta:
            self.carpeta.set(normalizar_ruta(ruta))
            self.plan = None

    def abrir_ruta(self):
        import os
        from tkinter import messagebox
        ruta = normalizar_ruta(self.carpeta.get())
        self.carpeta.set(ruta)
        if not ruta:
            self.estado.configure(text="Escribe una ruta para abrir.")
            return
        if not os.path.exists(ruta):
            self.estado.configure(text=f"No existe la ruta: {ruta}")
            return
        if ruta_peligrosa(ruta):
            if not messagebox.askyesno(
                    "Ruta del sistema",
                    f"Vas a abrir una ruta del sistema:\n{ruta}\n\n¿Continuar?",
                    parent=self.ventana):
                return
        try:
            os.startfile(ruta)
            self.estado.configure(text=f"Abierto: {ruta}")
        except OSError as exc:
            self.estado.configure(text=f"No pude abrir la ruta: {exc}")

    def preparar(self):
        modo, texto, carpeta = self.modo.get(), self.solicitud.get().strip(), normalizar_ruta(self.carpeta.get())
        self.carpeta.set(carpeta)
        if modo != "Reconectar" and not texto:
            self.estado.configure(text="Escribe lo que quieres hacer.")
            return
        self.plan = None
        dispositivo = self.dispositivo.get()
        self._trabajo(carpeta, lambda run: self._propuesta(run, modo, texto, carpeta, dispositivo), self._mostrar_plan,
                      api=modo == "Proponer con API")

    def _propuesta(self, run, modo, texto, carpeta, dispositivo=""):
        config = run.config
        if modo == "Proponer con API":
            programas = [nombre for nombre, _ in acciones.programas_instalados(config).values()]
            ahora = datetime.now().astimezone().isoformat()
            solicitud = texto + f"\nFecha local: {ahora}\nProgramas disponibles: " + ", ".join(programas)[:1800]
            propuesta = proponer_json(run, solicitud, acciones.ESQUEMA)
        elif modo == "Reconectar":
            propuesta = acciones.red_para_restaurar()
            if not propuesta:
                raise ValueError("No hay un adaptador desactivado por ZeraiME para restaurar.")
        elif modo == "Recordatorio":
            fecha, separador, descripcion = texto.partition("|")
            if not separador:
                raise ValueError("Escribe la fecha y el recordatorio separados por |.")
            propuesta = {"accion": "recordatorio",
                         "parametros": {"fecha": fecha.strip(), "descripcion": descripcion.strip()}}
        elif modo == "Volumen":
            propuesta = {"accion": "volumen", "parametros": {"nivel": float(texto), "dispositivo": dispositivo}}
        elif modo == "Adaptador de red":
            if texto.casefold() not in ("activar", "desactivar"):
                raise ValueError("Escribe activar o desactivar.")
            propuesta = {"accion": "red", "parametros": {
                "adaptador": dispositivo, "habilitar": texto.casefold() == "activar"}}
        else:
            mapas = {"CMD literal": ("cmd", "comando"), "Buscar nombre": ("buscar", "nombre"),
                     "Abrir programa": ("abrir", "programa"), "Diagnóstico": ("diagnosticar", "tema")}
            accion, campo = mapas[modo]
            propuesta = {"accion": accion, "parametros": {campo: texto}}
        accion, parametros = acciones.validar(propuesta, carpeta, config)
        return accion, parametros, run.workspace

    def _mostrar_plan(self, plan):
        self.plan = plan
        nombre, parametros, carpeta = plan
        self._mostrar_salida(f"{nombre}\n\n" + json.dumps(parametros, ensure_ascii=False, indent=2))
        self.ejecutar()

    def ejecutar(self):
        if not self.plan:
            return
        accion, p, carpeta = self.plan
        self.plan = None
        def trabajo(run):
            with confirmaciones(lambda nombre, detalles: self.confirmar(run, nombre, detalles)):
                return acciones.ejecutar(accion, p)
        self._trabajo(carpeta, trabajo, self._resultado)

    def confirmar(self, run, nombre, detalles):
        ev, holder = threading.Event(), {"ok": False}

        def abrir():
            if self.cerrado or run.cancel_event.is_set() or self.run is not run:
                ev.set()
                return
            self.estado.configure(text="Esperando tu confirmación")
            self.permiso = self.cuadro.chat._confirmar_permiso_tool(
                nombre, detalles, ev, holder, padre=self.cuadro.ventana)
            avatar = getattr(self.cuadro.root, "avatar", None)
            if avatar and nombre in ("volumen", "buscar", "buscar_web"):
                avatar.gesto("buscar")

        self.cuadro.root._despachar_ui(abrir)
        limite = time.monotonic() + 90
        while not ev.wait(0.1):
            if run.cancel_event.is_set() or time.monotonic() >= limite:
                return False
        return bool(holder["ok"]) and not run.cancel_event.is_set()

    def _trabajo(self, carpeta, tarea, finalizar, api=False):
        if self.run:
            return
        try:
            base = Path(carpeta).resolve(strict=True)
            if not base.is_dir():
                raise ValueError("Selecciona una carpeta válida.")
        except (OSError, ValueError) as exc:
            self.estado.configure(text=str(exc))
            return
        config = {**self.cuadro.config, "modo_api_codigo": api}
        self.run = run = RunContext.crear("accion-windows", base, config)
        self.preparar_btn.configure(state="disabled")
        self.detener_btn.configure(state="normal")
        self.estado.configure(text="Procesando")

        def fin(resultado, error):
            if self.cerrado or self.run is not run:
                return
            self.run = None
            self.preparar_btn.configure(state="normal")
            self.detener_btn.configure(state="disabled")
            if error or run.cancel_event.is_set():
                self.estado.configure(text=error or "Acción detenida")
            else:
                finalizar(resultado)

        def ejecutar():
            try:
                with usar(run):
                    resultado = tarea(run)
                self.cuadro.root._despachar_ui(fin, resultado, "")
            except Exception as exc:
                self.cuadro.root._despachar_ui(fin, None, str(exc))
        threading.Thread(target=ejecutar, daemon=True, name="ZeraiME Windows").start()

    def _mostrar_salida(self, texto):
        self.ultimo_resultado = texto
        self.salida.configure(state="normal")
        self.salida.delete("1.0", "end")
        self.salida.insert("1.0", texto)
        self.salida.configure(state="disabled")

    def _resultado(self, resultado):
        from services.tools.ejecutar import _formatear_resultado
        comando = isinstance(resultado, dict) and ("exit" in resultado or "ok" in resultado)
        if isinstance(resultado, str):
            self._mostrar_salida(resultado)
        elif comando:
            self._mostrar_salida(_formatear_resultado(resultado))
        else:
            self._mostrar_salida(json.dumps(resultado, ensure_ascii=False, indent=2))
        rutas = resultado.get("archivos", []) if isinstance(resultado, dict) else []
        if rutas:
            self.archivos.configure(values=rutas)
            self.archivos.set(rutas[0])
            self.archivos.pack(side="left", padx=5)
        else:
            self.archivos.pack_forget()
        self.abrir_btn.configure(state="normal" if rutas else "disabled")
        fallo = comando and not resultado.get("ok")
        self.estado.configure(text="Consulta el error de ejecución" if fallo else "Acción terminada")
        avatar = getattr(self.cuadro.root, "avatar", None)
        if avatar:
            if isinstance(resultado, dict) and "volumen" in resultado:
                avatar.acompanar("volumen")
            else:
                avatar.gesto("error" if fallo else "exito")

    def abrir_ubicacion(self):
        ruta = self.archivos.get()
        if ruta and not self.run:
            carpeta = str(Path(ruta).parent)
            self._mostrar_plan(("abrir_carpeta", {"carpeta": carpeta}, carpeta))

    def parar(self):
        if self.run:
            self.run.cancel()
        if self.permiso and self.permiso.winfo_exists():
            self.permiso.destroy()

    def cerrar(self):
        self.parar()
        self.cerrado = True
        self.cuadro.acciones = None
        self.ventana.destroy()
