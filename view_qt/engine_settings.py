"""Preferencias por perfil. Abrir el diálogo no arranca Ollama ni Docker."""
import threading

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QPushButton, QLineEdit, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QSpinBox)

from model.constantes import MODELO_CHAT, MODELO_CODIGO
from model.runtime_settings import obtener_ajustes


class Recursos(QDialog):
    gpu = Signal(str)
    biblioteca = Signal(list, str)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modelos y recursos")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        cfg = obtener_ajustes(config)
        hardware = QLabel("Detectando adaptadores…")
        hardware.setWordWrap(True)
        form.addRow(hardware)
        self.gpu.connect(hardware.setText)
        self.campos = {}
        for role, default in (("chat", MODELO_CHAT), ("codigo", MODELO_CODIGO)):
            combo = QComboBox()
            combo.setEditable(True)
            combo.addItems(list(dict.fromkeys([default, "qwen3.5:4b", "qwen3.5:9b",
                                                "ministral-3:8b", "gemma4:12b"])))
            combo.setCurrentText(cfg.get("modelo_" + role) or default)
            form.addRow("Chat local" if role == "chat" else "Código local", combo)
            self.campos["modelo_" + role] = combo
        self._url = cfg["ollama_url"]
        self.consultar = QPushButton("Ver instalados")
        self.consultar.setToolTip("Consulta el servidor activo de Ollama sin iniciar descargas.")
        self.consultar.clicked.connect(self._consultar)
        self.biblioteca.connect(self._mostrar_modelos)
        self.aviso = QLabel("Los modelos que falten se descargarán al usarlos.")
        self.aviso.setWordWrap(True)
        form.addRow(self.consultar, self.aviso)
        self.directorio = QLineEdit(cfg.get("directorio_modelos", ""))
        self.directorio.setPlaceholderText("Carpeta predeterminada de Ollama")
        self.directorio.setToolTip("Solo se aplica al iniciar un nuevo servidor desde ZeraiME.")
        elegir = QPushButton("Carpeta de modelos…")
        def seleccionar():
            ruta = QFileDialog.getExistingDirectory(self, "Modelos de Ollama", self.directorio.text())
            if ruta:
                self.directorio.setText(ruta)
        elegir.clicked.connect(seleccionar)
        form.addRow(elegir, self.directorio)
        self.cpu = QCheckBox("Usar solo CPU")
        self.cpu.setChecked(bool(cfg.get("solo_cpu")))
        form.addRow(self.cpu)
        self.kv = QCheckBox("Reducir memoria de contexto (Q8)")
        self.kv.setChecked(cfg.get("kv_q8") is True)
        self.kv.setToolTip("Activa Flash Attention y caché Q8 en un servidor nuevo. "
                           "El resultado depende de la GPU y el modelo.")
        form.addRow(self.kv)
        self.vision = QCheckBox("Permitir visión local")
        self.vision.setChecked(bool(cfg.get("vision_local")))
        form.addRow(self.vision)
        visual = QComboBox()
        visual.setEditable(True)
        from services.image_vision import MODELO_VISION
        visual.addItems([MODELO_VISION, "moondream:latest"])
        visual.setCurrentText(cfg.get("modelo_vision") or MODELO_VISION)
        form.addRow("Modelo visual", visual)
        self.campos["modelo_vision"] = visual
        for key, label, low, high, default in (
                ("codigo_ctx", "Contexto local", 2048, 65536, 8192),
                ("codigo_salida", "Salida local", 256, 8192, 2048),
                ("consultas_api", "Peticiones por tarea híbrida", 0, 20, 6),
                ("limite_api", "Peticiones por tarea API", 0, 2000, 200)):
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setValue(int(cfg.get(key, default)))
            form.addRow(label, spin)
            self.campos[key] = spin
        self.campos["codigo_ctx"].valueChanged.connect(self._limitar_salida)
        self._limitar_salida(self.campos["codigo_ctx"].value())
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        threading.Thread(target=self._hardware, daemon=True).start()

    def _limitar_salida(self, contexto):
        self.campos["codigo_salida"].setMaximum(min(8192, contexto // 2))

    def _consultar(self):
        self.consultar.setEnabled(False)
        self.aviso.setText("Consultando Ollama…")
        threading.Thread(target=self._buscar_modelos, daemon=True).start()

    def _buscar_modelos(self):
        from services.ollama_launcher import modelos_instalados
        try:
            nombres = sorted(modelos_instalados(self._url))
            estado = f"Modelos instalados al inicio de las listas ({len(nombres)})."
        except RuntimeError:
            nombres, estado = [], "No se pudo consultar Ollama. Comprueba que esté activo."
        try:
            self.biblioteca.emit(nombres, estado)
        except RuntimeError:
            pass  # El diálogo ya se cerró.

    def _mostrar_modelos(self, nombres, estado):
        self.consultar.setEnabled(True)
        self.aviso.setText(estado)
        if not nombres:
            return
        for key in ("modelo_chat", "modelo_codigo"):
            combo = self.campos[key]
            seleccion = combo.currentText()
            opciones = [combo.itemText(i) for i in range(combo.count())]
            combo.clear()
            combo.addItems(list(dict.fromkeys(nombres + opciones)))
            combo.setCurrentText(seleccion)

    def _hardware(self):
        from services.ollama_launcher import detectar_gpus
        texto = " · ".join(detectar_gpus()) or "Detección automática mediante Ollama"
        try:
            self.gpu.emit(texto)
        except RuntimeError:
            pass  # Se cerró el diálogo durante el sondeo.

    def valores(self):
        valores = {"solo_cpu": self.cpu.isChecked(), "kv_q8": self.kv.isChecked(),
                   "vision_local": self.vision.isChecked(),
                   "directorio_modelos": self.directorio.text().strip()}
        for key, field in self.campos.items():
            valores[key] = field.value() if isinstance(field, QSpinBox) else field.currentText().strip()
        return valores
