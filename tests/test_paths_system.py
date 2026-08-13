import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class PathsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("utils.paths_utils", cls)

    def test_get_appdata_dir_usa_appdata(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {"APPDATA": td}, clear=False):
                resultado = Path(self.mod.get_appdata_dir())
            self.assertEqual(resultado, Path(td) / "ZeraiME")
            self.assertTrue(resultado.is_dir())

    def test_carpeta_datos_crea_subcarpetas(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {"APPDATA": td}, clear=False):
                resultado = Path(self.mod.carpeta_datos("prueba", "sub"))
            self.assertEqual(
                resultado,
                Path(td) / "ZeraiME" / "prueba" / "sub",
            )
            self.assertTrue(resultado.is_dir())

    def test_ruta_recurso_empaquetado_usa_meipass_si_existe(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(self.mod.sys, "_MEIPASS", td, create=True):
                resultado = self.mod.ruta_recurso_empaquetado(
                    "docker-compose.yml"
                )
            self.assertEqual(
                resultado,
                os.path.join(td, "docker-compose.yml"),
            )

    def test_aviso_docker_se_puede_marcar_y_consultar(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {"APPDATA": td}, clear=False):
                self.assertFalse(self.mod.aviso_docker_ya_visto())
                self.mod.marcar_aviso_docker_visto()
                self.assertTrue(self.mod.aviso_docker_ya_visto())


class SystemToolsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("utils.system_tools", cls)

    def test_describir_codigo_clima(self):
        self.assertEqual(
            self.mod._describir_codigo_clima(0),
            "cielo despejado",
        )
        self.assertEqual(
            self.mod._describir_codigo_clima(95),
            "tormenta eléctrica",
        )
        self.assertEqual(
            self.mod._describir_codigo_clima("no-numero"),
            "condiciones variables",
        )

    def test_clima_sin_ubicacion_no_hace_peticion(self):
        with patch.object(
            self.mod,
            "obtener_ubicacion_actual",
            return_value=None,
        ), patch.object(
            self.mod.requests,
            "get",
            side_effect=AssertionError("No debe consultar Open-Meteo"),
        ):
            self.assertEqual(
                self.mod.obtener_clima_actual(),
                "",
            )

    def test_ubicacion_cacheada_no_repite_peticion(self):
        datos = {
            "ciudad": "Torreón",
            "region": "Coahuila",
            "pais": "Mexico",
            "lat": 25.5,
            "lon": -103.4,
        }
        with patch.object(
            self.mod,
            "_resolver_ubicacion_por_ip",
            return_value=datos,
        ) as resolver:
            self.mod._CACHE_UBICACION = {}
            self.mod._CACHE_UBICACION_TIMESTAMP = 0
            self.mod.obtener_ubicacion_actual()
            self.mod.obtener_ubicacion_actual()
            resolver.assert_called_once()

    def test_leer_ubicacion_sin_datos(self):
        with patch.object(
            self.mod,
            "obtener_ubicacion_actual",
            return_value=None,
        ):
            self.assertIn(
                "No pude determinar",
                self.mod.leer_ubicacion(),
            )
