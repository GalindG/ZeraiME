from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class WebSearchPureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.web_search", cls)

    def tearDown(self):
        self.mod._cache_contexto.clear()

    def test_termino_invalido(self):
        self.assertFalse(self.mod._termino_parece_valido(""))
        self.assertFalse(self.mod._termino_parece_valido("??"))
        self.assertFalse(self.mod._termino_parece_valido("ab"))

    def test_termino_valido(self):
        self.assertTrue(self.mod._termino_parece_valido("Python"))
        self.assertTrue(self.mod._termino_parece_valido("Torreón"))

    def test_limpieza_de_termino(self):
        resultado = self.mod._limpiar_termino(
            "  Hola Zerai, ¿qué es Python?  "
        )
        self.assertTrue(resultado)
        self.assertNotIn("zerai", resultado.lower())

    def test_detecta_opinion_personal(self):
        self.assertTrue(
            self.mod._parece_opinion_personal("En mi opinión, esto es mejor.")
        )
        self.assertFalse(
            self.mod._parece_opinion_personal("Python es un lenguaje.")
        )

    def test_detecta_spam(self):
        self.assertTrue(
            self.mod._parece_spam_o_anuncio(
                "Atención por WhatsApp 24/7"
            )
        )
        self.assertFalse(
            self.mod._parece_spam_o_anuncio(
                "La ciudad tiene 500000 habitantes."
            )
        )

    def test_detecta_boilerplate(self):
        self.assertTrue(
            self.mod._es_boilerplate_navegacion(
                "jump to content | main menu | community portal"
            )
        )
        self.assertFalse(
            self.mod._es_boilerplate_navegacion(
                "La información principal está aquí."
            )
        )

    def test_cache_guardar_y_obtener(self):
        self.mod._cache_guardar("prueba", "valor", 60)
        self.assertEqual(
            self.mod._cache_obtener("prueba"),
            "valor",
        )

    def test_cache_expirada(self):
        self.mod._cache_guardar("prueba", "valor", -1)
        self.assertIsNone(self.mod._cache_obtener("prueba"))

    def test_cache_no_crece_sin_limite(self):
        for i in range(self.mod.MAX_ENTRADAS_CACHE + 5):
            self.mod._cache_guardar(f"k{i}", i, 60)
        self.assertLessEqual(
            len(self.mod._cache_contexto),
            self.mod.MAX_ENTRADAS_CACHE,
        )

    def test_conversion_km_a_m(self):
        self.assertEqual(
            self.mod._convertir_unidad(10, "kilometros", "metros"),
            "10 kilometros equivale(n) a 10,000 metros.",
        )

    def test_conversion_masa_a_longitud_no_se_hace(self):
        self.assertEqual(
            self.mod._convertir_unidad(10, "kilogramos", "metros"),
            "",
        )

    def test_intentar_conversion_de_unidad_no_usa_red(self):
        with patch.object(
            self.mod.requests,
            "get",
            side_effect=AssertionError("No debe usar red"),
        ):
            resultado = self.mod.intentar_conversion("10 kilometros a metros")
        self.assertIn("10,000", resultado)
        self.assertIn("metros", resultado)

    def test_intentar_conversion_sin_patron(self):
        self.assertEqual(
            self.mod.intentar_conversion("hola mundo"),
            "",
        )

    def test_parsear_ingredientes(self):
        texto = (
            "Ingredientes\n"
            "2 tazas de harina\n"
            "1 cucharadita de sal\n"
            "\n"
            "1. Mezcla todo."
        )
        resultado = self.mod._parsear_ingredientes(texto)
        self.assertTrue(resultado)
        self.assertTrue(
            any("harina" in x.lower() for x in resultado)
        )

    def test_parsear_pasos(self):
        texto = (
            "1. Mezcla la harina.\n"
            "2. Agrega agua.\n"
            "3. Hornea durante 20 minutos."
        )
        resultado = self.mod._parsear_pasos(texto)
        self.assertEqual(len(resultado), 3)

    def test_receta_estructurada_reconoce_ingredientes_y_pasos(self):
        texto = (
            "Ingredientes\n"
            "2 tazas de harina\n"
            "1 taza de huevo líquido\n"
            "1 cucharadita de sal\n"
            "Pasos\n"
            "1. Mezcla todo.\n"
            "2. Agrega el agua.\n"
            "3. Hornea durante 20 minutos."
        )
        resultado = self.mod._parsear_receta_estructurada(texto)
        self.assertIsInstance(resultado, dict)
        self.assertTrue(resultado.get("ingredientes"))
        self.assertTrue(resultado.get("pasos"))


class InvestigacionBusquedaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.web_search", cls)

    def test_codificar_url_escapa_no_ascii(self):
        url = ("https://es.wikipedia.org/wiki/"
               "instituto_tecnológico_de_la_laguna")
        cod = self.mod._codificar_url(url)
        self.assertNotIn("ó", cod)
        self.assertIn("%C3%B3", cod)

    def test_url_bloqueada_para_descarga(self):
        self.assertTrue(self.mod._url_bloqueada_para_descarga(
            "https://mx.linkedin.com/in/maiky"))
        self.assertTrue(self.mod._url_bloqueada_para_descarga(
            "https://play.google.com/store/apps/details?id=x"))
        self.assertFalse(self.mod._url_bloqueada_para_descarga(
            "https://example.com/articulo"))

    def test_variantes_cortas_incluyen_frase_exacta(self):
        variantes = self.mod._construir_variantes_investigacion("miguel garza")
        queries = [q for q, _ in variantes]
        self.assertTrue(any(q.startswith('"') for q in queries))

    def test_variantes_temporales_incluyen_por_anio_y_lista(self):
        variantes = self.mod._construir_variantes_investigacion(
            "juegos ganadores del goty en los ultimos 5 años")
        queries = [q for q, _ in variantes]
        self.assertTrue(any("lista" in q for q in queries))
        self.assertEqual(
            sum(1 for q in queries if q.startswith("juegos ganadores goty 20")), 5)

    def test_score_candidato_prioriza_wikipedia_y_listas(self):
        claves = {"juegos", "goty", "ganadores"}
        wiki = self.mod._score_candidato_inv(
            "Anexo:The Game Award", "https://es.wikipedia.org/wiki/x",
            "lista de todos los juegos ganadores del goty", claves)
        noticia = self.mod._score_candidato_inv(
            "GOTY 2025", "https://noticia.com/x",
            "ganadores del goty 2025 juegos", claves)
        self.assertGreater(wiki, noticia)

    def test_relevancia_simple(self):
        self.assertEqual(
            self.mod._relevancia_simple("juegos goty ganadores",
                                        "los juegos ganadores del goty"),
            1.0)
        self.assertEqual(
            self.mod._relevancia_simple("juegos goty ganadores",
                                        "recetas de cocina"), 0.0)

    def test_fuente_de_otra_sede_se_descarta(self):
        self.assertFalse(self.mod._fuente_es_pertinente(
            "tecnológico de la laguna",
            "Instituto Tecnológico de Veracruz",
            "https://example.com/veracruz",
            "El Tecnológico de Veracruz imparte ingeniería en sistemas."))
        self.assertTrue(self.mod._fuente_es_pertinente(
            "tecnológico de la laguna",
            "Instituto Tecnológico de La Laguna",
            "https://example.com/laguna",
            "El Tecnológico de La Laguna se ubica en Torreón, Coahuila."))
        with patch.object(self.mod, "_LLM_FN",
                          return_value='{"relevante": false}'):
            self.assertFalse(self.mod._fuente_es_pertinente(
                "tecnológico de la laguna",
                "Instituto Tecnológico de La Laguna",
                "https://example.com/laguna-otra-cosa",
                "Texto que menciona la laguna y el tecnológico de forma ambigua."))

    def _candidato_once(self, lista, contador):
        def _fn(*a, **k):
            contador["n"] += 1
            if contador["n"] == 1:
                return list(lista)
            return []
        return _fn

    def test_investigacion_no_descarga_dominios_bloqueados(self):
        descargas = []

        def fake_extraer(url, timeout=None):
            descargas.append(url)
            return ("Titulo", "Texto de ejemplo " * 25)

        candidatos = [
            (9.0, "https://mx.linkedin.com/in/maiky",
             "Perfil de LinkedIn de Miguel Garza con bastante texto "
             "descriptivo de la persona y su trabajo en la industria.", "prev"),
            (8.0, "https://example.com/articulo",
             "Articulo de ejemplo sobre Miguel Garza con contenido "
             "suficiente para pasar el filtro de longitud minima.", "prev"),
        ]
        contador = {"n": 0}
        with patch.object(self.mod, "verificar_conexion", return_value=True), \
             patch.object(self.mod, "buscar_en_cadena", return_value=[]), \
             patch.object(self.mod, "_buscar_wikipedia_investigacion",
                          return_value=[]), \
             patch.object(self.mod, "_recolectar_candidatos_ddg",
                          side_effect=self._candidato_once(candidatos, contador)), \
             patch.object(self.mod, "_extraer_texto_pagina_con_titulo",
                          side_effect=fake_extraer):
            resultado = self.mod.obtener_investigacion_profunda("miguel garza")

        self.assertFalse(any("linkedin" in d for d in descargas))
        self.assertTrue(any("example.com" in d for d in descargas))
        self.assertTrue(resultado.get("ok"))
        urls = [f["url"] for f in resultado["fuentes"]]
        self.assertIn("https://example.com/articulo", urls)

    def test_investigacion_fallback_snippet_si_falla_descarga(self):
        body = ("Miguel Garza es docente del Tec Laguna e imparte la materia "
                "de Meta; participa en proyectos de tecnologia educativa. ") * 3
        candidatos = [
            (7.0, "https://example.com/roto", body, "prev"),
        ]
        contador = {"n": 0}

        def fake_extraer(url, timeout=None):
            return ("", "")

        with patch.object(self.mod, "verificar_conexion", return_value=True), \
             patch.object(self.mod, "buscar_en_cadena", return_value=[]), \
             patch.object(self.mod, "_buscar_wikipedia_investigacion",
                          return_value=[]), \
             patch.object(self.mod, "_recolectar_candidatos_ddg",
                          side_effect=self._candidato_once(candidatos, contador)), \
             patch.object(self.mod, "_extraer_texto_pagina_con_titulo",
                          side_effect=fake_extraer):
            resultado = self.mod.obtener_investigacion_profunda("miguel garza")

        self.assertTrue(resultado.get("ok"))
        tipos = [f.get("tipo") for f in resultado["fuentes"]]
        self.assertIn("snippet", tipos)

    def test_investigacion_completa_preserves_late_evidence_and_excludes_snippets(self):
        pagina = "SQLite WAL y las transacciones concurrentes. " * 40 + "EVIDENCIA AL FINAL"
        candidatos = [(8, "https://example.com/caida", pagina, ""),
                      (7, "https://example.com/manual", "SQLite WAL", "")]
        with patch.object(self.mod, "_candidatos_variante", return_value=candidatos) as buscar, \
             patch.object(self.mod, "_extraer_texto_pagina_con_titulo",
                          side_effect=lambda url: ("Manual", pagina) if url.endswith("manual") else ("", "")):
            resultado = self.mod.obtener_investigacion_profunda(
                "SQLite WAL", lectura_completa=True, consultas=["SQLite WAL checkpoint manual"])
        self.assertTrue(resultado["ok"])
        self.assertEqual(len(resultado["fuentes"]), 1)
        self.assertTrue(resultado["fuentes"][0]["contenido"].endswith("EVIDENCIA AL FINAL"))
        self.assertTrue(any(call.args[0] == "SQLite WAL checkpoint manual" for call in buscar.call_args_list))

    def test_candidatos_noticia_excluyen_wikipedia_y_ingles_en_local(self):
        resultados = [
            {"titulo": "The Legend of Zelda", "url": "https://es.wikipedia.org/wiki/Zelda",
             "snippet": "The Legend of Zelda es una serie de videojuegos."},
            {"titulo": "Noticias de Zelda Ocarina of Time", "url": "https://vandal.elespanol.com/noticias/zelda",
             "snippet": "Todas las noticias sobre el juego y su remake para Nintendo Switch 2."},
            {"titulo": "Latest Zelda news", "url": "https://example.com/news",
             "snippet": "The latest news about the game and the new remake for Nintendo."},
        ]
        with patch.object(self.mod, "buscar_en_cadena", return_value=resultados):
            candidatos = self.mod._candidatos_noticia(
                "The Legend of Zelda noticias", permitir_no_espanol=False,
                claves_core={"zelda", "legend"})
        urls = [c[1] for c in candidatos]
        self.assertEqual(urls, ["https://vandal.elespanol.com/noticias/zelda"])

    def test_factual_usa_cadena(self):
        candidatos = [{
            "titulo": "Kerygma Flores",
            "url": "https://es.wikipedia.org/wiki/Kerygma_Flores",
            "snippet": "Kerygma Flores es una actriz de doblaje mexicana.",
        }]
        with patch.object(self.mod, "verificar_conexion", return_value=True), \
             patch.object(self.mod, "buscar_en_cadena", return_value=candidatos), \
             patch.object(self.mod, "_buscar_en_info_aprendida", return_value=""), \
             patch.object(self.mod, "_guardar_dato_aprendido"):
            contexto = self.mod.obtener_contexto_factual("quién es Kerygma Flores")
        self.assertIn("actriz de doblaje", contexto)

    def test_reescribir_quita_prefijos(self):
        r = self.mod._reescribir_consulta("oye dime qué es la fotosíntesis?")
        self.assertEqual(r.lower().strip(), "la fotosíntesis")

    def test_bm25_ordena_por_relevancia(self):
        docs = [
            "las plantas realizan la fotosíntesis para producir energía",
            "historia de roma y sus emperadores",
        ]
        scores = self.mod.puntuar_bm25("fotosíntesis plantas", docs)
        self.assertGreater(scores[0], scores[1])

    def test_rerankear_prefiere_relevante(self):
        cands = [
            {"titulo": "romanos", "url": "https://a.com",
             "snippet": "historia de roma"},
            {"titulo": "fotosíntesis", "url": "https://b.com",
             "snippet": "la fotosíntesis en las plantas verdes"},
        ]
        top = self.mod.rerankear("fotosíntesis plantas", cands, tope=2)
        self.assertEqual(top[0]["url"], "https://b.com")

    def test_extractor_fallback_sin_trafilatura(self):
        import sys
        import types

        def _boom(*a, **k):
            raise RuntimeError("sin trafilatura")

        fake = types.SimpleNamespace(extract=_boom, extract_metadata=_boom)
        with patch.dict(sys.modules, {"trafilatura": fake}):
            _titulo, texto = self.mod._extraer_html_inteligente(
                "<html><body><p>hola mundo crujiente</p></body></html>", "")
        self.assertIn("hola mundo crujiente", texto)

    def test_investigacion_emite_progreso(self):
        fases = []
        with patch.object(self.mod, "verificar_conexion", return_value=True), \
             patch.object(self.mod, "buscar_en_cadena", return_value=[]), \
             patch.object(self.mod, "_buscar_wikipedia_investigacion",
                          return_value=[]), \
             patch.object(self.mod, "_recolectar_candidatos_ddg",
                          return_value=[]):
            self.mod.obtener_investigacion_profunda(
                "miguel garza", callback_progreso=fases.append)
        self.assertTrue(fases)
        self.assertTrue(any("Wikipedia" in f for f in fases))
