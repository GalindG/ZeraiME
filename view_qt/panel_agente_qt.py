"""Panel derecho de agente: plan, razonamiento, actividad, archivos, diffs y capturas."""
import html
import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
                               QScrollArea, QTextBrowser, QSizePolicy)

from view_qt import motor_aero as M


def _esc(texto):
    return html.escape(str(texto or ""))


class PanelAgenteQt(QWidget):
    detener = Signal()

    def __init__(self, nombre, parent=None):
        super().__init__(parent)
        self._nombre = nombre
        self._razon = ""
        self._actividad = []
        self._archivos = set()
        self._capturas = set()
        self._inicio = None
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._actualizar_tiempo)
        t = M.tok(nombre)
        self._texto = t["texto"]
        self.setMinimumWidth(200)
        self.setMaximumWidth(340)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)

        cab = QHBoxLayout()
        cab.setSpacing(3)
        self.lbl_estado = QLabel("Agente listo")
        self.lbl_estado.setStyleSheet(f"font-size:11px;font-weight:bold;color:{t['texto']};")
        cab.addWidget(self.lbl_estado, 1)
        self.lbl_tiempo = QLabel("0s")
        self.lbl_tiempo.setStyleSheet("font-size:10px;")
        cab.addWidget(self.lbl_tiempo)
        self.btn_plegar = M.BotonGel("Plegar", t["tab"], alto=20, size=10)
        self.btn_plegar.clicked.connect(self._alternar_cuerpo)
        cab.addWidget(self.btn_plegar)
        self.btn_detener = M.BotonGel("Detener", "#B94A48", alto=20, size=10, peligro=True)
        self.btn_detener.clicked.connect(self.detener.emit)
        cab.addWidget(self.btn_detener)
        v.addLayout(cab)

        self.cuerpo = QWidget()
        self.cuerpo_lay = QVBoxLayout(self.cuerpo)
        self.cuerpo_lay.setContentsMargins(0, 0, 0, 0)
        self.cuerpo_lay.setSpacing(4)
        self._construir_secciones(t)
        self.cuerpo_lay.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.cuerpo)
        self.scroll.setFrameShape(QFrame.NoFrame)
        v.addWidget(self.scroll, 1)

    def _seccion(self, titulo):
        card = M.TarjetaCristal()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(2)
        lay.addWidget(M.titulo_glow(titulo, 10))
        self.cuerpo_lay.addWidget(card)
        return lay

    def _construir_secciones(self, t):
        lay = self._seccion("Etapas")
        self.lbl_etapas = QTextBrowser()
        self.lbl_etapas.setFixedHeight(96)
        self.lbl_etapas.setStyleSheet("font-size:10px;")
        self.lbl_etapas.setHtml("Sin plan todavía")
        lay.addWidget(self.lbl_etapas)

        self.card_razon = M.TarjetaCristal()
        self.lay_razon = QVBoxLayout(self.card_razon)
        self.lay_razon.setContentsMargins(6, 4, 6, 4)
        self.lay_razon.setSpacing(2)
        cab = QHBoxLayout()
        cab.addWidget(M.titulo_glow("Razonamiento", 10), 1)
        self.btn_razon = M.BotonGel("Ocultar", t["tab"], alto=18, size=9)
        self.btn_razon.clicked.connect(self._alternar_razon)
        cab.addWidget(self.btn_razon)
        self.lay_razon.addLayout(cab)
        self.txt_razon = QTextBrowser()
        self.txt_razon.setFixedHeight(86)
        self.txt_razon.setStyleSheet("font-size:10px;")
        self.lay_razon.addWidget(self.txt_razon)
        self.cuerpo_lay.addWidget(self.card_razon)

        lay = self._seccion("Actividad")
        self.txt_actividad = QTextBrowser()
        self.txt_actividad.setMinimumHeight(120)
        self.txt_actividad.setStyleSheet("font-size:10px;")
        lay.addWidget(self.txt_actividad)

        lay = self._seccion("Archivos")
        self.lst_archivos = QVBoxLayout()
        self.lst_archivos.setSpacing(2)
        lay.addLayout(self.lst_archivos)
        self.lbl_sin_archivos = QLabel("Aún no hay archivos")
        self.lbl_sin_archivos.setStyleSheet("font-size:10px;")
        self.lst_archivos.addWidget(self.lbl_sin_archivos)

        lay = self._seccion("Diffs")
        self.txt_diffs = QTextBrowser()
        self.txt_diffs.setMinimumHeight(90)
        self.txt_diffs.setStyleSheet("font-size:10px;")
        lay.addWidget(self.txt_diffs)

        lay = self._seccion("Capturas")
        self.lst_capturas = QVBoxLayout()
        self.lst_capturas.setSpacing(2)
        lay.addLayout(self.lst_capturas)
        self.lbl_sin_capturas = QLabel("Sin capturas")
        self.lbl_sin_capturas.setStyleSheet("font-size:10px;")
        self.lst_capturas.addWidget(self.lbl_sin_capturas)

    def reiniciar(self):
        self._razon = ""
        self._actividad = []
        self._archivos = set()
        self._capturas = set()
        self._inicio = time.monotonic()
        self._tick.start()
        self.lbl_estado.setText("Generando")
        self.lbl_tiempo.setText("0s")
        self.lbl_etapas.setHtml("Sin plan todavía")
        self.txt_razon.clear()
        self.txt_actividad.clear()
        self.txt_diffs.clear()
        while self.lst_archivos.count():
            it = self.lst_archivos.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        while self.lst_capturas.count():
            it = self.lst_capturas.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.lbl_sin_archivos = QLabel("Aún no hay archivos")
        self.lbl_sin_archivos.setStyleSheet("font-size:10px;")
        self.lst_archivos.addWidget(self.lbl_sin_archivos)
        self.lbl_sin_capturas = QLabel("Sin capturas")
        self.lbl_sin_capturas.setStyleSheet("font-size:10px;")
        self.lst_capturas.addWidget(self.lbl_sin_capturas)
        self.txt_razon.show()
        self.btn_razon.setText("Ocultar")

    def estado(self, texto):
        self.lbl_estado.setText(str(texto or ""))

    def fin(self, texto="Listo"):
        self._tick.stop()
        self.lbl_estado.setText(str(texto or "Listo"))
        self._actualizar_tiempo()

    def _actualizar_tiempo(self):
        if self._inicio is None:
            return
        seg = max(0, int(time.monotonic() - self._inicio))
        self.lbl_tiempo.setText(f"{seg}s" if seg < 60 else f"{seg // 60}m{seg % 60:02d}s")

    def _alternar_cuerpo(self):
        visible = self.cuerpo.isVisible()
        self.cuerpo.setVisible(not visible)
        self.btn_plegar.setText("Abrir" if visible else "Plegar")

    def _alternar_razon(self):
        visible = self.txt_razon.isVisible()
        self.txt_razon.setVisible(not visible)
        self.btn_razon.setText("Mostrar" if visible else "Ocultar")

    def cargar_contexto(self, plan_items=None, pensamiento="", pendientes=None):
        self.reiniciar()
        self.fin("Sesión retomada")
        if plan_items:
            self._pintar_plan(plan_items)
        if pensamiento:
            self.pensamiento_delta(str(pensamiento))
        if pendientes:
            self._actividad.append(
                f"<span style='color:#c98a00'>Pendientes: {_esc(pendientes)[:400]}</span>")
            self._render_actividad()

    def _pintar_plan(self, items):
        lineas = []
        activo = False
        for item in items or []:
            if isinstance(item, dict):
                texto = item.get("texto") or item.get("titulo") or ""
                hecho = bool(item.get("hecho"))
            else:
                texto, hecho = str(item), False
            if hecho:
                icono = "✓"
            elif not activo:
                icono, activo = "▶", True
            else:
                icono = "·"
            color = "#2f9e44" if hecho else ("#1e6fd9" if icono == "▶" else "#666")
            lineas.append(f"<span style='color:{color}'>{icono}</span> {_esc(texto)}")
        self.lbl_etapas.setHtml("<br>".join(lineas) if lineas else "Sin plan todavía")
        barra = self.lbl_etapas.verticalScrollBar()
        barra.setValue(barra.maximum())

    def pensamiento_delta(self, texto):
        if not texto:
            return
        self._razon = (self._razon + str(texto))[-6000:]
        self.txt_razon.setPlainText(self._razon)
        barra = self.txt_razon.verticalScrollBar()
        barra.setValue(barra.maximum())

    def _render_actividad(self):
        self.txt_actividad.setHtml("<br>".join(self._actividad[-200:]))
        barra = self.txt_actividad.verticalScrollBar()
        barra.setValue(barra.maximum())

    def _linea(self, texto, color=None):
        color = color or self._texto
        self._actividad.append(f"<span style='color:{color}'>{texto}</span>")
        if len(self._actividad) > 250:
            self._actividad = self._actividad[-200:]
        self._render_actividad()

    def _abrir(self, ruta):
        try:
            from utils.workspace import ruta_base
            p = Path(ruta)
            if not p.is_absolute():
                p = Path(ruta_base()) / p
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        except Exception:
            pass

    def _agregar_archivo(self, nombre, accion="", agregadas=0, eliminadas=0):
        if not nombre or nombre in self._archivos or len(self._archivos) >= 60:
            return
        self._archivos.add(nombre)
        self.lbl_sin_archivos.hide()
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        etiqueta = QLabel(f"{accion or 'archivo'} · {Path(str(nombre)).name}"
                          f" (+{agregadas}/-{eliminadas})")
        etiqueta.setWordWrap(True)
        etiqueta.setStyleSheet("font-size:10px;")
        etiqueta.setToolTip(str(nombre))
        h.addWidget(etiqueta, 1)
        b = M.BotonGel("Abrir", M.tok(self._nombre)["tab"], alto=18, size=9)
        b.clicked.connect(lambda _=False, r=nombre: self._abrir(r))
        h.addWidget(b)
        self.lst_archivos.addWidget(fila)

    def _agregar_captura(self, ruta):
        if not ruta or ruta in self._capturas or len(self._capturas) >= 8:
            return
        self._capturas.add(ruta)
        self.lbl_sin_capturas.hide()
        try:
            from utils.workspace import ruta_base
            p = Path(ruta)
            if not p.is_absolute():
                p = Path(ruta_base()) / p
            pix = QPixmap(str(p))
            if not pix.isNull():
                lbl = QLabel()
                lbl.setPixmap(pix.scaledToWidth(180, Qt.SmoothTransformation))
                lbl.setToolTip(str(ruta))
                lbl.setCursor(Qt.PointingHandCursor)
                lbl.mousePressEvent = lambda _e, r=ruta: self._abrir(r)
                self.lst_capturas.addWidget(lbl)
                return
        except Exception:
            pass
        b = M.BotonGel(Path(str(ruta)).name[:28], M.tok(self._nombre)["tab"], alto=18, size=9)
        b.clicked.connect(lambda _=False, r=ruta: self._abrir(r))
        self.lst_capturas.addWidget(b)

    def evento(self, ev):
        if not isinstance(ev, dict):
            self._linea(_esc(ev))
            return
        tipo = ev.get("tipo")
        if tipo == "plan":
            self._pintar_plan(ev.get("items"))
            self._linea("Plan actualizado")
        elif tipo == "pensamiento":
            self.pensamiento_delta(ev.get("texto", ""))
        elif tipo == "tool_inicio":
            params = ev.get("params") or {}
            from services.tools.traza import resumir_parametros
            resumen = resumir_parametros(params)
            self._linea(f"▶ <b>{_esc(ev.get('nombre'))}</b> {_esc(resumen)}", "#1e6fd9")
        elif tipo == "tool_fin":
            icono = "✓" if ev.get("ok") else "✗"
            color = "#2f9e44" if ev.get("ok") else "#B94A48"
            detalle = str(ev.get("resultado") or "").replace("\n", " ")[:160]
            self._linea(f"{icono} <b>{_esc(ev.get('nombre'))}</b> "
                        f"({ev.get('segundos', 0)}s) {_esc(detalle)}", color)
        elif tipo == "subagente":
            rol = ev.get("rol", "subagente")
            estado = ev.get("estado", "")
            paso = ev.get("paso") or 0
            extra = f" paso {paso}" if paso else ""
            self._linea(f"Subagente {_esc(rol)}: {_esc(estado)}{extra}", "#8050be")
        elif tipo == "verificacion":
            ok = bool(ev.get("ok"))
            self._linea(f"{'✓' if ok else '✗'} Verificación: {_esc(ev.get('detalle'))}",
                        "#2f9e44" if ok else "#B94A48")
        elif tipo == "archivo":
            nombre = ev.get("nombre") or ""
            if ev.get("accion") == "captura":
                self._agregar_captura(nombre)
                self._linea(f"📷 Captura: {_esc(Path(str(nombre)).name)}")
            else:
                self._agregar_archivo(nombre, ev.get("accion"), ev.get("agregadas", 0),
                                      ev.get("eliminadas", 0))
                self._linea(f"Archivo {_esc(ev.get('accion'))}: {_esc(nombre)}")
        elif tipo == "diff":
            lineas = []
            for linea in ev.get("lineas") or []:
                texto = str(linea)
                color = "#2f9e44" if texto.startswith("+") else (
                    "#B94A48" if texto.startswith("-") else "#666")
                lineas.append(f"<span style='color:{color}'>{_esc(texto)}</span>")
            self.txt_diffs.append(f"<b>{_esc(ev.get('archivo'))}</b><br>" + "<br>".join(lineas[:120]))
            barra = self.txt_diffs.verticalScrollBar()
            barra.setValue(barra.maximum())
        elif tipo in ("iteracion", "fase", "contexto", "aviso", "error"):
            texto = ev.get("texto") or ev.get("detalle") or ev.get("mensaje") or ""
            self._linea(_esc(texto))
        elif tipo == "fin":
            self.fin("Listo")
