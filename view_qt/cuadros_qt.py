"""Presentación compartida por los avisos y las entradas de texto de Qt."""

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QApplication, QGraphicsColorizeEffect, QInputDialog,
                               QLabel, QMessageBox)


_ESTILO = """
QMessageBox, QInputDialog {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:0.68 #f7f7f7, stop:1 #e3e3e3);
    border: 1px solid #a4a4a4;
}
QLabel, QCheckBox {
    color: #202020;
    background: transparent;
    font-size: 13px;
}
QPushButton {
    color: #202020;
    font-size: 13px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:0.47 #f6f6f6, stop:1 #dedede);
    border: 2px solid #a4a4a4;
    border-radius: 7px;
    padding: 5px 14px;
    min-width: 58px;
}
QPushButton:hover { background: #dcdcdc; border-color: #777777; }
QPushButton:default { border-color: #565656; }
QPushButton:focus { border-color: #202020; }
QPushButton:pressed { background: #c9c9c9; border-color: #555555; }
QPushButton:disabled { color: #666666; background: #ececec; border-color: #b6b6b6; }
QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QAbstractItemView {
    background: #ffffff;
    color: #202020;
    border: 2px solid #a4a4a4;
    border-radius: 6px;
    padding: 4px 7px;
    font-size: 13px;
    selection-background-color: #454545;
    selection-color: #ffffff;
}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QTextEdit:focus,
QPlainTextEdit:focus, QAbstractItemView:focus { border-color: #202020; }
QAbstractSpinBox QLineEdit, QComboBox QLineEdit { border: none; padding: 0; }
"""


def _presentar(dialogo):
    modal = QApplication.activeModalWidget()
    if dialogo.isVisible() and (modal is None or modal is dialogo):
        dialogo.raise_()
        dialogo.activateWindow()


class _FiltroCuadros(QObject):
    def eventFilter(self, dialogo, evento):
        tipo = evento.type()
        if tipo not in (QEvent.Polish, QEvent.Show) or not isinstance(
                dialogo, (QMessageBox, QInputDialog)):
            return False

        if tipo == QEvent.Polish:
            # El flag se fija antes de mostrar: cambiarlo después oculta el cuadro.
            dialogo.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            dialogo.setStyleSheet(_ESTILO)
            paleta = dialogo.palette()
            paleta.setColor(QPalette.Link, QColor("#303030"))
            paleta.setColor(QPalette.LinkVisited, QColor("#505050"))
            dialogo.setPalette(paleta)
            if QApplication.platformName() == "windows":
                dialogo.setWindowOpacity(0.98)
            if isinstance(dialogo, QMessageBox):
                icono = dialogo.findChild(QLabel, "qt_msgboxex_icon_label")
                if icono is not None:
                    gris = QGraphicsColorizeEffect(icono)
                    gris.setColor(QColor("#303030"))
                    icono.setGraphicsEffect(gris)
        elif not evento.spontaneous():
            QTimer.singleShot(0, dialogo, lambda: _presentar(dialogo))
        return False


def instalar_filtro_cuadros(app):
    if app.findChild(_FiltroCuadros) is None:
        app.installEventFilter(_FiltroCuadros(app))
