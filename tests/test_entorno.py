import json
import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


def _escribir(raiz, rel, texto=""):
    ruta = os.path.join(raiz, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(ruta) or raiz, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


class EntornoDetectarTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.entorno", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_proyecto_html_es_web(self):
        _escribir(self.tmp.name, "index.html", "<!doctype html><button id=b>Go</button>")
        _escribir(self.tmp.name, "app.js", "document.getElementById('b').onclick=()=>{};")
        _escribir(self.tmp.name, "style.css", "body{}")
        datos = self.mod.detectar(detallado=False)
        self.assertTrue(datos["ok"])
        self.assertEqual(datos["ui"], "web")
        self.assertIn("javascript", datos["lenguajes"])
        self.assertEqual(datos["receta"]["entrada"], "index.html")

    def test_proyecto_python_con_tests(self):
        _escribir(self.tmp.name, "main.py", "print('hola')\n")
        _escribir(self.tmp.name, "requirements.txt", "requests\n")
        _escribir(self.tmp.name, "tests/test_main.py", "def test_x():\n    assert True\n")
        datos = self.mod.detectar(detallado=False)
        self.assertTrue(datos["ok"])
        self.assertEqual(datos["principal"], "python")
        self.assertTrue(datos["tests_detectados"])
        self.assertTrue(any("pytest" in c for c in datos["receta"]["probar"]))
        self.assertTrue(any("main.py" in c for c in datos["receta"]["ejecutar"]))

    def test_proyecto_node_scripts(self):
        _escribir(self.tmp.name, "package.json", json.dumps({
            "scripts": {"test": "jest", "build": "tsc", "start": "node src/index.js"},
            "dependencies": {"express": "1"},
        }))
        _escribir(self.tmp.name, "src/index.js", "console.log(1);")
        datos = self.mod.detectar(detallado=False)
        self.assertEqual(datos["receta"]["probar"], ["npm test"])
        self.assertEqual(datos["receta"]["compilar"], ["npm run build"])
        self.assertEqual(datos["receta"]["ejecutar"], ["npm start"])
        # Un Node con scripts pero sin HTML/framework es CLI, no web.
        self.assertEqual(datos["ui"], "cli")

    def test_proyecto_react_es_web(self):
        _escribir(self.tmp.name, "package.json", json.dumps({
            "scripts": {"dev": "vite", "build": "vite build"},
            "dependencies": {"react": "18", "react-dom": "18"},
        }))
        _escribir(self.tmp.name, "src/App.jsx", "export default function App(){}")
        datos = self.mod.detectar(detallado=False)
        self.assertEqual(datos["ui"], "web")
        self.assertIn("javascript", datos["lenguajes"])

    def test_proyecto_dotnet_escritorio(self):
        _escribir(self.tmp.name, "Program.cs", "class P { static void Main() {} }")
        _escribir(self.tmp.name, "app.csproj",
                  "<Project><PropertyGroup><UseWindowsForms>true"
                  "</UseWindowsForms></PropertyGroup></Project>")
        datos = self.mod.detectar(detallado=False)
        self.assertEqual(datos["principal"], "csharp")
        self.assertEqual(datos["ui"], "desktop")
        self.assertIn("dotnet test", datos["receta"]["probar"])

    def test_lenguaje_faltante_sugiere_instalacion(self):
        _escribir(self.tmp.name, "main.go", "package main\nfunc main(){}\n")
        datos = self.mod.detectar(detallado=False)
        self.assertIn("go", datos["lenguajes"])
        if not datos["runtimes"].get("go", {}).get("ok"):
            self.assertIn("go", datos["faltantes"])
            self.assertTrue(datos["instalacion"])

    def test_handler_devuelve_receta(self):
        _escribir(self.tmp.name, "index.html", "<h1>Hola</h1>")
        salida = self.mod._h_entorno({"detallado": "false"})
        self.assertIn("Entorno:", salida)
        self.assertIn("DETALLE:", salida)

    def test_instalar_sin_objetivo(self):
        salida = self.mod._h_instalar({})
        self.assertIn("ERROR", salida)

    def test_paquete_usa_entorno_virtual_y_propaga_el_fallo_de_pip(self):
        with patch("services.tools.ejecutar.ejecutar_sync", side_effect=[
                {"ok": True, "exit": 0},
                {"ok": False, "exit": 1, "stderr": "No matching distribution"},
        ]) as ejecutar:
            salida = self.mod._h_instalar({"paquete": "pygame"})
        comandos = [llamada.args[0] for llamada in ejecutar.call_args_list]
        self.assertEqual(comandos[0], "python -m venv .venv")
        self.assertTrue(comandos[1].startswith("./.venv/"))
        self.assertTrue(comandos[1].endswith("-m pip install pygame"))
        self.assertTrue(salida.startswith("ERROR"))
        self.assertIn("No matching distribution", salida)
