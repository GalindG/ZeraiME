from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from services import tesseract_runtime as runtime


class TesseractRuntimeTests(TestCase):
    def setUp(self):
        futura = patch.object(runtime, "_preparacion", None)
        futura.start()
        self.addCleanup(futura.stop)

    def test_arranque_compartido_instala_el_motor_una_vez(self):
        with (patch.object(runtime.os, "name", "nt"),
              patch.object(runtime, "motor_instalado", return_value=None),
              patch.object(runtime, "_instalar_motor", return_value="tesseract.exe") as instalar,
              patch.object(runtime, "_preparar_datos") as datos):
            primera = runtime.iniciar_preparacion()
            self.assertIs(primera, runtime.iniciar_preparacion())
            self.assertEqual(primera.result(timeout=3), "tesseract.exe")
        instalar.assert_called_once_with()
        datos.assert_called_once_with("tesseract.exe", {"spa", "eng", "osd"})

    def test_arranque_reusa_motor_con_idiomas_completos(self):
        with (patch.object(runtime.os, "name", "nt"),
              patch.object(runtime, "motor_instalado", return_value="tesseract.exe"),
              patch.object(runtime, "_instalar_motor") as instalar,
              patch.object(runtime, "_leer_idiomas", return_value=(None, {"spa", "eng", "osd"})),
              patch.object(runtime, "_descargar_idioma") as descargar):
            self.assertEqual(runtime.iniciar_preparacion().result(timeout=3), "tesseract.exe")
        instalar.assert_not_called()
        descargar.assert_not_called()

    def test_reintenta_la_instalacion_tras_un_error_transitorio(self):
        with (patch.object(runtime.os, "name", "nt"),
              patch.object(runtime, "motor_instalado", return_value=None),
              patch.object(runtime, "_instalar_motor",
                           side_effect=[OSError("Sin conexión"), "tesseract.exe"]) as instalar,
              patch.object(runtime, "_preparar_datos", return_value=()),
              self.assertLogs(runtime.__name__, "WARNING")):
            with self.assertRaisesRegex(ValueError, "Sin conexión"):
                runtime.preparar_ocr("eng")
            self.assertEqual(runtime.preparar_ocr("eng"), ("tesseract.exe", ()))
        self.assertEqual(instalar.call_count, 2)

    def test_reconocimiento_sigue_disponible_si_falta_orientacion(self):
        with (patch.object(runtime, "motor_instalado", return_value="tesseract.exe"),
              patch.object(runtime, "_preparar_datos",
                           side_effect=[ValueError("Falta osd"), ()]) as preparar,
              self.assertLogs(runtime.__name__, "WARNING")):
            self.assertEqual(runtime.preparar_ocr("eng", orientacion=True), ("tesseract.exe", ()))
        self.assertEqual([llamada.args[1] for llamada in preparar.call_args_list], [{"eng", "osd"}, {"eng"}])

    def test_completa_solo_idiomas_que_faltan_y_reusa_la_descarga(self):
        with TemporaryDirectory() as temporal:
            base = Path(temporal)
            origen, destino = base / "nativo", base / "gestionado"
            (origen / "configs").mkdir(parents=True)
            destino.mkdir()
            for relativo in (*runtime._RECURSOS_PDF, "eng.traineddata", "osd.traineddata"):
                (origen / relativo).write_bytes(b"datos nativos")

            def idiomas(exe, carpeta=None):
                directorio = carpeta or origen
                return directorio, {ruta.stem for ruta in directorio.glob("*.traineddata")}

            def descargar(codigo, ruta):
                ruta.write_bytes(b"modelo")

            with (patch.object(runtime.os, "name", "nt"),
                  patch.object(runtime, "motor_instalado", return_value="tesseract.exe"),
                  patch.object(runtime, "carpeta_datos", return_value=str(destino)),
                  patch.object(runtime, "_leer_idiomas", side_effect=idiomas),
                  patch.object(runtime, "_descargar_idioma", side_effect=descargar) as descarga):
                for _ in range(2):
                    exe, datos = runtime.preparar_ocr("spa+eng", orientacion=True)
                    self.assertEqual(exe, "tesseract.exe")
                    self.assertEqual(datos, ("--tessdata-dir", str(destino)))
                self.assertEqual(descarga.call_count, 1)
                self.assertEqual(descarga.call_args.args[0], "spa")
            self.assertEqual((destino / "configs" / "tsv").read_bytes(), b"datos nativos")
            self.assertFalse((origen / "spa.traineddata").exists())

    def test_idiomas_invalidos_se_rechazan_antes_de_instalar(self):
        with (patch.object(runtime, "motor_instalado") as motor,
              self.assertRaisesRegex(ValueError, "códigos de idioma")):
            runtime.preparar_ocr("spa+../otro")
        motor.assert_not_called()
