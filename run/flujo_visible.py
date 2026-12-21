"""Recorrido interactivo del cliente Qt real. Cada turno espera a puente.respuesta."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

PASOS = [
    ("hola", "Hola Zerai"),
    ("charla", "¿Cómo estás hoy? Respóndeme en una frase."),
    ("hora", "que hora es?"),
    ("clima", "Dime el clima"),
    ("ubicacion", "¿Cuál es mi ubicación?"),
    ("juntas", "Dime hora y clima"),
    ("contexto", "¿Qué hora me acabas de decir? Repite solo esa hora."),
    ("internet", "Busca en internet qué es la fotosíntesis. Resúmelo en dos frases."),
    ("memoria", "¿Qué es la fotosíntesis?"),
    ("codigo", "Crea una calculadora científica en Rust en un solo archivo main.rs. Guarda pruebas aparte en tests/ y ejecútalas. "
               "Programa de consola con tres argumentos: operación, x e y. Admite suma, resta, "
               "multiplicación, división, potencia, raíz cuadrada y seno. Para sumar usa la operación "
               "add y para potencia usa pow. Usa subtract, multiply, divide, sqrt y sin para el resto. "
               "Imprime el número calculado. Maneja entradas inválidas."),
    ("diseno", "Añádele un diseño bonito y funcional en un solo archivo independiente index.html. Repite las pruebas de tests/ con botones y teclado. "
               "Crea una interfaz web para la misma calculadora, con teclado y botones científicos. Enter calcula, Escape reinicia, ^ eleva a potencia y dividir entre cero muestra Error. "
               "Usa los colores de mi fondo de pantalla. Si no están disponibles usa vidrio oscuro y luz naranja suave."),
    ("pantalla", "Toma una captura de pantalla y dime qué ves."),
    ("vision", "Describe en una frase la imagen adjunta y sus colores."),
    ("excel", "Crea un Excel de datos aleatorios llamado Inventario.xlsx con 24 filas y columnas: ID, Producto, Categoría, Cantidad y Precio."),
    ("orden", 'Organiza la carpeta "Para ordenar" por extensión.'),
    ("programa", "Abre Notepad"),
    ("navegador", "Abre el navegador en https://www.rust-lang.org/"),
    ("fin", "Gracias, Zerai. Despídete en una frase breve."),
]


def abrir(ruta):
    if os.name == "nt":
        os.startfile(str(ruta))
    else:
        subprocess.Popen(["xdg-open", str(ruta)])


class Recorrido(QObject):
    def __init__(self, app, base, args):
        super().__init__(app)
        self.app, self.base, self.args = app, base, args
        self.archivos = base / "Proyecto"
        self.ventana, self.chat = app.cajones["chat"]
        self.turnos = []
        self.indice = -1
        self.espera = False
        self.terminado = False
        self.agente = dict(app.config.get("agente") or {})
        if not args.captura:
            self.agente["vision_local"] = False
        if args.codigo:
            self.agente["modelo_codigo"] = args.codigo
        self.app.config.update(agente=self.agente, roleplay_activo=False, modo_motor="Local",
                               modo_api_chat=False, modo_api_codigo=False)
        self.app._nuevo_chat()
        self.chat.set_proyecto(str(self.archivos))
        if self.chat.modo_actual() != "auto":
            raise RuntimeError("El chat debe arrancar en Híbrido para este recorrido.")
        self.app._sync_api_labels()
        self.ventana.showNormal()
        rect = QGuiApplication.primaryScreen().availableGeometry()
        self.ventana.resize(min(820, rect.width() - 40), min(790, rect.height() - 60))
        self.ventana.move(rect.left() + 20, rect.top() + 22)
        self.ventana.raise_()
        self.ventana.activateWindow()
        self.app.puente.respuesta.connect(self.respuesta)
        self.anterior = app._permiso
        app._permiso = self.permiso
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self.vigilar)
        self.reloj.start(1000)
        self.cola = [(k, v) for k, v in PASOS if not (
            (k == "vision" and not args.imagen) or
            (k in ("programa", "navegador") and not args.abrir) or
            (k == "diseno" and args.sin_diseno))]
        QTimer.singleShot(3000, self.siguiente)

    def permiso(self, nombre, datos):
        if not self.espera or self.terminado:
            return self.anterior(nombre, datos)
        paso = self.cola[self.indice][0]
        if nombre == "crear y ejecutar pruebas" and paso in ("codigo", "diseno"):
            return Path(datos["ruta"]).resolve() == self.archivos / "tests"
        if paso == "codigo" and nombre == "comprobar Rust":
            return Path(datos["ruta"]).resolve() == self.archivos / "main.rs"
        if nombre == "organizar_archivos" and paso == "orden":
            return Path(datos["carpeta"]).resolve() == self.archivos / "Para ordenar"
        if nombre in ("crear archivo", "crear_excel") and paso in ("codigo", "diseno", "excel"):
            destino = {"codigo": "main.rs", "diseno": "index.html", "excel": "Inventario.xlsx"}[paso]
            return Path(datos["ruta"]).resolve() == self.archivos / destino
        if paso == "diseno" and nombre == "compartir paleta con API":
            return (self.args.api or self.args.sin_api) and self.args.captura
        if paso == "diseno" and nombre == "compartir código con API":
            return (self.args.api or self.args.sin_api) and Path(datos["archivo"]).resolve() == self.archivos / "main.rs"
        if paso == "programa" and nombre == "abrir programa" and os.name == "nt":
            return Path(datos["ruta"]).resolve() == (Path(os.environ["SystemRoot"]) / "System32/notepad.exe").resolve()
        if paso == "navegador" and nombre == "abrir URL":
            return datos["url"] == "https://www.rust-lang.org/"
        return False

    def vigilar(self):
        if self.terminado:
            if (self.base / "cerrar").exists():
                QApplication.quit()
        elif self.espera and self.args.timeout and time.monotonic() - self.inicio > self.args.timeout:
            run = getattr(self.app, "_run_actual", None)
            if run:
                run.cancel()

    def siguiente(self):
        self.indice += 1
        if self.indice >= len(self.cola):
            self.terminar()
            return
        paso, texto = self.cola[self.indice]
        self.app.config["agente"] = dict(self.agente)
        revision = paso == "diseno" and (self.args.api or self.args.sin_api)
        self.app.config["modo_motor"] = "Híbrido" if revision else "Local"
        self.app.config["modo_api_codigo"] = revision
        self.app._sync_api_labels()
        if paso == "vision":
            # Solo la imagen pública del proyecto. Este turno no invoca la captura de pantalla.
            self.app.config["agente"].update(vision_local=True, modelo_vision="moondream:latest",
                                             url_vision=self.args.vision_host)
            self.chat._adjuntos = [str(ROOT / "docs/identidad/cristal-naranja.png")]
        if paso in ("codigo", "diseno", "excel", "orden"):
            abrir(self.archivos / "Para ordenar" if paso == "orden" else self.archivos)
        self.ventana.show()
        self.ventana.raise_()
        self.chat.entrada.setText(texto)
        self.ventana.setWindowTitle(f"ZeraiME · Conversación {self.indice + 1}/{len(self.cola)}")
        QTimer.singleShot(1400, self.enviar)

    def enviar(self):
        self.espera = True
        self.inicio = time.monotonic()
        self.chat._enviar()

    @Slot(str)
    def respuesta(self, texto):
        if not self.espera:
            return
        self.espera = False
        paso, peticion = self.cola[self.indice]
        run = self.app._run_actual
        self.turnos.append(dict(paso=paso, entrada=peticion, respuesta=texto,
                                segundos=round(time.monotonic()-self.inicio, 2),
                                modo=run.config.get("_interaccion"), motor=self.app._ultimo_destino[2],
                                sesion=run.session_id, peticiones_api=len(run._api_usadas)))
        self.app.config["agente"] = dict(self.agente)
        if paso == "excel" and (self.archivos / "Inventario.xlsx").is_file():
            try:
                abrir(self.archivos / "Inventario.xlsx")
            except OSError:
                abrir(self.archivos)
        self.chat.historial.verticalScrollBar().setValue(self.chat.historial.verticalScrollBar().maximum())
        QTimer.singleShot(3000, self.siguiente)

    def terminar(self):
        self.terminado = True
        self.app._permiso = self.anterior
        self.ventana.setWindowTitle("ZeraiME · Recorrido terminado")
        (self.base / "chat.txt").write_text(self.chat.historial.toPlainText(), encoding="utf8")
        (self.base / "turnos.json").write_text(json.dumps(self.turnos, ensure_ascii=False, indent=2), encoding="utf8")
        if self.args.sin_api:
            (self.base / "sin-api.json").write_text(json.dumps({"bloqueadas": self.args.bloqueadas,
                "reservadas": sum(t["peticiones_api"] for t in self.turnos)}), encoding="utf8")
        if not self.args.sin_diseno:
            import threading
            threading.Thread(target=self.verificar_web, daemon=True).start()
        else:
            (self.base / "fin").touch()

    def verificar_web(self):
        try:
            prueba = subprocess.run(
                [sys.executable, "-X", "utf8", str(ROOT / "run/prueba_calculadora.py"),
                 str(self.archivos / "index.html")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            resultado = (prueba.stdout.decode("utf8", "replace") if prueba.returncode
                         else "OK · suma, potencia y división por cero")
        except (OSError, subprocess.TimeoutExpired) as exc:
            resultado = str(exc)
        (self.base / "prueba-web.txt").write_text(resultado, encoding="utf8")
        (self.base / "fin").touch()


def main():
    parser = argparse.ArgumentParser()
    motor = parser.add_mutually_exclusive_group()
    motor.add_argument("--sin-api", action="store_true", help="Simula un proveedor sin conexión antes de cualquier POST")
    motor.add_argument("--sin-diseno", action="store_true", help="Omite la interfaz web")
    motor.add_argument("--api", action="store_true", help="Autoriza la revisión del código generado con el proveedor configurado")
    parser.add_argument("--abrir", action="store_true", help="Autoriza Notepad y la página oficial de Rust")
    parser.add_argument("--captura", action="store_true", help="Permite la captura local y extraer la paleta del fondo si la visión está activa")
    parser.add_argument("--imagen", action="store_true", help="Analizar una imagen pública del repositorio con Moondream")
    parser.add_argument("--vision-host", default="http://127.0.0.1:11434")
    parser.add_argument("--timeout", type=int, default=0, help="Tiempo máximo opcional por turno en segundos")
    parser.add_argument("--codigo", help="Modelo alternativo solo para esta prueba")
    args = parser.parse_args()
    if args.sin_api:
        from services.api_client import ClienteAPIOnline
        from requests.exceptions import ConnectionError
        args.bloqueadas = 0
        def sin_conexion(*a, **kw):
            args.bloqueadas += 1
            raise ConnectionError("Prueba del proveedor sin conexión")
        ClienteAPIOnline._post = sin_conexion
    base = Path(tempfile.mkdtemp(prefix="ZeraiME-Flujo-")).resolve()
    print(base, flush=True)
    proyecto = base / "Proyecto"
    carpeta = proyecto / "Para ordenar"
    carpeta.mkdir(parents=True)
    for nombre, valor in (("notas.txt", "ejemplo"), ("ideas.txt", "ideas"),
                          ("tabla.csv", "nombre,valor\nA,12"), ("ajustes.json", "{}")):
        (carpeta / nombre).write_text(valor, encoding="utf8")
    from model import config_manager as cm
    perfil = cm.cargar_configuracion()
    cm.PERFILES_DIR = str(base / "perfiles")
    cm.ACTIVO_PATH = str(base / "perfil_activo.txt")
    perfil.update(ruta_archivos=str(proyecto), voz_activada=False, roleplay_activo=False,
                  modo_motor="Local", modo_api_codigo=False, modo_api_chat=False)
    cm.guardar_configuracion(perfil, base.name)
    Path(cm.ACTIVO_PATH).write_text(base.name, encoding="utf8")
    from main_qt import _ejecutar_qt
    def fallo(tipo, valor, tb):
        traceback.print_exception(tipo, valor, tb)
        (base / "fallo").touch()
        QApplication.quit()
    sys.excepthook = fallo
    def listo(zerai):
        zerai.recorrido = Recorrido(zerai, base, args)
    return _ejecutar_qt(listo)


if __name__ == "__main__":
    sys.exit(main())
