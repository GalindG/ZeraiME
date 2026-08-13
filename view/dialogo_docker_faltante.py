"""
view/dialogo_docker_faltante.py

Diálogo informativo (NO de carga/progreso) que se muestra cuando el
usuario intenta usar el "Modo código" pero Docker no está instalado en su
equipo. A diferencia de DialogoCarga (que anima una tarea en curso), este
diálogo es estático: explica el porqué, da instrucciones paso a paso, dos
líneas de términos/condición del uso de Docker, y ofrece un botón directo
a la página oficial de descarga.

Se muestra UNA sola vez por instalación (a menos que el usuario borre la
carpeta de datos de la app), controlado por marcar_aviso_docker_visto()
en utils/paths_utils.py.
"""

import webbrowser
import customtkinter as ctk

from utils.paths_utils import marcar_aviso_docker_visto

URL_DESCARGA_DOCKER = "https://www.docker.com/products/docker-desktop/"

COLOR_FONDO = "#121417"
COLOR_BORDE = "#2A303C"
COLOR_ACENTO = "#2D6A66"
COLOR_ACENTO_HOVER = "#255955"
COLOR_TEXTO = "#D7DCE2"
COLOR_TEXTO_TENUE = "#8A93A1"
COLOR_ADVERTENCIA = "#C99A3B"


class DialogoDockerFaltante(ctk.CTkToplevel):
    def __init__(self, root):
        super().__init__(root)
        self.root = root

        self.title("Docker no encontrado")
        self.geometry("520x620")
        self.minsize(480, 560)
        self.configure(fg_color=COLOR_FONDO)
        self.transient(root)
        self.grab_set()

        self._no_volver_a_mostrar = ctk.BooleanVar(value=False)

        contenedor = ctk.CTkScrollableFrame(self, fg_color="transparent")
        contenedor.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            contenedor, text="⚠️ El Modo Código necesita Docker",
            font=ctk.CTkFont(size=17, weight="bold"), text_color=COLOR_ADVERTENCIA,
            wraplength=460, justify="left"
        ).pack(anchor="w", pady=(0, 12))

        ctk.CTkLabel(
            contenedor,
            text=(
                "ZeraiME usa Piston, un motor de verificación de código, para revisar "
                "y probar el código que te ayuda a depurar o generar en el Modo Código. "
                "Piston corre dentro de un contenedor de Docker en TU propia computadora "
                "-- es un uso 100% local, personal y opcional."
            ),
            font=ctk.CTkFont(size=13), text_color=COLOR_TEXTO,
            wraplength=460, justify="left"
        ).pack(anchor="w", pady=(0, 14))

        ctk.CTkLabel(
            contenedor, text="Si no instalas Docker:",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=COLOR_TEXTO
        ).pack(anchor="w", pady=(0, 4))

        ctk.CTkLabel(
            contenedor,
            text=(
                "• El resto de ZeraiME (chat, voz, búsqueda de archivos, etc.) "
                "funciona con total normalidad.\n"
                "• El Modo Código simplemente no estará disponible -- Zerai podrá "
                "seguir platicando de programación, pero no podrá compilar ni "
                "verificar el código por ti."
            ),
            font=ctk.CTkFont(size=12), text_color=COLOR_TEXTO_TENUE,
            wraplength=460, justify="left"
        ).pack(anchor="w", pady=(0, 16))

        ctk.CTkLabel(
            contenedor, text="Cómo instalarlo:",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=COLOR_TEXTO
        ).pack(anchor="w", pady=(0, 4))

        pasos = (
            "1. Entra a la página oficial de Docker (botón de abajo).\n"
            "2. Descarga 'Docker Desktop' para Windows.\n"
            "3. Instálalo y reinicia tu equipo si el instalador te lo pide.\n"
            "4. Abre Docker Desktop una vez y espera a que diga 'Running'.\n"
            "5. Vuelve a abrir ZeraiME -- el Modo Código quedará listo solo."
        )
        ctk.CTkLabel(
            contenedor, text=pasos, font=ctk.CTkFont(size=12), text_color=COLOR_TEXTO_TENUE,
            wraplength=460, justify="left"
        ).pack(anchor="w", pady=(0, 16))

        ctk.CTkLabel(
            contenedor, text="Nota sobre Docker Desktop:",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=COLOR_TEXTO
        ).pack(anchor="w", pady=(0, 4))

        ctk.CTkLabel(
            contenedor,
            text=(
                "Docker Desktop es gratuito para uso personal. ZeraiME no lo instala "
                "ni lo modifica por ti, solo te lleva a la página oficial -- la "
                "instalación, actualización y los términos de uso son responsabilidad "
                "del usuario y están sujetos a los términos de Docker Inc., no de ZeraiME."
            ),
            font=ctk.CTkFont(size=11), text_color=COLOR_TEXTO_TENUE,
            wraplength=460, justify="left"
        ).pack(anchor="w", pady=(0, 20))

        ctk.CTkButton(
            contenedor, text="🌐 Abrir página de descarga de Docker",
            fg_color=COLOR_ACENTO, hover_color=COLOR_ACENTO_HOVER,
            command=lambda: webbrowser.open(URL_DESCARGA_DOCKER)
        ).pack(fill="x", pady=(0, 16))

        ctk.CTkCheckBox(
            contenedor, text="No volver a mostrarme este aviso",
            variable=self._no_volver_a_mostrar,
            font=ctk.CTkFont(size=12), text_color=COLOR_TEXTO_TENUE,
        ).pack(anchor="w", pady=(0, 16))

        ctk.CTkButton(
            contenedor, text="Entendido, continuar sin Modo Código",
            fg_color="transparent", border_width=1, border_color="gray40",
            text_color="gray70", hover_color="#242424",
            command=self._cerrar
        ).pack(fill="x")

    def _cerrar(self):
        if self._no_volver_a_mostrar.get():
            marcar_aviso_docker_visto()
        self.destroy()