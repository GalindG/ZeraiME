import os
import subprocess
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock

from .helpers import importar


class PistonTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.piston_launcher", cls)

    def test_ruta_de_paquetes_esta_en_appdata(self):
        appdata = os.environ.get("APPDATA")
        if not appdata:
            self.skipTest("APPDATA no está definido; prueba específica de Windows.")

        esperado = (
            Path(appdata) / "ZeraiME" / "piston_packages"
        ).resolve()
        actual = Path(self.mod.CARPETA_PISTON_PACKAGES).resolve()

        self.assertEqual(
            actual,
            esperado,
            "Piston debe guardar sus paquetes en AppData\\Roaming\\ZeraiME.",
        )

    def test_docker_disponible_devuelve_booleano(self):
        with patch.object(
            self.mod.subprocess,
            "run",
            return_value=Mock(returncode=0),
        ):
            self.assertTrue(self.mod.docker_disponible())

        with patch.object(
            self.mod.subprocess,
            "run",
            side_effect=FileNotFoundError(),
        ):
            self.assertFalse(self.mod.docker_disponible())

    def test_lenguajes_instalados_solo_devuelve_instalados(self):
        respuesta = Mock()
        respuesta.raise_for_status.return_value = None
        respuesta.json.return_value = [
            {
                "language": "python",
                "language_version": "3.10.0",
                "installed": True,
            },
            {
                "language": "java",
                "language_version": "15.0.2",
                "installed": False,
            },
        ]

        with patch.object(self.mod.requests, "get", return_value=respuesta):
            resultado = self.mod._lenguajes_instalados()

        self.assertEqual(resultado, {("python", "3.10.0")})

    def test_lenguajes_instalados_devuelve_vacio_si_api_falla(self):
        with patch.object(
            self.mod.requests,
            "get",
            side_effect=ConnectionError("Piston apagado"),
        ):
            self.assertEqual(self.mod._lenguajes_instalados(), set())

    def test_piston_ya_listo_exige_respuesta_y_todos_los_paquetes(self):
        requeridos = set(self.mod.LENGUAJES_REQUERIDOS)

        with patch.object(self.mod, "_piston_responde", return_value=True), \
             patch.object(self.mod, "_lenguajes_instalados", return_value=requeridos):
            self.assertTrue(self.mod.piston_ya_listo())

        faltante = set(requeridos)
        faltante.remove(next(iter(faltante)))

        with patch.object(self.mod, "_piston_responde", return_value=True), \
             patch.object(self.mod, "_lenguajes_instalados", return_value=faltante):
            self.assertFalse(self.mod.piston_ya_listo())

        with patch.object(self.mod, "_piston_responde", return_value=False), \
             patch.object(self.mod, "_lenguajes_instalados", return_value=requeridos):
            self.assertFalse(self.mod.piston_ya_listo())

    def test_piston_ya_listo_real_si_piston_esta_disponible(self):
        # Esta prueba no inventa el estado: consulta el servicio real.
        if not self.mod._piston_responde():
            self.skipTest(
                "Piston no responde en http://localhost:2000; "
                "se omite la prueba de estado real."
            )

        instalados = self.mod._lenguajes_instalados()
        faltantes = set(self.mod.LENGUAJES_REQUERIDOS) - instalados

        self.assertFalse(
            faltantes,
            "Piston responde pero faltan paquetes requeridos: "
            + ", ".join(f"{a} {b}" for a, b in sorted(faltantes)),
        )
