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

    def test_no_confunde_una_busqueda_o_un_pdf_suelto(self):
        self.assertIsNone(td.detectar_tarea_investigacion_pdf(
            "investiga sobre la luna"))
        self.assertIsNone(td.detectar_tarea_investigacion_pdf(
            "crea un pdf sobre la luna"))


class EjecucionTests(unittest.TestCase):
    def _latex_falso(self, ruta, **kwargs):
        Path(ruta).write_bytes(b"%PDF-1.4 prueba")
        for sufijo in (".tex", ".aux", ".log", ".toc"):
            Path(ruta).with_suffix(sufijo).write_text("aux", encoding="utf-8")
        return {"ok": True, "pdf": ruta, "tex": str(Path(ruta).with_suffix(".tex"))}

    def test_investiga_crea_pdf_y_emite_traza(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            with patch.object(td, "carpeta_escritorio", return_value=Path(td_)), \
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
        self.assertIn(str(pdf), respuesta)
        tipos = [e.get("tipo") for e in eventos]
        self.assertIn("plan", tipos)
        self.assertIn("tool_inicio", tipos)
        self.assertIn("tool_fin", tipos)
        self.assertIn("archivo", tipos)
        self.assertTrue(any(e.get("tipo") == "verificacion" and e.get("ok")
                            for e in eventos))
        secciones = latex.call_args.kwargs["secciones"]
        self.assertTrue(any("Fuente 1" in s["titulo"] for s in secciones))
        self.assertTrue(any(s["titulo"] == "Fuentes consultadas"
                            for s in secciones))

    def test_si_latex_falla_genera_pdf_simple(self):
        eventos = []
        with tempfile.TemporaryDirectory() as td_:
            def pdf_simple(ruta, titulo, secciones, autor="", portada=True):
                Path(ruta).write_bytes(b"%PDF-1.4 simple")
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

    def test_invocar_ia_ejecuta_antes_del_modelo(self):
        from services import ai_agent
        tarea = {"tipo": "investigacion_pdf", "tema": "Zelda",
                 "titulo": "Zelda", "escritorio": True}
        with patch.object(ai_agent, "cargar_configuracion",
                          return_value={"_interaccion": "chat", "programas": {}}), \
                patch.object(td, "detectar_tarea_investigacion_pdf",
                             return_value=tarea), \
                patch.object(td, "ejecutar_investigacion_pdf",
                             return_value="PDF OK") as ejecutar, \
                patch.object(ai_agent, "_invocar_modo_explicito") as modo:
            respuesta = ai_agent.invocar_ia.__wrapped__(
                "investiga sobre Zelda y crea un PDF en el escritorio")
        self.assertEqual(respuesta, "PDF OK")
        ejecutar.assert_called_once()
        modo.assert_not_called()


if __name__ == "__main__":
    unittest.main()
