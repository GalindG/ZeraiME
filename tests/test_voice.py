from unittest import TestCase

from .helpers import importar


class VocesTTSTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.voice.voice_output", cls)

    def setUp(self):
        import os
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = self.mod.RUTA_VOCES_DIR
        self.mod.RUTA_VOCES_DIR = self.tmp.name
        self.addCleanup(lambda: setattr(self.mod, "RUTA_VOCES_DIR", self.old))

    def _crear(self, nombre, con_json=True):
        import os
        with open(os.path.join(self.tmp.name, f"{nombre}.onnx"), "w") as f:
            f.write("x")
        if con_json:
            with open(os.path.join(self.tmp.name, f"{nombre}.onnx.json"), "w") as f:
                f.write("{}")

    def test_solo_lista_voces_completas(self):
        self._crear("completa", con_json=True)
        self._crear("incompleta", con_json=False)
        self.assertEqual(self.mod.listar_voces_disponibles(), ["completa"])
        self.assertEqual(self.mod.voces_incompletas(), ["incompleta"])

    def test_voz_existe_requiere_json(self):
        self._crear("completa", con_json=True)
        self._crear("incompleta", con_json=False)
        self.assertTrue(self.mod.voz_existe("completa"))
        self.assertFalse(self.mod.voz_existe("incompleta"))
        self.assertFalse(self.mod.voz_existe("no_existe"))
        self.assertFalse(self.mod.voz_existe(""))

    def test_por_defecto_ignora_incompletas(self):
        self._crear("rota", con_json=False)
        self._crear("buena", con_json=True)
        self.assertEqual(self.mod.voz_por_defecto_disponible(), "buena")

    def test_descargar_json_voz_usa_catalogo(self):
        import os
        from unittest.mock import patch
        self._crear("mi_voz", con_json=False)
        indice = {"mi_voz": {"files": {
            "es/es_X/voz/es_X-voz.onnx": {"size_bytes": 1},
            "es/es_X/voz/es_X-voz.onnx.json": {"size_bytes": 1},
        }}}
        escritos = []

        def _falso_urlretrieve(url, destino):
            escritos.append(url)
            with open(destino, "w", encoding="utf-8") as f:
                f.write('{"audio": {"sample_rate": 22050}}')

        with patch.object(self.mod, "_cargar_indice_piper", return_value=indice), \
                patch("urllib.request.urlretrieve", side_effect=_falso_urlretrieve):
            ok = self.mod.descargar_json_voz("mi_voz")

        self.assertTrue(ok)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "mi_voz.onnx.json")))
        self.assertEqual(self.mod.voces_incompletas(), [])
        self.assertTrue(escritos and escritos[0].endswith("es_X-voz.onnx.json"))

    def test_descargar_json_voz_no_esta_en_catalogo(self):
        from unittest.mock import patch
        self._crear("desconocida", con_json=False)
        with patch.object(self.mod, "_cargar_indice_piper", return_value={}):
            self.assertFalse(self.mod.descargar_json_voz("desconocida"))
        self.assertEqual(self.mod.voces_incompletas(), ["desconocida"])

    def test_hablar_encola_dinamismo(self):
        import queue as _queue
        from unittest.mock import patch
        cola = _queue.Queue()
        with patch.object(self.mod, "_cola", cola), \
                patch.object(self.mod, "voz_existe", return_value=True), \
                patch.object(self.mod, "_asegurar_hilo"):
            self.mod.hablar("hola", "mi_voz", 1.1, 0.0, 1.5)
        elemento = cola.get_nowait()
        self.assertEqual(elemento[1], "mi_voz")
        self.assertAlmostEqual(elemento[2], 1.1)
        self.assertAlmostEqual(elemento[4], 1.5)

    def test_hablar_dinamismo_por_defecto(self):
        import queue as _queue
        from unittest.mock import patch
        cola = _queue.Queue()
        with patch.object(self.mod, "_cola", cola), \
                patch.object(self.mod, "voz_existe", return_value=True), \
                patch.object(self.mod, "_asegurar_hilo"):
            self.mod.hablar("hola", "mi_voz")
        self.assertAlmostEqual(cola.get_nowait()[4], 0.0)

    def test_aplicar_dinamismo_cero_no_cambia(self):
        import numpy as np
        onda = (np.sin(np.linspace(0, 50, 4000)) * 12000).astype(np.int16)
        salida = self.mod._aplicar_dinamismo(onda, 22050, 0.0)
        self.assertTrue(np.array_equal(onda, salida))

    def test_aplicar_dinamismo_modifica_la_onda(self):
        import numpy as np
        onda = (np.sin(np.linspace(0, 50, 8000)) * 12000).astype(np.int16)
        salida = self.mod._aplicar_dinamismo(onda, 22050, 1.0)
        self.assertEqual(salida.shape, onda.shape)
        self.assertEqual(salida.dtype, onda.dtype)
        self.assertFalse(np.array_equal(onda, salida))

    def test_reparar_voces_incompletas(self):
        from unittest.mock import patch
        self._crear("buena_pero_sin_json", con_json=False)
        self._crear("ajena", con_json=False)
        self._crear("completa", con_json=True)
        indice = {"buena_pero_sin_json": {"files": {
            "p/x/buena_pero_sin_json.onnx.json": {"size_bytes": 1},
        }}}

        def _falso_urlretrieve(url, destino):
            with open(destino, "w", encoding="utf-8") as f:
                f.write("{}")

        with patch.object(self.mod, "_cargar_indice_piper", return_value=indice), \
                patch("urllib.request.urlretrieve", side_effect=_falso_urlretrieve):
            resultados = self.mod.reparar_voces_incompletas()

        self.assertTrue(resultados["buena_pero_sin_json"])
        self.assertFalse(resultados["ajena"])
        self.assertEqual(self.mod.voces_incompletas(), ["ajena"])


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

    def test_filtrar_y_dedup_solo_entradas(self):
        fakes = [
            {"name": "Micro Real", "max_input_channels": 2, "api": "Windows WASAPI"},
            {"name": "Altavoces", "max_input_channels": 0, "api": "Windows WASAPI"},
            {"name": "Microsoft Sound Mapper - Input", "max_input_channels": 2, "api": "MME"},
            {"name": "Primary Sound Capture Driver", "max_input_channels": 2, "api": "MME"},
            {"name": "Micro Real", "max_input_channels": 2, "api": "MME"},
            {"name": "  ", "max_input_channels": 2, "api": "MME"},
        ]
        resultado = self.mod._filtrar_y_dedup(fakes)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["nombre"], "Micro Real")
        self.assertEqual(resultado[0]["indice"], 0)

    def test_filtrar_y_dedup_descarta_wdm_ks(self):
        fakes = [
            {"name": "Varios micrófonos 1 ()", "max_input_channels": 2,
             "api": "Windows WDM-KS"},
            {"name": "Varios micrófonos (Intel)", "max_input_channels": 2,
             "api": "Windows WASAPI"},
        ]
        resultado = self.mod._filtrar_y_dedup(fakes)
        self.assertEqual(len(resultado), 1)
        self.assertEqual(resultado[0]["nombre"], "Varios micrófonos (Intel)")

    def test_filtrar_y_dedup_fusiona_truncado_mme(self):
        fakes = [
            {"name": "Voicemeeter Out B2 (VB-Audio Vo", "max_input_channels": 8, "api": "MME"},
            {"name": "Voicemeeter Out B2 (VB-Audio Voicemeeter VAIO)",
             "max_input_channels": 8, "api": "Windows DirectSound"},
            {"name": "Micro Real", "max_input_channels": 2, "api": "Windows WASAPI"},
        ]
        resultado = self.mod._filtrar_y_dedup(fakes)
        self.assertEqual(len(resultado), 2)
        nombres = [r["nombre"] for r in resultado]
        self.assertIn("Voicemeeter Out B2 (VB-Audio Voicemeeter VAIO)", nombres)
        self.assertIn("Micro Real", nombres)

    def test_resolver_dispositivo_por_nombre(self):
        disponibles = [
            {"indice": 3, "nombre": "Micro Real", "canales": 2},
            {"indice": 8, "nombre": "Headset", "canales": 1},
        ]
        cfg = {"microfono_dispositivo": 99, "microfono_nombre": "headset"}
        self.assertEqual(self.mod.resolver_dispositivo(cfg, disponibles), 8)

    def test_resolver_dispositivo_por_indice(self):
        disponibles = [{"indice": 3, "nombre": "Micro Real", "canales": 2}]
        cfg = {"microfono_dispositivo": 3, "microfono_nombre": ""}
        self.assertEqual(self.mod.resolver_dispositivo(cfg, disponibles), 3)

    def test_resolver_dispositivo_ausente_devuelve_none(self):
        disponibles = [{"indice": 3, "nombre": "Micro Real", "canales": 2}]
        cfg = {"microfono_dispositivo": 42, "microfono_nombre": "Desconectado"}
        self.assertIsNone(self.mod.resolver_dispositivo(cfg, disponibles))
        self.assertIsNone(self.mod.resolver_dispositivo({}, disponibles))

    def test_abrir_stream_usa_frecuencia_nativa(self):
        vistos = {}

        class FakeSD:
            @staticmethod
            def query_devices(device):
                return {"default_samplerate": 48000}

            @staticmethod
            def InputStream(**kwargs):
                vistos.update(kwargs)
                return object()

        stream, rate = self.mod._abrir_stream(FakeSD, 54)
        self.assertIsNotNone(stream)
        self.assertEqual(rate, 48000)
        self.assertEqual(vistos["samplerate"], 48000)

    def test_callback_audio_remuestrea_a_16k(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no est? instalado.")
        viejo_rate = self.mod._stream_samplerate
        viejos = list(self.mod._grabacion_frames)
        viejo_activo = self.mod._grabacion_activa
        try:
            self.mod._stream_samplerate = 48000
            self.mod._grabacion_frames = []
            self.mod._grabacion_activa = True
            self.mod._callback_audio(np.ones((4800, 1), dtype="float32"),
                                     4800, None, None)
            audio = self.mod.detener_grabacion()
            self.assertEqual(len(audio), 1600)
            self.assertAlmostEqual(float(audio.max()), 1.0, places=3)
        finally:
            self.mod._stream_samplerate = viejo_rate
            self.mod._grabacion_frames = viejos
            self.mod._grabacion_activa = viejo_activo

    def test_dispositivo_en_uso_estructura(self):
        uso = self.mod.dispositivo_en_uso()
        self.assertIn("indice", uso)
        self.assertIn("nombre", uso)

    def test_hotwords_solo_wake_sin_comandos(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        vistos = {}

        class ModeloFalso:
            def transcribe(self, audio, **kwargs):
                vistos.update(kwargs)
                return ([], None)

        self.mod._transcribir(
            np.zeros(16000, dtype="float32"), rapido=True,
            modelo=ModeloFalso(), solo_wake=True, con_palabras=True)
        hotwords = (vistos.get("hotwords") or "").split()
        # La escucha continua no debe sesgarse con comandos ("hora",
        # "clima"...): eso inventaba "Zerai hora" desde ruido.
        for prohibida in ("hora", "horas", "clima", "fecha", "tiempo",
                          "temperatura"):
            self.assertNotIn(prohibida, hotwords)
        self.assertLessEqual(len(hotwords), 1)
        self.assertTrue(vistos.get("vad_filter"))
        self.assertTrue(vistos.get("word_timestamps"))

    def test_transcribir_wake_usa_modo_solo_wake(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        import services.voice.voice_input as vi
        llamadas = []

        def falso_transcribir(audio, **kwargs):
            llamadas.append(kwargs)
            return {"texto": "", "palabras": [],
                    "nombre_ia": "", "vocabulario_extra": []}

        original_transcribir = vi._transcribir
        vi._transcribir = falso_transcribir
        try:
            vi.transcribir_wake(np.zeros(16000, dtype="float32"))
        finally:
            vi._transcribir = original_transcribir
        self.assertTrue(llamadas)
        for kwargs in llamadas:
            self.assertTrue(kwargs.get("solo_wake"))
            self.assertTrue(kwargs.get("con_palabras"))


class WakeWordTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.voice.wake_word", cls)

    def test_normalizar_texto_wake(self):
        self.assertEqual(
            self.mod.normalizar_texto_wake("¡Zerai, Hola!"),
            "zerai hola",
        )

    def test_wake_detectado_misma_frase(self):
        hallazgo = self.mod.buscar_wake_word("Zerai qué hora es", "Zerai")
        self.assertTrue(hallazgo["detectado"])
        self.assertEqual(hallazgo["residuo"], "qué hora es")

    def test_wake_solo_palabra_sin_residuo(self):
        hallazgo = self.mod.buscar_wake_word("Zerai", "Zerai")
        self.assertTrue(hallazgo["detectado"])
        self.assertEqual(hallazgo["residuo"], "")
        self.assertTrue(self.mod.es_relleno(hallazgo["residuo"]))

    def test_wake_fuzzy_tolera_transcripcion_imperfecta(self):
        hallazgo = self.mod.buscar_wake_word("serai abre la calculadora", "Zerai")
        self.assertTrue(hallazgo["detectado"])
        self.assertIn("calculadora", hallazgo["residuo"])

    def test_wake_fusion_dos_tokens(self):
        hallazgo = self.mod.buscar_wake_word("se rai dime un chiste", "Zerai")
        self.assertTrue(hallazgo["detectado"])
        self.assertIn("chiste", hallazgo["residuo"])

    def test_sin_wake_no_detecta(self):
        hallazgo = self.mod.buscar_wake_word("oye dime la hora por favor", "Zerai")
        self.assertFalse(hallazgo["detectado"])

    def test_wake_personalizado_de_config(self):
        hallazgo = self.mod.buscar_wake_word("oye Friday abre youtube", "Friday")
        self.assertTrue(hallazgo["detectado"])
        self.assertIn("youtube", hallazgo["residuo"])

    def test_es_relleno(self):
        self.assertTrue(self.mod.es_relleno(""))
        self.assertTrue(self.mod.es_relleno("eh"))
        self.assertTrue(self.mod.es_relleno("eh mmm"))
        self.assertTrue(self.mod.es_relleno("y"))
        self.assertTrue(self.mod.es_relleno("y eh"))
        self.assertFalse(self.mod.es_relleno("qué hora es"))
        self.assertFalse(self.mod.es_relleno("abre la calculadora"))

    def test_calcular_rms(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        self.assertEqual(
            self.mod.calcular_rms(np.zeros(1600, dtype="float32")), 0.0)
        self.assertAlmostEqual(
            self.mod.calcular_rms(np.ones(1600, dtype="float32")), 1.0)
        self.assertEqual(self.mod.calcular_rms(np.array([], dtype="float32")), 0.0)

    def test_listener_expone_api(self):
        listener = self.mod.WakeWordListener()
        for metodo in ("iniciar", "detener", "set_activo", "notificar_tts", "esta_listo",
                       "nivel_actual"):
            self.assertTrue(callable(getattr(listener, metodo, None)), metodo)
        listener.set_activo(False)
        listener.notificar_tts(True)
        listener.notificar_tts(False)
        listener.detener()

    def test_tomar_preroll_solo_ultimas_muestras(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        chunks = [np.zeros(1000, dtype="float32") for _ in range(10)]
        cola = self.mod._tomar_preroll(chunks, 2500)
        self.assertEqual(len(cola), 3)
        self.assertEqual(sum(len(c) for c in cola), 3000)
        self.assertEqual(self.mod._tomar_preroll(chunks, 0), [])
        self.assertEqual(self.mod._tomar_preroll([], 2500), [])

    def test_fonetizar_espanol(self):
        self.assertEqual(self.mod._fonetizar_es("Zerai"), self.mod._fonetizar_es("Serai"))
        self.assertEqual(self.mod._fonetizar_es("Viernes"), "biernes")
        self.assertEqual(self.mod._fonetizar_es("Hola"), "ola")
        self.assertEqual(self.mod._fonetizar_es("Guillermo"), "guiyermo")

    def test_wake_fonetico_supera_umbral_estricto(self):
        hallazgo = self.mod.buscar_wake_word("viernes abre youtube", "Biernes", umbral=0.9)
        self.assertTrue(hallazgo["detectado"])
        self.assertEqual(hallazgo["ratio"], 1.0)
        self.assertIn("youtube", hallazgo["residuo"])

    def test_wake_sin_fonetica_no_pasaria_umbral_estricto(self):
        import difflib
        crudo = difflib.SequenceMatcher(None, "viernes", "biernes").ratio()
        self.assertLess(crudo, 0.9)

    def test_umbrales_rms_por_sensibilidad_ordenados(self):
        m = self.mod.UMBRAL_RMS_SENSIBILIDAD
        self.assertGreater(m["baja"], m["media"])
        self.assertGreater(m["media"], m["alta"])
        for v in m.values():
            self.assertGreater(v, 0.0)
            self.assertLess(v, 0.05)

    def test_nivel_actual_empieza_en_cero(self):
        listener = self.mod.WakeWordListener()
        self.assertEqual(listener.nivel_actual(), 0.0)
        listener.detener()

    def test_solapamiento_tokens(self):
        self.assertAlmostEqual(
            self.mod.solapamiento_tokens("qué que es dime el otra",
                                         "dime qué es el segundo sencillo"),
            4 / 6)
        self.assertLess(
            self.mod.solapamiento_tokens("zerai abre youtube",
                                         "dime qué te pasó es el segundo sencillo"),
            0.5)
        self.assertEqual(self.mod.solapamiento_tokens("", "hola"), 0.0)

    def test_es_eco_de_tts_detecta_fragmento_hablado(self):
        from services.voice import voice_output
        voz_tts = ("Dime qué te pasó es el segundo sencillo del relanzamiento de "
                   "Los Extraterrestres álbum del dúo puertorriqueño de reguetón "
                   "Wisin y Yandel")
        voice_output._ultimo_texto_hablado = voz_tts
        voice_output._ultimo_fin_habla = __import__("time").monotonic()
        try:
            self.assertTrue(self.mod.es_eco_de_tts("qué que es dime el otra"))
            self.assertTrue(self.mod.es_eco_de_tts("segundo sencillo del relanzamiento"))
            self.assertFalse(self.mod.es_eco_de_tts("zerai qué hora es"))
            self.assertFalse(self.mod.es_eco_de_tts("abre la calculadora por favor"))
        finally:
            voice_output._ultimo_texto_hablado = ""
            voice_output._ultimo_fin_habla = 0.0

    def test_es_eco_de_tts_sin_habla_reciente(self):
        from services.voice import voice_output
        voice_output._ultimo_texto_hablado = ""
        voice_output._ultimo_fin_habla = 0.0
        self.assertFalse(self.mod.es_eco_de_tts("qué que es dime el otra"))

    def test_es_eco_de_tts_no_confunde_pregunta_real(self):
        import time
        from services.voice import voice_output
        zelda = ("The Legend of Zelda Ocarina of Time es el juego de 1998 de Nintendo "
                 "y eres Link, un chico kokiri que viaja en el tiempo con la Ocarina")
        voice_output._ultimo_texto_hablado = zelda
        voice_output._ultimo_fin_habla = time.monotonic()
        try:
            self.assertFalse(self.mod.es_eco_de_tts("y lo consideras un buen juego"))
            self.assertFalse(self.mod.es_eco_de_tts("y opinas que es un buen juego"))
            self.assertTrue(self.mod.es_eco_de_tts("viaja en el tiempo con la Ocarina"))
        finally:
            voice_output._ultimo_texto_hablado = ""
            voice_output._ultimo_fin_habla = 0.0

    def test_es_eco_de_tts_no_bloquea_comandos_cortos(self):
        import time
        from services.voice import voice_output
        voz = "Y hora? Me estas preguntando la hora o es que ya te dio flojera."
        voice_output._ultimo_texto_hablado = voz
        voice_output._ultimo_fin_habla = time.monotonic()
        try:
            self.assertFalse(self.mod.es_eco_de_tts("hora"))
            self.assertFalse(self.mod.es_eco_de_tts("y hora"))
            self.assertTrue(self.mod.es_eco_de_tts("me estas preguntando la hora"))
        finally:
            voice_output._ultimo_texto_hablado = ""
            voice_output._ultimo_fin_habla = 0.0

    def test_es_comando_repetible(self):
        self.assertTrue(self.mod.es_comando_repetible("qué hora es"))
        self.assertTrue(self.mod.es_comando_repetible("dime el clima"))
        self.assertTrue(self.mod.es_comando_repetible("Zerai, hora"))
        self.assertTrue(self.mod.es_comando_repetible("limpia el chat"))
        self.assertTrue(self.mod.es_comando_repetible(
            "ejecuta tinytask ya", programas={"tinytask": "C:/x/tinytask.exe"}))
        self.assertFalse(self.mod.es_comando_repetible("cuéntame un chiste"))
        self.assertFalse(self.mod.es_comando_repetible("ahora no me escucha"))
        self.assertFalse(self.mod.es_comando_repetible(""))

    def test_pico_de_audio_y_confianza(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        self.assertLess(
            self.mod.pico_de_audio(np.full(320, 0.02, dtype="float32")),
            self.mod.PICO_MINIMO_SEGMENTO)
        self.assertGreater(
            self.mod.pico_de_audio(np.full(320, 0.3, dtype="float32")),
            self.mod.PICO_MINIMO_SEGMENTO)
        self.assertLess(
            self.mod.confianza_promedio_palabras(
                {"palabras": [{"probabilidad": 0.004}, {"probabilidad": 0.0}]}),
            self.mod.CONFIANZA_MINIMA_PALABRAS)
        self.assertGreater(
            self.mod.confianza_promedio_palabras(
                {"palabras": [{"probabilidad": 0.9}, {"probabilidad": 0.8}]}),
            self.mod.CONFIANZA_MINIMA_PALABRAS)

    def test_segmento_debil_no_llega_a_transcribir(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        llamadas = []

        def transcribir_falso(audio, *args, **kwargs):
            llamadas.append(audio)
            return {"texto": "Zerai qué hora es", "palabras": []}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.02, dtype="float32"))
            self.assertEqual(llamadas, [])
            self.assertEqual(cmds, [])
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(len(llamadas), 1)
            self.assertEqual(cmds, ["qué hora es"])
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_corregir_vocabulario(self):
        from services.voice.voice_input import _corregir_vocabulario
        vocab = ["Spore", "Lilligant", "otra", "estás"]
        self.assertEqual(
            _corregir_vocabulario("¿Qué es esporre?", vocab),
            "¿Qué es Spore?")
        self.assertEqual(
            _corregir_vocabulario("¿Qué es lilligante de Pokémon?", vocab),
            "¿Qué es Lilligant de Pokémon?")
        self.assertEqual(
            _corregir_vocabulario("dime la hora por favor", vocab),
            "dime la hora por favor")
        self.assertEqual(
            _corregir_vocabulario("otras cosas raras", vocab),
            "otras cosas raras")
        self.assertEqual(_corregir_vocabulario("", vocab), "")

    def test_corregir_terminos_clave(self):
        from services.voice.voice_input import corregir_terminos_clave
        self.assertEqual(corregir_terminos_clave("Zerai Ora"), "Zerai hora")
        self.assertEqual(corregir_terminos_clave("Zerai, ora?"), "Zerai, hora?")
        self.assertEqual(corregir_terminos_clave("ahora no"), "ahora no")
        self.assertEqual(corregir_terminos_clave(""), "")

    def test_normalizar_signos_de_pregunta(self):
        from services.voice.voice_input import _normalizar_signos_de_pregunta as nz
        self.assertEqual(nz("qué hora es"), "¿qué hora es?")
        self.assertEqual(nz("cómo estás"), "¿cómo estás?")
        self.assertEqual(nz("abre youtube"), "abre youtube")
        self.assertEqual(nz("¿ya llegó?"), "¿ya llegó?")
        self.assertEqual(nz(""), "")

    def test_es_transcripcion_alucinada(self):
        self.assertTrue(self.mod.es_transcripcion_alucinada(
            "hora hora clima hora clima"))
        self.assertTrue(self.mod.es_transcripcion_alucinada(
            "clima clima clima clima"))
        self.assertTrue(self.mod.es_transcripcion_alucinada(
            "sí sí sí sí sí"))
        self.assertFalse(self.mod.es_transcripcion_alucinada("qué hora es"))
        self.assertFalse(self.mod.es_transcripcion_alucinada(
            "dime la hora por favor"))
        self.assertFalse(self.mod.es_transcripcion_alucinada(
            "zerai dime el clima de hoy"))
        self.assertFalse(self.mod.es_transcripcion_alucinada(""))

    def test_balbuceo_repetitivo_no_genera_comando(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")

        def transcribir_falso(audio, *args, **kwargs):
            return {"texto": "hora hora clima hora clima",
                    "palabras": [{"probabilidad": 0.9}, {"probabilidad": 0.9}]}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            audio = np.full(16000, 0.3, dtype="float32")
            listener._revisar_wake(audio)
            self.assertEqual(cmds, [])
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_es_pedido_de_silencio(self):
        self.assertTrue(self.mod.es_pedido_de_silencio("para", "Zerai"))
        self.assertTrue(self.mod.es_pedido_de_silencio("cállate zerai", "Zerai"))
        self.assertTrue(self.mod.es_pedido_de_silencio("detente ya", "Zerai"))
        self.assertTrue(self.mod.es_pedido_de_silencio("silencio", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("para qué sirve esto", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("dime la hora", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("", "Zerai"))

    def test_es_pedido_de_silencio_tolera_mala_transcripcion(self):
        self.assertTrue(self.mod.es_pedido_de_silencio("tetente", "Zerai"))
        self.assertTrue(self.mod.es_pedido_de_silencio("iretente", "Zerai"))
        self.assertTrue(self.mod.es_pedido_de_silencio("por favor detente", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("interesante", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("alta", "Zerai"))
        self.assertFalse(self.mod.es_pedido_de_silencio("no te detengas", "Zerai"))

    def test_requiere_dos_etapas(self):
        listener = self.mod.WakeWordListener()
        try:
            self.assertFalse(listener._requiere_dos_etapas("hora", {}))
            self.assertFalse(listener._requiere_dos_etapas("dime la hora", {}))
            self.assertFalse(listener._requiere_dos_etapas("el clima", {}))
            self.assertFalse(
                listener._requiere_dos_etapas("abre chrome", {"chrome": "C:/x.exe"}))
            self.assertTrue(
                listener._requiere_dos_etapas("qué es peña nieto", {}))
            self.assertTrue(
                listener._requiere_dos_etapas("cuéntame un chiste", {}))
        finally:
            listener.detener()

    def test_pedido_de_silencio_no_llega_al_chat(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai para", "palabras": []}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, [])
            self.assertEqual(detenidos, [True])
        finally:
            voice_output.detener_habla = original_detener
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

    def test_dos_etapas_retranscribe_texto_libre(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai que es esporre", "palabras": []}
        self.mod.transcribir_segmento = lambda audio, *a, **k: {
            "texto": "Zerai qué es Spore", "palabras": []}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, ["qué es Spore"])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_separar_marcador_dictado(self):
        from services.voice.voice_input import (
            separar_marcador_dictado, MARCADOR_DICTADO_DUDOSO)
        texto, dudoso = separar_marcador_dictado(
            f"hazme un resumen {MARCADOR_DICTADO_DUDOSO}")
        self.assertEqual(texto, "hazme un resumen")
        self.assertTrue(dudoso)
        texto2, dudoso2 = separar_marcador_dictado("hola")
        self.assertEqual(texto2, "hola")
        self.assertFalse(dudoso2)
        texto3, dudoso3 = separar_marcador_dictado("")
        self.assertEqual(texto3, "")
        self.assertFalse(dudoso3)

    def test_dictado_dudoso_marca_comando(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai que es Espore", "palabras": []}
        self.mod.transcribir_segmento = lambda audio, *a, **k: {
            "texto": "Zerai qué es Spore",
            "palabras": [{"probabilidad": 0.2}, {"probabilidad": 0.3}]}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(
                cmds, [f"qué es Spore {self.mod.MARCADOR_DICTADO_DUDOSO}"])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_dictado_claro_no_lleva_marcador(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai que es Espore", "palabras": []}
        self.mod.transcribir_segmento = lambda audio, *a, **k: {
            "texto": "Zerai qué es Spore",
            "palabras": [{"probabilidad": 0.9}, {"probabilidad": 0.95}]}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, ["qué es Spore"])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_intencion_simple_no_retranscribe(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        llamadas = []
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai hora", "palabras": []}

        def seg_falso(audio, *a, **k):
            llamadas.append(audio)
            return {"texto": "no debe usarse", "palabras": []}

        self.mod.transcribir_segmento = seg_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, ["hora"])
            self.assertEqual(llamadas, [])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_bargein_con_solo_wake_abre_ventana_sin_comando(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_curso = voice_output.texto_en_curso
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        voice_output.texto_en_curso = lambda: "Son las nueve de la noche y hace frío"
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai", "palabras": []}
        cmds = []
        estados = []
        listener = self.mod.WakeWordListener(
            on_comando=cmds.append, on_estado=lambda e, d="": estados.append(e))
        try:
            listener._activo = True
            listener._detenido = False
            listener._tts_activo = True
            voz = np.full(320, 0.3, dtype="float32")
            sil = np.zeros(320, dtype="float32")
            ahora = 1000.0
            for i in range(20):
                listener._procesar_frame(0.3, voz, ahora + i * 0.02)
            for i in range(40):
                listener._procesar_frame(0.0, sil, ahora + 0.4 + i * 0.02)
            self.assertEqual(detenidos, [True])
            self.assertEqual(cmds, [])
            self.assertTrue(listener._capturando_comando)
            self.assertIn("capturando", estados)
        finally:
            voice_output.detener_habla = original_detener
            voice_output.texto_en_curso = original_curso
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

    def test_clasificar_interrupcion(self):
        tts = "Son las nueve de la noche y hace mucho frío afuera"
        self.assertEqual(
            self.mod.clasificar_interrupcion("cállate zerai", tts), "stop")
        self.assertEqual(
            self.mod.clasificar_interrupcion("detente", tts), "stop")
        self.assertEqual(
            self.mod.clasificar_interrupcion("tetente", tts), "stop")
        self.assertEqual(
            self.mod.clasificar_interrupcion("zerai dime la hora", tts), "bargein")
        self.assertIsNone(
            self.mod.clasificar_interrupcion("y hace mucho frío", tts))
        self.assertIsNone(
            self.mod.clasificar_interrupcion("para", "para ti con todo mi cariño"))
        self.assertIsNone(
            self.mod.clasificar_interrupcion(
                "Sonas y este", "Son las nueve y cuarenta y nueve de la noche"))
        self.assertEqual(
            self.mod.clasificar_interrupcion(
                "y lo consideras un buen juego",
                "The Legend of Zelda es el juego de 1998"), "bargein")

    def test_interrupcion_detiene_tts_y_devuelve_mic(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_curso = voice_output.texto_en_curso
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        voice_output.texto_en_curso = lambda: "Son las nueve de la noche y hace frío"
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "cállate", "palabras": []}

        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._activo = True
            listener._detenido = False
            listener._tts_activo = True
            voz = np.full(320, 0.3, dtype="float32")
            sil = np.zeros(320, dtype="float32")
            ahora = 1000.0
            for i in range(20):
                listener._procesar_frame(0.3, voz, ahora + i * 0.02)
            for i in range(40):
                listener._procesar_frame(0.0, sil, ahora + 0.4 + i * 0.02)
            self.assertEqual(detenidos, [True])
            self.assertEqual(cmds, [])
            self.assertFalse(listener._tts_activo)
            self.assertEqual(listener._cooldown_hasta, 0.0)
        finally:
            voice_output.detener_habla = original_detener
            voice_output.texto_en_curso = original_curso
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

    def test_wake_durante_habla_abre_ventana_sin_mensaje(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_curso = voice_output.texto_en_curso
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        voice_output.texto_en_curso = lambda: "Son las nueve de la noche y hace frío"
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "Zerai dime la hora", "palabras": []}

        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._activo = True
            listener._detenido = False
            listener._tts_activo = True
            voz = np.full(320, 0.3, dtype="float32")
            sil = np.zeros(320, dtype="float32")
            ahora = 1000.0
            for i in range(20):
                listener._procesar_frame(0.3, voz, ahora + i * 0.02)
            for i in range(40):
                listener._procesar_frame(0.0, sil, ahora + 0.4 + i * 0.02)
            self.assertEqual(detenidos, [True])
            self.assertEqual(cmds, [])
            self.assertTrue(listener._capturando_comando)
        finally:
            voice_output.detener_habla = original_detener
            voice_output.texto_en_curso = original_curso
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

    def test_charla_durante_habla_se_ignora(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_curso = voice_output.texto_en_curso
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        voice_output.texto_en_curso = lambda: "Son las nueve de la noche y hace frío"
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "y lo consideras un buen juego", "palabras": []}

        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._activo = True
            listener._detenido = False
            listener._tts_activo = True
            voz = np.full(320, 0.3, dtype="float32")
            sil = np.zeros(320, dtype="float32")
            ahora = 1000.0
            for i in range(20):
                listener._procesar_frame(0.3, voz, ahora + i * 0.02)
            for i in range(40):
                listener._procesar_frame(0.0, sil, ahora + 0.4 + i * 0.02)
            self.assertEqual(detenidos, [])
            self.assertEqual(cmds, [])
            self.assertTrue(listener._tts_activo)
        finally:
            voice_output.detener_habla = original_detener
            voice_output.texto_en_curso = original_curso
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

    def test_voz_clara_con_confianza_baja_no_se_descarta(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")

        def transcribir_falso(audio, *args, **kwargs):
            return {"texto": "Zerai Ora",
                    "palabras": [{"probabilidad": 0.369}, {"probabilidad": 0.168}]}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            audio = np.zeros(16000, dtype="float32")
            audio[100] = 0.351
            listener._revisar_wake(audio)
            self.assertEqual(cmds, ["hora"])
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_banda_media_con_confianza_baja_se_descarta(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")

        def transcribir_falso(audio, *args, **kwargs):
            return {"texto": "Zerai Qué Que es Dime el otra",
                    "palabras": [{"probabilidad": 0.01}, {"probabilidad": 0.02}]}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            audio = np.zeros(16000, dtype="float32")
            audio[100] = 0.10
            listener._revisar_wake(audio)
            self.assertEqual(cmds, [])
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_aceptar_wake_reglas(self):
        mod = self.mod
        # Exacto (incluye foneticamente identico) siempre pasa.
        self.assertTrue(
            mod.aceptar_wake(
                {"ratio": 1.0, "indice": 3, "tokens_consumidos": 1}, [])[0])
        self.assertTrue(
            mod.aceptar_wake(
                {"ratio": 1.0, "indice": 0, "tokens_consumidos": 1}, [])[0])
        # Difuso al inicio con buena confianza pasa ("zera" bien dicho).
        self.assertTrue(
            mod.aceptar_wake(
                {"ratio": 0.889, "indice": 0, "tokens_consumidos": 1},
                [{"texto": "zera", "probabilidad": 0.8}])[0])
        # Difuso al inicio con poca confianza se descarta ("sera" inventado).
        self.assertFalse(
            mod.aceptar_wake(
                {"ratio": 0.889, "indice": 0, "tokens_consumidos": 1},
                [{"texto": "sera", "probabilidad": 0.2}])[0])
        # Difuso a mitad de frase se descarta aunque suene confiable.
        self.assertFalse(
            mod.aceptar_wake(
                {"ratio": 0.889, "indice": 4, "tokens_consumidos": 1},
                [{"texto": "sera", "probabilidad": 0.9}])[0])
        # Coincidencia limite lejos del inicio se descarta.
        self.assertFalse(
            mod.aceptar_wake(
                {"ratio": 0.75, "indice": 5, "tokens_consumidos": 2}, [])[0])

    def test_wake_difuso_mitad_frase_se_descarta(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")

        def transcribir_falso(audio, *args, **kwargs):
            toks = ["ya", "lo", "que", "instruccion", "sera", "hola",
                    "como", "estas"]
            probs = [0.6, 0.6, 0.6, 0.5, 0.2, 0.6, 0.6, 0.6]
            return {"texto": " ".join(toks),
                    "palabras": [{"texto": t, "probabilidad": p}
                                 for t, p in zip(toks, probs)]}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, [])
            self.assertFalse(listener._capturando_comando)
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_wake_exacto_se_acepta_aunque_haya_ruido(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")

        def transcribir_falso(audio, *args, **kwargs):
            return {"texto": "Zerai qué hora es", "palabras": []}

        original = self.mod.transcribir_wake
        self.mod.transcribir_wake = transcribir_falso
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, ["qué hora es"])
        finally:
            self.mod.transcribir_wake = original
            listener.detener()

    def test_wake_difuso_al_inicio_confiable_se_acepta(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        buenas = [{"texto": t, "probabilidad": p} for t, p in
                  [("sera", 0.8), ("abre", 0.7), ("la", 0.7),
                   ("calculadora", 0.75)]]
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "sera abre la calculadora", "palabras": buenas}
        self.mod.transcribir_segmento = lambda audio, *a, **k: {
            "texto": "sera abre la calculadora", "palabras": buenas}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, ["abre la calculadora"])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_segunda_etapa_sin_wake_confirmado_no_dispara(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        original_wake = self.mod.transcribir_wake
        original_seg = self.mod.transcribir_segmento
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "sera que es esporre",
            "palabras": [{"texto": t, "probabilidad": p} for t, p in
                         [("sera", 0.6), ("que", 0.5), ("es", 0.5),
                          ("esporre", 0.5)]]}
        self.mod.transcribir_segmento = lambda audio, *a, **k: {
            "texto": "qué es Spore",
            "palabras": [{"texto": t, "probabilidad": 0.9} for t in
                         ["qué", "es", "Spore"]]}
        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._revisar_wake(np.full(16000, 0.3, dtype="float32"))
            self.assertEqual(cmds, [])
        finally:
            self.mod.transcribir_wake = original_wake
            self.mod.transcribir_segmento = original_seg
            listener.detener()

    def test_nombre_difuso_dudoso_durante_habla_no_abre_ventana(self):
        try:
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("numpy no está instalado.")
        from services.voice import voice_output

        detenidos = []
        original_detener = voice_output.detener_habla
        original_curso = voice_output.texto_en_curso
        original_transcribir = self.mod.transcribir_wake
        voice_output.detener_habla = lambda: detenidos.append(True)
        voice_output.texto_en_curso = lambda: "Son las nueve de la noche y hace frío"
        self.mod.transcribir_wake = lambda audio, *a, **k: {
            "texto": "sera",
            "palabras": [{"texto": "sera", "probabilidad": 0.2}]}

        cmds = []
        listener = self.mod.WakeWordListener(on_comando=cmds.append)
        try:
            listener._activo = True
            listener._detenido = False
            listener._tts_activo = True
            voz = np.full(320, 0.3, dtype="float32")
            sil = np.zeros(320, dtype="float32")
            ahora = 1000.0
            for i in range(20):
                listener._procesar_frame(0.3, voz, ahora + i * 0.02)
            for i in range(40):
                listener._procesar_frame(0.0, sil, ahora + 0.4 + i * 0.02)
            self.assertEqual(detenidos, [])
            self.assertEqual(cmds, [])
            self.assertFalse(listener._capturando_comando)
            self.assertTrue(listener._tts_activo)
        finally:
            voice_output.detener_habla = original_detener
            voice_output.texto_en_curso = original_curso
            self.mod.transcribir_wake = original_transcribir
            listener.detener()

