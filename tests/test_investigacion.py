"""Pruebas de A3b: investigación (lógica pura, sin red).

Verifican la regla de URLs: solo google.com/bing.com reales y enlaces del DOM,
sin sustitución por proxies.
"""

import unittest
from unittest.mock import Mock, patch

from services import investigacion as inv


class TestURLMotor(unittest.TestCase):
    def test_google_real(self):
        url = inv._url_motor("google", "ocarina of time")
        self.assertTrue(url.startswith("https://www.google.com/search?q="))
        self.assertIn("hl=es", url)
        self.assertNotIn("routify", url)

    def test_bing_real(self):
        url = inv._url_motor("bing", "ocarina of time")
        self.assertTrue(url.startswith("https://www.bing.com/search?q="))
        self.assertNotIn("routify", url)


class TestDominioMotor(unittest.TestCase):
    def test_google_regionales(self):
        for d in ("www.google.com", "www.google.com.mx", "google.es",
                  "www.google.co.uk", "accounts.google.com"):
            self.assertTrue(inv._es_dominio_motor(d), d)

    def test_bing_y_microsoft(self):
        for d in ("www.bing.com", "cn.bing.com", "www.msn.com",
                  "login.live.com", "googleusercontent.com"):
            self.assertTrue(inv._es_dominio_motor(d), d)

    def test_externos_reales_no_se_filtra(self):
        for d in ("es.wikipedia.org", "example.com", "notgoogle.com",
                  "zelda.fandom.com", "archive.org"):
            self.assertFalse(inv._es_dominio_motor(d), d)


class TestReformular(unittest.TestCase):
    def test_quita_verbo(self):
        self.assertEqual(inv.reformular("investiga la ocarina of time"),
                         "la ocarina of time")

    def test_conserva_objetivo(self):
        self.assertEqual(inv.reformular("historia del clima"), "historia del clima")


class TestEnlaces(unittest.TestCase):
    def _page(self, anchors):
        page = Mock()
        page.eval_on_selector_all.return_value = anchors
        return page

    def test_conserva_enlaces_reales(self):
        anchors = [
            {"href": "https://es.wikipedia.org/wiki/Ocarina", "texto": "Ocarina"},
            {"href": "https://example.com/gui", "texto": "Guía ocarina"},
        ]
        enlaces = inv._enlaces_resultados(self._page(anchors), "google", "ocarina")
        urls = {e["url"] for e in enlaces}
        self.assertIn("https://es.wikipedia.org/wiki/Ocarina", urls)
        self.assertIn("https://example.com/gui", urls)

    def test_filtra_internos_y_bloqueados(self):
        anchors = [
            {"href": "https://www.google.com/search?q=x", "texto": "interno"},
            {"href": "https://www.bing.com/search?q=x", "texto": "interno"},
            {"href": "https://facebook.com/page", "texto": "social"},
            {"href": "https://youtube.com/watch", "texto": "video"},
            {"href": "https://es.wikipedia.org/wiki/Ocarina", "texto": "Ocarina"},
        ]
        enlaces = inv._enlaces_resultados(self._page(anchors), "google", "ocarina")
        urls = {e["url"] for e in enlaces}
        self.assertEqual(urls, {"https://es.wikipedia.org/wiki/Ocarina"})

    def test_no_inventa_proxy(self):
        anchors = [{"href": "https://es.wikipedia.org/wiki/X", "texto": "X"}]
        enlaces = inv._enlaces_resultados(self._page(anchors), "google", "x")
        for e in enlaces:
            self.assertNotIn("routify", e["url"])
            self.assertTrue(e["url"].startswith("https://es.wikipedia.org"))


class Formatear(unittest.TestCase):
    def test_citas(self):
        fuentes = [{"url": "https://es.wikipedia.org/wiki/X",
                    "titulo": "X", "texto": "contenido real"}]
        salida = inv._formatear("x", fuentes, "google", False)
        self.assertIn("https://es.wikipedia.org/wiki/X", salida)
        self.assertIn("contenido real", salida)


class TestInvestigacionProfunda(unittest.TestCase):
    def test_investigar_canoniza_y_usa_fuentes_profundas(self):
        fuentes = [
            {"titulo": "The Legend of Zelda: Ocarina of Time - Wikipedia, la enciclopedia libre",
             "url": "https://es.wikipedia.org/wiki/Ocarina", "fragmento": "Juego de 1998.",
             "score": 1.0},
            {"titulo": "The Legend of Zelda: Ocarina of Time – Master Quest",
             "url": "https://es.wikipedia.org/wiki/Master_Quest", "fragmento": "Variante.",
             "score": 0.8},
            {"titulo": "The Legend of Zelda (desambiguación)",
             "url": "https://es.wikipedia.org/wiki/Desambiguacion", "fragmento": "Lista.",
             "score": 0.5},
        ]
        with patch("services.entidades.canonicalizar_tema",
                   return_value="The Legend of Zelda: Ocarina of Time"), \
                patch("model.config_manager.cargar_configuracion",
                      return_value={"modo_api_chat": False}), \
                patch("services.web_search.obtener_investigacion_profunda",
                      return_value={"ok": True, "fuentes": fuentes}) as profunda, \
                patch.object(inv, "buscar_resumen_google", return_value=""):
            texto = inv.investigar("leyend of zelda ocarina of time",
                                   profundidad="rapida")
        self.assertIn("[1] The Legend of Zelda: Ocarina of Time", texto)
        self.assertIn("Juego de 1998", texto)
        self.assertNotIn("Master Quest", texto)
        self.assertNotIn("desambiguaci��n", texto)
        self.assertEqual(profunda.call_args.args[0],
                         "The Legend of Zelda: Ocarina of Time")
        extra = profunda.call_args.kwargs["consultas_extra"]
        self.assertFalse(any("noticias" in q for q, _, _ in extra))
        self.assertFalse(any("2 semanas" in q for q, _, _ in extra))
        self.assertFalse(any("remake" in q for q, _, _ in extra))
        self.assertFalse(any("novedades" in q for q, _, _ in extra))
        self.assertFalse(any("news" in q for q, _, _ in extra))
        self.assertFalse(any(cat == "tema_en" for _, _, cat in extra))
        self.assertFalse(profunda.call_args.kwargs["permitir_ingles"])

    def test_api_agrega_fuentes_de_tema_y_noticias_en_ingles(self):
        with patch("services.entidades.canonicalizar_tema",
                   return_value="The Legend of Zelda"), \
                patch("model.config_manager.cargar_configuracion",
                      return_value={"modo_api_chat": True}), \
                patch("services.web_search.obtener_investigacion_profunda",
                      return_value={"ok": True, "fuentes": []}) as profunda, \
                patch.object(inv, "buscar_resumen_google", return_value=""):
            inv.investigar("Zelda", profundidad="rapida")
        extra = profunda.call_args.kwargs["consultas_extra"]
        self.assertTrue(profunda.call_args.kwargs["permitir_ingles"])
        self.assertFalse(any("news" in q for q, _, _ in extra))
        self.assertFalse(any(cat == "tema_en" for _, _, cat in extra))

    def test_consultas_recientes_incluyen_ingles_solo_en_api(self):
        local = inv._consultas_recientes("Zelda", False)
        api = inv._consultas_recientes("Zelda", True)
        self.assertFalse(any("news" in q for q, _, _ in local))
        self.assertTrue(any("news" in q for q, _, _ in api))

    def test_consultas_recientes_no_hardcodean_remakes(self):
        extra = inv._consultas_recientes("Zelda", False)
        self.assertFalse(any("remake" in q for q, _, _ in extra))
        self.assertFalse(any("novedades" in q for q, _, _ in extra))
        self.assertTrue(any("2 semanas" in q for q, _, _ in extra))

    def test_consultas_solicitadas_por_el_usuario(self):
        extra = inv._consultas_solicitadas(
            "Instituto Tecnológico de La Laguna",
            "busca qué carreras ofrecen e incluye historia e instalaciones")
        consultas = [q for q, _, _ in extra]
        self.assertTrue(any("carreras" in q for q in consultas))
        self.assertTrue(any("historia" in q for q in consultas))
        self.assertTrue(any("instalaciones" in q for q in consultas))

    def test_completa_con_resumen_google_si_falta_un_tema(self):
        resultado = {
            "ok": True,
            "fuentes": [{
                "titulo": "Instituto Tecnológico de La Laguna",
                "url": "https://example.com/itl",
                "fragmento": "El ITL es una institución pública de Torreón.",
                "categoria": "tema",
                "score": 1.0,
            }],
        }
        with patch.object(inv, "buscar_resumen_google",
                          return_value="Carreras: Ingeniería Industrial, "
                                       "Ingeniería en Sistemas."):
            inv._completar_con_google_ai(
                resultado, "Instituto Tecnológico de La Laguna",
                "busca qué carreras ofrecen", lambda _: None)
        self.assertTrue(any("Google IA" in f.get("titulo", "")
                            for f in resultado["fuentes"]))
        self.assertTrue(any("Ingeniería Industrial" in f.get("fragmento", "")
                            for f in resultado["fuentes"]))

    def test_no_consulta_google_si_el_tema_ya_esta_cubierto(self):
        resultado = {
            "ok": True,
            "fuentes": [{
                "titulo": "Oferta educativa",
                "url": "https://example.com/oferta",
                "fragmento": "Carreras: Licenciatura en Administración, "
                             "Ingeniería Industrial, Ingeniería en Sistemas, "
                             "Ingeniería Mecánica e Ingeniería Electrónica.",
                "categoria": "tema",
                "score": 1.0,
            }],
        }
        with patch.object(inv, "buscar_resumen_google") as buscar:
            inv._completar_con_google_ai(
                resultado, "Instituto Tecnológico de La Laguna",
                "busca qué carreras ofrecen", lambda _: None)
        buscar.assert_not_called()

    def test_investigar_agrega_carreras_del_resumen_google(self):
        fuentes = [{
            "titulo": "Instituto Tecnológico de La Laguna",
            "url": "https://example.com/itl",
            "fragmento": "Institución pública de Torreón.",
            "categoria": "tema", "score": 1.0,
        }]
        with patch("services.entidades.canonicalizar_tema",
                   return_value="Instituto Tecnológico de La Laguna"), \
                patch("model.config_manager.cargar_configuracion",
                      return_value={"modo_api_chat": False}), \
                patch("services.web_search.obtener_investigacion_profunda",
                      return_value={"ok": True, "fuentes": fuentes}), \
                patch.object(inv, "buscar_resumen_google",
                             return_value="Carreras: Ingeniería Industrial."):
            texto = inv.investigar(
                "Instituto Tecnológico de La Laguna",
                profundidad="rapida",
                instruccion="busca qué carreras ofrecen")
        self.assertIn("Resumen de Google IA", texto)
        self.assertIn("Ingeniería Industrial", texto)

    def test_formatear_profundo_separa_tema_y_noticias(self):
        fuentes = [
            {"titulo": "The Legend of Zelda: Ocarina of Time",
             "url": "https://es.wikipedia.org/wiki/Ocarina",
             "fragmento": "Juego de 1998.", "categoria": "tema", "score": 1.0},
            {"titulo": "Nuevo remake de Ocarina of Time",
             "url": "https://example.com/noticia",
             "fragmento": "Anuncio reciente del remake.", "categoria": "noticia",
             "score": 0.4},
            {"titulo": "The Legend of Zelda: Ocarina of Time - Wikipedia, la enciclopedia libre",
             "url": "https://es.wikipedia.org/wiki/Ocarina_dup",
             "fragmento": "Duplicado.", "categoria": "tema", "score": 0.9},
        ]
        texto = inv._formatear_profundo(
            {"fuentes": fuentes}, "The Legend of Zelda: Ocarina of Time")
        self.assertIn("CATEGORIA: tema", texto)
        self.assertIn("CATEGORIA: noticia", texto)
        self.assertEqual(texto.count("Juego de 1998"), 1)
        self.assertLess(texto.index("Juego de 1998"),
                        texto.index("Nuevo remake de Ocarina of Time"))


class TestUrlReal(unittest.TestCase):
    def test_bing_ck_a_base64(self):
        import base64
        real = "https://es.wikipedia.org/wiki/Historia"
        u = "a1" + base64.urlsafe_b64encode(real.encode()).decode().rstrip("=")
        href = "https://www.bing.com/ck/a?u=" + u + "&ntb=1"
        self.assertEqual(inv._url_real(href), real)

    def test_google_url_q(self):
        href = "https://www.google.com/url?q=https://example.com/x&sa=U"
        self.assertEqual(inv._url_real(href), "https://example.com/x")

    def test_directa_sin_cambio(self):
        self.assertEqual(inv._url_real("https://example.com/x"),
                         "https://example.com/x")

    def test_no_proxy(self):
        real = "https://zelda.fandom.com/wiki/Timeline"
        import base64
        u = "a1" + base64.urlsafe_b64encode(real.encode()).decode().rstrip("=")
        self.assertEqual(inv._url_real("https://www.bing.com/ck/a?u=" + u), real)


if __name__ == "__main__":
    unittest.main()