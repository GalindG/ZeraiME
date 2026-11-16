"""Ventana compacta de actividad junto al avatar."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout

from view_qt import motor_aero as M
from view_qt.panel_agente_qt import PanelAgenteQt
from view_qt.ventana_qt import VentanaAero


class VentanaActividadAvatar(VentanaAero):
    cerrada = Signal()

    def __init__(self, nombre_tema="Frutiger Aero", parent=None):
        super().__init__(nombre_tema, parent=parent, stays_on_top=True, tool=True)
        self._opacidad_normal = 0.45
        self.setWindowTitle("Actividad de Zerai")
        self.setFixedSize(260, 340)
        self.setWindowOpacity(self._opacidad_normal)
        t = M.tok(nombre_tema)
        cab = QHBoxLayout()
        cab.setContentsMargins(2, 0, 2, 0)
        cab.addWidget(M.titulo_glow("Actividad de Zerai", 11), 1)
        cerrar = M.BotonGel("Cerrar", t["tab"], alto=20, size=10)
        cerrar.setToolTip("Ocultar la actividad del avatar")
        cerrar.clicked.connect(self._cerrar)
        cab.addWidget(cerrar)
        self.raiz.addLayout(cab)
        self.panel = PanelAgenteQt(nombre_tema)
        self.panel.btn_plegar.hide()
        self.raiz.addWidget(self.panel, 1)
        self.hide()

    def showEvent(self, evento):
        super().showEvent(evento)
        self.setWindowOpacity(self._opacidad_normal)

    def enterEvent(self, evento):
        self.setWindowOpacity(1.0)
        super().enterEvent(evento)

    def leaveEvent(self, evento):
        self.setWindowOpacity(self._opacidad_normal)
        super().leaveEvent(evento)

    def _cerrar(self):
        self.hide()
        self.cerrada.emit()
