"""Editor del tema Personalizado sobre la capa persistente de colores."""
from dataclasses import dataclass
import json
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QComboBox, QColorDialog, QMessageBox)

from model import paleta_usuario
from view_qt import motor_aero as M


@dataclass(frozen=True)
class TemaPaleta:
    fondo: str
    superficie: str
    texto: str
    tenue: str
    acento: str
    sobre_acento: str
    borde: str
    radio: int
    claro: bool = False


def _base(nombre):
    t = M.TEMAS[nombre]
    return TemaPaleta(
        fondo=t["master_b"], superficie=t["master_a"], texto=t["texto"],
        tenue=t["borde_int"], acento=t["tab"], sobre_acento=t["tab_texto"],
        borde=t["borde_ext"], radio=M.RADIO_VENTANA, claro=bool(t["claro"]))


BASES = {nombre: _base(nombre) for nombre in ("Frutiger Aero", "Aero Dark", "Aero Violet")
         if nombre in M.TEMAS}
CAMPOS = ["fondo", "superficie", "texto", "tenue", "acento", "sobre_acento", "borde"]


def _tokens(tema):
    a = QColor(tema.acento)
    return dict(
        tab=tema.acento,
        tab_hi=a.lighter(155).name(),
        tab_lo=a.darker(160).name(),
        orb=a.lighter(120).name(),
        master_a=tema.superficie,
        master_b=tema.fondo,
        pill_a=a.lighter(115).name(),
        pill_b=a.darker(115).name(),
        texto=tema.texto,
        tab_texto=tema.sobre_acento,
        borde_ext=tema.borde,
        borde_int=QColor(tema.borde).darker(160).name(),
        flare=QColor(tema.texto).lighter(180).name(),
        vidrio=(a.red(), a.green(), a.blue()),
        claro=bool(tema.claro))


def registrar_personalizado():
    datos = paleta_usuario.cargar()
    if not datos:
        return False
    try:
        _, tema = paleta_usuario.validar(datos, BASES)
        M.TEMAS["Personalizado"] = _tokens(tema)
        return True
    except Exception:
        return False


class DialogoPaleta(QDialog):
    propuesta_ok = Signal(object)
    propuesta_err = Signal(str)

    def __init__(self, config, on_aplicar, parent=None):
        super().__init__(parent)
        self.config = config
        self.on_aplicar = on_aplicar
        self.run = None
        self.pendiente = None
        self.colores = {}
        self.setWindowTitle("Tema Personalizado")
        self.resize(430, 420)
        t = M.tok(config.get("tema_interfaz", "Frutiger Aero"))
        v = QVBoxLayout(self)
        self.propuesta_ok.connect(self._mostrar_propuesta)
        self.propuesta_err.connect(lambda e: self.lbl_estado.setText(str(e)))
        v.addWidget(QLabel("Describe la paleta y propónla con la API de código"))
        self.ed_pedido = QLineEdit()
        self.ed_pedido.setPlaceholderText("Ej. Aero azul con acento coral")
        v.addWidget(self.ed_pedido)
        v.addWidget(QLabel("Estilo base"))
        self.combo_base = QComboBox()
        self.combo_base.addItems(list(BASES))
        self.combo_base.currentTextChanged.connect(self._cargar_base)
        v.addWidget(self.combo_base)
        self.botones = {}
        for campo in CAMPOS:
            h = QHBoxLayout()
            h.addWidget(QLabel(campo), 1)
            b = M.BotonGel("#000000", t["tab"], alto=24)
            b.clicked.connect(lambda _=False, c=campo: self._elegir_color(c))
            self.botones[campo] = b
            h.addWidget(b)
            v.addLayout(h)
        self.lbl_estado = QLabel("")
        self.lbl_estado.setWordWrap(True)
        v.addWidget(self.lbl_estado)
        hb = QHBoxLayout()
        b_prop = M.BotonGel("Proponer con API", t["tab"])
        b_apl = M.BotonGel("Aplicar", t["tab"])
        b_des = M.BotonGel("Deshacer", t["tab"])
        b_cer = M.BotonGel("Cerrar", t["tab"])
        b_prop.clicked.connect(self._proponer)
        b_apl.clicked.connect(self._aplicar)
        b_des.clicked.connect(self._deshacer)
        b_cer.clicked.connect(self.close)
        for b in (b_prop, b_apl, b_des, b_cer):
            hb.addWidget(b)
        v.addLayout(hb)
        datos = paleta_usuario.cargar()
        if datos and datos.get("base") in BASES:
            self.combo_base.setCurrentText(datos["base"])
            self._cargar_base(datos["base"])
            self._mostrar_propuesta(datos)
        else:
            self.combo_base.setCurrentText(self.config.get("tema_interfaz")
                                           if self.config.get("tema_interfaz") in BASES
                                           else "Frutiger Aero")
            self._cargar_base(self.combo_base.currentText())

    def _cargar_base(self, nombre):
        base = BASES[nombre]
        self.colores = {c: getattr(base, c) for c in CAMPOS}
        self._pintar()

    def _pintar(self):
        for campo, color in self.colores.items():
            b = self.botones[campo]
            b.setText(color)
            b._a, b._b = QColor(color).lighter(140).name(), color
            b.update()

    def _elegir_color(self, campo):
        c = QColorDialog.getColor(QColor(self.colores[campo]), self, campo)
        if c.isValid():
            self.colores[campo] = c.name().upper()
            self._pintar()
            self.lbl_estado.setText("Pendiente de aplicar")

    def _datos(self):
        return {"version": 1, "base": self.combo_base.currentText(),
                "colores": dict(self.colores)}

    def _mostrar_propuesta(self, datos):
        try:
            self.pendiente, tema = paleta_usuario.validar(datos, BASES)
            self.combo_base.setCurrentText(self.pendiente["base"])
            base = BASES[self.pendiente["base"]]
            self.colores = {c: getattr(base, c) for c in CAMPOS}
            self.colores.update(self.pendiente["colores"])
            self._pintar()
            self.lbl_estado.setText("Contraste válido. Pulsa Aplicar.")
        except Exception as exc:
            self.pendiente = None
            self.lbl_estado.setText(str(exc))

    def _proponer(self):
        pedido = self.ed_pedido.text().strip()
        if not pedido or self.run is not None:
            return
        from services.propuestas import proponer_json
        from services.run_context import RunContext
        from utils.workspace import ruta_base
        cfg = {**self.config, "modo_api_codigo": True}
        self.run = activo = RunContext.crear("tema", ruta_base(), cfg)
        self.lbl_estado.setText("Esperando propuesta API…")
        contexto = {"seleccion": self.config.get("tema_interfaz", "Frutiger Aero"),
                    "personalizado": paleta_usuario.cargar()}
        solicitud = pedido + "\nTema actual: " + json.dumps(contexto, ensure_ascii=False)
        esquema = ('{"base":"Frutiger Aero|Aero Dark|Aero Violet","colores":{...}}. '
                   'Usa colores #RRGGBB. Campos válidos: fondo, superficie, texto, tenue, '
                   'acento, sobre_acento, borde. Contraste legible mínimo 4.5:1 entre texto y '
                   'fondo/superficie, tenue y superficie, sobre_acento y acento.')

        def w():
            try:
                datos = proponer_json(activo, solicitud, esquema)
                self.propuesta_ok.emit(datos)
            except Exception as exc:
                self.propuesta_err.emit(str(exc))
            finally:
                self.run = None
        threading.Thread(target=w, daemon=True).start()

    def _aplicar(self):
        try:
            datos = self.pendiente or self._datos()
            paleta_usuario.guardar(datos, self.config.get("tema_interfaz", "Frutiger Aero"), BASES)
            registrar_personalizado()
            self.on_aplicar("Personalizado")
            self.close()
        except Exception as exc:
            QMessageBox.critical(self, "Tema Personalizado", str(exc))

    def _deshacer(self):
        try:
            anterior = paleta_usuario.deshacer()
            registrar_personalizado()
            self.on_aplicar(anterior)
            self.close()
        except Exception as exc:
            QMessageBox.warning(self, "Tema Personalizado", str(exc))
