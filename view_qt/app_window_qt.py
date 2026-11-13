"""Ventana principal PySide6 con el motor Frutiger Aero (referencias del escritorio).

Pestañas de cristal laterales/inferior, maestro teal con orbes y pills gel,
cuadro rápido con botones ESTABLES (crear una vez, mostrar/ocultar -> fix 0.3).
Puente con el backend existente mediante señales.
"""

import threading
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QEvent
from PySide6.QtGui import QGuiApplication, QCursor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QApplication, QComboBox, QSlider,
                               QProgressBar, QMenu, QFileDialog, QInputDialog,
                               QTextEdit, QTextBrowser)

from model.config_manager import cargar_configuracion, guardar_configuracion
from view_qt import motor_aero as M
from view_qt import acrilico_qt
from view_qt import paleta_qt
from view_qt.ventana_qt import VentanaAero
from view_qt.avatar_qt import AvatarQt
from view_qt.tabs_qt import PanelGeneral, PanelProgramas, PanelChat


class Puente(QObject):
    token = Signal(str)
    respuesta = Signal(str)
    traza = Signal(object)
    razonamiento = Signal(str)
    dictado = Signal(str)
    wake_comando = Signal(str)
    wake_confirmar = Signal(object)
    wake_estado = Signal(str, str)
    activacion_resultado = Signal(str)
    permiso_pedido = Signal(str, object)


class ZeraiApp(QObject):
    def __init__(self):
        super().__init__()
        self.config = cargar_configuracion()
        paleta_qt.registrar_personalizado()
        self.nombre_tema = self.config.get("tema_interfaz", "Frutiger Aero")
        if self.nombre_tema not in M.TEMAS:
            self.nombre_tema = "Frutiger Aero"
        M.set_tema(self.nombre_tema)
        self.puente = Puente()
        self.puente.token.connect(self._on_token)
        self.puente.respuesta.connect(self._on_respuesta)
        self.puente.traza.connect(self._on_traza)
        self.puente.razonamiento.connect(self._on_razonamiento)
        self.puente.dictado.connect(self._confirmar_dictado)
        self.puente.wake_comando.connect(self._wake_comando)
        self.puente.wake_confirmar.connect(self._wake_confirmar)
        self.puente.wake_estado.connect(self._wake_estado)
        self.puente.activacion_resultado.connect(self._mostrar_activacion)
        self.puente.permiso_pedido.connect(self._ask_permiso)
        self._buf = ""
        self.listener = None
        self._escucha_activa = False
        self._estado_wake = "inactivo"
        self._ultimo_wake_cmd = ("", 0.0)
        self._construir()
        self.aplicar_tema(self.nombre_tema)

    def _construir(self):
        scr = QGuiApplication.primaryScreen().geometry()
        t = M.tok(self.nombre_tema)
        self.overlay = QWidget()
        self.overlay.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.overlay.setAttribute(Qt.WA_TranslucentBackground, True)
        self.overlay.setGeometry(scr)

        self.tab_general = M.TabLateral("General", "left", t, self.overlay, alto=440)
        self.tab_programas = M.TabLateral("Programas", "right", t, self.overlay, alto=440)
        self.tab_chat = M.TabInferior("Chat", t, self.overlay)
        self.tab_general.move(-10, scr.height() // 2 - 220)
        self.tab_programas.move(scr.width() - 74, scr.height() // 2 - 220)
        self.tab_chat.move(scr.width() // 2 - 100, scr.height() - 42)
        self.tab_general.clic.connect(partial(self.toggle, "general"))
        self.tab_programas.clic.connect(partial(self.toggle, "programas"))
        self.tab_chat.clic.connect(partial(self.toggle, "chat"))
        for nombre, tab in (("general", self.tab_general),
                            ("programas", self.tab_programas),
                            ("chat", self.tab_chat)):
            tab.setContextMenuPolicy(Qt.CustomContextMenu)
            tab.customContextMenuRequested.connect(
                lambda pos, n=nombre: self._menu_cajon(n))
        self._atajo_timer = QTimer(self)
        self._atajo_timer.setInterval(200)
        self._atajo_timer.timeout.connect(self._poll_atajo)
        self._atajo_prev = False
        self._atajo_timer.start()

        self.avatar = AvatarQt()
        self.avatar.move(60, scr.height() - 320)
        self._quick_anclado = False
        self.avatar.geometria.connect(self._recolocar_quick)
        self.avatar.hover.connect(self._hover_avatar)
        self._construir_burbuja()
        self.avatar.doble_clic.connect(lambda: self.quick_show(anclado=True))
        self.avatar.clic_derecho.connect(lambda: self.quick_show(anclado=True))
        self._quick_move_timer = QTimer(self)
        self._quick_move_timer.setSingleShot(True)
        self._quick_move_timer.setInterval(160)
        self._quick_move_timer.timeout.connect(self._zerai_junto_quick)
        try:
            from services.voice.voice_output import establecer_callbacks_animacion
            establecer_callbacks_animacion(
                on_inicio=lambda: self.avatar.hablar_iniciar(),
                on_fin=lambda: self.avatar.hablar_detener())
        except Exception:
            pass

        self.maestro = VentanaAero(self.nombre_tema)
        m = self.maestro.raiz
        m.setContentsMargins(8, 8, 8, 8)
        m.setSpacing(4)
        hb = QHBoxLayout()
        hb.setSpacing(4)
        self.o_mic = M.Orbe("mic", t["orb"], 32)
        self.o_play = M.Orbe("play", t["orb"], 26)
        self.o_gear = M.Orbe("gear", t["orb"], 26)
        self.o_close = M.Orbe("close", "#c0392b", 26)
        hb.addWidget(self.o_mic)
        hb.addWidget(self.o_play)
        hb.addWidget(self.o_gear)
        hb.addStretch(1)
        hb.addWidget(self.o_close)
        m.addLayout(hb)
        self.nivel_mic = QProgressBar()
        self.nivel_mic.setFixedHeight(8)
        self.nivel_mic.setValue(0)
        self.nivel_mic.hide()
        hb2 = QHBoxLayout()
        hb2.setSpacing(4)
        self.o_left = M.Orbe("left", t["orb"], 32)
        self.o_star = M.Orbe("star", t["orb"], 56)
        self.o_right = M.Orbe("right", t["orb"], 32)
        hb2.addWidget(self.o_left)
        hb2.addWidget(self.o_star, 0, Qt.AlignCenter)
        hb2.addWidget(self.o_right)
        m.addLayout(hb2)
        hb3 = QHBoxLayout()
        self.b_preguntar = M.Pill("Preguntar", t["pill_a"], t["pill_a"])
        self.b_inicio = M.Pill("Iniciar", t["pill_b"], t["pill_b"])
        hb3.addWidget(self.b_preguntar)
        hb3.addWidget(self.b_inicio)
        m.addLayout(hb3)
        self.o_close.clicked.connect(QApplication.instance().quit)
        self.o_min_action = self.maestro.hide
        self.b_preguntar.clicked.connect(self.quick_show)
        self.b_inicio.clicked.connect(self._ir_inicio)
        self.o_mic.clicked.connect(self._toggle_escucha)
        self.o_play.clicked.connect(self.quick_show)
        self.o_gear.clicked.connect(self.personalizar_show)
        self.o_left.clicked.connect(lambda: self._cambiar_vista(-1))
        self.o_right.clicked.connect(lambda: self._cambiar_vista(1))
        self.o_star.clicked.connect(self._toggle_avatar)
        for w, tip in ((self.o_mic, "Escucha continua: di \"Zerai\" + tu mensaje"),
                       (self.o_play, "Hablar ahora / abrir Preguntar"),
                       (self.o_gear, "Personalizar interfaz y temas"),
                       (self.o_close, "Cerrar ZeraiME"),
                       (self.o_left, "Vista anterior"),
                       (self.o_right, "Vista siguiente"),
                       (self.o_star, "Mostrar/ocultar avatar"),
                       (self.b_preguntar, "Abrir cuadro Preguntar"),
                       (self.b_inicio, "Devolver a Zerai a su posición inicial")):
            w.setToolTip(tip)
            w.setAccessibleName(tip)
        self.maestro.adjustSize()
        self.maestro.move(scr.width() - self.maestro.width() - 16,
                          scr.height() - self.maestro.height() - 16)

        self.cajones = {}
        for nombre, panel in (("general", PanelGeneral), ("programas", PanelProgramas),
                              ("chat", PanelChat)):
            v = VentanaAero(self.nombre_tema)
            cont = panel(self.nombre_tema)
            v.raiz.addWidget(cont)
            v.resize(340, 460)
            self.cajones[nombre] = (v, cont)
        self.cajones["general"][0].move(8, 90)
        self.cajones["programas"][0].move(scr.width() - 348, 90)
        self.cajones["chat"][0].move(scr.width() // 2 - 170, scr.height() - 500)
        self.cajones["general"][1].avatar_cambiado.connect(self.avatar.cargar)
        self.cajones["general"][1].escucha_cambiada.connect(self._set_escucha)
        self.cajones["general"][1].probar_activacion.connect(self._probar_activacion)
        self.cajones["chat"][1].enviar.connect(self._enviar_chat)
        self.cajones["chat"][1].detener.connect(self._detener)
        self.cajones["chat"][1].separar.connect(self._toggle_separar_chat)
        chatp = self.cajones["chat"][1]
        chatp.chk_api.currentTextChanged.connect(
            lambda v: self._set_api(self._rol_ui(), v == "API"))
        chatp.combo_modo.currentTextChanged.connect(lambda _: self._sync_api_labels())
        chatp.config_api.connect(self._abrir_config_api)
        chatp.nuevo_chat.connect(self._nuevo_chat)
        chatp.regenerar.connect(
            lambda tx: self._enviar_chat(tx, chatp.combo_modo.currentText() == "Código", []))
        chatp.revocar_permisos.connect(self._revocar_permisos)
        chatp.buscar_internet.connect(self._buscar_internet)
        chatp.enviar_imagen.connect(self._enviar_imagen)
        chatp.buscador_archivos.connect(self._buscador_archivos)
        chatp.depurador.connect(self._depurador)

        self._construir_quick()
        self._construir_personalizar()

        self.overlay.show()
        self.maestro.show()
        self.avatar.show()
        self.listener = None
        self._escucha_activa = bool(self.config.get("escucha_continua_activa", False))
        self._pintar_mic()
        if self._escucha_activa:
            QTimer.singleShot(600, lambda: self._set_escucha(True))
        try:
            from services.voice.voice_output import suscribirse_a_habla
            suscribirse_a_habla(on_inicio=lambda: self._notificar_tts(True),
                                on_fin=lambda: self._notificar_tts(False))
        except Exception:
            pass

    def _construir_burbuja(self):
        t = M.tok(self.nombre_tema)
        self.burbuja = VentanaAero(self.nombre_tema)
        b = self.burbuja.raiz
        b.setContentsMargins(8, 8, 8, 8)
        b.setSpacing(4)
        self.burbuja_entrada = QTextEdit()
        self.burbuja_entrada.setPlaceholderText("Escríbele a Zerai…")
        self.burbuja_entrada.setFixedHeight(44)
        self.burbuja_entrada.installEventFilter(self)
        b.addWidget(self.burbuja_entrada)
        hb = QHBoxLayout()
        b_env = M.BotonGel("Enviar", t["tab"], alto=24)
        b_amp = M.BotonGel("Ampliar", t["tab"], alto=24)
        b_env.clicked.connect(self._burbuja_enviar)
        b_amp.clicked.connect(self._burbuja_ampliar)
        hb.addWidget(b_env)
        hb.addWidget(b_amp)
        hb.addStretch(1)
        b.addLayout(hb)
        self.burbuja.resize(300, 110)
        self.burbuja.hide()
        self._burbuja_in = QTimer(self)
        self._burbuja_in.setSingleShot(True)
        self._burbuja_in.setInterval(150)
        self._burbuja_in.timeout.connect(self._mostrar_burbuja)
        self._burbuja_out = QTimer(self)
        self._burbuja_out.setSingleShot(True)
        self._burbuja_out.setInterval(500)
        self._burbuja_out.timeout.connect(self._ocultar_burbuja)

    def _hover_avatar(self, sobre):
        if sobre:
            self._burbuja_out.stop()
            self._burbuja_in.start()
        else:
            self._burbuja_in.stop()
            self._burbuja_out.start()

    def _mostrar_sin_activar(self, w):
        import ctypes
        hwnd = int(w.winId())
        u = ctypes.windll.user32
        estilo = u.GetWindowLongW(hwnd, -20)
        u.SetWindowLongW(hwnd, -20, estilo | 0x08000000)
        try:
            w.show()
            w.raise_()
        finally:
            u.SetWindowLongW(hwnd, -20, estilo)

    def _junto_burbuja(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        ax = self.avatar.x() + self.avatar.width() + 8
        if ax + self.burbuja.width() > scr.right():
            ax = max(scr.x(), self.avatar.x() - self.burbuja.width() - 8)
        ay = max(scr.y(), min(self.avatar.y() - 20, scr.bottom() - self.burbuja.height()))
        return ax, ay

    def _mostrar_burbuja(self):
        if self.quick.isVisible():
            return
        self.burbuja.move(*self._junto_burbuja())
        self._mostrar_sin_activar(self.burbuja)

    def _ocultar_burbuja(self):
        if self.burbuja.underMouse():
            return
        self.burbuja.hide()

    def _burbuja_enviar(self):
        texto = self.burbuja_entrada.toPlainText().strip()
        if not texto:
            return
        self.burbuja_entrada.clear()
        es_codigo = self.quick_modo.currentText() == "Código"
        modo = ("constructor" if self.quick_submodo.currentText() == "Constructor"
                else "codigo") if es_codigo else "chat"
        self.cajones["chat"][1].append_user(texto)
        self._enviar_chat(texto, es_codigo, [], modo)
        self.burbuja.hide()

    def _burbuja_ampliar(self):
        borrador = self.burbuja_entrada.toPlainText()
        if borrador and not self.quick_entrada.toPlainText():
            self.quick_entrada.setPlainText(borrador)
        self.burbuja.hide()
        self.quick_show(anclado=True)

    def _construir_quick(self):
        t = M.tok(self.nombre_tema)
        self.quick = VentanaAero(self.nombre_tema)
        q = self.quick.raiz
        q.setSpacing(4)
        q.addWidget(M.titulo_glow("Escríbele a Zerai", 13))
        self.quick_proyecto = QWidget()
        lp = QHBoxLayout(self.quick_proyecto)
        lp.setContentsMargins(0, 0, 0, 0)
        self.quick_ruta = QLabel("")
        b_proy = M.BotonGel("Proyecto…", t["tab"], alto=24)
        b_ses = M.BotonGel("Sesiones", t["tab"], alto=24)
        b_rea = M.BotonGel("Reanudar", t["tab"], alto=24)
        b_proy.clicked.connect(self._quick_proyecto)
        b_ses.clicked.connect(self._quick_sesiones)
        b_rea.clicked.connect(self._quick_reanudar)
        lp.addWidget(self.quick_ruta, 1)
        lp.addWidget(b_proy)
        lp.addWidget(b_ses)
        lp.addWidget(b_rea)
        self.quick_proyecto.hide()
        q.addWidget(self.quick_proyecto)
        self.quick_entrada = QTextEdit()
        self.quick_entrada.setPlaceholderText("Escribe tu mensaje...")
        self.quick_entrada.setFixedHeight(40)
        self.quick_entrada.installEventFilter(self)
        self.quick_entrada.textChanged.connect(self._quick_altura)
        q.addWidget(self.quick_entrada)
        self.quick_chips = QLabel("")
        self.quick_chips.setWordWrap(True)
        self.quick_chips.hide()
        q.addWidget(self.quick_chips)
        hb = QHBoxLayout()
        self.quick_modo = QComboBox()
        self.quick_modo.addItems(["Chat", "Código"])
        self.quick_modo.setFixedWidth(76)
        self.quick_modo.currentTextChanged.connect(self._quick_modo)
        self.quick_submodo = QComboBox()
        self.quick_submodo.addItems(["Simple", "Constructor"])
        self.quick_submodo.setFixedWidth(95)
        self.quick_submodo.hide()
        self.quick_submodo.currentTextChanged.connect(self._quick_modo)
        self.quick_api = M.BotonGel("Local", t["tab"], alto=24)
        self.quick_api.setFixedWidth(64)
        self.quick_api.clicked.connect(self._quick_toggle_api)
        self.quick_accion = M.BotonGel("Acción", t["tab"], alto=24)
        self.quick_accion.setFixedWidth(70)
        self.quick_accion.clicked.connect(self._quick_ver_mas)
        hb.addWidget(self.quick_modo)
        hb.addWidget(self.quick_submodo)
        hb.addWidget(self.quick_api)
        hb.addWidget(self.quick_accion)
        hb.addStretch(1)
        q.addLayout(hb)
        self.quick_main = QWidget()
        lm = QVBoxLayout(self.quick_main)
        lm.setContentsMargins(0, 0, 0, 0)
        lm.setSpacing(3)
        self.quick_mas = QWidget()
        lmas = QVBoxLayout(self.quick_mas)
        lmas.setContentsMargins(0, 0, 0, 0)
        lmas.setSpacing(3)
        self._quick_btns = {}
        main_ops = [("volumen", "Volumen", partial(self._accion, "volumen")),
                    ("pantalla", "Mirar pantalla", partial(self._accion, "pantalla")),
                    ("ajustes", "Ajustes", self.personalizar_show),
                    ("mas", "Más acciones", self._quick_ver_mas)]
        mas_ops = [("archivos", "Archivos", partial(self._accion, "archivos")),
                   ("sistema", "Sistema", partial(self._accion, "sistema")),
                   ("internet", "Internet", partial(self._accion, "internet")),
                   ("herramientas", "Herramientas", partial(self._accion, "herramientas")),
                   ("captura", "Captura de pantalla", self._captura),
                   ("orden", "Ordenar carpeta…", self._orden),
                   ("hablar", "Hablar ahora (mic)", self._hablar_ahora),
                   ("ajustes2", "Ajustes", self.personalizar_show),
                   ("volver", "Volver", self._quick_ver_main)]
        for clave, texto, fn in main_ops:
            b = M.BotonGel(texto, t["tab"], alto=26)
            b.setObjectName("quick_" + clave)
            b.clicked.connect(fn)
            lm.addWidget(b)
            self._quick_btns[clave] = b
        for clave, texto, fn in mas_ops:
            b = M.BotonGel(texto, t["tab"], alto=26)
            b.setObjectName("quick_" + clave)
            b.clicked.connect(fn)
            lmas.addWidget(b)
            self._quick_btns[clave] = b
        q.addWidget(self.quick_main)
        q.addWidget(self.quick_mas)
        self.quick_mas.hide()
        self.quick_resultado = QWidget()
        lr = QVBoxLayout(self.quick_resultado)
        lr.setContentsMargins(0, 0, 0, 0)
        lr.setSpacing(3)
        hb_resp = QHBoxLayout()
        b_cop = M.BotonGel("Copiar", t["tab"], alto=24)
        b_amp = M.BotonGel("Ampliar", t["tab"], alto=24)
        b_act = M.BotonGel("Actividad", t["tab"], alto=24)
        b_ple = M.BotonGel("Plegar", t["tab"], alto=24)
        b_cop.clicked.connect(self._quick_copiar)
        b_amp.clicked.connect(self._quick_ampliar)
        b_act.clicked.connect(self._quick_actividad)
        b_ple.clicked.connect(self.quick_resultado.hide)
        for b in (b_cop, b_amp, b_act, b_ple):
            hb_resp.addWidget(b)
        hb_resp.addStretch(1)
        lr.addLayout(hb_resp)
        self.quick_respuesta = QTextBrowser()
        self.quick_respuesta.setOpenExternalLinks(False)
        self.quick_respuesta.setFixedHeight(150)
        lr.addWidget(self.quick_respuesta)
        self.quick_resultado.hide()
        q.addWidget(self.quick_resultado)
        self.quick_estado = QLabel("")
        q.addWidget(self.quick_estado)
        hb2 = QHBoxLayout()
        self.quick_adj = M.BotonGel("Adjuntar…", t["tab"], alto=26)
        self.quick_adj.clicked.connect(self._quick_adjuntar)
        hb2.addWidget(self.quick_adj)
        hb2.addStretch(1)
        self.quick_send = M.BotonGel("Enviar", t["tab"])
        self.quick_send.setFixedWidth(80)
        self.quick_send.clicked.connect(self._quick_enviar)
        hb2.addWidget(self.quick_send)
        q.addLayout(hb2)
        self.quick.resize(340, 430)
        self.quick.movida.connect(self._on_quick_movida)
        self.quick.setAcceptDrops(True)
        self.quick.installEventFilter(self)
        self.burbuja.installEventFilter(self)
        self._quick_adjuntos = []
        self._quick_traza = []
        self._quick_respuesta_txt = ""

    def _quick_altura(self):
        lineas = self.quick_entrada.document().blockCount()
        self.quick_entrada.setFixedHeight(min(130, 40 + 18 * (max(1, lineas) - 1)))

    def _quick_modo(self, *_):
        codigo = self.quick_modo.currentText() == "Código"
        self.quick_submodo.setVisible(codigo)
        constructor = codigo and self.quick_submodo.currentText() == "Constructor"
        self.quick_proyecto.setVisible(constructor)
        if constructor:
            from utils.workspace import ruta_base
            self.quick_ruta.setText(Path(ruta_base()).name)
        self._sync_api_labels()

    def _quick_enviar(self):
        texto = self.quick_entrada.toPlainText().strip()
        if not texto and not self._quick_adjuntos:
            return
        adj = list(self._quick_adjuntos)
        self._quick_adjuntos = []
        self._quick_chips()
        self.quick_entrada.clear()
        es_codigo = self.quick_modo.currentText() == "Código"
        modo = ("constructor" if self.quick_submodo.currentText() == "Constructor"
                else "codigo") if es_codigo else "chat"
        self.cajones["chat"][1].append_user(texto)
        self.quick_estado.setText("Generando")
        self._enviar_chat(texto, es_codigo, adj, modo)

    def _quick_adjuntar(self):
        rutas, _ = QFileDialog.getOpenFileNames(self.quick, "Adjuntar archivos", "",
                                                "Todos (*.*)")
        self._agregar_adjuntos_quick(rutas)

    def _agregar_adjuntos_quick(self, rutas):
        for r in rutas:
            if r not in self._quick_adjuntos and len(self._quick_adjuntos) < 8:
                self._quick_adjuntos.append(r)
        self._quick_chips()

    def _quick_chips(self):
        if not self._quick_adjuntos:
            self.quick_chips.hide()
            self.quick_chips.setText("")
            return
        self.quick_chips.show()
        self.quick_chips.setText("📎 " + " · ".join(Path(r).name for r in self._quick_adjuntos))

    def _quick_proyecto(self):
        d = QFileDialog.getExistingDirectory(self.quick, "Carpeta de proyecto")
        if d:
            self.config["ruta_archivos"] = d
            guardar_configuracion(self.config)
            self.quick_ruta.setText(Path(d).name)

    def _quick_sesiones(self):
        self.toggle("chat")

    def _quick_reanudar(self):
        from services.tools import cache_proyecto
        sid = cache_proyecto.sesion_activa_id()
        if not sid:
            return
        cache_proyecto.marcar_continuacion()
        self.quick_modo.setCurrentText("Código")
        self.quick_submodo.setCurrentText("Constructor")
        texto = ("Continúa el trabajo pendiente de esta sesión. "
                 "Comprueba el estado en disco antes de cambiar archivos.")
        self.cajones["chat"][1]._cargar_sesion(sid)
        self.cajones["chat"][1].append_user(texto)
        self.quick_estado.setText("Reanudando…")
        self._enviar_chat(texto, True, [], "constructor")

    def _quick_copiar(self):
        QApplication.clipboard().setText(self._quick_respuesta_txt)
        self.quick_estado.setText("Copiado")

    def _quick_ampliar(self):
        self.toggle("chat")

    def _quick_actividad(self):
        from pprint import pformat
        texto = "\n\n".join(pformat(ev, sort_dicts=False) for ev in self._quick_traza)
        self.cajones["chat"][1].set_traza(texto or "Aún no hay actividad de herramientas.")
        self.toggle("chat")

    def eventFilter(self, obj, e):
        if not hasattr(self, "quick_entrada"):
            return super().eventFilter(obj, e)
        if obj is self.quick_entrada and e.type() == QEvent.KeyPress:
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
                self._quick_enviar()
                return True
        if obj is self.burbuja_entrada and e.type() == QEvent.KeyPress:
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
                self._burbuja_enviar()
                return True
        if obj is self.burbuja and e.type() == QEvent.Enter:
            self._burbuja_out.stop()
        if obj is self.burbuja and e.type() == QEvent.Leave:
            self._burbuja_out.start()
        if obj is self.quick and e.type() == QEvent.DragEnter:
            if e.mimeData().hasUrls():
                e.acceptProposedAction()
                return True
        if obj is self.quick and e.type() == QEvent.Drop:
            rutas = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            self._agregar_adjuntos_quick(rutas)
            e.acceptProposedAction()
            return True
        return super().eventFilter(obj, e)

    def _quick_ver_mas(self):
        self.quick_main.hide()
        self.quick_mas.show()

    def _quick_ver_main(self):
        self.quick_mas.hide()
        self.quick_main.show()

    def _construir_personalizar(self):
        self.personalizar = VentanaAero(self.nombre_tema)
        p = self.personalizar.raiz
        p.addWidget(M.titulo_glow("Tema", 13))
        self.combo_tema = QComboBox()
        temas = list(M.TEMAS)
        if "Personalizado" not in temas:
            temas.append("Personalizado")
        self.combo_tema.addItems(temas)
        self.combo_tema.setCurrentText(self.nombre_tema)
        self.combo_tema.currentTextChanged.connect(self.aplicar_tema)
        p.addWidget(self.combo_tema)
        p.addWidget(QLabel("Transparencia (tinte acrílico)"))
        self.slider_trans = QSlider(Qt.Horizontal)
        self.slider_trans.setRange(0, 100)
        self.slider_trans.setValue(int(float(self.config.get("transparencia", 0.5)) * 100))
        self.slider_trans.valueChanged.connect(self._trans)
        p.addWidget(self.slider_trans)
        b = M.BotonGel("Cerrar", M.tok(self.nombre_tema)["tab"])
        b.clicked.connect(self.personalizar.hide)
        p.addWidget(b)
        b_api = M.BotonGel("Configuración API", M.tok(self.nombre_tema)["tab"])
        b_api.clicked.connect(self._abrir_config_api)
        p.addWidget(b_api)
        b_pal = M.BotonGel("Tema personalizado…", M.tok(self.nombre_tema)["tab"])
        b_pal.clicked.connect(self._abrir_paleta)
        p.addWidget(b_pal)
        self.personalizar.resize(320, 280)
        scr = QGuiApplication.primaryScreen().geometry()
        self.personalizar.move(scr.width() // 2 - 160, 120)

    def toggle(self, nombre):
        v, _ = self.cajones[nombre]
        if v.isVisible():
            if self.config.get(f"cajon_fijado_{nombre}", False):
                return
            v.hide()
            if nombre == "chat":
                self._chat_separado = False
                scr = QGuiApplication.primaryScreen().geometry()
                v.resize(340, 460)
                v.move(scr.width() // 2 - 170, scr.height() - 500)
        else:
            v.show()
            v.raise_()

    def _cerrar_cajon(self, nombre):
        self.config[f"cajon_fijado_{nombre}"] = False
        guardar_configuracion(self.config)
        v, _ = self.cajones[nombre]
        v.hide()

    def _menu_cajon(self, nombre):
        v, _ = self.cajones[nombre]
        m = QMenu()
        visible = v.isVisible()
        if visible:
            m.addAction("Cerrar", lambda: self._cerrar_cajon(nombre))
        else:
            m.addAction("Abrir", lambda: self.toggle(nombre))
        tamanos = [("Pequeña", (300, 380)), ("Mediana", (340, 460))]
        tamanos.append(("Grande", (900, 640) if nombre == "chat" else (520, 640)))
        sub = m.addMenu("Tamaño")
        for etiqueta, tam in tamanos:
            sub.addAction(etiqueta, lambda t=tam, n=nombre: self._tamano_cajon(n, t))
        mov = m.addMenu("Mover")
        mov.addAction("Izquierda", lambda n=nombre: self._mover_cajon(n, "izq"))
        mov.addAction("Derecha", lambda n=nombre: self._mover_cajon(n, "der"))
        mov.addAction("Abajo", lambda n=nombre: self._mover_cajon(n, "abajo"))
        fijado = self.config.get(f"cajon_fijado_{nombre}", False)
        m.addAction("Desfijar" if fijado else "Fijar",
                    lambda n=nombre: self._alternar_fijar(n))
        m.exec(QCursor.pos())

    def _tamano_cajon(self, nombre, tam):
        v, _ = self.cajones[nombre]
        v.resize(*tam)
        self._mover_cajon(nombre, "abajo" if nombre == "chat" else
                          "der" if nombre == "programas" else "izq")

    def _mover_cajon(self, nombre, lado):
        v, _ = self.cajones[nombre]
        scr = QGuiApplication.primaryScreen().availableGeometry()
        w, h = v.width(), v.height()
        if lado == "izq":
            v.move(8, max(8, (scr.height() - h) // 2))
        elif lado == "der":
            v.move(scr.width() - w - 8, max(8, (scr.height() - h) // 2))
        else:
            v.move(max(8, (scr.width() - w) // 2), scr.height() - h - 40)
        v.raise_()

    def _alternar_fijar(self, nombre):
        clave = f"cajon_fijado_{nombre}"
        self.config[clave] = not self.config.get(clave, False)
        guardar_configuracion(self.config)
        if self.config[clave]:
            v, _ = self.cajones[nombre]
            v.show()
            v.raise_()

    def _poll_atajo(self):
        import ctypes
        u = ctypes.windll.user32
        pulsado = all(u.GetAsyncKeyState(k) & 0x8000 for k in (0x11, 0x12, 0x20))
        if pulsado and not self._atajo_prev:
            if self.quick.isVisible():
                self.quick.hide()
            else:
                self.quick_show()
        self._atajo_prev = pulsado

    def _abrir_config_api(self):
        from view_qt.api_settings_qt import DialogoApiQt
        dlg = DialogoApiQt(self.nombre_tema)
        dlg.exec()

    def _abrir_paleta(self):
        dlg = paleta_qt.DialogoPaleta(self.config, self.aplicar_tema)
        dlg.exec()

    def _nuevo_chat(self):
        from services.tools import cache_proyecto
        cache_proyecto.nueva_sesion("", "chat")
        self.cajones["chat"][1]._refrescar_sesiones()

    def _buscar_internet(self, texto):
        def w():
            from services.investigacion import investigar
            r = investigar(texto or "consulta", profundidad="rapida")
            self.puente.respuesta.emit(r)
        threading.Thread(target=w, daemon=True).start()

    def _enviar_imagen(self, ruta):
        def w():
            try:
                from services import image_vision as iv
                perfil = iv.preparar_vision("chat", bool(self.config.get("modo_api_chat", False)))
                desc = iv.analizar_imagen_elegida(ruta, "Describe la imagen.", perfil)
            except Exception as exc:
                desc = f"[visión no disponible: {exc}]"
            self.puente.respuesta.emit(f"Imagen {ruta}:\n{desc}")
        threading.Thread(target=w, daemon=True).start()

    def _buscador_archivos(self):
        from PySide6.QtWidgets import QInputDialog
        q, ok = QInputDialog.getText(None, "Buscador de archivos",
                                     "Consulta (nombre/tipo/fecha):")
        if not ok or not q:
            return
        from services import file_index_sqlite as fis
        datos = fis.buscar(q, limite=20)
        self.cajones["chat"][1].append_ia(fis.formatear_reporte(q, datos))

    def _depurador(self):
        from PySide6.QtWidgets import QInputDialog
        codigo, ok = QInputDialog.getMultiLineText(None, "Depurador", "Pega el código:")
        if not ok or not codigo:
            return
        self._enviar_chat("Revisa y corrige este código:\n" + codigo, True, [])

    def _toggle_separar_chat(self):
        v, _ = self.cajones["chat"]
        scr = QGuiApplication.primaryScreen().geometry()
        self._chat_separado = not getattr(self, "_chat_separado", False)
        if self._chat_separado:
            v.resize(900, 640)
            v.move(scr.width() // 2 - 450, max(40, scr.height() // 2 - 320))
        else:
            v.resize(340, 460)
            v.move(scr.width() // 2 - 170, scr.height() - 500)
        v.raise_()

    def quick_show(self, anclado=False):
        self.burbuja.hide()
        self._quick_anclado = anclado
        if anclado:
            self.quick.move(*self._junto_avatar())
        self.quick.show()
        self.quick.raise_()
        self.quick.activateWindow()
        self.quick_entrada.setFocus()
        if not anclado:
            self._zerai_junto_quick()

    def _junto_avatar(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        ax = self.avatar.x() + self.avatar.width() + 8
        if ax + self.quick.width() > scr.right():
            ax = max(scr.x(), self.avatar.x() - self.quick.width() - 8)
        ay = max(scr.y(), min(self.avatar.y() - 40, scr.bottom() - self.quick.height()))
        return ax, ay

    def _recolocar_quick(self):
        if self.quick.isVisible() and self._quick_anclado:
            self.quick.move(*self._junto_avatar())
        if self.burbuja.isVisible():
            self.burbuja.move(*self._junto_burbuja())

    def _lado_libre(self, w):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        aw, ah = self.avatar.width(), self.avatar.height()
        x = w.x() + w.width() + 10
        if x + aw > scr.right():
            x = max(scr.x(), w.x() - aw - 10)
        y = min(w.y() + w.height() - ah, scr.bottom() - ah)
        return x, y

    def _zerai_junto_quick(self):
        if self.quick.isVisible():
            self.avatar.caminar_hasta(*self._lado_libre(self.quick))

    def _on_quick_movida(self):
        if not self._quick_anclado:
            self._quick_move_timer.start()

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

    def _captura(self):
        def w():
            from services.tools import control_equipo
            self.puente.respuesta.emit(
                control_equipo._h_control_sistema({"accion": "captura"}))
        threading.Thread(target=w, daemon=True).start()

    def _orden(self):
        accion, ok = QInputDialog.getItem(
            None, "Ordenar carpeta", "Acción:",
            ["Ordenar carpeta…", "Deshacer última orden"], 0, False)
        if not ok:
            return
        if accion.startswith("Deshacer"):
            def w():
                from services.tools import control_equipo
                self.puente.respuesta.emit(
                    control_equipo._h_organizar_archivos({"accion": "deshacer"}))
            threading.Thread(target=w, daemon=True).start()
            return
        carpeta = QFileDialog.getExistingDirectory(
            None, "Carpeta a ordenar", self.config.get("ruta_archivos", ""))
        if not carpeta:
            return
        reglas, ok = QInputDialog.getMultiLineText(
            None, "Reglas de organización",
            "Reglas JSON (vacío = clasificar por tipo):", "")
        if not ok:
            return
        def w():
            from services.tools import control_equipo
            self.puente.respuesta.emit(control_equipo._h_organizar_archivos(
                {"carpeta": carpeta, "reglas": reglas or None}))
        threading.Thread(target=w, daemon=True).start()

    def _hablar_ahora(self):
        def w():
            import time
            from services.voice import voice_input as vi
            vi.iniciar_grabacion()
            time.sleep(4)
            audio = vi.detener_grabacion()
            res = vi.procesar_audio(audio)
            self.puente.dictado.emit((res or {}).get("texto", ""))
        threading.Thread(target=w, daemon=True).start()

    def _confirmar_dictado(self, texto):
        if not texto:
            QMessageBox.information(None, "Dictado", "No reconocí ningún mensaje.")
            return
        texto, ok = QInputDialog.getMultiLineText(
            None, "Confirmar dictado", "Revisa y edita antes de enviar:", texto)
        if not ok or not texto.strip():
            return
        if not self.cajones["chat"][0].isVisible():
            self.toggle("chat")
        self.cajones["chat"][1].append_user(texto)
        es_codigo = self.quick_modo.currentText() == "Código"
        self._enviar_chat(texto, es_codigo, [])

    def _ir_inicio(self):
        scr = QGuiApplication.primaryScreen().geometry()
        self.avatar.move(60, scr.height() - 320)

    def _toggle_avatar(self):
        if self.avatar.isVisible():
            self.avatar.hide()
        else:
            self.avatar.show()

    def _toggle_escucha(self):
        self._set_escucha(not getattr(self, "_escucha_activa", False))

    def _set_escucha(self, activa):
        activa = bool(activa)
        self._escucha_activa = activa
        self.config["escucha_continua_activa"] = activa
        guardar_configuracion(self.config)
        try:
            self.cajones["general"][1].ck_escucha.blockSignals(True)
            self.cajones["general"][1].ck_escucha.setChecked(activa)
            self.cajones["general"][1].ck_escucha.blockSignals(False)
        except Exception:
            pass
        if activa:
            self._iniciar_listener()
        if self.listener is not None:
            try:
                self.listener.set_activo(activa)
            except Exception:
                pass
        self._pintar_mic()

    def _iniciar_listener(self):
        if self.listener is not None:
            return
        try:
            from services.voice.wake_word import WakeWordListener
            self.listener = WakeWordListener(
                on_comando=lambda texto: self.puente.wake_comando.emit(texto),
                on_confirmar=lambda res: self.puente.wake_confirmar.emit(res),
                on_estado=lambda estado, detalle="": self.puente.wake_estado.emit(estado, detalle))
            self.listener.iniciar()
        except Exception:
            self.listener = None

    def _notificar_tts(self, hablando):
        if self.listener is not None:
            try:
                self.listener.notificar_tts(hablando)
            except Exception:
                pass

    def _pintar_mic(self):
        estado = getattr(self, "_estado_wake", "inactivo")
        if not self._escucha_activa:
            color = "#7a7a7a"
        elif estado in ("error_modelo",):
            color = "#B94A48"
        elif estado in ("cargando_modelo",):
            color = "#e0a458"
        elif estado in ("capturando", "interrumpido"):
            color = "#2f9e44"
        else:
            color = M.tok(self.nombre_tema)["orb"]
        self.o_mic.set_color(color)
        nombre = self.config.get("palabra_activacion") or self.config.get("nombre_ia", "Zerai")
        self.o_mic.setToolTip(
            f"Escucha continua ({estado}): di “{nombre}” + tu mensaje")

    def _wake_comando(self, texto):
        import time
        from services.voice.wake_word import es_comando_repetible
        ahora = time.monotonic()
        repetible = es_comando_repetible(texto, self.config.get("programas", {}))
        ultimo_texto, ultimo_tiempo = getattr(self, "_ultimo_wake_cmd", ("", 0.0))
        if not repetible and texto == ultimo_texto and (ahora - ultimo_tiempo) < 25.0:
            return
        self._ultimo_wake_cmd = (texto, ahora)
        if not self.cajones["chat"][0].isVisible():
            self.toggle("chat")
        self.cajones["chat"][1].append_user(texto)
        self._enviar_chat(texto, False, [])

    def _wake_confirmar(self, resultado):
        texto = (resultado or {}).get("texto", "")
        self._confirmar_dictado(texto)

    def _wake_estado(self, estado, detalle):
        self._estado_wake = estado
        self._pintar_mic()
        if estado in ("capturando", "interrumpido", "cargando_modelo", "error_modelo"):
            self.quick_entrada.setPlaceholderText({
                "capturando": "Te escucho… dicta tu mensaje",
                "interrumpido": "Me detuve: te escucho",
                "cargando_modelo": "Preparando escucha continua…",
                "error_modelo": "Escucha continua no disponible",
            }.get(estado, ""))

    def _probar_activacion(self):
        try:
            self.cajones["general"][1]._guardar_identidad()
            self.config = cargar_configuracion()
        except Exception:
            pass
        if self.listener is not None:
            try:
                self.listener.set_activo(False)
            except Exception:
                pass
        resultado = {"texto": "", "detectado": False}
        from services.voice.wake_word import WakeWordListener
        temp = WakeWordListener(
            on_comando=lambda texto: resultado.update(texto=texto, detectado=True),
            on_estado=lambda *_: None)
        temp.iniciar(forzar_activo=True)

        def w():
            import time
            time.sleep(10)
            temp.detener()
            texto = resultado["texto"]
            if texto:
                msg = f"Detectada. Comando: «{texto}»"
            elif resultado["detectado"]:
                msg = "Detectada sin comando."
            else:
                msg = "No detecté la palabra de activación."
            self.puente.activacion_resultado.emit(msg)
            if self._escucha_activa and self.listener is not None:
                try:
                    self.listener.set_activo(True)
                except Exception:
                    pass
        threading.Thread(target=w, daemon=True).start()

    def _mostrar_activacion(self, texto):
        QMessageBox.information(None, "Prueba de activación", texto)

    def _cambiar_vista(self, delta):
        self._paso_vista = (getattr(self, "_paso_vista", 0) + int(delta)) % 4
        p = self._paso_vista
        tabs_vis = p in (0, 1)
        avatar_vis = p in (0, 3)
        for tab in (self.tab_general, self.tab_programas, self.tab_chat):
            tab.setVisible(tabs_vis)
        self.avatar.setVisible(avatar_vis)

    def _trans(self, val):
        self.config["transparencia"] = val / 100.0
        guardar_configuracion(self.config)
        for w in [self.maestro, self.quick, self.personalizar, self.burbuja] + [v for v, _ in self.cajones.values()]:
            acrilico_qt.preparar_nativa(w, w.claro)

    def aplicar_tema(self, nombre):
        if nombre == "Personalizado" and not paleta_qt.registrar_personalizado():
            self._abrir_paleta()
            return
        if nombre not in M.TEMAS:
            return
        self.nombre_tema = nombre
        self.config["tema_interfaz"] = nombre
        guardar_configuracion(self.config)
        M.set_tema(nombre)
        QApplication.instance().setStyleSheet(M.qss(nombre))
        t = M.tok(nombre)
        for w in [self.maestro, self.quick, self.personalizar, self.burbuja] + [v for v, _ in self.cajones.values()]:
            w.set_tema(nombre)
        c = M._c(t["master_a"])
        self.maestro._vidrio = (c.red(), c.green(), c.blue())
        self.maestro.update()
        for tab in (self.tab_general, self.tab_programas):
            tab._t = t
            tab.update()
        self.tab_chat._t = t
        self.tab_chat.update()
        for o in (self.o_mic, self.o_play, self.o_gear, self.o_left, self.o_star, self.o_right):
            o.set_color(t["orb"])
        for b in list(self._quick_btns.values()) + [self.quick_api, self.quick_accion, self.quick_send]:
            b._a, b._b = M._c(t["tab"]).lighter(160).name(), t["tab"]
            b.update()
        for _, cont in self.cajones.values():
            if hasattr(cont, "set_tema"):
                cont.set_tema(nombre)

    # ------------------------------------------------ control de turnos / proveedor
    def _rol_ui(self):
        try:
            if getattr(self, "quick", None) is not None and self.quick.isVisible():
                return "codigo" if self.quick_modo.currentText() == "Código" else "chat"
            return "codigo" if self.cajones["chat"][1].combo_modo.currentText() == "Código" else "chat"
        except Exception:
            return "chat"

    def _set_api(self, rol, activo):
        self.config["modo_api_" + rol] = bool(activo)
        guardar_configuracion(self.config)
        self._sync_api_labels()

    def _sync_api_labels(self):
        rol = self._rol_ui()
        activo = bool(self.config.get("modo_api_" + rol, False))
        etiqueta = "API" if activo else "Local"
        self.quick_api.setText(etiqueta)
        self.quick_api.setFixedWidth(64)
        chatp = self.cajones["chat"][1]
        chatp.chk_api.blockSignals(True)
        chatp.chk_api.setCurrentText(etiqueta)
        chatp.chk_api.blockSignals(False)

    def _quick_toggle_api(self):
        rol = self._rol_ui()
        self._set_api(rol, not self.config.get("modo_api_" + rol, False))

    def _enviar_chat(self, texto, es_codigo, adjuntos=None, modo=None):
        modo = modo or ("constructor" if es_codigo else "chat")
        self._buf = ""
        self._run_id = getattr(self, "_run_id", 0) + 1
        rid = self._run_id
        threading.Thread(target=self._worker_chat,
                         args=(texto, es_codigo, adjuntos or [], modo, rid),
                         daemon=True).start()

    def _preparar_adjuntos(self, rutas, rol="chat"):
        from utils.file_reader import extraer_texto_archivo
        from services import image_vision as iv
        partes = []
        api = bool(self.config.get("modo_api_" + rol, False))
        for r in rutas:
            try:
                if r.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")):
                    try:
                        perfil = iv.preparar_vision(rol, api)
                        desc = iv.analizar_imagen_elegida(
                            r, "Describe la imagen para el asistente.", perfil)
                    except Exception as exc:
                        desc = f"[visión no disponible: {exc}]"
                    partes.append(f"=== {r} (imagen) ===\n{desc}")
                else:
                    partes.append(f"=== {r} ===\n{extraer_texto_archivo(r)[:8000]}")
            except Exception as exc:
                partes.append(f"=== {r} ===\n[error de lectura: {exc}]")
        return "\n\n".join(partes)

    def _worker_chat(self, texto, es_codigo, adjuntos, modo, rid):
        from services import ai_agent
        from services.confirmaciones import confirmaciones
        from services.run_context import RunContext, usar
        adjunto = self._preparar_adjuntos(adjuntos, "codigo" if es_codigo else "chat") if adjuntos else ""
        cfg = dict(self.config)
        cfg["_interaccion"] = modo
        try:
            from services.tools.cache_proyecto import sesion_activa_id, nueva_sesion
            sid = sesion_activa_id() or nueva_sesion()
        except Exception:
            sid = "qt"
        run = RunContext.crear(sid, self.config.get("ruta_archivos") or ".", cfg)
        self._run_actual = run

        def vivo(fn):
            def wrapper(*a):
                if rid == self._run_id:
                    fn(*a)
            return wrapper

        try:
            with usar(run), confirmaciones(lambda n, d: self._permiso(n, d)):
                resp = ai_agent.invocar_ia(
                    texto, texto_adjunto=adjunto, modo_codigo=es_codigo,
                    on_token=vivo(lambda t: self.puente.token.emit(t)),
                    on_reasoning_cb=vivo(lambda t: self.puente.razonamiento.emit(t)),
                    traza_cb=vivo(lambda ev: self.puente.traza.emit(ev)),
                    permiso_cb=lambda n, d: self._permiso(n, d))
            if rid == self._run_id:
                self.puente.respuesta.emit(resp or "")
        except Exception as exc:
            if rid == self._run_id:
                self.puente.respuesta.emit(f"Error: {exc}")

    def _detener(self):
        run = getattr(self, "_run_actual", None)
        if run is not None:
            try:
                run.cancel()
            except Exception:
                pass

    def _on_traza(self, ev):
        try:
            self._quick_traza.append(ev)
        except Exception:
            pass
        try:
            self.cajones["chat"][1].set_traza(ev)
        except Exception:
            pass

    def _on_razonamiento(self, t):
        try:
            self.cajones["chat"][1].set_traza({"tipo": "pensamiento", "texto": t})
        except Exception:
            pass

    def _permiso(self, nombre, detalles):
        if getattr(self, "_autorizar_todo", False):
            return True
        ev = threading.Event()
        res = {}
        self.puente.permiso_pedido.emit(nombre, (ev, res, detalles))
        ev.wait(60)
        return res.get("ok", False)

    def _ask_permiso(self, nombre, payload):
        ev, res, detalles = payload
        detalle = ", ".join(f"{k}={v}" for k, v in (detalles or {}).items())[:300]
        box = QMessageBox(None)
        box.setWindowTitle("Permiso ZeraiME")
        box.setText(f"¿Permitir la acción «{nombre}»?\n{detalle}")
        b_si = box.addButton("Autorizar", QMessageBox.AcceptRole)
        b_todo = box.addButton("Autorizar todo (sesión)", QMessageBox.AcceptRole)
        box.addButton("Denegar", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked == b_todo:
            self._autorizar_todo = True
            res["ok"] = True
        elif clicked == b_si:
            res["ok"] = True
        else:
            res["ok"] = False
        ev.set()

    def _revocar_permisos(self):
        self._autorizar_todo = False

    def _on_token(self, t):
        self._buf = t
        try:
            self.cajones["chat"][1].stream_delta(t)
        except Exception:
            pass
        try:
            self.quick_estado.setText("Generando…")
            if self.quick.isVisible():
                self.quick_respuesta.setPlainText(t[-1800:])
                self.quick_resultado.show()
        except Exception:
            pass

    def _on_respuesta(self, texto):
        self.cajones["chat"][1].stream_fin(texto)
        self._quick_respuesta_txt = texto or ""
        try:
            from view_qt.tabs_qt import PanelChat
            self.quick_respuesta.setHtml(PanelChat._md(texto or ""))
            self.quick_resultado.show()
            self.quick_estado.setText("")
        except Exception:
            pass
        try:
            self.avatar.hablar_iniciar(texto[:120])
        except Exception:
            pass