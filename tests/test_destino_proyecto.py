from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from services.chat_rapido import ruta
from services.destino_proyecto import carpeta_trabajo, destino_pedido


class DestinoProyecto(TestCase):
    def test_peticion_y_continuacion(self):
        self.assertEqual(ruta("Hazme una calculadora en Rust y un HTML para abrirla", "", True), "constructor")
        self.assertEqual(ruta("pero genera los archivos en una carpeta en mi escritorio porfa",
                              "constructor", True), "constructor")
        self.assertEqual(ruta("Ordena esta carpeta por extensión", "constructor", True), "chat")

    def test_destino_inexistente_no_es_descargas_ni_directorio_actual(self):
        with TemporaryDirectory() as carpeta:
            dedicada = Path(carpeta)/"proyectos"
            with patch("services.destino_proyecto.predeterminado", return_value=dedicada):
                self.assertEqual(carpeta_trabajo(""), dedicada.resolve())
                self.assertEqual(carpeta_trabajo("/ruta/migrada/inexistente"), dedicada.resolve())
                self.assertTrue(dedicada.is_dir())

    def test_nombre_de_carpeta(self):
        with TemporaryDirectory() as carpeta, patch("services.destino_proyecto.escritorio", return_value=Path(carpeta)):
            destino = destino_pedido("Crea los archivos dentro de una carpeta llamada proyecto en el escritorio porfa")
            self.assertEqual(destino, Path(carpeta).resolve()/"proyecto")
            self.assertIsNone(destino_pedido("No crees nada en el escritorio"))
            with self.assertRaises(ValueError):
                destino_pedido("Crea en el escritorio una carpeta llamada ../otra")
