import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

from services import pdf_sesion
from services.documentos_adjuntos import (_adjunto, _bibliografia, _hoja, _leer_hojas,
                                          edicion_portada, procesar)
from services.pdf_edicion import editar_pdf
from services.run_context import RunContext, usar
from services.sessions import manager
from services.tools import cache_proyecto, conversor
from services.tools.traza import Traza


def pdf_texto(ruta, *hojas):
    with pymupdf.open() as pdf:
        for texto in hojas:
            pdf.new_page().insert_text((70, 80), texto, fontsize=14)
        pdf.save(ruta)
    return ruta


def contenido(ruta):
    with pymupdf.open(ruta) as pdf:
        return [p.get_text().strip() for p in pdf]


class TestPDFDocumental(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.base = Path(temporal.name)
        entorno = patch.dict(os.environ, {"ZERAIME_SESSIONS_DIR": str(self.base / "sessions")})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.run = RunContext("prueba-pdf", str(self.base), '{"modo_api_chat": true}')
        uso = usar(self.run)
        uso.__enter__()
        self.addCleanup(uso.__exit__, None, None, None)

    def test_union_division_portada_y_aviso_unico(self):
        portada = pdf_texto(self.base / "caratula.pdf", "Caratula")
        entrada = pdf_texto(self.base / "entrada.pdf", "Uno", "Dos")
        segunda = pdf_texto(self.base / "segunda.pdf", "Tres")
        avisos = []
        with pdf_sesion.observar(lambda sid, texto: avisos.append((sid, texto))):
            unido = conversor.unir_pdfs([entrada, segunda], self.base / "unido.pdf", portada=portada)
            salidas = conversor.pdf_operar("dividir", entrada, self.base / "dividido.pdf", portada=portada)
        self.assertEqual(contenido(unido), ["Caratula", "Uno", "Dos", "Tres"])
        self.assertEqual([contenido(r) for r in salidas], [["Caratula", "Uno"], ["Caratula", "Dos"]])
        self.assertEqual(len(avisos), 2)
        mensajes = cache_proyecto.cargar_mensajes_sesion(self.run.session_id)
        self.assertEqual([m["tipo"] for m in mensajes], ["resultado_pdf", "resultado_pdf"])
        self.assertTrue(all(m["meta"]["operacion"] for m in mensajes))

    def test_notificacion_idempotente_y_cache_aislada(self):
        salida = pdf_texto(self.base / "entrega.pdf", "Conservar")
        with pdf_sesion.trabajo("borrador") as primero:
            with self.assertRaisesRegex(ValueError, "trabajo documental"):
                pdf_sesion.borrar_cache()
        with usar(RunContext("otro", str(self.base))):
            with pdf_sesion.trabajo("borrador") as segundo:
                self.assertNotEqual(primero, segundo)
        self.assertTrue(pdf_sesion.borrar_cache())
        self.assertEqual(contenido(salida), ["Conservar"])
        pdf_sesion.notificar("Creación", [salida], identificador="terminado")
        pdf_sesion.notificar("Creación", [salida], identificador="terminado")
        self.assertEqual(len(cache_proyecto.cargar_mensajes_sesion(self.run.session_id)), 1)

    def test_edicion_precisa_preserva_original_y_otra_hoja(self):
        ruta = pdf_texto(self.base / "referencia.pdf", "Dato original", "Hoja intacta")
        firma = hashlib.sha256(ruta.read_bytes()).digest()
        cambios = [{"pagina": 1, "accion": "reemplazar", "anterior": "Dato original", "nuevo": "Dato final"},
                   {"pagina": 1, "accion": "texto", "region": [70, 105, 410, 130], "texto": "Añadido"}]
        resultado = editar_pdf(ruta, cambios=cambios)
        self.assertEqual(contenido(resultado), ["Dato final\nAñadido", "Hoja intacta"])
        self.assertEqual(hashlib.sha256(ruta.read_bytes()).digest(), firma)

    def test_rechaza_reemplazo_ambiguo_sin_crear_copia(self):
        ruta = pdf_texto(self.base / "duplicado.pdf", "dato dato")
        with self.assertRaisesRegex(ValueError, "2 coincidencias"):
            editar_pdf(ruta, cambios=[{"pagina": 1, "accion": "reemplazar",
                                       "anterior": "dato", "nuevo": "otro"}])
        self.assertEqual(list(self.base.glob("*.pdf")), [ruta])

    def test_editar_imagen_y_campo_conserva_el_formulario(self):
        from PIL import Image
        ruta = self.base / "formulario.pdf"
        imagen = self.base / "sello.png"
        Image.new("RGB", (45, 30), "#316091").save(imagen)
        with pymupdf.open() as pdf:
            pagina = pdf.new_page()
            campo = pymupdf.Widget()
            campo.field_name = "folio"
            campo.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            campo.rect = pymupdf.Rect(70, 100, 220, 120)
            pagina.add_widget(campo)
            pdf.save(ruta)
        cambios = [{"pagina": 1, "accion": "campos", "campos": {"folio": "A-150"}},
                   {"pagina": 1, "accion": "imagen", "archivo": imagen,
                    "region": [70, 200, 190, 290]}]
        salida = editar_pdf(ruta, cambios=cambios)
        with pymupdf.open(salida) as pdf:
            pagina = pdf[0]
            self.assertEqual(pagina.first_widget.field_value, "A-150")
            self.assertEqual(len(pagina.get_images()), 1)

    def test_seleccion_de_hojas_precisa_y_figuras_separadas(self):
        ruta = pdf_texto(self.base / "Ficha.PDF", "Primera", "Segunda", "Tercera")
        imagen = self.base / "figura.png"
        rutas = [str(ruta), str(imagen)]
        self.assertEqual(Path(_adjunto("ficha", rutas)), ruta)
        with pymupdf.open(ruta) as pdf:
            self.assertEqual(_hoja(pdf, 3), 3)
            with self.assertRaisesRegex(ValueError, "3 hojas"):
                _hoja(pdf, 4)
        plan = {"hojas": [{"archivo": "Ficha", "pagina": 3},
                          {"archivo": "figura.png", "pagina": 1},
                          {"archivo": "FICHA.pdf", "pagina": 2}]}
        seleccionadas = _leer_hojas(plan, rutas, self.base, Traza(guardar_log=False))
        self.assertEqual([h["pagina"] for h in seleccionadas], [3, 2])
        self.assertIn("Tercera", Path(seleccionadas[0]["evidencia"]).read_text(encoding="utf-8"))

    def test_ocr_preserva_render_y_anade_texto(self):
        from services.tesseract_runtime import motor_instalado
        if not motor_instalado():
            self.skipTest("Tesseract no está instalado")
        texto = pdf_texto(self.base / "fuente.pdf", "Scanned test page")
        escaneo = self.base / "escaneo.pdf"
        with pymupdf.open(texto) as original, pymupdf.open() as imagen:
            pagina = imagen.new_page()
            pagina.insert_image(pagina.rect, pixmap=original[0].get_pixmap(dpi=200))
            imagen.save(escaneo)
        salida = editar_pdf(escaneo, ocr="ocr", idioma="eng")
        with pymupdf.open(escaneo) as original, pymupdf.open(salida) as resultado:
            self.assertEqual(original[0].get_pixmap().samples, resultado[0].get_pixmap().samples)
            self.assertIn("Scanned", resultado[0].get_text())
        reconstruido = editar_pdf(escaneo, self.base / "reconstruido.pdf", ocr="reconstruir", idioma="eng")
        with pymupdf.open(reconstruido) as pdf:
            self.assertIn("Scanned", pdf[0].get_text())
            self.assertLess(pdf[0].rect.get_area(), pymupdf.paper_rect("a4").get_area())

    def test_la_cita_original_recupera_el_enlace_y_no_duplica_la_atribucion(self):
        url = "https://example.com/Ficha.pdf"
        borrador = {"peticion": f"Usa {url}.",
                    "referencias_adjuntas": {"FICHA.PDF": {"cita": "Editorial original. Ficha"}},
                    "secciones": [{"titulo": "Bibliografía", "texto": f"Editorial incorrecta. {url}"}]}
        bibliografia = _bibliografia(borrador)[0]
        self.assertEqual(bibliografia["bullets"], [f"Editorial original. Ficha. {url}"])

    def test_portada_desde_pdf_registrado_en_otro_workspace_sin_fuente(self):
        from services.portadas_pdf import pintar

        referencia = self.base / "estilo.pdf"
        pintar(referencia, (595, 842), {"titulo": "Título de referencia", "campos": ["Datos ajenos"]},
               {"fondo": "#143047", "texto": "#ffffff", "alinear": "izquierda", "titulo_tamano": 33})
        origen = self.base / "informe.pdf"
        with pymupdf.open() as archivo:
            archivo.new_page().insert_text((70, 80), "Informe original", fontsize=28)
            archivo.new_page().insert_text((70, 80), "Contenido intacto", fontsize=12)
            archivo.set_metadata({"title": "Informe original"})
            archivo.set_toc([[1, "Contenido", 2]])
            archivo.save(origen)
        manager.actualizar(self.run.session_id, ultimo_documento={"pdf": str(origen)})
        nuevo = self.base / "otro-proyecto"
        nuevo.mkdir()
        with pymupdf.open(origen) as pdf:
            firma = pdf[1].get_pixmap().samples
        with usar(RunContext(self.run.session_id, str(nuevo))):
            respuesta = procesar("Edita la portada del último PDF con el mismo estilo de la referencia",
                                 [referencia], None)
        self.assertIn("Listo.", respuesta)
        with pymupdf.open(origen) as pdf, pymupdf.open(referencia) as modelo:
            self.assertEqual(pdf[0].get_pixmap().pixel(1, 1), modelo[0].get_pixmap().pixel(1, 1))
            self.assertEqual(pdf[1].get_pixmap().samples, firma)
            self.assertIn("Informe original", pdf[0].get_text())
            self.assertNotIn("Datos ajenos", pdf[0].get_text())
            self.assertEqual(pdf.get_toc(), [[1, "Contenido", 2]])
        registro = manager.obtener(self.run.session_id)["ultimo_documento"]
        self.assertTrue((Path(registro["carpeta"]) / "original.pdf").is_file())
        self.assertEqual(Path(registro["markdown"]), origen.with_suffix(".md"))

    def test_modernizar_portada_no_confunde_mantenerla_en_una_edicion_de_texto(self):
        self.assertTrue(edicion_portada("crees poder hacer mas bonita la portada y editar el archivo porfa"))
        self.assertFalse(edicion_portada("Cambia el título del PDF. Conserva la portada de referencia."))

    def test_creacion_con_portada_y_peticion_mixta_de_contenido(self):
        from services.documentos_adjuntos import _pide_creacion, _pide_reorganizar, acepta
        from services.tools.evidencia_plan import revision_solo_portada

        pedido = ("Créame una investigación con portada moderna sobre un reproductor, "
                  "explica su arquitectura y pon el PDF en el escritorio.")
        self.assertTrue(_pide_creacion(pedido))
        self.assertTrue(acepta(pedido, []))
        self.assertTrue(_pide_reorganizar("Ordena la información y haz la portada moderna."))
        self.assertTrue(_pide_reorganizar("El contenido está aplastado, sepáralo en sus secciones."))
        self.assertFalse(_pide_reorganizar("Rediseña la portada. Conserva el contenido."))
        self.assertTrue(revision_solo_portada("Revisa visualmente la portada del PDF."))
        self.assertFalse(revision_solo_portada("Comprueba la portada, el índice y las secciones completas."))

    def test_crea_desde_cero_antes_de_abrir_y_revisar_pdf(self):
        from services import session_checkpoint
        from services import documentos_adjuntos as documentos

        nombre = "Guía técnica de ejemplo.pdf"
        pdf = self.base / nombre
        pedido = ("Zerai, crea desde cero un informe técnico y una guía práctica sobre un editor.\n"
                  "Haz una portada moderna y bonita.\n"
                  f"Guarda en el Escritorio «{nombre}» y «{pdf.with_suffix('.md').name}».\n"
                  "Antes de cerrar, abre el PDF y revisa visualmente el archivo final hoja por hoja.")
        self.assertEqual(documentos._nombre_pdf_de_salida(pedido), nombre)
        self.assertTrue(documentos.acepta(
            "Haz desde el principio una guía práctica. Entrégala en PDF.", []))
        self.assertFalse(documentos.acepta("Abre el PDF adjunto y revisa visualmente su portada.", [pdf]))
        self.assertFalse(session_checkpoint.cargar())
        pasos = []

        def publicar(borrador, carpeta, traza):
            self.assertEqual(Path(borrador["destino"]), pdf)
            pasos.append("publicar")
            pdf_texto(pdf, "Portada de la guía", "Contenido de la guía")
            md = pdf.with_suffix(".md")
            md.write_text("# Guía\n", encoding="utf-8")
            return pdf, md

        def abrir(params):
            self.assertEqual(Path(params["ruta_o_url"]), pdf)
            self.assertTrue(pdf.is_file())
            pasos.append("abrir")
            return "OK abrí el PDF."

        def revisar(ruta, traza):
            self.assertEqual(ruta, pdf)
            self.assertTrue(pdf.is_file())
            pasos.append("revisar")
            return True, "Revisión visual completada en 2 hojas."

        plan = {"titulo": "Guía de un editor", "escritorio": True, "portada": True}
        redaccion = {"marco": {}, "secciones": [{"titulo": "Guía", "texto": "Contenido"}]}
        with (patch.object(documentos, "_instrucciones", return_value=plan),
              patch.object(documentos, "_plantilla", return_value={"logo": None, "titulos": []}),
              patch.object(documentos, "_vision"),
              patch.object(documentos, "_Redaccion") as redactor,
              patch.object(documentos, "_publicar", side_effect=publicar),
              patch("services.portadas_pdf.disenio", return_value={}),
              patch("services.tareas_documentos.carpeta_escritorio", return_value=self.base),
              patch("services.tools.control_equipo._h_abrir", side_effect=abrir),
              patch("services.tools.captura_documental.revisar_entrega", side_effect=revisar)):
            redactor.return_value.pedir.return_value = redaccion
            resultado = procesar(pedido, [], None)
        self.assertIn(str(pdf), resultado)
        self.assertEqual(pasos, ["publicar", "abrir", "revisar"])

    def test_captura_real_reintenta_la_vision_y_verifica_la_version_correcta(self):
        from PIL import Image
        from services.tools.catalogo import registrar_catalogo
        from services.tools.evidencia_plan import EvidenciasPlan
        from services.tools.registro import obtener

        final = pdf_texto(self.base / "informe final.pdf", "Portada", "Contenido")
        borrador = pdf_texto(self.base / "borrador.pdf", "Borrador")
        registrar_catalogo()
        captura = obtener("capturar_pagina")
        plan = EvidenciasPlan()
        item = {"texto": "Verificar el PDF visualmente", "tipo": "verificacion"}
        visible = '{"visible":true,"descripcion":"Página legible","problemas":[]}'
        archivos = []

        def vision(png, _pregunta, **_):
            archivos.append(Path(png))
            self.assertTrue(Path(png).is_relative_to(pdf_sesion.raiz() / self.run.session_id))
            with Image.open(png) as imagen:
                self.assertGreater(imagen.height, 800)
            return "" if len(archivos) == 1 else visible

        with patch("services.tools.verificador_visual.vision_disponible", return_value=True), \
                patch("services.image_vision.analizar_con_pregunta", side_effect=vision):
            for ruta, pagina in ((borrador, "1"), (final, "1"), (final, "2")):
                params = {"archivo": str(ruta), "paginas": pagina}
                resultado = captura.ejecutar(params)
                self.assertTrue(resultado.ok, str(resultado))
                plan.registrar("capturar_pagina", params, resultado.datos, str(resultado), None, 1)
                evidencia, _ = plan.buscar("verificacion", item, [str(final)])
                self.assertEqual(bool(evidencia), pagina == "2")
        self.assertEqual(archivos[0], archivos[1])
        pdf_texto(self.base / "reemplazo.pdf", "Nueva versión").replace(final)
        self.assertIsNone(plan.buscar("verificacion", item, [str(final)])[0])

    @unittest.skipUnless(shutil.which("pdftoppm"), "Poppler no está instalado")
    def test_captura_real_prueba_otro_motor_si_falla_el_primero(self):
        from services.tools.captura_documental import capturar_archivo

        ruta = pdf_texto(self.base / "informe.pdf", "Portada")
        avisos = []
        with patch.object(pymupdf.Page, "get_pixmap", side_effect=RuntimeError("Error de renderizado")):
            salida = capturar_archivo(str(ruta), analizar=False, reintentar=avisos.append)
        self.assertEqual(salida["capturas"][0]["motor"], "Poppler")
        self.assertTrue(Path(salida["capturas"][0]["png"]).is_file())
        self.assertEqual(len(avisos), 1)

    def test_reanuda_solo_las_hojas_con_revision_pendiente(self):
        from services import session_checkpoint
        from services.tools.captura_documental import revisar_entrega

        ruta = pdf_texto(self.base / "informe.pdf", "Portada", "Contenido")
        visible = '{"visible":true,"descripcion":"Página legible","problemas":[]}'
        con_defecto = '{"visible":true,"descripcion":"Texto","problemas":["texto cortado"]}'
        with patch("services.tools.verificador_visual.vision_disponible", return_value=True), \
                patch("services.image_vision.analizar_con_pregunta", side_effect=[visible, con_defecto]):
            ok, informe = revisar_entrega(ruta, Traza(None))
        self.assertFalse(ok)
        self.assertIn("hoja 2", informe)
        pendiente = session_checkpoint.cargar()["revision_pdf_pendiente"]
        self.assertEqual(list(pendiente["aprobadas"]), ["1"])
        with patch("services.tools.verificador_visual.vision_disponible", return_value=True), \
                patch("services.image_vision.analizar_con_pregunta", return_value=visible) as vision:
            respuesta = procesar("Reanuda la revisión visual", [], None)
            vision.assert_called_once()
            self.assertIn("hoja-2.png", vision.call_args.args[0])
        self.assertIn("2 hoja(s)", respuesta)
        self.assertIsNone(session_checkpoint.cargar()["revision_pdf_pendiente"])

    @unittest.skipUnless(shutil.which("pdflatex"), "LaTeX no está instalado")
    def test_recompilar_tex_fallido_conserva_la_entrega_y_luego_la_actualiza(self):
        from services.tools.latex_pdf import editar_pdf_latex

        salida = pdf_texto(self.base / "entrega.pdf", "Contenido anterior")
        anterior = salida.read_bytes()
        fuente = self.base / "fuente.tex"
        base = r"\documentclass{article}\begin{document}Contenido actualizado"
        # Solo la segunda pasada lee la marca dejada en .aux por la primera.
        marca = r"""\makeatletter\immediate\write\@auxout{\string\MacroNoDefinida}\makeatother"""
        fuente.write_text(base + marca + r"\end{document}", encoding="utf-8")
        fallo = editar_pdf_latex(fuente, destino=salida)
        self.assertFalse(fallo["ok"], fallo)
        self.assertIn("MacroNoDefinida", fallo["error"])
        self.assertEqual(salida.read_bytes(), anterior)
        self.assertFalse(fuente.with_suffix(".pdf").exists())
        fuente.write_text(base + r"\end{document}", encoding="utf-8")
        exito = editar_pdf_latex(fuente, destino=salida)
        self.assertTrue(exito["ok"], exito)
        self.assertIn("Contenido actualizado", contenido(salida)[0])

    def test_el_bucle_pide_evidencia_antes_de_dar_por_revisado_un_pdf(self):
        from services.tools.bucle import ejecutar_tarea
        from services.tools.plan import Plan

        pdf_texto(self.base / "entrega.pdf", "Una página real")
        plan = Plan()
        plan.crear([{"texto": "Verificar visualmente entrega.pdf", "tipo": "verificacion"}])
        objetivo = "Inspecciona visualmente el PDF entrega.pdf."
        salidas = iter([
            "Ya lo revisé.",
            "[TOOL: capturar_pagina | archivo: entrega.pdf]",
            "[TOOL: actualizar_plan | id: 1 | estado: hecho | tipo: verificacion]",
            "La página está completa y se lee.",
        ])
        veredicto = '{"visible":true,"descripcion":"Una página legible","problemas":[]}'
        with patch("services.tools.verificador_visual.vision_disponible", return_value=True), \
                patch("services.image_vision.analizar_con_pregunta", return_value=veredicto):
            resultado = ejecutar_tarea([{"role": "user", "content": objetivo}],
                                       lambda _: next(salidas, "Listo."), max_pasos=6,
                                       plan=plan, objetivo=objetivo, es_codigo=False)
        self.assertFalse(resultado["agotado"], resultado["respuesta"])
        self.assertTrue(plan.items[0]["hecho"])
        self.assertTrue(plan.items[0]["evidencia"]["capturas"])
        self.assertTrue(any(e["tipo"] == "aviso" and "PDF final" in e.get("texto", "")
                            for e in resultado["eventos"]))

    def test_seguimiento_de_portada_selecciona_edicion_con_o_sin_adjunto(self):
        from services.documentos_adjuntos import _peticion_diseno_portada, acepta
        pedido = "Pero no puedes poner los nombres en un formato más bonito? tipo lista con diseño"
        self.assertTrue(_peticion_diseno_portada(pedido, {"pdf": "informe.pdf"}))
        self.assertFalse(_peticion_diseno_portada(pedido, {}))
        self.assertTrue(_peticion_diseno_portada("Cambia el diseño", {"carpeta_portada": "trabajo"}))
        self.assertFalse(acepta("Haz más bonita la portada de este documento", ["informe.pdf"]))
        self.assertTrue(acepta("Crea un informe en PDF. Haz una portada moderna y bonita.", ["ficha.pdf"]))

    def test_tarjeta_preserva_nombres_matriculas_y_datos(self):
        from services.portadas_pdf import _equipo, leer_portada, pintar
        campos = ["Equipo de Trabajo:", "Alex Rivera", "789001", "Sam Robles", "789002",
                  "Asignatura: Física", "16/11/2026"]
        ruta = self.base / "tarjeta.pdf"
        pintar(ruta, (612, 792), {"titulo": "Título en portada", "campos": campos},
               {"integrantes": {"estilo": "tarjeta", "columnas": 2, "numerar": True}})
        with pymupdf.open(ruta) as pdf:
            texto = pdf[0].get_text()
            for valor in ["Integrantes", "01", "02", *campos[1:]]:
                self.assertIn(valor, texto)
            self.assertGreater(len(pdf[0].get_drawings()), 2)
            releida = leer_portada(pdf[0], self.base, titulo="Título en portada")
            self.assertEqual(_equipo(releida["campos"])[1],
                             [("Alex Rivera", "789001"), ("Sam Robles", "789002")])

    def test_escape_latex_preserva_simbolos_tecnicos_y_no_reescapa_macros(self):
        from services.tools.latex_pdf import _tex
        self.assertEqual(_tex("Q₀ → 5 Ω < µ"), r"Q\({}_0\) \(\rightarrow\) 5 \(\Omega\) < \(\mu\)")
        self.assertEqual(_tex(r"C:\a_b"), r"C:\textbackslash{}a\_b")


if __name__ == "__main__":
    unittest.main()
