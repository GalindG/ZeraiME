import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from services import tareas_documentos as documentos
from services.investigacion_previa import investigar_previo


def _perfil():
    return {
        "base_url": "https://api.deepseek.com/v1", "api_key": "clave-de-prueba",
        "modelo_chat": "deepseek-flash", "modelo_codigo": "deepseek-flash",
        "max_tokens": 8192, "timeout": 60, "context_window": 32768,
    }


def _respuesta(texto, **metadatos):
    respuesta = Mock(status_code=200)
    respuesta.json.return_value = {"choices": [{
        "finish_reason": "stop", "message": {"content": texto, **metadatos},
    }]}
    return respuesta


def _busqueda():
    return [{"calls": [{"type": "deepseek_web_search", "kind": "deep_search",
                       "status": "completed", "action": {"type": "search"}}]}]


def _cita(texto, titulo, url):
    return {"type": "url_citation", "url_citation": {
        "title": titulo, "url": url, "start_index": 0, "end_index": len(texto),
    }}


class InvestigacionPreviaTests(unittest.TestCase):
    def _pdf_falso(self, ruta, **kwargs):
        from tests.test_pdf_documental import pdf_texto
        pdf_texto(ruta, "PDF de prueba")
        return {"ok": True, "pdf": str(ruta)}

    def test_informe_integra_citas_y_conserva_el_material(self):
        casos = (
            ("Monterrey", "https://censos.example/municipios", "Registro demográfico",
             "Ciudad: más de 1.1 millones frente a 1.2 millones. "
             "Zona metropolitana: más de 5 millones frente a 3.3 millones."),
            ("Canal de Panamá", "https://atlas.example/esclusas", "Atlas de infraestructura",
             "Las esclusas elevan y descienden los barcos entre distintos niveles de agua."),
        )
        for tema, url, publicacion, dato in casos:
            with self.subTest(tema=tema), tempfile.TemporaryDirectory() as tmp:
                material = (
                    f"Investigación sobre «{tema}».\n"
                    f"[1] Resumen de Google IA sobre {tema}\n"
                    "URL: https://www.google.com/search?q=ejemplo\n" + dato
                )
                nota = f"Nota con fecha y delimitación sobre {tema}."
                fases = []

                def buscar_original(consulta, **kwargs):
                    fases.append("habitual")
                    self.assertEqual(consulta, tema)
                    return material

                def responder(url_api, **opciones):
                    cuerpo = opciones["json"]
                    if cuerpo.get("tools"):
                        fases.append("previa")
                        self.assertEqual(cuerpo["tools"], [{"type": "deepseek_web_search"}])
                        self.assertEqual(cuerpo["thinking"], {"type": "enabled"})
                        self.assertEqual(cuerpo["messages"][-1]["content"], tema)
                        self.assertFalse(cuerpo["stream"])
                        return _respuesta(nota, annotations=[_cita(nota, publicacion, url)],
                                          server_tool_calls=_busqueda())
                    if cuerpo["messages"][0]["content"].startswith("Eres editor"):
                        self.assertEqual(cuerpo["thinking"], {"type": "disabled"})
                        return _respuesta(tema)
                    if "\n\nBORRADOR:\n" in cuerpo["messages"][-1]["content"]:
                        fases.append("revisión")
                        self.assertIn("fechas y cifras contradictorias", cuerpo["messages"][-1]["content"])
                        self.assertIn("Este informe describe el proceso", cuerpo["messages"][-1]["content"])
                        return _respuesta(json.dumps({
                            "secciones": [{"titulo": "Hallazgos", "texto": dato}],
                            "bibliografia": [{"titulo": publicacion, "url": url}],
                        }))
                    fases.append("redacción")
                    self.assertEqual(cuerpo["thinking"], {"type": "enabled"})
                    self.assertEqual(cuerpo["reasoning_effort"], "low")
                    self.assertEqual(cuerpo["response_format"], {"type": "json_object"})
                    prompt = cuerpo["messages"][-1]["content"]
                    self.assertIn(material, prompt)
                    self.assertIn(nota, prompt)
                    self.assertIn(publicacion, prompt)
                    self.assertIn(url, prompt)
                    self.assertIn("Cita las publicaciones originales", prompt)
                    self.assertIn("consérvalo en la síntesis sin asignarle una cita inventada", prompt)
                    self.assertNotIn("usalo como fuente principal", prompt)
                    return _respuesta(json.dumps({
                        "secciones": [{"titulo": "Hallazgos",
                                       "texto": f"Este informe describe el proceso. {dato}"}],
                        "bibliografia": [{"titulo": publicacion, "url": url}],
                    }))

                with patch("services.investigacion_previa.obtener_config_api", return_value=_perfil()), \
                        patch.object(documentos, "_perfil_redaccion", return_value=_perfil()), \
                        patch.object(documentos, "canonicalizar_tema", side_effect=lambda texto: texto), \
                        patch.object(documentos, "carpeta_escritorio", return_value=Path(tmp)), \
                        patch.object(documentos, "_problemas_documento", return_value=[]), \
                        patch("services.investigacion.investigar", side_effect=buscar_original), \
                        patch("requests.Session.post", side_effect=responder), \
                        patch("services.tools.latex_pdf.crear_pdf_latex",
                              side_effect=self._pdf_falso) as crear:
                    respuesta = documentos.ejecutar_investigacion_pdf(
                        {"tema": tema, "titulo": tema, "escritorio": True})
                self.assertIn("creé el PDF", respuesta)
                self.assertEqual(fases, ["previa", "habitual", "redacción", "revisión"])
                secciones = crear.call_args.kwargs["secciones"]
                self.assertEqual(secciones[0]["texto"], dato)
                self.assertEqual(secciones[-1]["bullets"], [f"{publicacion}. {url}"])
                self.assertNotIn("Google IA", str(secciones))
                self.assertNotIn("DeepSeek", str(secciones))

    def test_error_api_y_respuesta_sin_citas_continuan_con_la_investigacion(self):
        sin_citas = _respuesta("Nota sin citas", server_tool_calls=_busqueda())
        sin_busqueda = _respuesta("Nota", annotations=[
            _cita("Nota", "Portal", "https://datos.example/tema")])
        inesperada = _respuesta("Nota")
        inesperada.json.return_value["choices"][0]["message"] = "Mensaje inesperado"
        for respuesta in (requests.Timeout(), sin_citas, sin_busqueda, inesperada):
            with self.subTest(respuesta=type(respuesta)), tempfile.TemporaryDirectory() as tmp:
                material = "[1] Portal\nURL: https://datos.example/tema\nUn dato de prueba."
                with patch("services.investigacion_previa.obtener_config_api", return_value=_perfil()), \
                        patch.object(documentos, "_perfil_redaccion", return_value=None), \
                        patch.object(documentos, "carpeta_escritorio", return_value=Path(tmp)), \
                        patch.object(documentos, "_problemas_documento", return_value=[]), \
                        patch("services.investigacion.investigar", return_value=material) as habitual, \
                        patch("requests.Session.post", side_effect=(
                            [respuesta] if isinstance(respuesta, Exception) else None),
                            return_value=respuesta) as previa, \
                        patch("services.tools.latex_pdf.crear_pdf_latex",
                              side_effect=self._pdf_falso):
                    resultado = documentos.ejecutar_investigacion_pdf(
                        {"tema": "Tema de prueba", "titulo": "Tema", "escritorio": True})
                self.assertIn("creé el PDF", resultado)
                previa.assert_called_once()
                habitual.assert_called_once()

    def test_perfil_de_otro_endpoint_no_hace_la_llamada(self):
        perfil = {**_perfil(), "base_url": "https://api.example/v1"}
        with patch("services.investigacion_previa.obtener_config_api", return_value=perfil), \
                patch("requests.Session.post") as solicitar:
            self.assertEqual(investigar_previo("Tema"), "")
        solicitar.assert_not_called()
