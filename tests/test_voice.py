from unittest import TestCase

from .helpers import importar


class VoiceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.voice.voice_input", cls)

    def test_similitud_coseno_vectores_iguales(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        a = np.array([1.0, 2.0, 3.0])
        self.assertAlmostEqual(
            self.mod._similitud_coseno(a, a),
            1.0,
        )

    def test_similitud_coseno_vectores_opuestos(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        a = np.array([1.0, 0.0])
        b = np.array([-1.0, 0.0])
        self.assertAlmostEqual(
            self.mod._similitud_coseno(a, b),
            -1.0,
        )

    def test_similitud_coseno_vector_cero(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        a = np.zeros(3)
        b = np.ones(3)
        self.assertEqual(self.mod._similitud_coseno(a, b), 0.0)

    def test_extraer_huella_tiene_13_coeficientes(self):
        try:
            import numpy as np
            import librosa
        except ModuleNotFoundError:
            self.skipTest("numpy/librosa no está instalado.")
        audio = np.zeros(16000, dtype="float32")
        huella = self.mod._extraer_huella(audio)
        self.assertEqual(huella.shape, (13,))

    def test_quitar_nombre_asistente_duplicado(self):
        self.assertIsInstance(
            self.mod._quitar_nombre_ia_duplicado(
                "Zerai, hola",
                "Zerai",
            ),
            str,
        )

