import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from services import documento_web as web
from services.chat_rapido import ruta
from services.run_context import RunContext, usar
from services.tools import catalogo
from services.tools.autocorrector import coaccionar
from services.tools.registro import Tool


class Documentos(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.original = "<html><head><title>Mapa</title></head><body><h1>Mapa</h1><p>Ríos</p></body></html>"
        self.f = self.root / "mapa.html"
        self.f.write_text(self.original, encoding="utf8")

    def test_metadatos_nunca_son_rango(self):
        handler = Mock()
        herramienta = Tool("editar", "", handler, {"lineas": {"tipo": "range"}})
        for valor in (
            "bytes: 1409 · lineas: 48 · sha256: 816278c37c5d",
            "bytes: 2 · lineas: 4",
            ".*<head>.*",
            "0-5",
            "9-3",
            [8, 1],
            [True, 3],
        ):
            dato = coaccionar(valor, "range")
            self.assertFalse(herramienta.ejecutar({"lineas": dato}).ok)
        handler.assert_not_called()
        self.assertEqual(coaccionar("8 a 13", "range"), (8, 13))

    def test_tabla_de_rutas(self):
        for msg in (
            "No está mal, solo dale un estilo retro a mapa.html",
            "Cambia el tema visual de esa página",
            "borra ese archivo",
            "mejora mapa.html en esta carpeta",
        ):
            self.assertEqual(ruta(msg, "constructor", True), "constructor")
        self.assertTrue(
            web.peticion_web("crea una pagina html que explica los eclipses")
        )
        self.assertEqual(ruta("abre el navegador", "constructor", True), "chat")

    @patch("services.tools.cache_proyecto.registrar_archivo_sesion")
    def test_cambiar_tema_es_idempotente_y_no_borra_sin_permiso(self, _):
        copia = self.root / "viejo.html"
        copia.write_text(self.original, encoding="utf8")
        msg = "Dale estilo de vidrio a mapa.html y el otro archivo viejo.html pero bórralo ese"
        for color in ("verde", "rosa", "rosa"):
            respuesta = web.resolver(
                msg + " " + color, self.root, lambda n, _: n != "eliminar", None
            )
            self.assertIn("Conservé viejo.html", respuesta)
        final = self.f.read_text(encoding="utf8")
        self.assertEqual(final.count('id="zeraime-visual"'), 1)
        self.assertEqual(
            web.Contenido(self.original).textos, web.Contenido(final).textos
        )
        self.assertEqual(copia.read_text(encoding="utf8"), self.original)
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_no_guarda_json_ni_reemplaza_con_esqueleto(self):
        cfg = {"_objetivo_actual": "Dale un diseño elegante al archivo"}
        with (
            patch("utils.workspace.ruta_base", return_value=str(self.root)),
            usar(RunContext.crear("prueba", str(self.root), cfg)),
        ):
            for nuevo in (
                '{"herramienta":"editar","argumentos":{}}',
                "<html><body><!-- Contenido de ejemplo aquí --></body></html>",
                "<html><body><p>Texto diferente</p></body></html>",
            ):
                self.assertIn(
                    "ERROR",
                    catalogo._h_editar(
                        {"nombre": "mapa.html", "lineas": (1, 1), "nuevo": nuevo}
                    ),
                )
                self.assertEqual(self.f.read_text(encoding="utf8"), self.original)

    def test_no_crea_copias_en_pedidos_naturales(self):
        from services.entrega_directa import intentar

        ctx = RunContext.crear("test", str(self.root), {})
        modelo = Mock(return_value="```html\n" + self.original + "\n```")
        with usar(ctx), patch("services.tools.cache_proyecto.registrar_archivo_sesion"):
            salida = intentar(
                "Hazme una página HTML bonita sobre navegación",
                {},
                lambda *a: True,
                modelo,
                None,
            )
            self.assertIn("Guardé index.html", salida)
            self.assertIn(
                "zeraime-visual", (self.root / "index.html").read_text(encoding="utf8")
            )
            self.assertEqual(
                {p.name for p in self.root.iterdir()}, {"mapa.html", "index.html"}
            )
            modelo.assert_called_once()

    def test_el_bucle_no_rescata_metadatos_ni_copias(self):
        from services.tools import bucle

        ctx = RunContext.crear("rangos", str(self.root), {})
        llamada = "[TOOL: editar | archivo: mapa.html | lineas: bytes: 12 · lineas: 4 · sha256: aaa | nuevo: <p>Descartado</p>]"
        with (
            usar(ctx),
            patch("utils.workspace.ruta_base", return_value=str(self.root)),
            patch.object(bucle, "_puerta_de_calidad", return_value=[]),
        ):
            resultado = bucle.ejecutar_tarea(
                [],
                lambda mensajes: llamada,
                max_pasos=10,
                objetivo="Edita mapa.html",
                es_codigo=True,
            )
            self.assertLessEqual(resultado["pasos"], 4)
            self.assertEqual(self.f.read_text(encoding="utf8"), self.original)
            self.assertEqual([self.f], list(self.root.glob("*.html")))

    def test_el_bucle_deduplica_escrituras(self):
        from services.tools import bucle

        ctx = RunContext.crear("duplicados", str(self.root), {})
        nombres = iter(["tema.html", "libre.html", "otro.html"])
        contenido = self.original.replace("Ríos", "Información de la guía. " * 8)

        def generar(mensajes):
            return f"[TOOL: crear | archivo: {next(nombres, 'libre.html')} | contenido: {contenido}]"

        with (
            usar(ctx),
            patch("utils.workspace.ruta_base", return_value=str(self.root)),
            patch.object(bucle, "_puerta_de_calidad", return_value=[]),
        ):
            resultado = bucle.ejecutar_tarea(
                [],
                generar,
                max_pasos=10,
                objetivo="Crea una página web",
                es_codigo=True,
            )
            self.assertLessEqual(resultado["pasos"], 4)
            self.assertEqual(
                {"tema.html", "mapa.html"}, {p.name for p in self.root.glob("*.html")}
            )
