"""Editor visual de pestañas con vista previa, slider y porcentaje editable."""
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QPushButton, QSlider, QSpinBox, QWidget)

from view_qt import motor_aero as M


class _VistaPestanas(QWidget):
    clic = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout_pos = {}
        self.setMinimumHeight(150)
        self.setToolTip("Haz clic cerca de un borde para colocar la pestaña seleccionada.")

    def set_layout(self, layout):
        self.layout_pos = layout
        self.update()

    def _rect_tab(self, nombre, datos):
        t = M.tok("Frutiger Aero")
        edge = datos.get("edge", "left")
        offset = max(0, min(100, int(datos.get("offset", 50)))) / 100.0
        w, h = self.width(), self.height()
        area = QRectF(12, 12, w - 24, h - 24)
        largo_v, corto = 34, 8
        if edge in ("left", "right"):
            y = area.top() + offset * max(0, area.height() - largo_v)
            x = area.left() if edge == "left" else area.right() - corto
            return QRectF(x, y, corto, largo_v)
        x = area.left() + offset * max(0, area.width() - largo_v)
        y = area.top() if edge == "top" else area.bottom() - corto
        return QRectF(x, y, largo_v, corto)

    def paintEvent(self, e):
        t = M.tok("Frutiger Aero")
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(t["master_b"]))
        area = QRectF(12, 12, self.width() - 24, self.height() - 24)
        p.setPen(QPen(QColor(t["borde_ext"]), 1))
        p.setBrush(QColor(8, 30, 38, 160))
        p.drawRoundedRect(area, 6, 6)
        colores = {"General": "#2f6fd0", "Programas": "#8050be",
                   "Chat": "#19b8a6", "MCP": "#d08a2f"}
        for nombre, datos in self.layout_pos.items():
            r = self._rect_tab(nombre, datos)
            p.setPen(QPen(QColor(255, 255, 255, 180), 1))
            p.setBrush(QColor(colores.get(nombre, t["tab"])))
            p.drawRoundedRect(r, 3, 3)
            f = QFont("Segoe UI")
            f.setBold(True)
            f.setPixelSize(9)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(r, Qt.AlignCenter, nombre[0])
        p.setPen(QColor(t["texto"]))
        f = QFont("Segoe UI")
        f.setPixelSize(9)
        p.setFont(f)
        p.drawText(QRectF(18, 16, 120, 14), Qt.AlignLeft, "Vista previa")
        p.end()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or not self.layout_pos:
            return super().mousePressEvent(e)
        x, y = e.position().x(), e.position().y()
        area = QRectF(12, 12, self.width() - 24, self.height() - 24)
        dist = {
            "left": abs(x - area.left()),
            "right": abs(area.right() - x),
            "top": abs(y - area.top()),
            "bottom": abs(area.bottom() - y),
        }
        edge = min(dist, key=dist.get)
        if edge in ("left", "right"):
            offset = (y - area.top()) / max(1, area.height() - 34)
        else:
            offset = (x - area.left()) / max(1, area.width() - 34)
        self.clic.emit(edge, max(0, min(100, round(offset * 100))))


class DialogoPestanas(QDialog):
    vista_previa = Signal(dict)
    aplicado = Signal(dict)
    restaurado = Signal(dict)

    DEFECTO = {
        "General": {"edge": "left", "offset": 50},
        "Programas": {"edge": "right", "offset": 50},
        "Chat": {"edge": "bottom", "offset": 50},
        "MCP": {"edge": "left", "offset": 82},
    }

    def __init__(self, layout=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mover pestañas")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.layout_pos = {k: dict(v) for k, v in self.DEFECTO.items()}
        self._cargar_layout(layout)
        self._original = {k: dict(v) for k, v in self.layout_pos.items()}
        self._cambiado = False
        self._cancelado = False
        t = M.tok("Frutiger Aero")
        self.setStyleSheet(
            f"QDialog{{background:{t['master_b']};color:{t['texto']};}}"
            f"QLabel{{color:{t['texto']};background:transparent;}}"
            f"QComboBox,QSpinBox{{background:{t['master_a']};color:{t['texto']};"
            f"border:1px solid {t['borde_ext']};border-radius:4px;padding:3px;}}"
            f"QSlider::groove:horizontal{{background:{t['master_a']};height:6px;"
            f"border-radius:3px;}}"
            f"QSlider::handle:horizontal{{background:{t['tab']};width:16px;"
            f"margin:-6px 0;border-radius:8px;}}"
            f"QPushButton{{color:{t['tab_texto']};background:{t['tab']};border:none;"
            f"border-radius:5px;padding:5px;}}"
            f"QPushButton:hover{{background:{t['tab_hi']};}}")
        v = QVBoxLayout(self)
        v.setSpacing(6)
        ayuda = QLabel("Elige la pestaña, el borde de la pantalla y su posición. "
                       "El slider y el porcentaje están sincronizados; el cambio se ve al instante.")
        ayuda.setWordWrap(True)
        ayuda.setFixedHeight(38)
        v.addWidget(ayuda)
        hb0 = QHBoxLayout()
        hb0.addWidget(QLabel("Pestaña"))
        self.combo = QComboBox()
        self.combo.addItems(list(self.DEFECTO))
        self.combo.currentTextChanged.connect(self._cargar_controles)
        hb0.addWidget(self.combo, 1)
        v.addLayout(hb0)
        hb = QHBoxLayout()
        hb.addWidget(QLabel("Borde"))
        self.borde = QComboBox()
        self.borde.addItem("Izquierda", "left")
        self.borde.addItem("Derecha", "right")
        self.borde.addItem("Abajo", "bottom")
        self.borde.addItem("Arriba", "top")
        self.borde.currentIndexChanged.connect(self._cambiar_borde)
        hb.addWidget(self.borde, 1)
        hb.addWidget(QLabel("Posición"))
        self.posicion = QSlider(Qt.Horizontal)
        self.posicion.setRange(0, 100)
        self.posicion.valueChanged.connect(self._cambiar_posicion)
        hb.addWidget(self.posicion, 2)
        self.porcentaje = QSpinBox()
        self.porcentaje.setRange(0, 100)
        self.porcentaje.setSuffix(" %")
        self.porcentaje.setFixedWidth(72)
        self.porcentaje.valueChanged.connect(self._cambiar_posicion)
        hb.addWidget(self.porcentaje)
        v.addLayout(hb)
        lbl_preview = QLabel("Vista previa - clic cerca de un borde para colocarla")
        lbl_preview.setFixedHeight(16)
        v.addWidget(lbl_preview)
        self.preview = _VistaPestanas()
        self.preview.setFixedHeight(170)
        self.preview.clic.connect(self._clic_preview)
        v.addWidget(self.preview, 0)
        hb2 = QHBoxLayout()
        for texto, edge in (("Izquierda", "left"), ("Derecha", "right"),
                            ("Abajo", "bottom"), ("Arriba", "top"), ("Restablecer", "reset")):
            b = QPushButton(texto)
            b.setFixedHeight(27)
            b.clicked.connect(lambda _=False, e=edge: self._preset(e))
            hb2.addWidget(b)
        v.addLayout(hb2)
        self.lbl_estado = QLabel("Los cambios se ven al instante.")
        self.lbl_estado.setWordWrap(True)
        self.lbl_estado.setFixedHeight(22)
        v.addWidget(self.lbl_estado)
        hb3 = QHBoxLayout()
        hb3.addStretch(1)
        b_ok = QPushButton("Aplicar")
        b_ok.setFixedHeight(28)
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.setFixedHeight(28)
        b_cancel = QPushButton("Cancelar")
        b_cancel.setFixedHeight(28)
        b_ok.clicked.connect(self._aplicar)
        b_cerrar.clicked.connect(self.accept)
        b_cancel.clicked.connect(self._cancelar)
        hb3.addWidget(b_ok)
        hb3.addWidget(b_cerrar)
        hb3.addWidget(b_cancel)
        v.addLayout(hb3)
        self.resize(560, 540)
        self._cargar_controles()

    def _cargar_layout(self, layout):
        if not layout:
            return
        for nombre, valor in layout.items():
            if nombre not in self.layout_pos:
                continue
            if isinstance(valor, dict):
                edge = valor.get("edge", "left")
                offset = int(valor.get("offset", 50))
            elif isinstance(valor, (list, tuple)) and len(valor) == 2:
                col, fila = int(valor[0]), int(valor[1])
                if col == 0:
                    edge, offset = "left", (25, 50, 75)[max(0, min(2, fila))]
                elif col == 2:
                    edge, offset = "right", (25, 50, 75)[max(0, min(2, fila))]
                elif fila == 2:
                    edge, offset = "bottom", (25, 50, 75)[max(0, min(2, col))]
                else:
                    edge, offset = "top", (25, 50, 75)[max(0, min(2, col))]
            else:
                continue
            if edge not in ("left", "right", "bottom", "top"):
                edge = "left"
            self.layout_pos[nombre] = {"edge": edge, "offset": max(0, min(100, offset))}

    def _cargar_controles(self, *_):
        nombre = self.combo.currentText()
        datos = self.layout_pos[nombre]
        self.borde.blockSignals(True)
        self.posicion.blockSignals(True)
        self.porcentaje.blockSignals(True)
        self.borde.setCurrentIndex(max(0, self.borde.findData(datos["edge"])))
        self.posicion.setValue(int(datos["offset"]))
        self.porcentaje.setValue(int(datos["offset"]))
        self.borde.blockSignals(False)
        self.posicion.blockSignals(False)
        self.porcentaje.blockSignals(False)
        self.preview.set_layout({k: dict(v) for k, v in self.layout_pos.items()})

    def _cambiar_borde(self, *_):
        self.layout_pos[self.combo.currentText()]["edge"] = self.borde.currentData()
        self._cambiado = True
        self._vista_previa()

    def _cambiar_posicion(self, valor):
        self._cambiar_posicion_silenciosa(int(valor))

    def _cambiar_posicion_silenciosa(self, valor):
        nombre = self.combo.currentText()
        self.layout_pos[nombre]["offset"] = max(0, min(100, int(valor)))
        self.posicion.blockSignals(True)
        self.porcentaje.blockSignals(True)
        self.posicion.setValue(int(valor))
        self.porcentaje.setValue(int(valor))
        self.posicion.blockSignals(False)
        self.porcentaje.blockSignals(False)
        self._cambiado = True
        self._vista_previa()

    def _clic_preview(self, edge, offset):
        self.layout_pos[self.combo.currentText()] = {"edge": edge, "offset": offset}
        self.borde.setCurrentIndex(max(0, self.borde.findData(edge)))
        self._cambiado = True
        self._cargar_controles()
        self._vista_previa()

    def _preset(self, edge):
        if edge == "reset":
            self.layout_pos = {k: dict(v) for k, v in self.DEFECTO.items()}
        else:
            for nombre, offset in (("General", 10), ("Programas", 35),
                                    ("Chat", 65), ("MCP", 90)):
                self.layout_pos[nombre] = {"edge": edge, "offset": offset}
        self._cambiado = True
        self._cargar_controles()
        self._vista_previa()

    def _vista_previa(self):
        self.preview.set_layout({k: dict(v) for k, v in self.layout_pos.items()})
        self.vista_previa.emit({k: dict(v) for k, v in self.layout_pos.items()})

    def _aplicar(self):
        self.aplicado.emit({k: dict(v) for k, v in self.layout_pos.items()})
        self._cambiado = False
        self.lbl_estado.setText("Posiciones guardadas. Puedes seguir ajustando.")

    def _cancelar(self):
        self._cancelado = True
        self.reject()

    def closeEvent(self, e):
        if self._cancelado:
            self.restaurado.emit({k: dict(v) for k, v in self._original.items()})
        elif self._cambiado:
            self.aplicado.emit({k: dict(v) for k, v in self.layout_pos.items()})
        super().closeEvent(e)






