"""Paneles General / Programas / Chat sobre el motor Frutiger Aero."""

import threading
import time
from pathlib import Path

import numpy as np

from PySide6.QtCore import QEvent, Qt, Signal, QTimer, QSize, QRectF
from PySide6.QtGui import (QCursor, QPainter, QColor, QPixmap, QIcon,
                           QPainterPath, QPen, QTextDocument)
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QComboBox, QSlider, QTextEdit, QTextBrowser, QFrame,
                               QScrollArea, QFileDialog, QMenu, QApplication,
                               QListWidget, QCheckBox, QMessageBox, QSplitter,
                               QSizePolicy, QInputDialog)

from model.config_manager import cargar_configuracion, guardar_configuracion
from view_qt import motor_aero as M
from view_qt.archivos_arrastre import archivos_locales, rutas_mime
from view_qt.panel_agente_qt import PanelAgenteQt


class MedidorNivel(QWidget):
    """Medidor en vivo del nivel de entrada del micrófono."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nivel = 0.0
        self._pico = 0.0
        self.setMinimumHeight(26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Nivel del micrófono")
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._decaer)
        self._timer.start()

    def set_nivel(self, nivel):
        try:
            nivel = max(0.0, min(1.0, float(nivel)))
        except (TypeError, ValueError):
            nivel = 0.0
        self._nivel = nivel
        self._pico = max(nivel, self._pico * 0.92)
        self.update()

    def _decaer(self):
        if self._nivel > 0.0:
            self._nivel = max(0.0, self._nivel * 0.72)
        if self._pico > 0.0:
            self._pico = max(0.0, self._pico * 0.86)
        self.update()

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d2d38"))
        barras = 30
        margen = 4
        ancho_total = max(1, self.width() - margen * 2)
        hueco = 2
        ancho = max(1.0, (ancho_total - hueco * (barras - 1)) / barras)
        alto = max(4, self.height() - margen * 2)
        for i in range(barras):
            fraccion = (i + 1) / barras
            activa = fraccion <= max(self._nivel, self._pico)
            if fraccion > 0.9:
                color = QColor("#eb5757")
            elif fraccion > 0.7:
                color = QColor("#f2c94c")
            else:
                color = QColor("#53d769")
            if not activa:
                color.setAlpha(45)
            x = margen + i * (ancho + hueco)
            altura = alto if activa else max(3, int(alto * 0.18))
            p.fillRect(int(x), self.height() - margen - altura,
                       max(1, int(ancho)), altura, color)
        p.end()


def _titulo(texto):
    return M.titulo_glow(texto)


def _estilizar_combo(combo, tema=None):
    t = tema or M.actual()
    claro = bool(t.get("claro"))
    fondo = "#eaf6ff" if claro else "#10201a"
    texto = "#0e3a5c" if claro else "#eafff0"
    borde = t.get("borde_ext") or ("#8fc8e8" if claro else "#4f8f78")
    acento = t.get("tab") or "#1b86e0"
    qss = (
        f"QAbstractItemView{{background:{fondo};color:{texto};"
        f"border:1px solid {borde};outline:0;padding:2px;"
        f"selection-background-color:{acento};selection-color:#ffffff;}}"
        f"QAbstractItemView::item{{background:{fondo};color:{texto};"
        "min-height:20px;padding:3px 5px;}"
        f"QAbstractItemView::item:selected{{background:{acento};color:#ffffff;}}"
    )
    vista = combo.view()
    if vista is not None:
        vista.setStyleSheet(qss)
        viewport = vista.viewport()
        if viewport is not None:
            viewport.setStyleSheet(f"background:{fondo};color:{texto};")
        popup = vista.window()
        if popup is not None and popup is not combo:
            popup.setStyleSheet(
                f"QFrame{{background:{fondo};border:1px solid {borde};}}"
                f"QAbstractItemView{{background:{fondo};color:{texto};}}")
    combo.setStyleSheet(
        f"QComboBox QAbstractItemView{{background:{fondo};color:{texto};"
        f"selection-background-color:{acento};selection-color:#ffffff;}}")
    return combo


def _combo_elastico(combo, largo=10):
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(int(largo))
    combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    combo.setMinimumWidth(0)
    _estilizar_combo(combo)
    return combo


def _pct_escala(valor):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        v = 1.0
    if v > 2.5:
        v = v / 100.0
    return int(min(2.0, max(0.5, v)) * 100)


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
        for combo in self.findChildren(QComboBox):
            _estilizar_combo(combo, t)
        self.update()


class PanelGeneral(_PanelBase):
    avatar_cambiado = Signal()
    perfil_cambiado = Signal()
    mic_resultado = Signal(str)
    voz_estado = Signal(str)
    escucha_cambiada = Signal(bool)
    probar_activacion = Signal()
    microfono_cambiado = Signal()
    nivel_mic = Signal(float)
    _cache_documental_finalizada = Signal(str)

    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setMinimumWidth(0)
        v = QVBoxLayout(inner)
        v.setContentsMargins(3, 3, 3, 3)
        v.setSpacing(4)
        cfg = cargar_configuracion()
        self.mic_resultado.connect(self._mostrar_mic)
        self.voz_estado.connect(lambda txt: self.lbl_voz_estado.setText(txt))
        self.nivel_mic.connect(self._actualizar_nivel_mic)
        try:
            from services.voice.voice_input import registrar_sink_audio, quitar_sink_audio
            registrar_sink_audio(self._medir_audio)
            self.destroyed.connect(lambda *_: quitar_sink_audio(self._medir_audio))
        except Exception:
            pass

        v.addWidget(_titulo("Perfil activo"))
        card = M.TarjetaCristal()
        cl = QVBoxLayout(card)
        self.combo_perfil = _combo_elastico(QComboBox(), 12)
        self._recargar_perfiles()
        self.combo_perfil.activated.connect(self._cambiar_perfil)
        cl.addWidget(self.combo_perfil)
        grid_perfil = QGridLayout()
        grid_perfil.setSpacing(3)
        b_nuevo = M.BotonGel("Nuevo", t["tab"])
        b_dup = M.BotonGel("Duplicar", t["tab"])
        b_ren = M.BotonGel("Renombrar", t["tab"])
        b_eli = M.BotonGel("Eliminar", "#B94A48", peligro=True)
        b_eli.setObjectName("eli_perfil")
        b_nuevo.clicked.connect(self._nuevo)
        b_dup.clicked.connect(self._duplicar)
        b_ren.clicked.connect(self._renombrar)
        b_eli.clicked.connect(self._eliminar)
        grid_perfil.addWidget(b_nuevo, 0, 0)
        grid_perfil.addWidget(b_dup, 0, 1)
        grid_perfil.addWidget(b_ren, 1, 0)
        grid_perfil.addWidget(b_eli, 1, 1)
        cl.addLayout(grid_perfil)
        v.addWidget(card)

        v.addWidget(_titulo("Avatar"))
        card_av = M.TarjetaCristal()
        cav = QVBoxLayout(card_av)
        self.combo_avatar = _combo_elastico(QComboBox(), 12)
        self._recargar_avatares()
        self.combo_avatar.currentTextChanged.connect(self._avatar)
        cav.addWidget(self.combo_avatar)
        hb_imp = QVBoxLayout()
        b_gif = M.BotonGel("Importar imagen / GIF", t["tab"], alto=24)
        b_dir = M.BotonGel("Importar carpeta", t["tab"], alto=24)
        b_gif.clicked.connect(lambda: self._importar_avatar(False))
        b_dir.clicked.connect(lambda: self._importar_avatar(True))
        hb_imp.addWidget(b_gif)
        hb_imp.addWidget(b_dir)
        cav.addLayout(hb_imp)
        cav.addWidget(QLabel("Tamaño del avatar"))
        self.slider_avatar = QSlider(Qt.Horizontal)
        self.slider_avatar.setRange(50, 200)
        self.slider_avatar.setValue(_pct_escala(cfg.get("avatar_escala", 1.0)))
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
        col_sexo_ia = QVBoxLayout()
        col_sexo_ia.setSpacing(2)
        col_sexo_ia.addWidget(QLabel("Género de la IA"))
        self.combo_sexo_ia = _combo_elastico(QComboBox(), 8)
        self.combo_sexo_ia.addItems(["Femenino", "Masculino"])
        self.combo_sexo_ia.setCurrentText(cfg.get("sexo_ia", "Femenino"))
        col_sexo_ia.addWidget(self.combo_sexo_ia)
        col_sexo_user = QVBoxLayout()
        col_sexo_user.setSpacing(2)
        col_sexo_user.addWidget(QLabel("Tu género"))
        self.combo_sexo_user = _combo_elastico(QComboBox(), 8)
        self.combo_sexo_user.addItems(["Masculino", "Femenino"])
        self.combo_sexo_user.setCurrentText(cfg.get("sexo_usuario", "Masculino"))
        col_sexo_user.addWidget(self.combo_sexo_user)
        hb2.addLayout(col_sexo_ia)
        hb2.addLayout(col_sexo_user)
        v.addLayout(hb2)

        v.addWidget(_titulo("Personalidad"))
        card_p = M.TarjetaCristal()
        cp = QVBoxLayout(card_p)
        self.ed_personalidad = QTextEdit(cfg.get("personalidad", ""))
        self.ed_personalidad.setFixedHeight(64)
        cp.addWidget(self.ed_personalidad)
        v.addWidget(card_p)
        b_guardar = M.BotonGel("Guardar y aplicar", t["tab"])
        b_guardar.clicked.connect(self._guardar_identidad)

        adv = M.TarjetaCristal()
        av = QVBoxLayout(adv)
        av.addWidget(_titulo("Voz de la IA"))
        self.combo_voz = _combo_elastico(QComboBox(), 10)
        self._voces_listas = False
        self.combo_voz.addItem(cfg.get("voz_tts", "default"))
        av.addWidget(self.combo_voz)
        hb_voz = QHBoxLayout()
        b_av = M.BotonGel("Actualizar", t["tab"], alto=24)
        b_rv = M.BotonGel("Reparar", t["tab"], alto=24)
        b_av.clicked.connect(self._actualizar_voces)
        b_rv.clicked.connect(self._reparar_voces)
        hb_voz.addWidget(b_av)
        hb_voz.addWidget(b_rv)
        av.addLayout(hb_voz)
        self.lbl_voz_estado = QLabel("")
        self.lbl_voz_estado.setWordWrap(True)
        av.addWidget(self.lbl_voz_estado)
        for lbl, clave, mn, mx in (("Velocidad", "voz_velocidad", 50, 200),
                                   ("Tono", "voz_tono", -6, 6),
                                   ("Dinamismo", "voz_dinamismo", 0, 150)):
            av.addWidget(QLabel(lbl))
            s = QSlider(Qt.Horizontal)
            s.setRange(mn, mx)
            s.setObjectName(clave)
            av.addWidget(s)
            setattr(self, "sl_" + clave, s)
        self.sl_voz_velocidad.setValue(int(float(cfg.get("voz_velocidad", 1.0)) * 100))
        self.sl_voz_tono.setValue(int(cfg.get("voz_tono", 0)))
        self.sl_voz_dinamismo.setValue(int(float(cfg.get("voz_dinamismo", 1.0)) * 100))
        b_pv = M.BotonGel("Probar voz", t["tab"], alto=24)
        b_pv.clicked.connect(self._probar_voz)
        av.addWidget(b_pv)

        av.addWidget(_titulo("Escucha continua"))
        self.ck_escucha = QCheckBox("Escucha continua")
        self.ck_escucha.setChecked(bool(cfg.get("escucha_continua_activa", False)))
        self.ck_escucha.toggled.connect(self.escucha_cambiada)
        av.addWidget(self.ck_escucha)
        ayuda_escucha = QLabel('Di "Zerai" + tu mensaje para activarla.')
        ayuda_escucha.setWordWrap(True)
        ayuda_escucha.setMinimumWidth(0)
        av.addWidget(ayuda_escucha)
        self.combo_sens = _combo_elastico(QComboBox(), 6)
        self.combo_sens.addItems(["Baja", "Media", "Alta"])
        self.combo_sens.setCurrentText(cfg.get("sensibilidad_wake", "Media"))
        av.addWidget(self.combo_sens)
        self.ed_palabra = QLineEdit(cfg.get("palabra_activacion", ""))
        self.ed_palabra.setPlaceholderText("Palabra de activación (vacío = nombre IA)")
        av.addWidget(self.ed_palabra)

        av.addWidget(_titulo("Micrófono"))
        hb_mic = QHBoxLayout()
        self.combo_mic = _combo_elastico(QComboBox(), 10)
        self._mics_listos = False
        self._mapa_mics = {"Predeterminado del sistema": None}
        self.combo_mic.addItem(cfg.get("microfono_nombre") or "Predeterminado del sistema")
        b_am = M.BotonGel("Actualizar", t["tab"], alto=24)
        b_am.clicked.connect(self._recargar_mics)
        hb_mic.addWidget(self.combo_mic, 1)
        hb_mic.addWidget(b_am)
        av.addLayout(hb_mic)
        self.combo_mic.currentTextChanged.connect(self._microfono_cambiado)
        av.addWidget(QLabel("Nivel de entrada"))
        self.medidor_mic = MedidorNivel()
        av.addWidget(self.medidor_mic)
        self.lbl_mic_estado = QLabel("Micrófono inactivo.")
        self.lbl_mic_estado.setWordWrap(True)
        av.addWidget(self.lbl_mic_estado)
        self._recargar_mics()
        b_pm = M.BotonGel("Probar micrófono", t["tab"], alto=24)
        b_pm.clicked.connect(self._probar_mic)
        b_pvz = M.BotonGel("Configurar mi voz", t["tab"], alto=24)
        b_pvz.clicked.connect(self._perfil_voz)
        b_pa = M.BotonGel("Probar activación", t["tab"], alto=24)
        b_pa.clicked.connect(self.probar_activacion)
        av.addWidget(b_pm)
        av.addWidget(b_pvz)
        av.addWidget(b_pa)

        av.addWidget(_titulo("Carpeta de trabajo"))
        hb_c = QHBoxLayout()
        self.ed_carpeta = QLineEdit(cfg.get("ruta_archivos", ""))
        b_ex = M.BotonGel("Examinar...", t["tab"], alto=24)
        b_ex.clicked.connect(self._examinar_carpeta)
        hb_c.addWidget(self.ed_carpeta, 1)
        hb_c.addWidget(b_ex)
        av.addLayout(hb_c)

        av.addWidget(_titulo("Mensajes"))
        self.ed_msg_exito = QLineEdit(cfg.get("mensaje_exito", "¡Listo!"))
        self.ed_msg_bateria = QLineEdit(cfg.get("mensaje_bateria", ""))
        self.ed_msg_record = QLineEdit(cfg.get("mensaje_recordatorio", ""))
        for w in (self.ed_msg_exito, self.ed_msg_bateria, self.ed_msg_record):
            av.addWidget(w)

        av.addWidget(_titulo("Vocabulario"))
        self.lista_vocab = QListWidget()
        self.lista_vocab.setMinimumHeight(72)
        self.lista_vocab.setMaximumHeight(110)
        self.lista_vocab.setToolTip("Términos que Zerai reconoce y corrige al dictar")
        self._recargar_vocab()
        av.addWidget(self.lista_vocab)
        av.addWidget(QLabel("Nuevo término"))
        hb_v = QHBoxLayout()
        self.ed_vocab = QLineEdit()
        self.ed_vocab.setPlaceholderText("Palabra o término para agregar")
        b_va = M.BotonGel("Agregar término", t["tab"], alto=24)
        b_va.clicked.connect(self._vocab_add)
        b_vd = M.BotonGel("Eliminar término", "#B94A48", alto=24, peligro=True)
        b_vd.clicked.connect(self._vocab_del)
        b_vd.setToolTip("Elimina el término seleccionado de Vocabulario")
        hb_v.addWidget(self.ed_vocab, 1)
        hb_v.addWidget(b_va)
        hb_v.addWidget(b_vd)
        av.addLayout(hb_v)

        av.addWidget(_titulo("Memoria personal"))
        b_md = M.BotonGel("Eliminar memoria seleccionada", "#B94A48",
                          alto=24, peligro=True)
        b_md.clicked.connect(self._mem_del)
        b_md.setToolTip("Elimina la entrada seleccionada de Memoria personal")
        av.addWidget(b_md)
        self.lista_mem = QListWidget()
        self.lista_mem.setMinimumHeight(120)
        self.lista_mem.setMaximumHeight(170)
        self.lista_mem.setToolTip("Datos que Zerai recuerda entre conversaciones")
        self._recargar_mem()
        av.addWidget(self.lista_mem)
        av.addWidget(QLabel("Nueva memoria"))
        hb_m = QVBoxLayout()
        lbl_k = QLabel("Clave (ej. gustos)")
        lbl_k.setWordWrap(True)
        lbl_k.setMinimumWidth(0)
        hb_m.addWidget(lbl_k)
        self.ed_mem_k = QLineEdit()
        self.ed_mem_k.setPlaceholderText("Ej. gustos")
        hb_m.addWidget(self.ed_mem_k)
        lbl_v = QLabel("Valor (ej. le gusta el diseño)")
        lbl_v.setWordWrap(True)
        lbl_v.setMinimumWidth(0)
        hb_m.addWidget(lbl_v)
        self.ed_mem_v = QLineEdit()
        self.ed_mem_v.setPlaceholderText("Ej. le gusta el diseño")
        hb_m.addWidget(self.ed_mem_v)
        b_ma = M.BotonGel("Agregar dato", t["tab"], alto=24)
        b_ma.clicked.connect(self._mem_add)
        av.addLayout(hb_m)
        av.addWidget(b_ma)
        v.addWidget(adv)

        v.addWidget(b_guardar)
        self.btn_borrar_cache = M.BotonGel("Borrar cache", t["tab"])
        self.btn_borrar_cache.setToolTip("Elimina los archivos temporales de documentos. Conserva las entregas y los chats.")
        self.btn_borrar_cache.clicked.connect(self._borrar_cache_documental)
        v.addWidget(self.btn_borrar_cache)
        self.lbl_cache_documental = QLabel()
        self.lbl_cache_documental.setWordWrap(True)
        self.lbl_cache_documental.hide()
        v.addWidget(self.lbl_cache_documental)
        self._cache_documental_finalizada.connect(self._mostrar_resultado_cache)
        v.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll)

    def _borrar_cache_documental(self):
        self.btn_borrar_cache.setEnabled(False)
        dialogo = QMessageBox(
            QMessageBox.Question, "Borrar cache",
            "¿Eliminar los archivos temporales de documentos? Las entregas, originales e historiales se conservan.",
            QMessageBox.Yes | QMessageBox.No, self)
        dialogo.setDefaultButton(QMessageBox.No)
        dialogo.setAttribute(Qt.WA_DeleteOnClose)
        dialogo.finished.connect(self._confirmar_borrado_cache)
        dialogo.open()

    def _confirmar_borrado_cache(self, resultado):
        if resultado != QMessageBox.Yes.value:
            self.btn_borrar_cache.setEnabled(True)
            return

        self.lbl_cache_documental.setText("Borrando la caché documental…")
        self.lbl_cache_documental.show()

        def limpiar():
            try:
                from services.pdf_sesion import borrar_cache
                mensaje = "Caché documental eliminada." if borrar_cache() else "La caché documental ya está vacía."
            except (ValueError, OSError) as exc:
                mensaje = f"No se pudo borrar la caché. {exc}"
            self._cache_documental_finalizada.emit(mensaje)

        threading.Thread(target=limpiar, daemon=True).start()

    def _mostrar_resultado_cache(self, mensaje):
        self.lbl_cache_documental.setText(mensaje)
        self.btn_borrar_cache.setEnabled(True)

    def showEvent(self, e):
        super().showEvent(e)
        if not self._voces_listas:
            self._recargar_voces()

    def _recargar_perfiles(self):
        from model.config_manager import listar_perfiles, obtener_perfil_activo
        self.combo_perfil.blockSignals(True)
        self.combo_perfil.clear()
        try:
            self.combo_perfil.addItems(listar_perfiles())
        except Exception:
            self.combo_perfil.addItem("default")
        activo = obtener_perfil_activo()
        indice = self.combo_perfil.findText(activo)
        if indice >= 0:
            self.combo_perfil.setCurrentIndex(indice)
        self.combo_perfil.blockSignals(False)

    def _cargar_campos(self, cfg=None):
        cfg = cfg or cargar_configuracion()
        self.ed_ia.setText(cfg.get("nombre_ia", "Zerai"))
        self.ed_user.setText(cfg.get("nombre_usuario", ""))
        self.combo_sexo_ia.setCurrentText(cfg.get("sexo_ia", "Femenino"))
        self.combo_sexo_user.setCurrentText(cfg.get("sexo_usuario", "Masculino"))
        self.ed_personalidad.setPlainText(cfg.get("personalidad", ""))
        self.ed_carpeta.setText(cfg.get("ruta_archivos", ""))
        self.ed_msg_exito.setText(cfg.get("mensaje_exito", "\u00a1Listo!"))
        self.ed_msg_bateria.setText(cfg.get("mensaje_bateria", ""))
        self.ed_msg_record.setText(cfg.get("mensaje_recordatorio", ""))
        self.ed_palabra.setText(cfg.get("palabra_activacion", ""))
        self.combo_sens.setCurrentText(cfg.get("sensibilidad_wake", "Media"))
        self.ck_escucha.blockSignals(True)
        self.ck_escucha.setChecked(bool(cfg.get("escucha_continua_activa", False)))
        self.ck_escucha.blockSignals(False)
        self.combo_voz.blockSignals(True)
        voz = str(cfg.get("voz_tts", "default"))
        if self.combo_voz.findText(voz) < 0:
            self.combo_voz.addItem(voz)
        self.combo_voz.setCurrentText(voz)
        self.combo_voz.blockSignals(False)
        self.sl_voz_velocidad.blockSignals(True)
        self.sl_voz_tono.blockSignals(True)
        self.sl_voz_dinamismo.blockSignals(True)
        self.sl_voz_velocidad.setValue(int(float(cfg.get("voz_velocidad", 1.0)) * 100))
        self.sl_voz_tono.setValue(int(cfg.get("voz_tono", 0)))
        self.sl_voz_dinamismo.setValue(int(float(cfg.get("voz_dinamismo", 1.0)) * 100))
        self.sl_voz_velocidad.blockSignals(False)
        self.sl_voz_tono.blockSignals(False)
        self.sl_voz_dinamismo.blockSignals(False)
        self.slider_avatar.blockSignals(True)
        self.slider_avatar.setValue(_pct_escala(cfg.get("avatar_escala", 1.0)))
        self.slider_avatar.blockSignals(False)
        self.combo_avatar.blockSignals(True)
        self._recargar_avatares()
        self.combo_avatar.blockSignals(False)
        if getattr(self, "_mics_listos", False):
            self._recargar_mics()
        else:
            self.combo_mic.blockSignals(True)
            mic = str(cfg.get("microfono_nombre") or "Predeterminado del sistema")
            if self.combo_mic.findText(mic) < 0:
                self.combo_mic.addItem(mic)
            self.combo_mic.setCurrentText(mic)
            self.combo_mic.blockSignals(False)
        self._recargar_vocab()
        self._recargar_mem()

    def _cambiar_perfil(self, indice):
        from model.config_manager import (cargar_configuracion,
                                          establecer_perfil_activo,
                                          obtener_perfil_activo)
        nombre = self.combo_perfil.itemText(indice).strip()
        if not nombre or nombre == obtener_perfil_activo():
            return
        self._guardar_identidad()
        establecer_perfil_activo(nombre)
        self._cargar_campos(cargar_configuracion(nombre))
        self.perfil_cambiado.emit()

    def _recargar_avatares(self):
        from model.avatar_assets import datos_avatar
        from view_qt.avatar_qt import directorios_avatares
        nombres = set()
        for raiz in directorios_avatares():
            if raiz.is_dir():
                for carpeta in raiz.iterdir():
                    try:
                        if datos_avatar(carpeta):
                            nombres.add(carpeta.name)
                    except (OSError, ValueError):
                        continue
        self.combo_avatar.blockSignals(True)
        self.combo_avatar.clear()
        self.combo_avatar.addItems(sorted(nombres, key=str.casefold))
        self.combo_avatar.setCurrentText(cargar_configuracion().get("avatar_activo", "Zerai_Mini"))
        self.combo_avatar.blockSignals(False)

    def _nuevo(self):
        from model.config_manager import (cargar_configuracion, crear_perfil,
                                          establecer_perfil_activo,
                                          nombre_perfil_unico)
        self._guardar_identidad()
        nombre = nombre_perfil_unico("perfil")
        crear_perfil(nombre)
        establecer_perfil_activo(nombre)
        self._recargar_perfiles()
        self._cargar_campos(cargar_configuracion(nombre))
        self.perfil_cambiado.emit()

    def _duplicar(self):
        from model.config_manager import (cargar_configuracion, crear_perfil,
                                          establecer_perfil_activo,
                                          nombre_perfil_unico,
                                          obtener_perfil_activo)
        actual = obtener_perfil_activo()
        self._guardar_identidad()
        nombre = nombre_perfil_unico(f"{actual}_copia")
        crear_perfil(nombre, cargar_configuracion(actual))
        establecer_perfil_activo(nombre)
        self._recargar_perfiles()
        self._cargar_campos(cargar_configuracion(nombre))
        self.perfil_cambiado.emit()

    def _renombrar(self):
        from model.config_manager import (cargar_configuracion,
                                          obtener_perfil_activo,
                                          renombrar_perfil)
        actual = obtener_perfil_activo()
        nuevo, aceptar = QInputDialog.getText(
            self, "Renombrar perfil", "Nuevo nombre:", text=actual)
        if not aceptar:
            return
        self._guardar_identidad()
        try:
            nuevo = renombrar_perfil(actual, nuevo)
        except Exception as exc:
            QMessageBox.warning(self, "Renombrar perfil", str(exc))
            return
        self._recargar_perfiles()
        self._cargar_campos(cargar_configuracion(nuevo))
        self.perfil_cambiado.emit()

    def _eliminar(self):
        from model.config_manager import cargar_configuracion, eliminar_perfil
        try:
            self._guardar_identidad()
            eliminar_perfil(self.combo_perfil.currentText())
        except Exception:
            pass
        self._recargar_perfiles()
        self._cargar_campos(cargar_configuracion())
        self.perfil_cambiado.emit()

    def _avatar(self, nombre):
        cfg = cargar_configuracion()
        cfg["avatar_activo"] = nombre
        guardar_configuracion(cfg)
        self.avatar_cambiado.emit()

    def _escala_avatar(self, val):
        cfg = cargar_configuracion()
        cfg["avatar_escala"] = round(val / 100.0, 2)
        guardar_configuracion(cfg)
        self.avatar_cambiado.emit()

    def _guardar_identidad(self):
        cfg = cargar_configuracion()
        cfg["nombre_ia"] = self.ed_ia.text()
        cfg["nombre_usuario"] = self.ed_user.text()
        cfg["sexo_ia"] = self.combo_sexo_ia.currentText()
        cfg["sexo_usuario"] = self.combo_sexo_user.currentText()
        cfg["personalidad"] = self.ed_personalidad.toPlainText()
        cfg["voz_tts"] = self.combo_voz.currentText()
        cfg["voz_velocidad"] = self.sl_voz_velocidad.value() / 100.0
        cfg["voz_tono"] = self.sl_voz_tono.value()
        cfg["voz_dinamismo"] = self.sl_voz_dinamismo.value() / 100.0
        cfg["escucha_continua_activa"] = self.ck_escucha.isChecked()
        cfg["sensibilidad_wake"] = self.combo_sens.currentText()
        cfg["palabra_activacion"] = self.ed_palabra.text()
        nombre_mic = self.combo_mic.currentText()
        if nombre_mic == "Predeterminado del sistema":
            cfg["microfono_nombre"] = ""
            cfg["microfono_dispositivo"] = None
        else:
            cfg["microfono_nombre"] = nombre_mic
            cfg["microfono_dispositivo"] = getattr(self, "_mapa_mics", {}).get(nombre_mic)
        cfg["ruta_archivos"] = self.ed_carpeta.text()
        cfg["mensaje_exito"] = self.ed_msg_exito.text()
        cfg["mensaje_bateria"] = self.ed_msg_bateria.text()
        cfg["mensaje_recordatorio"] = self.ed_msg_record.text()
        guardar_configuracion(cfg)

    def _recargar_voces(self):
        self.combo_voz.clear()
        try:
            from services.voice.voice_output import listar_voces_disponibles
            voces = listar_voces_disponibles()
        except Exception:
            voces = []
        self.combo_voz.addItems(voces or ["default"])
        self.combo_voz.setCurrentText(cargar_configuracion().get("voz_tts", "default"))
        self._voces_listas = True

    def _actualizar_voces(self):
        self._recargar_voces()
        self.voz_estado.emit(f"{self.combo_voz.count()} voz/voz detectadas")

    def _reparar_voces(self):
        def w():
            try:
                from services.voice.voice_output import asegurar_piper_y_voz_default, reparar_voces_incompletas
                ok = asegurar_piper_y_voz_default(lambda msg: self.voz_estado.emit(msg))
                res = reparar_voces_incompletas(lambda msg: self.voz_estado.emit(msg))
                self.voz_estado.emit(
                    "Motor y voz listos" if ok else "No se pudo preparar la voz")
                if res:
                    self.voz_estado.emit("Reparadas: " + ", ".join(res))
                self.voz_estado.emit("Listo")
            except Exception as exc:
                self.voz_estado.emit(f"Error al reparar: {exc}")
        import threading
        threading.Thread(target=w, daemon=True).start()

    def _recargar_mics(self):
        cfg = cargar_configuracion()
        self.combo_mic.blockSignals(True)
        self.combo_mic.clear()
        self._mapa_mics = {"Predeterminado del sistema": None}
        try:
            from services.voice.voice_input import listar_microfonos
            mics = listar_microfonos()
        except Exception:
            mics = []
        for m in mics or []:
            nombre = str(m.get("nombre", "")).strip()
            if nombre and nombre not in self._mapa_mics:
                self._mapa_mics[nombre] = m.get("indice")
        self.combo_mic.addItems(list(self._mapa_mics))
        guardado = str(cfg.get("microfono_nombre") or "").strip()
        if guardado and guardado in self._mapa_mics:
            self.combo_mic.setCurrentText(guardado)
        elif not guardado:
            self.combo_mic.setCurrentIndex(0)
        else:
            # El dispositivo guardado ya no existe o era WDM-KS (inutilizable).
            # Migrar a la primera entrada real en vez de caer en silencio.
            nombres = list(self._mapa_mics)
            elegido = 0
            for i, nombre in enumerate(nombres[1:], 1):
                bajo = nombre.lower()
                if not any(x in bajo for x in
                           ("asignador de sonido", "stereo mix", "mezcla est",
                            "loopback", "voicemeeter out", "what u hear")):
                    elegido = i
                    break
            self.combo_mic.setCurrentIndex(elegido)
            cfg["microfono_nombre"] = self.combo_mic.currentText()
            cfg["microfono_dispositivo"] = self._mapa_mics.get(
                self.combo_mic.currentText())
            guardar_configuracion(cfg)
        self.combo_mic.blockSignals(False)
        self._mics_listos = True

    def _probar_voz(self):
        self._guardar_identidad()
        cfg = cargar_configuracion()
        def w():
            try:
                from services.voice.voice_output import hablar
                hablar("Hola, soy Zerai. Esta es una prueba de voz.",
                       cfg.get("voz_tts"), float(cfg.get("voz_velocidad", 1.0)),
                       float(cfg.get("voz_tono", 0)), float(cfg.get("voz_dinamismo", 1.0)))
            except Exception as exc:
                self.voz_estado.emit(f"Error de voz: {exc}")
        import threading
        threading.Thread(target=w, daemon=True).start()

    def _actualizar_nivel_mic(self, nivel):
        if hasattr(self, "medidor_mic"):
            self.medidor_mic.set_nivel(nivel)

    def _medir_audio(self, chunk):
        try:
            audio = np.asarray(chunk, dtype="float32").flatten()
            if audio.size == 0:
                return
            rms = float(np.sqrt(np.mean(np.square(audio))))
        except Exception:
            return
        ahora = time.monotonic()
        if ahora - getattr(self, "_ultimo_nivel_mic", 0.0) < 0.05:
            return
        self._ultimo_nivel_mic = ahora
        self.nivel_mic.emit(min(1.0, (rms / 0.08) ** 0.5))

    def _microfono_cambiado(self, _nombre=""):
        if not getattr(self, "_mics_listos", False):
            return
        self._guardar_identidad()
        self.lbl_mic_estado.setText("Micrófono guardado; listo para probar.")
        self.microfono_cambiado.emit()

    def mostrar_estado_mic(self, texto):
        try:
            self.lbl_mic_estado.setText(str(texto or ""))
        except Exception:
            pass

    def _perfil_voz(self):
        if getattr(self, "_probando_mic", False):
            return
        self._guardar_identidad()
        self._probando_mic = True
        self.lbl_mic_estado.setText("Grabando muestra de voz durante 6 s...")

        def w():
            try:
                from services.voice import voice_input as vi
                try:
                    vi.reiniciar_microfono()
                except Exception:
                    pass
                from services.voice.voice_input import enrolar_voz_usuario
                ok = enrolar_voz_usuario(6.0)
                self.mic_resultado.emit(
                    "Perfil de voz guardado" if ok else "No se pudo guardar el perfil")
            except Exception as exc:
                self.mic_resultado.emit(f"Error de perfil de voz: {exc}")
            finally:
                self._probando_mic = False
        import threading
        threading.Thread(target=w, daemon=True).start()

    def _probar_mic(self):
        if getattr(self, "_probando_mic", False):
            return
        self._guardar_identidad()
        self._probando_mic = True
        self.lbl_mic_estado.setText("Grabando 4 s. Habla ahora para ver el nivel...")

        def w():
            try:
                from services.voice import voice_input as vi
                try:
                    vi.reiniciar_microfono()
                except Exception:
                    pass
                vi.iniciar_grabacion()
                time.sleep(4)
                audio = vi.detener_grabacion()
                if getattr(audio, "size", 0) == 0:
                    self.mic_resultado.emit(
                        "No se capturó audio. Revisa el micrófono seleccionado y el nivel.")
                    return
                pico = float(np.abs(audio).max())
                rms = float(np.sqrt(np.mean(np.square(audio))))
                if pico < 0.001:
                    self.mic_resultado.emit(
                        f"Audio capturado: {len(audio) / 16000:.1f} s, pero "
                        f"pico {pico:.3f} / RMS {rms:.3f}: silencio digital. "
                        "Revisa el mute físico/tecla del micrófono, la privacidad "
                        "de Windows o, si usas WO Mic, que el celular esté conectado "
                        "y transmitiendo. También prueba otro dispositivo de entrada.")
                    return
                res = vi.procesar_audio(audio)
                texto = (res or {}).get("texto", "")
                self.mic_resultado.emit(
                    f"Audio capturado: {len(audio) / 16000:.1f} s · "
                    f"pico {pico:.2f} · RMS {rms:.3f}. "
                    + (texto or "(sin transcripción)"))
            except Exception as exc:
                self.mic_resultado.emit(f"Error de micrófono: {exc}")
            finally:
                self._probando_mic = False
        import threading
        threading.Thread(target=w, daemon=True).start()

    def _mostrar_mic(self, texto):
        self.mostrar_estado_mic(texto)

    def _importar_avatar(self, carpeta):
        from model.avatar_assets import importar_avatar
        from view_qt.avatar_qt import directorios_avatares
        base, _ = directorios_avatares()
        if carpeta:
            origen = QFileDialog.getExistingDirectory(self, "Carpeta del avatar")
        else:
            origen, _ = QFileDialog.getOpenFileName(
                self, "Imagen del avatar", "", "Imágenes (*.gif *.png *.jpg *.jpeg *.webp *.bmp)")
        if not origen:
            return
        try:
            nombre = importar_avatar(Path(origen), base)
        except Exception as exc:
            QMessageBox.critical(self, "Importar avatar", str(exc))
            return
        cfg = cargar_configuracion()
        cfg["avatar_activo"] = nombre
        guardar_configuracion(cfg)
        self._recargar_avatares()
        self.avatar_cambiado.emit()

    def _examinar_carpeta(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de trabajo")
        if d:
            self.ed_carpeta.setText(d)

    def _recargar_vocab(self):
        self.lista_vocab.clear()
        self.lista_vocab.addItems(cargar_configuracion().get("vocabulario_extra", []) or [])

    def _vocab_add(self):
        w = self.ed_vocab.text().strip()
        if not w:
            return
        cfg = cargar_configuracion()
        lst = cfg.get("vocabulario_extra", []) or []
        if w not in lst:
            lst.append(w)
        cfg["vocabulario_extra"] = lst
        guardar_configuracion(cfg)
        self.ed_vocab.clear()
        self._recargar_vocab()

    def _vocab_del(self):
        it = self.lista_vocab.currentItem()
        if it is None:
            seleccion = self.lista_vocab.selectedItems()
            it = seleccion[0] if seleccion else None
        if it is None:
            QMessageBox.information(
                self, "Vocabulario",
                "Selecciona primero un t?rmino de la lista de Vocabulario.")
            return
        cfg = cargar_configuracion()
        lst = cfg.get("vocabulario_extra", []) or []
        if it.text() in lst:
            lst.remove(it.text())
        cfg["vocabulario_extra"] = lst
        guardar_configuracion(cfg)
        self._recargar_vocab()

    def _recargar_mem(self):
        self.lista_mem.clear()
        try:
            from model.memory_manager import cargar_memoria
            for k, v in (cargar_memoria() or {}).items():
                self.lista_mem.addItem(f"{k}: {v}")
        except Exception:
            pass

    def _mem_add(self):
        k, v = self.ed_mem_k.text().strip(), self.ed_mem_v.text().strip()
        if not k:
            return
        try:
            from model.memory_manager import agregar_nota
            agregar_nota(k, v)
        except Exception:
            pass
        self.ed_mem_k.clear(); self.ed_mem_v.clear()
        self._recargar_mem()

    def _mem_del(self):
        it = self.lista_mem.currentItem()
        if it is None:
            seleccion = self.lista_mem.selectedItems()
            it = seleccion[0] if seleccion else None
        if it is None:
            QMessageBox.information(
                self, "Memoria personal",
                "Selecciona primero una entrada de Memoria personal.")
            return
        k = it.text().split(":", 1)[0].strip()
        try:
            from model.memory_manager import eliminar_nota
            eliminar_nota(k)
        except Exception:
            pass
        self._recargar_mem()


class PanelProgramas(_PanelBase):
    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(4)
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
        self.lbl_error = QLabel("")
        self.lbl_error.setStyleSheet("color:#c0392b;")
        lay.addWidget(self.lbl_error)
        lay.addWidget(_titulo("Programas configurados"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cont = QWidget()
        self.lista = QVBoxLayout(cont)
        self.lista.setContentsMargins(3, 3, 3, 3)
        scroll.setWidget(cont)
        lay.addWidget(scroll, 1)
        self._refrescar()

    def _examinar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Ejecutable", "", "Ejecutables (*.exe *.lnk)")
        if ruta:
            self.ed_ruta.setText(ruta)

    def _agregar(self):
        import os
        alias = self.ed_alias.text().strip().lower()
        ruta = self.ed_ruta.text().strip()
        if not ruta:
            self.lbl_error.setText("Indica la ruta del ejecutable.")
            return
        if not alias:
            alias = Path(ruta).stem.lower()
            self.ed_alias.setText(alias)
        if not os.path.exists(ruta):
            self.lbl_error.setText(f"La ruta no existe: {ruta}")
            return
        self.lbl_error.setText("")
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
        programas = cfg.get("programas") or {}
        if not programas:
            vac = QLabel("Aún no has agregado ningún programa.")
            self.lista.addWidget(vac)
            self.lista.addStretch(1)
            return
        for alias in sorted(programas):
            fila = QWidget()
            fila.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            h = QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            col = QVBoxLayout()
            col.setSpacing(2)
            alias_lbl = QLabel(alias)
            alias_lbl.setTextFormat(Qt.PlainText)
            alias_lbl.setWordWrap(True)
            col.addWidget(alias_lbl)
            ruta_lbl = QLabel(programas[alias])
            ruta_lbl.setTextFormat(Qt.PlainText)
            ruta_lbl.setWordWrap(True)
            ruta_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            ruta_lbl.setToolTip(programas[alias])
            ruta_lbl.setStyleSheet("font-size:10px;")
            ruta_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            col.addWidget(ruta_lbl)
            h.addLayout(col, 1)
            b = M.BotonGel("Eliminar", "#B94A48", alto=24, peligro=True)
            b.setObjectName("eli_prog")
            b.clicked.connect(lambda _=False, a=alias: self._eliminar(a))
            h.addWidget(b, 0, Qt.AlignTop | Qt.AlignRight)
            self.lista.addWidget(fila)
        self.lista.addStretch(1)

    def _eliminar(self, alias):
        cfg = cargar_configuracion()
        (cfg.get("programas") or {}).pop(alias, None)
        guardar_configuracion(cfg)
        self._refrescar()


_COLOR_FONDO_CHAT = "#2a2a2c"
_COLOR_BURBUJA_IA = "#333333"
_COLOR_BURBUJA_USUARIO = "#4a4a4a"
_COLOR_BORDE_AVATAR = "#3d3d3d"
_COLOR_TEXTO_CHAT = "#f2f2f2"
_COLOR_SEPARADOR = "#9a9a9a"


class AvatarPerfil(QWidget):
    """Icono de Zerai como foto de perfil circular con borde gris oscuro."""

    def __init__(self, ruta=None, tam=34, color_borde=_COLOR_BORDE_AVATAR, parent=None):
        super().__init__(parent)
        self._ruta = ruta
        self._tam = int(tam)
        self._color_borde = color_borde
        self._cache = None
        self._cache_clave = None
        self.setFixedSize(self._tam, self._tam)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet("background:transparent;")

    def set_ruta(self, ruta):
        if ruta == self._ruta:
            return
        self._ruta = ruta
        self._cache = None
        self.update()

    def _pixmap(self):
        dpr = max(1.0, float(self.devicePixelRatioF() or 1.0))
        clave = (str(self._ruta or ""), dpr, self._tam)
        if self._cache is not None and self._cache_clave == clave:
            return self._cache
        px = max(1, int(round(self._tam * dpr)))
        icono = QIcon(str(self._ruta)) if self._ruta else QIcon()
        if icono.isNull():
            from model.avatar_assets import icono_avatar
            icono = QIcon(str(icono_avatar(None)))
        imagen = icono.pixmap(QSize(px, px)).toImage()
        imagen.setDevicePixelRatio(1.0)
        fuente = QPixmap.fromImage(imagen)
        destino = QPixmap(px, px)
        destino.setDevicePixelRatio(dpr)
        destino.fill(Qt.transparent)
        p = QPainter(destino)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        margen = 1.0
        circulo = QRectF(margen, margen, self._tam - margen * 2, self._tam - margen * 2)
        clip = QPainterPath()
        clip.addEllipse(circulo)
        p.setClipPath(clip)
        if not fuente.isNull():
            lado = min(fuente.width(), fuente.height())
            recorte = QRectF((fuente.width() - lado) / 2.0,
                             (fuente.height() - lado) / 2.0, lado, lado)
            p.drawPixmap(circulo, fuente, recorte)
        p.setClipping(False)
        anillo = 2.0
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(self._color_borde), anillo))
        p.drawEllipse(circulo.adjusted(anillo / 2, anillo / 2,
                                       -anillo / 2, -anillo / 2))
        p.end()
        self._cache = destino
        self._cache_clave = clave
        return destino

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pixmap())
        p.end()


class BurbujaChat(QWidget):
    """Burbuja redondeada con colita; el texto conserva el formato actual."""

    def __init__(self, html, autor="ia", parent=None):
        super().__init__(parent)
        self._autor = autor
        self._html = html
        self._tail = 7
        self._pad_h = 10
        self._pad_v = 7
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet("background:transparent;")
        self._margen_izq = self._pad_h + (self._tail if autor == "ia" else 0)
        self._margen_der = self._pad_h + (self._tail if autor != "ia" else 0)
        self._texto = QLabel(self)
        self._texto.setTextFormat(Qt.RichText)
        self._texto.setWordWrap(True)
        self._texto.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._texto.setStyleSheet(
            f"background:transparent;color:{_COLOR_TEXTO_CHAT};border:none;"
            "padding:0px;margin:0px;")
        self._texto.setMargin(0)
        self._texto.setText(html)
        self._texto.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._doc = QTextDocument()
        self._doc.setDocumentMargin(0)
        self._doc.setHtml(html)
        self._plano = self._doc.toPlainText()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(self._margen_izq, self._pad_v,
                                        self._margen_der, self._pad_v)
        self._layout.setSpacing(0)
        self._layout.addWidget(self._texto)
        self.ajustar(280)

    def ajustar(self, ancho_max):
        ancho_max = max(120, int(ancho_max) - self._margen_izq - self._margen_der)
        self._texto.ensurePolished()
        doc = self._doc
        doc.setDefaultFont(self._texto.font())
        doc.setTextWidth(-1)
        ideal = int(doc.idealWidth() + 0.999) + 2
        ancho = max(40, min(ancho_max, ideal))
        doc.setTextWidth(ancho)
        alto = max(14, int(doc.size().height() + 0.999))
        self._texto.setFixedSize(ancho, alto)
        self.setFixedSize(ancho + self._margen_izq + self._margen_der,
                          alto + self._pad_v * 2)
        self.update()

    def texto_plano(self):
        return self._plano

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        color = QColor(_COLOR_BURBUJA_IA if self._autor == "ia" else _COLOR_BURBUJA_USUARIO)
        w, h = self.width(), self.height()
        tail = self._tail
        radio = 12.0
        if self._autor == "ia":
            cuerpo = QRectF(tail, 0, w - tail, h)
        else:
            cuerpo = QRectF(0, 0, w - tail, h)
        ruta = QPainterPath()
        ruta.addRoundedRect(cuerpo, radio, radio)
        y_cola = min(18.0, max(8.0, h / 2.0))
        dy = min(6.0, max(2.0, h * 0.3))
        cola = QPainterPath()
        if self._autor == "ia":
            cola.moveTo(tail, y_cola - dy)
            cola.lineTo(0, y_cola)
            cola.lineTo(tail, y_cola + dy)
        else:
            cola.moveTo(w - tail, y_cola - dy)
            cola.lineTo(w, y_cola)
            cola.lineTo(w - tail, y_cola + dy)
        cola.closeSubpath()
        ruta = ruta.united(cola)
        p.setBrush(color)
        p.drawPath(ruta)
        p.end()


class HistorialChat(QScrollArea):
    """Historial de mensajes en burbujas; conserva la interfaz del QTextBrowser."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ruta_icono = None
        self._avatares = []
        self._burbujas = []
        self._textos = []
        self._ultimo_ancho = 0
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        self.viewport().setAutoFillBackground(False)
        self._contenedor = QWidget()
        self._contenedor.setObjectName("historialChat")
        self._contenedor.setAttribute(Qt.WA_StyledBackground, True)
        self._contenedor.setStyleSheet(
            f"QWidget#historialChat{{background:{_COLOR_FONDO_CHAT};border-radius:8px;}}")
        self._layout = QVBoxLayout(self._contenedor)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._layout.setSpacing(6)
        self._layout.addStretch(1)
        self.setWidget(self._contenedor)

    def _ancho_burbuja(self):
        return max(180, int(self.viewport().width() * 0.72))

    def _insertar(self, fila):
        self._layout.insertWidget(max(0, self._layout.count() - 1), fila)

    def _ir_al_final(self):
        barra = self.verticalScrollBar()
        barra.setValue(barra.maximum())

    def agregar_mensaje(self, html, autor, prefijo):
        fila = QWidget()
        fila.setStyleSheet("background:transparent;")
        hl = QHBoxLayout(fila)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(6)
        burbuja = BurbujaChat(html, autor=autor)
        burbuja.ajustar(self._ancho_burbuja())
        if autor == "ia":
            avatar = AvatarPerfil(self._ruta_icono)
            self._avatares.append(avatar)
            hl.addWidget(avatar, 0, Qt.AlignTop)
            hl.addWidget(burbuja, 0, Qt.AlignTop)
            hl.addStretch(1)
        else:
            hl.addStretch(1)
            hl.addWidget(burbuja, 0, Qt.AlignTop | Qt.AlignRight)
        self._burbujas.append(burbuja)
        self._textos.append(f"{prefijo}{burbuja.texto_plano()}")
        self._insertar(fila)
        QTimer.singleShot(0, self._ir_al_final)

    def agregar_separador(self, texto):
        fila = QWidget()
        fila.setStyleSheet("background:transparent;")
        hl = QHBoxLayout(fila)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        etiqueta = QLabel(f"— {texto} —")
        etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setWordWrap(True)
        etiqueta.setStyleSheet(
            f"color:{_COLOR_SEPARADOR};font-size:10px;background:transparent;"
            "border:none;padding:4px 2px;")
        hl.addWidget(etiqueta, 1)
        self._textos.append(f"— {texto} —")
        self._insertar(fila)

    def set_icono_avatar(self, ruta):
        ruta = Path(ruta) if ruta else None
        self._ruta_icono = ruta
        for avatar in self._avatares:
            try:
                avatar.set_ruta(ruta)
            except RuntimeError:
                pass

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        ancho = self.viewport().width()
        if ancho != self._ultimo_ancho and self._burbujas:
            self._ultimo_ancho = ancho
            maximo = self._ancho_burbuja()
            for burbuja in self._burbujas:
                try:
                    burbuja.ajustar(maximo)
                except RuntimeError:
                    pass

    def clear(self):
        self._avatares = []
        self._burbujas = []
        self._textos = []
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def toPlainText(self):
        return "\n\n".join(self._textos)


class PanelChat(_PanelBase):
    enviar = Signal(str, bool, object, str)   # texto, es_codigo, [adjuntos], modo
    voz_actualizada = Signal(bool, str)
    detener = Signal()
    separar = Signal()
    config_api = Signal()
    nuevo_chat = Signal()
    regenerar = Signal(str)
    revocar_permisos = Signal()
    buscar_internet = Signal(str)
    enviar_imagen = Signal(str)
    buscador_archivos = Signal()
    depurador = Signal()
    adjuntos_cambiados = Signal(object)
    proyecto_cambiado = Signal(str)
    acciones = Signal()

    def __init__(self, nombre, parent=None):
        super().__init__(nombre, parent)
        t = M.tok(nombre)
        self._adjuntos = []
        self._ultimo_user = ""
        self._ultima_respuesta = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(4)
        hb = QHBoxLayout()
        hb.setSpacing(3)
        self.combo_modo = QComboBox()
        self.combo_modo.addItems(["Chat", "Código", "Híbrido"])
        self.combo_modo.setToolTip("Híbrido elige Chat o Código según la petición.")
        self.combo_modo.setFixedWidth(87)
        self.chk_api = QComboBox()
        self.chk_api.addItems(["Local", "API", "Híbrido"])
        self.chk_api.setToolTip("Motor de inferencia. Híbrido combina Ollama y API.")
        self.chk_api.setFixedWidth(83)
        self.combo_submodo = QComboBox()
        self.combo_submodo.addItems(["Simple", "Constructor"])
        self.combo_submodo.setFixedWidth(92)
        self.combo_submodo.setToolTip("Simple: markdown copiable. Constructor: proyecto, herramientas y verificación")
        hb.addWidget(self.combo_modo)
        hb.addWidget(self.chk_api)
        hb.addWidget(self.combo_submodo)
        self.btn_voz = M.Orbe("speaker", t["orb"], 20)
        self.btn_voz.clicked.connect(self.alternar_voz)
        self.btn_detener = M.Orbe("stop", "#c0392b", 20)
        self.btn_detener.clicked.connect(self.detener.emit)
        self.btn_agente = M.Orbe("panel", t["orb"], 20)
        self.btn_agente.clicked.connect(self._toggle_agente)
        self.btn_adjuntar = M.BotonGel("Adjuntar", t["tab"], alto=24, size=10)
        self.btn_adjuntar.clicked.connect(self._adjuntar)
        self.btn_separar = M.Orbe("expand", t["orb"], 20)
        self.btn_separar.clicked.connect(self.separar.emit)
        self.btn_config = M.Orbe("gear", t["orb"], 20)
        self.btn_config.clicked.connect(self.config_api.emit)
        self.btn_roleplay = M.BotonGel("Roleplay", t["tab"], alto=20, size=10)
        self.btn_roleplay.setCheckable(True)
        self.btn_roleplay.setToolTip(
            "Roleplay: conversación pura sin herramientas ni actividad")
        self.btn_roleplay.setChecked(bool(cargar_configuracion().get("roleplay_activo", False)))
        self.btn_roleplay.toggled.connect(self._roleplay_texto)
        for w, tip in ((self.btn_voz, "Voz de Zerai: activar/silenciar"),
                       (self.btn_detener, "Detener generación"),
                       (self.btn_agente, "Mostrar/ocultar panel de pensamiento y actividad"),
                       (self.btn_adjuntar, "Adjuntar archivos o imágenes"),
                       (self.btn_separar, "Separar ventana de chat / volver a pestaña"),
                       (self.btn_config, "Configuración API (proveedores y recursos)")):
            w.setToolTip(tip)
            w.setAccessibleName(tip)
        self.combo_sesiones = QComboBox()
        self.combo_sesiones.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo_sesiones.setMinimumContentsLength(5)
        hb.addWidget(self.combo_sesiones, 1)
        self.combo_sesiones.activated.connect(self._seleccion_sesion)
        self.combo_modo.currentTextChanged.connect(self._modo_cambiado)
        self.combo_submodo.currentTextChanged.connect(self._submodo_elegido)
        self.chk_api.currentTextChanged.connect(self._actualizar_submodo)
        self._historial_listo = False
        self.btn_menu_sup = M.BotonGel("⋯", t["tab"])
        self.btn_menu_sup.setFixedWidth(25)
        self.btn_menu_sup.setToolTip("Menú del chat: nuevo, copiar, regenerar, bloques, permisos")
        self.btn_menu_sup.clicked.connect(self._menu_sup)
        hb.addWidget(self.btn_menu_sup)
        lay.addLayout(hb)
        iconos = QHBoxLayout()
        iconos.setSpacing(4)
        for w in (self.btn_voz, self.btn_detener, self.btn_agente,
                  self.btn_separar, self.btn_config):
            iconos.addWidget(w)
        iconos.addWidget(self.btn_roleplay)
        iconos.addStretch()
        self.btn_sesiones = M.BotonGel("Sesiones", t["tab"], alto=20, size=10)
        self.btn_sesiones.setToolTip("Administrar sesiones guardadas en AppData")
        self.btn_sesiones.clicked.connect(self._abrir_sesiones)
        iconos.addWidget(self.btn_sesiones)
        self.lbl_proyecto = QLabel("Proyecto: sin carpeta")
        self.lbl_proyecto.setStyleSheet(
            f"color:{t['texto']};font-size:10px;background:transparent;")
        self.lbl_proyecto.setMaximumWidth(190)
        self.lbl_proyecto.setToolTip("Carpeta de proyecto seleccionada")
        iconos.addWidget(self.lbl_proyecto)
        self.btn_proyecto = M.BotonGel("Proyecto…", t["tab"], alto=20, size=10)
        self.btn_proyecto.setToolTip("Carpeta del proyecto para Constructor")
        self.btn_proyecto.clicked.connect(self._elegir_proyecto)
        iconos.addWidget(self.btn_proyecto)
        lay.addLayout(iconos)
        self._refrescar_sesiones()

        self._split = QSplitter(Qt.Horizontal)
        self._split.setChildrenCollapsible(False)
        self.historial = HistorialChat()
        self._split.addWidget(self.historial)
        self.panel_agente = PanelAgenteQt(nombre)
        self.panel_agente.detener.connect(self.detener.emit)
        self._split.addWidget(self.panel_agente)
        self._split.setStretchFactor(0, 3)
        self._split.setStretchFactor(1, 2)
        self._split.setSizes([360, 220])
        lay.addWidget(self._split, 1)
        self.lbl_stream = QLabel("")
        self.lbl_stream.setWordWrap(True)
        self.lbl_stream.setStyleSheet(
            f"color:{M.tok(nombre)['texto']};font-size:11px;background:transparent;")
        lay.addWidget(self.lbl_stream)
        self.lbl_chips = QLabel("")
        self.lbl_chips.setWordWrap(True)
        self.lbl_chips.setStyleSheet("font-size:11px;background:transparent;")
        lay.addWidget(self.lbl_chips)

        hb2 = QHBoxLayout()
        self.btn_menu_ent = M.BotonGel("⋯", t["tab"])
        self.btn_menu_ent.setFixedWidth(25)
        self.btn_menu_ent.setToolTip("Modo código, constructor, investigar, imagen, archivos, depurador")
        self.btn_menu_ent.clicked.connect(self._menu_ent)
        hb2.addWidget(self.btn_menu_ent)
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Escribe un mensaje o arrastra archivos")
        self.entrada.returnPressed.connect(self._enviar)
        hb2.addWidget(self.btn_adjuntar)
        b_send = M.BotonGel("Enviar", t["tab"])
        b_send.clicked.connect(self._enviar)
        hb2.addWidget(self.entrada, 1)
        hb2.addWidget(b_send)
        lay.addLayout(hb2)
        self.setAcceptDrops(True)
        for superficie in (self.historial.viewport(), self.entrada):
            superficie.setAcceptDrops(True)
            superficie.installEventFilter(self)
        self.combo_modo.setCurrentText(cargar_configuracion().get("modo_conversacion", "Híbrido"))
        if self._constructor_permitido():
            self.combo_submodo.setCurrentText("Constructor")
        self._actualizar_submodo()
        from services.destino_proyecto import carpeta_trabajo
        ruta = str(carpeta_trabajo(cargar_configuracion().get("ruta_archivos")))
        if ruta:
            self.set_proyecto(ruta)

    def alternar_voz(self):
        cfg = cargar_configuracion()
        activa = not cfg.get("voz_activada", True)
        cfg["voz_activada"] = activa
        guardar_configuracion(cfg)
        if not activa:
            try:
                from services.voice.voice_output import detener_habla
                detener_habla()
            except Exception:
                pass
        self.actualizar_voz(activa)

    def actualizar_voz(self, activa):
        color = M.tok(self._nombre)["orb"] if activa else "#7a7a7a"
        self.btn_voz.set_color(color)
        self.voz_actualizada.emit(activa, color)

    def _asegurar_panel_agente(self):
        return self.panel_agente

    def _toggle_agente(self):
        self.panel_agente.setVisible(not self.panel_agente.isVisible())
        self._split.setSizes([420, 220] if self.panel_agente.isVisible() else [1, 0])

    def _constructor_local_activo(self):
        try:
            return bool((cargar_configuracion().get("agente") or {}).get("constructor_local", True))
        except Exception:
            return False

    def _constructor_permitido(self):
        return self.chk_api.currentText() in ("API", "Híbrido") or self._constructor_local_activo()

    def _actualizar_submodo(self, *_):
        codigo = self.combo_modo.currentText() == "Código"
        self.combo_submodo.setEnabled(codigo)
        permitido = self._constructor_permitido()
        modelo = self.combo_submodo.model()
        if modelo is not None and modelo.rowCount() > 1:
            modelo.item(1).setEnabled(permitido)
        if not permitido and self.combo_submodo.currentText() == "Constructor":
            self.combo_submodo.setCurrentIndex(0)
        self.combo_submodo.setToolTip(
            "Simple: markdown copiable. Constructor: proyecto, herramientas y verificación"
            if permitido else "Constructor local desactivado en Ajustes; usa API o actívalo")
        self._dialogo_sesiones = None

    def _roleplay_texto(self, activo):
        self.btn_roleplay.setText("Roleplay ON" if activo else "Roleplay")

    def _modo_cambiado(self, *_):
        self._actualizar_submodo()

    def _submodo_elegido(self, texto):
        if not self.combo_submodo.isEnabled():
            return
        if self.combo_modo.currentText() != "Código":
            self.combo_modo.setCurrentText("Código")
        self._actualizar_submodo()

    def modo_actual(self):
        if self.combo_modo.currentText() == "Híbrido":
            return "auto"
        if self.combo_modo.currentText() != "Código":
            return "chat"
        return "constructor" if self.combo_submodo.currentText() == "Constructor" else "simple"

    def preparar_turno(self):
        self.panel_agente.reiniciar()
        self.panel_agente.estado("Generando")

    def _elegir_proyecto(self):
        actual = cargar_configuracion().get("ruta_archivos") or ""
        ruta = QFileDialog.getExistingDirectory(self, "Carpeta del proyecto",
                                                actual if Path(actual).is_dir() else "")
        if ruta:
            self.set_proyecto(ruta)
            self.proyecto_cambiado.emit(ruta)

    def set_proyecto(self, ruta):
        ruta = str(ruta or "").strip()
        nombre = Path(ruta).name if ruta else "sin carpeta"
        if hasattr(self, "lbl_proyecto"):
            self.lbl_proyecto.setText("Proyecto: " + nombre)
            self.lbl_proyecto.setToolTip(
                f"Carpeta del proyecto:\n{ruta}" if ruta
                else "No hay carpeta de proyecto seleccionada.")
        self.btn_proyecto.setToolTip(f"Proyecto: {ruta or 'sin carpeta'}")

    def _adjuntar(self):
        rutas, _ = QFileDialog.getOpenFileNames(
            self, "Adjuntar archivos", "", "Todos los archivos (*)")
        self.agregar_adjuntos(rutas)

    def adjuntos_actuales(self):
        return list(self._adjuntos)

    def agregar_adjuntos(self, rutas):
        for r in archivos_locales(rutas or []):
            if r not in self._adjuntos:
                self._adjuntos.append(r)
        self._render_chips()
        self.adjuntos_cambiados.emit(list(self._adjuntos))

    def _arrastre_archivos(self, e):
        rutas = rutas_mime(e.mimeData())
        if not rutas:
            return False
        e.setDropAction(Qt.CopyAction)
        e.accept()
        if e.type() == QEvent.Drop:
            self.agregar_adjuntos(rutas)
        return True

    def dragEnterEvent(self, e):
        if not self._arrastre_archivos(e):
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if not self._arrastre_archivos(e):
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if not self._arrastre_archivos(e):
            super().dropEvent(e)

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop) and self._arrastre_archivos(e):
            return True
        return super().eventFilter(obj, e)

    def quitar_adjunto_ruta(self, ruta):
        self._adjuntos = [r for r in self._adjuntos if r != ruta]
        self._render_chips()
        self.adjuntos_cambiados.emit(list(self._adjuntos))

    def limpiar_adjuntos(self):
        self._adjuntos = []
        self._render_chips()
        self.adjuntos_cambiados.emit([])

    def _render_chips(self):
        if not self._adjuntos:
            self.lbl_chips.setText("")
            return
        self.lbl_chips.setText("📎 " + "  ·  ".join(
            f"{i}:{Path(r).name}" for i, r in enumerate(self._adjuntos)))

    def _quitar_adjunto(self, i):
        if 0 <= i < len(self._adjuntos):
            self._adjuntos.pop(i)
            self._render_chips()
            self.adjuntos_cambiados.emit(list(self._adjuntos))

    def _refrescar_sesiones(self):
        from services.tools import cache_proyecto
        self.combo_sesiones.blockSignals(True)
        self.combo_sesiones.clear()
        try:
            sesiones = cache_proyecto.listar_sesiones()
            activa = cache_proyecto.sesion_activa_id()
        except Exception:
            sesiones, activa = [], ""
        indice = 0
        for i, s in enumerate(sesiones):
            if isinstance(s, dict):
                sid = str(s.get("id", ""))
                titulo = str(s.get("titulo") or sid)
            else:
                sid = str(s)
                titulo = sid
            self.combo_sesiones.addItem(f"{titulo} · {sid}", sid)
            if sid == activa:
                indice = i
        if self.combo_sesiones.count():
            self.combo_sesiones.setCurrentIndex(indice)
        self.combo_sesiones.blockSignals(False)
        if self._historial_listo and self.combo_sesiones.count():
            self._mostrar_historial(self.combo_sesiones.currentData())

    def _seleccion_sesion(self, indice):
        sid = self.combo_sesiones.itemData(indice)
        if sid:
            self._cargar_sesion(sid)

    def showEvent(self, e):
        super().showEvent(e)
        if not self._historial_listo:
            self._historial_listo = True
            if self.combo_sesiones.count():
                self._mostrar_historial(self.combo_sesiones.currentData())

    def _mostrar_historial(self, sid):
        if not sid or not hasattr(self, "historial"):
            return
        from services.tools import cache_proyecto
        self.historial.clear()
        try:
            mensajes = cache_proyecto.cargar_mensajes_sesion(sid)[-200:]
        except Exception:
            mensajes = []
        for m in mensajes:
            if m.get("tipo") == "cambio_modo":
                self.separador_modo(m.get("texto", ""))
            elif m.get("rol") == "usuario":
                self.append_user(m.get("texto", ""))
            elif m.get("rol") == "ia" or m.get("tipo") == "resultado_pdf":
                self.append_ia(m.get("texto", ""))
        pensamiento = ""
        plan_items = None
        pendientes = None
        try:
            pensamiento = cache_proyecto.cargar_pensamiento_sesion(sid)
            ses = cache_proyecto.cargar_sesion_por_id(sid) or {}
            plan_items = (ses.get("plan") or {}).get("items")
            pendientes = ses.get("pendientes")
        except Exception:
            pass
        self.panel_agente.cargar_contexto(plan_items, pensamiento, pendientes)

    def _cargar_sesion(self, sid):
        if not sid or not hasattr(self, "historial"):
            return
        from services.tools import cache_proyecto
        indice = self.combo_sesiones.findData(sid)
        if indice >= 0:
            self.combo_sesiones.setCurrentIndex(indice)
        try:
            d = cache_proyecto.retomar_sesion(sid)
        except Exception:
            d = {}
        self.historial.clear()
        for m in (d.get("mensajes") or [])[-200:]:
            if m.get("rol") == "usuario":
                self.append_user(m.get("texto", ""))
            elif m.get("rol") == "ia" or m.get("tipo") == "resultado_pdf":
                self.append_ia(m.get("texto", ""))
        plan = d.get("plan") or {}
        plan_items = plan.get("items") if isinstance(plan, dict) else plan
        pensamiento = d.get("pensamiento") or d.get("parcial") or ""
        self.panel_agente.cargar_contexto(plan_items, pensamiento, d.get("pendientes"))
        try:
            from services.ai_agent import restaurar_historial_sesion
            restaurar_historial_sesion((d.get("mensajes") or [])[-20:])
        except Exception:
            pass

    def _abrir_sesiones(self):
        try:
            from view_qt.sesiones_qt import DialogoSesiones
            if self._dialogo_sesiones is None:
                self._dialogo_sesiones = DialogoSesiones(self, self._nombre)
                self._dialogo_sesiones.retomar.connect(self._retomar_desde_ventana)
                self._dialogo_sesiones.cambiada.connect(self._refrescar_sesiones)
            self._dialogo_sesiones.show()
            self._dialogo_sesiones.raise_()
            self._dialogo_sesiones.activateWindow()
        except Exception as exc:
            QMessageBox.warning(self, "Sesiones", f"No pude abrir sesiones: {exc}")

    def _retomar_desde_ventana(self, sid, modo="exacto"):
        from services.sessions import manager
        try:
            d = manager.retomar(sid, modo)
        except Exception as exc:
            QMessageBox.warning(self, "Sesiones", f"No pude retomar: {exc}")
            return
        if not d:
            QMessageBox.information(self, "Sesiones", "La sesión ya no existe.")
            return
        self._refrescar_sesiones()
        self.historial.clear()
        for mensaje in d.get("mensajes") or []:
            if mensaje.get("rol") == "usuario":
                self.append_user(mensaje.get("texto", ""))
            elif mensaje.get("rol") == "ia" or mensaje.get("tipo") == "resultado_pdf":
                self.append_ia(mensaje.get("texto", ""))
        plan = d.get("plan") or {}
        plan_items = plan.get("items") if isinstance(plan, dict) else plan
        pensamiento = d.get("last_thought") or d.get("resumen") or ""
        pending = (d.get("checkpoint") or {}).get("pendiente")
        self.panel_agente.cargar_contexto(plan_items, pensamiento, pending)
        modelo = d.get("mensajes_modelo") if modo == "exacto" else []
        try:
            from services.ai_agent import restaurar_historial_sesion
            restaurar_historial_sesion(modelo or [])
        except Exception:
            pass
        self.lbl_stream.setText(f"Sesión retomada: {d.get('title') or sid}")

    def set_traza(self, evento):
        if isinstance(evento, dict) and evento.get("tipo") == "pensamiento":
            self.panel_agente.pensamiento_delta(evento.get("texto", ""))
        else:
            self.panel_agente.evento(evento)

    def _enviar(self):
        texto = self.entrada.text().strip()
        if not texto and not self._adjuntos:
            return
        self.entrada.clear()
        adj = list(self._adjuntos)
        self._adjuntos = []
        self._render_chips()
        self.adjuntos_cambiados.emit([])
        self._ultimo_user = texto
        if texto:
            self.append_user(texto)
        self.enviar.emit(texto, self.modo_actual() in ("simple", "constructor"), adj, self.modo_actual())

    def stream_delta(self, t):
        self.lbl_stream.setText("Zerai: " + t[-220:])

    def stream_fin(self, texto):
        self.lbl_stream.setText("")
        self._ultima_respuesta = texto
        self.append_ia(texto)
        self.panel_agente.fin("Listo")

    def _menu_sup(self):
        m = QMenu(self)
        m.addAction("Acciones avanzadas…", lambda: self.acciones.emit())
        m.addAction("Administrar sesiones…", self._abrir_sesiones)
        m.addSeparator()
        m.addAction("Nuevo chat", self._nuevo)
        m.addAction("Código simple", lambda: self._elegir_submodo("Simple"))
        m.addAction("Constructor", lambda: self._elegir_submodo("Constructor"))
        m.addAction("Copiar chat completo", self._copiar_chat)
        m.addAction("Regenerar última respuesta", self._regenerar)
        m.addAction("Bloques de código…", self._bloques)
        m.addAction("Volver a pedir permisos", lambda: self.revocar_permisos.emit())
        m.exec(QCursor.pos())

    def _menu_ent(self):
        m = QMenu(self)
        m.addAction("Código simple", lambda: self._elegir_submodo("Simple"))
        m.addAction("Constructor", lambda: self._elegir_submodo("Constructor"))
        m.addAction("Buscar en internet", lambda: self.buscar_internet.emit(self.entrada.text()))
        m.addAction("Enviar imagen…", self._imagen)
        m.addAction("Buscador de archivos…", lambda: self.buscador_archivos.emit())
        m.addAction("Depurador de código…", lambda: self.depurador.emit())
        m.exec(QCursor.pos())

    def _elegir_submodo(self, submodo):
        if submodo == "Constructor" and not self._constructor_permitido():
            QMessageBox.information(
                self, "Constructor local",
                "El Constructor local está desactivado. Actívalo en Ajustes o usa API.")
            return
        self.combo_submodo.setCurrentText(submodo)
        self.combo_modo.setCurrentText("Código")

    def _constructor(self):
        self._elegir_submodo("Constructor")
        self.entrada.setFocus()

    def _imagen(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Enviar imagen", "", "Imágenes (*.png *.jpg *.jpeg *.gif *.webp *.bmp)")
        if ruta:
            self.enviar_imagen.emit(ruta)

    def _nuevo(self):
        self.historial.clear()
        self.panel_agente.reiniciar()
        self.nuevo_chat.emit()

    def _copiar_chat(self):
        QApplication.clipboard().setText(self.historial.toPlainText())

    def _regenerar(self):
        if self._ultimo_user:
            self.enviar.emit(self._ultimo_user, self.modo_actual() != "chat", [],
                             self.modo_actual())

    def _bloques(self):
        import re
        texto = self._ultima_respuesta or ""
        partes = re.split(r"```", texto)
        bloques = [partes[i] for i in range(1, len(partes), 2)]
        if len(partes) % 2 == 0:
            bloques.append(partes[-1] + "\n[cerca parcial]")
        dlg = QWidget(self, Qt.Window)
        dlg.setWindowTitle("Bloques de código")
        vl = QVBoxLayout(dlg)
        ta = QTextEdit()
        ta.setReadOnly(True)
        ta.setPlainText("\n\n-----\n\n".join(bloques) if bloques else "(sin bloques)")
        vl.addWidget(ta)
        for i, b in enumerate(bloques):
            btn = M.BotonGel(f"Copiar bloque {i+1}", M.tok(self._nombre)["tab"], alto=24)
            btn.clicked.connect(lambda _=False, bb=b: QApplication.clipboard().setText(bb))
            vl.addWidget(btn)
        dlg.resize(500, 400)
        dlg.show()

    @staticmethod
    def _md(texto):
        import html
        import re
        seg = html.escape(texto)
        def inline(fragmento):
            fragmento = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", fragmento)
            fragmento = re.sub(r"\*(.+?)\*", r"<b>\1</b>", fragmento)
            return fragmento.replace("\n", "<br>")
        out = []
        partes = seg.split("```")
        for i, p in enumerate(partes):
            if i % 2 == 1:
                out.append(f"<pre style='background:rgba(0,0,0,30);border-radius:6px;padding:4px;'>{p}</pre>")
            else:
                out.append(inline(p))
        return "".join(out)

    def separador_modo(self, texto):
        self.historial.agregar_separador(texto)

    def append_user(self, texto):
        self.historial.agregar_mensaje(
            self._md(texto), "usuario", "Tú: ")

    def append_ia(self, texto):
        self.historial.agregar_mensaje(
            self._md(texto), "ia", "Zerai: ")

    def set_icono_avatar(self, ruta):
        if hasattr(self, "historial") and hasattr(self.historial, "set_icono_avatar"):
            self.historial.set_icono_avatar(ruta)
