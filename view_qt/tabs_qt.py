"""Paneles General / Programas / Chat sobre el motor Frutiger Aero."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QComboBox, QSlider, QTextEdit, QTextBrowser,
                               QScrollArea, QFileDialog)

from model.config_manager import cargar_configuracion, guardar_configuracion
from view_qt import motor_aero as M


def _titulo(texto):
    return M.titulo_glow(texto)


class _PanelBase(QWidget):
    def __init__(self, nombre, parent=None):
        super().__init__(parent)
        self._nombre = nombre

    def set_tema(self, nombre):
        self._nombre = nombre
        t = M.tok(nombre)
        for b in self.findChildren(M.BotonGel):
            if not b.objectName().startswith("eli"):
                b._a, b._b = M._c(t["tab"]).lighter(160).name(), t["tab"]
            b.update()
        self.update()


class PanelGeneral(_PanelBase):
    avatar_cambiado = Signal()

    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        lay = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setSpacing(6)
        cfg = cargar_configuracion()

        v.addWidget(_titulo("Perfil activo"))
        card = M.TarjetaCristal()
        cl = QVBoxLayout(card)
        self.combo_perfil = QComboBox()
        self._recargar_perfiles()
        cl.addWidget(self.combo_perfil)
        hb = QHBoxLayout()
        b_nuevo = M.BotonGel("Nuevo", t["tab"])
        b_dup = M.BotonGel("Duplicar", t["tab"])
        b_eli = M.BotonGel("Eliminar", "#B94A48", peligro=True)
        b_eli.setObjectName("eli_perfil")
        b_nuevo.clicked.connect(self._nuevo)
        b_dup.clicked.connect(self._duplicar)
        b_eli.clicked.connect(self._eliminar)
        for b in (b_nuevo, b_dup, b_eli):
            hb.addWidget(b)
        cl.addLayout(hb)
        v.addWidget(card)

        v.addWidget(_titulo("Avatar"))
        card_av = M.TarjetaCristal()
        cav = QVBoxLayout(card_av)
        self.combo_avatar = QComboBox()
        self._recargar_avatares()
        self.combo_avatar.currentTextChanged.connect(self._avatar)
        cav.addWidget(self.combo_avatar)
        cav.addWidget(QLabel("Tamaño del avatar"))
        self.slider_avatar = QSlider(Qt.Horizontal)
        self.slider_avatar.setRange(50, 200)
        self.slider_avatar.setValue(int(cfg.get("avatar_escala", 100)))
        self.slider_avatar.valueChanged.connect(self._escala_avatar)
        cav.addWidget(self.slider_avatar)
        v.addWidget(card_av)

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
        card_p = M.TarjetaCristal()
        cp = QVBoxLayout(card_p)
        self.ed_personalidad = QTextEdit(cfg.get("personalidad", ""))
        self.ed_personalidad.setFixedHeight(90)
        cp.addWidget(self.ed_personalidad)
        v.addWidget(card_p)
        b_guardar = M.BotonGel("Guardar y aplicar", t["tab"])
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


class PanelProgramas(_PanelBase):
    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        lay = QVBoxLayout(self)
        lay.addWidget(_titulo("Agregar nuevo programa"))
        self.ed_alias = QLineEdit()
        self.ed_alias.setPlaceholderText("Nombre corto (ej. godot, edge, discord)")
        lay.addWidget(self.ed_alias)
        hb = QHBoxLayout()
        self.ed_ruta = QLineEdit()
        self.ed_ruta.setPlaceholderText("Ruta del ejecutable (.exe)")
        b_exam = M.BotonGel("Examinar...", t["tab"])
        b_exam.clicked.connect(self._examinar)
        hb.addWidget(self.ed_ruta, 1)
        hb.addWidget(b_exam)
        lay.addLayout(hb)
        b_add = M.BotonGel("Agregar Programa", t["tab"])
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
            b = M.BotonGel("Eliminar", "#B94A48", alto=24, peligro=True)
            b.setObjectName("eli_prog")
            b.clicked.connect(lambda _=False, a=alias: self._eliminar(a))
            h.addWidget(b)
            self.lista.addWidget(fila)

    def _eliminar(self, alias):
        cfg = cargar_configuracion()
        (cfg.get("programas") or {}).pop(alias, None)
        guardar_configuracion(cfg)
        self._refrescar()


class PanelChat(_PanelBase):
    enviar = Signal(str, bool, str)   # texto, es_codigo, adjunto
    detener = Signal()
    separar = Signal()
    config_api = Signal()

    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        self._adjunto = ""
        lay = QVBoxLayout(self)
        hb = QHBoxLayout()
        hb.setSpacing(4)
        self.combo_modo = QComboBox()
        self.combo_modo.addItems(["Chat", "Código"])
        self.chk_api = QComboBox()
        self.chk_api.addItems(["Local", "API"])
        hb.addWidget(self.combo_modo)
        hb.addWidget(self.chk_api)
        hb.addStretch(1)
        self.btn_voz = M.Orbe("speaker", t["orb"], 26)
        self.btn_voz.clicked.connect(self._toggle_voz)
        self.btn_detener = M.Orbe("stop", "#c0392b", 26)
        self.btn_detener.clicked.connect(self.detener.emit)
        self.btn_agente = M.Orbe("panel", t["orb"], 26)
        self.btn_agente.clicked.connect(self._toggle_agente)
        self.btn_adjuntar = M.Orbe("clip", t["orb"], 26)
        self.btn_adjuntar.clicked.connect(self._adjuntar)
        self.btn_separar = M.Orbe("expand", t["orb"], 26)
        self.btn_separar.clicked.connect(self.separar.emit)
        self.btn_config = M.Orbe("gear", t["orb"], 26)
        self.btn_config.clicked.connect(self.config_api.emit)
        for w, tip in ((self.btn_voz, "Voz de Zerai: activar/silenciar"),
                       (self.btn_detener, "Detener generación"),
                       (self.btn_agente, "Mostrar/ocultar panel de pensamiento y actividad"),
                       (self.btn_adjuntar, "Adjuntar archivos o imágenes"),
                       (self.btn_separar, "Separar ventana de chat / volver a pestaña"),
                       (self.btn_config, "Configuración API (proveedores y recursos)")):
            w.setToolTip(tip)
            w.setAccessibleName(tip)
        self.combo_sesiones = QComboBox()
        self.combo_sesiones.currentTextChanged.connect(self._cargar_sesion)
        for w in (self.btn_voz, self.btn_detener, self.btn_agente,
                  self.btn_adjuntar, self.btn_separar, self.btn_config,
                  self.combo_sesiones):
            hb.addWidget(w)
        lay.addLayout(hb)
        self._refrescar_sesiones()

        split = QHBoxLayout()
        self.historial = QTextBrowser()
        self.historial.setOpenExternalLinks(False)
        split.addWidget(self.historial, 3)
        self.panel_agente = QTextBrowser()
        self.panel_agente.setFixedWidth(220)
        self.panel_agente.hide()
        split.addWidget(self.panel_agente, 1)
        lay.addLayout(split, 1)
        self.lbl_stream = QLabel("")
        self.lbl_stream.setWordWrap(True)
        self.lbl_stream.setStyleSheet(
            f"color:{M.tok(nombre)['texto']};font-size:11px;background:transparent;")
        lay.addWidget(self.lbl_stream)

        hb2 = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Escríbele a Zerai...")
        self.entrada.returnPressed.connect(self._enviar)
        b_send = M.BotonGel("Enviar", t["tab"])
        b_send.setFixedWidth(80)
        b_send.clicked.connect(self._enviar)
        hb2.addWidget(self.entrada, 1)
        hb2.addWidget(b_send)
        lay.addLayout(hb2)

    def _toggle_voz(self):
        cfg = cargar_configuracion()
        cfg["voz_activada"] = not cfg.get("voz_activada", True)
        guardar_configuracion(cfg)
        if not cfg["voz_activada"]:
            try:
                from services.voice.voice_output import detener_habla
                detener_habla()
            except Exception:
                pass
        self.btn_voz.set_color(M.tok(self._nombre)["orb"] if cfg["voz_activada"] else "#7a7a7a")

    def _toggle_agente(self):
        self.panel_agente.setVisible(not self.panel_agente.isVisible())

    def _adjuntar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Adjuntar archivo")
        if ruta:
            self._adjunto = ruta
            self.btn_adjuntar.setText("✓ adjunto")

    def _refrescar_sesiones(self):
        from services.tools import cache_proyecto
        self.combo_sesiones.clear()
        try:
            sesiones = cache_proyecto.listar_sesiones()
        except Exception:
            sesiones = []
        for s in sesiones:
            sid = s.get("id") if isinstance(s, dict) else s
            self.combo_sesiones.addItem(str(sid))

    def _cargar_sesion(self, sid):
        if not sid or not hasattr(self, "historial"):
            return
        from services.tools import cache_proyecto
        try:
            msgs = cache_proyecto.cargar_mensajes_sesion(sid)
        except Exception:
            msgs = []
        self.historial.clear()
        for m in msgs:
            if m.get("rol") == "usuario":
                self.append_user(m.get("texto", ""))
            elif m.get("rol") == "ia":
                self.append_ia(m.get("texto", ""))

    def set_traza(self, evento):
        self.panel_agente.append(str(evento))

    def _enviar(self):
        texto = self.entrada.text().strip()
        if not texto:
            return
        self.entrada.clear()
        adj = self._adjunto
        self._adjunto = ""
        self.btn_adjuntar.setText("Adjuntar")
        self.append_user(texto)
        self.enviar.emit(texto, self.combo_modo.currentText() == "Código", adj)

    def stream_delta(self, t):
        self.lbl_stream.setText("Zerai: " + t[-220:])

    def stream_fin(self, texto):
        self.lbl_stream.setText("")
        self.append_ia(texto)

    @staticmethod
    def _md(texto):
        import html
        seg = html.escape(texto)
        out = []
        partes = seg.split("```")
        for i, p in enumerate(partes):
            if i % 2 == 1:
                out.append(f"<pre style='background:rgba(0,0,0,30);border-radius:6px;padding:4px;'>{p}</pre>")
            else:
                out.append(p.replace("\n", "<br>"))
        return "".join(out)

    def append_user(self, texto):
        self.historial.append(
            f"<div style='background:rgba(120,180,255,60);border-radius:10px;"
            f"padding:6px;margin:3px 40px 3px 4px;'><b>Tú:</b> {self._md(texto)}</div>")

    def append_ia(self, texto):
        self.historial.append(
            f"<div style='background:rgba(255,255,255,40);border-radius:10px;"
            f"padding:6px;margin:3px 4px 3px 40px;'><b>Zerai:</b> {self._md(texto)}</div>")