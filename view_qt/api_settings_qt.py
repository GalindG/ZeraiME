"""Diálogo de Configuración API (PySide6) sobre model/provider_config."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QComboBox, QCheckBox, QMessageBox)

from model import provider_config as pc
from view_qt import motor_aero as M


class DialogoApiQt(QDialog):
    def __init__(self, nombre_tema="Frutiger Aero", parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.t = M.tok(nombre_tema)
        self.setWindowTitle("Configuración API")
        self.resize(420, 460)
        lay = QVBoxLayout(self)

        hb = QHBoxLayout()
        hb.addWidget(QLabel("Perfil"))
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self._cargar_perfiles()
        self.combo.currentTextChanged.connect(self._cargar)
        hb.addWidget(self.combo, 1)
        lay.addLayout(hb)

        self.ed_url = QLineEdit()
        self.ed_url.setPlaceholderText("https://api.deepseek.com/v1")
        lay.addWidget(QLabel("URL base (compatible OpenAI)"))
        lay.addWidget(self.ed_url)
        self.ed_key = QLineEdit()
        self.ed_key.setEchoMode(QLineEdit.Password)
        self.ed_key.setPlaceholderText("Clave API (opcional en endpoints locales)")
        lay.addWidget(QLabel("Clave"))
        lay.addWidget(self.ed_key)
        self.ed_mchat = QLineEdit()
        lay.addWidget(QLabel("Modelo Chat"))
        lay.addWidget(self.ed_mchat)
        self.ed_mcod = QLineEdit()
        lay.addWidget(QLabel("Modelo Código"))
        lay.addWidget(self.ed_mcod)
        self.ed_mvis = QLineEdit()
        lay.addWidget(QLabel("Modelo Visión"))
        lay.addWidget(self.ed_mvis)

        hb2 = QHBoxLayout()
        self.ed_ctx = QLineEdit()
        self.ed_ctx.setPlaceholderText("32768")
        self.ed_max = QLineEdit()
        self.ed_max.setPlaceholderText("8192")
        self.ed_to = QLineEdit()
        self.ed_to.setPlaceholderText("180")
        hb2.addWidget(self.ed_ctx)
        hb2.addWidget(self.ed_max)
        hb2.addWidget(self.ed_to)
        lay.addWidget(QLabel("Contexto / máx salida / timeout"))
        lay.addLayout(hb2)

        hb3 = QHBoxLayout()
        self.cb_tools = QComboBox()
        self.cb_tools.addItems(["auto", "si", "no"])
        self.cb_vision = QComboBox()
        self.cb_vision.addItems(["auto", "activada", "desactivada"])
        hb3.addWidget(QLabel("Tools"))
        hb3.addWidget(self.cb_tools)
        hb3.addWidget(QLabel("Visión"))
        hb3.addWidget(self.cb_vision)
        lay.addLayout(hb3)

        hb4 = QHBoxLayout()
        self.ck_chat = QCheckBox("Chat")
        self.ck_cod = QCheckBox("Código")
        self.ck_vis = QCheckBox("Visión")
        hb4.addWidget(self.ck_chat)
        hb4.addWidget(self.ck_cod)
        hb4.addWidget(self.ck_vis)
        lay.addLayout(hb4)

        hb5 = QHBoxLayout()
        b_save = M.BotonGel("Guardar perfil", self.t["tab"])
        b_save.clicked.connect(self._guardar)
        b_test = M.BotonGel("Probar conexión", self.t["tab"])
        b_test.clicked.connect(self._probar)
        b_close = M.BotonGel("Cerrar", self.t["tab"])
        b_close.clicked.connect(self.accept)
        hb5.addWidget(b_save)
        hb5.addWidget(b_test)
        hb5.addWidget(b_close)
        lay.addLayout(hb5)
        self.lbl_estado = QLabel("")
        lay.addWidget(self.lbl_estado)
        self._cargar(self.combo.currentText())

    def _cargar_perfiles(self):
        self.combo.blockSignals(True)
        self.combo.clear()
        try:
            self.combo.addItems(list(pc.listar_perfiles_api()))
        except Exception:
            pass
        self.combo.blockSignals(False)

    def _cargar(self, nombre):
        if not nombre:
            return
        try:
            cfg = pc.obtener_config_api(nombre) or {}
        except Exception:
            cfg = {}
        self.ed_url.setText(cfg.get("base_url", ""))
        self.ed_key.setText(cfg.get("api_key", ""))
        self.ed_mchat.setText(cfg.get("modelo_chat", ""))
        self.ed_mcod.setText(cfg.get("modelo_codigo", ""))
        self.ed_mvis.setText(cfg.get("modelo_vision", ""))
        self.ed_ctx.setText(str(cfg.get("context_window", 32768)))
        self.ed_max.setText(str(cfg.get("max_tokens", 8192)))
        self.ed_to.setText(str(cfg.get("timeout", 180)))
        tools = cfg.get("tools_nativas", "auto")
        if isinstance(tools, bool):
            tools = "si" if tools else "no"
        if tools not in ("auto", "si", "no"):
            tools = "auto"
        self.cb_tools.setCurrentText(tools)
        vision = cfg.get("vision", "auto")
        if isinstance(vision, bool):
            vision = "activada" if vision else "desactivada"
        if vision not in ("auto", "activada", "desactivada"):
            vision = "auto"
        self.cb_vision.setCurrentText(vision)

    def _valores(self):
        def num(v, d):
            try:
                return int(v)
            except Exception:
                return d
        return {
            "base_url": self.ed_url.text().strip(),
            "api_key": self.ed_key.text().strip(),
            "modelo_chat": self.ed_mchat.text().strip(),
            "modelo_codigo": self.ed_mcod.text().strip(),
            "modelo_vision": self.ed_mvis.text().strip(),
            "context_window": num(self.ed_ctx.text(), 32768),
            "max_tokens": num(self.ed_max.text(), 8192),
            "timeout": num(self.ed_to.text(), 180),
            "tools_nativas": self.cb_tools.currentText(),
            "vision": self.cb_vision.currentText(),
        }

    def _guardar(self):
        nombre = self.combo.currentText().strip()
        if not nombre:
            return
        roles = [r for r, ck in (("chat", self.ck_chat), ("codigo", self.ck_cod),
                                 ("vision", self.ck_vis)) if ck.isChecked()]
        try:
            pc.guardar_perfil_api(nombre, self._valores(), roles=roles or None)
            self.lbl_estado.setText("Perfil guardado.")
        except Exception as exc:
            self.lbl_estado.setText(f"Error al guardar: {exc}")

    def _probar(self):
        cfg = self._valores()
        ok = False
        try:
            ok = bool(pc.api_disponible(cfg))
        except Exception as exc:
            self.lbl_estado.setText(f"Prueba fallida: {exc}")
            return
        self.lbl_estado.setText("Conexión OK" if ok else "Sin conexión/credenciales")