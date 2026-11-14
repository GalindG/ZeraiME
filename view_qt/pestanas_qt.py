"""Editor de posiciones de las pestañas sobre una cuadrícula."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QComboBox, QPushButton, QGridLayout)


class DialogoPestanas(QDialog):
    aplicado = Signal(dict)

    DEFECTO = {"General": [0, 1], "Programas": [2, 1], "Chat": [1, 2]}
    MARCAS = {"General": "G", "Programas": "P", "Chat": "C"}

    def __init__(self, grid=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mover pestañas")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.posiciones = {k: list(v) for k, v in self.DEFECTO.items()}
        for nombre, celda in (grid or {}).items():
            if nombre in self.posiciones and isinstance(celda, (list, tuple)) and len(celda) == 2:
                self.posiciones[nombre] = [int(celda[0]), int(celda[1])]
        self.setStyleSheet(
            "QDialog{background:#171224;color:#f4ecff;}"
            "QLabel{color:#f4ecff;background:transparent;}"
            "QComboBox{background:#241c35;color:#f4ecff;border:1px solid #4f3a69;"
            "border-radius:4px;padding:3px;}"
            "QPushButton{color:#ffffff;background:#2f6fd0;border:none;border-radius:5px;"
            "padding:5px;}")
        v = QVBoxLayout(self)
        v.setSpacing(6)
        instruccion = QLabel("Elige una pestaña y pulsa la celda donde quieres colocarla.")
        instruccion.setWordWrap(True)
        instruccion.setFixedHeight(36)
        v.addWidget(instruccion)
        self.combo = QComboBox()
        self.combo.addItems(list(self.DEFECTO))
        self.combo.currentTextChanged.connect(self._render)
        v.addWidget(self.combo)
        self.grid = QGridLayout()
        self.celdas = {}
        for fila in range(3):
            for col in range(3):
                b = QPushButton("")
                b.setMinimumSize(72, 46)
                b.setFixedHeight(46)
                b.clicked.connect(lambda _=False, c=col, f=fila: self._asignar(c, f))
                self.grid.addWidget(b, fila, col)
                self.celdas[(col, fila)] = b
        v.addLayout(self.grid)
        hb = QHBoxLayout()
        for texto, celdas in (("Izquierda", [(0,0),(0,1),(0,2)]),
                              ("Derecha", [(2,0),(2,1),(2,2)]),
                              ("Abajo", [(0,2),(1,2),(2,2)]),
                              ("Restablecer", None)):
            b = QPushButton(texto)
            b.setFixedHeight(28)
            b.clicked.connect(lambda _=False, c=celdas: self._preset(c))
            hb.addWidget(b)
        v.addLayout(hb)
        hb2 = QHBoxLayout()
        hb2.addStretch(1)
        b_ok = QPushButton("Aplicar")
        b_ok.setFixedHeight(28)
        b_cancel = QPushButton("Cancelar")
        b_cancel.setFixedHeight(28)
        b_ok.clicked.connect(self._aplicar)
        b_cancel.clicked.connect(self.reject)
        hb2.addWidget(b_ok)
        hb2.addWidget(b_cancel)
        v.addLayout(hb2)
        self._render()
        v.addStretch(1)
        self.resize(500, 470)

    def _render(self, *_):
        for boton in self.celdas.values():
            boton.setText("")
            boton.setStyleSheet(
                "QPushButton{color:#fff;background:#241c35;border:1px solid #4f3a69;"
                "border-radius:5px;}QPushButton:hover{background:#3a2c4e;}")
        for nombre, (col, fila) in self.posiciones.items():
            b = self.celdas.get((col, fila))
            if b:
                b.setText(nombre + "\n" + self.MARCAS[nombre])
                b.setStyleSheet(
                    "QPushButton{color:#fff;background:#2f6fd0;border:1px solid #8fd6ff;"
                    "border-radius:5px;font-weight:bold;}"
                    "QPushButton:hover{background:#3a80e0;}")

    def _asignar(self, col, fila):
        nombre = self.combo.currentText()
        anterior = self.posiciones[nombre]
        ocupante = next((n for n, c in self.posiciones.items()
                         if c == [col, fila] and n != nombre), None)
        self.posiciones[nombre] = [col, fila]
        if ocupante:
            self.posiciones[ocupante] = anterior
        self._render()

    def _preset(self, celdas):
        if celdas is None:
            self.posiciones = {k: list(v) for k, v in self.DEFECTO.items()}
        else:
            for nombre, celda in zip(("General", "Programas", "Chat"), celdas):
                self.posiciones[nombre] = list(celda)
        self._render()

    def _aplicar(self):
        self.aplicado.emit({k: list(v) for k, v in self.posiciones.items()})
        self.accept()
