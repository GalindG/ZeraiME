"""Ventana principal PySide6: overlay + maestro + cajones + cuadro rápido.

Puente con el backend existente (services.ai_agent) mediante señales/QtTimer.
"""

import threading

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QPropertyAnimation, QPoint
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QApplication, QComboBox, QSlider,
                               QProgressBar)

from model.config_manager import cargar_configuracion, guardar_configuracion
from view_qt import temas_qt
from view_qt.aero_qt import BotonGloss, Orbe, titulo_glow, TarjetaCristal, set_tema_actual
from view_qt.ventana_qt import VentanaAero
from view_qt.avatar_qt import AvatarQt
from view_qt.tabs_qt import PanelGeneral, PanelProgramas, PanelChat


class Puente(QObject):
    token = Signal(str)
    respuesta = Signal(str)
    permiso_pedido = Signal(str, object)


class ZeraiApp(QObject):
    def __init__(self):
        super().__init__()
        self.config = cargar_configuracion()
        self.tema = temas_qt.obtener_tema(self.config)
        self.puente = Puente()
        self.puente.token.connect(self._on_token)
        self.puente.respuesta.connect(self._on_respuesta)
        self.puente.permiso_pedido.connect(self._ask_permiso)
        self._buf = ""
        self._construir()
        self.aplicar_tema(self.tema)

    # ------------------------------------------------ construcción
    def _construir(self):
        scr = QGuiApplication.primaryScreen().geometry()
        self.overlay = QWidget()
        self.overlay.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.overlay.setAttribute(Qt.WA_TranslucentBackground, True)
        self.overlay.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.overlay.setGeometry(scr)

        self.tab_general = BotonGloss("General", self.tema["acento"], self.overlay, alto=40)
        self.tab_programas = BotonGloss("Programas", self.tema["acento"], self.overlay, alto=40)
        self.tab_chat = BotonGloss("Chat", self.tema["acento"], self.overlay, alto=40)
        self.tab_general.move(0, scr.height() // 2 - 60)
        self.tab_programas.move(scr.width() - 110, scr.height() // 2 - 60)
        self.tab_chat.move(scr.width() // 2 - 50, scr.height() - 60)
        self.tab_general.clicked.connect(lambda: self.toggle("general"))
        self.tab_programas.clicked.connect(lambda: self.toggle("programas"))
        self.tab_chat.clicked.connect(lambda: self.toggle("chat"))

        self.avatar = AvatarQt()
        self.avatar.move(60, scr.height() - 320)
        self.avatar.doble_clic.connect(self.quick_show)
        self.avatar.clic_derecho.connect(self.quick_show)

        self.maestro = VentanaAero(self.tema)
        m = self.maestro.raiz
        hb = QHBoxLayout()
        self.o_mic = Orbe("mic", self.tema["acento"], d=30)
        self.o_min = Orbe("min", self.tema["tenue"], d=24)
        self.o_min2 = Orbe("min", self.tema["tenue"], d=24)
        self.o_close = Orbe("close", "#C0392B", d=24)
        hb.addWidget(self.o_mic)
        hb.addWidget(self.o_min)
        hb.addWidget(self.o_min2)
        hb.addStretch(1)
        hb.addWidget(self.o_close)
        m.addLayout(hb)
        self.nivel_mic = QProgressBar()
        self.nivel_mic.setFixedHeight(8)
        self.nivel_mic.setValue(0)
        m.addWidget(self.nivel_mic)
        hb2 = QHBoxLayout()
        self.o_left = Orbe("left", self.tema["acento"], d=30)
        self.o_star = Orbe("star", self.tema["acento"], d=56)
        self.o_right = Orbe("right", self.tema["acento"], d=30)
        hb2.addWidget(self.o_left)
        hb2.addWidget(self.o_star)
        hb2.addWidget(self.o_right)
        m.addLayout(hb2)
        hb3 = QHBoxLayout()
        self.b_preguntar = BotonGloss("Preguntar", self.tema["acento"])
        self.b_inicio = BotonGloss("Inicio", self.tema["acento"])
        hb3.addWidget(self.b_preguntar)
        hb3.addWidget(self.b_inicio)
        m.addLayout(hb3)
        self.o_close.clicked.connect(QApplication.instance().quit)
        self.o_min.clicked.connect(self.maestro.hide)
        self.b_preguntar.clicked.connect(self.quick_show)
        self.b_inicio.clicked.connect(lambda: self.avatar.move(60, scr.height() - 320))
        self.maestro.move(scr.width() - 260, scr.height() - 220)

        self.cajones = {}
        for nombre, panel in (("general", PanelGeneral), ("programas", PanelProgramas),
                              ("chat", PanelChat)):
            v = VentanaAero(self.tema)
            cont = panel(self.tema)
            v.raiz.addWidget(cont)
            v.resize(420, 560)
            self.cajones[nombre] = (v, cont)
        self.cajones["general"][0].move(0, 80)
        self.cajones["programas"][0].move(scr.width() - 430, 80)
        self.cajones["chat"][0].move(scr.width() // 2 - 210, scr.height() - 620)
        self.cajones["general"][1].avatar_cambiado.connect(self.avatar.cargar)
        self.cajones["chat"][1].enviar.connect(self._enviar_chat)

        self.quick = VentanaAero(self.tema)
        q = self.quick.raiz
        q.addWidget(titulo_glow("Escríbele a Zerai", 13))
        self.quick_menu = QVBoxLayout()
        q.addLayout(self.quick_menu)
        self._quick_ops([("Volumen", lambda: self._accion("volumen")),
                         ("Mirar pantalla", lambda: self._accion("pantalla")),
                         ("Ajustes", self.personalizar_show),
                         ("Más acciones", self._quick_mas)])
        self.quick.resize(300, 260)
        self.quick.move(80, scr.height() - 420)

        self.personalizar = VentanaAero(self.tema)
        p = self.personalizar.raiz
        p.addWidget(QLabel("Tema"))
        self.combo_tema = QComboBox()
        self.combo_tema.addItems(list(temas_qt.TEMAS))
        self.combo_tema.setCurrentText(self.config.get("tema_interfaz", "Frutiger Aero"))
        self.combo_tema.currentTextChanged.connect(self.aplicar_tema)
        p.addWidget(self.combo_tema)
        p.addWidget(QLabel("Transparencia (tinte acrílico)"))
        self.slider_trans = QSlider(Qt.Horizontal)
        self.slider_trans.setRange(0, 100)
        self.slider_trans.setValue(int(float(self.config.get("transparencia", 0.5)) * 100))
        self.slider_trans.valueChanged.connect(self._trans)
        p.addWidget(self.slider_trans)
        b_cerrar = BotonGloss("Cerrar", self.tema["acento"])
        b_cerrar.clicked.connect(self.personalizar.hide)
        p.addWidget(b_cerrar)
        self.personalizar.resize(320, 240)
        self.personalizar.move(scr.width() // 2 - 160, 120)

        self.overlay.show()
        self.maestro.show()
        self.avatar.show()

    def _quick_ops(self, ops):
        while self.quick_menu.count():
            item = self.quick_menu.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        for texto, fn in ops:
            b = BotonGloss(texto, self.tema["acento"])
            b.clicked.connect(fn)
            self.quick_menu.addWidget(b)

    def _quick_mas(self):
        self._quick_ops([("Archivos", lambda: self._accion("archivos")),
                         ("Sistema", lambda: self._accion("sistema")),
                         ("Internet", lambda: self._accion("internet")),
                         ("Herramientas", lambda: self._accion("herramientas")),
                         ("Ajustes", self.personalizar_show),
                         ("Volver", lambda: self._quick_ops([
                             ("Volumen", lambda: self._accion("volumen")),
                             ("Mirar pantalla", lambda: self._accion("pantalla")),
                             ("Ajustes", self.personalizar_show),
                             ("Más acciones", self._quick_mas)]))])

    # ------------------------------------------------ interacción
    def toggle(self, nombre):
        v, _ = self.cajones[nombre]
        if v.isVisible():
            v.hide()
        else:
            v.show()
            v.raise_()

    def quick_show(self):
        self.quick.show()
        self.quick.raise_()

    def personalizar_show(self):
        self.personalizar.show()
        self.personalizar.raise_()

    def _accion(self, kind):
        from services.tools import control_equipo
        if kind == "volumen":
            control_equipo._h_control_sistema({"accion": "sonido"})
        elif kind == "sistema":
            control_equipo._h_control_sistema({"accion": "wifi"})
        elif kind == "internet":
            import webbrowser
            webbrowser.open("https://www.google.com")
        elif kind == "archivos":
            import os
            os.startfile(os.path.expanduser("~/Downloads"))
        elif kind == "pantalla":
            control_equipo._h_control_sistema({"accion": "pantalla"})
        elif kind == "herramientas":
            control_equipo._h_control_sistema({"accion": "taskmgr"})

    def _trans(self, val):
        self.config["transparencia"] = val / 100.0
        guardar_configuracion(self.config)
        from view_qt import acrilico_qt
        for w in [self.maestro, self.quick, self.personalizar] + [v for v, _ in self.cajones.values()]:
            acrilico_qt.aplicar_acrilico(w, self.tema.get("claro", False))

    def aplicar_tema(self, nombre):
        if isinstance(nombre, str):
            self.config["tema_interfaz"] = nombre
            guardar_configuracion(self.config)
        self.tema = temas_qt.obtener_tema(self.config)
        set_tema_actual(self.tema)
        QApplication.instance().setStyleSheet(temas_qt.qss(self.tema))
        for w in [self.maestro, self.quick, self.personalizar] + [v for v, _ in self.cajones.values()]:
            w.set_tema(self.tema)
        for b in [self.tab_general, self.tab_programas, self.tab_chat,
                  self.b_preguntar, self.b_inicio]:
            b.set_color(self.tema["acento"])
        for o in [self.o_mic, self.o_left, self.o_star, self.o_right]:
            o.set_color(self.tema["acento"])

    # ------------------------------------------------ chat backend
    def _enviar_chat(self, texto, es_codigo):
        self._buf = ""
        threading.Thread(target=self._worker_chat, args=(texto, es_codigo), daemon=True).start()

    def _worker_chat(self, texto, es_codigo):
        from services import ai_agent
        from services.confirmaciones import confirmaciones
        cfg = cargar_configuracion()
        cfg["_interaccion"] = "constructor" if es_codigo else "chat"
        try:
            with confirmaciones(lambda n, d: self._permiso(n, d)):
                resp = ai_agent.invocar_ia(
                    texto, modo_codigo=es_codigo,
                    on_token=lambda t: self.puente.token.emit(t),
                    permiso_cb=lambda n, d: self._permiso(n, d))
            self.puente.respuesta.emit(resp or "")
        except Exception as exc:
            self.puente.respuesta.emit(f"Error: {exc}")

    def _permiso(self, nombre, detalles):
        ev = threading.Event()
        res = {}
        self.puente.permiso_pedido.emit(nombre, (ev, res))
        ev.wait(60)
        return res.get("ok", False)

    def _ask_permiso(self, nombre, payload):
        ev, res = payload
        r = QMessageBox.question(None, "Permiso ZeraiME",
                                 f"¿Permitir la acción «{nombre}»?",
                                 QMessageBox.Yes | QMessageBox.No)
        res["ok"] = r == QMessageBox.Yes
        ev.set()

    def _on_token(self, t):
        self._buf = t

    def _on_respuesta(self, texto):
        self.cajones["chat"][1].append_ia(texto)