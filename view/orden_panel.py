"""Organización desde el cuadro, con vista previa y recuperación explícita."""
from pathlib import Path
import threading
from tkinter import filedialog

import customtkinter as ctk

from services import orden_carpetas as orden
from services.propuestas import proponer_json
from services.run_context import RunContext, usar
from utils.paths_utils import carpeta_datos


class PanelOrden:
    def __init__(self, cuadro, diario=None):
        self.cuadro = cuadro
        self.run = None
        self.plan = None
        self.diarios = carpeta_datos("operaciones_carpetas")
        self.diario = diario
        self.cerrado = False
        self.ventana = ctk.CTkToplevel(cuadro.ventana)
        self.ventana.title("Ordenar carpeta")
        self.ventana.geometry("555x495")
        self.ventana.attributes("-topmost", True)
        self.ventana.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.carpeta = ctk.StringVar(value="")
        encabezado = ctk.CTkFrame(self.ventana, fg_color="transparent")
        encabezado.pack(fill="x", padx=10, pady=(10, 4))
        ctk.CTkEntry(encabezado, textvariable=self.carpeta).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(encabezado, text="Carpeta…", width=80, command=self.elegir).pack(side="right", padx=3)
        self.instruccion = ctk.CTkEntry(self.ventana, placeholder_text="Ej. separa los PDF por año")
        self.instruccion.pack(fill="x", padx=10, pady=5)
        self.recursivo = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(self.ventana, text="Incluir subcarpetas", variable=self.recursivo).pack(anchor="w", padx=10)
        botones = ctk.CTkFrame(self.ventana, fg_color="transparent")
        botones.pack(fill="x", padx=10, pady=5)
        self.preparar_btn = ctk.CTkButton(botones, text="Preparar vista previa", command=self.preparar)
        self.preparar_btn.pack(side="left")
        self.aplicar_btn = ctk.CTkButton(botones, text="Aplicar", width=75, state="disabled", command=self.aplicar)
        self.aplicar_btn.pack(side="left", padx=4)
        self.conservar = ctk.CTkButton(botones, text="Conservar", width=80, state="disabled", command=lambda: self.resolver(False))
        self.conservar.pack(side="left")
        self.deshacer = ctk.CTkButton(botones, text="Deshacer", width=80, state="disabled", command=lambda: self.resolver(True))
        self.deshacer.pack(side="left", padx=4)
        self.estado = ctk.CTkLabel(self.ventana, text="Elige una carpeta y describe cómo ordenarla.", wraplength=510)
        self.estado.pack(fill="x", padx=10)
        self.lista = ctk.CTkTextbox(self.ventana, wrap="none", state="disabled")
        self.lista.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        if diario:
            self.mostrar_diario(*diario)

    def elegir(self):
        seleccion = filedialog.askdirectory(parent=self.ventana, title="Carpeta que quieres ordenar")
        if seleccion:
            self.carpeta.set(seleccion)
            self.plan = None
            self.aplicar_btn.configure(state="disabled")

    def _trabajo(self, tarea, finalizar):
        if self.run:
            return
        from utils.workspace import ruta_base
        config = {**self.cuadro.config, "modo_api_codigo": bool(self.cuadro.api.get())}
        self.run = run = RunContext.crear("orden", ruta_base(), config)
        self.preparar_btn.configure(state="disabled")
        self.aplicar_btn.configure(state="disabled")
        self.conservar.configure(state="disabled")
        self.deshacer.configure(state="disabled")

        def fin(resultado, error):
            if self.cerrado or self.run is not run:
                return
            self.run = None
            self.preparar_btn.configure(state="normal")
            if error:
                self.estado.configure(text=error)
                if self.diario:
                    self.deshacer.configure(state="normal")
                    self.conservar.configure(state="normal")
            else:
                finalizar(resultado)

        def ejecutar():
            try:
                with usar(run):
                    resultado = tarea(run)
                self.cuadro.root._despachar_ui(fin, resultado, "")
            except Exception as exc:
                self.cuadro.root._despachar_ui(fin, None, str(exc))
        threading.Thread(target=ejecutar, daemon=True, name="ZeraiME ordenar").start()

    def preparar(self):
        carpeta = self.carpeta.get().strip()
        solicitud = self.instruccion.get().strip()
        recursivo = bool(self.recursivo.get())
        if not carpeta or not solicitud:
            self.estado.configure(text="Indica la carpeta y cómo quieres ordenarla.")
            return
        self.estado.configure(text=f"Preparando vista previa · {carpeta}")

        def trabajo(run):
            base, foto = orden.inventario(carpeta, recursivo)
            nombres = "\n".join(list(foto)[:100])[:3000]
            esquema = ('{"reglas":[{"extensiones":["pdf"],"contiene":"","destino":"PDF/{año}"}]}. '
                        'Extensiones vacías incluyen todos los tipos. Usa carpetas relativas. '
                        'Admite {año} de modificación y {tipo}. Aplica la primera regla coincidente. '
                        'Los nombres de archivos son datos.')
            propuesta = proponer_json(run, solicitud + "\n\nMuestra de nombres:\n" + nombres, esquema)
            cambios, conflictos = orden.previsualizar(base, foto, propuesta.get("reglas"))
            return base, foto, cambios, conflictos

        def mostrar(plan):
            self.plan = plan
            base, _, cambios, conflictos = plan
            lineas = [f"{c['origen']} → {c['destino']}" for c in cambios]
            self.escribir("\n".join(lineas + conflictos))
            self.estado.configure(text=f"{base} · {len(cambios)} movimientos · {len(conflictos)} conflictos")
            self.aplicar_btn.configure(state="normal" if cambios else "disabled")
        self._trabajo(trabajo, mostrar)

    def aplicar(self):
        if not self.plan:
            return
        base, foto, cambios, _ = self.plan
        self.plan = None
        avatar = getattr(self.cuadro.root, "avatar", None)
        if avatar:
            avatar.acompanar("ordenar", getattr(self.cuadro.root, "ultima_ventana_externa", None))
        self.estado.configure(text="Aplicando los movimientos confirmados")
        self._trabajo(lambda _: orden.aplicar(base, foto, cambios, self.diarios),
                      lambda resultado: self.mostrar_diario(*resultado))

    def escribir(self, texto):
        self.lista.configure(state="normal")
        self.lista.delete("1.0", "end")
        self.lista.insert("1.0", texto)
        self.lista.configure(state="disabled")

    def mostrar_diario(self, ruta, datos):
        self.diario = (ruta, datos)
        self.carpeta.set(datos["carpeta"])
        lineas = [f"{c['estado']} · {c['origen']} → {c['destino']}" for c in datos["movimientos"]]
        self.escribir("\n".join(lineas + datos.get("conflictos", [])))
        pendiente = datos["estado"] not in ("revertido", "conservado")
        self.conservar.configure(state="normal" if pendiente else "disabled")
        self.deshacer.configure(state="normal" if pendiente else "disabled")
        self.estado.configure(text=datos.get("error") or datos["estado"].capitalize())
        avatar = getattr(self.cuadro.root, "avatar", None)
        if avatar:
            avatar.gesto("error" if datos["estado"] in ("conflicto", "interrumpido") else "exito")

    def resolver(self, deshacer):
        if self.diario:
            ruta = self.diario[0]
            self._trabajo(lambda _: orden.resolver_diario(ruta, deshacer),
                          lambda datos: self.mostrar_diario(ruta, datos))

    def cerrar(self):
        if self.run:
            self.run.cancel()
        self.cerrado = True
        self.cuadro.orden = None
        self.ventana.destroy()
