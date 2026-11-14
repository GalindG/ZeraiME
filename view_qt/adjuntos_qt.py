"""Ventana flotante junto al avatar con las imágenes pendientes de enviar."""

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from view_qt import motor_aero as M
from view_qt.ventana_qt import VentanaAero

_EXTENSIONES_IMAGEN = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")


class VentanaAdjuntos(VentanaAero):
    quitar = Signal(str)
    agregar = Signal(list)
    vaciar = Signal()

    def __init__(self, nombre_tema="Frutiger Aero", parent=None):
        super().__init__(nombre_tema, parent)
        self.setWindowTitle("Imágenes adjuntas")
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)
        self.rutas = []
        self.setFixedWidth(270)
        self.resize(270, 250)
        t = M.tok(nombre_tema)
        raiz = self.raiz
        raiz.setContentsMargins(7, 6, 7, 6)
        cab = QHBoxLayout()
        cab.addWidget(M.titulo_glow("Imágenes adjuntas", 11), 1)
        cerrar = QPushButton("✕")
        cerrar.setFixedSize(20, 20)
        cerrar.setCursor(Qt.PointingHandCursor)
        cerrar.setStyleSheet(
            "QPushButton{color:#ffffff;background:transparent;border:none;"
            "font-size:15px;font-weight:bold;}"
            "QPushButton:hover{background:rgba(255,255,255,45);border-radius:10px;}")
        cerrar.clicked.connect(self.hide)
        cab.addWidget(cerrar)
        raiz.addLayout(cab)
        self.pista = QLabel("Arrastra más imágenes aquí")
        self.pista.setStyleSheet("font-size:10px;")
        raiz.addWidget(self.pista)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(120)
        cont = QWidget()
        self.lista = QVBoxLayout(cont)
        self.lista.setContentsMargins(2, 2, 2, 2)
        self.lista.setSpacing(4)
        scroll.setWidget(cont)
        raiz.addWidget(scroll, 1)
        pie = QHBoxLayout()
        b_add = M.BotonGel("Agregar…", t["tab"], alto=22, size=9)
        b_add.clicked.connect(self._elegir)
        b_clear = M.BotonGel("Vaciar", "#B94A48", alto=22, size=9, peligro=True)
        b_clear.clicked.connect(self.vaciar.emit)
        pie.addWidget(b_add)
        pie.addStretch(1)
        pie.addWidget(b_clear)
        raiz.addLayout(pie)
        self.animacion = QPropertyAnimation(self, b"windowOpacity", self)
        self.animacion.setDuration(240)
        self.animacion.setEasingCurve(QEasingCurve.OutCubic)

    def _rutas_imagenes(self, mime):
        if not mime.hasUrls():
            return []
        return [u.toLocalFile() for u in mime.urls()
                if u.isLocalFile()
                and Path(u.toLocalFile()).suffix.lower() in _EXTENSIONES_IMAGEN]

    def dragEnterEvent(self, e):
        if self._rutas_imagenes(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if self._rutas_imagenes(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        rutas = self._rutas_imagenes(e.mimeData())
        if not rutas:
            e.ignore()
            return
        e.acceptProposedAction()
        self.agregar.emit(rutas)

    def _elegir(self):
        rutas, _ = QFileDialog.getOpenFileNames(
            self, "Agregar imágenes", "",
            "Imágenes (*.png *.jpg *.jpeg *.gif *.webp *.bmp)")
        if rutas:
            self.agregar.emit(rutas)

    def _limpiar(self):
        while self.lista.count():
            item = self.lista.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def set_rutas(self, rutas):
        self.rutas = list(dict.fromkeys(rutas))
        self._limpiar()
        for ruta in self.rutas:
            fila = QWidget()
            h = QHBoxLayout(fila)
            h.setContentsMargins(1, 1, 1, 1)
            h.setSpacing(5)
            thumb = QLabel()
            thumb.setFixedSize(44, 44)
            thumb.setStyleSheet("background:rgba(255,255,255,20);border-radius:4px;")
            pix = QPixmap(str(ruta))
            if not pix.isNull():
                thumb.setPixmap(pix.scaled(44, 44, Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))
            h.addWidget(thumb)
            nombre = QLabel(Path(ruta).name)
            nombre.setWordWrap(True)
            nombre.setStyleSheet("font-size:10px;")
            nombre.setToolTip(str(ruta))
            h.addWidget(nombre, 1)
            b = QPushButton("✕")
            b.setFixedSize(20, 20)
            b.setToolTip("Quitar imagen")
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{color:#ffffff;background:rgba(185,74,72,180);"
                "border:none;border-radius:10px;font-weight:bold;}"
                "QPushButton:hover{background:#c0392b;}")
            b.clicked.connect(lambda _=False, r=ruta: self.quitar.emit(r))
            h.addWidget(b)
            self.lista.addWidget(fila)
        self.lista.addStretch(1)
        if self.rutas:
            self.resize(270, min(360, 150 + 48 * min(4, len(self.rutas))))
        else:
            self.hide()

    def animar_entrada(self):
        self.animacion.stop()
        self.setWindowOpacity(0.15)
        self.show()
        self.raise_()
        self.animacion.setStartValue(0.15)
        self.animacion.setEndValue(1.0)
        self.animacion.start()
