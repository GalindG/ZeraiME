import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.run_context import RunContext, usar
from services.tools.archivos import sesion_archivos
from services.tools.catalogo import _h_crear, _h_editar, _h_leer
from utils.workspace import resolver_seguro


class ArchivosAgenteTests(unittest.TestCase):
    def test_unicode_atomicidad_y_relectura(self):
        @sesion_archivos
        def probar(archivo):
            ruta = str(archivo)
            original = "canción ñ 😺\nuno\nuno\n"
            self.assertTrue(_h_crear({"nombre": ruta, "contenido": original,
                                      "_literal": True}).datos["ok"])
            self.assertEqual(archivo.read_bytes(), original.encode("utf-8"))
            inicial = _h_leer({"nombre": ruta})
            self.assertIn("· 3 líneas", inicial)
            self.assertIn("canción ñ 😺", inicial)
            self.assertNotIn("Â·", inicial)
            self.assertNotIn("lÃ­neas", inicial)
            self.assertIn("Sin cambios", _h_leer({"nombre": ruta}))
            self.assertIn("2 veces", _h_editar({"nombre": ruta, "anterior": "uno", "nuevo": "dos"}))
            edicion = _h_editar({"nombre": ruta, "anterior": "uno", "nuevo": "dos",
                                 "reemplazar_todo": True})
            self.assertEqual(edicion.datos["reemplazos"], 2)
            self.assertIn("dos", _h_leer({"nombre": ruta}))
            with patch("utils.atomic_store.os.replace", side_effect=OSError("falla")):
                self.assertFalse(_h_crear({"nombre": ruta, "contenido": "otro"}).datos["ok"])
            self.assertIn("dos", archivo.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as carpeta, usar(RunContext("archivos", carpeta)):
            probar(Path(carpeta) / "Nombre con espacios" / "nota")

    def test_raices_y_truncado(self):
        @sesion_archivos
        def probar(base, externa):
            ruta = str(externa / "nota.txt")
            self.assertTrue(_h_crear({"nombre": ruta, "contenido": "1\n2\n3\n"}).datos["ok"])
            self.assertIn("[TRUNCADO: mostrando 2 de 3 líneas]", _h_leer({"nombre": ruta}))
            self.assertIn("[TRUNCADO", _h_leer({"nombre": ruta}))
            self.assertIn("mostrando 2-3", _h_leer({"nombre": ruta, "desde_linea": 2}))
            self.assertIsNone(resolver_seguro("../fuera", permitir_raices=True)[0])
            self.assertIsNone(resolver_seguro(str(base.parent / "no-permitido.txt"), permitir_raices=True)[0])

        with tempfile.TemporaryDirectory() as carpeta:
            base, externa = Path(carpeta) / "workspace", Path(carpeta) / "escritorio"
            base.mkdir()
            cfg = {"agente": {"loop_guard": {"lectura_lineas": 2, "raices_permitidas": [str(externa)]}}}
            with usar(RunContext("archivos", str(base), json.dumps(cfg))):
                probar(base, externa)
