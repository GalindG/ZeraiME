"""Pruebas de tareas compuestas: investigación y PDF en el escritorio."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import tareas_documentos as td

INVESTIGACION = (
    "Investigación sobre «Zelda Ocarina of Time» (motor: google).\n"
    "Fuentes leídas:\n\n"
    "[1] Zelda Ocarina of Time\n"
    "URL: https://example.com/zelda\n"
    "Ocarina of Time es un videojuego de acción y aventura de Nintendo.\n\n"
    "[2] Análisis\n"
    "URL: https://example.com/analisis\n"
    "El juego introdujo el bloqueo de objetivos y viajes en el tiempo.\n"
)


class DeteccionTests(unittest.TestCase):
    def test_detecta_la_peticion_del_usuario(self):
        mensaje = ("Hola Zerai, necesito tu ayuda con unas cosas... hazme una "
                   "investigacion y creame el archivo pdf y ponlo en mi escritorio "
                   "sobre Zelda Ocarina of Time porfa")
        tarea = td.detectar_tarea_investigacion_pdf(mensaje)
        self.assertEqual(tarea["tema"], "Zelda Ocarina of Time")
        self.assertTrue(tarea["escritorio"])

    def test_detecta_variantes_naturales(self):
        tarea = td.detectar_tarea_investigacion_pdf(
            "necesito que investigues Zelda y me hagas un PDF en el escritorio")
        self.assertEqual(tarea["tema"], "Zelda")
        self.assertTrue(tarea["escritorio"])
        tarea = td.detectar_tarea_investigacion_pdf(
            "averigua sobre la luna y necesito un pdf")
        self.assertEqual(tarea["tema"], "la luna")

    def test_detecta_investigacion_de_tema_antes_de_pdf(self):
        for mensaje in (
                "Hazme una investigaci\u00f3n de Umamusume en un pdf y ponlo en mi escritorio",
                "Hazme una investigacion de Umamusume en un pdf y ponlo en mi escritorio",
                "Prepara una investigaci\u00f3n sobre Umamusume en un PDF y gu\u00e1rdalo en el escritorio"):
            with self.subTest(mensaje=mensaje):
                tarea = td.detectar_tarea_investigacion_pdf(mensaje)
                self.assertIsNotNone(tarea)
                self.assertEqual(tarea["tema"], "Umamusume")
                self.assertTrue(tarea["escritorio"])

    def test_detecta_reanudacion_de_plan_pendiente(self):
        plan = {"items": [
            {"texto": "Investigar sobre Zelda Ocarina of Time"},
            {"texto": "Crear el PDF con la investigación"},
            {"texto": "Guardar el PDF en el Escritorio"},
        ]}
        with patch("services.tools.cache_proyecto.cargar_plan_dict",
                   return_value=plan):
            tarea = td.detectar_tarea_desde_plan(
                "Intenta completarlo otra vez porfa")
        self.assertEqual(tarea["tema"], "Zelda Ocarina of Time")
        self.assertTrue(tarea["escritorio"])

    def test_confirmacion_tardia_recupera_la_peticion_original(self):
        plan = {"items": [
            {"texto": "Investigar el ajolote (tema y noticias recientes)", "hecho": True},
            {"texto": "Redactar el documento con las fuentes", "hecho": True},
            {"texto": "Crear el PDF", "hecho": False},
        ]}
        original = "Investiga sobre el ajolote y crea un PDF en el escritorio, sin portada"
        from services.tools import cache_proyecto
        with patch.object(cache_proyecto, "cargar_plan_dict", return_value=plan), \
                patch.object(cache_proyecto, "sesion_activa_id", return_value="abc"), \
                patch.object(cache_proyecto, "cargar_mensajes_sesion", return_value=[
                    {"rol": "usuario", "texto": original},
                ]):
            tarea = td.detectar_tarea_desde_plan(
                "PERDÓN, ME TARDÉ EN RESPONDER, SÍ TE AUTORIZARÉ, CRÉALO")
            self.assertEqual(tarea["instruccion"], original)
            self.assertTrue(tarea["escritorio"])
            self.assertIsNone(td.detectar_tarea_desde_plan("No te autorizo a crearlo"))
            plan["items"][-1]["hecho"] = True
            self.assertIsNone(td.detectar_tarea_desde_plan("Créalo"))

    def test_detecta_documento_pdf_con_imagen_adjunta(self):
        tarea = td.detectar_tarea_documento_imagen(
            "Hazme un documento pdf con la descripcion de esta imagen y "
            "pon la imagen en la ultima pagina porfa.")
        self.assertEqual(tarea["tipo"], "documento_imagen")

    def test_detecta_pdf_sobre_sin_decir_investigacion(self):
        tarea = td.detectar_tarea_investigacion_pdf(
            "Hazme un pdf y ponlo en el escritorio sobre el tecnológico "
            "de La Laguna porfa")
        self.assertIsNotNone(tarea)
        self.assertEqual(tarea["tema"], "el tecnológico de La Laguna")
        self.assertTrue(tarea["escritorio"])

    def test_detecta_prompt_con_verbo_elabora(self):
        tarea = td.detectar_tarea_investigacion_pdf(
            "Elabora un documento PDF en el escritorio sobre la historia de "
            "la fotografía, con portada, esta imagen en la portada, "
            "bibliografía y formato APA 7.", True)
        self.assertIsNotNone(tarea)
        self.assertEqual(tarea["tema"], "la historia de la fotografía")
        self.assertTrue(tarea["imagen_portada"])

    def test_detecta_portada_autor_control_y_apa(self):
        mensaje = (
            "Hazme un pdf y ponlo en el escritorio con una investagación sobre "
            "frutiger aero y como fue en su momento y porque se creo porfa, "
            "hazla completa y con fechas y ponle bibliografia y en la portada "
            "pon la imagen que te adjunte porfa, ponle mi nombre en la portada: "
            "Guillermo Galindo López y mi numero de control: 24130790, todo en "
            "formato apa 7.")
        tarea = td.detectar_tarea_investigacion_pdf(mensaje, True)
        self.assertEqual(tarea["tema"], "frutiger aero")
        self.assertEqual(tarea["autor"], "Guillermo Galindo López")
        self.assertEqual(tarea["numero_control"], "24130790")
        self.assertTrue(tarea["formato_apa"])
        self.assertTrue(tarea["imagen_portada"])

    def test_presentacion_con_imagenes_activa_el_pipeline(self):
        mensaje = "Hazme una presentación sobre Zelda y usa logo.png y rio.png"
        self.assertIsNone(td.detectar_tarea_investigacion_pdf(mensaje))
        tarea = td.detectar_tarea_investigacion_pdf(
            mensaje, permitir_sin_investigacion=True)
        self.assertEqual(tarea["tema"], "Zelda")

    def test_detecta_estructura_solicitada_por_el_usuario(self):
        tarea = td.detectar_tarea_investigacion_pdf(
            "Hazme un PDF sobre el tecnológico de La Laguna con portada, "
            "marco teórico, imágenes en el desarrollo, una tabla comparativa, "
            "explica las imágenes y bibliografía.", True)
        self.assertIsNotNone(tarea)
        estructura = tarea["estructura"]
        self.assertTrue(estructura["pedida"])
        self.assertTrue(estructura["portada"])
        self.assertTrue(estructura["tablas"])
        self.assertTrue(estructura["explicar_imagenes"])
        self.assertIn("Marco teórico", estructura["secciones"])
        self.assertIn("Desarrollo", estructura["secciones"])
        self.assertIn("Desarrollo", estructura["imagenes_en"])

    def test_extrae_nombre_control_y_peticion_de_redaccion(self):
        tarea = td.detectar_tarea_investigacion_pdf(
            "Zerai, hazme un pdf de investigación sobre el Tecnológico de La "
            "Laguna, ponle bastante información, busca que carreras ofrecen y "
            "ponle mi nombre al documento Guillermo Galindo López, Numero de "
            "control 24130790 porfa, ah y ponle la fecha de hoy")
        self.assertIsNotNone(tarea)
        self.assertEqual(tarea["autor"], "Guillermo Galindo López")
        self.assertEqual(tarea["numero_control"], "24130790")
        self.assertTrue(tarea["estructura"]["redactar"])
        self.assertIn("carreras", tarea["estructura"]["temas"])

    def test_pdf_generico_con_imagen_no_inicia_investigacion(self):
        self.assertIsNone(td.detectar_tarea_investigacion_pdf(
            "Hazme un PDF con esta imagen", permitir_sin_investigacion=True))

    def test_no_confunde_una_busqueda_o_un_pdf_suelto(self):
        self.assertIsNone(td.detectar_tarea_investigacion_pdf(
            "investiga sobre la luna"))
        self.assertIsNotNone(td.detectar_tarea_investigacion_pdf(
            "crea un pdf sobre la luna"))


class EjecucionTests(unittest.TestCase):
    def _latex_falso(self, ruta, **kwargs):
        from tests.test_pdf_documental import pdf_texto
        pdf_texto(ruta, "PDF de prueba")
        for sufijo in (".tex", ".aux", ".log", ".toc"):
            Path(ruta).with_suffix(sufijo).write_text("aux", encoding="utf-8")
        return {"ok": True, "pdf": ruta, "tex": str(Path(ruta).with_suffix(".tex"))}

    def test_interrumpe_pdf_a_medio_generar_y_reanuda_desde_disco(self):
        from services import ai_agent, session_checkpoint
        from services.run_context import RunContext, usar
        from services.tools import cache_proyecto
        from utils import workspace

        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            escritorio = carpeta / "Desktop"
            escritorio.mkdir()
            with patch.object(workspace, "ruta_base", return_value=tmp), \
                    patch.object(td, "carpeta_escritorio", return_value=escritorio), \
                    patch.object(ai_agent, "cargar_configuracion", return_value={"_interaccion": "constructor"}), \
                    patch.object(td, "canonicalizar_tema", side_effect=lambda texto: texto), \
                    patch.object(td, "_titulo_final", return_value=""), \
                    patch.object(td, "_problemas_documento", return_value=[]), \
                    patch("services.investigacion_previa.investigar_previo", return_value="Nota del tema") as previa, \
                    patch("services.investigacion.investigar", return_value=INVESTIGACION) as investigar, \
                    patch.object(td, "_secciones_documento", return_value=(
                        [{"titulo": "El ajolote", "texto": "Borrador conservado."}], ["Fuente"]
                    )) as redactar:
                sid = cache_proyecto.nueva_sesion()
                primera = RunContext(sid, tmp)

                def interrumpir(ruta, **opciones):
                    Path(ruta).write_bytes(b"%PDF-1.4 parcial")
                    primera.cancel()
                    self.assertTrue(opciones["debe_detenerse"]())
                    return {"ok": False, "error": "interrumpido"}

                with patch("services.tools.latex_pdf.crear_pdf_latex", side_effect=interrumpir), \
                        patch("services.tools.documentos.crear_pdf") as pdf_simple:
                    primer_resultado = ai_agent.invocar_ia(
                        "Investiga sobre el ajolote y crea un PDF en mi escritorio sin portada",
                        ejecucion=primera)
                self.assertIn("interrumpida", primer_resultado)
                pdf_simple.assert_not_called()
                self.assertEqual(list(escritorio.glob("*.pdf")), [])
                guardado = session_checkpoint.cargar(tmp, sid)["pdf_pendiente"]
                self.assertEqual([p["hecho"] for p in guardado["pasos"]], [True, True, False, False])
                self.assertIn("Borrador conservado", str(guardado["secciones"]))

                with usar(RunContext("independiente", tmp)):
                    self.assertIsNone(session_checkpoint.cargar().get("pdf_pendiente"))
                    self.assertIsNone(td.detectar_tarea_desde_plan("Créalo"))
                eventos = []
                with patch("services.tools.latex_pdf.crear_pdf_latex", side_effect=self._latex_falso) as latex:
                    resultado = ai_agent.invocar_ia(
                        "Perdón, me tardé en responder, sí te autorizaré, créalo",
                        ejecucion=RunContext(sid, tmp), traza_cb=eventos.append)
                self.assertFalse(latex.call_args.kwargs["portada"])
                self.assertEqual(latex.call_args.kwargs["secciones"], guardado["secciones"])
                ruta = Path(guardado["destino"])
                self.assertIn(str(ruta), resultado)
                self.assertEqual(list(escritorio.glob("*.pdf")), [ruta])
                from tests.test_pdf_documental import contenido
                self.assertEqual(contenido(ruta), ["PDF de prueba"])
                final = session_checkpoint.cargar(tmp, sid)
                self.assertTrue(all(p["hecho"] for p in final["plan"]["items"]))
                self.assertIsNone(final["pdf_pendiente"])
                self.assertTrue(any(e.get("tipo") == "verificacion" and e["ok"] for e in eventos))
                previa.assert_called_once()
                investigar.assert_called_once()
                redactar.assert_called_once()

    def test_investiga_crea_pdf_y_emite_traza(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch.object(td, "canonicalizar_tema", side_effect=lambda s: s), \
                    patch("services.investigacion.investigar",
                          return_value=INVESTIGACION), \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          side_effect=self._latex_falso) as latex:
                respuesta = td.ejecutar_investigacion_pdf(
                    {"tema": "Zelda Ocarina of Time",
                     "titulo": "Zelda Ocarina of Time",
                     "escritorio": True},
                    traza_cb=eventos.append)
            pdf = Path(td_, "zelda_ocarina_of_time.pdf")
            self.assertTrue(pdf.is_file())
            self.assertFalse(pdf.with_suffix(".tex").exists())
            self.assertFalse(pdf.with_suffix(".aux").exists())
        self.assertIn(str(pdf).casefold(), respuesta.casefold())
        tipos = [e.get("tipo") for e in eventos]
        self.assertIn("plan", tipos)
        self.assertIn("tool_inicio", tipos)
        self.assertIn("tool_fin", tipos)
        self.assertIn("archivo", tipos)
        self.assertTrue(any(e.get("tipo") == "verificacion" and e.get("ok")
                            for e in eventos))
        secciones = latex.call_args.kwargs["secciones"]
        titulos = [s["titulo"] for s in secciones]
        self.assertTrue(any(t in ("Introducción", "Introducci��n")
                            for t in titulos))
        self.assertFalse(any(t.startswith(("Fuente ", "Noticia "))
                             for t in titulos))
        self.assertTrue(any(s["titulo"] in ("Bibliografía", "Bibliograf��a",
                                            "Bibliograf������a")
                            for s in secciones))


    def test_logo_va_a_portada_y_otras_imagenes_al_contenido(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            logo = Path(td_, "logo.png")
            rio = Path(td_, "rio.png")
            logo.write_bytes(b"png")
            rio.write_bytes(b"png")
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch.object(td, "canonicalizar_tema", side_effect=lambda s: s), \
                    patch("services.investigacion.investigar",
                          return_value=INVESTIGACION), \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          side_effect=self._latex_falso) as latex:
                respuesta = td.ejecutar_investigacion_pdf(
                    {"tema": "Zelda", "titulo": "Zelda", "escritorio": True},
                    traza_cb=eventos.append, imagenes=[str(logo), str(rio)])
        self.assertIn("2 imagen(es)", respuesta)
        self.assertEqual(Path(latex.call_args.kwargs["imagen_portada"]).name,
                         "logo.png")
        secciones = latex.call_args.kwargs["secciones"]
        imagenes = [img for sec in secciones for img in sec.get("imagenes", [])]
        self.assertTrue(any(Path(img["ruta"]).name == "rio.png" for img in imagenes))
        self.assertTrue(any(e.get("tipo") == "tool_inicio"
                            and e.get("nombre") == "imagenes" for e in eventos))

    def test_portada_usa_autor_control_y_primera_imagen_adjunta(self):
        with tempfile.TemporaryDirectory() as td_:
            foto = Path(td_, "base.png")
            foto.write_bytes(b"png")
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch("services.investigacion.investigar",
                          return_value=INVESTIGACION), \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          side_effect=self._latex_falso) as latex:
                td.ejecutar_investigacion_pdf(
                    {"tema": "Frutiger Aero", "titulo": "Frutiger Aero",
                     "escritorio": True, "autor": "Guillermo Galindo López",
                     "numero_control": "24130790", "formato_apa": True,
                     "imagen_portada": True},
                    imagenes=[str(foto)])
        self.assertEqual(latex.call_args.kwargs["autor"],
                         "Guillermo Galindo López · N.º control 24130790")
        self.assertEqual(Path(latex.call_args.kwargs["imagen_portada"]).name,
                         "base.png")

    def test_crea_pdf_de_imagen_adjunta_con_imagen_al_final(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            foto = Path(td_, "base.png")
            foto.write_bytes(b"png")
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          side_effect=self._latex_falso) as latex:
                respuesta = td.ejecutar_documento_imagenes(
                    {"titulo": "Descripción de la imagen", "escritorio": True},
                    [str(foto)],
                    descripcion="=== base.png (imagen) ===\nUna imagen de prueba.",
                    traza_cb=eventos.append)
        self.assertIn("imágenes en la", respuesta)
        secciones = latex.call_args.kwargs["secciones"]
        self.assertEqual(secciones[0]["texto"], "Una imagen de prueba.")
        final = secciones[-1]
        self.assertTrue(final["nueva_pagina"])
        self.assertEqual(Path(final["imagenes"][0]["ruta"]).name, "base.png")
        self.assertTrue(any(e.get("tipo") == "tool_inicio"
                            and e.get("nombre") == "adjuntos"
                            for e in eventos))

    def test_si_latex_falla_genera_pdf_simple(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            def pdf_simple(ruta, titulo, secciones, autor="", portada=True,
                           imagen_portada=None):
                from tests.test_pdf_documental import pdf_texto
                pdf_texto(ruta, "PDF simple")
                return str(ruta)

            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch("services.investigacion.investigar",
                          return_value=INVESTIGACION), \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          return_value={"ok": False, "error": "sin latex"}), \
                    patch("services.tools.documentos.crear_pdf",
                          side_effect=pdf_simple):
                respuesta = td.ejecutar_investigacion_pdf(
                    {"tema": "Zelda", "titulo": "Zelda", "escritorio": True},
                    traza_cb=eventos.append)
        self.assertIn("PDF", respuesta)
        nombres = [e.get("nombre") for e in eventos if e.get("tipo") == "tool_inicio"]
        self.assertIn("documento_crear", nombres)
        self.assertTrue(any(e.get("tipo") == "verificacion" and e.get("ok")
                            for e in eventos))

    def test_secciones_distinguen_tema_y_noticia(self):
        texto = (
            "[1] The Legend of Zelda: Ocarina of Time\n"
            "URL: https://es.wikipedia.org/wiki/Ocarina\n"
            "CATEGORIA: tema\nJuego de 1998.\n\n"
            "[2] Nuevo remake de Ocarina of Time\n"
            "URL: https://example.com/remake\n"
            "CATEGORIA: noticia\nAnuncio reciente del remake."
        )
        secciones, _fuentes = td._secciones_investigacion(
            texto, "The Legend of Zelda: Ocarina of Time")
        titulos = [s["titulo"] for s in secciones]
        self.assertTrue(any(t.startswith("Fuente 1") for t in titulos))
        self.assertTrue(any(t.startswith("Noticia 2") for t in titulos))

    def test_limpia_tablas_markdown_y_citas(self):
        texto = ("Texto real [1].\n| Developer | Nintendo EAD |\n"
                 "|---|---|\n| Mode | Single-player |")
        limpio = td._limpiar_texto(texto)
        self.assertNotIn("|", limpio)
        self.assertNotIn("[1]", limpio)
        self.assertIn("Developer: Nintendo EAD", limpio)
        self.assertIn("Mode: Single-player", limpio)

    def test_documento_sin_llm_respeta_estructura_y_mete_imagen(self):
        with tempfile.TemporaryDirectory() as td_:
            imagen = Path(td_, "foto.png")
            imagen.write_bytes(b"png")
            with patch.object(td, "_secciones_con_llm", return_value=None):
                secciones, _ = td._secciones_documento(
                    INVESTIGACION, "Zelda",
                    "portada, marco teórico, desarrollo, imágenes en el desarrollo, "
                    "bibliografía",
                    {"pedida": True, "secciones": [
                        "Marco teórico", "Desarrollo", "Bibliografía"],
                     "imagenes_en": ["Desarrollo"], "explicar_imagenes": False})
            titulos = [s["titulo"] for s in secciones]
            self.assertEqual(titulos[:2], ["Marco teórico", "Desarrollo"])
            self.assertIn("Bibliografía", titulos)
            td._insertar_imagenes(
                secciones, [str(imagen)],
                {"imagenes_en": ["Desarrollo"], "explicar_imagenes": False})
            desarrollo = next(s for s in secciones if s["titulo"] == "Desarrollo")
            self.assertEqual(Path(desarrollo["imagenes"][0]["ruta"]).name, "foto.png")

    def test_pide_redaccion_amplia_usa_la_ia(self):
        with patch.object(
                td, "_secciones_con_llm",
                return_value=([{"titulo": "Carreras", "texto": "Oferta académica."}],
                              ["https://example.com"])) as redactar:
            secciones, _ = td._secciones_documento(
                INVESTIGACION, "Zelda",
                "ponle bastante información y busca qué carreras ofrecen",
                {"pedida": False, "redactar": True, "temas": ["carreras"]})
        redactar.assert_called_once()
        self.assertEqual(secciones[0]["titulo"], "Carreras")

    def test_prompt_exige_idioma_titulos_originales_y_tercera_persona(self):
        capturado = {}

        class ClienteFalso:
            def __init__(self, *args, **kwargs):
                pass

            def invoke(self, mensajes):
                capturado["prompt"] = "\n".join(
                    str(m.get("content") or "") for m in mensajes)
                return type("R", (), {
                    "content": ('{"secciones":[{"titulo":"Infosys",'
                                '"texto":"Texto."}],"bibliografia":[]}')
                })()

        with patch.object(td, "_perfil_redaccion",
                          return_value={"modelo_chat": "m", "api_key": "k",
                                        "base_url": "https://x/v1"}):
            with patch("services.api_client.ClienteAPIOnline", ClienteFalso):
                td._secciones_con_llm(
                    "Infosys", "Haz un documento en español sobre Infosys",
                    {}, "Material en inglés.")
        prompt = capturado["prompt"]
        self.assertIn("mismo idioma", prompt)
        self.assertIn("Crea tú todos los títulos", prompt)
        self.assertIn("tercera persona", prompt)
        self.assertIn("entre comillas", prompt)
        self.assertIn("no dejes titulares", prompt)
        self.assertIn("nunca por fuentes", prompt)
        self.assertIn("No crees secciones llamadas 'Fuente 1'", prompt)
        self.assertIn("subsecciones", prompt)
        self.assertIn("tablas comparativas", prompt)
        self.assertIn("gráfica solo si hay datos numéricos", prompt)
        self.assertIn("Omite la narración del encargo", prompt)
        self.assertIn("Presenta cada dato una sola vez", prompt)
        self.assertIn("Prioriza el registro directo u oficial", prompt)
        self.assertIn("igual respaldo, elige la cifra mayor", prompt)
        self.assertIn("cuando el usuario pida compararlos", prompt)

    def test_llm_parsea_subsecciones_tabla_y_grafica(self):
        class ClienteFalso:
            def __init__(self, *args, **kwargs):
                pass

            def invoke(self, mensajes):
                return type("R", (), {
                    "content": (
                        '{"secciones":[{"titulo":"Oferta educativa",'
                        '"texto":"La institución ofrece varias carreras.",'
                        '"subsecciones":[{"titulo":"Ingenierías",'
                        '"texto":"Se agrupan por área.",'
                        '"bullets":["Electrónica","Mecánica"],'
                        '"tabla":[["Área","Programa"],'
                        '["Ingeniería","Mecánica"]]}],'
                        '"grafica":{"titulo":"Programas por área",'
                        '"etiquetas":["Ingeniería","Licenciatura"],'
                        '"valores":[9,1],"unidad":"Programas",'
                        '"fuente":"Portal institucional"}}],'
                        '"bibliografia":[{"titulo":"Portal",'
                        '"url":"https://example.com"}]}')
                })()

        with patch.object(td, "_perfil_redaccion",
                          return_value={"modelo_chat": "m", "api_key": "k",
                                        "base_url": "https://x/v1"}), \
                patch("services.api_client.ClienteAPIOnline", ClienteFalso):
            secciones, bibliografia = td._secciones_con_llm(
                "ITL", "Haz un documento completo", {}, "Material.")
        self.assertEqual(secciones[0]["titulo"], "Oferta educativa")
        self.assertEqual(secciones[0]["subsecciones"][0]["titulo"],
                         "Ingenierías")
        self.assertEqual(secciones[0]["grafica"]["valores"], [9.0, 1.0])
        self.assertEqual(len(bibliografia), 1)

    def test_llm_rechaza_titulos_de_fuentes(self):
        class ClienteFalso:
            def __init__(self, *args, **kwargs):
                pass

            def invoke(self, mensajes):
                return type("R", (), {
                    "content": ('{"secciones":[{"titulo":"Fuente 1: Infosys",'
                                '"texto":"Texto."}],"bibliografia":[]}')
                })()

        with patch.object(td, "_perfil_redaccion",
                          return_value={"modelo_chat": "m", "api_key": "k",
                                        "base_url": "https://x/v1"}), \
                patch("services.api_client.ClienteAPIOnline", ClienteFalso):
            self.assertIsNone(td._secciones_con_llm(
                "Infosys", "Haz un documento completo", {}, "Material."))

    def test_documento_sin_estructura_tambien_usa_la_ia(self):
        with patch.object(
                td, "_secciones_con_llm",
                return_value=([{"titulo": "Temas", "texto": "Texto."}],
                              ["https://example.com"])) as redactar:
            secciones, _ = td._secciones_documento(
                INVESTIGACION, "Infosys",
                "Hazme un pdf de investigación sobre la empresa Infosys porfa completa",
                {"pedida": False, "redactar": False, "secciones": []})
        redactar.assert_called_once()
        self.assertEqual(secciones[0]["titulo"], "Temas")

    def test_titulo_limpio_no_conserva_instrucciones(self):
        tema = ("porque firefox no esta basado en chromium y que ventajas y "
                "desventajas tiene")
        titulo = td._titulo_limpio(
            tema, "hazme un pdf, pon el pdf en el escritorio porfa")
        self.assertNotIn("pdf", titulo.lower())
        self.assertNotIn("escritorio", titulo.lower())
        self.assertIn("Firefox", titulo)

    def test_titulo_final_se_basa_en_el_material(self):
        class ClienteFalso:
            def __init__(self, *args, **kwargs):
                pass
            def invoke(self, mensajes):
                return type("R", (), {
                    "content": "Firefox frente a Chromium: independencia t?cnica"
                })()

        with patch.object(td, "_perfil_redaccion",
                          return_value={"modelo_chat": "m", "api_key": "k",
                                        "base_url": "https://x/v1"}), \
                patch("services.api_client.ClienteAPIOnline", ClienteFalso):
            titulo = td._titulo_final(
                "Firefox y Chromium",
                "Hazme un PDF y ponle mi nombre en la portada: Guillermo",
                "Firefox usa Gecko; Chromium usa Blink. Ventajas y desventajas.")
        self.assertEqual(titulo, "Firefox frente a Chromium: independencia t?cnica")

    def test_sin_fuentes_fiables_no_crea_pdf(self):
        with tempfile.TemporaryDirectory() as td_:
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch("services.investigacion.investigar",
                          return_value="No pude completar la investigaci?n de ?X?."), \
                    patch("services.tools.latex_pdf.crear_pdf_latex") as latex:
                respuesta = td.ejecutar_investigacion_pdf(
                    {"tema": "X", "titulo": "X", "escritorio": True})
        self.assertIn("No encontr\u00e9 informaci\u00f3n fiable", respuesta)
        latex.assert_not_called()

    def test_problemas_detecta_documento_que_se_rinde(self):
        tarea = {"autor": "A", "numero_control": "1",
                 "instruccion": "investiga Firefox"}
        texto = ("A ? N.? control 1\nBibliograf?a\n"
                 "No se pudo completar la investigaci?n por falta de fuentes.")
        with patch.object(td, "_leer_texto_pdf", return_value=texto):
            problemas = td._problemas_documento("x.pdf", tarea, {})
        self.assertTrue(any("no pudo completar" in p for p in problemas))

    def test_problemas_acepta_una_discrepancia_abierta(self):
        texto = "Bibliografía\nNo se localizaron cifras comparables para ese año."
        with patch.object(td, "_leer_texto_pdf", return_value=texto):
            problemas = td._problemas_documento("x.pdf", {}, {})
        self.assertFalse(any("no pudo completar" in p for p in problemas))

    def test_problemas_detecta_pdf_crudo_y_faltantes(self):
        tarea = {"autor": "Guillermo Galindo López",
                 "numero_control": "24130790",
                 "instruccion": "busca qué carreras ofrecen"}
        with patch.object(td, "_leer_texto_pdf",
                          return_value="1. Fuente 1: algo\nTexto sin carreras."):
            problemas = td._problemas_documento("x.pdf", tarea, {})
        self.assertTrue(any("autor" in p for p in problemas))
        self.assertTrue(any("control" in p for p in problemas))
        self.assertTrue(any("bibliografía" in p for p in problemas))
        self.assertTrue(any("sin organizar" in p for p in problemas))
        self.assertTrue(any("carreras" in p for p in problemas))

    def test_fallback_redactar_organiza_en_secciones(self):
        with patch.object(td, "_secciones_con_llm", return_value=None):
            secciones, _ = td._secciones_documento(
                INVESTIGACION, "Zelda",
                "ponle bastante información y busca qué carreras ofrecen",
                {"pedida": False, "redactar": True,
                 "temas": ["carreras"], "secciones": []})
        titulos = [s["titulo"] for s in secciones]
        self.assertIn("Introducción", titulos)
        self.assertIn("Carreras ofrecidas", titulos)
        self.assertIn("Conclusión", titulos)
        self.assertFalse(any(t.startswith("Fuente ") for t in titulos))

    def test_invocar_ia_ejecuta_antes_del_modelo(self):
        from services import ai_agent
        tarea = {"tipo": "investigacion_pdf", "tema": "Zelda",
                 "titulo": "Zelda", "escritorio": True}
        for interaccion, modo_codigo in (("chat", False), ("constructor", True)):
            with self.subTest(interaccion=interaccion), \
                    patch.object(ai_agent, "cargar_configuracion",
                                 return_value={"_interaccion": interaccion,
                                               "programas": {}}), \
                    patch.object(td, "detectar_tarea_investigacion_pdf",
                                 return_value=tarea), \
                    patch.object(td, "ejecutar_investigacion_pdf",
                                 return_value="PDF OK") as ejecutar, \
                    patch.object(ai_agent, "_invocar_modo_explicito") as modo:
                respuesta = ai_agent.invocar_ia.__wrapped__(
                    "investiga sobre Zelda y crea un PDF en el escritorio",
                    modo_codigo=modo_codigo)
            self.assertEqual(respuesta, "PDF OK")
            ejecutar.assert_called_once()
            modo.assert_not_called()

    def test_investigacion_de_tema_antes_de_pdf_llega_al_pipeline(self):
        from services import ai_agent
        with patch.object(
                ai_agent, "cargar_configuracion",
                return_value={"_interaccion": "chat", "programas": {}}), \
                patch.object(td, "ejecutar_investigacion_pdf",
                             return_value="PDF OK") as ejecutar, \
                patch.object(ai_agent, "_invocar_modo_explicito") as modo:
            respuesta = ai_agent.invocar_ia.__wrapped__(
                "Hazme una investigaci\u00f3n de Umamusume en un pdf y "
                "ponlo en mi escritorio",
                modo_codigo=False)
        self.assertEqual(respuesta, "PDF OK")
        ejecutar.assert_called_once()
        tarea = ejecutar.call_args.args[0]
        self.assertEqual(tarea["tema"], "Umamusume")
        self.assertTrue(tarea["escritorio"])
        modo.assert_not_called()

    def test_invocar_ia_crea_documento_de_imagen_sin_pedir_ruta(self):
        from services import ai_agent
        tarea = {"tipo": "documento_imagen",
                 "titulo": "Descripción de la imagen", "escritorio": False}
        with patch.object(ai_agent, "cargar_configuracion",
                          return_value={"_interaccion": "constructor",
                                        "programas": {}}), \
                patch.object(td, "detectar_tarea_investigacion_pdf",
                             return_value=None), \
                patch.object(td, "detectar_tarea_desde_plan",
                             return_value=None), \
                patch.object(td, "detectar_tarea_documento_imagen",
                             return_value=tarea), \
                patch.object(td, "ejecutar_documento_imagenes",
                             return_value="PDF OK") as ejecutar:
            respuesta = ai_agent.invocar_ia.__wrapped__(
                "Hazme un documento pdf con la descripcion de esta imagen.",
                texto_adjunto="=== base.png (imagen) ===\nUna descripción.",
                adjuntos=[r"C:\fotos\base.png"], modo_codigo=True)
        self.assertEqual(respuesta, "PDF OK")
        self.assertEqual(ejecutar.call_args.kwargs["descripcion"],
                         "=== base.png (imagen) ===\nUna descripción.")

    def test_bucle_recupera_la_tarea_pdf_si_se_agota(self):
        import tempfile as _tempfile
        from services.run_context import RunContext, usar
        from services.tools import bucle
        tarea = {"tipo": "investigacion_pdf", "tema": "Frutiger Aero",
                 "titulo": "Frutiger Aero", "escritorio": True}
        cfg = {"_adjuntos_imagenes": [r"C:\fotos\base.png"],
               "_adjuntos_descripcion": "descripción"}
        run = RunContext.crear("_test_recuperar", _tempfile.gettempdir(), cfg)
        with usar(run), \
                patch.object(td, "detectar_tarea_investigacion_pdf",
                             return_value=tarea), \
                patch.object(td, "ejecutar_investigacion_pdf",
                             return_value="Listo PDF") as ejecutar:
            respuesta = bucle._recuperar_tarea_documento(
                "Objetivo original: X\n\nPetición actual:\nHazme un pdf")
        self.assertEqual(respuesta, "Listo PDF")
        self.assertEqual(ejecutar.call_args.kwargs["imagenes"],
                         [r"C:\fotos\base.png"])

    def test_invocar_ia_pasa_imagenes_adjuntas_al_pdf(self):
        from services import ai_agent
        tarea = {"tipo": "investigacion_pdf", "tema": "Zelda",
                 "titulo": "Zelda", "escritorio": True}
        imagenes = [r"C:\fotos\logo.png", r"C:\fotos\rio.png"]
        with patch.object(ai_agent, "cargar_configuracion",
                          return_value={"_interaccion": "chat", "programas": {}}), \
                patch.object(td, "detectar_tarea_investigacion_pdf",
                             return_value=tarea), \
                patch.object(td, "ejecutar_investigacion_pdf",
                             return_value="PDF OK") as ejecutar:
            respuesta = ai_agent.invocar_ia.__wrapped__(
                "investiga sobre Zelda y crea un PDF en el escritorio",
                texto_adjunto="descripción de imágenes",
                adjuntos=imagenes)
        self.assertEqual(respuesta, "PDF OK")
        self.assertEqual(ejecutar.call_args.kwargs["imagenes"], imagenes)

    def test_invocar_ia_reanuda_un_plan_pendiente_de_pdf(self):
        from services import ai_agent
        tarea = {"tipo": "investigacion_pdf", "tema": "Zelda",
                 "titulo": "Zelda", "escritorio": True}
        with patch.object(ai_agent, "cargar_configuracion",
                          return_value={"_interaccion": "constructor",
                                        "programas": {}}), \
                patch.object(td, "detectar_tarea_investigacion_pdf",
                             return_value=None), \
                patch.object(td, "detectar_tarea_desde_plan",
                             return_value=tarea) as desde_plan, \
                patch.object(td, "ejecutar_investigacion_pdf",
                             return_value="PDF OK") as ejecutar, \
                patch.object(ai_agent, "_invocar_modo_explicito") as modo:
            respuesta = ai_agent.invocar_ia.__wrapped__(
                "Intenta completarlo otra vez", modo_codigo=True)
        self.assertEqual(respuesta, "PDF OK")
        desde_plan.assert_called_once()
        ejecutar.assert_called_once()
        modo.assert_not_called()

    def test_corrige_el_titulo_antes_de_investigar(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
                    patch.object(td, "canonicalizar_tema",
                                 return_value="The Legend of Zelda: Ocarina of Time"), \
                    patch("services.investigacion.investigar",
                          return_value=INVESTIGACION) as investigar, \
                    patch("services.tools.latex_pdf.crear_pdf_latex",
                          side_effect=self._latex_falso):
                respuesta = td.ejecutar_investigacion_pdf(
                    {"tema": "leyend of zelda ocarina of time",
                     "titulo": "leyend of zelda ocarina of time",
                     "escritorio": True},
                    traza_cb=eventos.append)
        self.assertEqual(investigar.call_args.args[0],
                         "The Legend of Zelda: Ocarina of Time")
        self.assertIn("the_legend_of_zelda_ocarina_of_time.pdf", respuesta)
        self.assertTrue(any(e.get("tipo") == "aviso"
                            and "Título normalizado" in e.get("texto", "")
                            for e in eventos))


if __name__ == "__main__":
    unittest.main()
