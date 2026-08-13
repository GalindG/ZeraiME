from unittest import TestCase

from .helpers import importar


class GenderCorrectorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.gender_corrector", cls)

    def test_inflexion_masculino_a_femenino(self):
        self.assertEqual(self.mod.inflect_gender("alto", "femenino"), "alta")
        self.assertEqual(self.mod.inflect_gender("profesor", "femenino"), "profesora")

    def test_inflexion_femenino_a_masculino(self):
        self.assertEqual(self.mod.inflect_gender("alta", "masculino"), "alto")
        self.assertEqual(self.mod.inflect_gender("profesora", "masculino"), "profesor")

    def test_invariables(self):
        self.assertEqual(self.mod.inflect_gender("mayor", "femenino"), "mayor")
        self.assertEqual(self.mod.inflect_gender("artista", "masculino"), "artista")

    def test_genero_invalido(self):
        self.assertIsNone(self.mod.inflect_gender("alto", "otro"))

    def test_mayusculas(self):
        self.assertEqual(self.mod._respetar_mayusculas("ALTO", "alta"), "ALTA")
        self.assertEqual(self.mod._respetar_mayusculas("Alto", "alta"), "Alta")
        self.assertEqual(self.mod._respetar_mayusculas("alto", "alta"), "alta")

    def test_pluralizar(self):
        self.assertEqual(self.mod._pluralizar("casa"), "casas")
        self.assertEqual(self.mod._pluralizar("papel"), "papeles")
        self.assertEqual(self.mod._pluralizar("luz"), "luces")

    def test_singularizar(self):
        self.assertEqual(self.mod._singularizar("casas"), "casa")
        self.assertEqual(self.mod._singularizar("papeles"), "papel")
        self.assertEqual(self.mod._singularizar("luces"), "luz")

    def test_conjugar_persona(self):
        # token mínimo compatible con la función.
        class Token:
            def __init__(self, text):
                self.text = text
        self.assertEqual(
            self.mod._conjugar_persona(Token("tienes"), "yo"),
            "tengo",
        )
        self.assertEqual(
            self.mod._conjugar_persona(Token("tengo"), "tú"),
            "tienes",
        )

    def test_forzar_participio_masculino(self):
        self.assertEqual(
            self.mod._forzar_participio_masc_sing("cansados"),
            "cansado",
        )
        self.assertEqual(
            self.mod._forzar_participio_masc_sing("cansadas"),
            "cansado",
        )

    def test_reciprocidad(self):
        self.assertEqual(
            self.mod._corregir_reciprocidad("Sí, me amas"),
            "te amo",
        )
        self.assertEqual(
            self.mod._corregir_reciprocidad("Me quieres"),
            "te quiero",
        )

    def test_resolver_barras_no_toca_url(self):
        texto = "Visita https://ejemplo.com/a/b"
        resultado, cambios = self.mod._resolver_barras_ambiguas(
            texto, "femenino", "masculino"
        )
        self.assertEqual(resultado, texto)
        self.assertEqual(cambios, [])

    def test_concordancia_articulo_adjetivo(self):
        resultado, cambios = self.mod._concordancia_articulo_adjetivo(
            "una bueno idea"
        )
        self.assertEqual(resultado, "una buena idea")
        self.assertIn("buena", cambios)
