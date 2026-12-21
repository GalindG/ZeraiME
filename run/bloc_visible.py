"""Demostración en Qt usando las opciones locales del perfil activo."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtWidgets import QApplication
from services.destino_proyecto import escritorio

ENCARGOS = [
    ("index.html", "Crea una app web de bloc de notas en un solo archivo index.html. Diseño Aero azul con vidrio, "
     "sin naranja. Usa el banco local z-panel, z-btn, z-main, z-input y z-select. Fondo azul degradado, "
     "editor de texto grande y adaptable. Barra con Nuevo, Abrir TXT, Guardar TXT mediante descarga y Ctrl+S. "
     "Comboboxes nativos para fuente y tamaño, buscar y reemplazar todo, interruptor de ajuste de línea. "
     "Debajo del editor muestra las estadísticas que entrega el servidor Rust. Al escribir haz fetch POST "
     "a /stats con el texto plano UTF-8 como body, devuelve JSON con words, chars y lines. Todo funcional."),
    ("main.rs", "Crea el servidor Rust para el bloc de notas en un solo archivo main.rs. Usa solo std. "
     "Escucha en 127.0.0.1:18762. Para GET / sirve el archivo fijo index.html del directorio actual, leído al "
     "ejecutar con std::fs::read, no include_str. Para POST /stats lee cabeceras con BufReader hasta la línea vacía "
     "y lee el cuerpo exacto con read_exact y Content-Length limitado a 2 MiB. Devuelve JSON con campos numéricos "
     "words, chars y lines. Usa split_whitespace, chars y lines sobre el texto UTF-8. No guardes el texto. "
     "Otros destinos 404. Envía Content-Length y Connection: close. Que un cliente erróneo no cierre el servidor. "
     "Ejecuta la prueba visual visible del editor.")
]


class Demostracion(QObject):
    def __init__(self, app, base):
        super().__init__(app)
        self.app, self.base, self.turnos = app, base, []
        self.win,self.chat = app.cajones["chat"]
        if self.chat.modo_actual() != "auto" or self.chat.chk_api.currentText() != "Local" or not app._constructor_local_activo():
            raise RuntimeError("Se requiere Híbrido en conversación con motor Local y constructor activo.")
        app._proyecto_chat(str(base))
        app._nuevo_chat()
        self.original = app._permiso
        app._permiso = self.permitir
        app.puente.respuesta.connect(self.recibir)
        if os.name == "nt":
            os.startfile(str(base))
        else:
            subprocess.Popen(["xdg-open",str(base)])
        self.win.showNormal()
        self.win.resize(830,730)
        self.win.move(22,35)
        self.esperando = False
        QTimer.singleShot(2200,self.enviar)

    def permitir(self,nombre,datos):
        if not self.esperando:
            return self.original(nombre,datos)
        destino = self.base / ENCARGOS[len(self.turnos)][0]
        return (nombre in ("crear archivo","comprobar Rust","probar editor local") and
                Path(datos.get("ruta","")).resolve()==destino)

    def enviar(self):
        self.win.raise_()
        self.win.activateWindow()
        self.chat.entrada.setText(ENCARGOS[len(self.turnos)][1])
        self.inicio = time.monotonic()
        self.esperando = True
        QTimer.singleShot(2600,self.chat._enviar)

    @Slot(str)
    def recibir(self,respuesta):
        if not self.esperando:
            return
        self.esperando = False
        run = self.app._run_actual
        self.turnos.append(dict(pedido=ENCARGOS[len(self.turnos)][1],respuesta=respuesta,
                                segundos=round(time.monotonic()-self.inicio,2),
                                motor=self.app._ultimo_destino[2],api=len(run._api_usadas),sesion=run.session_id))
        if len(self.turnos)<len(ENCARGOS):
            QTimer.singleShot(3500,self.enviar)
            return
        self.app._permiso = self.original
        self.app.puente.respuesta.disconnect(self.recibir)
        (self.base/"cache"/"recorrido.json").write_text(json.dumps(self.turnos,ensure_ascii=False,indent=2),encoding="utf8")


if __name__ == "__main__":
    from main_qt import _ejecutar_qt
    from utils.instancia import instancia_unica
    with instancia_unica() as primera:
        if not primera:
            sys.exit("Hay otra instancia activa.")
        base = escritorio()/"Bloc Aero Azul"
        if base.exists():
            base = escritorio()/("Bloc Aero Azul "+time.strftime("%Y%m%d-%H%M%S"))
        base.mkdir()
        print(base,flush=True)
        def iniciar(app):
            app.demo = Demostracion(app,base)
        def fallo(*args):
            traceback.print_exception(*args)
            QApplication.quit()
        sys.excepthook = fallo
        sys.exit(_ejecutar_qt(iniciar))
