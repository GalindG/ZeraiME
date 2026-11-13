"""Menú local en cascada compartido (avatar y cuadro rápido).

Categorías -> subopciones. Las acciones de configuración de Windows se
ejecutan DIRECTO (deterministas, sin modelo); el resto enruta a los paneles
existentes. La búsqueda web abre google.com real con la consulta del usuario.
"""

import os
import tkinter as tk
import webbrowser
from tkinter import filedialog, simpledialog
from urllib.parse import quote_plus

from utils.paths_utils import normalizar_ruta
from view.temas import aplicar_menu


def _config(accion):
    from services.tools import control_equipo
    control_equipo._h_control_sistema({"accion": accion})


def _abrir_carpeta(cuadro):
    ruta = filedialog.askdirectory(parent=cuadro.ventana, title="Abrir carpeta")
    if ruta:
        os.startfile(normalizar_ruta(ruta))


def _excel_crear(cuadro):
    nombre = simpledialog.askstring(
        "Excel", "Ruta del archivo .xlsx a crear:", parent=cuadro.ventana)
    if nombre:
        from services.tools import control_equipo
        control_equipo._h_excel(
            {"accion": "crear", "ruta": normalizar_ruta(nombre), "datos": [[""]]})


def _buscar_web(cuadro):
    consulta = simpledialog.askstring(
        "Buscar web", "Consulta:", parent=cuadro.ventana)
    if consulta:
        webbrowser.open("https://www.google.com/search?q=" + quote_plus(consulta))


def _submenu(menu, tema, etiqueta):
    sub = tk.Menu(menu, tearoff=False)
    aplicar_menu(sub, tema)
    menu.add_cascade(label=etiqueta, menu=sub)
    return sub


def agregar_cascada(menu, cuadro, tema):
    raiz = _submenu(menu, tema, "Todas las funciones")

    archivos = _submenu(raiz, tema, "Archivos")
    archivos.add_command(label="Buscar archivos",
                         command=lambda: cuadro.abrir_acciones("Buscar nombre"))
    archivos.add_command(label="Abrir carpeta…", command=lambda: _abrir_carpeta(cuadro))
    archivos.add_command(label="Organizar y recuperar carpetas", command=cuadro.menu_carpetas)
    archivos.add_command(label="Crear Excel…", command=lambda: _excel_crear(cuadro))

    sistema = _submenu(raiz, tema, "Sistema")
    sistema.add_command(label="Volumen", command=lambda: cuadro.abrir_acciones("Volumen"))
    config = _submenu(sistema, tema, "Configuración de Windows")
    for etiqueta, accion in (
            ("WiFi", "wifi"), ("Bluetooth", "bluetooth"), ("Batería", "bateria"),
            ("Pantalla", "pantalla"), ("Windows Update", "windowsupdate"),
            ("Sonido", "sonido"), ("Modo avión", "modo_avion"),
            ("Aplicaciones", "apps"), ("Fecha y hora", "fecha"),
            ("Almacenamiento", "almacenamiento"), ("Privacidad", "privacidad"),
            ("Cuentas", "cuentas")):
        config.add_command(label=etiqueta, command=lambda a=accion: _config(a))
    sistema.add_command(label="Diagnóstico", command=lambda: cuadro.abrir_acciones("Diagnóstico"))
    sistema.add_command(label="Administrador de tareas", command=lambda: _config("taskmgr"))
    sistema.add_command(label="Adaptador de red",
                        command=lambda: cuadro.abrir_acciones("Adaptador de red"))

    internet = _submenu(raiz, tema, "Internet")
    internet.add_command(label="Buscar web (Google)", command=lambda: _buscar_web(cuadro))
    if cuadro.entrada_avatar:
        internet.add_command(label="Investigar con API",
                             command=lambda: cuadro.entrada_avatar.activar("investigar", codigo=True))

    herramientas = _submenu(raiz, tema, "Herramientas")
    herramientas.add_command(label="Recordatorios",
                             command=lambda: cuadro.abrir_acciones("Recordatorio"))
    herramientas.add_command(label="Mirar pantalla", command=cuadro.mirar_pantalla)
    herramientas.add_command(label="CMD literal", command=lambda: cuadro.abrir_acciones("CMD literal"))
    herramientas.add_command(label="Liberar memoria de modelos", command=cuadro.liberar_memoria)
    herramientas.add_command(label="Instalar Quality Gate (Docker)",
                             command=cuadro.instalar_quality_gate)

    if cuadro.entrada_avatar:
        codigo = _submenu(raiz, tema, "Código")
        codigo.add_command(label="Constructor",
                           command=lambda: cuadro.entrada_avatar._abrir_codigo("Constructor"))
        codigo.add_command(label="Revisar archivo",
                           command=lambda: cuadro.entrada_avatar._abrir_codigo("Simple", adjuntar=True))

    ajustes = _submenu(raiz, tema, "Ajustes")
    ajustes.add_command(label="Personalizar interfaz…",
                        command=cuadro.root._abrir_personalizacion)
    ajustes.add_command(label="Ajustes", command=cuadro.menu_ajustes)
    return raiz


def popup(parent, cuadro, x, y):
    from view.temas import obtener_tema
    tema = obtener_tema(cuadro.config)
    menu = tk.Menu(parent, tearoff=False)
    aplicar_menu(menu, tema)
    agregar_cascada(menu, cuadro, tema)
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()