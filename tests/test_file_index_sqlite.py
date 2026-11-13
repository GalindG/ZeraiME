"""Pruebas de A3: índice SQLite y búsqueda robusta con reporte."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import file_index_sqlite as fis


class TestLimpiarConsulta(unittest.TestCase):
    def test_quita_verbo(self):
        r = fis.limpiar_consulta("busca el archivo tinytask.exe")
        self.assertIn("tinytask", r["tokens"])
        self.assertEqual(r["extension"], "exe")
        self.assertNotIn("busca", r["tokens"])

    def test_frase_comillas(self):
        r = fis.limpiar_consulta('encuentra "informe final.pdf"')
        self.assertEqual(r["frase"], "informe final")
        self.assertEqual(r["extension"], "pdf")

    def test_extension_suelta(self):
        r = fis.limpiar_consulta("fotos png")
        self.assertEqual(r["extension"], "png")


class TestIndiceSQLite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.db = os.path.join(self.root, "indice.db")
        Path(self.root, "tinytask.exe").write_text("x")
        Path(self.root, "informe final.pdf").write_text("x")
        Path(self.root, "foto.png").write_text("x")
        heavy = Path(self.root, "node_modules")
        heavy.mkdir()
        Path(heavy, "oculto.js").write_text("x")
        self.patcher = patch.object(fis, "RUTA_PICKLE",
                                    os.path.join(self.root, "no.pkl"))
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def test_busca_por_nombre_con_verbo(self):
        datos = fis.buscar("busca el archivo tinytask.exe", raiz=self.root,
                           db_path=self.db)
        rutas = [r["nombre"] for r in datos["resultados"]]
        self.assertIn("tinytask.exe", rutas)

    def test_excluye_node_modules(self):
        datos = fis.buscar("oculto", raiz=self.root, db_path=self.db)
        self.assertEqual(datos["resultados"], [])

    def test_extension_filtra(self):
        datos = fis.buscar("informe .pdf", raiz=self.root, db_path=self.db)
        nombres = [r["nombre"] for r in datos["resultados"]]
        self.assertIn("informe final.pdf", nombres)
        self.assertNotIn("foto.png", nombres)

    def test_reporte_no_encontrado(self):
        datos = fis.buscar("noexiste_xyz", raiz=self.root, db_path=self.db)
        reporte = fis.formatear_reporte("noexiste_xyz", datos)
        self.assertIn("No encontré", reporte)

    def test_reporte_encontrado(self):
        datos = fis.buscar("tinytask", raiz=self.root, db_path=self.db)
        reporte = fis.formatear_reporte("tinytask", datos)
        self.assertIn("tinytask.exe", reporte)
        self.assertIn("Encontré", reporte)

    def test_fallback_walk(self):
        with patch.object(fis, "asegurar_indice", lambda *a, **k: None), \
             patch.object(fis, "_buscar_sql", return_value=([], 0)):
            datos = fis.buscar("foto", raiz=self.root, db_path=self.db)
        self.assertEqual(datos["fuente"], "walk")
        self.assertIn("foto.png", [r["nombre"] for r in datos["resultados"]])

    def test_buscar_exacto_prioriza_nombre(self):
        Path(self.root, "informe.pdf").write_text("x")
        datos = fis.buscar_exacto("informe", carpeta=self.root, db_path=self.db)
        nombres = [r["nombre"] for r in datos["resultados"]]
        self.assertTrue(datos["exacto"])
        self.assertIn("informe.pdf", nombres)
        self.assertNotIn("informe final.pdf", nombres)


if __name__ == "__main__":
    unittest.main()