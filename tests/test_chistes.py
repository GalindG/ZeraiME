import json
import os
import tempfile
from unittest import TestCase

from .helpers import importar


class ChistesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.chistes_manager", cls)

    BOUCQ = (
        "El dibujante François Boucq en su álbum Los pioneros de la aventura humana "
        "recopila varias historias cortas regadas con un humor ácido y muy personal, "
        "en las que lo fantástico convive alegremente con las situaciones más banales. "
        "En este tono también creó los cómics La mujer del mago y WwW.la-mort.fr, cuya "
        "portada ganó el gran premio de humor negro francés."
    )

    CHISTE_OK = (
        "- ¿Tú sabes cómo murió este?\n- En una pelea, en el letrero dice «sepelio», "
        "pero no aclara con quién."
    )

    def test_texto_enciclopedico_no_parece_chiste(self):
        self.assertFalse(self.mod._parece_chiste(self.BOUCQ))

    def test_chiste_con_dialogo_si_parece_chiste(self):
        self.assertTrue(self.mod._parece_chiste(self.CHISTE_OK))

    def test_guion_de_url_no_cuenta_como_dialogo(self):
        texto = (
            "Un señor entra a una página llamada chistes-buenos.com y pregunta algo "
            "muy serio, y el otro tipo le contesta con una tontería enorme de bar."
        )
        self.assertFalse(self.mod._parece_chiste(texto))

    def test_truncado_no_esta_completo(self):
        self.assertFalse(
            self.mod._chiste_esta_completo("Un chiste larguito que termina a medias en")
        )

    def test_borrado_alimenta_lista_negra_y_purga(self):
        mod = self.mod
        tmp = tempfile.mkdtemp()
        ruta_chistes = os.path.join(tmp, "chistes.json")
        ruta_rechazados = os.path.join(tmp, "rechazados.json")
        old_c, old_r = mod.RUTA_CHISTES, mod.RUTA_CHISTES_RECHAZADOS
        mod.RUTA_CHISTES, mod.RUTA_CHISTES_RECHAZADOS = ruta_chistes, ruta_rechazados
        try:
            with open(ruta_chistes, "w", encoding="utf-8") as f:
                json.dump([
                    {"chiste": self.BOUCQ, "tema": "humor negro", "usos": 1},
                    {"chiste": self.CHISTE_OK, "tema": "", "usos": 1},
                ], f)

            mod._historial_servidos.clear()
            mod._ultimo_chiste_mostrado = self.BOUCQ
            self.assertTrue(mod.borrar_ultimo_chiste())
            self.assertTrue(mod._esta_rechazado(self.BOUCQ))

            with open(ruta_chistes, "w", encoding="utf-8") as f:
                json.dump([
                    {"chiste": self.BOUCQ, "tema": "", "usos": 1},
                    {"chiste": self.CHISTE_OK, "tema": "", "usos": 1},
                ], f)
            mod._historial_servidos.clear()

            original_conn = mod.verificar_conexion
            mod.verificar_conexion = lambda: False
            try:
                resultado = mod.obtener_chiste()
            finally:
                mod.verificar_conexion = original_conn

            self.assertEqual(resultado, self.CHISTE_OK)
            with open(ruta_chistes, encoding="utf-8") as f:
                restantes = json.load(f)
            self.assertEqual(len(restantes), 1)
            self.assertEqual(restantes[0]["chiste"], self.CHISTE_OK)
        finally:
            mod.RUTA_CHISTES, mod.RUTA_CHISTES_RECHAZADOS = old_c, old_r
            mod._historial_servidos.clear()
            mod._ultimo_chiste_mostrado = ""
