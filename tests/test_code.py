import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class CodeEditorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.code_editor", cls)

    def test_extraer_codigo_elige_el_bloque_mas_largo(self):
        texto = (
            "Texto\n"
            "```python\n"
            "x = 1\n"
            "```\n\n"
            "```python\n"
            "def saludo():\n"
            '    return "hola"\n'
            "```\n"
        )
        self.assertEqual(
            self.mod.extraer_codigo(texto),
            'def saludo():\n    return "hola"',
        )

    def test_extraer_codigo_sin_bloque_devuelve_texto_limpio(self):
        self.assertEqual(
            self.mod.extraer_codigo("  hola mundo  \n"),
            "hola mundo",
        )

    def test_generar_diff_detecta_igual_borrado_y_anadido(self):
        resultado = self.mod.generar_diff(
            "uno\ndos\ntres\n",
            "uno\ncambio\ntres\ncuatro\n",
        )
        tipos = {(x["tipo"], x["texto"]) for x in resultado}
        self.assertIn(("igual", "uno"), tipos)
        self.assertIn(("borrado", "dos"), tipos)
        self.assertIn(("añadido", "cambio"), tipos)
        self.assertIn(("igual", "tres"), tipos)
        self.assertIn(("añadido", "cuatro"), tipos)

    def test_aplicar_cambios_escribe_utf8(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "ejemplo.py"
            contenido = "print('áéíóúñ')"
            self.assertTrue(self.mod.aplicar_cambios(str(ruta), contenido))
            self.assertEqual(ruta.read_text(encoding="utf-8"), contenido)

    def test_aplicar_cambios_devuelve_false_si_no_puede_escribir(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "carpeta_inexistente" / "ejemplo.py"
            self.assertFalse(self.mod.aplicar_cambios(str(ruta), "x = 1"))

    def test_extraer_bloque_incompleto(self):
        texto = "Mira:\n```html\n<div>\n<h1>Hola</h1>"
        res = self.mod.extraer_bloque_incompleto(texto)
        self.assertIsNotNone(res)
        antes, lenguaje, codigo, despues = res
        self.assertEqual(antes, "Mira:")
        self.assertEqual(lenguaje, "html")
        self.assertIn("<h1>Hola</h1>", codigo)
        self.assertEqual(despues, "")

    def test_extraer_bloque_incompleto_sin_cerca(self):
        self.assertIsNone(self.mod.extraer_bloque_incompleto("solo texto"))

    def test_extraer_bloque_incompleto_vacio(self):
        self.assertIsNone(self.mod.extraer_bloque_incompleto("```html\n"))


class CodeVerifierTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.code_verifier", cls)

    def test_extraer_codigo_devuelve_lenguaje_y_codigo(self):
        lenguaje, codigo = self.mod.extraer_codigo(
            "```python\nprint('hola')\n```"
        )
        self.assertEqual(lenguaje, "python")
        self.assertEqual(codigo, "print('hola')\n")

    def test_extraer_codigo_sin_bloque_devuelve_none(self):
        self.assertEqual(self.mod.extraer_codigo("texto normal"), (None, None))

    def test_quitar_strings_y_comentarios_no_cuenta_llaves_de_texto(self):
        codigo = (
            'public class Demo {\n'
            '    String texto = "{ esto no cuenta }";\n'
            '    // { tampoco cuenta }\n'
            '    /* } tampoco cuenta */\n'
            '}\n'
        )
        limpio = self.mod._quitar_strings_y_comentarios(codigo)
        self.assertNotIn("esto no cuenta", limpio)
        self.assertNotIn("tampoco cuenta", limpio)

    def test_sugerir_ubicacion_detecta_llave_de_cierre_faltante(self):
        codigo = (
            "public class Demo {\n"
            "    public void uno() {\n"
            "        int x = 1;\n"
            "    public void dos() {\n"
            "        int y = 2;\n"
            "    }\n"
            "}\n"
        )
        resultado = self.mod.sugerir_ubicacion_llave_faltante(codigo)
        self.assertIsInstance(resultado, str)
        self.assertIn("llave", resultado.lower())

    def test_verificar_codigo_sin_bloque_no_llama_a_piston(self):
        with patch.object(
            self.mod.requests,
            "post",
            side_effect=AssertionError("No debía llamar a Piston"),
        ):
            self.assertEqual(
                self.mod.verificar_codigo("texto normal"),
                "",
            )

    def test_verificar_codigo_rechaza_lenguaje_no_soportado(self):
        with patch.object(
            self.mod.requests,
            "post",
            side_effect=AssertionError("No debía llamar a Piston"),
        ):
            resultado = self.mod.verificar_codigo(
                "```javascript\nconsole.log('hola');\n```"
            )
        self.assertIn("javascript", resultado.lower())
        self.assertIn("no está instalado", resultado.lower())

    def test_verificar_codigo_envia_python_a_piston(self):
        class Response:
            status_code = 200

            def json(self):
                return {
                    "compile": {"stdout": "", "stderr": "", "code": 0},
                    "run": {"stdout": "hola", "stderr": "", "code": 0},
                }

        llamada = {}

        def fake_post(url, json, timeout):
            llamada["url"] = url
            llamada["json"] = json
            llamada["timeout"] = timeout
            return Response()

        with patch.object(self.mod.requests, "post", side_effect=fake_post):
            resultado = self.mod.verificar_codigo(
                "```python\nprint('hola')\n```"
            )

        self.assertIn("hola", resultado)
        self.assertEqual(llamada["json"]["language"], "python")
        self.assertEqual(
            llamada["json"]["version"],
            self.mod.LENGUAJES_SOPORTADOS["python"],
        )
        self.assertEqual(
            llamada["json"]["files"][0]["name"],
            "main.py",
        )
