"""Editor por petición de la capa de colores, con vista previa y deshacer."""
import json
import threading

import customtkinter as ctk

from model import paleta_usuario
from model.provider_config import obtener_config_api
from services.propuestas import proponer_json
from services.run_context import RunContext
from utils.workspace import ruta_base
from view.temas import TEMAS


def abrir_personalizado(cuadro):
    ventana = ctk.CTkToplevel(cuadro.ventana)
    ventana.title("Tema Personalizado")
    ventana.geometry("500x350")
    ventana.attributes("-topmost", True)
    perfil = obtener_config_api("codigo")
    ctk.CTkLabel(ventana, text=f"Propuesta de colores · {perfil.get('perfil') or 'perfil API de código'}").pack(
        anchor="w", padx=14, pady=(12, 4))
    entrada = ctk.CTkEntry(ventana, placeholder_text="Ej. Aero azul con acento coral")
    entrada.pack(fill="x", padx=14)
    vista = ctk.CTkFrame(ventana, border_width=1)
    vista.pack(fill="x", padx=14, pady=10)
    muestra = ctk.CTkLabel(vista, text="ZeraiME\nVista previa de texto y superficies", justify="left")
    muestra.pack(anchor="w", padx=10, pady=6)
    acento = ctk.CTkLabel(vista, text="Acento", corner_radius=6, width=100)
    acento.pack(anchor="w", padx=10, pady=(0, 8))
    estado = ctk.CTkLabel(ventana, text="", wraplength=460)
    estado.pack(fill="x", padx=10)
    pendiente = None
    run = None
    cerrado = False

    def cerrar():
        nonlocal cerrado
        cerrado = True
        if run:
            run.cancel()
        ventana.destroy()
    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    def mostrar(datos):
        nonlocal pendiente
        pendiente, tema = paleta_usuario.validar(datos, TEMAS)
        vista.configure(fg_color=tema.superficie, border_color=tema.borde, corner_radius=tema.radio)
        muestra.configure(text_color=tema.texto)
        acento.configure(fg_color=tema.acento, text_color=tema.sobre_acento)
        estado.configure(text=pendiente["base"] + " · " + ", ".join(
            f"{k} {v}" for k, v in pendiente["colores"].items()))
        aplicar_btn.configure(state="normal")

    def proponer():
        nonlocal run, pendiente
        if run or not entrada.get().strip():
            return
        config = {**cuadro.config, "modo_api_codigo": True}
        run = activo = RunContext.crear("tema", ruta_base(), config)
        pendiente = None
        aplicar_btn.configure(state="disabled")
        proponer_btn.configure(state="disabled")
        estado.configure(text="Esperando propuesta API")
        contexto = {"seleccion": cuadro.config.get("tema_interfaz", "Morado"),
                    "personalizado": paleta_usuario.cargar()}
        solicitud = entrada.get() + "\nTema actual: " + json.dumps(contexto, ensure_ascii=False)
        esquema = ('{"base":"Morado|Aero azul|Oscuro minimalista","colores":{...}}. '
                   'Usa colores #RRGGBB. Campos válidos: fondo, superficie, texto, tenue, acento, '
                   'sobre_acento, borde. Contraste legible mínimo 4.5:1 entre texto y fondo/superficie, '
                   'tenue y superficie, sobre_acento y acento. Conserva los demás colores solicitados.')

        def fin(datos, error):
            nonlocal run
            if cerrado or run is not activo:
                return
            run = None
            proponer_btn.configure(state="normal")
            try:
                if error:
                    raise ValueError(error)
                mostrar(datos)
            except (ValueError, TypeError) as exc:
                estado.configure(text=str(exc))

        def trabajo():
            try:
                datos = proponer_json(activo, solicitud, esquema)
                cuadro.root._despachar_ui(fin, datos, "")
            except Exception as exc:
                cuadro.root._despachar_ui(fin, None, str(exc))
        threading.Thread(target=trabajo, daemon=True, name="ZeraiME tema").start()

    def aplicar():
        if pendiente:
            paleta_usuario.guardar(pendiente, cuadro.config.get("tema_interfaz", "Morado"), TEMAS)
            cuadro.root.aplicar_tema("Personalizado")
            estado.configure(text="Paleta aplicada")

    def restaurar():
        datos = paleta_usuario.cargar() or {}
        base = datos.get("base", "Morado")
        mostrar({"base": base if base in TEMAS else "Morado", "colores": {}})
        aplicar()

    def deshacer():
        try:
            cuadro.root.aplicar_tema(paleta_usuario.deshacer())
            estado.configure(text="Se restauró el tema anterior")
        except (ValueError, OSError) as exc:
            estado.configure(text=str(exc))

    fila = ctk.CTkFrame(ventana, fg_color="transparent")
    fila.pack(fill="x", padx=10, pady=6)
    proponer_btn = ctk.CTkButton(fila, text="Proponer con API", command=proponer)
    proponer_btn.pack(side="left", padx=4)
    aplicar_btn = ctk.CTkButton(fila, text="Aplicar", width=80, state="disabled", command=aplicar)
    aplicar_btn.pack(side="left", padx=4)
    ctk.CTkButton(fila, text="Deshacer", width=80, command=deshacer).pack(side="left")
    ctk.CTkButton(ventana, text="Restaurar paleta base", command=restaurar).pack(pady=4)
    return ventana
