import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace

from services.banco_visual import MATERIALES, PALETAS, RADIOS, css, insertar, referencia, tema
from services.entrega_directa import acciones_vacias, intentar, reparar_html


class Controles(unittest.TestCase):
    def test_paleta_pedida_tiene_prioridad(self):
        self.assertEqual(tema("no en naranja, Aero azul","<!-- z-kit: coral mate -->",["#ff8800"]),
                         tema("océano vidrio"))
        self.assertEqual(tema("azul cobalto neón")[0], PALETAS["cobalto"][0])
        self.assertEqual(tema("", "/* z-kit: jade recto mate */"),tema("jade recto mate"))

    def test_todas_las_combinaciones_y_campos(self):
        for color in PALETAS:
            for radio in RADIOS:
                for material in MATERIALES:
                    valores = tema(f"{color} {radio} {material}")
                    self.assertEqual(valores, (*PALETAS[color], RADIOS[radio],material))
                    self.assertIn(".z-select",css(valores))
        self.assertIn("datalist", referencia("con comboboxes"))
        for tipo in ("select","field","switch","check","range","progress","badge","details"):
            contenido = insertar(f'<html><head></head><body class="z-{tipo}"></body></html>',"azul")
            self.assertEqual(contenido.count("--esquema:"),1)
            self.assertEqual(insertar(contenido,"azul"),contenido)

    def test_repara_script_incompleto(self):
        html = "<button>Abrir</button><script>b.addEventListener('click',()=>{ // TODO\n });</script>"
        self.assertEqual(len(acciones_vacias(html)),1)
        def modelo(*args):
            return "\x60\x60\x60js\nb.addEventListener('click',()=>{input.click()});\n\x60\x60\x60"
        salida = reparar_html(html,modelo,False,None)
        self.assertIn("input.click()",salida)
        self.assertFalse(acciones_vacias(salida))
        self.assertIn("<button>Abrir</button>",salida)
        self.assertEqual(reparar_html(html,lambda *a:"",False,None),html)

    def test_no_toca_referencia(self):
        with TemporaryDirectory() as td, patch("services.entrega_directa.actual",return_value=SimpleNamespace(workspace=td)), \
                patch("services.entrega_directa.cache_proyecto.registrar_archivo_sesion"):
            objeto = Path(td,"index.html")
            objeto.write_text("original",encoding="utf8")
            intentar("Crea en un solo archivo main.rs un servidor que lea index.html sin terminal",
                     {},lambda *a:True,lambda *a:"\x60\x60\x60rust\nfn main(){}\n\x60\x60\x60",None)
            self.assertEqual(objeto.read_text(encoding="utf8"),"original")
            self.assertTrue(Path(td,"main.rs").is_file())
