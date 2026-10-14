import json
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar, PROJECT_ROOT


class _FakeProvider:
    def __init__(self, nombre, prioridad, resultados=None, disponible=True,
                 error=False):
        self.nombre = nombre
        self.prioridad = prioridad
        self._res = resultados or []
        self._disp = disponible
        self._error = error

    def disponible(self):
        return self._disp

    def buscar(self, termino, max_res):
        if self._error:
            raise RuntimeError("boom")
        return [dict(r) for r in self._res]


class WebProvidersTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.web_providers", cls)

    def _sin_red(self):
        return [
            patch("services.search_launcher.searxng_responde", return_value=True),
            patch("services.search_launcher.asegurar_searxng_fondo"),
        ]

    def test_normalizar_url(self):
        a = self.mod.normalizar_url("https://www.Ejemplo.com/a/?utm_source=x#f")
        b = self.mod.normalizar_url("http://ejemplo.com/a")
        self.assertEqual(a, b)

    def test_parseo_searxng_json(self):
        class Resp:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"results": [
                    {"title": "T", "url": "https://a.com", "content": "s"},
                    {"title": "U", "url": "https://b.com", "content": "t"},
                ]}

        prov = self.mod.SearXNGProvider("http://localhost:8888")
        with patch.object(self.mod.requests, "get", return_value=Resp()):
            out = prov.buscar("q", 5)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["titulo"], "T")

    def test_searxng_reintenta_sin_idioma(self):
        llamadas = []

        class Resp:
            status_code = 200

            def __init__(self, payload):
                self._p = payload

            def raise_for_status(self):
                pass

            def json(self):
                return self._p

        def fake_get(url, params=None, **k):
            llamadas.append(params or {})
            if (params or {}).get("language") == "es":
                return Resp({"results": [],
                             "unresponsive_engines": [["brave", "suspended"]]})
            return Resp({"results": [
                {"title": "T", "url": "https://a.com", "content": "s"}]})

        prov = self.mod.SearXNGProvider("http://localhost:8888")
        with patch.object(self.mod.requests, "get", side_effect=fake_get):
            out = prov.buscar("q", 5)
        self.assertEqual(len(out), 1)
        self.assertEqual(len(llamadas), 2)
        self.assertIsNone(llamadas[-1].get("language"))

    def test_searxng_motores_caidos_no_falla(self):
        class Resp:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"results": [
                    {"title": "T", "url": "https://a.com", "content": "s"}],
                    "unresponsive_engines": [["brave", "too many requests"],
                                             ["qwant", "CAPTCHA"]]}

        prov = self.mod.SearXNGProvider("http://localhost:8888")
        with patch.object(self.mod.requests, "get", return_value=Resp()):
            out = prov.buscar("q", 5)
        self.assertEqual(len(out), 1)

    def test_resultados_relevantes_exige_dos_coincidencias(self):
        uno = [{"titulo": "Pablo de Tarso", "snippet": "biografía"}]
        dos = [{"titulo": "Pablo Cortes Rodriguez GitHub", "snippet": "Torreon"}]
        self.assertFalse(self.mod._resultados_relevantes(
            "Pablo Cortez Rodriguez github Tec Laguna", uno))
        self.assertTrue(self.mod._resultados_relevantes(
            "Pablo Cortez Rodriguez github Tec Laguna", dos))

    def test_github_variantes_abrevia_y_contexto(self):
        v = self.mod.GitHubProvider()._variantes(
            "Buscame el github de Pablo Cortez Rodriguez del Tecnologico "
            "de la laguna")
        self.assertIn("pablo cortez rodriguez", v)
        self.assertIn("pablo cortes rodriguez", v)   # normaliza z->s
        self.assertIn("pablo c programming", v)       # abreviado + contexto

    def test_cadena_fallback_searxng_caido(self):
        caido = _FakeProvider("searxng", 100, error=True)
        ddg = _FakeProvider("ddgs", 50, resultados=[
            {"titulo": "x", "url": "https://x.com", "snippet": "hola"}])
        p1, p2 = self._sin_red()
        with p1, p2, \
             patch.object(self.mod, "_construir_providers",
                          return_value=[caido, ddg]), \
             patch("services.web_search._cache_obtener", return_value=None), \
             patch("services.web_search._cache_guardar"):
            out = self.mod.buscar_en_cadena("algo")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["url"], "https://x.com")

    def test_dedupe_por_url(self):
        a = _FakeProvider("searxng", 100, resultados=[
            {"titulo": "a", "url": "https://x.com/a/", "snippet": "1"}])
        b = _FakeProvider("ddgs", 50, resultados=[
            {"titulo": "b", "url": "http://www.x.com/a", "snippet": "2"}])
        p1, p2 = self._sin_red()
        with p1, p2, \
             patch.object(self.mod, "_construir_providers",
                          return_value=[a, b]), \
             patch("services.web_search._cache_obtener", return_value=None), \
             patch("services.web_search._cache_guardar"):
            out = self.mod.buscar_en_cadena("algo")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["titulo"], "a")   # gana la de mayor prioridad

    def test_orden_por_prioridad(self):
        baja = _FakeProvider("wikipedia", 30, resultados=[
            {"titulo": "w", "url": "https://w.com", "snippet": "z"}])
        alta = _FakeProvider("searxng", 100, resultados=[
            {"titulo": "s", "url": "https://s.com", "snippet": "y"}])
        p1, p2 = self._sin_red()
        with p1, p2, \
             patch.object(self.mod, "_construir_providers",
                          return_value=[baja, alta]), \
             patch("services.web_search._cache_obtener", return_value=None), \
             patch("services.web_search._cache_guardar"):
            out = self.mod.buscar_en_cadena("algo")
        self.assertEqual(out[0]["titulo"], "s")

    def test_cache_hit(self):
        guardado = [{"titulo": "c", "url": "https://c.com", "snippet": "x"}]
        with patch("services.web_search._cache_obtener", return_value=guardado):
            out = self.mod.buscar_en_cadena("algo")
        self.assertEqual(out, guardado)

    def test_sin_resultados_devuelve_vacio(self):
        p1, p2 = self._sin_red()
        with p1, p2, \
             patch.object(self.mod, "_construir_providers", return_value=[]), \
             patch("services.web_search._cache_obtener", return_value=None):
            out = self.mod.buscar_en_cadena("algo")
        self.assertEqual(out, [])


class SearchActivosTests(TestCase):
    def test_compose_tiene_searxng(self):
        ruta = PROJECT_ROOT / "docker-compose.yml"
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn("searxng:", texto)
        self.assertIn("8888:8080", texto)
        self.assertIn("piston:", texto)

    def test_settings_tiene_json(self):
        ruta = PROJECT_ROOT / "docker" / "searxng" / "settings.yml"
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn("json", texto)
        self.assertIn("formats:", texto)
        self.assertIn("secret_key", texto)
        self.assertIn("limiter: false", texto)
