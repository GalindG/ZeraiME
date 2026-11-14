"""Editor de pestañas: borde, posición sobre el borde y cuadrícula de referencia."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QPushButton, QGridLayout, QSpinBox)

from view_qt import motor_aero as M


class DialogoPestanas(QDialog):
    aplicado = Signal(dict)

    DEFECTO = {
        "General": {"edge": "left", "offset": 50},
        "Programas": {"edge": "right", "offset": 50},
        "Chat": {"edge": "bottom", "offset": 50},
    }
    MARCAS = {"General": "G", "Programas": "P", "Chat": "C"}
    BORDES = ("left", "right", "bottom", "top")

    def __init__(self, layout=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mover pestañas")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.layout_pos = {k: dict(v) for k, v in self.DEFECTO.items()}
        self._cargar_layout(layout)
        t = M.tok("Frutiger Aero")
        self.setStyleSheet(
            f"QDialog{{background:{t['master_b']};color:{t['texto']};}}"
            f"QLabel{{color:{t['texto']};background:transparent;}}"
            f"QComboBox,QSpinBox{{background:{t['master_a']};color:{t['texto']};"
            f"border:1px solid {t['borde_ext']};border-radius:4px;padding:3px;}}"
            f"QPushButton{{color:{t['tab_texto']};background:{t['tab']};border:none;"
            f"border-radius:5px;padding:5px;}}")
        v = QVBoxLayout(self)
        v.setSpacing(6)
        ayuda = QLabel("Elige una pestaña, su borde y la posición a lo largo de ese borde. "
                       "La cuadrícula es una referencia rápida: izquierda/derecha/derecha/abajo.")
        ayuda.setWordWrap(True)
        ayuda.setFixedHeight(48)
        v.addWidget(ayuda)
        self.combo = QComboBox()
        self.combo.addItems(list(self.DEFECTO))
        self.combo.currentTextChanged.connect(self._cargar_controles)
        v.addWidget(self.combo)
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
        self.posicion = QSpinBox()
        self.posicion.setRange(0, 100)
        self.posicion.setSuffix(" %")
        self.posicion.valueChanged.connect(self._cambiar_posicion)
        hb.addWidget(self.posicion)
        v.addLayout(hb)
        self.grid = QGridLayout()
        self.celdas = {}
        for fila in range(3):
            for col in range(3):
                b = QPushButton("")
                b.setFixedHeight(42)
                b.clicked.connect(lambda _=False, c=col, f=fila: self._celda(c, f))
                self.grid.addWidget(b, fila, col)
                self.celdas[(col, fila)] = b
        v.addLayout(self.grid)
        hb2 = QHBoxLayout()
        for texto, edge in (("Izquierda", "left"), ("Derecha", "right"),
                            ("Abajo", "bottom"), ("Arriba", "top")):
            b = QPushButton(texto)
            b.setFixedHeight(27)
            b.clicked.connect(lambda _=False, e=edge: self._preset(e))
            hb2.addWidget(b)
        b_reset = QPushButton("Restablecer")
        b_reset.setFixedHeight(27)
        b_reset.clicked.connect(lambda: self._preset("reset"))
        hb2.addWidget(b_reset)
        v.addLayout(hb2)
        hb3 = QHBoxLayout()
        hb3.addStretch(1)
        b_ok = QPushButton("Aplicar")
        b_ok.setFixedHeight(28)
        b_cancel = QPushButton("Cancelar")
        b_cancel.setFixedHeight(28)
        b_ok.clicked.connect(self._aplicar)
        b_cancel.clicked.connect(self.reject)
        hb3.addWidget(b_ok)
        hb3.addWidget(b_cancel)
        v.addLayout(hb3)
        v.addStretch(1)
        self.resize(520, 520)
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
                    edge, offset = "left", (20, 50, 80)[fila]
                elif col == 2:
                    edge, offset = "right", (20, 50, 80)[fila]
                elif fila == 2:
                    edge, offset = "bottom", (20, 50, 80)[col]
                else:
                    edge, offset = "top", (20, 50, 80)[col]
            else:
                continue
            if edge not in self.BORDES:
                edge = "left"
            self.layout_pos[nombre] = {"edge": edge, "offset": max(0, min(100, offset))}

    def _cargar_controles(self, *_):
        nombre = self.combo.currentText()
        datos = self.layout_pos[nombre]
        self.borde.blockSignals(True)
        self.posicion.blockSignals(True)
        self.borde.setCurrentIndex(max(0, self.borde.findData(datos["edge"])))
        self.posicion.setValue(int(datos["offset"]))
        self.borde.blockSignals(False)
        self.posicion.blockSignals(False)
        self._render()

    def _cambiar_borde(self, *_):
        self.layout_pos[self.combo.currentText()]["edge"] = self.borde.currentData()
        self._render()

    def _cambiar_posicion(self, valor):
        self.layout_pos[self.combo.currentText()]["offset"] = int(valor)
        self._render()

    def _celda(self, col, fila):
        if col == 0:
            edge, offset = "left", (15, 50, 85)[fila]
        elif col == 2:
            edge, offset = "right", (15, 50, 85)[fila]
        elif fila == 2:
            edge, offset = "bottom", (15, 50, 85)[col]
        else:
            edge, offset = "top", (15, 50, 85)[col]
        self.layout_pos[self.combo.currentText()] = {"edge": edge, "offset": offset}
        self._cargar_controles()

    def _preset(self, edge):
        if edge == "reset":
            self.layout_pos = {k: dict(v) for k, v in self.DEFECTO.items()}
        else:
            for nombre, offset in (("General", 25), ("Programas", 50), ("Chat", 75)):
                self.layout_pos[nombre] = {"edge": edge, "offset": offset}
        self._cargar_controles()

    def _celda_de(self, datos):
        edge, offset = datos["edge"], datos["offset"]
        idx = min(2, max(0, int(offset / 34)))
        if edge == "left":
            return 0, idx
        if edge == "right":
            return 2, idx
        if edge == "bottom":
            return idx, 2
        return idx, 0

    def _render(self):
        t = M.tok("Frutiger Aero")
        for boton in self.celdas.values():
            boton.setText("")
            boton.setStyleSheet(
                f"QPushButton{{color:{t['tab_texto']};background:{t['master_a']};"
                f"border:1px solid {t['borde_ext']};border-radius:5px;}}")
        for nombre, datos in self.layout_pos.items():
            col, fila = self._celda_de(datos)
            b = self.celdas.get((col, fila))
            if b:
                texto = (b.text() + " " if b.text() else "") + self.MARCAS[nombre]
                b.setText(texto)
                b.setStyleSheet(
                    f"QPushButton{{color:{t['tab_texto']};background:{t['tab']};"
                    f"border:1px solid {t['tab_hi']};border-radius:5px;font-weight:bold;}}")

    def _aplicar(self):
        self.aplicado.emit({k: dict(v) for k, v in self.layout_pos.items()})
        self.accept()
