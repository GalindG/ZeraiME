"""Pruebas del menÃº MCP, documentos, conversiÃ³n y LaTeX."""
import os
import tempfile
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch
import importlib.util


@skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no disponible")
class MenuMcpTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_submenus_y_gating_local(self):
        from view_qt.app_window_qt import ZeraiApp
        cfg = {"modo_api_codigo": True, "modo_api_chat": True,
               "ruta_archivos": "Seleccionar Carpeta", "agente": {}}
        with patch("view_qt.app_window_qt.cargar_configuracion", return_value=cfg), \
                patch("view_qt.app_window_qt.guardar_configuracion"), \
                patch("view_qt.tabs_qt.cargar_configuracion", return_value=cfg), \
                patch("view_qt.tabs_qt.guardar_configuracion"), \
                patch("services.voice.voice_output.suscribirse_a_habla"):
            z = ZeraiApp()
        try:
            titulos = [m.title() for m in z._menus_avanzados]
            self.assertGreaterEqual(len(titulos), 5)
            self.assertTrue(z._avanzado_permitido())
            z.config["modo_api_codigo"] = False
            z.config["modo_api_chat"] = False
            z.config["agente"] = {"herramientas_avanzadas_local": False}
            z._actualizar_gating_menu()
            self.assertFalse(z._avanzado_permitido())
            self.assertTrue(all(not m.isEnabled() for m in z._menus_avanzados))
        finally:
            z.quick.hide()
            for v, _ in z.cajones.values():
                v.close()
            for w in (z.quick, z.burbuja, z.avatar, z.maestro, z.overlay,
                      z.personalizar, z.avatar.globo):
                w.close()
                w.deleteLater()
            z.deleteLater()
            self.app.processEvents()

    def test_dialogo_documento_ofrece_imagenes_en_word_y_powerpoint(self):
        from view_qt.acciones_qt import DialogoDocumento
        d = DialogoDocumento("PDF simple")
        self.assertFalse(d.fila_imagenes.isHidden())
        d.tipo.setCurrentText("Word")
        self.assertFalse(d.fila_imagenes.isHidden())
        d.tipo.setCurrentText("PowerPoint")
        self.assertFalse(d.fila_imagenes.isHidden())
        d.tipo.setCurrentText("Excel")
        self.assertTrue(d.fila_imagenes.isHidden())
        d.close()

    def test_dialogo_documento_pasa_imagenes_al_pdf(self):
        from PIL import Image
        from view_qt.acciones_qt import DialogoDocumento

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            logo = base / "logo.png"
            rio = base / "rio.png"
            Image.new("RGB", (80, 40), "blue").save(logo)
            Image.new("RGB", (80, 40), "green").save(rio)
            d = DialogoDocumento("PDF simple")
            d.ruta.setText(str(base / "salida.pdf"))
            d.imagenes = [str(logo), str(rio)]
            d._actualizar_imagenes()
            d._hilo = lambda fn: fn()
            with patch("view_qt.acciones_qt.documentos.crear_pdf",
                       return_value=str(base / "salida.pdf")) as crear:
                d._crear()
            kwargs = crear.call_args.kwargs
            self.assertEqual(Path(kwargs["imagen_portada"]).name, "logo.png")
            secciones = crear.call_args.args[2]
            imagenes = [img for sec in secciones
                        for img in sec.get("imagenes", [])]
            self.assertTrue(any(Path(img["ruta"]).name == "rio.png"
                                for img in imagenes))
            d.close()

    def test_dialogos_se_construyen(self):
        from view_qt.acciones_qt import (DialogoInternet, DialogoConvertir,
                                         DialogoDocumento, DialogoArchivos,
                                         DialogoOffice, DialogoPDF,
                                         DialogoEditarLatex)
        from view_qt.pestanas_qt import DialogoPestanas
        d_pest = DialogoPestanas()
        self.assertIn("MCP", [d_pest.combo.itemText(i) for i in range(d_pest.combo.count())])
        d_pest.combo.setCurrentText("MCP")
        self.assertIn("MCP", d_pest.layout_pos)
        d_pest.porcentaje.setValue(73)
        self.assertEqual(d_pest.posicion.value(), 73)
        d_pest.posicion.setValue(12)
        self.assertEqual(d_pest.porcentaje.value(), 12)
        d_pest.close()
        d_pest.deleteLater()
        for d in (DialogoInternet(), DialogoConvertir(), DialogoDocumento(),
                  DialogoArchivos(), DialogoOffice(), DialogoPDF(),
                  DialogoEditarLatex()):
            self.assertTrue(d.windowTitle())
            self.assertIn("#f3fbff", d.styleSheet())
            self.assertIn("#f4fcff", d.styleSheet())
            if isinstance(d, DialogoDocumento):
                self.assertTrue(d.titulo_doc.placeholderText().startswith("T") and d.titulo_doc.placeholderText().endswith("tulo"))
                self.assertIn("Introducci", d.contenido.toPlainText())
            d.close()
            d.deleteLater()


class DocumentosMcpTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_crear_documentos_y_convertir(self):
        from services.tools import documentos, conversor
        from PIL import Image
        docx = documentos.crear_word(self.base / "a.docx", "TÃ­tulo", [
            {"titulo": "SecciÃ³n & <prueba>", "texto": "Texto con & y <etiquetas>"}], "Autor")
        self.assertTrue(docx.exists())
        self.assertIn("Texto con", documentos.documento_a_texto(docx))
        pptx = documentos.crear_pptx(self.base / "a.pptx", "TÃ­tulo", [
            {"titulo": "Slide", "bullets": ["uno", "dos"]}], "Autor")
        self.assertTrue(pptx.exists())
        xlsx = documentos.crear_xlsx(self.base / "a.xlsx", {"Datos": [["A", 1], ["B", 2]]})
        self.assertTrue(xlsx.exists())
        pdf = documentos.crear_pdf(self.base / "a.pdf", "TÃ­tulo", [
            {"titulo": "SecciÃ³n", "texto": "Contenido & especial"}], "Autor")
        self.assertTrue(pdf.exists())

        img = Image.new("RGB", (80, 60), "blue")
        png = self.base / "a.png"
        img.save(png)
        self.assertTrue(conversor.convertir_archivo(png, self.base / "a.jpg")["ok"])
        self.assertTrue(conversor.convertir_archivo(png, self.base / "a.ico")["ok"])
        self.assertTrue(conversor.convertir_archivo(png, self.base / "a_img.pdf")["ok"])
        self.assertTrue(conversor.convertir_archivo(self.base / "a_img.pdf",
                                                   self.base / "pagina.png")["ok"])
        with patch("services.tools.avanzado.permitido", return_value=True):
            unido = conversor.unir_pdfs([pdf, self.base / "a_img.pdf"], self.base / "unido.pdf")
        self.assertTrue(unido.exists())

    def test_word_y_pptx_incluyen_imagenes(self):
        import zipfile
        from PIL import Image
        from services.tools import documentos
        logo = self.base / "logo.png"
        rio = self.base / "rio.png"
        Image.new("RGB", (90, 60), "blue").save(logo)
        Image.new("RGB", (90, 60), "green").save(rio)
        secciones = [{
            "titulo": "Información",
            "texto": "Texto",
            "imagen": str(logo),
            "imagenes": [{"ruta": str(rio)}],
        }]
        docx = documentos.crear_word(self.base / "img.docx", "Doc", secciones,
                                     "Autor")
        pptx = documentos.crear_pptx(self.base / "img.pptx", "Doc", secciones,
                                     "Autor")
        with zipfile.ZipFile(docx) as z:
            self.assertGreaterEqual(len([n for n in z.namelist()
                                         if n.startswith("word/media/")]), 2)
        with zipfile.ZipFile(pptx) as z:
            self.assertGreaterEqual(len([n for n in z.namelist()
                                         if n.startswith("ppt/media/")]), 2)

    def test_latex_si_esta_disponible(self):
        from services.tools import latex_pdf
        if not latex_pdf.estado_latex()["disponible"]:
            self.skipTest("LaTeX no instalado")
        r = latex_pdf.crear_pdf_latex(
            self.base / "l.pdf", "Prueba", "Galindo",
            [{"titulo": "Intro", "texto": "Contenido"}], "2.5cm", "1.15", True)
        self.assertTrue(r.get("ok"), r.get("error"))
        self.assertTrue(Path(r["pdf"]).exists())
        r2 = latex_pdf.editar_pdf_latex(Path(r["pdf"]), autor="Nuevo Autor", margenes="3cm")
        self.assertTrue(r2.get("ok"), r2.get("error"))


