from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from services.generation import ResultadoGeneracion
from services.run_context import RunContext


class VisualPanelTests(TestCase):
    def test_api_receives_question_and_actual_jpeg(self):
        import base64
        from PIL import Image
        from services.image_vision import analizar_imagen_elegida
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "original.png"
            Image.new("RGB", (20, 20), "purple").save(ruta)
            perfil = {"vision": True, "base_url": "http://localhost/v1", "modelo_vision": "vision"}
            with patch("services.api_client.ClienteAPIOnline.stream",
                       return_value=ResultadoGeneracion("Hay un cuadrado morado.")) as stream:
                self.assertEqual(analizar_imagen_elegida(ruta, "¿Qué color tiene?", perfil),
                                 "Hay un cuadrado morado.")
            contenido = stream.call_args.args[0][0]["content"]
            self.assertEqual(contenido[0]["text"], "¿Qué color tiene?")
            url = contenido[1]["image_url"]["url"]
            self.assertTrue(url.startswith("data:image/jpeg;base64,"))
            self.assertEqual(base64.b64decode(url.split(",", 1)[1])[:2], b"\xff\xd8")

    def test_local_vision_disabled_does_not_contact_ollama(self):
        from services.image_vision import preparar_vision
        from services.run_context import usar
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear("vision-off", td, {})):
            with patch("services.image_vision._modelo_vision_existe") as comprobar:
                with self.assertRaisesRegex(ValueError, "desactivada"):
                    preparar_vision("codigo", False)
                comprobar.assert_not_called()

    def test_following_skips_identical_frames_and_stops(self):
        from services.screen_capture import observar_pantalla
        with tempfile.TemporaryDirectory() as td:
            run = RunContext.crear("pantalla", td, {})
            frames = iter((b"primero", b"primero", b"distinto"))
            resultados = []

            def capturar(ruta, origen, ventana):
                ruta.write_bytes(next(frames))

            def publicar(texto):
                resultados.append(texto)
                if len(resultados) == 2:
                    run.cancel()

            with patch("services.screen_capture.capturar_en_subproceso", side_effect=capturar) as captura, \
                    patch.object(run.cancel_event, "wait", return_value=False), \
                    patch("services.image_vision.analizar_imagen_elegida", side_effect=("uno", "dos")) as modelo:
                observar_pantalla(run, "monitor", None, "revisa", None, publicar, seguir=True)
            self.assertEqual(captura.call_count, 3)
            self.assertEqual(modelo.call_count, 2)
            self.assertEqual(resultados, ["uno", "dos"])
