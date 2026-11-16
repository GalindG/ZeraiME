"""Pestaña MCP: buscar, instalar y administrar servidores MCP."""
from __future__ import annotations

import shutil
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QComboBox, QScrollArea, QSizePolicy,
                               QMessageBox, QInputDialog, QProgressBar)

from services.mcp import assistant, catalog, config, discovery, installer, manager, store
from view_qt import motor_aero as M


class PanelMCP(QWidget):
    resultado = Signal(str)
    refrescar = Signal()
    progreso = Signal(bool, str)

    def __init__(self, nombre, parent=None):
        super().__init__(parent)
        self._nombre = nombre
        t = M.tok(nombre)
        self._t = t
        self.resultado.connect(self._mostrar_resultado)
        self.refrescar.connect(self._refrescar)
        self.progreso.connect(self._set_progreso)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(5)
        lay.addWidget(M.titulo_glow("MCP"))
        self.lbl_estado = QLabel("")
        self.lbl_estado.setWordWrap(True)
        lay.addWidget(self.lbl_estado)
        fila = QHBoxLayout()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Godot, Blender, Proteus…")
        self.ed_buscar.returnPressed.connect(self._buscar)
        b_buscar = M.BotonGel("Buscar MCP", t["tab"])
        b_buscar.clicked.connect(self._buscar)
        self.combo_cat = QComboBox()
        self.combo_cat.addItem("Todo")
        self.combo_cat.currentTextChanged.connect(lambda _: self._refrescar())
        self.ed_buscar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.ed_buscar.setMinimumWidth(120)
        self.ed_buscar.setClearButtonEnabled(True)
        fila.addWidget(self.combo_cat)
        fila.addWidget(self.ed_buscar, 1)
        lay.addLayout(fila)
        acciones = QHBoxLayout()
        acciones.setSpacing(4)
        acciones.addWidget(b_buscar, 1)
        b_cat = M.BotonGel("Actualizar catálogo", t["tab"])
        b_cat.clicked.connect(self._actualizar_catalogo)
        acciones.addWidget(b_cat, 1)
        lay.addLayout(acciones)
        self.lbl_resultado = QLabel("")
        self.lbl_resultado.setWordWrap(True)
        self.lbl_resultado.setStyleSheet("font-size:10px;")
        lay.addWidget(self.lbl_resultado)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(5)
        self.barra.hide()
        lay.addWidget(self.barra)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.contenido = QWidget()
        self.lista = QVBoxLayout(self.contenido)
        self.lista.setContentsMargins(2, 2, 2, 2)
        self.lista.setSpacing(4)
        self.scroll.setWidget(self.contenido)
        lay.addWidget(self.scroll, 1)
        self._candidatos = []
        self._refrescar()
        self.iniciar_catalogo()

    def set_tema(self, nombre):
        self._nombre = nombre
        self._t = M.tok(nombre)
        for b in self.findChildren(M.BotonGel):
            if not b.objectName().startswith("eli"):
                b._a = M._c(self._t["tab"]).lighter(160).name()
                b._b = self._t["tab"]
            b.update()
        self.update()

    def _limpiar(self):
        while self.lista.count():
            item = self.lista.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _cabecera_servidor(self, entry):
        card = M.TarjetaCristal()
        v = QVBoxLayout(card)
        titulo = QLabel(f"{entry.get('titulo') or entry['id']}  v{entry.get('version', '?')}")
        titulo.setWordWrap(True)
        titulo.setStyleSheet("font-weight:bold;")
        v.addWidget(titulo)
        estado = entry.get("estado", "desconocido")
        activo = "activo" if entry.get("enabled", True) else "deshabilitado"
        detalle = QLabel(f"{activo} · {estado} · {entry.get('fuente', '')}")
        detalle.setWordWrap(True)
        detalle.setStyleSheet("font-size:10px;")
        v.addWidget(detalle)
        tools = ", ".join(entry.get("tools") or []) or "sin tools detectadas"
        lbl_tools = QLabel("Tools: " + tools)
        lbl_tools.setWordWrap(True)
        lbl_tools.setStyleSheet("font-size:10px;")
        v.addWidget(lbl_tools)
        if entry.get("ultimo_error"):
            err = QLabel(str(entry["ultimo_error"])[:500])
            err.setWordWrap(True)
            err.setStyleSheet("font-size:10px;color:#c0392b;")
            v.addWidget(err)
        h = QHBoxLayout()
        b_toggle = M.BotonGel("Desactivar" if entry.get("enabled", True) else "Activar",
                              self._t["tab"], alto=22)
        b_toggle.clicked.connect(lambda _=False, e=entry: self._toggle(e))
        h.addWidget(b_toggle)
        b_test = M.BotonGel("Probar", self._t["tab"], alto=22)
        b_test.clicked.connect(lambda _=False, e=entry: self._probar(e))
        h.addWidget(b_test)
        b_upd = M.BotonGel("Actualizar", self._t["tab"], alto=22)
        b_upd.clicked.connect(lambda _=False, e=entry: self._actualizar(e))
        h.addWidget(b_upd)
        b_logs = M.BotonGel("Logs", self._t["tab"], alto=22)
        b_logs.clicked.connect(lambda _=False, e=entry: self._logs(e))
        h.addWidget(b_logs)
        b_env = M.BotonGel("Variables", self._t["tab"], alto=22)
        b_env.clicked.connect(lambda _=False, e=entry: self._variables(e))
        h.addWidget(b_env)
        b_tools = M.BotonGel("Ver tools", self._t["tab"], alto=22)
        b_tools.clicked.connect(lambda _=False, e=entry: self._ver_tools(e))
        h.addWidget(b_tools)
        b_del = M.BotonGel("Desinstalar", "#B94A48", alto=22, peligro=True)
        b_del.setObjectName("eli_mcp")
        b_del.clicked.connect(lambda _=False, e=entry: self._desinstalar(e))
        h.addWidget(b_del)
        h.addStretch(1)
        v.addLayout(h)
        return card

    def iniciar_catalogo(self):
        store.actualizar_en_segundo_plano(lambda _d: self.refrescar.emit())

    def _actualizar_catalogo(self):
        self.lbl_estado.setText("Actualizando catálogo MCP…")
        store.actualizar_en_segundo_plano(lambda _d: self.refrescar.emit())

    def _refrescar(self):
        self._limpiar()
        self.lbl_resultado.setText("")
        api = config.api_activa()
        self.lbl_estado.setText(
            store.resumen() + (" · API activa" if api else
                               " · MCP requiere API para ejecutar"))
        categorias = ["Todo"] + store.categorias()
        actual = self.combo_cat.currentText()
        self.combo_cat.blockSignals(True)
        self.combo_cat.clear()
        self.combo_cat.addItems(categorias)
        self.combo_cat.setCurrentText(actual if actual in categorias else "Todo")
        self.combo_cat.blockSignals(False)
        candidatos = store.por_categoria(self.combo_cat.currentText())
        if candidatos:
            self.lista.addWidget(QLabel("Tienda MCP"))
            for cand in candidatos[:24]:
                self.lista.addWidget(self._cabecera_candidato(cand))
        else:
            self.lista.addWidget(QLabel("Catálogo vacío o sin internet. "
                                        "Pulsa Actualizar catálogo."))
        servidores = catalog.listar()
        if servidores:
            self.lista.addWidget(QLabel("Instalados"))
            for entry in sorted(servidores, key=lambda x: x.get("titulo", x["id"])):
                self.lista.addWidget(self._cabecera_servidor(entry))
        self.lista.addStretch(1)

    def _cabecera_candidato(self, cand):
        card = M.TarjetaCristal()
        v = QVBoxLayout(card)
        titulo = QLabel(f"{cand.get('titulo')}  v{cand.get('version')}")
        titulo.setWordWrap(True)
        titulo.setStyleSheet("font-weight:bold;")
        v.addWidget(titulo)
        desc = QLabel(str(cand.get("descripcion") or "")[:220])
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size:10px;")
        v.addWidget(desc)
        meta = QLabel(f"{cand.get('categoria', 'otros')} · {cand.get('fuente')} · "
                      f"{cand.get('install_kind')}")
        meta.setStyleSheet("font-size:9px;")
        meta.setWordWrap(True)
        v.addWidget(meta)
        b = M.BotonGel("Instalar", self._t["tab"], alto=22)
        b.clicked.connect(lambda _=False, c=cand: self._instalar(c))
        v.addWidget(b)
        return card

    def _buscar(self):
        termino = self.ed_buscar.text().strip()
        if not termino:
            return
        self.lbl_resultado.setText("Buscando…")
        locales = store.buscar(termino)
        if locales:
            self._candidatos = locales[:3]
            self._mostrar_resultado(discovery.formatear_candidatos(self._candidatos))
            return
        threading.Thread(target=self._trabajo_buscar, args=(termino,),
                         daemon=True).start()

    def _trabajo_buscar(self, termino):
        try:
            candidatos = discovery.buscar(termino, 3)
            texto = discovery.formatear_candidatos(candidatos)
            self._candidatos = candidatos
            config.guardar_pendiente({"termino": termino, "candidatos": candidatos})
            self.resultado.emit(texto)
        except Exception as exc:
            self.resultado.emit(f"No pude buscar MCP: {type(exc).__name__}: {exc}")

    def _mostrar_resultado(self, texto):
        self.lbl_resultado.setText(texto)
        if self._candidatos:
            self._limpiar()
            for i, cand in enumerate(self._candidatos, 1):
                card = M.TarjetaCristal()
                v = QVBoxLayout(card)
                titulo = QLabel(f"{i}. {cand.get('titulo')} v{cand.get('version')}")
                titulo.setWordWrap(True)
                titulo.setStyleSheet("font-weight:bold;")
                v.addWidget(titulo)
                desc = QLabel(str(cand.get("descripcion") or "")[:350])
                desc.setWordWrap(True)
                desc.setStyleSheet("font-size:10px;")
                v.addWidget(desc)
                fuente = QLabel(f"{cand.get('fuente')} · {cand.get('install_kind')} · "
                                f"{cand.get('repositorio') or cand.get('website') or ''}")
                fuente.setWordWrap(True)
                fuente.setStyleSheet("font-size:9px;")
                v.addWidget(fuente)
                b = M.BotonGel(f"Instalar el {i}", self._t["tab"], alto=22)
                b.clicked.connect(lambda _=False, c=cand: self._instalar(c))
                v.addWidget(b)
                self.lista.addWidget(card)
            self.lista.addStretch(1)
            self._candidatos = []

    def _instalar(self, candidato):
        detalle = (
            f"{candidato.get('titulo')} v{candidato.get('version')}\n"
            f"Fuente: {candidato.get('fuente')}\n"
            f"Tipo: {candidato.get('install_kind')}\n"
            f"Repo: {candidato.get('repositorio') or candidato.get('website') or 'n/d'}\n\n"
            "Se instalará en una carpeta aislada de ZeraiME. ¿Continuar?")
        if QMessageBox.question(self, "Instalar MCP", detalle) != QMessageBox.Yes:
            return
        faltan = installer.runtime_faltante(candidato)
        if faltan:
            if QMessageBox.question(
                    self, "Runtime necesario",
                    "Falta " + ", ".join(faltan) + " para este MCP.\n"
                    "¿Instalarlo ahora?") != QMessageBox.Yes:
                return
        self.progreso.emit(True, "Instalando MCP…")
        threading.Thread(target=self._trabajo_instalar, args=(candidato,),
                         daemon=True).start()

    def _set_progreso(self, activo, texto=""):
        self.barra.setVisible(bool(activo))
        if texto:
            self.lbl_estado.setText(texto)

    def _trabajo_instalar(self, candidato):
        try:
            for runtime in installer.runtime_faltante(candidato):
                res = installer.instalar_runtime(runtime, lambda _d: True)
                if not res.get("ok"):
                    self.resultado.emit(
                        f"No pude instalar {runtime}: {res.get('error') or res.get('salida', '')[-400:]}")
                    self.refrescar.emit()
                    return
                try:
                    from services.tools.entorno import refrescar_path
                    refrescar_path()
                except Exception:
                    pass
            res = installer.instalar(candidato, lambda _d: True)
            if not res.get("ok"):
                self.resultado.emit("No pude instalar el MCP: " + str(res.get("error")))
                self.refrescar.emit()
                return
            entry = res["entry"]
            val = manager.validar(entry["id"])
            if not val.get("ok"):
                catalog.eliminar(entry["id"])
                self.resultado.emit("El MCP no respondió: " + str(val.get("error")))
                self.refrescar.emit()
                return
            manager.registrar_tools(entry)
            self.resultado.emit(
                f"Instalado {entry.get('titulo')} v{entry.get('version')}. "
                f"Tools: {', '.join(val.get('entry', {}).get('tools') or []) or 'ninguna'}")
            self.refrescar.emit()
        except Exception as exc:
            self.resultado.emit(f"Error instalando MCP: {type(exc).__name__}: {exc}")
            self.refrescar.emit()
        finally:
            self.progreso.emit(False, "")

    def _toggle(self, entry):
        activo = not entry.get("enabled", True)
        catalog.activar(entry["id"], activo)
        if activo:
            manager.registrar_tools(catalog.obtener(entry["id"]))
        else:
            manager.detener(entry["id"])
            manager.desregistrar(entry["id"])
        self._refrescar()

    def _probar(self, entry):
        res = manager.validar(entry["id"])
        self.lbl_resultado.setText("OK: " + ", ".join(
            t.name for t in res.get("tools", [])) if res.get("ok")
            else "Error: " + str(res.get("error")))
        self._refrescar()

    def _actualizar(self, entry):
        if QMessageBox.question(
                self, "Actualizar MCP",
                f"¿Buscar e instalar la última versión de "
                f"{entry.get('titulo') or entry['id']}?") != QMessageBox.Yes:
            return
        self.lbl_estado.setText("Actualizando MCP…")
        threading.Thread(target=self._trabajo_actualizar, args=(entry,),
                         daemon=True).start()

    def _trabajo_actualizar(self, entry):
        try:
            res = assistant.actualizar(entry["id"], lambda _a, _d: True)
            if res.get("ok"):
                self.resultado.emit(res.get("texto") or "Actualizado.")
            else:
                self.resultado.emit("No se pudo actualizar: " + str(res.get("texto")))
        except Exception as exc:
            self.resultado.emit(f"Error actualizando MCP: {type(exc).__name__}: {exc}")
        self.refrescar.emit()

    def _logs(self, entry):
        datos = manager.estado(entry["id"])
        lineas = list(datos.get("logs") or [])
        if datos.get("error"):
            lineas.append("ERROR: " + str(datos["error"]))
        if entry.get("ultimo_error"):
            lineas.append("Último error: " + str(entry["ultimo_error"]))
        QMessageBox.information(
            self, "Logs MCP",
            "\n".join(str(x) for x in lineas[-100:]) or "Sin logs disponibles.")

    def _variables(self, entry):
        specs = [s for s in (entry.get("env_spec") or [])
                 if isinstance(s, dict) and s.get("name")]
        if not specs:
            QMessageBox.information(self, "Variables MCP",
                                    "Este MCP no declara variables de entorno.")
            return
        from services.mcp import secrets
        env = secrets.desproteger_env(entry.get("env") or {})
        for spec in specs:
            nombre = str(spec.get("name"))
            actual = env.get(nombre, "")
            valor, ok = QInputDialog.getText(
                self, "Variable MCP",
                f"{nombre}\n{spec.get('description') or ''}",
                QLineEdit.Password if spec.get("isSecret") else QLineEdit.Normal,
                actual)
            if not ok:
                return
            env[nombre] = valor
        catalog.actualizar(entry["id"], env=secrets.proteger_env(env))
        self.lbl_resultado.setText("Variables guardadas y cifradas.")
        self._refrescar()

    def _ver_tools(self, entry):
        tools = manager.listar_tools(entry["id"])
        self.lbl_resultado.setText("Tools: " + (", ".join(tools) or "ninguna"))

    def _desinstalar(self, entry):
        if QMessageBox.question(
                self, "Desinstalar MCP",
                f"¿Desinstalar {entry.get('titulo') or entry['id']}?") != QMessageBox.Yes:
            return
        manager.detener(entry["id"])
        manager.desregistrar(entry["id"])
        catalog.eliminar(entry["id"])
        try:
            shutil.rmtree(config.directorio_servidor(entry["id"]),
                          ignore_errors=True)
        except OSError:
            pass
        self._refrescar()
