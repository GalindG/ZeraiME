import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch, Mock

from services import banco_texto as banco
from services.entrega_directa import intentar, reparar_rust, buscar_rustc, comprobar_rust


class BancoTexto(unittest.TestCase):
    def test_continuar_sin_perder_codigo(self):
        inicio = "fn main() {\n"
        with patch("services.entrega_directa.comprobar_rust", side_effect=[
                (inicio, "error: this file contains an unclosed delimiter"),
                (inicio+"}\n","")]) as compilar:
            modelo = Mock(return_value="```rust\n}\n```")
            final, error = reparar_rust(inicio,"rustc","archivo",modelo,False,None)
            self.assertFalse(error)
            self.assertEqual(compilar.call_args.args[0],final)
            self.assertIn("continuación", modelo.call_args.args[0])

    def test_reparacion_editor_en_entrega(self):
        with TemporaryDirectory() as td, patch("services.entrega_directa.actual",return_value=SimpleNamespace(workspace=td)), \
                patch("services.entrega_directa.cache_proyecto.registrar_archivo_sesion"):
            pedido = "Crea un bloc de notas en un solo archivo index.html Aero azul con guardar TXT, abrir, reemplazar, fuente, tamaño y /stats"
            modelo = Mock(return_value="```html\n<title>Mi editor</title><textarea></textarea>\n```")
            salida = intentar(pedido,{},lambda *a: True,modelo,None)
            self.assertIn("banco local",salida)
            html = Path(td,"index.html").read_text(encoding="utf8")
            self.assertIn("<title>Mi editor</title>",html)
            self.assertFalse(banco.defectos_editor(html))
            self.assertEqual(html,banco.editor("Aero azul", html))

    def test_no_sustituir_servidores_ajenos(self):
        tema = banco.editor("Aero azul", "<!-- z-kit: oceano suave vidrio  -->")
        self.assertEqual(tema, banco.editor("Aero azul", tema))
        solicitud = "127.0.0.1:12345 GET / index.html POST /stats words chars lines 2 MiB"
        self.assertEqual(banco.puerto_stats(solicitud),12345)
        for cambio in ("sin componentes "+solicitud,solicitud.replace("12345","99999"),
                       solicitud.replace("/stats","/users"), "Crea un servidor"):
            self.assertIsNone(banco.puerto_stats(cambio))

    @unittest.skipUnless(buscar_rustc(),"Requiere rustc")
    def test_servidor_recuperado_compila(self):
        codigo = banco.servidor(19321)
        self.assertIn('std::fs::read("index.html")',codigo)
        self.assertIn("127.0.0.1:19321",codigo)
        self.assertEqual(comprobar_rust(codigo,buscar_rustc()),(codigo,""))
