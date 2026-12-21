"""Ventana principal PySide6 con el motor Frutiger Aero (referencias del escritorio).

Pestañas de cristal laterales/inferior, maestro teal con orbes y pills gel,
cuadro rápido con botones ESTABLES (crear una vez, mostrar/ocultar -> fix 0.3).
Puente con el backend existente mediante señales.
"""

import ctypes
import os
import re
import subprocess
import sys
import threading
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QEvent
from PySide6.QtGui import QGuiApplication, QCursor, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QApplication, QComboBox, QSlider,
                               QProgressBar, QMenu, QFileDialog, QInputDialog,
                               QTextEdit, QTextBrowser, QSizePolicy, QCheckBox,
                               QPushButton)

from model.avatar_assets import icono_avatar
from model.config_manager import cargar_configuracion, guardar_configuracion
from utils.instancia import ARG_REINICIO
from view_qt import motor_aero as M
from view_qt import acrilico_qt
from view_qt import paleta_qt
from view_qt.cuadros_qt import instalar_filtro_cuadros
from view_qt.ventana_qt import VentanaAero
from view_qt.avatar_qt import AvatarQt
from view_qt.adjuntos_qt import VentanaAdjuntos
from view_qt.actividad_avatar_qt import VentanaActividadAvatar
from view_qt.tabs_qt import PanelGeneral, PanelProgramas, PanelChat
from view_qt.mcp_qt import PanelMCP

CAJON_COMPACTO = (308, 370)
CAJON_CHAT = (600, 450)
CHAT_AMPLIADO = (720, 510)


def ajustar_editor(editor, alto_inicial):
    documento = editor.document()
    documento.documentLayout().documentSize()
    bloque = documento.begin()
    lineas = 0
    while bloque.isValid() and lineas < 6:
        lineas += max(1, bloque.layout().lineCount())
        bloque = bloque.next()
    alto = alto_inicial + (min(6, max(1, lineas)) - 1) * editor.fontMetrics().lineSpacing()
    editor.setFixedHeight(alto)
    editor.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if lineas >= 6 else Qt.ScrollBarAlwaysOff)


class OverlayAero(QWidget):
    def __init__(self, arrastre_cb, parent=None):
        super().__init__(parent)
        self._arrastre_cb = arrastre_cb
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        self._arrastre_cb(e)

    def dragMoveEvent(self, e):
        self._arrastre_cb(e)

    def dropEvent(self, e):
        self._arrastre_cb(e)


class Puente(QObject):
    token = Signal(str)
    respuesta = Signal(str)
    resultado_pdf = Signal(str, str)
    traza = Signal(object)
    razonamiento = Signal(str)
    dictado = Signal(str)
    wake_comando = Signal(str)
    wake_confirmar = Signal(object)
    wake_estado = Signal(str, str)
    voz = Signal(bool)
    activacion_resultado = Signal(str)
    permiso_pedido = Signal(str, object)
    pregunta_pedida = Signal(str, object)


class ZeraiApp(QObject):
    def __init__(self):
        super().__init__()
        instalar_filtro_cuadros(QApplication.instance())
        self.config = cargar_configuracion()
        paleta_qt.registrar_personalizado()
        M.actualizar_sistema(QApplication.instance())
        self.nombre_tema = self.config.get("tema_interfaz", "Sistema")
        if self.nombre_tema not in M.TEMAS:
            self.nombre_tema = "Frutiger Aero"
        M.set_tema(self.nombre_tema)
        self.puente = Puente()
        self.puente.token.connect(self._on_token)
        self.puente.respuesta.connect(self._on_respuesta)
        self.puente.resultado_pdf.connect(self._on_resultado_pdf)
        self.puente.traza.connect(self._on_traza)
        self.puente.razonamiento.connect(self._on_razonamiento)
        self.puente.dictado.connect(self._confirmar_dictado)
        self.puente.wake_comando.connect(self._wake_comando)
        self.puente.wake_confirmar.connect(self._wake_confirmar)
        self.puente.wake_estado.connect(self._wake_estado)
        self.puente.voz.connect(self._notificar_tts)
        self.puente.activacion_resultado.connect(self._mostrar_activacion)
        self.puente.permiso_pedido.connect(self._ask_permiso)
        self.puente.pregunta_pedida.connect(self._ask_pregunta)
        self._buf = ""
        self.listener = None
        self._escucha_activa = False
        self._estado_wake = "inactivo"
        self._ultimo_wake_cmd = ("", 0.0)
        self._ventanas_seguidas = []
        self._ventana_secundaria = None
        self._seg_timer = QTimer(self)
        self._seg_timer.setSingleShot(True)
        self._seg_timer.setInterval(140)
        self._seg_timer.timeout.connect(self._seguir_ventana_activa)
        self._construir()
        self.aplicar_tema(self.nombre_tema)
        QApplication.instance().styleHints().colorSchemeChanged.connect(self._tema_sistema)

    def _tema_sistema(self, *_):
        M.actualizar_sistema(QApplication.instance())
        if self.nombre_tema == "Sistema":
            self.aplicar_tema("Sistema")

    def _construir(self):
        scr = QGuiApplication.primaryScreen().geometry()
        t = M.tok(self.nombre_tema)
        self.overlay = OverlayAero(self._arrastre_overlay)
        self.overlay.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.overlay.setAttribute(Qt.WA_TranslucentBackground, True)
        self.overlay.setGeometry(scr)

        self.tab_general = M.TabLateral("General", "left", t, self.overlay)
        self.tab_programas = M.TabLateral("Programas", "right", t, self.overlay)
        self.tab_chat = M.TabInferior("Chat", t, self.overlay)
        self.tab_chat.setAcceptDrops(True)
        self.tab_chat.installEventFilter(self)
        self.tab_mcp = M.TabLateral("MCP", "left", t, self.overlay)
        self.tab_general.move(0, (scr.height() - self.tab_general.height()) // 2)
        self.tab_programas.move(scr.width() - self.tab_programas.width(),
                                (scr.height() - self.tab_programas.height()) // 2)
        self.tab_chat.move((scr.width() - self.tab_chat.width()) // 2,
                           scr.height() - self.tab_chat.height())
        self.tab_mcp.move(0, round(0.82 * max(0, scr.height() - self.tab_mcp.height())))
        self._aplicar_posiciones_pestanas()
        self.tab_general.clic.connect(partial(self.toggle, "general"))
        self.tab_programas.clic.connect(partial(self.toggle, "programas"))
        self.tab_chat.clic.connect(partial(self.toggle, "chat"))
        self.tab_mcp.clic.connect(partial(self.toggle, "mcp"))
        for nombre, tab in (("general", self.tab_general),
                            ("programas", self.tab_programas),
                            ("chat", self.tab_chat), ("mcp", self.tab_mcp)):
            tab.setContextMenuPolicy(Qt.CustomContextMenu)
            tab.customContextMenuRequested.connect(
                lambda pos, n=nombre: self._menu_cajon(n))
        self._atajo_timer = QTimer(self)
        self._atajo_timer.setInterval(200)
        self._atajo_timer.timeout.connect(self._poll_atajo)
        self._atajo_prev = False
        self.avatar = AvatarQt()
        if not (self.config.get("avatar_pos") or self.config.get("avatar_posicion")):
            self._ir_inicio()
        self._quick_anclado = False
        self._quick_fijo = False
        self._transitorios_avatar = []
        self._avatar_base_transitorios = None
        self.avatar.geometria.connect(self._recolocar_quick)
        self.avatar.hover.connect(self._hover_avatar)
        self._construir_burbuja()
        self.avatar.clic_derecho.connect(self._alternar_menu_burbuja)
        self._quick_move_timer = QTimer(self)
        self._quick_move_timer.setSingleShot(True)
        self._quick_move_timer.setInterval(160)
        self._quick_move_timer.timeout.connect(self._zerai_junto_quick)
        self.maestro = VentanaAero(self.nombre_tema, tool=False)
        if sys.platform == "win32":
            self._atajo_timer.start()
        else:
            self._atajo_qt = QShortcut(QKeySequence("Ctrl+Alt+Space"), self.maestro)
            self._atajo_qt.setContext(Qt.ApplicationShortcut)
            self._atajo_qt.activated.connect(self._alternar_quick)

        self.maestro.setWindowTitle("ZeraiME")
        self.avatar.avatar_cargado.connect(self._actualizar_icono_avatar)
        self._actualizar_icono_avatar()
        m = self.maestro.raiz
        m.setContentsMargins(6, 6, 6, 6)
        m.setSpacing(3)
        hb = QHBoxLayout()
        hb.setSpacing(4)
        self.o_mic = M.Orbe("mic", t["orb"], 24)
        self.o_play = M.Orbe("play", t["orb"], 21)
        self.o_gear = M.Orbe("gear", t["orb"], 21)
        self.o_voz = M.Orbe("speaker", t["orb"], 21)
        self.o_min = QPushButton("—")
        self.o_min.setFixedSize(21, 21)
        self.o_min.setCursor(Qt.PointingHandCursor)
        self.o_min.setStyleSheet(
            "QPushButton{background:transparent;border:none;"
            "font-size:15px;font-weight:bold;}"
            "QPushButton:hover{background:rgba(255,255,255,45);border-radius:10px;}")
        self.o_min.setToolTip("Minimizar maestro")
        self.o_min.setAccessibleName("Minimizar maestro")
        self.o_close = M.Orbe("close", "#c0392b", 21)
        hb.addWidget(self.o_mic)
        hb.addWidget(self.o_play)
        hb.addWidget(self.o_gear)
        hb.addWidget(self.o_voz)
        hb.addStretch(1)
        hb.addWidget(self.o_min)
        hb.addWidget(self.o_close)
        m.addLayout(hb)
        self.nivel_mic = QProgressBar()
        self.nivel_mic.setFixedHeight(8)
        self.nivel_mic.setValue(0)
        self.nivel_mic.hide()
        hb2 = QHBoxLayout()
        hb2.setSpacing(4)
        self.o_left = M.Orbe("left", t["orb"], 22)
        self.o_star = M.Orbe("star", t["orb"], 38)
        self.o_right = M.Orbe("right", t["orb"], 22)
        hb2.addWidget(self.o_left)
        hb2.addWidget(self.o_star, 0, Qt.AlignCenter)
        hb2.addWidget(self.o_right)
        m.addLayout(hb2)
        hb3 = QHBoxLayout()
        self.b_preguntar = M.Pill("Preguntar", t["pill_a"], t["pill_a"], alto=22)
        self.b_inicio = M.Pill("Inicio", t["pill_b"], t["pill_b"], alto=22)
        hb3.addWidget(self.b_preguntar)
        hb3.addWidget(self.b_inicio)
        m.addLayout(hb3)
        self.o_close.clicked.connect(QApplication.instance().quit)
        self.o_min.clicked.connect(self.maestro.showMinimized)
        self.o_min_action = self.maestro.showMinimized
        self.b_preguntar.clicked.connect(self.abrir_cuadro_rapido)
        self.b_inicio.clicked.connect(self._ir_inicio)
        self.o_mic.clicked.connect(self._toggle_escucha)
        self.o_play.clicked.connect(self.abrir_cuadro_rapido)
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
                              ("chat", PanelChat), ("mcp", PanelMCP)):
            v = VentanaAero(self.nombre_tema)
            cont = panel(self.nombre_tema)
            v.raiz.addWidget(cont)
            v.resize(*(CAJON_CHAT if nombre == "chat" else CAJON_COMPACTO))
            self.cajones[nombre] = (v, cont)
        self.cajones["general"][0].move(8, 90)
        self.cajones["programas"][0].move(scr.right() - CAJON_COMPACTO[0] - 8, 90)
        self.cajones["mcp"][0].move(8, 300)
        self._mover_cajon("chat", "abajo")
        for nombre, (ventana, _panel) in self.cajones.items():
            self._construir_controles_cajon(ventana, nombre)
        self.cajones["general"][1].avatar_cambiado.connect(self.avatar.cargar)
        self.cajones["general"][1].perfil_cambiado.connect(self._perfil_cambiado)
        self.cajones["chat"][1].btn_roleplay.toggled.connect(self._set_roleplay)
        self.burbuja_roleplay.toggled.connect(self._set_roleplay)
        self.cajones["general"][1].escucha_cambiada.connect(self._set_escucha)
        self.cajones["general"][1].probar_activacion.connect(self._probar_activacion)
        self.cajones["general"][1].microfono_cambiado.connect(self._microfono_cambiado)
        self.cajones["chat"][1].enviar.connect(self._enviar_chat)
        self.cajones["chat"][1].detener.connect(self._detener)
        self.cajones["chat"][1].separar.connect(self._toggle_separar_chat)
        chatp = self.cajones["chat"][1]
        self.o_voz.setToolTip(chatp.btn_voz.toolTip())
        self.o_voz.setAccessibleName(chatp.btn_voz.accessibleName())
        self.o_voz.clicked.connect(chatp.alternar_voz)
        chatp.voz_actualizada.connect(self._actualizar_voz_maestro)
        chatp.chk_api.currentTextChanged.connect(
            lambda v: self._set_motor(v))
        chatp.combo_modo.currentTextChanged.connect(lambda _: self._sync_api_labels())
        chatp.config_api.connect(self._abrir_config_api)
        chatp.nuevo_chat.connect(self._nuevo_chat)
        chatp.regenerar.connect(
            lambda tx: self._enviar_chat(tx, chatp.modo_actual() != "chat", [],
                                         chatp.modo_actual()))
        chatp.revocar_permisos.connect(self._revocar_permisos)
        chatp.buscar_internet.connect(self._buscar_internet)
        chatp.enviar_imagen.connect(self._enviar_imagen)
        chatp.buscador_archivos.connect(self._buscador_archivos)
        chatp.depurador.connect(self._depurador)
        chatp.proyecto_cambiado.connect(self._proyecto_chat)
        chatp.acciones.connect(lambda: self._menu_acciones(chatp.btn_menu_sup))

        self.adjuntos_ventana = VentanaAdjuntos(self.nombre_tema)
        self.adjuntos_ventana.quitar.connect(self._quitar_adjunto_avatar)
        self.adjuntos_ventana.agregar.connect(self._agregar_adjuntos_avatar)
        self.adjuntos_ventana.vaciar.connect(self._vaciar_adjuntos)
        chatp.adjuntos_cambiados.connect(self._actualizar_adjuntos_ventana)
        self.avatar.archivos_soltados.connect(self._soltar_archivos_avatar)

        self._construir_quick()
        self._construir_actividad_avatar()
        self._construir_personalizar()
        self._aplicar_roleplay_ui()
        self._actualizar_icono_avatar()

        self.overlay.show()
        self.maestro.show()
        self.avatar.show()
        try:
            import ctypes
            if ctypes.windll.shell32.IsUserAnAdmin():
                QTimer.singleShot(
                    1200, lambda: self.avatar.decir(
                        "Ábreme sin administrador para arrastrar imágenes"))
        except Exception:
            pass
        self.listener = None
        self._escucha_activa = bool(self.config.get("escucha_continua_activa", False))
        self._pintar_mic()
        if self._escucha_activa:
            QTimer.singleShot(600, lambda: self._set_escucha(True))
        try:
            from services.voice.voice_output import suscribirse_a_habla
            suscribirse_a_habla(on_inicio=lambda: self.puente.voz.emit(True),
                                on_fin=lambda: self.puente.voz.emit(False))
        except Exception:
            pass

    def _construir_burbuja(self):
        t = M.tok(self.nombre_tema)
        self.burbuja = VentanaAero(self.nombre_tema)
        self.burbuja.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.burbuja.setFixedWidth(310)
        b = self.burbuja.raiz
        b.setContentsMargins(6, 5, 6, 5)
        b.setSpacing(3)
        fila = QHBoxLayout()
        fila.setSpacing(3)
        self.burbuja_entrada = QTextEdit()
        self.burbuja_entrada.setAcceptRichText(False)
        self.burbuja_entrada.document().setDocumentMargin(2)
        self.burbuja_entrada.setPlaceholderText("Escríbele a Zerai…")
        self.burbuja_entrada.setFixedHeight(24)
        self.burbuja_entrada.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.burbuja_entrada.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.burbuja_entrada.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.burbuja_entrada.installEventFilter(self)
        self.burbuja_entrada.textChanged.connect(self._altura_burbuja)
        fila.addWidget(self.burbuja_entrada, 1)
        cerrar = M.Orbe("close", t["tab"], 17)
        cerrar.setToolTip("Plegar y conservar el borrador")
        cerrar.setAccessibleName("Plegar mensaje")
        cerrar.clicked.connect(self._plegar_burbuja)
        fila.addWidget(cerrar, 0, Qt.AlignTop)
        b.addLayout(fila)
        acciones_burbuja = QHBoxLayout()
        acciones_burbuja.setSpacing(3)
        self.burbuja_nueva = M.BotonGel("Nueva sesión", t["tab"], alto=21)
        self.burbuja_nueva.setToolTip("Crear una sesión nueva sin abrir la pestaña de chat")
        self.burbuja_nueva.clicked.connect(self._burbuja_nueva_sesion)
        self.burbuja_actividad = M.BotonGel("Abrir actividad", t["tab"], alto=21)
        self.burbuja_actividad.setToolTip("Mostrar el panel de actividad de Zerai")
        self.burbuja_actividad.clicked.connect(self._burbuja_abrir_actividad)
        self.burbuja_roleplay = M.BotonGel("Roleplay", t["tab"], alto=21)
        self.burbuja_roleplay.setCheckable(True)
        self.burbuja_roleplay.setToolTip(
            "Roleplay: conversación pura sin herramientas ni actividad")
        acciones_burbuja.addWidget(self.burbuja_nueva, 1)
        acciones_burbuja.addWidget(self.burbuja_actividad, 1)
        acciones_burbuja.addWidget(self.burbuja_roleplay, 1)
        b.addLayout(acciones_burbuja)
        self.burbuja_menu = QWidget()
        opciones = QVBoxLayout(self.burbuja_menu)
        opciones.setContentsMargins(0, 0, 0, 0)
        opciones.setSpacing(3)
        self.burbuja_modo = QComboBox()
        self.burbuja_modo.addItems(["Chat", "Código", "Híbrido"])
        self.burbuja_modo.setCurrentText(self.config.get("modo_conversacion", "Híbrido"))
        self.burbuja_modo.currentTextChanged.connect(lambda _: self._sync_api_labels())
        self.burbuja_api = M.BotonGel("Local", t["tab"], alto=21)
        self.burbuja_api.clicked.connect(self._alternar_api_burbuja)
        self.burbuja_volumen = M.BotonGel("Volumen", t["tab"], alto=21)
        self.burbuja_volumen.clicked.connect(self._volumen_burbuja)
        self.burbuja_constructor = M.BotonGel("Constructor", t["tab"], alto=21)
        self.burbuja_constructor.clicked.connect(lambda: self._burbuja_ampliar(constructor=True))
        self.burbuja_constructor.hide()
        self.burbuja_acciones = M.BotonGel("Más acciones", t["tab"], alto=21)
        self.burbuja_acciones.clicked.connect(lambda: self._menu_acciones(self.burbuja_acciones))
        ampliar = M.BotonGel("Preguntar", t["tab"], alto=21)
        ampliar.clicked.connect(self._burbuja_ampliar)
        cerrar_menu = M.BotonGel("Cerrar", t["tab"], alto=21)
        cerrar_menu.clicked.connect(self._plegar_burbuja)
        primera = QHBoxLayout()
        segunda = QHBoxLayout()
        for layout, widgets in ((primera, (self.burbuja_modo, self.burbuja_api,
                                             self.burbuja_volumen, self.burbuja_constructor)),
                                (segunda, (ampliar, self.burbuja_acciones, cerrar_menu))):
            layout.setSpacing(3)
            for widget in widgets:
                layout.addWidget(widget, 1)
            opciones.addLayout(layout)
        b.addWidget(self.burbuja_menu)
        self.burbuja_menu.hide()
        self.burbuja_aviso = QLabel("")
        self.burbuja_aviso.setWordWrap(True)
        self.burbuja_aviso.hide()
        b.addWidget(self.burbuja_aviso)
        self._burbuja_bloqueada = False
        self._burbuja_pide_volumen = False
        self.burbuja_modo.currentTextChanged.connect(self._actualizar_menu_burbuja)
        self._burbuja_in = QTimer(self)
        self._burbuja_in.setSingleShot(True)
        self._burbuja_in.setInterval(150)
        self._burbuja_in.timeout.connect(self._mostrar_burbuja)
        self._burbuja_out = QTimer(self)
        self._burbuja_out.setSingleShot(True)
        self._burbuja_out.setInterval(280)
        self._burbuja_out.timeout.connect(self._ocultar_burbuja)
        self.burbuja_escape = QShortcut(QKeySequence("Esc"), self.burbuja)
        self.burbuja_escape.setContext(Qt.WidgetWithChildrenShortcut)
        self.burbuja_escape.activated.connect(self._plegar_burbuja)

    def _hover_avatar(self, sobre):
        if sobre:
            self._burbuja_out.stop()
            if not self._burbuja_bloqueada:
                self._burbuja_in.start()
        else:
            self._burbuja_bloqueada = False
            self._burbuja_in.stop()
            self._burbuja_out.start()

    def _mostrar_sin_activar(self, w):
        import sys
        if sys.platform != "win32":
            w.show()
            return
        import ctypes
        from ctypes import wintypes
        hwnd = int(w.winId())
        u = ctypes.windll.user32
        estilo = u.GetWindowLongW(wintypes.HWND(hwnd), -20)
        u.SetWindowLongW(wintypes.HWND(hwnd), -20, estilo | 0x08000000)
        try:
            w.show()
            w.raise_()
        finally:
            u.SetWindowLongW(wintypes.HWND(hwnd), -20, estilo)

    def _junto_burbuja(self):
        return self._junto_avatar(self.burbuja)

    def _ajustar_burbuja(self):
        self.burbuja.raiz.activate()
        self.burbuja.resize(self.burbuja.width(), self.burbuja.raiz.sizeHint().height())
        self.burbuja.move(*self._junto_burbuja())

    def _altura_burbuja(self):
        ajustar_editor(self.burbuja_entrada, 24)
        self._ajustar_burbuja()

    def _mostrar_burbuja(self):
        if self.quick.isVisible() or not self.avatar.isVisible() or self._burbuja_bloqueada:
            return
        self._ajustar_burbuja()
        if self.burbuja.isVisible():
            return
        self._mostrar_sin_activar(self.burbuja)

    def _ocultar_burbuja(self):
        cursor = QCursor.pos()
        if self.avatar.isVisible() and (self.avatar.rect_sprite().contains(cursor) or any(
                w.isVisible() and w.frameGeometry().contains(cursor)
                for w in (self.burbuja, self._acciones))):
            return
        self._cerrar_burbuja()

    def _cerrar_burbuja(self):
        self._burbuja_in.stop()
        self._burbuja_out.stop()
        if self._acciones.parentWidget() is self.burbuja and self._acciones.isVisible():
            self._acciones.hide()
        self.burbuja.hide()
        self.burbuja_menu.hide()
        self.burbuja_aviso.hide()

    def _plegar_burbuja(self):
        self._burbuja_bloqueada = self.avatar.rect_sprite().contains(QCursor.pos())
        self._cerrar_burbuja()

    def _alternar_menu_burbuja(self):
        if self.quick.isVisible():
            self.quick.hide()
        self._burbuja_bloqueada = False
        self._burbuja_in.stop()
        self._burbuja_out.stop()
        self.burbuja_menu.setVisible(self.burbuja_menu.isHidden())
        self._mostrar_burbuja()

    def _alternar_api_burbuja(self):
        rol = self._rol_ui(self.burbuja_modo)
        self._alternar_motor(rol)

    def _actualizar_menu_burbuja(self, modo):
        self._burbuja_pide_volumen = False
        self.burbuja_entrada.setPlaceholderText("Escríbele a Zerai…")
        codigo = modo == "Código"
        permitido = self._constructor_ui_permitido(
            codigo, bool(self.config.get("modo_api_codigo")))
        self.burbuja_constructor.setVisible(codigo and permitido)
        self.burbuja_volumen.setVisible(not codigo)
        self._ajustar_burbuja()

    def _volumen_burbuja(self):
        self._burbuja_pide_volumen = True
        self.burbuja_entrada.setPlaceholderText("Nivel 40, +10 o -10")
        self.burbuja.activateWindow()
        self.burbuja_entrada.setFocus()

    def _aviso_burbuja(self, texto):
        self.burbuja_aviso.setText(texto)
        self.burbuja_aviso.setVisible(bool(texto))
        self._ajustar_burbuja()

    def _burbuja_nueva_sesion(self):
        self.burbuja_entrada.clear()
        self._aviso_burbuja("")
        self._nuevo_chat()
        self._aviso_burbuja("Nueva sesión")

    def _burbuja_abrir_actividad(self):
        if self._roleplay_activo():
            return
        self._actividad_avatar_solicitada = True
        self._actividad_avatar_manual = False
        self._sincronizar_actividad_avatar()
        try:
            self.actividad_avatar.raise_()
        except Exception:
            pass

    def _burbuja_enviar(self):
        texto = self.burbuja_entrada.toPlainText().strip()
        if not texto:
            return
        es_codigo = self.burbuja_modo.currentText() == "Código"
        if self._burbuja_pide_volumen or not es_codigo:
            from services.windows_actions import interpretar_volumen
            try:
                volumen = interpretar_volumen(texto, solo_cantidad=self._burbuja_pide_volumen)
                if volumen is not None:
                    from services.tools.control_equipo import _h_volumen
                    resultado = _h_volumen(volumen)
                    if resultado.startswith("OK"):
                        self._burbuja_pide_volumen = False
                        self.burbuja_entrada.setPlaceholderText("Escríbele a Zerai…")
                        self.burbuja_entrada.clear()
                        self.avatar.gesto("volumen")
                    else:
                        self.avatar.gesto("error")
                    self._aviso_burbuja(resultado)
                    return
            except (ValueError, OSError) as exc:
                self._aviso_burbuja(str(exc))
                return
        self.burbuja_entrada.clear()
        self._aviso_burbuja("")
        self.cajones["chat"][1].append_user(texto)
        self._enviar_chat(texto, es_codigo, [], "auto" if self.burbuja_modo.currentText() == "Híbrido"
                          else "constructor" if es_codigo and self._constructor_ui_permitido()
                          else "simple" if es_codigo else "chat")
        self._plegar_burbuja()

    def _burbuja_ampliar(self, *, constructor=False):
        if constructor and not self._constructor_ui_permitido(
                True, bool(self.config.get("modo_api_codigo"))):
            QMessageBox.information(
                None, "Constructor local",
                "El Constructor local está desactivado. Actívalo en Ajustes o usa API.")
            constructor = False
        borrador = self.burbuja_entrada.toPlainText()
        if borrador:
            previo = self.quick_entrada.toPlainText()
            self.quick_entrada.setPlainText(previo + "\n\n" + borrador if previo else borrador)
            self.burbuja_entrada.clear()
        self.quick_modo.setCurrentText(self.burbuja_modo.currentText())
        self.quick_submodo.setCurrentText("Constructor" if constructor else "Simple")
        self.abrir_cuadro_rapido(anclado=constructor, fijo_junto_avatar=not constructor)

    def abrir_cuadro_rapido(self, anclado=False, *, fijo_junto_avatar=False):
        self._cerrar_burbuja()
        self.quick_show(anclado=anclado, fijo_junto_avatar=fijo_junto_avatar)

    def _construir_quick(self):
        t = M.tok(self.nombre_tema)
        self.quick = VentanaAero(self.nombre_tema)
        q = self.quick.raiz
        q.setSpacing(3)
        cabecera = QHBoxLayout()
        titulo_quick = M.titulo_glow("Cuadro rápido", 12)
        titulo_quick.setToolTip("Preguntar · cuadro rápido")
        cabecera.addWidget(titulo_quick, 1)
        detener = M.Orbe("stop", "#c0392b", 19)
        detener.setToolTip("Detener generación")
        detener.setAccessibleName("Detener generación")
        detener.clicked.connect(self._detener)
        cabecera.addWidget(detener)
        plegar = M.BotonGel("Cerrar", t["tab"], alto=21)
        plegar.setToolTip("Plegar el cuadro rápido y conservar el borrador (Esc)")
        plegar.setAccessibleName("Cerrar cuadro rápido")
        plegar.clicked.connect(self.quick.hide)
        cabecera.addWidget(plegar)
        q.addLayout(cabecera)
        self.quick_escape = QShortcut(QKeySequence("Esc"), self.quick)
        self.quick_escape.setContext(Qt.WidgetWithChildrenShortcut)
        self.quick_escape.activated.connect(self.quick.hide)
        self.quick_proyecto = QWidget()
        lp = QHBoxLayout(self.quick_proyecto)
        lp.setContentsMargins(0, 0, 0, 0)
        self.quick_ruta = QLabel("")
        b_proy = M.BotonGel("Proyecto…", t["tab"], alto=24)
        b_ses = M.BotonGel("Sesiones", t["tab"], alto=24)
        b_rea = M.BotonGel("Reanudar", t["tab"], alto=24)
        b_proy.clicked.connect(self._elegir_quick_proyecto)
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
        self.quick_entrada.setAcceptRichText(False)
        self.quick_entrada.document().setDocumentMargin(2)
        self.quick_entrada.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.quick_entrada.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.quick_entrada.setFixedHeight(26)
        self.quick_entrada.installEventFilter(self)
        self.quick_entrada.textChanged.connect(self._quick_altura)
        q.addWidget(self.quick_entrada)
        self.quick_chips = QLabel("")
        self.quick_chips.setWordWrap(True)
        self.quick_chips.hide()
        q.addWidget(self.quick_chips)
        hb = QHBoxLayout()
        self.quick_modo = QComboBox()
        self.quick_modo.addItems(["Chat", "Código", "Híbrido"])
        self.quick_modo.setCurrentText(self.config.get("modo_conversacion", "Híbrido"))
        self.quick_modo.setFixedWidth(87)
        self.quick_modo.currentTextChanged.connect(self._quick_modo)
        self.quick_submodo = QComboBox()
        self.quick_submodo.addItems(["Simple", "Constructor"])
        if self._constructor_local_activo():
            self.quick_submodo.setCurrentText("Constructor")
        self.quick_submodo.setFixedWidth(108)
        self.quick_submodo.hide()
        self.quick_submodo.currentTextChanged.connect(self._quick_modo)
        self.quick_api = M.BotonGel("Local", t["tab"])
        self.quick_api.clicked.connect(self._quick_toggle_api)
        self.quick_accion = M.BotonGel("Acción", t["tab"])
        self.quick_accion.clicked.connect(lambda: self._menu_acciones(self.quick_accion))
        hb.addWidget(self.quick_modo)
        hb.addWidget(self.quick_submodo)
        hb.addWidget(self.quick_api)
        hb.addWidget(self.quick_accion)
        hb.addStretch(1)
        q.addLayout(hb)
        self._construir_menu_acciones()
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
        self.quick_respuesta.setFixedHeight(108)
        lr.addWidget(self.quick_respuesta)
        self.quick_resultado.hide()
        q.addWidget(self.quick_resultado)
        self.quick_estado = QLabel("")
        self.quick_estado.hide()
        self.quick_estado.setWordWrap(True)
        q.addWidget(self.quick_estado)
        hb2 = QHBoxLayout()
        self.quick_adj = M.BotonGel("Adjuntar…", t["tab"])
        self.quick_adj.clicked.connect(self._quick_adjuntar)
        hb2.addWidget(self.quick_adj)
        hb2.addStretch(1)
        self.quick_send = M.BotonGel("Enviar", t["tab"])
        self.quick_send.clicked.connect(self._quick_enviar)
        hb2.addWidget(self.quick_send)
        q.addLayout(hb2)
        self.quick.setWindowTitle("Cuadro rápido")
        self.quick.setFixedWidth(360)
        self.quick.setMinimumHeight(150)
        self.quick.movida.connect(self._on_quick_movida)
        self.quick.setAcceptDrops(True)
        self.quick.installEventFilter(self)
        self.burbuja.installEventFilter(self)
        self._quick_adjuntos = []
        self._quick_traza = []
        self._quick_respuesta_txt = ""
        self.quick.adjustSize()

    def _construir_actividad_avatar(self):
        self._actividad_avatar_manual = False
        self._actividad_avatar_solicitada = False
        self._actividad_avatar_desplazamiento = None
        self.actividad_avatar = VentanaActividadAvatar(self.nombre_tema)
        self.actividad_avatar.panel.detener.connect(self._detener)
        self.actividad_avatar.cerrada.connect(self._actividad_avatar_cerrada)
        self._actividad_reintento = QTimer(self)
        self._actividad_reintento.setSingleShot(True)
        self._actividad_reintento.setInterval(180)
        self._actividad_reintento.timeout.connect(self._sincronizar_actividad_avatar)

    def _actividad_avatar_cerrada(self):
        self._actividad_avatar_manual = True
        self._actividad_avatar_solicitada = False
        self._actividad_reintento.stop()
        self.actividad_avatar.hide()
        self._restaurar_actividad()

    def _posicion_actividad_avatar(self, a_la_derecha=False):
        scr = self.avatar.screen().availableGeometry()
        figura = self.avatar.rect_sprite()
        w, h = self.actividad_avatar.width(), self.actividad_avatar.height()
        if a_la_derecha:
            x = figura.right() + 6
        else:
            x = figura.left() - w - 6
            if x < scr.left():
                return None
        x = max(scr.x(), min(x, scr.right() + 1 - w))
        y = max(scr.y(), min(figura.y() + 3, scr.bottom() + 1 - h))
        return x, y

    def _ventanas_grupo_actividad(self):
        quick = None if self._quick_fijo else getattr(self, "quick", None)
        return [v for v in (quick,
                            getattr(self, "burbuja", None))
                if v is not None and v.isVisible()]

    def _desplazar_grupo_actividad(self):
        if self._actividad_avatar_desplazamiento is not None:
            return True
        if not self.avatar.isVisible() or self.avatar._walk.isActive():
            return False
        scr = self.avatar.screen().availableGeometry()
        figura = self.avatar.rect_sprite()
        w = self.actividad_avatar.width()
        delta = scr.left() + w + 6 - figura.left()
        if delta <= 0:
            return True
        marco = self.avatar.frameGeometry()
        grupo = self._ventanas_grupo_actividad()
        if marco.right() + delta > scr.right() + 1:
            return False
        if any(v.frameGeometry().right() + delta > scr.right() + 1
               for v in grupo):
            return False
        self._actividad_avatar_desplazamiento = {
            "avatar": self.avatar.pos(),
            "ventanas": [(v, v.pos()) for v in grupo],
        }
        self._actividad_reintento.stop()
        self._quick_move_timer.stop()
        self._seg_timer.stop()
        self._acomodando_actividad = True
        try:
            self.avatar.detener_caminata()
            self.avatar.move(marco.left() + delta, marco.top())
            for v in grupo:
                v.move(v.x() + delta, v.y())
        finally:
            self._acomodando_actividad = False
        return True

    def _restaurar_actividad(self):
        self._actividad_reintento.stop()
        desplazamiento = self._actividad_avatar_desplazamiento
        self._actividad_avatar_desplazamiento = None
        if not desplazamiento:
            return
        destino = desplazamiento.get("avatar")
        ventanas = [(v, pos) for v, pos in (desplazamiento.get("ventanas") or [])
                    if v is not self.quick or not self._quick_fijo]
        if (self._avatar_base_transitorios is not None
                and not any(v is self.quick and v.isVisible()
                            for v, _ in ventanas)
                and not self.burbuja.isVisible()):
            destino = self._avatar_base_transitorios
            self._avatar_base_transitorios = None
        self._acomodando_actividad = True
        try:
            if destino is not None:
                self.avatar.move(destino)
            for ventana, posicion in ventanas:
                if ventana.isVisible():
                    ventana.move(posicion)
        finally:
            self._acomodando_actividad = False

    def _junto_actividad_avatar(self):
        posicion = self._posicion_actividad_avatar()
        if posicion is None:
            posicion = self._posicion_actividad_avatar(a_la_derecha=True)
        return posicion

    def _sincronizar_actividad_avatar(self):
        if not hasattr(self, "actividad_avatar"):
            return
        chat_visible = self.cajones["chat"][0].isVisible()
        mostrar = (self.avatar.isVisible() and not chat_visible
                   and not self._actividad_avatar_manual
                   and not self._roleplay_activo()
                   and self._actividad_avatar_solicitada)
        if not mostrar:
            self._actividad_reintento.stop()
            if self.actividad_avatar.isVisible():
                self.actividad_avatar.hide()
            if self._actividad_avatar_desplazamiento is not None:
                self._restaurar_actividad()
            return
        if self.actividad_avatar.isVisible():
            posicion = (self._posicion_actividad_avatar()
                        or self._posicion_actividad_avatar(a_la_derecha=True))
            self.actividad_avatar.move(*posicion)
            self.actividad_avatar.raise_()
            return
        posicion = self._posicion_actividad_avatar()
        if posicion is None:
            if self._desplazar_grupo_actividad():
                posicion = self._posicion_actividad_avatar()
            if posicion is None and self.avatar._walk.isActive():
                self._actividad_reintento.start()
                return
            if posicion is None:
                posicion = self._posicion_actividad_avatar(a_la_derecha=True)
        self.actividad_avatar.move(*posicion)
        self.actividad_avatar.show()
        self.actividad_avatar.raise_()
        self._actividad_reintento.stop()

    def _quick_altura(self):
        ajustar_editor(self.quick_entrada, 26)

    def _quick_modo(self, *_):
        codigo = self.quick_modo.currentText() == "Código"
        self.quick_submodo.setVisible(codigo)
        permitido = self._constructor_ui_permitido(
            codigo, bool(self.config.get("modo_api_codigo")))
        constructor = codigo and permitido and self.quick_submodo.currentText() == "Constructor"
        self.quick_proyecto.setVisible(constructor)
        if constructor:
            from utils.workspace import ruta_base
            self.quick_ruta.setText(Path(ruta_base()).name)
        self._actualizar_gating_rapido()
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
                else "simple") if es_codigo else "chat"
        if modo == "constructor" and not self._constructor_ui_permitido(
                True, bool(self.config.get("modo_api_codigo"))):
            modo = "simple"
            self._avisar_constructor_local()
        self.cajones["chat"][1].append_user(texto)
        self.quick_estado.setText("Generando")
        self.quick_estado.show()
        self._enviar_chat(texto, es_codigo, adj, "auto" if self.quick_modo.currentText() == "Híbrido" else modo)

    def _quick_adjuntar(self):
        rutas, _ = QFileDialog.getOpenFileNames(self.quick, "Adjuntar archivos", "",
                                                "Todos (*.*)")
        self._agregar_adjuntos_quick(rutas)

    def _agregar_adjuntos_quick(self, rutas):
        from view_qt.archivos_arrastre import archivos_locales
        for r in archivos_locales(rutas):
            if r not in self._quick_adjuntos:
                self._quick_adjuntos.append(r)
        self._quick_chips()

    def _quick_chips(self):
        if not self._quick_adjuntos:
            self.quick_chips.hide()
            self.quick_chips.setText("")
            return
        self.quick_chips.show()
        self.quick_chips.setText("📎 " + " · ".join(Path(r).name for r in self._quick_adjuntos))

    def _elegir_quick_proyecto(self):
        d = QFileDialog.getExistingDirectory(self.quick, "Carpeta de proyecto")
        if d:
            self.config["ruta_archivos"] = d
            guardar_configuracion(self.config)
            self.quick_ruta.setText(Path(d).name)
            try:
                self.cajones["chat"][1].set_proyecto(d)
            except Exception:
                pass

    def _quick_sesiones(self):
        self.toggle("chat")

    def _quick_reanudar(self):
        from services.tools import cache_proyecto
        sid = cache_proyecto.sesion_activa_id()
        if not sid:
            return
        if not self._constructor_ui_permitido(
                True, bool(self.config.get("modo_api_codigo"))):
            QMessageBox.information(
                None, "Constructor local",
                "Reanudar necesita Constructor. Actívalo en Ajustes o usa API.")
            return
        cache_proyecto.marcar_continuacion()
        self.quick_modo.setCurrentText("Código")
        self.quick_submodo.setCurrentText("Constructor")
        texto = ("Continúa el trabajo pendiente de esta sesión. "
                 "Comprueba el estado en disco antes de cambiar archivos.")
        self.cajones["chat"][1]._cargar_sesion(sid)
        self.cajones["chat"][1].append_user(texto)
        self.quick_estado.setText("Reanudando…")
        self.quick_estado.show()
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
        if obj in (getattr(self, "tab_chat", None), getattr(self, "quick", None)) and e.type() in (
                QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            rutas = self._rutas_mime(e.mimeData())
            if rutas:
                e.setDropAction(Qt.CopyAction)
                e.accept()
                if e.type() == QEvent.Drop:
                    if obj is self.tab_chat:
                        self._soltar_archivos_avatar(rutas)
                    else:
                        self._agregar_adjuntos_quick(rutas)
                return True
        if not hasattr(self, "quick_entrada"):
            return super().eventFilter(obj, e)
        if obj is self.quick_entrada and e.type() == QEvent.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.quick.hide()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
                self._quick_enviar()
                return True
        if obj is self.burbuja_entrada and e.type() == QEvent.KeyPress:
            if e.key() == Qt.Key_Escape:
                self._plegar_burbuja()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
                self._burbuja_enviar()
                return True
        if obj is self.burbuja and e.type() == QEvent.Enter:
            self._burbuja_out.stop()
        if obj is self.burbuja and e.type() == QEvent.Leave:
            self._burbuja_out.start()
        if obj is self.quick and e.type() == QEvent.LayoutRequest:
            self.quick.adjustSize()
        if obj is self.quick and e.type() == QEvent.Hide:
            self._acciones.hide()
            self._quick_move_timer.stop()
            if not self._quick_fijo:
                self._cerrar_transitorio_avatar(self.quick)
        if obj is self.quick and e.type() == QEvent.Resize and self.quick.isVisible():
            area = self.quick.screen().availableGeometry()
            self.quick.move(max(area.left(), min(self.quick.x(), area.right() + 1 - self.quick.width())),
                            max(area.top(), min(self.quick.y(), area.bottom() + 1 - self.quick.height())))
        for ventana in getattr(self, "_ventanas_seguidas", []):
            if obj is ventana:
                if e.type() == QEvent.Show:
                    self._ventana_secundaria = ventana
                    self._seg_timer.start()
                elif e.type() in (QEvent.Move, QEvent.Resize):
                    if self._ventana_secundaria is ventana:
                        self._seg_timer.start()
                elif e.type() == QEvent.Hide:
                    if self._ventana_secundaria is ventana:
                        self._seg_timer.stop()
                    if ventana in (getattr(self, "quick", None),
                                   getattr(self, "personalizar", None)):
                        self._cerrar_transitorio_avatar(ventana)
                break
        return super().eventFilter(obj, e)

    def _menu_acciones(self, boton):
        if self._acciones.isVisible():
            self._acciones.hide()
            return
        self._actualizar_gating_menu()
        if self._acciones.parentWidget() is not boton.window():
            self._acciones.setParent(boton.window(), Qt.Popup)
        self._acciones.popup(boton.mapToGlobal(boton.rect().bottomLeft()))

    def _avanzado_permitido(self):
        from services.tools import avanzado
        return avanzado.permitido(self.config)

    def _construir_menu_acciones(self):
        self._acciones = QMenu(self.quick)
        self._menus_avanzados = []

        def sub(titulo):
            menu = self._acciones.addMenu(titulo)
            self._menus_avanzados.append(menu)
            return menu

        internet = sub("Internet…")
        for texto, modo in (
                ("Buscar en internet…", "Buscar"),
                ("Investigar con fuentes…", "Investigar"),
                ("Leer / resumir página…", "Leer URL"),
                ("Buscar imágenes…", "Buscar imágenes"),
                ("Descargar URL / archivo…", "Descargar URL"),
                ("Abrir URL…", "Abrir URL")):
            internet.addAction(texto, lambda m=modo: self._abrir_dialogo_internet(m))

        docs = sub("Documentos…")
        for texto, tipo in (
                ("Crear Word…", "Word"), ("Crear Excel…", "Excel"),
                ("Crear PowerPoint…", "PowerPoint"), ("Crear PDF simple…", "PDF simple"),
                ("Crear PDF con LaTeX…", "PDF con LaTeX")):
            docs.addAction(texto, lambda t=tipo: self._abrir_dialogo_documento(t))
        docs.addAction("Editar PDF LaTeX (márgenes/autor)…", self._abrir_dialogo_latex)

        conv = sub("Convertir…")
        conv.addAction("Convertir archivos…", self._abrir_dialogo_convertir)
        conv.addAction("Operar PDF (unir/dividir/rotar/comprimir)…",
                       self._abrir_dialogo_pdf)

        archivos = sub("Archivos…")
        for texto, accion in (
                ("Renombrar en lote…", "Renombrar lote"),
                ("Buscar duplicados…", "Duplicados"),
                ("Comprimir ZIP…", "Comprimir ZIP"),
                ("Extraer ZIP…", "Extraer ZIP"),
                ("Hash SHA-256…", "Hash"),
                ("Uso de disco…", "Uso de disco")):
            archivos.addAction(texto, lambda a=accion: self._abrir_dialogo_archivos(a))

        office = sub("Office en vivo…")
        office.addAction("Editar PowerPoint/Word/Excel…",
                         lambda: self._abrir_dialogo_office())
        office.addAction("Estado de Office abierto…", self._estado_office)

        sistema = self._acciones.addMenu("Sistema…")
        sistema.addAction("Captura de pantalla", self._captura)
        sistema.addAction("Ajustes de sonido", lambda: self._accion("volumen"))
        sistema.addAction("Configuración de pantalla", lambda: self._accion("pantalla"))
        sistema.addAction("Administrador de tareas", lambda: self._accion("herramientas"))
        sistema.addAction("Ordenar carpeta.", self._orden)
        sistema.addAction("Abrir Descargas", lambda: self._accion("archivos"))
        sistema.addSeparator()
        sistema.addAction("Reiniciar como administrador", self._reiniciar_admin)
        sistema.addAction("Reiniciar sin administrador", self._reiniciar_sin_admin)

        self._acciones.addSeparator()
        self._acciones.addAction("Hablar ahora (mic)", self._hablar_ahora)
        self._acciones.addAction("Mostrar maestro", self._mostrar_maestro)
        self._acciones.addAction("Ajustes", self.personalizar_show)
        self._acciones.aboutToHide.connect(lambda: self._burbuja_out.start())

    def _actualizar_gating_menu(self):
        activo = self._avanzado_permitido()
        for menu in getattr(self, "_menus_avanzados", []):
            menu.setEnabled(activo)
            menu.setToolTip("" if activo else
                            "Activa Herramientas avanzadas en Ajustes o usa API")

    def _abrir_dialogo_internet(self, modo):
        from view_qt.acciones_qt import DialogoInternet
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoInternet(modo, self.quick))

    def _abrir_dialogo_documento(self, tipo):
        from view_qt.acciones_qt import DialogoDocumento
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoDocumento(tipo, self.quick))

    def _abrir_dialogo_convertir(self):
        from view_qt.acciones_qt import DialogoConvertir
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoConvertir(self.quick))

    def _abrir_dialogo_archivos(self, accion):
        from view_qt.acciones_qt import DialogoArchivos
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoArchivos(accion, self.quick))

    def _abrir_dialogo_pdf(self):
        from view_qt.acciones_qt import DialogoPDF
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoPDF(self.quick))

    def _abrir_dialogo_latex(self):
        from view_qt.acciones_qt import DialogoEditarLatex
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoEditarLatex(self.quick))

    def _abrir_dialogo_office(self):
        from view_qt.acciones_qt import DialogoOffice
        if not self._avanzado_permitido():
            self._avisar_avanzado()
            return
        self._ejecutar_dialogo(DialogoOffice(self.quick, self._prompt_constructor))

    def _estado_office(self):
        from services.tools import office_live
        try:
            estado = office_live.estado_office()
            texto = "\n".join(f"{k}: {', '.join(v) if v else 'sin documentos'}"
                              for k, v in estado.items())
        except Exception as exc:
            texto = f"Office no disponible: {exc}"
        self._mostrar_resultado_accion(texto)

    def _prompt_constructor(self, prompt):
        if not self._constructor_ui_permitido(
                True, bool(self.config.get("modo_api_codigo"))):
            self._avisar_avanzado()
            return
        chat = self.cajones["chat"][1]
        if not self.cajones["chat"][0].isVisible():
            self.toggle("chat")
        chat.combo_modo.setCurrentText("Código")
        chat.combo_submodo.setCurrentText("Constructor")
        chat.append_user(prompt)
        self._enviar_chat(prompt, True, [], "constructor")

    def _mostrar_resultado_accion(self, texto):
        try:
            self.cajones["chat"][1].append_ia(str(texto))
        except Exception:
            pass
        QMessageBox.information(self.quick, "ZeraiME", str(texto)[:1800])

    def _mostrar_maestro(self):
        self.maestro.showNormal()
        self.maestro.raise_()
        self.maestro.activateWindow()

    def _avisar_avanzado(self):
        QMessageBox.information(
            self.quick, "Herramientas avanzadas",
            "Estas funciones están desactivadas en modo Local.\n"
            "Actívalas en Ajustes o cambia a API.")

    def _construir_personalizar(self):
        self.personalizar = VentanaAero(self.nombre_tema)
        p = self.personalizar.raiz
        p.setContentsMargins(15, 13, 15, 15)
        p.setSpacing(7)
        cab = QHBoxLayout()
        cab.addWidget(M.titulo_glow("Personalización", 16), 1)
        cerrar = QPushButton("✕")
        cerrar.setFixedSize(22, 22)
        cerrar.setCursor(Qt.PointingHandCursor)
        cerrar.setToolTip("Cerrar ajustes")
        cerrar.setAccessibleName("Cerrar ajustes")
        cerrar.setStyleSheet(
            "QPushButton{background:transparent;border:none;"
            "font-size:16px;font-weight:bold;}"
            "QPushButton:hover{background:rgba(255,255,255,45);border-radius:11px;}")
        cerrar.clicked.connect(self.personalizar.hide)
        cab.addWidget(cerrar, 0, Qt.AlignTop)
        p.addLayout(cab)
        self._personalizar_escape = QShortcut(QKeySequence("Esc"), self.personalizar)
        self._personalizar_escape.setContext(Qt.WidgetWithChildrenShortcut)
        self._personalizar_escape.activated.connect(self.personalizar.hide)
        self.combo_tema = QComboBox()
        temas = list(M.TEMAS)
        if "Personalizado" not in temas:
            temas.append("Personalizado")
        self.combo_tema.addItems(temas)
        self.combo_tema.setCurrentText(self.nombre_tema)
        self.combo_tema.currentTextChanged.connect(self.aplicar_tema)
        self.combo_tema.setMinimumHeight(29)
        self.combo_tema.setAccessibleName("Tema de escritorio")
        p.addWidget(self.combo_tema)
        nivel = QHBoxLayout()
        nivel.addWidget(QLabel("Transparencia del vidrio"), 1)
        porcentaje = QLabel()
        nivel.addWidget(porcentaje)
        p.addLayout(nivel)
        self.slider_trans = QSlider(Qt.Horizontal)
        self.slider_trans.setRange(0, 100)
        self.slider_trans.setValue(int(float(self.config.get("transparencia", 0.5)) * 100))
        porcentaje.setText(f"{self.slider_trans.value()} %")
        self.slider_trans.valueChanged.connect(lambda v: porcentaje.setText(f"{v} %"))
        self.slider_trans.valueChanged.connect(self._trans)
        p.addWidget(self.slider_trans)
        apariencia = QHBoxLayout()
        p.addLayout(apariencia)
        p.addSpacing(6)
        p.addWidget(M.titulo_glow("Motor del agente", 14))
        self.ck_constructor_local = QCheckBox("Activar el constructor local")
        self.ck_constructor_local.setToolTip(
            "Permite usar Constructor con el modelo local. Desactivado por defecto.")
        self.ck_constructor_local.setChecked(self._constructor_local_activo())
        self.ck_constructor_local.toggled.connect(self._set_constructor_local)
        p.addWidget(self.ck_constructor_local)
        recursos = M.BotonGel("Modelos y recursos…", M.tok(self.nombre_tema)["tab"])
        recursos.clicked.connect(self._abrir_recursos)
        self.ck_avanzadas_local = QCheckBox("Herramientas avanzadas en modo local")
        self.ck_avanzadas_local.setToolTip(
            "Internet, documentos, conversión y Office con modelo local. "
            "Desactivado por defecto; requiere un equipo potente.")
        self.ck_avanzadas_local.setChecked(
            bool((self.config.get("agente") or {}).get("herramientas_avanzadas_local")))
        self.ck_avanzadas_local.toggled.connect(self._set_avanzadas_local)
        p.addWidget(self.ck_avanzadas_local)
        b_api = M.BotonGel("Configuración API", M.tok(self.nombre_tema)["tab"])
        b_api.clicked.connect(self._abrir_config_api)
        motores = QHBoxLayout()
        motores.addWidget(recursos)
        motores.addWidget(b_api)
        p.addLayout(motores)
        b_pal = M.BotonGel("Tema personalizado…", M.tok(self.nombre_tema)["tab"])
        b_pal.clicked.connect(self._abrir_paleta)
        apariencia.addWidget(b_pal)
        b_tabs = M.BotonGel("Mover pestañas…", M.tok(self.nombre_tema)["tab"])
        b_tabs.clicked.connect(self._abrir_editor_pestanas)
        apariencia.addWidget(b_tabs)
        for btn in self.personalizar.findChildren(M.BotonGel):
            btn.setFixedHeight(31)
            btn._size = 12
        self.personalizar.setMinimumWidth(351)
        self.personalizar.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.personalizar.move(scr.center().x() - self.personalizar.width() // 2, scr.y() + 85)

    def toggle(self, nombre):
        v, cont = self.cajones[nombre]
        if nombre in ("programas", "mcp"):
            try:
                cont._refrescar()
            except Exception:
                pass
        if v.isVisible():
            if self.config.get(f"cajon_fijado_{nombre}", False):
                self._sincronizar_actividad_avatar()
                return
            self._restablecer_cajon(nombre)
            v.hide()
            if nombre == "chat":
                self._chat_separado = False
                v.resize(*CAJON_CHAT)
                self._mover_cajon("chat", "abajo")
        else:
            if nombre != "chat" or not getattr(self, "_chat_separado", False):
                self._posicionar_cajon_junto_tab(nombre)
            v.show()
            v.raise_()
        self._sincronizar_actividad_avatar()

    def _construir_controles_cajon(self, ventana, nombre):
        barra = QWidget()
        barra.setFixedHeight(22)
        hb = QHBoxLayout(barra)
        hb.setContentsMargins(2, 0, 2, 0)
        hb.setSpacing(2)
        hb.addStretch(1)
        maxi = QPushButton("□")
        maxi.setFixedSize(20, 20)
        maxi.setCursor(Qt.PointingHandCursor)
        maxi.setToolTip("Agrandar y centrar")
        maxi.setAccessibleName("Agrandar")
        maxi.setStyleSheet(
            "QPushButton{color:#fff;background:transparent;border:none;"
            "font-size:14px;}QPushButton:hover{background:rgba(255,255,255,45);"
            "border-radius:10px;}")
        maxi.clicked.connect(lambda _=False, n=nombre: self._maximizar_cajon(n))
        cerrar = QPushButton("✕")
        cerrar.setFixedSize(20, 20)
        cerrar.setCursor(Qt.PointingHandCursor)
        cerrar.setToolTip("Cerrar esta pestaña")
        cerrar.setAccessibleName("Cerrar pestaña")
        cerrar.setStyleSheet(
            "QPushButton{color:#fff;background:transparent;border:none;"
            "font-size:14px;font-weight:bold;}QPushButton:hover{background:"
            "rgba(185,74,72,180);border-radius:10px;}")
        cerrar.clicked.connect(lambda _=False, n=nombre: self._cerrar_cajon(n))
        hb.addWidget(maxi)
        hb.addWidget(cerrar)
        ventana.raiz.insertWidget(0, barra)
        ventana._boton_max = maxi

    def _posicionar_cajon_junto_tab(self, nombre):
        v, _ = self.cajones[nombre]
        tab = {"general": self.tab_general, "programas": self.tab_programas,
               "chat": self.tab_chat, "mcp": self.tab_mcp}.get(nombre)
        if tab is None:
            return
        scr = QGuiApplication.primaryScreen().availableGeometry()
        edge = (self._layout_pestanas().get(nombre.title(), {}) or {}).get("edge")
        if edge is None:
            edge = {"general": "left", "programas": "right", "chat": "bottom",
                    "mcp": "left"}[nombre]
        geo = tab.frameGeometry()
        w, h = v.width(), v.height()
        if edge == "left":
            x, y = geo.right() + 8, geo.center().y() - h // 2
        elif edge == "right":
            x, y = geo.left() - w - 8, geo.center().y() - h // 2
        elif edge == "top":
            x, y = geo.center().x() - w // 2, geo.bottom() + 8
        else:
            x, y = geo.center().x() - w // 2, geo.top() - h - 8
        x = max(scr.left(), min(x, scr.right() + 1 - w))
        y = max(scr.top(), min(y, scr.bottom() + 1 - h))
        v.move(x, y)

    def _maximizar_cajon(self, nombre):
        v, _ = self.cajones[nombre]
        scr = QGuiApplication.primaryScreen().availableGeometry()
        if getattr(v, "_agrandado", False):
            geo = getattr(v, "_geo_anterior", None)
            if geo:
                v.setGeometry(geo)
            v._agrandado = False
            if getattr(v, "_boton_max", None):
                v._boton_max.setText("□")
            return
        v._geo_anterior = v.geometry()
        tam = {"general": (560, 680), "programas": (520, 680),
               "chat": (820, 580), "mcp": (620, 720)}[nombre]
        w, h = min(tam[0], scr.width() - 20), min(tam[1], scr.height() - 20)
        v.resize(w, h)
        v.move(scr.center().x() - w // 2, scr.center().y() - h // 2)
        v._agrandado = True
        if getattr(v, "_boton_max", None):
            v._boton_max.setText("❐")
        v.raise_()

    def _cerrar_cajon(self, nombre):
        self.config[f"cajon_fijado_{nombre}"] = False
        guardar_configuracion(self.config)
        self._restablecer_cajon(nombre)
        v, _ = self.cajones[nombre]
        v.hide()

    def _restablecer_cajon(self, nombre):
        v, _ = self.cajones[nombre]
        if not getattr(v, "_agrandado", False):
            return
        geo = getattr(v, "_geo_anterior", None)
        if geo:
            v.setGeometry(geo)
        v._agrandado = False
        v._geo_anterior = None
        boton = getattr(v, "_boton_max", None)
        if boton:
            boton.setText("□")

    def _menu_cajon(self, nombre):
        v, _ = self.cajones[nombre]
        m = QMenu()
        visible = v.isVisible()
        if visible:
            m.addAction("Cerrar", lambda: self._cerrar_cajon(nombre))
        else:
            m.addAction("Abrir", lambda: self.toggle(nombre))
        tamanos = [("Pequeña", (308, 340)),
                   ("Mediana", CAJON_CHAT if nombre == "chat" else CAJON_COMPACTO)]
        tamanos.append(("Grande", CHAT_AMPLIADO if nombre == "chat" else (460, 540)))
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
            v.move(scr.x() + 8, scr.y() + max(8, (scr.height() - h) // 2))
        elif lado == "der":
            v.move(scr.right() - w - 8, scr.y() + max(8, (scr.height() - h) // 2))
        else:
            v.move(scr.x() + max(8, (scr.width() - w) // 2),
                   max(scr.y(), scr.bottom() - h - self.tab_chat.height()))
        v.raise_()

    def _alternar_fijar(self, nombre):
        clave = f"cajon_fijado_{nombre}"
        self.config[clave] = not self.config.get(clave, False)
        guardar_configuracion(self.config)
        if self.config[clave]:
            v, _ = self.cajones[nombre]
            v.show()
            v.raise_()

    def _constructor_ui_permitido(self, codigo=True, api=None):
        if not codigo:
            return True
        if api is None:
            api = bool(self.config.get("modo_api_codigo"))
        return bool(api) or self._constructor_local_activo()

    def _set_constructor_local(self, activo):
        agente = dict(self.config.get("agente") or {})
        agente["constructor_local"] = bool(activo)
        self.config["agente"] = agente
        guardar_configuracion(self.config)
        try:
            self.cajones["chat"][1]._actualizar_submodo()
        except Exception:
            pass
        self._actualizar_gating_rapido()

    def _set_avanzadas_local(self, activo):
        agente = dict(self.config.get("agente") or {})
        agente["herramientas_avanzadas_local"] = bool(activo)
        self.config["agente"] = agente
        guardar_configuracion(self.config)
        self._actualizar_gating_menu()

    def _actualizar_gating_rapido(self):
        if not hasattr(self, "quick"):
            return
        codigo = self.quick_modo.currentText() == "Código"
        permitido = self._constructor_ui_permitido(
            codigo, bool(self.config.get("modo_api_codigo")))
        modelo = self.quick_submodo.model()
        if modelo is not None and modelo.rowCount() > 1:
            modelo.item(1).setEnabled(permitido)
        if not permitido and self.quick_submodo.currentText() == "Constructor":
            self.quick_submodo.setCurrentIndex(0)
        self.quick_submodo.setToolTip(
            "Simple o Constructor" if permitido
            else "Constructor local desactivado en Ajustes")
        codigo_b = self.burbuja_modo.currentText() == "Código"
        permitido_b = self._constructor_ui_permitido(
            codigo_b, bool(self.config.get("modo_api_codigo")))
        self.burbuja_constructor.setVisible(codigo_b and permitido_b)

    def _poll_atajo(self):
        import ctypes
        u = ctypes.windll.user32
        pulsado = all(u.GetAsyncKeyState(k) & 0x8000 for k in (0x11, 0x12, 0x20))
        if pulsado and not self._atajo_prev:
            self._alternar_quick()
        self._atajo_prev = pulsado

    def _abrir_recursos(self):
        from view_qt.engine_settings import Recursos
        dlg = Recursos(self.config, self.personalizar)
        self._ejecutar_dialogo(dlg)
        if dlg.result():
            if not isinstance(self.config.get("agente"), dict):
                self.config["agente"] = {}
            self.config["agente"].update(dlg.valores())
            guardar_configuracion(self.config)
            from services.ai_agent import invalidar_cache_llm
            invalidar_cache_llm()

    def _abrir_config_api(self):
        from view_qt.api_settings_qt import DialogoApiQt
        dlg = DialogoApiQt(self.nombre_tema)
        self._ejecutar_dialogo(dlg)

    def _abrir_paleta(self):
        dlg = paleta_qt.DialogoPaleta(self.config, self.aplicar_tema)
        self._ejecutar_dialogo(dlg)

    def _posicion_grid(self, widget, col, fila, scr):
        w, h = widget.width(), widget.height()
        x = (0, (scr.width() - w) // 2, scr.width() - w)[col]
        y = (0, (scr.height() - h) // 2, scr.height() - h)[fila]
        return max(0, min(x, scr.width() - w)), max(0, min(y, scr.height() - h))

    def _layout_pestanas(self):
        layout = self.config.get("pestanas_layout")
        if layout:
            layout = {k: dict(v) for k, v in layout.items() if isinstance(v, dict)}
            layout.setdefault("MCP", {"edge": "left", "offset": 82})
            return layout
        grid = self.config.get("pestanas_grid")
        if grid:
            convertido = {}
            for nombre, valor in grid.items():
                if not isinstance(valor, (list, tuple)) or len(valor) != 2:
                    continue
                col, fila = int(valor[0]), int(valor[1])
                if col == 0:
                    edge, offset = "left", (25, 50, 75)[max(0, min(2, fila))]
                elif col == 2:
                    edge, offset = "right", (25, 50, 75)[max(0, min(2, fila))]
                elif fila == 2:
                    edge, offset = "bottom", (25, 50, 75)[max(0, min(2, col))]
                else:
                    edge, offset = "top", (25, 50, 75)[max(0, min(2, col))]
                convertido[nombre] = {"edge": edge, "offset": offset}
            if convertido:
                return convertido
        return {"General": {"edge": "left", "offset": 50},
                "Programas": {"edge": "right", "offset": 50},
                "Chat": {"edge": "bottom", "offset": 50},
                "MCP": {"edge": "left", "offset": 82}}

    def _aplicar_posiciones_pestanas(self, layout=None):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        layout = layout or self._layout_pestanas()
        widgets = {"General": self.tab_general, "Programas": self.tab_programas,
                   "Chat": self.tab_chat, "MCP": self.tab_mcp}
        for nombre, widget in widgets.items():
            try:
                datos = layout.get(nombre, self._layout_pestanas()[nombre])
                edge = datos.get("edge", "left")
                offset = max(0, min(100, int(datos.get("offset", 50)))) / 100.0
                vertical = edge in ("left", "right")
                if nombre == "Chat":
                    widget.set_vertical(vertical, edge if vertical else "right")
                else:
                    widget.set_lado(edge if vertical else "left")
                    widget.set_horizontal(not vertical)
                w, h = widget.width(), widget.height()
                if edge == "left":
                    x, y = 0, round(offset * max(0, scr.height() - h))
                elif edge == "right":
                    x, y = scr.width() - w, round(offset * max(0, scr.height() - h))
                elif edge == "bottom":
                    x, y = round(offset * max(0, scr.width() - w)), scr.height() - h
                else:
                    x, y = round(offset * max(0, scr.width() - w)), 0
                widget.move(max(0, min(x, scr.width() - w)),
                            max(0, min(y, scr.height() - h)))
            except Exception:
                pass

    def _abrir_editor_pestanas(self):
        from view_qt.pestanas_qt import DialogoPestanas
        dlg = DialogoPestanas(self._layout_pestanas())
        dlg.vista_previa.connect(self._aplicar_posiciones_pestanas)
        dlg.aplicado.connect(self._guardar_grid_pestanas)
        dlg.restaurado.connect(self._restaurar_layout_pestanas)
        self._ejecutar_dialogo(dlg)

    def _guardar_grid_pestanas(self, layout):
        if any(isinstance(v, (list, tuple)) for v in layout.values()):
            self.config["pestanas_grid"] = {k: list(v) for k, v in layout.items()}
            self.config.pop("pestanas_layout", None)
        else:
            self.config["pestanas_layout"] = {k: dict(v) for k, v in layout.items()}
        guardar_configuracion(self.config)
        self._aplicar_posiciones_pestanas(layout)
        for nombre, (ventana, _panel) in self.cajones.items():
            if ventana.isVisible():
                self._posicionar_cajon_junto_tab(nombre)

    def _restaurar_layout_pestanas(self, layout):
        if not isinstance(layout, dict):
            return
        self.config["pestanas_layout"] = {k: dict(v) for k, v in layout.items()}
        guardar_configuracion(self.config)
        self._aplicar_posiciones_pestanas(layout)

    def _nuevo_chat(self):
        from services.tools import cache_proyecto
        from services import ai_agent
        cache_proyecto.nueva_sesion("", "chat")
        ai_agent.reiniciar_memoria()
        try:
            self.actividad_avatar.hide()
            self._actividad_avatar_solicitada = False
            self._actividad_avatar_manual = False
            self._actividad_reintento.stop()
            self._restaurar_actividad()
        except Exception:
            pass
        self.cajones["chat"][1]._refrescar_sesiones()

    def _buscar_internet(self, texto):
        self.avatar.gesto("buscar")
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
        self._enviar_chat("Revisa y corrige este código:\n" + codigo, True, [], "simple")

    def _toggle_separar_chat(self):
        v, _ = self.cajones["chat"]
        scr = v.screen().availableGeometry()
        self._chat_separado = not getattr(self, "_chat_separado", False)
        if self._chat_separado:
            v.resize(*CHAT_AMPLIADO)
            v.move(max(scr.x(), scr.center().x() - v.width() // 2),
                   max(scr.y(), scr.center().y() - v.height() // 2))
        else:
            v.resize(*CAJON_CHAT)
            self._mover_cajon("chat", "abajo")
        v.raise_()

    def _alternar_quick(self):
        if self.quick.isVisible():
            self.quick.hide()
        else:
            self.quick_show()

    def quick_show(self, anclado=False, *, fijo_junto_avatar=False):
        self._cerrar_burbuja()
        self._quick_fijo = fijo_junto_avatar
        self._quick_anclado = anclado and not fijo_junto_avatar
        junto_al_avatar = anclado or fijo_junto_avatar
        if not junto_al_avatar:
            self._abrir_transitorio_avatar(self.quick)
        elif self.quick in self._transitorios_avatar:
            self._transitorios_avatar.remove(self.quick)
            if not self._transitorios_avatar:
                self._avatar_base_transitorios = None
        if fijo_junto_avatar:
            self._quick_move_timer.stop()
            if self._ventana_secundaria is self.quick:
                self._seg_timer.stop()
                self._ventana_secundaria = None
        self.quick.adjustSize()
        if junto_al_avatar:
            self.quick.move(*self._junto_avatar(usar_sprite=fijo_junto_avatar))
        else:
            scr = self.avatar.screen().availableGeometry()
            if not scr.contains(self.quick.frameGeometry()):
                self.quick.move(*self._junto_avatar())
        self.quick.show()
        self.quick.raise_()
        self.quick.activateWindow()
        if not fijo_junto_avatar:
            self._marcar_ventana(self.quick)
        self._sincronizar_actividad_avatar()
        self.quick_entrada.setFocus()
        if not junto_al_avatar:
            self._zerai_junto_quick(al_llegar="abrir")
        else:
            self.avatar.gesto("abrir")

    def _junto_avatar(self, ventana=None, *, usar_sprite=False):
        ventana = ventana if ventana is not None else self.quick
        scr = self.avatar.screen().availableGeometry()
        figura = (self.avatar.rect_sprite() if usar_sprite or ventana is self.burbuja
                  else self.avatar.frameGeometry())
        ax = figura.right() + 5
        if ax + ventana.width() > scr.right() + 1:
            ax = figura.left() - ventana.width() - 4
        ax = max(scr.x(), min(ax, scr.right() + 1 - ventana.width()))
        ay = max(scr.y(), min(figura.y() + 3, scr.bottom() + 1 - ventana.height()))
        return ax, ay

    def _recolocar_quick(self):
        if hasattr(self, "quick") and self.quick.isVisible() and self._quick_anclado:
            self.quick.move(*self._junto_avatar())
        if (hasattr(self, "adjuntos_ventana")
                and self.adjuntos_ventana.isVisible()):
            self.adjuntos_ventana.move(
                *self._junto_avatar(self.adjuntos_ventana))
        if (hasattr(self, "actividad_avatar")
                and self.actividad_avatar.isVisible()
                and self.avatar.isVisible()):
            self.actividad_avatar.move(*self._junto_actividad_avatar())
        if self.burbuja.isVisible():
            if self.avatar.isVisible():
                self.burbuja.move(*self._junto_burbuja())
            else:
                self._cerrar_burbuja()

    def _rutas_mime(self, mime):
        from view_qt.archivos_arrastre import rutas_mime
        return rutas_mime(mime)

    def _arrastre_overlay(self, e):
        rutas = self._rutas_mime(e.mimeData())
        if e.type() in (QEvent.DragEnter, QEvent.DragMove):
            if (rutas and self.avatar.isVisible()
                    and self.avatar.frameGeometry().contains(QCursor.pos())):
                e.acceptProposedAction()
            else:
                e.ignore()
            return True
        if (rutas and self.avatar.isVisible()
                and self.avatar.frameGeometry().contains(QCursor.pos())):
            e.acceptProposedAction()
            self._soltar_archivos_avatar(rutas)
        else:
            e.ignore()
        return True

    def _soltar_archivos_avatar(self, rutas):
        self._agregar_adjuntos_avatar(rutas)
        if not self.cajones["chat"][0].isVisible():
            self.toggle("chat")
        self.avatar.gesto("exito")

    def _agregar_adjuntos_avatar(self, rutas):
        self.cajones["chat"][1].agregar_adjuntos(rutas)

    def _quitar_adjunto_avatar(self, ruta):
        self.cajones["chat"][1].quitar_adjunto_ruta(ruta)

    def _vaciar_adjuntos(self):
        self.cajones["chat"][1].limpiar_adjuntos()

    def _colocar_adjuntos(self):
        if not hasattr(self, "adjuntos_ventana"):
            return
        self.adjuntos_ventana.move(
            *self._junto_avatar(self.adjuntos_ventana))

    def _actualizar_adjuntos_ventana(self, rutas):
        if not hasattr(self, "adjuntos_ventana"):
            return
        antes = set(self.adjuntos_ventana.rutas)
        self.adjuntos_ventana.set_rutas(rutas)
        if not rutas:
            return
        self._colocar_adjuntos()
        if set(rutas) - antes:
            self.adjuntos_ventana.animar_entrada()
        else:
            self.adjuntos_ventana.show()
            self.adjuntos_ventana.raise_()

    def _lado_libre(self, w):
        scr = w.screen().availableGeometry()
        geo = w.frameGeometry()
        aw, ah = self.avatar.width(), self.avatar.height()
        izquierda = geo.left() - aw - 10
        derecha = geo.right() + 11
        cabe_izq = izquierda >= scr.left()
        cabe_der = derecha + aw <= scr.right() + 1
        if cabe_izq:
            x = izquierda
        elif cabe_der:
            x = derecha
        else:
            x = max(scr.left(), min(geo.center().x() - aw // 2,
                                      scr.right() + 1 - aw))
        y = max(scr.top(), min(geo.bottom() + 1 - ah, scr.bottom() + 1 - ah))
        return x, y

    def _registrar_ventana_secundaria(self, ventana):
        if ventana is None:
            return
        if ventana not in self._ventanas_seguidas:
            self._ventanas_seguidas.append(ventana)
            ventana.installEventFilter(self)

    def _transitorio_visible(self, ventana):
        if ventana is self.quick:
            return self.quick.isVisible() and not (self._quick_anclado or self._quick_fijo)
        return ventana.isVisible()

    def _abrir_transitorio_avatar(self, ventana):
        if not any(self._transitorio_visible(w) for w in self._transitorios_avatar):
            self._avatar_base_transitorios = self.avatar.pos()
        self._transitorios_avatar = [
            w for w in self._transitorios_avatar
            if w is not ventana and self._transitorio_visible(w)]
        self._transitorios_avatar.append(ventana)

    def _cerrar_transitorio_avatar(self, ventana):
        self._transitorios_avatar = [
            w for w in self._transitorios_avatar
            if w is not ventana and self._transitorio_visible(w)]
        if self._transitorios_avatar:
            restante = self._transitorios_avatar[-1]
            self._marcar_ventana(restante)
            if self.avatar.isVisible():
                self.avatar.caminar_hasta(*self._lado_libre(restante),
                                          pantalla=restante.screen())
            return
        if (self.actividad_avatar.isVisible()
                and self._actividad_avatar_desplazamiento is not None):
            self._seg_timer.stop()
            return
        destino, self._avatar_base_transitorios = self._avatar_base_transitorios, None
        self._seg_timer.stop()
        if destino is not None and self.avatar.isVisible():
            self.avatar.caminar_hasta(destino.x(), destino.y())

    def _marcar_ventana(self, ventana):
        self._ventana_secundaria = ventana
        self._seg_timer.start()

    def _seguir_ventana_activa(self):
        ventana = self._ventana_secundaria
        if ventana is None or not ventana.isVisible() or not self.avatar.isVisible():
            return
        x, y = self._lado_libre(ventana)
        self.avatar.caminar_hasta(x, y, pantalla=ventana.screen())

    def _ejecutar_dialogo(self, dialogo):
        if getattr(dialogo, "registra_pdf", False):
            from services.run_context import RunContext
            from services.tools.cache_proyecto import nueva_sesion, sesion_activa_id
            from utils.workspace import ruta_base
            chat = self.cajones["chat"][1]
            sid = chat.combo_sesiones.currentData() or sesion_activa_id() or nueva_sesion()
            workspace = self.config.get("ruta_archivos") or ""
            dialogo.contexto_pdf = RunContext.crear(
                sid, workspace if Path(workspace).is_dir() else ruta_base(), self.config)
            dialogo.aviso_pdf = self.puente.resultado_pdf.emit
        self._registrar_ventana_secundaria(dialogo)
        padre = QApplication.activeWindow()
        if padre is None or padre is dialogo:
            padre = (self.cajones["general"][0] if self.cajones["general"][0].isVisible()
                     else self.maestro)
        try:
            if dialogo.parent() is None and padre is not None:
                dialogo.setParent(padre, Qt.Dialog)
            dialogo.setWindowModality(Qt.ApplicationModal)
            dialogo.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        except Exception:
            pass
        dialogo.show()
        dialogo.raise_()
        dialogo.activateWindow()
        QTimer.singleShot(0, lambda: (dialogo.raise_(), dialogo.activateWindow()))
        try:
            dialogo.exec()
        finally:
            if dialogo in self._ventanas_seguidas:
                self._ventanas_seguidas.remove(dialogo)
                dialogo.removeEventFilter(self)
            if self._ventana_secundaria is dialogo:
                self._ventana_secundaria = None
                self._seg_timer.stop()
            dialogo.deleteLater()

    def _zerai_junto_quick(self, *, al_llegar=None):
        if self.quick.isVisible() and not self._quick_fijo:
            self.avatar.caminar_hasta(*self._lado_libre(self.quick),
                                      al_llegar=al_llegar, pantalla=self.quick.screen())

    def _on_quick_movida(self):
        if not self._quick_fijo:
            self._marcar_ventana(self.quick)
            if not self._quick_anclado:
                self._quick_move_timer.start()
        if (hasattr(self, "actividad_avatar")
                and self.actividad_avatar.isVisible()
                and self.avatar.isVisible()):
            self.actividad_avatar.move(*self._junto_actividad_avatar())

    def personalizar_show(self):
        if not self.personalizar.isVisible():
            self._abrir_transitorio_avatar(self.personalizar)
        self._registrar_ventana_secundaria(self.personalizar)
        self.personalizar.show()
        self.personalizar.raise_()
        self._marcar_ventana(self.personalizar)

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
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.expanduser("~/Downloads")))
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
        self.avatar.gesto("ordenar")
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
        modo = ("constructor" if self.quick_submodo.currentText() == "Constructor"
                else "simple") if es_codigo else "chat"
        self._enviar_chat(texto, es_codigo, [], "auto" if self.quick_modo.currentText() == "Híbrido" else modo)

    def _ir_inicio(self):
        scr = self.avatar.screen().availableGeometry()
        self.avatar.caminar_hasta(scr.x() + 50, scr.bottom() - self.avatar.height() - 24)

    def _toggle_avatar(self):
        if self.avatar.isVisible():
            self.avatar.hide()
            self._cerrar_burbuja()
            self.adjuntos_ventana.hide()
            try:
                self.actividad_avatar.hide()
            except Exception:
                pass
        else:
            self.avatar.show()
            if self.adjuntos_ventana.rutas:
                self._actualizar_adjuntos_ventana(
                    self.cajones["chat"][1].adjuntos_actuales())

    def _roleplay_activo(self):
        return bool(self.config.get("roleplay_activo", False))

    def _aplicar_roleplay_ui(self):
        activo = self._roleplay_activo()
        botones = [self.cajones["chat"][1].btn_roleplay, self.burbuja_roleplay]
        for boton in botones:
            boton.blockSignals(True)
            boton.setChecked(activo)
            boton.setText("Roleplay ON" if activo else "Roleplay")
            boton.blockSignals(False)

    def _set_roleplay(self, activo):
        activo = bool(activo)
        if self._roleplay_activo() != activo:
            self.config["roleplay_activo"] = activo
            guardar_configuracion(self.config)
        self._aplicar_roleplay_ui()
        if activo:
            self._actividad_avatar_solicitada = False
            self._actividad_avatar_manual = True
            self._actividad_reintento.stop()
            self.actividad_avatar.hide()
            self._restaurar_actividad()
        else:
            self._actividad_avatar_manual = False

    def _actualizar_icono_avatar(self):
        carpeta = self.avatar.carpeta_avatar
        preferido = None
        if carpeta is not None and Path(carpeta).name == "ZeraiMiniVariada":
            preferido = (self.config or {}).get("icono_variante")
        ruta = icono_avatar(carpeta, preferido)
        chat = self.cajones.get("chat") if hasattr(self, "cajones") else None
        if chat is not None:
            try:
                chat[1].set_icono_avatar(ruta)
            except Exception:
                pass
        if ruta == getattr(self, "_ruta_icono_avatar", None):
            return
        icono = QIcon(str(ruta))
        if icono.isNull():
            icono = QIcon(str(icono_avatar(None)))
        QApplication.setWindowIcon(icono)
        # La ventana principal publica el icono de esta instancia a la barra de tareas.
        self.maestro.setWindowIcon(icono)
        self._ruta_icono_avatar = ruta

    def _perfil_cambiado(self):
        try:
            self.config = cargar_configuracion()
        except Exception:
            return
        try:
            self.avatar.cargar()
        except Exception:
            pass
        try:
            from services import ai_agent
            ai_agent.reiniciar_memoria()
        except Exception:
            pass
        try:
            self.cajones["programas"][1]._refrescar()
        except Exception:
            pass
        self._sync_api_labels()
        self._actualizar_gating_rapido()
        self._set_roleplay(self._roleplay_activo())
        self._set_escucha(bool(self.config.get("escucha_continua_activa", False)))
        self.cajones["chat"][1].actualizar_voz(self.config.get("voz_activada", True))

    def _actualizar_voz_maestro(self, activa, color):
        self.config["voz_activada"] = activa
        self.o_voz.set_color(color)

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
            self._estado_general("Preparando escucha continua...")
            try:
                from services.voice.voice_input import reiniciar_microfono
                reiniciar_microfono()
            except Exception:
                pass
            self._iniciar_listener()
        if self.listener is not None:
            try:
                self.listener.set_activo(activa)
            except Exception:
                pass
        if not activa:
            self._estado_general("Escucha continua desactivada.")
            self._estado_wake = "inactivo"
        self._pintar_mic()

    def _iniciar_listener(self):
        if self.listener is not None:
            return
        try:
            from services.voice.wake_word import WakeWordListener
            self.listener = WakeWordListener(
                on_comando=lambda texto: self.puente.wake_comando.emit(texto),
                on_confirmar=lambda res: self.puente.wake_confirmar.emit(res),
                on_estado=self._on_estado_principal)
            self.listener.iniciar(
                callback_progreso=lambda _pct=None, msg="": self.puente.wake_estado.emit(
                    "cargando_modelo", str(msg or "Preparando escucha...")))
        except Exception as exc:
            self.listener = None
            self._estado_general(f"No se pudo iniciar la escucha continua: {exc}")
            self.puente.wake_estado.emit("error_modelo", str(exc))

    def _on_estado_principal(self, estado, detalle=""):
        if estado == "error_modelo":
            listener = self.listener
            self.listener = None
            if listener is not None:
                try:
                    listener.detener()
                except Exception:
                    pass
        self.puente.wake_estado.emit(estado, detalle)

    def _estado_general(self, texto):
        try:
            self.cajones["general"][1].mostrar_estado_mic(texto)
        except Exception:
            pass

    def _microfono_cambiado(self):
        if not self._escucha_activa:
            self._estado_general("Micrófono guardado. Pulsa Probar micrófono.")
            return
        try:
            from services.voice.voice_input import reiniciar_microfono
            reiniciar_microfono()
            self._estado_general("Micrófono actualizado. Escucha continua activa.")
        except Exception as exc:
            self._estado_general(f"No se pudo cambiar el micrófono: {exc}")

    def _notificar_tts(self, hablando):
        if hablando:
            self.avatar.hablar_iniciar()
        else:
            self.avatar.hablar_detener()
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
        textos = {
            "inactivo": "Escucha continua inactiva.",
            "escuchando": "Escuchando. Di tu palabra de activación.",
            "capturando": "Te escucho: dicta tu mensaje.",
            "interrumpido": "Escucha interrumpida. Te escucho.",
            "cargando_modelo": "Preparando escucha continua...",
            "despertado": "Activación detectada.",
            "error_modelo": "Escucha continua no disponible: " + str(detalle or ""),
        }
        self._estado_general(textos.get(estado, str(detalle or estado)))
        if estado in ("capturando", "interrumpido", "cargando_modelo", "error_modelo"):
            self.quick_entrada.setPlaceholderText(textos.get(estado, ""))

    def _probar_activacion(self):
        if getattr(self, "_test_activacion_activo", False):
            self._estado_general("Ya hay una prueba de activación en curso.")
            return
        try:
            self.cajones["general"][1]._guardar_identidad()
            self.config = cargar_configuracion()
            from services.voice.voice_input import reiniciar_microfono
            reiniciar_microfono()
        except Exception:
            pass
        self._test_activacion_activo = True
        if self.listener is not None:
            try:
                self.listener.set_activo(False)
            except Exception:
                pass
        resultado = {"texto": "", "detectado": False}
        from services.voice.wake_word import WakeWordListener
        wake = (self.config.get("palabra_activacion") or
                self.config.get("nombre_ia") or "Zerai")

        def estado_cb(estado, detalle=""):
            if estado in ("capturando", "despertado") or detalle == wake:
                resultado["detectado"] = True
            self.puente.wake_estado.emit(estado, detalle)

        def transcripcion_cb(texto, ratio=0.0, detectado=False):
            texto = str(texto or "").strip()
            if texto:
                resultado["ultimo_texto"] = texto
                resultado["ultimo_ratio"] = ratio
                resultado["ultimo_detectado"] = bool(detectado)

        temp = WakeWordListener(
            on_comando=lambda texto: resultado.update(texto=texto, detectado=True),
            on_estado=estado_cb,
            on_transcripcion=transcripcion_cb)
        temp.iniciar(forzar_activo=True)
        self._estado_general(f"Iniciando prueba. Prepara: “{wake}”.")

        def restaurar():
            if self._escucha_activa and self.listener is not None:
                try:
                    self.listener.set_activo(True)
                except Exception:
                    pass
            self._test_activacion_activo = False

        def w():
            import time
            msg = ""
            try:
                inicio = time.monotonic()
                while not temp.esta_listo() and time.monotonic() - inicio < 25:
                    time.sleep(0.1)
                if not temp.esta_listo():
                    msg = ("No se pudo iniciar la prueba. Revisa el micrófono "
                           "o el modelo de voz.")
                    return
                self.puente.activacion_resultado.emit(
                    f"Escuchando 10 s. Di “{wake}” y tu mensaje.")
                limite = time.monotonic() + 10.0
                while not resultado["detectado"] and time.monotonic() < limite:
                    time.sleep(0.1)
                time.sleep(0.35)
                if resultado["texto"]:
                    msg = f"Activación detectada. Comando: “{resultado['texto']}”."
                elif resultado["detectado"]:
                    msg = "Activación detectada, pero no se escuchó un comando."
                else:
                    ultimo = resultado.get("ultimo_texto")
                    if ultimo:
                        ratio = float(resultado.get("ultimo_ratio") or 0)
                        msg = (f"No detecté “{wake}”. Escuché: “{ultimo}” "
                               f"(coincidencia {ratio:.2f}). Prueba a decirlo "
                               "más claro o sube la sensibilidad.")
                    else:
                        msg = (f"No detecté “{wake}”. No llegó una frase clara; "
                               "acércate al micrófono o sube la sensibilidad.")
            finally:
                try:
                    temp.detener()
                except Exception:
                    pass
                restaurar()
                if msg:
                    self.puente.activacion_resultado.emit(msg)
        threading.Thread(target=w, daemon=True).start()

    def _mostrar_activacion(self, texto):
        self._estado_general(str(texto or ""))

    def _cambiar_vista(self, delta):
        self._paso_vista = (getattr(self, "_paso_vista", 0) + int(delta)) % 4
        p = self._paso_vista
        tabs_vis = p in (0, 1)
        avatar_vis = p in (0, 3)
        for tab in (self.tab_general, self.tab_programas, self.tab_chat, self.tab_mcp):
            tab.setVisible(tabs_vis)
        self.avatar.setVisible(avatar_vis)
        if not avatar_vis:
            self._cerrar_burbuja()
            self.adjuntos_ventana.hide()
        elif self.adjuntos_ventana.rutas:
            self._actualizar_adjuntos_ventana(
                self.cajones["chat"][1].adjuntos_actuales())

    def _trans(self, val):
        self.config["transparencia"] = val / 100.0
        guardar_configuracion(self.config)
        for w in ([self.maestro, self.quick, self.personalizar, self.burbuja,
                   self.adjuntos_ventana]
                  + [v for v, _ in self.cajones.values()]):
            w.transparencia = val / 100.0
            w.update()

    def aplicar_tema(self, nombre):
        if nombre == "Personalizado" and not paleta_qt.registrar_personalizado():
            self._abrir_paleta()
            return
        if nombre not in M.TEMAS:
            return
        self.nombre_tema = nombre
        self.config["tema_interfaz"] = nombre
        if self.combo_tema.currentText() != nombre:
            from PySide6.QtCore import QSignalBlocker
            with QSignalBlocker(self.combo_tema):
                self.combo_tema.setCurrentText(nombre)
        guardar_configuracion(self.config)
        M.set_tema(nombre)
        QApplication.instance().setStyleSheet(M.qss(nombre))
        t = M.tok(nombre)
        for w in ([self.maestro, self.quick, self.personalizar, self.burbuja,
                   self.adjuntos_ventana]
                  + [v for v, _ in self.cajones.values()]):
            w.transparencia = float(self.config.get("transparencia", .5))
            w.set_tema(nombre)
        self.maestro._vidrio = M.material(t)
        self.maestro.update()
        for tab in (self.tab_general, self.tab_programas, self.tab_mcp):
            tab._t = t
            tab.update()
        self.tab_chat._t = t
        self.tab_chat.update()
        for o in (self.o_mic, self.o_play, self.o_gear, self.o_left, self.o_star, self.o_right):
            o.set_color(t["orb"])
        for b in (btn for root in (self.quick, self.burbuja, self.personalizar, self.maestro,
                                   self.adjuntos_ventana, *(v for v, _ in self.cajones.values()))
                  for btn in root.findChildren(M.BotonGel) if not getattr(btn, "_peligro", False)):
            b._a, b._b = M._c(t["tab"]).lighter(160).name(), t["tab"]
            b.update()
        for _, cont in self.cajones.values():
            if hasattr(cont, "set_tema"):
                cont.set_tema(nombre)
        self.cajones["chat"][1].actualizar_voz(self.config.get("voz_activada", True))
        self._sync_api_labels()

    # ------------------------------------------------ control de turnos / proveedor
    def _rol_ui(self, selector=None):
        if selector is None:
            selector = (self.quick_modo if self.quick.isVisible()
                        else self.cajones["chat"][1].combo_modo)
        return "codigo" if selector.currentText() == "Código" else "chat"

    def _alternar_motor(self, rol):
        anterior = self.config.get("modo_motor") or ("API" if self.config.get("modo_api_" + rol) else "Local")
        self._set_motor({"Local": "API", "API": "Híbrido"}.get(anterior, "Local"))

    def _set_motor(self, modo):
        if modo not in ("Local", "API", "Híbrido"):
            return
        self.config.update(modo_motor=modo, modo_api_chat=modo == "API",
                           modo_api_codigo=modo != "Local")
        guardar_configuracion(self.config)
        self._sync_api_labels()
        self._actualizar_gating_rapido()

    def _set_api(self, rol, activo):
        self.config.pop("modo_motor", None)
        self.config["modo_api_" + rol] = bool(activo)
        guardar_configuracion(self.config)
        self._sync_api_labels()
        self._actualizar_gating_rapido()

    def _sync_api_labels(self):
        chatp = self.cajones["chat"][1]
        for selector, control in ((self.quick_modo, self.quick_api), (self.burbuja_modo, self.burbuja_api),
                                  (chatp.combo_modo, chatp.chk_api)):
            etiqueta = "API" if self.config.get("modo_api_" + self._rol_ui(selector)) else "Local"
            if control is chatp.chk_api:
                control.blockSignals(True)
                control.setCurrentText(self.config.get("modo_motor") or etiqueta)
                control.blockSignals(False)
            else:
                control.setText(self.config.get("modo_motor") or etiqueta)

    def _quick_toggle_api(self):
        rol = self._rol_ui(self.quick_modo)
        self._alternar_motor(rol)

    def _constructor_local_activo(self):
        return bool((self.config.get("agente") or {}).get("constructor_local", True))

    def _proyecto_chat(self, ruta):
        self.config["ruta_archivos"] = ruta
        guardar_configuracion(self.config)
        self.quick_ruta.setText(Path(ruta).name)
        try:
            self.cajones["chat"][1].set_proyecto(ruta)
        except Exception:
            pass

    def _sincronizar_programas(self):
        try:
            config = cargar_configuracion()
            self.config["programas"] = dict(config.get("programas") or {})
        except Exception:
            pass

    def _enviar_chat(self, texto, es_codigo, adjuntos=None, modo=None):
        from services.tools.cache_proyecto import nueva_sesion, sesion_activa_id

        self._sincronizar_programas()
        chat = self.cajones["chat"][1]
        sid = chat.combo_sesiones.currentData() or sesion_activa_id() or nueva_sesion()
        cfg = dict(self.config)
        modo = modo or ("constructor" if es_codigo else "chat")
        from services.chat_rapido import ruta
        auto = modo == "auto"
        anterior = getattr(self, "_ultimo_destino", None)
        previo = anterior[1] if anterior and anterior[0] == sid else ""
        if auto or (modo == "chat" and not cfg.get("roleplay_activo")):
            modo = ruta(texto, previo, auto)
            es_codigo = modo != "chat"
            if es_codigo:
                cfg["roleplay_activo"] = False
        if auto and cfg.get("modo_motor") == "Híbrido" and modo == "constructor":
            from services.chat_rapido import normalizar
            if re.search(r"\b(diseno|estilo|interfaz|paleta|css)\b", normalizar(texto)):
                cfg["_revision_api"] = True
        api = bool(self.config.get("modo_api_codigo" if modo != "chat" else "modo_api_chat"))
        if modo == "constructor" and not api and not self._constructor_local_activo():
            self._avisar_constructor_local()
            modo, es_codigo = "simple", True
        if modo == "constructor":
            from services.destino_proyecto import destino_pedido, carpeta_trabajo
            try:
                destino_usuario = destino_pedido(texto)
                if destino_usuario:
                    from services.tools.cache_proyecto import cargar_sesion_por_id
                    cfg["_archivos_anteriores"] = (cargar_sesion_por_id(sid) or {}).get("archivos", [])
                    previa = carpeta_trabajo(cfg.get("ruta_archivos"))
                    destino_usuario.mkdir(parents=True, exist_ok=True)
                    if destino_usuario.resolve() != previa:
                        self._proyecto_chat(str(destino_usuario))
                        cfg["ruta_archivos"] = str(destino_usuario)
                        cfg["_anterior_proyecto"] = str(previa)
                        cfg["_anterior_sid"] = sid
                        sid = nueva_sesion("", "tecnico")
                        chat._refrescar_sesiones()
                    cfg["_destino_explicito"] = True
            except (OSError, ValueError) as exc:
                self.puente.respuesta.emit(f"No pude seleccionar la carpeta solicitada. {exc}")
                return
        motor = cfg.get("modo_motor") or ("API" if api else "Local")
        if motor == "Híbrido":
            motor = "API" if (modo == "simple" or cfg.get("_revision_api")) else "Local"
            if modo == "chat" and re.search(r"\b(investiga|compara|contrasta|analiza)\b", texto, re.I):
                motor = "API"
        destino = (sid, modo, motor)
        if (auto or es_codigo or anterior) and destino != anterior:
            etiqueta = "Código" if es_codigo else "Chat"
            evento = f"Se cambió a modo {etiqueta} · {motor}"
            chat.separador_modo(evento)
            cfg["_cambio_modo"] = evento
        cfg["_motor_turno"] = motor
        self._ultimo_destino = destino
        self._ultimo_texto_usuario = texto
        self._buf = ""
        self._run_id = getattr(self, "_run_id", 0) + 1
        rid = self._run_id
        if es_codigo:
            try:
                self.avatar.gesto("pensando")
            except Exception:
                pass
        try:
            self.cajones["chat"][1].preparar_turno()
        except Exception:
            pass
        self._actividad_avatar_manual = False
        self._actividad_avatar_solicitada = False
        try:
            self.actividad_avatar.panel.reiniciar()
            self.actividad_avatar.panel.estado("Generando")
        except Exception:
            pass
        self._sincronizar_actividad_avatar()
        threading.Thread(target=self._worker_chat,
                         args=(texto, es_codigo, adjuntos or [], modo, rid, sid, cfg),
                         daemon=True).start()

    def _avisar_constructor_local(self):
        try:
            self.cajones["chat"][1].set_traza({
                "tipo": "aviso",
                "texto": "Constructor local desactivado; se usó Código simple. "
                         "Actívalo en Ajustes o cambia a API."})
        except Exception:
            pass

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

    def _worker_chat(self, texto, es_codigo, adjuntos, modo, rid, sid, cfg):
        from services import ai_agent
        from services.documentos_adjuntos import acepta, edicion_portada
        from services.confirmaciones import confirmaciones
        from services.pdf_sesion import observar
        from services.run_context import RunContext, usar
        adjunto = ""
        documentos = acepta(texto, adjuntos) or (edicion_portada(texto) and
                      any(Path(r).suffix.casefold() == ".pdf" for r in adjuntos))
        imagen_directa = (modo == "chat" and len(adjuntos or []) == 1 and not documentos
                          and Path(adjuntos[0]).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        if adjuntos and not imagen_directa and (cfg.get("roleplay_activo") or not documentos):
            adjunto = self._preparar_adjuntos(adjuntos, "codigo" if es_codigo else "chat")
        cfg["_interaccion"] = modo
        cfg["_imagen_directa"] = imagen_directa
        cfg["_objetivo_actual"] = texto
        cfg["_adjuntos_descripcion"] = adjunto
        cfg["_adjuntos_imagenes"] = [
            str(r) for r in (adjuntos or [])
            if str(r).lower().endswith((".png", ".jpg", ".jpeg", ".gif",
                                        ".webp", ".bmp"))
        ]
        from services.destino_proyecto import carpeta_trabajo
        ruta_workspace = str(carpeta_trabajo(cfg.get("ruta_archivos")))
        cfg["ruta_archivos"] = ruta_workspace
        run = RunContext.crear(
            sid, ruta_workspace, cfg,
            pregunta_cb=lambda pregunta, opciones=None: self._preguntar(
                pregunta, opciones))
        self._run_actual = run
        canal = "tecnico" if es_codigo else "chat"
        from services.tools import cache_proyecto

        def vivo(fn):
            def wrapper(*a):
                if rid == self._run_id:
                    fn(*a)
            return wrapper

        try:
            with (usar(run), confirmaciones(lambda n, d: self._permiso(n, d)),
                  observar(self.puente.resultado_pdf.emit)):
                cache_proyecto.agregar_mensaje_sesion(
                    sid, "usuario", texto or "[Adjuntos enviados]", "usuario", canal)
                if cfg.get("_cambio_modo"):
                    cache_proyecto.agregar_mensaje_sesion(
                        sid, "sistema", cfg["_cambio_modo"], "cambio_modo", canal,
                        meta={"modo": modo, "motor": cfg["_motor_turno"]})
                def registrar_traza(ev):
                    if ev.get("tipo") == "cambio_modo":
                        motor_actual = ev["motor"]
                        if motor_actual == cfg.get("_motor_turno"):
                            return
                        cfg["_motor_turno"] = motor_actual
                        etiqueta = "Código" if es_codigo else "Chat"
                        ev = dict(ev, destino=(sid, modo, motor_actual),
                                  texto=f"Se cambió a modo {etiqueta} · {motor_actual}")
                        cache_proyecto.agregar_mensaje_sesion(
                            sid, "sistema", ev["texto"], "cambio_modo", canal,
                            meta={"modo": modo, "motor": motor_actual})
                    self.puente.traza.emit(ev)

                resp = ai_agent.invocar_ia(
                    texto, texto_adjunto=adjunto, modo_codigo=es_codigo,
                    on_token=vivo(lambda t: self.puente.token.emit(t)),
                    on_reasoning_cb=vivo(lambda t: self.puente.razonamiento.emit(t)),
                    traza_cb=vivo(registrar_traza),
                    permiso_cb=lambda n, d: self._permiso(n, d),
                    adjuntos=adjuntos)
                cache_proyecto.agregar_mensaje_sesion(sid, "ia", resp or "", "ia", canal,
                    meta={"modo": modo, "motor": cfg.get("_motor_turno")})
            if rid == self._run_id:
                self.puente.respuesta.emit(resp or "")
        except Exception as exc:
            from services.api_client import PresupuestoAgotado
            pausa = isinstance(exc, PresupuestoAgotado)
            mensaje = ("Tarea en pausa por el presupuesto de este turno. La solicitud queda en la sesión. "
                       "Puedes continuar en otro turno." if pausa else f"Error: {exc}")
            try:
                with usar(run):
                    cache_proyecto.agregar_mensaje_sesion(
                        sid, "ia", mensaje, "ia", canal)
                    if pausa:
                        from services.session_checkpoint import actualizar
                        actualizar(estado="pendiente", solicitud=texto)
            except Exception:
                pass
            if rid == self._run_id:
                self.puente.respuesta.emit(mensaje)

    def _on_resultado_pdf(self, sid, texto):
        from services.tools.cache_proyecto import sesion_activa_id
        chat = self.cajones["chat"][1]
        if sid == (chat.combo_sesiones.currentData() or sesion_activa_id()):
            chat.append_ia(texto)

    def _detener(self):
        run = getattr(self, "_run_actual", None)
        if run is not None:
            try:
                run.cancel()
            except Exception:
                pass
        try:
            self.actividad_avatar.panel.fin("Detenido")
        except Exception:
            pass

    def _on_traza(self, ev):
        if ev.get("tipo") == "cambio_modo" and "destino" in ev:
            self._ultimo_destino = ev["destino"]
            self.cajones["chat"][1].separador_modo(ev["texto"])
            return
        if ev.get("tipo") == "gesto":
            self.avatar.gesto(ev.get("nombre"))
            return
        if ev.get("tipo") in ("iteracion", "pensamiento"):
            self.avatar.gesto("pensando")
        if ev.get("tipo") == "tool_inicio":
            herramienta = ev.get("nombre")
            gesto = {
                "buscar": "buscar", "buscar_archivo": "buscar", "buscar_archivos": "buscar",
                "buscar_web": "buscar", "leer_web": "buscar", "investigar": "buscar",
                "investigar_documento": "buscar", "vision_documental": "mirar",
                "compilar_documento": "codigo",
                "organizar_archivos": "ordenar", "volumen": "volumen",
                "crear": "codigo", "editar": "codigo", "agregar": "codigo",
            }.get(herramienta)
            if gesto:
                self.avatar.gesto(gesto)
        elif ev.get("tipo") == "tool_fin":
            self.avatar.gesto("pensando")
        elif ev.get("tipo") == "verificacion":
            self.avatar.gesto("exito" if ev.get("ok") else "error")
        try:
            self._quick_traza.append(ev)
        except Exception:
            pass
        try:
            self.cajones["chat"][1].set_traza(ev)
        except Exception:
            pass
        if (ev.get("tipo") == "plan" and ev.get("items")
                and not self._actividad_avatar_manual
                and not self._roleplay_activo()):
            self._actividad_avatar_solicitada = True
        try:
            self.actividad_avatar.panel.evento(ev)
        except Exception:
            pass
        self._sincronizar_actividad_avatar()

    def _on_razonamiento(self, t):
        try:
            self.cajones["chat"][1].set_traza({"tipo": "pensamiento", "texto": t})
        except Exception:
            pass
        try:
            self.actividad_avatar.panel.pensamiento_delta(t)
        except Exception:
            pass

    def _es_admin(self):
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def _reiniciar_admin(self):
        if self._es_admin():
            QMessageBox.information(self._padre_permiso(), "ZeraiME",
                                    "ZeraiME ya se está ejecutando como administrador.")
            return
        if QMessageBox.question(
                self._padre_permiso(), "Reiniciar como administrador",
                "¿Quieres reabrir ZeraiME con privilegios de administrador?\n"
                "Windows mostrará el aviso de UAC.") != QMessageBox.Yes:
            return
        try:
            raiz = str(Path(__file__).resolve().parents[1])
            script = str(Path(raiz) / "launcher.pyw")
            resultado = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, f'"{script}" {ARG_REINICIO}', raiz, 1)
            if int(resultado) > 32:
                QApplication.quit()
                return
        except Exception as exc:
            print(f"[ADMIN] No se pudo reiniciar elevado: {exc}")
        QMessageBox.warning(self._padre_permiso(), "ZeraiME",
                            "No se pudo reiniciar como administrador.")

    def _reiniciar_sin_admin(self):
        if not self._es_admin():
            QMessageBox.information(self._padre_permiso(), "ZeraiME",
                                    "ZeraiME ya se está ejecutando sin administrador.")
            return
        if QMessageBox.question(
                self._padre_permiso(), "Reiniciar sin administrador",
                "¿Quieres reabrir ZeraiME sin privilegios de administrador?\n"
                "Esto permite arrastrar imágenes desde el Explorador.") != QMessageBox.Yes:
            return
        try:
            raiz = str(Path(__file__).resolve().parents[1])
            script = str(Path(raiz) / "launcher.pyw")
            entorno = os.environ.copy()
            entorno["ZERAI_REINICIAR_SIN_ADMIN"] = "1"
            subprocess.Popen(
                ["runas", "/trustlevel:0x20000",
                 f'"{sys.executable}" "{script}" {ARG_REINICIO}'],
                close_fds=True, env=entorno,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            QApplication.quit()
        except Exception as exc:
            print(f"[ADMIN] No se pudo reiniciar sin admin: {exc}")
            QMessageBox.warning(self._padre_permiso(), "ZeraiME",
                                "No se pudo reiniciar sin administrador.")

    def _permiso(self, nombre, detalles):
        detalles = dict(detalles or {})
        if nombre in ("eliminar", "organizar_archivos"):
            detalles.setdefault("admin", self._es_admin())
        if nombre == "eliminar" and detalles.get("recursivo"):
            detalles.setdefault("critico", True)
        if (getattr(self, "_autorizar_todo", False)
                and not detalles.get("critico")):
            return True
        ev = threading.Event()
        res = {}
        self.puente.permiso_pedido.emit(nombre, (ev, res, detalles))
        ev.wait(60)
        return res.get("ok", False)

    def _padre_permiso(self):
        for ventana in (getattr(self, "quick", None),
                        self.cajones.get("chat", (None,))[0],
                        getattr(self, "maestro", None)):
            if ventana is not None and ventana.isVisible():
                return ventana
        return None

    def _ask_permiso(self, nombre, payload):
        ev, res, detalles = payload
        detalles = dict(detalles or {})
        critico = bool(detalles.get("critico"))
        lineas = []
        if detalles.get("comando"):
            lineas.append("Comando exacto:\n" + str(detalles["comando"]))
        if detalles.get("cwd"):
            lineas.append("Carpeta: " + str(detalles["cwd"]))
        if detalles.get("nombre"):
            lineas.append("Ruta: " + str(detalles["nombre"]))
        if detalles.get("recursivo"):
            lineas.append("Incluye borrar la carpeta completa.")
        if detalles.get("admin") is not None:
            lineas.append("Proceso: " + ("administrador" if detalles["admin"]
                                         else "sin administrador"))
        if detalles.get("motivo") and detalles.get("motivo") != "comando no reconocido: requiere confirmación":
            lineas.append("Motivo: " + str(detalles["motivo"]))
        resto = ", ".join(f"{k}={v}" for k, v in detalles.items()
                          if k not in {"comando", "cwd", "nombre", "recursivo",
                                       "admin", "motivo", "critico", "nivel"})
        if resto:
            lineas.append(resto[:500])
        if critico:
            lineas.insert(0, "OPERACIÓN CRÍTICA: revisa exactamente lo que se ejecutará.")
        texto = (f"¿Permitir la acción «{nombre}»?\n\n"
                 + "\n".join(lineas) if lineas else
                 f"¿Permitir la acción «{nombre}»?")
        box = None
        try:
            box = QMessageBox()
            box.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
            box.setWindowModality(Qt.ApplicationModal)
            box.setWindowTitle("Permiso ZeraiME")
            box.setText(texto)
            b_si = box.addButton("Autorizar esta operación",
                                 QMessageBox.AcceptRole)
            b_todo = None
            if not critico:
                b_todo = box.addButton("Autorizar todo (sesión)",
                                       QMessageBox.AcceptRole)
            b_no = box.addButton("Denegar", QMessageBox.RejectRole)
            box.setDefaultButton(b_no if critico else b_si)
            box.show()
            box.raise_()
            box.activateWindow()
            box.exec()
            clicked = box.clickedButton()
            if b_todo is not None and clicked == b_todo:
                self._autorizar_todo = True
                res["ok"] = True
            elif clicked == b_si:
                res["ok"] = True
            else:
                res["ok"] = False
        except Exception as exc:
            print(f"[PERMISO] No se pudo mostrar la autorización: {exc}")
            res["ok"] = False
        finally:
            res.setdefault("ok", False)
            ev.set()
            if box is not None:
                box.deleteLater()

    def _preguntar(self, pregunta, opciones=None):
        ev = threading.Event()
        res = {}
        self.puente.pregunta_pedida.emit(str(pregunta or ""),
                                         (ev, res, opciones))
        ev.wait(180)
        return str(res.get("respuesta") or "")

    def _ask_pregunta(self, pregunta, payload):
        ev, res, opciones = payload
        dialogo = None
        try:
            dialogo = QInputDialog(self._padre_permiso())
            dialogo.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            dialogo.setWindowModality(Qt.ApplicationModal)
            dialogo.setWindowTitle("Zerai necesita una aclaración")
            dialogo.setLabelText(str(pregunta or ""))
            if opciones:
                dialogo.setComboBoxItems([str(x) for x in opciones])
                dialogo.setComboBoxEditable(True)
            else:
                dialogo.setInputMode(QInputDialog.TextInput)
                dialogo.setTextValue("")
            dialogo.show()
            dialogo.raise_()
            dialogo.activateWindow()
            if dialogo.exec():
                res["respuesta"] = dialogo.textValue()
        except Exception as exc:
            print(f"[PREGUNTA] No se pudo mostrar la pregunta: {exc}")
        finally:
            res.setdefault("respuesta", "")
            ev.set()
            if dialogo is not None:
                dialogo.deleteLater()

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
            self.quick_estado.show()
            if self.quick.isVisible():
                self.quick_respuesta.setPlainText(t[-1800:])
                self.quick_resultado.show()
        except Exception:
            pass

    def _hablar_respuesta(self, texto):
        import re
        cfg = cargar_configuracion()
        if not cfg.get("voz_activada", True):
            return
        try:
            from services.ai_agent import quitar_gestos
            texto = quitar_gestos(texto)
        except Exception:
            pass
        visible = re.sub(r"```.*?```", "", texto or "", flags=re.S)
        from services.voice.voice_output import _limpiar_para_voz
        visible = _limpiar_para_voz(visible)
        if not visible:
            return
        try:
            from services.voice.voice_output import hablar
            hablar(visible, cfg.get("voz_tts"), float(cfg.get("voz_velocidad", 1.0)),
                   float(cfg.get("voz_tono", 0)), float(cfg.get("voz_dinamismo", 1.0)))
        except Exception:
            pass

    def _on_respuesta(self, texto):
        animacion = None
        try:
            from services.ai_agent import extraer_gestos
            from services.chat_rapido import gesto
            texto, gestos = extraer_gestos(texto)
            from services.expresiones import detectar
            disponibles = (getattr(self.avatar, "_datos", None) or {}).get("acciones", {})
            animacion = gestos[0] if gestos else (
                detectar(texto, disponibles) or gesto(texto, getattr(self, "_ultimo_texto_usuario", "")))
        except Exception:
            pass
        self.cajones["chat"][1].stream_fin(texto)
        try:
            self.actividad_avatar.panel.fin("Listo")
        except Exception:
            pass
        self._sincronizar_actividad_avatar()
        self._sincronizar_programas()
        try:
            self.cajones["programas"][1]._refrescar()
        except Exception:
            pass
        self._quick_respuesta_txt = texto or ""
        try:
            from view_qt.tabs_qt import PanelChat
            self.quick_respuesta.setHtml(PanelChat._md(texto or ""))
            self.quick_resultado.show()
            self.quick_estado.hide()
        except Exception:
            pass
        try:
            self.avatar.decir(texto[:700])
        except Exception:
            pass
        self._hablar_respuesta(texto)
        try:
            if animacion:
                self.avatar.gesto(animacion)
                if animacion == "pensando":
                    turno = getattr(self, "_run_id", None)
                    def terminar_gesto():
                        if (turno == getattr(self, "_run_id", None)
                                and getattr(self.avatar, "_gesto", "") == "pensando"):
                            self.avatar.gesto("reposo")
                    QTimer.singleShot(1500, terminar_gesto)
            elif not cargar_configuracion().get("voz_activada", True):
                self.avatar.gesto("reposo")
        except Exception:
            pass
