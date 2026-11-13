"""Paneles General / Programas / Chat en PySide6 (contenido de los cajones)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QComboBox, QSlider, QTextEdit, QTextBrowser,
                               QScrollArea, QFileDialog, QPushButton)

from model.config_manager import cargar_configuracion, guardar_configuracion
from view_qt.aero_qt import BotonGloss, titulo_glow, TarjetaCristal


def _titulo(texto):
    return titulo_glow(texto)


class PanelGeneral(QWidget):
    avatar_cambiado = Signal()

    def __init__(self, tema, parent=None):
        super().__init__(parent)
        self.tema = tema
        lay = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setSpacing(6)
        cfg = cargar_configuracion()

        v.addWidget(_titulo("Perfil activo"))
        card = TarjetaCristal()
        cl = QVBoxLayout(card)
        self.combo_perfil = QComboBox()
        self._recargar_perfiles()
        cl.addWidget(self.combo_perfil)
        hb = QHBoxLayout()
        b_nuevo = BotonGloss("Nuevo", tema["acento"])
        b_dup = BotonGloss("Duplicar", tema["acento"])
        b_eli = BotonGloss("Eliminar", "#B94A48", peligro=True)
        b_nuevo.clicked.connect(self._nuevo)
        b_dup.clicked.connect(self._duplicar)
        b_eli.clicked.connect(self._eliminar)
        for b in (b_nuevo, b_dup, b_eli):
            hb.addWidget(b)
        cl.addLayout(hb)
        v.addWidget(card)

        v.addWidget(_titulo("Avatar"))
        self.combo_avatar = QComboBox()
        self._recargar_avatares()
        self.combo_avatar.currentTextChanged.connect(self._avatar)
        v.addWidget(self.combo_avatar)
        v.addWidget(QLabel("Tamaño del avatar"))
        self.slider_avatar = QSlider(Qt.Horizontal)
        self.slider_avatar.setRange(50, 200)
        self.slider_avatar.setValue(int(cfg.get("avatar_escala", 100)))
        self.slider_avatar.valueChanged.connect(self._escala_avatar)
        v.addWidget(self.slider_avatar)

        v.addWidget(_titulo("Nombre de la IA"))
        self.ed_ia = QLineEdit(cfg.get("nombre_ia", "Zerai"))
        self.ed_ia.editingFinished.connect(self._guardar_identidad)
        v.addWidget(self.ed_ia)
        v.addWidget(_titulo("Tu nombre"))
        self.ed_user = QLineEdit(cfg.get("nombre_usuario", ""))
        self.ed_user.editingFinished.connect(self._guardar_identidad)
        v.addWidget(self.ed_user)

        hb2 = QHBoxLayout()
        self.combo_sexo_ia = QComboBox()
        self.combo_sexo_ia.addItems(["Femenino", "Masculino"])
        self.combo_sexo_ia.setCurrentText(cfg.get("sexo_ia", "Femenino"))
        self.combo_sexo_user = QComboBox()
        self.combo_sexo_user.addItems(["Masculino", "Femenino"])
        self.combo_sexo_user.setCurrentText(cfg.get("sexo_usuario", "Masculino"))
        hb2.addWidget(self.combo_sexo_ia)
        hb2.addWidget(self.combo_sexo_user)
        v.addLayout(hb2)

        v.addWidget(_titulo("Personalidad"))
        self.ed_personalidad = QTextEdit(cfg.get("personalidad", ""))
        self.ed_personalidad.setFixedHeight(90)
        v.addWidget(self.ed_personalidad)
        b_guardar = BotonGloss("Guardar y aplicar", tema["acento"])
        b_guardar.clicked.connect(self._guardar_identidad)
        v.addWidget(b_guardar)
        v.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll)

    def _recargar_perfiles(self):
        from model.config_manager import listar_perfiles
        self.combo_perfil.clear()
        try:
            self.combo_perfil.addItems(listar_perfiles())
        except Exception:
            self.combo_perfil.addItem("default")
        self.combo_perfil.setCurrentText(cargar_configuracion().get("_perfil", "default"))

    def _recargar_avatares(self):
        from pathlib import Path
        raiz = Path(__file__).resolve().parents[1] / "resources" / "avatars"
        self.combo_avatar.clear()
        if raiz.is_dir():
            self.combo_avatar.addItems([p.name for p in raiz.iterdir() if p.is_dir()])
        self.combo_avatar.setCurrentText(cargar_configuracion().get("avatar_activo", "Zerai_Mini"))

    def _nuevo(self):
        from model.config_manager import crear_perfil
        crear_perfil("perfil_%d" % (self.combo_perfil.count() + 1))
        self._recargar_perfiles()

    def _duplicar(self):
        from model.config_manager import crear_perfil
        crear_perfil(self.combo_perfil.currentText() + "_copia", cargar_configuracion())
        self._recargar_perfiles()

    def _eliminar(self):
        from model.config_manager import eliminar_perfil
        try:
            eliminar_perfil(self.combo_perfil.currentText())
        except Exception:
            pass
        self._recargar_perfiles()

    def _avatar(self, nombre):
        cfg = cargar_configuracion()
        cfg["avatar_activo"] = nombre
        guardar_configuracion(cfg)
        self.avatar_cambiado.emit()

    def _escala_avatar(self, val):
        cfg = cargar_configuracion()
        cfg["avatar_escala"] = val
        guardar_configuracion(cfg)
        self.avatar_cambiado.emit()

    def _guardar_identidad(self):
        cfg = cargar_configuracion()
        cfg["nombre_ia"] = self.ed_ia.text()
        cfg["nombre_usuario"] = self.ed_user.text()
        cfg["sexo_ia"] = self.combo_sexo_ia.currentText()
        cfg["sexo_usuario"] = self.combo_sexo_user.currentText()
        cfg["personalidad"] = self.ed_personalidad.toPlainText()
        guardar_configuracion(cfg)


class PanelProgramas(QWidget):
    def __init__(self, tema, parent=None):
        super().__init__(parent)
        self.tema = tema
        lay = QVBoxLayout(self)
        lay.addWidget(_titulo("Agregar nuevo programa"))
        self.ed_alias = QLineEdit()
        self.ed_alias.setPlaceholderText("Nombre corto (ej. godot, edge, discord)")
        lay.addWidget(self.ed_alias)
        hb = QHBoxLayout()
        self.ed_ruta = QLineEdit()
        self.ed_ruta.setPlaceholderText("Ruta del ejecutable (.exe)")
        b_exam = BotonGloss("Examinar...", tema["acento"])
        b_exam.clicked.connect(self._examinar)
        hb.addWidget(self.ed_ruta, 1)
        hb.addWidget(b_exam)
        lay.addLayout(hb)
        b_add = BotonGloss("Agregar Programa", tema["acento"])
        b_add.clicked.connect(self._agregar)
        lay.addWidget(b_add)
        lay.addWidget(_titulo("Programas configurados"))
        self.lista = QVBoxLayout()
        lay.addLayout(self.lista)
        lay.addStretch(1)
        self._refrescar()

    def _examinar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Ejecutable", "", "Ejecutables (*.exe *.lnk)")
        if ruta:
            self.ed_ruta.setText(ruta)

    def _agregar(self):
        alias = self.ed_alias.text().strip().lower()
        ruta = self.ed_ruta.text().strip()
        if not alias or not ruta:
            return
        cfg = cargar_configuracion()
        cfg.setdefault("programas", {})[alias] = ruta
        guardar_configuracion(cfg)
        self.ed_alias.clear()
        self.ed_ruta.clear()
        self._refrescar()

    def _refrescar(self):
        while self.lista.count():
            item = self.lista.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        cfg = cargar_configuracion()
        for alias, ruta in (cfg.get("programas") or {}).items():
            fila = QWidget()
            h = QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(QLabel(alias), 1)
            b = BotonGloss("Eliminar", "#B94A48", alto=24)
            b.clicked.connect(lambda _=False, a=alias: self._eliminar(a))
            h.addWidget(b)
            self.lista.addWidget(fila)

    def _eliminar(self, alias):
        cfg = cargar_configuracion()
        (cfg.get("programas") or {}).pop(alias, None)
        guardar_configuracion(cfg)
        self._refrescar()


class PanelChat(QWidget):
    enviar = Signal(str, bool)   # texto, es_codigo

    def __init__(self, tema, parent=None):
        super().__init__(parent)
        self.tema = tema
        lay = QVBoxLayout(self)
        hb = QHBoxLayout()
        self.combo_modo = QComboBox()
        self.combo_modo.addItems(["Chat", "Código"])
        self.chk_api = QComboBox()
        self.chk_api.addItems(["Local", "API"])
        hb.addWidget(self.combo_modo)
        hb.addWidget(self.chk_api)
        hb.addStretch(1)
        lay.addLayout(hb)
        self.historial = QTextBrowser()
        self.historial.setOpenExternalLinks(False)
        lay.addWidget(self.historial, 1)
        hb2 = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Escríbele a Zerai...")
        self.entrada.returnPressed.connect(self._enviar)
        b_send = BotonGloss("Enviar", tema["acento"])
        b_send.clicked.connect(self._enviar)
        hb2.addWidget(self.entrada, 1)
        hb2.addWidget(b_send)
        lay.addLayout(hb2)

    def _enviar(self):
        texto = self.entrada.text().strip()
        if not texto:
            return
        self.entrada.clear()
        self.append_user(texto)
        self.enviar.emit(texto, self.combo_modo.currentText() == "Código")

    def append_user(self, texto):
        self.historial.append(f"<b>Tú:</b> {texto}")

    def append_ia(self, texto):
        self.historial.append(f"<b>Zerai:</b> {texto}")

    def stream(self, fragmento):
        pass