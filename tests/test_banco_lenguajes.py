import unittest

from services import banco_lenguajes as banco


class BancoLenguajes(unittest.TestCase):
    def test_detecta_por_texto_y_archivos(self):
        self.assertEqual(
            banco.detectar("Hazme una página HTML bonita con CSS"), ["html", "css"]
        )
        self.assertEqual(banco.detectar("corrige main.rs"), ["rust"])
        self.assertEqual(banco.detectar("crea un programa en Go"), ["go"])
        self.assertEqual(
            set(banco.detectar("una calculadora en Java, no JavaScript")),
            {"java", "javascript"},
        )
        self.assertIn("python", banco.detectar("revisa app.py y requirements.txt"))

    def test_detecta_por_sesion_y_extension(self):
        sesion = {"archivos": ["src/main.go", "Cargo.toml", "pom.xml"]}
        self.assertEqual(
            set(banco.detectar("mejora el proyecto", sesion=sesion)),
            {"go", "rust", "java"},
        )
        self.assertIn(
            "html", banco.detectar("revisa el archivo", archivos=["vista.html"])
        )

    def test_diseno_sin_palabras_web(self):
        self.assertEqual(
            set(banco.detectar("hazme una tarjeta bonita")), {"html", "css"}
        )
        self.assertEqual(banco.detectar("hola, ¿cómo estás?"), [])

    def test_referencia_compacta_y_extensible(self):
        guia = banco.referencia("corrige main.rs y prueba con cargo")
        self.assertIn("Banco local de lenguajes", guia)
        self.assertIn("- rust:", guia)
        banco.registrar(
            "lua",
            "Lua idiomático con manejo de errores.",
            alias=("lua5",),
            extensiones=(".lua",),
        )
        self.assertEqual(banco.detectar("revisa juego.lua"), ["lua"])
        self.assertIn("- lua:", banco.referencia("revisa juego.lua"))
        self.assertLessEqual(
            len(
                banco.referencia(
                    "html css javascript typescript python java rust go", max_chars=120
                )
            ),
            120,
        )


if __name__ == "__main__":
    unittest.main()
