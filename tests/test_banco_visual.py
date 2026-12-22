import unittest
from services.banco_visual import insertar, tema
from services.pruebas_calculo import preparar, caso, coincide
from services.teclado_cientifico import montar


class BancoVisual(unittest.TestCase):
    def test_banco_automatico_en_archivo_nuevo_y_recuperacion(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from services.run_context import RunContext, usar
        from services.tools.catalogo import _h_crear
        from services.tools.modulos_web import solicitud

        html = ('<html><head><style>main{display:grid}</style></head><body>'
                '<main><button id="sumar">Sumar</button></main></body></html>')
        with TemporaryDirectory() as td, usar(RunContext("banco", td)):
            for literal in (False, True):
                nombre = f"pagina{literal}.html"
                _h_crear({"nombre": nombre, "contenido": html, "_literal": literal,
                          "_objetivo": "Crea una página azul"})
                final = (Path(td) / nombre).read_text("utf8")
                self.assertEqual(final.count('id="zeraime-visual"'), 1)
                self.assertIn("backdrop-filter", final)
                self.assertIn(tema("azul")[0], final)
                self.assertIn("main{display:grid}", final)
                mensajes = solicitud("control.js", final, "Crea una página azul")
                self.assertIn('id="sumar"', mensajes[-1]["content"])
                self.assertNotIn("zeraime-visual", mensajes[-1]["content"])
                self.assertIn("Banco local de lenguajes", mensajes[0]["content"])
                _h_crear({"nombre": nombre, "contenido": "<html><body>Actualizado</body></html>",
                          "_literal": literal, "_objetivo": "Corrige el programa"})
                actualizado = (Path(td) / nombre).read_text("utf8")
                self.assertEqual(actualizado.count('id="zeraime-visual"'), 1)
                self.assertIn(tema("azul")[0], actualizado)

    def test_respeta_diseno_y_no_duplica_css(self):
        from services.documento_web import aplicar
        pagina = "<html><head></head><body><button>Ir</button></body></html>"
        for pedido in ("Usa mi plantilla", "Respeta el diseño", "Sin banco", "HTML sin CSS"):
            self.assertEqual(aplicar(pagina, pedido), pagina)
        resultado = aplicar(pagina, "Crea una web")
        self.assertEqual(aplicar(resultado, "Crea una web"), resultado)

    def test_eleccion_y_prioridad(self):
        t = tema("botones verdes", "<!-- z-kit: coral capsula mate -->")
        self.assertEqual(t[2:], ("999px","mate"))
        self.assertEqual(tema("verde", "<!-- z-kit: coral -->"), tema("menta"))
        self.assertIn("--ac:", insertar("<head></head><button class='z-btn'>a</button>", "azul"))
        self.assertNotIn("eval(", montar("azul", "", []))

    def test_corregir_expectativa_sin_debilitar_casos(self):
        casos = preparar("5^2=7\n2^8=2\n3+5=8\nmalformed\n1^99999=0")
        self.assertEqual(casos["5^2"]["esperado"], 25)
        self.assertTrue(casos["5^2"]["corregido"])
        self.assertFalse(casos["3+5"]["corregido"])
        self.assertEqual(casos["2^8"]["esperado"], 256)
        self.assertNotIn("1^99999", casos)
        self.assertFalse(coincide("9/0","Error"))
        self.assertTrue(coincide("División por cero","Error"))
        self.assertEqual(caso("sqrt(9)")[1], 3)
