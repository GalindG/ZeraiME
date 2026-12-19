"""Diálogos de acciones: internet, documentos, conversión, archivos y Office."""
import os
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QComboBox, QTextEdit, QCheckBox, QSpinBox, QFileDialog,
                               QMessageBox, QPushButton, QWidget)

from model.config_manager import cargar_configuracion
from view_qt import motor_aero as M
from services.tools import avanzado, conversor, documentos, office_live


def _base():
    cfg = cargar_configuracion()
    ruta = cfg.get("ruta_archivos") or ""
    if Path(ruta).is_dir():
        return Path(ruta)
    return Path.home() / "Downloads"


def _tema():
    return M.tok(cargar_configuracion().get("tema_interfaz", "Frutiger Aero"))


def _secciones(texto):
    secciones = []
    actual = None
    for linea in str(texto or "").splitlines():
        limpia = linea.rstrip()
        if limpia.startswith("#"):
            actual = {"titulo": limpia.lstrip("#").strip(), "texto": "", "bullets": []}
            secciones.append(actual)
        elif limpia.startswith(("- ", "* ")):
            if actual is None:
                actual = {"titulo": "Contenido", "texto": "", "bullets": []}
                secciones.append(actual)
            actual["bullets"].append(limpia[2:].strip())
        else:
            if actual is None:
                actual = {"titulo": "Contenido", "texto": "", "bullets": []}
                secciones.append(actual)
            actual["texto"] += limpia + "\n"
    if not secciones:
        secciones = [{"titulo": "Contenido", "texto": str(texto or "")}]
    for sec in secciones:
        sec["texto"] = sec["texto"].strip()
    return secciones


def _filas_excel(texto):
    filas = []
    for linea in str(texto or "").splitlines():
        if not linea.strip():
            continue
        if "\t" in linea:
            filas.append([c.strip() for c in linea.split("\t")])
        else:
            filas.append([c.strip() for c in linea.split(",")])
    return filas


class _DialogoBase(QDialog):
    resultado = Signal(str)
    registra_pdf = False
    contexto_pdf = None
    aviso_pdf = None

    def __init__(self, titulo, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.t = _tema()
        fondo = self.t['master_b']
        campo = "#f3fbff"
        texto_campo = "#103447"
        texto_claro = "#f4fcff"
        borde = "#7fc8ff"
        self.setStyleSheet(
            f"QDialog{{background:{fondo};color:{texto_claro};}}"
            f"QLabel{{color:{texto_claro};background:transparent;}}"
            f"QLineEdit,QTextEdit,QComboBox,QSpinBox{{background:{campo};"
            f"color:{texto_campo};border:1px solid {borde};"
            "border-radius:5px;padding:4px;selection-background-color:#1b86e0;"
            "selection-color:#ffffff;}"
            f"QComboBox QAbstractItemView{{background:{campo};color:{texto_campo};"
            "selection-background-color:#1b86e0;selection-color:#ffffff;}"
            f"QCheckBox{{color:{texto_claro};background:transparent;}}"
            "QToolTip{background:#101820;color:#ffffff;border:1px solid #7fc8ff;}")
        self._layout = QVBoxLayout(self)
        self._layout.setSpacing(6)
        self.resultado.connect(self._mostrar_resultado)

    def _titulo(self, texto):
        titulo = M.titulo_glow(texto, 11)
        titulo.setStyleSheet(
            "font-size:11px;font-weight:bold;background:transparent;color:#f4fcff;")
        self._layout.addWidget(titulo)

    def _entrada(self, texto="", placeholder=""):
        e = QLineEdit(texto)
        e.setPlaceholderText(placeholder)
        self._layout.addWidget(e)
        return e

    def _boton(self, texto, color=None, fn=None, peligro=False):
        b = M.BotonGel(texto, color or self.t["tab"], alto=24, peligro=peligro)
        if fn:
            b.clicked.connect(fn)
        return b

    def _resultado_box(self):
        self.salida = QTextEdit()
        self.salida.setReadOnly(True)
        self.salida.setMinimumHeight(120)
        self._layout.addWidget(self.salida)
        return self.salida

    def _mostrar_resultado(self, texto):
        self.salida.setPlainText(str(texto))
        self.salida.verticalScrollBar().setValue(self.salida.verticalScrollBar().maximum())

    def _hilo(self, fn):
        contexto, aviso = self.contexto_pdf, self.aviso_pdf

        def trabajo():
            from services.pdf_sesion import observar
            from services.run_context import usar
            try:
                with usar(contexto), observar(aviso):
                    self.resultado.emit(str(fn()))
            except Exception as exc:
                self.resultado.emit(f"ERROR: {type(exc).__name__}: {exc}")
        threading.Thread(target=trabajo, daemon=True).start()


class DialogoInternet(_DialogoBase):
    def __init__(self, modo="Buscar", parent=None):
        super().__init__("Internet", parent)
        self._titulo("Internet")
        self.modo = QComboBox()
        self.modo.addItems(["Buscar", "Investigar", "Leer URL", "Descargar URL", "Descargar vídeo/audio",
                            "Buscar imágenes", "Abrir URL"])
        self.modo.setCurrentText(modo)
        self._layout.addWidget(self.modo)
        self.entrada = self._entrada(placeholder="Consulta o URL")
        self._layout.addWidget(QLabel("Destino de descarga (opcional)"))
        fila = QHBoxLayout()
        self.destino = QLineEdit()
        self.destino.setPlaceholderText("Vacío = Downloads/proyecto")
        b = self._boton("Elegir…", fn=self._elegir_destino)
        fila.addWidget(self.destino, 1)
        fila.addWidget(b)
        self._layout.addLayout(fila)
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Ejecutar", fn=self._ejecutar)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(520, 380)

    def _elegir_destino(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar como", str(_base()))
        if ruta:
            self.destino.setText(ruta)

    def _ejecutar(self):
        consulta = self.entrada.text().strip()
        if not consulta and self.modo.currentText() != "Abrir URL":
            QMessageBox.information(self, "Internet", "Escribe una consulta o URL.")
            return
        modo = self.modo.currentText()
        destino = self.destino.text().strip()
        self.btn.setEnabled(False)
        self.resultado.emit("Trabajando…")

        def trabajo():
            if modo == "Abrir URL":
                webbrowser.open(consulta)
                return f"Abierta en el navegador: {consulta}"
            if modo == "Investigar":
                from services.investigacion import investigar
                return investigar(consulta, profundidad="completa")
            if modo == "Buscar":
                from services.tools.catalogo import _h_buscar_web
                return _h_buscar_web({"consulta": consulta})
            if modo == "Leer URL":
                from services.tools.catalogo import _h_leer_web
                return _h_leer_web({"url": consulta})
            if modo == "Buscar imágenes":
                from services.tools.catalogo import _h_buscar_imagenes
                return _h_buscar_imagenes({"consulta": consulta, "cantidad": 8})
            if modo == "Descargar vídeo/audio":
                from services.tools.media import descargar_media
                carpeta = destino or str(_base())
                if Path(carpeta).suffix:
                    carpeta = str(Path(carpeta).parent)
                return "OK descargado: " + descargar_media(consulta, carpeta, solo_audio=True)
            if modo == "Descargar URL":
                from services.tools.descargas import _h_descargar
                if not destino:
                    from urllib.parse import urlsplit
                    nombre = Path(urlsplit(consulta).path).name or "descarga.bin"
                    destino = str(_base() / nombre)
                r = _h_descargar({"url": consulta, "destino": destino, "reemplazar": True})
                return getattr(r, "mensaje", str(r))
            return "Modo desconocido."

        self._hilo(trabajo)

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


class DialogoConvertir(_DialogoBase):
    registra_pdf = True

    def __init__(self, parent=None):
        super().__init__("Convertir archivos", parent)
        self._titulo("Convertir archivos")
        self.origenes = []
        fila = QHBoxLayout()
        self.lbl_origenes = QLabel("Sin archivos")
        self.lbl_origenes.setWordWrap(True)
        b = self._boton("Elegir archivos…", fn=self._elegir)
        fila.addWidget(self.lbl_origenes, 1)
        fila.addWidget(b)
        self._layout.addLayout(fila)
        self._layout.addWidget(QLabel("Formato de destino"))
        self.formato = QComboBox()
        formatos = conversor.formatos()
        todos = sorted({f for grupo in formatos.values() for f in grupo})
        self.formato.addItems(todos)
        self.formato.setCurrentText("jpg")
        self._layout.addWidget(self.formato)
        self._layout.addWidget(QLabel("Carpeta de salida"))
        fila2 = QHBoxLayout()
        self.salida_dir = QLineEdit(str(_base()))
        b2 = self._boton("Elegir…", fn=self._elegir_dir)
        fila2.addWidget(self.salida_dir, 1)
        fila2.addWidget(b2)
        self._layout.addLayout(fila2)
        fila3 = QHBoxLayout()
        fila3.addWidget(QLabel("Calidad"))
        self.calidad = QSpinBox()
        self.calidad.setRange(10, 100)
        self.calidad.setValue(90)
        fila3.addWidget(self.calidad)
        fila3.addWidget(QLabel("Ancho (opcional)"))
        self.ancho = QLineEdit()
        self.ancho.setPlaceholderText("px")
        fila3.addWidget(self.ancho)
        self._layout.addLayout(fila3)
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Convertir", fn=self._convertir)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(560, 430)

    def _elegir(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Archivos a convertir", str(_base()))
        if rutas:
            self.origenes = rutas
            self.lbl_origenes.setText(f"{len(rutas)} archivo(s): " +
                                      ", ".join(Path(r).name for r in rutas[:5]))

    def _elegir_dir(self):
        ruta = QFileDialog.getExistingDirectory(self, "Carpeta de salida", self.salida_dir.text())
        if ruta:
            self.salida_dir.setText(ruta)

    def _convertir(self):
        if not self.origenes:
            QMessageBox.information(self, "Convertir", "Elige al menos un archivo.")
            return
        formato = self.formato.currentText()
        calidad = self.calidad.value()
        ancho = int(self.ancho.text()) if self.ancho.text().strip().isdigit() else None
        origenes = list(self.origenes)
        destino = self.salida_dir.text().strip() or str(_base())
        self.btn.setEnabled(False)
        self.salida.setPlainText("Convirtiendo…")

        def trabajo():
            from services.confirmaciones import confirmaciones
            with confirmaciones(lambda n, d: True):
                resultados = conversor.convertir_lote(
                    origenes, destino, formato, calidad, ancho)
            lineas = []
            for r in resultados:
                if r.get("ok"):
                    lineas.append("OK " + ", ".join(r.get("salidas") or []))
                else:
                    lineas.append("ERROR " + str(r.get("error")))
            return "\n".join(lineas)
        self._hilo(trabajo)

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


class DialogoDocumento(_DialogoBase):
    registra_pdf = True

    TIPOS = {
        "Word": ("docx", "documento.docx"),
        "Excel": ("xlsx", "libro.xlsx"),
        "PowerPoint": ("pptx", "presentacion.pptx"),
        "PDF simple": ("pdf", "documento.pdf"),
        "PDF con LaTeX": ("latex", "documento.pdf"),
    }

    def __init__(self, tipo="PDF con LaTeX", parent=None):
        super().__init__("Crear documento", parent)
        self._titulo("Crear documento")
        self.tipo = QComboBox()
        self.tipo.addItems(list(self.TIPOS))
        for nombre, (_, archivo) in self.TIPOS.items():
            if nombre.lower().startswith(tipo.lower()):
                self.tipo.setCurrentText(nombre)
                break
        else:
            self.tipo.setCurrentText(tipo if tipo in self.TIPOS else "PDF con LaTeX")
        self.tipo.currentTextChanged.connect(self._cambiar_tipo)
        self._layout.addWidget(self.tipo)
        self.titulo_doc = self._entrada("", "Título")
        self.autor = self._entrada("", "Autor")
        self._layout.addWidget(QLabel("Contenido (# títulos, - viñetas)"))
        self.contenido = QTextEdit()
        self.contenido.setMinimumHeight(130)
        self.contenido.setPlainText("# Introducción\nEscribe aquí el contenido.\n\n- Primera idea\n- Segunda idea")
        self._layout.addWidget(self.contenido)
        self.margenes = QLineEdit("2.5cm")
        self.interlineado = QLineEdit("1.15")
        self.consultar = QCheckBox("Investigar en internet (LaTeX)")
        self.portada = QCheckBox("Incluir portada")
        self.portada.setChecked(True)
        self.imagenes = []
        self.fila_imagenes = QWidget()
        fi = QHBoxLayout(self.fila_imagenes)
        fi.setContentsMargins(0, 0, 0, 0)
        self.lbl_imagenes = QLabel("Sin imágenes (logo.png irá a la portada)")
        self.lbl_imagenes.setWordWrap(True)
        b_img = self._boton("Adjuntar imágenes…", fn=self._elegir_imagenes)
        b_quitar = self._boton("Quitar", fn=self._limpiar_imagenes)
        fi.addWidget(self.lbl_imagenes, 1)
        fi.addWidget(b_img)
        fi.addWidget(b_quitar)
        self._layout.addWidget(self.fila_imagenes)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Márgenes"))
        fila.addWidget(self.margenes)
        fila.addWidget(QLabel("Interlineado"))
        fila.addWidget(self.interlineado)
        self._layout.addLayout(fila)
        self._layout.addWidget(self.consultar)
        self._layout.addWidget(self.portada)
        fila2 = QHBoxLayout()
        self.ruta = QLineEdit(str(_base() / "documento.pdf"))
        b = self._boton("Guardar como…", fn=self._elegir)
        b.setMinimumWidth(128)
        fila2.addWidget(self.ruta, 1)
        fila2.addWidget(b)
        self._layout.addLayout(fila2)
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Crear", fn=self._crear)
        abrir = self._boton("Abrir", fn=self._abrir)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addWidget(abrir)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(600, 620)
        self._cambiar_tipo()

    def _cambiar_tipo(self, *_):
        tipo = self.tipo.currentText()
        _, archivo = self.TIPOS.get(tipo, ("pdf", "documento.pdf"))
        actual = Path(self.ruta.text())
        self.ruta.setText(str(actual.with_name(archivo)))
        self.fila_imagenes.setVisible(tipo in (
            "PDF simple", "PDF con LaTeX", "Word", "PowerPoint"))
        self._actualizar_imagenes()

    def _elegir_imagenes(self):
        rutas, _ = QFileDialog.getOpenFileNames(
            self, "Imágenes para el PDF", str(_base()),
            "Imágenes (*.png *.jpg *.jpeg *.gif *.webp *.bmp)")
        for ruta in rutas:
            if ruta not in self.imagenes and len(self.imagenes) < 8:
                self.imagenes.append(ruta)
        self._actualizar_imagenes()

    def _limpiar_imagenes(self):
        self.imagenes = []
        self._actualizar_imagenes()

    def _actualizar_imagenes(self):
        if not self.imagenes:
            tipo = self.tipo.currentText()
            pista = ("logo.png irá a la portada"
                     if tipo in ("PDF simple", "PDF con LaTeX")
                     else "se insertarán en el documento")
            self.lbl_imagenes.setText(f"Sin imágenes ({pista})")
            return
        self.lbl_imagenes.setText("Imágenes: " + ", ".join(
            Path(r).name for r in self.imagenes))

    def _elegir(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar documento", self.ruta.text())
        if ruta:
            self.ruta.setText(ruta)

    def _crear(self):
        tipo = self.tipo.currentText()
        ruta = self.ruta.text().strip()
        titulo = self.titulo_doc.text().strip() or "Documento"
        autor = self.autor.text().strip()
        texto = self.contenido.toPlainText()
        secciones = _secciones(texto)
        from services.tareas_documentos import (_clasificar_imagenes,
                                                _insertar_imagenes)
        usa_imagenes = tipo in ("PDF simple", "PDF con LaTeX", "Word",
                                "PowerPoint")
        logo, contenido_imgs = _clasificar_imagenes(
            self.imagenes if usa_imagenes else [])
        if tipo in ("Word", "PowerPoint") and logo:
            contenido_imgs.insert(0, logo)
            logo = None
        if contenido_imgs:
            _insertar_imagenes(secciones, contenido_imgs)
        self.btn.setEnabled(False)
        self.resultado.emit("Creando documento…")

        def trabajo():
            if tipo == "Excel":
                return documentos.crear_xlsx(ruta, {"Datos": _filas_excel(texto)})
            if tipo == "PowerPoint":
                return documentos.crear_pptx(ruta, titulo, secciones, autor)
            if tipo == "Word":
                return documentos.crear_word(ruta, titulo, secciones, autor)
            if tipo == "PDF simple":
                return documentos.crear_pdf(ruta, titulo, secciones, autor,
                                            self.portada.isChecked(),
                                            imagen_portada=logo)
            from services.tools.latex_pdf import crear_pdf_latex
            r = crear_pdf_latex(ruta, titulo, autor, secciones,
                                self.margenes.text().strip() or "2.5cm",
                                self.interlineado.text().strip() or "1.15",
                                self.portada.isChecked(), self.consultar.isChecked(), titulo,
                                imagen_portada=logo)
            if not r.get("ok"):
                return "ERROR LaTeX:\n" + (r.get("error") or "")[-4000:]
            return r.get("pdf")
        self._hilo(trabajo)

    def _abrir(self):
        ruta = Path(self.ruta.text())
        if ruta.exists():
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


class DialogoArchivos(_DialogoBase):
    ACCIONES = ["Renombrar lote", "Duplicados", "Comprimir ZIP", "Extraer ZIP",
                "Hash", "Uso de disco"]

    def __init__(self, accion="Renombrar lote", parent=None):
        super().__init__("Archivos", parent)
        self._titulo("Utilidades de archivos")
        self.accion = QComboBox()
        self.accion.addItems(self.ACCIONES)
        self.accion.setCurrentText(accion)
        self._layout.addWidget(self.accion)
        self.carpeta = self._entrada(str(_base()), "Carpeta o archivo")
        self.buscar = self._entrada("", "Buscar texto (renombrar)")
        self.reemplazar = self._entrada("", "Reemplazar por")
        self.destino = self._entrada("", "Destino ZIP / extracción")
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Ejecutar", fn=self._ejecutar)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(540, 400)

    def _ejecutar(self):
        from services.tools import archivos_util as au
        accion = self.accion.currentText()
        carpeta = self.carpeta.text().strip()
        self.btn.setEnabled(False)
        self.resultado.emit("Trabajando…")

        def trabajo():
            if accion == "Renombrar lote":
                cambios = au.renombrar_lote(carpeta, self.buscar.text(), self.reemplazar.text())
                return f"Renombrados: {len(cambios)}\n" + "\n".join(
                    f"{a} -> {b}" for a, b in cambios[:40])
            if accion == "Duplicados":
                grupos = au.duplicados(carpeta)
                return (f"Grupos duplicados: {len(grupos)}\n" +
                        "\n".join(" | ".join(str(x) for x in g) for g in grupos[:30]))
            if accion == "Comprimir ZIP":
                return str(au.comprimir_zip([carpeta], self.destino.text() or "salida.zip"))
            if accion == "Extraer ZIP":
                return str(au.descomprimir(carpeta, self.destino.text() or "."))
            if accion == "Hash":
                return str(au.hash_archivo(au.resolver_entrada(carpeta)))
            return str(au.uso_disco(carpeta))
        self._hilo(trabajo)

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


class DialogoOffice(_DialogoBase):
    registra_pdf = True

    def __init__(self, parent=None, enviar=None):
        super().__init__("Office en vivo", parent)
        self.enviar = enviar
        self._titulo("Office en vivo")
        fila = QHBoxLayout()
        self.archivo = QLineEdit()
        self.archivo.setPlaceholderText("PowerPoint, Word o Excel del proyecto")
        b = self._boton("Elegir…", fn=self._elegir)
        fila.addWidget(self.archivo, 1)
        fila.addWidget(b)
        self._layout.addLayout(fila)
        self._layout.addWidget(QLabel("Instrucción para modificar el documento"))
        self.instruccion = QTextEdit()
        self.instruccion.setMinimumHeight(100)
        self.instruccion.setPlainText("Cambia el título de la diapositiva 1 y añade una diapositiva con ideas.")
        self._layout.addWidget(self.instruccion)
        self._resultado_box()
        acciones = QHBoxLayout()
        b_enviar = self._boton("Enviar a Zerai", fn=self._enviar)
        b_pdf = self._boton("Exportar PDF", fn=self._pdf)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(b_enviar)
        acciones.addWidget(b_pdf)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(560, 420)

    def _elegir(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Documento de Office", str(_base()),
            "Office (*.pptx *.docx *.xlsx *.xlsm *.ppt *.doc *.xls)")
        if ruta:
            self.archivo.setText(ruta)

    def _enviar(self):
        if not self.enviar:
            return
        archivo = self.archivo.text().strip()
        if not archivo:
            QMessageBox.information(self, "Office", "Elige un archivo.")
            return
        texto = self.instruccion.toPlainText().strip()
        prompt = (f"Trabaja sobre el documento existente {archivo} con la herramienta "
                  f"office_editar. Instrucción: {texto}. Verifica el resultado y exporta "
                  f"a PDF si tiene sentido.")
        self.enviar(prompt)
        self.close()

    def _pdf(self):
        if not self.archivo.text().strip():
            return
        self.resultado.emit("Exportando…")

        def trabajo():
            from services.tools.archivos_util import resolver_salida
            from services.confirmaciones import confirmaciones
            destino = resolver_salida(Path(self.archivo.text()).with_suffix(".pdf"))
            with confirmaciones(lambda n, d: True):
                return str(office_live.exportar_pdf(self.archivo.text().strip(), destino))
        self._hilo(trabajo)


class DialogoPDF(_DialogoBase):
    registra_pdf = True
    ACCIONES = ["Unir PDFs", "Dividir PDF", "Rotar PDF", "Comprimir PDF",
                "Imágenes a PDF", "Editar PDF", "Aplicar OCR", "Reconstruir escaneo"]

    def __init__(self, parent=None):
        super().__init__("Operar PDF", parent)
        self._titulo("Operar PDF")
        self.accion = QComboBox()
        self.accion.addItems(self.ACCIONES)
        self._layout.addWidget(self.accion)
        fila = QHBoxLayout()
        self.origenes = []
        self.lbl = QLabel("Sin archivos")
        b = self._boton("Elegir archivos…", fn=self._elegir)
        fila.addWidget(self.lbl, 1)
        fila.addWidget(b)
        self._layout.addLayout(fila)
        fila2 = QHBoxLayout()
        self.destino = QLineEdit(str(_base() / "resultado.pdf"))
        b2 = self._boton("Destino…", fn=self._elegir_destino)
        fila2.addWidget(self.destino, 1)
        fila2.addWidget(b2)
        self._layout.addLayout(fila2)
        fila3 = QHBoxLayout()
        fila3.addWidget(QLabel("Ángulo (rotar)"))
        self.angulo = QSpinBox()
        self.angulo.setRange(-360, 360)
        self.angulo.setValue(90)
        fila3.addWidget(self.angulo)
        fila3.addStretch(1)
        self._layout.addLayout(fila3)
        self.opciones_portada = QWidget()
        fila_portada = QHBoxLayout(self.opciones_portada)
        fila_portada.setContentsMargins(0, 0, 0, 0)
        self.portada = QLineEdit()
        self.portada.setPlaceholderText("Portada opcional (PDF de una página)")
        fila_portada.addWidget(self.portada, 1)
        fila_portada.addWidget(self._boton("Elegir portada…", fn=self._elegir_portada))
        self._layout.addWidget(self.opciones_portada)
        self.opciones_edicion = QWidget()
        edicion = QVBoxLayout(self.opciones_edicion)
        edicion.setContentsMargins(0, 0, 0, 0)
        self.accion_edicion = QComboBox()
        self.accion_edicion.addItems(["Reemplazar texto", "Agregar texto", "Agregar imagen", "Rellenar formulario"])
        edicion.addWidget(self.accion_edicion)
        self.pagina = QSpinBox()
        self.pagina.setRange(1, 99999)
        edicion.addWidget(QLabel("Hoja física"))
        edicion.addWidget(self.pagina)
        self.dato_edicion = QLineEdit()
        self.valor_edicion = QLineEdit()
        edicion.addWidget(self.dato_edicion)
        edicion.addWidget(self.valor_edicion)
        self._layout.addWidget(self.opciones_edicion)
        self.idioma = self._entrada("spa+eng", "Idiomas OCR")
        self.idioma.setToolTip("Códigos de los idiomas de Tesseract, separados con +")
        self.accion.currentTextChanged.connect(self._opciones)
        self.accion_edicion.currentTextChanged.connect(self._opciones)
        self._opciones()
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Ejecutar", fn=self._ejecutar)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(540, 400)

    def _elegir(self):
        rutas, _ = QFileDialog.getOpenFileNames(self, "Archivos", str(_base()),
                                                "PDF (*.pdf);;Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)")
        if rutas:
            self.origenes = rutas
            self.lbl.setText(f"{len(rutas)} archivo(s): " + ", ".join(Path(r).name for r in rutas[:5]))

    def _elegir_destino(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Destino", self.destino.text(), "PDF (*.pdf)")
        if ruta:
            self.destino.setText(ruta)

    def _elegir_portada(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Portada", str(_base()), "PDF (*.pdf)")
        if ruta:
            self.portada.setText(ruta)

    def _opciones(self, *_):
        accion = self.accion.currentText()
        self.opciones_portada.setVisible(accion in ("Unir PDFs", "Dividir PDF"))
        self.opciones_edicion.setVisible(accion == "Editar PDF")
        self.idioma.setVisible(accion in ("Aplicar OCR", "Reconstruir escaneo"))
        tipo = self.accion_edicion.currentIndex()
        primero = ("Texto exacto que se va a sustituir", "Región x0,y0,x1,y1 en puntos PDF",
                   "Región x0,y0,x1,y1 en puntos PDF", "Nombre del campo del formulario")
        segundo = ("Texto nuevo", "Texto que se va a añadir", "Ruta de la imagen", "Valor del campo")
        self.dato_edicion.setPlaceholderText(primero[tipo])
        self.valor_edicion.setPlaceholderText(segundo[tipo])

    def _ejecutar(self):
        if not self.origenes:
            QMessageBox.information(self, "PDF", "Elige archivos.")
            return
        accion = self.accion.currentText()
        destino = self.destino.text().strip() or str(_base() / "resultado.pdf")
        origenes = list(self.origenes)
        angulo = self.angulo.value()
        portada = self.portada.text().strip() or None
        idioma = self.idioma.text().strip() or "spa+eng"
        pagina = self.pagina.value()
        tipo = self.accion_edicion.currentIndex()
        dato, valor = self.dato_edicion.text(), self.valor_edicion.text()
        if accion == "Editar PDF" and (not dato.strip() or (tipo in (1, 2) and not valor.strip())):
            QMessageBox.information(self, "Editar PDF", "Completa los campos del cambio.")
            return
        self.btn.setEnabled(False)
        self.salida.setPlainText("Procesando PDF…")

        def trabajo():
            if accion == "Unir PDFs":
                return conversor.unir_pdfs(origenes, destino, portada=portada)
            if accion == "Imágenes a PDF":
                return conversor.imagenes_a_pdf(origenes, destino)
            if accion == "Dividir PDF":
                salidas = conversor.pdf_operar("dividir", origenes[0], destino, portada=portada)
                return "\n".join(str(x) for x in salidas)
            if accion == "Rotar PDF":
                return conversor.pdf_operar("rotar", origenes[0], destino, angulo=angulo)
            if accion == "Comprimir PDF":
                return conversor.pdf_operar("comprimir", origenes[0], destino)
            from services.pdf_edicion import editar_pdf
            if accion != "Editar PDF":
                modo = "ocr" if accion == "Aplicar OCR" else "reconstruir"
                return editar_pdf(origenes[0], destino, ocr=modo, idioma=idioma)
            cambio = {"pagina": pagina}
            if tipo == 0:
                cambio.update(accion="reemplazar", anterior=dato, nuevo=valor)
            elif tipo == 3:
                cambio.update(accion="campos", campos={dato: valor})
            else:
                region = [float(coordenada.strip()) for coordenada in dato.split(",")]
                if tipo == 1:
                    cambio.update(accion="texto", region=region, texto=valor)
                else:
                    cambio.update(accion="imagen", region=region, archivo=valor)
            return editar_pdf(origenes[0], destino, cambios=[cambio])
        self._hilo(trabajo)

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


class DialogoEditarLatex(_DialogoBase):
    registra_pdf = True

    def __init__(self, parent=None):
        super().__init__("Editar PDF LaTeX", parent)
        self._titulo("Editar PDF LaTeX")
        fila = QHBoxLayout()
        self.archivo = QLineEdit()
        self.archivo.setPlaceholderText("documento.tex o documento.pdf")
        b = self._boton("Elegir…", fn=self._elegir)
        fila.addWidget(self.archivo, 1)
        fila.addWidget(b)
        self._layout.addLayout(fila)
        self.titulo_doc = self._entrada("", "Nuevo título (opcional)")
        self.autor = self._entrada("", "Nuevo autor (opcional)")
        fila2 = QHBoxLayout()
        fila2.addWidget(QLabel("Márgenes"))
        self.margenes = QLineEdit()
        self.margenes.setPlaceholderText("3cm")
        fila2.addWidget(self.margenes)
        fila2.addWidget(QLabel("Interlineado"))
        self.interlineado = QLineEdit()
        self.interlineado.setPlaceholderText("1.25")
        fila2.addWidget(self.interlineado)
        self._layout.addLayout(fila2)
        self._resultado_box()
        acciones = QHBoxLayout()
        self.btn = self._boton("Aplicar y recompilar", fn=self._aplicar)
        cerrar = self._boton("Cerrar", fn=self.close)
        acciones.addWidget(self.btn)
        acciones.addStretch(1)
        acciones.addWidget(cerrar)
        self._layout.addLayout(acciones)
        self.resize(520, 360)

    def _elegir(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "PDF LaTeX", str(_base()),
                                              "LaTeX/PDF (*.tex *.pdf)")
        if ruta:
            self.archivo.setText(ruta)

    def _aplicar(self):
        ruta = self.archivo.text().strip()
        if not ruta:
            QMessageBox.information(self, "LaTeX", "Elige el .tex o .pdf.")
            return
        self.btn.setEnabled(False)
        self.resultado.emit("Recompilando…")

        def trabajo():
            from services.tools.latex_pdf import editar_pdf_latex
            r = editar_pdf_latex(
                ruta, self.titulo_doc.text().strip() or None,
                self.autor.text().strip() or None,
                self.margenes.text().strip() or None,
                self.interlineado.text().strip() or None, {})
            if not r.get("ok"):
                return "ERROR LaTeX:\n" + (r.get("error") or "")[-4000:]
            return "OK PDF: " + str(r.get("pdf"))
        self._hilo(trabajo)

    def _mostrar_resultado(self, texto):
        super()._mostrar_resultado(texto)
        self.btn.setEnabled(True)


