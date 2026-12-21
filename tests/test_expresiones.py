import unittest
from unittest.mock import Mock, patch

from services.expresiones import detectar
from services.voice import voice_output


class Expresiones(unittest.TestCase):
    def test_solo_el_texto_ordinario_llega_a_la_voz(self):
        limpiar = voice_output._limpiar_para_voz
        self.assertEqual(limpiar("¡Hola! 👋🏽 *sonríe* ¿Cómo estás? 😊"), "¡Hola! ¿Cómo estás?")
        self.assertEqual(limpiar("Uno👩🏽‍💻dos 🇲🇽 1️⃣ ❤️‍🔥 **se enfada** y tres."), "Uno dos y tres.")
        self.assertEqual(limpiar("👀 *hace puchero*…"), "")
        self.assertEqual(limpiar("🌟 12:41 PM a 16 °C"), "12:41 PM a 16 °C")
        self.assertEqual(limpiar("Primera *ríe*. Segunda ***mira***."), "Primera. Segunda.")
        self.assertEqual(limpiar("Precio *sin pronunciar* de 5 €"), "Precio de 5 €")

    def test_silencio_no_enciende_piper(self):
        with patch.object(voice_output, "_asegurar_hilo") as iniciar:
            voice_output.hablar("😡 *hace un puchero*")
            iniciar.assert_not_called()

    def test_gestos_y_sinonimos(self):
        for texto, esperado in [
            ("*hace pucheros*", "molesta"), ("*se enfada*", "molesta"),
            ("*frunce el ceño*", "molesta"), ("*se enoja*", "molesta"),
            ("*molesta*", "molesta"), ("*sonríe*", "exito"), ("Lo logré 😊", "exito"),
            ("*suelta una carcajada*", "exito"), ("¿Seguro? 🤔", "pensando"),
            ("Chao 👋🏼", "saludar"), ("Se ríe", "exito"), ("😤", "molesta"),
            ("*hace puchero* 😄", "molesta"), ("No estoy enojada", None),
            ("\x60sonríe\x60", None), ("2 + 3 = 5", None)]:
            with self.subTest(texto=texto):
                self.assertEqual(detectar(texto), esperado)
        self.assertEqual(detectar("🥺", {"puchero":{}}), "puchero")

    def test_mensaje_visible_inalterado(self):
        from view_qt.app_window_qt import ZeraiApp
        app = Mock()
        app.avatar._datos = {"acciones":{"molesta":{}}}
        panel = Mock()
        app.cajones = {"chat":(None,panel),"programas":(None,Mock())}
        app._hablar_respuesta = lambda t: ZeraiApp._hablar_respuesta(app,t)
        texto = "Mira *hace puchero* 🥺, ya funciona."
        with patch("view_qt.app_window_qt.cargar_configuracion",return_value={"voz_activada":True}), \
                patch.object(voice_output, "hablar") as hablar:
            ZeraiApp._on_respuesta(app, texto)
        panel.stream_fin.assert_called_once_with(texto)
        app.avatar.decir.assert_called_once_with(texto)
        app.avatar.gesto.assert_called_once_with("molesta")
        self.assertEqual(hablar.call_args.args[0], "Mira, ya funciona.")
