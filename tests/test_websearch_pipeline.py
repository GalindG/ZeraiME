import time
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class PipelinePlanearTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipe = importar("services.websearch.pipeline", cls)

    def test_planear_sin_llm_usa_fallback(self):
        plan = self.pipe.planear("oye zerai dime quién ganó el mundial")
        self.assertTrue(plan["queries"])
        self.assertNotIn("zerai", plan["queries"][0].lower())
        self.assertEqual(plan["intent"], "otro")

    def test_planear_con_llm_parsea_json(self):
        def llm(_prompt):
            return '{"queries": ["mundial qatar 2022 ganador"], "intent": "hecho"}'
        plan = self.pipe.planear("quien gano el mundial", llm_fn=llm)
        self.assertEqual(plan["queries"], ["mundial qatar 2022 ganador"])
        self.assertEqual(plan["intent"], "hecho")

    def test_planear_llm_ruidoso_cae_a_fallback(self):
        plan = self.pipe.planear("receta de pozole", llm_fn=lambda _p: "no soy json")
        self.assertTrue(plan["queries"])

    def test_planear_llm_lento_respeta_timeout(self):
        def lento(_p):
            time.sleep(1.0)
            return '{"queries": ["tarde"]}'
        with patch.object(self.pipe, "TIMEOUT_REESCRITURA", 0.2):
            t0 = time.time()
            plan = self.pipe.planear("consulta cualquiera", llm_fn=lento)
        self.assertLess(time.time() - t0, 0.9)
        self.assertTrue(plan["queries"])


class PipelineContextoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipe = importar("services.websearch.pipeline", cls)

    def test_contexto_sin_candidatos(self):
        res = self.pipe.construir_contexto("x", [])
        self.assertFalse(res["ok"])

    def test_un_candidato_usa_snippet_y_no_descarga(self):
        candidatos = [{
            "titulo": "T", "url": "https://example.com/a",
            "snippet": "Kerygma Flores es una actriz de doblaje mexicana.",
        }]
        with patch.object(self.pipe, "_descargar_varios") as descargar:
            res = self.pipe.construir_contexto("kerygma flores", candidatos)
        descargar.assert_not_called()
        self.assertTrue(res["ok"])
        self.assertIn("actriz de doblaje", res["contexto"])

    def test_dos_candidatos_descarga_y_filtra_ruido(self):
        candidatos = [
            {"titulo": "A", "url": "https://a.com", "snippet": "dato A"},
            {"titulo": "B", "url": "https://b.com", "snippet": "dato B"},
        ]
        pagina = " ".join(["consulta larga prueba contenido"] * 30)
        ruido = " ".join(["Consultado el Archivado desde Recuperado el"] * 40)

        def fake_descarga(urls, timeout=5.0, deadline=None):
            return [(urls[0], pagina), (urls[1], ruido)]

        with patch.object(self.pipe, "_descargar_varios", side_effect=fake_descarga):
            res = self.pipe.construir_contexto("consulta larga de prueba", candidatos)
        self.assertTrue(res["ok"])
        self.assertIn("contenido", res["contexto"])
        self.assertLessEqual(len(res["contexto"]), self.pipe.MAX_CHARS_CONTEXTO)

    def test_prefiere_fuente_no_wikipedia(self):
        candidatos = [
            {"titulo": "W", "url": "https://es.wikipedia.org/wiki/X",
             "snippet": "articulo de wikipedia"},
            {"titulo": "N", "url": "https://noticia.com/x",
             "snippet": "noticia sobre el tema"},
        ]
        res = self.pipe.construir_contexto("tema", candidatos)
        self.assertTrue(res["ok"])
        self.assertNotIn("[es.wikipedia.org]", res["contexto"])

    def test_sin_relevancia_devuelve_ok_false(self):
        candidatos = [
            {"titulo": "U", "url": "https://urbandictionary.com/x",
             "snippet": "qwertyuiopasdfghjklzxcvbnm es un teclado de letras"},
        ]
        res = self.pipe.construir_contexto(
            "zxqwvbn asdfghjkl qwerty", candidatos)
        self.assertFalse(res["ok"])
        self.assertEqual(res["contexto"], "")

    def test_umbral_mayoria_de_terminos(self):
        # Query con 2 términos de contenido: hacen falta ambos (mayoría estricta).
        incompleto = [
            {"titulo": "T", "url": "https://x.com",
             "snippet": "esta nota habla del mundial y de otras cosas"},
        ]
        self.assertFalse(
            self.pipe.construir_contexto("mundial qatar", incompleto)["ok"])
        completo = [
            {"titulo": "T", "url": "https://x.com",
             "snippet": "el mundial de qatar se jugo en invierno"},
        ]
        self.assertTrue(
            self.pipe.construir_contexto("mundial qatar", completo)["ok"])

    def test_no_existe_nombre_con_apellido_comun(self):
        candidatos = [
            {"titulo": "T", "url": "https://tiktok.com/x",
             "snippet": "Vasquez_Zzz en TikTok, perfil con videos"},
        ]
        res = self.pipe.construir_contexto("Blorptar Vasquez Zzz", candidatos)
        self.assertFalse(res["ok"])
        self.assertEqual(res["contexto"], "")

    def test_terminos_contenido_ignora_stopwords(self):
        terminos = self.pipe._terminos_contenido("quien gano el mundial 2022")
        self.assertIn("mundial", terminos)
        self.assertIn("2022", terminos)
        self.assertNotIn("el", terminos)
        self.assertNotIn("quien", terminos)

    def test_tiempos_por_etapa(self):
        candidatos = [
            {"titulo": "T", "url": "https://x.com",
             "snippet": "noticia sobre el tema central"},
        ]
        res = self.pipe.construir_contexto("tema central", candidatos)
        self.assertIn("descargar", res["tiempos"])
        self.assertIn("rankear", res["tiempos"])


class ConversionShortCircuitTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = importar("services.web_search", cls)

    def test_conversion_no_usa_busqueda_web(self):
        with patch.object(self.web, "verificar_conexion",
                          side_effect=AssertionError("no debe buscar en la web")):
            resultado = self.web.obtener_contexto_factual("10 kilometros a metros")
        self.assertIn("10,000", resultado)
