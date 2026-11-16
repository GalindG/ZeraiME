"""Ventana de sesiones globales abierta desde el chat."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QComboBox, QListWidget,
                               QListWidgetItem, QTextBrowser, QSplitter,
                               QFileDialog, QInputDialog, QMessageBox)

from services.sessions import manager
from view_qt import motor_aero as M


class DialogoSesiones(QDialog):
    retomar = Signal(str, str)
    cambiada = Signal()

    def __init__(self, parent=None, nombre_tema="Frutiger Aero"):
        super().__init__(parent)
        self._tema = nombre_tema
        self._sesiones = {}
        self.setWindowTitle("Sesiones")
        self.setWindowFlag(Qt.Window, True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setModal(False)
        self.resize(900, 540)
        self._construir()
        self._aplicar_tema()
        try:
            manager.iniciar()
        except Exception:
            pass
        self._refrescar()

    def _construir(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        cab = QHBoxLayout()
        self.lbl_titulo = QLabel("Sesiones guardadas")
        fuente = self.lbl_titulo.font()
        fuente.setBold(True)
        fuente.setPointSize(12)
        self.lbl_titulo.setFont(fuente)
        cab.addWidget(self.lbl_titulo, 1)
        self.lbl_estado = QLabel("")
        self.lbl_estado.setWordWrap(True)
        cab.addWidget(self.lbl_estado)
        lay.addLayout(cab)
        filtros = QHBoxLayout()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Buscar en títulos, resúmenes, notas o mensajes…")
        self.ed_buscar.textChanged.connect(self._refrescar)
        self.combo_filtro = QComboBox()
        self.combo_filtro.addItems(["Todas", "Fijadas", "Con pendientes",
                                    "Completadas", "Archivadas", "Workspace actual"])
        self.combo_filtro.currentTextChanged.connect(lambda _: self._refrescar())
        self.combo_orden = QComboBox()
        self.combo_orden.addItems(["Recientes", "Nombre", "Progreso"])
        self.combo_orden.currentTextChanged.connect(lambda _: self._refrescar())
        b_refrescar = M.BotonGel("Actualizar", M.tok(self._tema)["tab"], alto=24)
        b_refrescar.clicked.connect(self._refrescar)
        filtros.addWidget(self.ed_buscar, 1)
        filtros.addWidget(self.combo_filtro)
        filtros.addWidget(self.combo_orden)
        filtros.addWidget(b_refrescar)
        lay.addLayout(filtros)
        split = QSplitter(Qt.Horizontal)
        self.lista = QListWidget()
        self.lista.currentItemChanged.connect(self._seleccion)
        self.lista.itemDoubleClicked.connect(lambda _: self._retomar("exacto"))
        split.addWidget(self.lista)
        self.detalle = QTextBrowser()
        self.detalle.setOpenExternalLinks(False)
        split.addWidget(self.detalle)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([280, 560])
        lay.addWidget(split, 1)
        fila1 = QHBoxLayout()
        self.b_exacto = M.BotonGel("Retomar exacto", M.tok(self._tema)["tab"])
        self.b_resumen = M.BotonGel("Retomar resumido", M.tok(self._tema)["tab"])
        self.b_plan = M.BotonGel("Solo plan/notas", M.tok(self._tema)["tab"])
        self.b_fork = M.BotonGel("Bifurcar", M.tok(self._tema)["tab"])
        self.b_fork_msg = M.BotonGel("Bifurcar desde mensaje…", M.tok(self._tema)["tab"])
        self.b_exacto.clicked.connect(lambda: self._retomar("exacto"))
        self.b_resumen.clicked.connect(lambda: self._retomar("resumido"))
        self.b_plan.clicked.connect(lambda: self._retomar("plan"))
        self.b_fork.clicked.connect(self._bifurcar)
        self.b_fork_msg.clicked.connect(self._bifurcar_desde)
        for boton in (self.b_exacto, self.b_resumen, self.b_plan, self.b_fork,
                      self.b_fork_msg):
            fila1.addWidget(boton)
        fila1.addStretch(1)
        lay.addLayout(fila1)
        fila2 = QHBoxLayout()
        self.b_renombrar = M.BotonGel("Renombrar", M.tok(self._tema)["tab"], alto=24)
        self.b_fijar = M.BotonGel("Fijar", M.tok(self._tema)["tab"], alto=24)
        self.b_tags = M.BotonGel("Etiquetas…", M.tok(self._tema)["tab"], alto=24)
        self.b_archivar = M.BotonGel("Archivar", M.tok(self._tema)["tab"], alto=24)
        self.b_workspace = M.BotonGel("Abrir workspace", M.tok(self._tema)["tab"], alto=24)
        self.b_exportar = M.BotonGel("Exportar…", M.tok(self._tema)["tab"], alto=24)
        self.b_importar = M.BotonGel("Importar…", M.tok(self._tema)["tab"], alto=24)
        self.b_comprimir = M.BotonGel("Comprimir antiguas", M.tok(self._tema)["tab"], alto=24)
        self.b_eliminar = M.BotonGel("Eliminar", "#B94A48", alto=24, peligro=True)
        self.b_renombrar.clicked.connect(self._renombrar)
        self.b_fijar.clicked.connect(self._fijar)
        self.b_tags.clicked.connect(self._tags)
        self.b_archivar.clicked.connect(self._archivar)
        self.b_workspace.clicked.connect(self._abrir_workspace)
        self.b_exportar.clicked.connect(self._exportar)
        self.b_importar.clicked.connect(self._importar)
        self.b_comprimir.clicked.connect(self._comprimir)
        self.b_eliminar.clicked.connect(self._eliminar)
        for boton in (self.b_renombrar, self.b_fijar, self.b_tags, self.b_archivar,
                      self.b_workspace, self.b_exportar, self.b_importar,
                      self.b_comprimir, self.b_eliminar):
            fila2.addWidget(boton)
        fila2.addStretch(1)
        lay.addLayout(fila2)
        self._actualizar_botones()

    def _aplicar_tema(self):
        t = M.tok(self._tema)
        claro = "#f2fbff"
        campo = "#eaf6ff"
        self.setStyleSheet(
            f"QDialog{{background:{t['master_b']};color:{claro};}}"
            f"QLabel{{color:{claro};background:transparent;}}"
            f"QLineEdit,QComboBox{{background:{campo};color:#0e3a5c;"
            f"border:1px solid {t['borde_ext']};border-radius:4px;padding:3px;}}"
            f"QComboBox QAbstractItemView{{background:{campo};color:#0e3a5c;"
            f"selection-background-color:{t['tab']};selection-color:#ffffff;}}"
            f"QListWidget{{background:rgba(0,0,0,70);color:{claro};"
            f"border:1px solid {t['borde_ext']};border-radius:4px;padding:3px;}}"
            f"QTextBrowser{{background:rgba(0,0,0,90);color:{claro};"
            f"border:1px solid {t['borde_ext']};border-radius:4px;padding:4px;"
            f"selection-background-color:{t['tab']};selection-color:#ffffff;}}"
            f"QListWidget::item:selected{{background:{t['tab']};color:#ffffff;}}")

    def _qss_caja(self):
        t = M.tok(self._tema)
        return (
            f"QMessageBox{{background:{t['master_b']};}}"
            "QLabel{color:#f2fbff;background:transparent;}"
            f"QPushButton{{background:{t['tab']};color:#ffffff;border:none;"
            "border-radius:4px;padding:4px 12px;}"
            f"QPushButton:hover{{background:{t['tab_hi']};color:#0e3a5c;}}")

    def _caja(self, icono, titulo, texto, botones=QMessageBox.Ok):
        caja = QMessageBox(self)
        caja.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        caja.setIcon(icono)
        caja.setWindowTitle(titulo)
        caja.setText(texto)
        caja.setStandardButtons(botones)
        caja.setStyleSheet(self._qss_caja())
        return caja

    def _entrada_texto(self, titulo, etiqueta, texto=""):
        dialogo = QInputDialog(self)
        dialogo.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dialogo.setWindowTitle(titulo)
        dialogo.setLabelText(etiqueta)
        dialogo.setTextValue(texto)
        dialogo.setStyleSheet(self._qss_caja())
        ok = dialogo.exec() == QDialog.Accepted
        return dialogo.textValue(), ok

    def _entrada_int(self, titulo, etiqueta, valor, maximo):
        dialogo = QInputDialog(self)
        dialogo.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dialogo.setWindowTitle(titulo)
        dialogo.setLabelText(etiqueta)
        dialogo.setInputMode(QInputDialog.IntInput)
        dialogo.setIntRange(0, max(1, maximo))
        dialogo.setIntValue(valor)
        dialogo.setIntStep(1)
        dialogo.setStyleSheet(self._qss_caja())
        ok = dialogo.exec() == QDialog.Accepted
        return dialogo.intValue(), ok

    def _sid(self):
        item = self.lista.currentItem()
        return str(item.data(Qt.UserRole) or "") if item else ""

    def _refrescar(self):
        actual = self._sid()
        texto = self.ed_buscar.text().strip()
        try:
            if texto:
                sesiones = manager.buscar(texto, incluir_archivadas=True)
                sesiones = [manager.obtener(s.get("id")) or s for s in sesiones]
            else:
                sesiones = manager.listar(incluir_archivadas=True)
        except Exception as exc:
            sesiones = []
            self.lbl_estado.setText(f"Error: {exc}")
        filtro = self.combo_filtro.currentText()
        if filtro == "Fijadas":
            sesiones = [s for s in sesiones if s.get("pinned")]
        elif filtro == "Archivadas":
            sesiones = [s for s in sesiones if s.get("archived")]
        elif filtro == "Completadas":
            sesiones = [s for s in sesiones if s.get("status") == "completada"]
        elif filtro == "Con pendientes":
            sesiones = [s for s in sesiones
                        if (s.get("checkpoint") or {}).get("pendiente")]
        elif filtro == "Workspace actual":
            try:
                from utils.workspace import ruta_base
                ruta = ruta_base()
                sesiones = [s for s in sesiones if s.get("workspace") == ruta]
            except Exception:
                sesiones = []
        orden = self.combo_orden.currentText()
        if orden == "Nombre":
            sesiones.sort(key=lambda s: str(s.get("title") or "").lower())
        elif orden == "Progreso":
            sesiones.sort(
                key=lambda s: (s.get("plan_progress") or {}).get("hechos", 0),
                reverse=True)
        self.lista.blockSignals(True)
        self.lista.clear()
        self._sesiones = {}
        for sesion in sesiones:
            sid = str(sesion.get("id") or "")
            if not sid:
                continue
            self._sesiones[sid] = sesion
            marcas = []
            if sesion.get("pinned"):
                marcas.append("fijada")
            if sesion.get("archived"):
                marcas.append("archivada")
            if (sesion.get("checkpoint") or {}).get("pendiente"):
                marcas.append("pendiente")
            titulo = str(sesion.get("title") or sid)
            etiqueta = " · ".join([titulo] + marcas)
            item = QListWidgetItem(etiqueta)
            item.setData(Qt.UserRole, sid)
            item.setToolTip(str(sesion.get("workspace") or ""))
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        if actual:
            for i in range(self.lista.count()):
                if self.lista.item(i).data(Qt.UserRole) == actual:
                    self.lista.setCurrentRow(i)
                    break
        if not self.lista.currentItem() and self.lista.count():
            self.lista.setCurrentRow(0)
        self.lbl_estado.setText(f"{len(sesiones)} sesión(es)")
        self._actualizar_botones()
        self._pintar_detalle()

    def _seleccion(self, *_):
        self._actualizar_botones()
        self._pintar_detalle()

    def _pintar_detalle(self):
        sid = self._sid()
        if not sid:
            self.detalle.setPlainText("Selecciona una sesión.")
            return
        try:
            d = manager.detalle(sid)
        except Exception as exc:
            self.detalle.setPlainText(f"No pude leer la sesión: {exc}")
            return
        if not d:
            self.detalle.setPlainText("Sesión no encontrada.")
            return
        s = d.get("session") or {}
        lineas = [
            f"Título: {s.get('title') or sid}",
            f"ID: {sid}",
            f"Workspace: {s.get('workspace') or ''}",
            f"Estado: {s.get('status') or ''}",
            f"Mensajes: {(s.get('stats') or {}).get('mensajes', len(d.get('messages') or []))}",
            f"Tools: {(s.get('stats') or {}).get('tools', 0)}",
            f"Tokens reales: {(s.get('stats') or {}).get('tokens_reales', 0)}",
            "",
            "RESUMEN",
            d.get("summary") or "(sin resumen)",
            "",
            "PLAN",
        ]
        plan = d.get("plan") or {}
        items = plan.get("items") if isinstance(plan, dict) else plan
        if items:
            for item in items[:30]:
                if isinstance(item, dict):
                    lineas.append(("[x] " if item.get("hecho") else "[ ] ")
                                  + str(item.get("texto") or ""))
                else:
                    lineas.append(str(item))
        else:
            lineas.append("(sin plan)")
        lineas += ["", "NOTAS"]
        notas = d.get("notes") or {}
        if notas:
            for clave, valor in list(notas.items())[:30]:
                texto = valor.get("valor") if isinstance(valor, dict) else valor
                lineas.append(f"- {clave}: {texto}")
        else:
            lineas.append("(sin notas)")
        lineas += ["", "ARCHIVOS"]
        archivos = s.get("files") or []
        lineas.extend([f"- {a}" for a in archivos[:30]] or ["(sin archivos)"])
        lineas += ["", "ÚLTIMOS MENSAJES"]
        for mensaje in (d.get("messages") or [])[-12:]:
            rol = "Tú" if mensaje.get("rol") == "usuario" else "Zerai"
            lineas.append(f"{rol}: {str(mensaje.get('texto') or '')[:500]}")
        self.detalle.setPlainText("\n".join(lineas))

    def _actualizar_botones(self):
        hay = bool(self._sid())
        for boton in (self.b_exacto, self.b_resumen, self.b_plan, self.b_fork,
                      self.b_fork_msg, self.b_renombrar, self.b_fijar, self.b_tags,
                      self.b_archivar, self.b_workspace, self.b_exportar,
                      self.b_eliminar):
            boton.setEnabled(hay)

    def _retomar(self, modo):
        sid = self._sid()
        if sid:
            self.retomar.emit(sid, modo)
            self.hide()

    def _bifurcar(self):
        sid = self._sid()
        if not sid:
            return
        d = manager.detalle(sid)
        total = len(d.get("messages") or [])
        nuevo = manager.bifurcar(sid, hasta=total)
        if nuevo:
            self._refrescar()
            for i in range(self.lista.count()):
                if self.lista.item(i).data(Qt.UserRole) == nuevo.get("id"):
                    self.lista.setCurrentRow(i)
                    break
            self.cambiada.emit()

    def _bifurcar_desde(self):
        sid = self._sid()
        if not sid:
            return
        total = len(manager.mensajes(sid))
        hasta, ok = self._entrada_int(
            "Bifurcar desde mensaje",
            f"¿Cuántos mensajes copiar? (1-{max(1, total)})",
            max(1, total), max(1, total))
        if not ok:
            return
        nuevo = manager.bifurcar(sid, hasta=hasta,
                                 titulo=f"Copia de {manager.obtener(sid).get('title', 'Sesión')}")
        if nuevo:
            self._refrescar()
            self.cambiada.emit()

    def _renombrar(self):
        sid = self._sid()
        if not sid:
            return
        s = manager.obtener(sid) or {}
        texto, ok = self._entrada_texto("Renombrar sesión", "Título:",
                                       str(s.get("title") or ""))
        if ok and texto.strip():
            manager.renombrar(sid, texto)
            self._refrescar()

    def _fijar(self):
        sid = self._sid()
        if not sid:
            return
        s = manager.obtener(sid) or {}
        manager.fijar(sid, not bool(s.get("pinned")))
        self._refrescar()

    def _tags(self):
        sid = self._sid()
        if not sid:
            return
        s = manager.obtener(sid) or {}
        texto, ok = self._entrada_texto(
            "Etiquetas", "Separadas por comas:",
            ", ".join(s.get("tags") or []))
        if ok:
            manager.etiquetar(sid, texto)
            self._refrescar()

    def _archivar(self):
        sid = self._sid()
        if not sid:
            return
        s = manager.obtener(sid) or {}
        manager.archivar(sid, not bool(s.get("archived")))
        self._refrescar()

    def _abrir_workspace(self):
        sid = self._sid()
        if not sid:
            return
        ruta = str((manager.obtener(sid) or {}).get("workspace") or "")
        if ruta and os.path.isdir(ruta):
            QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))
        else:
            self._caja(QMessageBox.Information, "Workspace",
                       "La carpeta ya no existe.").exec()

    def _exportar(self):
        sid = self._sid()
        if not sid:
            return
        ruta, filtro = QFileDialog.getSaveFileName(
            self, "Exportar sesión", str(Path.home() / f"sesion_{sid}.json"),
            "JSON (*.json);;Markdown (*.md)")
        if not ruta:
            return
        try:
            if ruta.lower().endswith(".md") or "Markdown" in (filtro or ""):
                Path(ruta).write_text(manager.exportar_markdown(sid), encoding="utf-8")
            else:
                Path(ruta).write_text(
                    json.dumps(manager.exportar_json(sid), ensure_ascii=False, indent=2),
                    encoding="utf-8")
            self.lbl_estado.setText("Sesión exportada")
        except Exception as exc:
            self._caja(QMessageBox.Warning, "Exportar", str(exc)).exec()

    def _importar(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar sesión", "",
                                              "JSON (*.json)")
        if not ruta:
            return
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
            nuevo = manager.importar(datos)
            self._refrescar()
            self.lbl_estado.setText(f"Importada: {nuevo.get('title') or nuevo.get('id')}")
            self.cambiada.emit()
        except Exception as exc:
            self._caja(QMessageBox.Warning, "Importar", str(exc)).exec()

    def _comprimir(self):
        try:
            total = manager.comprimir_antiguas()
            self.lbl_estado.setText(f"Archivos comprimidos: {total}")
        except Exception as exc:
            self.lbl_estado.setText(f"Error al comprimir: {exc}")

    def _eliminar(self):
        sid = self._sid()
        if not sid:
            return
        s = manager.obtener(sid) or {}
        caja = self._caja(
            QMessageBox.Question, "Eliminar sesión",
            f"¿Eliminar «{s.get('title') or sid}» definitivamente?",
            QMessageBox.Yes | QMessageBox.No)
        caja.setDefaultButton(QMessageBox.No)
        if caja.exec() != QMessageBox.Yes:
            return
        manager.eliminar(sid)
        self._refrescar()
        self.cambiada.emit()
