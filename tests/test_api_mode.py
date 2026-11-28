import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class ConstantesAPITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.constantes", cls)

    def test_defaults_con_placeholder(self):
        self.assertIn("(pon tu api", self.mod._DEFAULTS["API_KEY"].lower())
        self.assertEqual(self.mod._DEFAULTS["API_BASE_URL"],
                         "https://api.deepseek.com/v1")

    def test_api_key_configurada(self):
        self.assertTrue(self.mod.api_key_configurada("sk-real"))
        self.assertFalse(self.mod.api_key_configurada(""))
        self.assertFalse(self.mod.api_key_configurada("(pon tu api aqui)"))

    def test_merge_agrega_faltantes_sin_pisar(self):
        mod = self.mod
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ruta = Path(tmp.name) / "config_modelos.json"
        ruta.write_text(
            json.dumps({"MODELO_CHAT": "mi-modelo", "API_KEY": "sk-mia"}),
            encoding="utf-8")

        old_path = mod._CONFIG_PATH
        mod._CONFIG_PATH = ruta
        self.addCleanup(lambda: setattr(mod, "_CONFIG_PATH", old_path))

        datos = mod._cargar_config_modelos()
        self.assertEqual(datos["MODELO_CHAT"], "mi-modelo")
        self.assertEqual(datos["API_KEY"], "sk-mia")
        self.assertIn("API_BASE_URL", datos)
        self.assertIn("API_MODEL_CODE", datos)

        guardado = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(guardado["API_KEY"], "sk-mia")
        self.assertEqual(guardado["MODELO_CHAT"], "mi-modelo")
        self.assertIn("API_MODEL_CHAT", guardado)


class ClienteAPITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.api_client", cls)

    def test_conversion_de_mensajes(self):
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
        mensajes = self.mod.convertir_mensajes([
            SystemMessage(content="sys"),
            HumanMessage(content="hola"),
            AIMessage(content="hey"),
        ])
        self.assertEqual([m["role"] for m in mensajes],
                         ["system", "user", "assistant"])
        self.assertEqual(mensajes[1]["content"], "hola")

    def test_conversion_vacia(self):
        mensajes = self.mod.convertir_mensajes([])
        self.assertEqual(mensajes, [{"role": "user", "content": ""}])

    def test_error_de_red(self):
        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")
        with patch.object(
                cliente._sesion, "post",
                side_effect=self.mod.requests.RequestException("boom")):
            with self.assertRaises(self.mod.ErrorAPI):
                cliente.invoke([])

    def test_respuesta_ok(self):
        class Respuesta:
            status_code = 200

            def json(self):
                return {"choices": [{"message": {"content": "hola"}}]}

        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")
        with patch.object(cliente._sesion, "post", return_value=Respuesta()):
            resultado = cliente.invoke([])
        self.assertEqual(resultado.content, "hola")

    def test_url_con_y_sin_v1(self):
        a = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://api.deepseek.com/v1", modelo="m")
        self.assertEqual(a._url(), "https://api.deepseek.com/v1/chat/completions")
        b = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1/chat/completions", modelo="m")
        self.assertEqual(b._url(), "https://x/v1/chat/completions")

    def test_razonamiento_flash_oficial_y_control_de_salida(self):
        cliente = self.mod.ClienteAPIOnline(
            "x", "https://api.deepseek.com/v1", "deepseek-flash", tools=[{"type": "function"}])
        conversacion = [{"role": "assistant", "content": "", "reasoning_content": "bloque del proveedor"},
                        {"role": "user", "content": "sigue"}]
        cuerpo = cliente._cuerpo(conversacion)
        self.assertEqual(cuerpo["thinking"], {"type": "enabled"})
        self.assertEqual(cuerpo["reasoning_effort"], "high")
        self.assertEqual(cuerpo["messages"][0]["reasoning_content"], "bloque del proveedor")
        recuperacion = cliente._cuerpo(conversacion, parametros_peticion={"thinking": {"type": "disabled"}})
        self.assertNotIn("reasoning_content", recuperacion["messages"][0])
        tercero = self.mod.ClienteAPIOnline("x", "https://api.example.org/v1", "deepseek-flash")
        self.assertNotIn("thinking", tercero._cuerpo(conversacion))

    def test_stream_reparte_fragmentos_y_devuelve_total(self):
        lineas = [
            'data: {"choices": [{"delta": {"content": "Hola"}}]}',
            "",
            'data: {"choices": [{"delta": {"content": " mundo"}}]}',
            "data: [DONE]",
        ]

        class RespuestaSSE:
            status_code = 200

            def iter_lines(self, decode_unicode=True):
                return iter(lineas)

            def close(self):
                pass

        vistos = {}

        def falso_post(url, headers=None, json=None, timeout=None,
                       stream=False):
            vistos["stream"] = stream
            vistos["json"] = json
            return RespuestaSSE()

        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")
        recibidos = []
        with patch.object(cliente._sesion, "post", side_effect=falso_post):
            total = cliente.stream([], recibidos.append)
        self.assertEqual(total, "Hola mundo")
        self.assertEqual(recibidos, ["Hola", " mundo"])
        self.assertTrue(vistos["stream"])
        self.assertTrue(vistos["json"]["stream"])

    def test_stream_error_http(self):
        class RespuestaMala:
            status_code = 401

            def json(self):
                return {"error": {"message": "nope"}}

            def iter_lines(self, decode_unicode=True):
                return iter([])

            def close(self):
                pass

        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")
        with patch.object(cliente._sesion, "post",
                          return_value=RespuestaMala()):
            with self.assertRaises(self.mod.ErrorAPI):
                cliente.stream([], lambda t: None)

    def test_stream_error_de_red(self):
        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")
        with patch.object(
                cliente._sesion, "post",
                side_effect=self.mod.requests.RequestException("boom")):
            with self.assertRaises(self.mod.ErrorAPI):
                cliente.stream([], lambda t: None)


class RuteoAPITests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.ai_agent", cls)
        cls.const = importar("model.constantes", cls)

    def setUp(self):
        # invocar_ia crea/actualiza sesiones: aislar el workspace para no
        # tocar la sesión real del usuario durante la suite.
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._patch_ws = patch("utils.workspace.ruta_base",
                               return_value=self._tmp.name)
        self._patch_ws.start()
        self.addCleanup(self._patch_ws.stop)
        self.addCleanup(self.mod.reiniciar_memoria)

    def test_rol_api_por_toggle(self):
        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"modo_api_chat": True,
                                        "modo_api_codigo": False}):
            self.assertEqual(
                self.mod._rol_api_para_modelo(self.const.MODELO_CHAT), "chat")
            self.assertIsNone(
                self.mod._rol_api_para_modelo(self.const.MODELO_CODIGO))

        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"modo_api_chat": False,
                                        "modo_api_codigo": True}):
            self.assertEqual(
                self.mod._rol_api_para_modelo(self.const.MODELO_CODIGO), "codigo")
            self.assertIsNone(
                self.mod._rol_api_para_modelo(self.const.MODELO_CHAT))

    def _config_api_valida(self):
        return {
            "api_key": "sk-real", "base_url": "https://x/v1",
            "modelo_chat": "m", "modelo_codigo": "m",
        }

    def test_modo_api_no_depende_de_sonda_de_internet(self):
        fake = type("LLM", (), {"invoke": lambda self, messages:
                              type("R", (), {"content": "Respuesta del servidor."})()})()
        with patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "_hay_internet", return_value=False), \
             patch.object(self.mod, "_obtener_llm", return_value=fake), \
             patch.object(self.mod, "obtener_config_api", return_value=self._config_api_valida()):
            respuesta = self.mod.invocar_ia("hola, cuéntame algo bonito")
        self.assertIn("Respuesta del servidor", respuesta)

    def test_modo_api_sin_key(self):
        api = self._config_api_valida()
        api["api_key"] = "(pon tu api aqui)"
        with patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "obtener_config_api", return_value=api):
            respuesta = self.mod.invocar_ia("hola, cuéntame algo bonito")
        self.assertTrue(respuesta.startswith("Configura tu API"))

    def test_clima_directo_sin_llm(self):
        llamadas = []

        def obtener_llm_falso(*_a, **_k):
            llamadas.append(1)
            return None

        real_config = self.mod.cargar_configuracion

        def config_sin_api_clima(*a, **k):
            c = dict(real_config(*a, **k))
            c["api_para_clima"] = False
            return c

        with patch.object(self.mod, "cargar_configuracion",
                          side_effect=config_sin_api_clima), \
             patch.object(self.mod, "obtener_clima_actual",
                          return_value="Clima actual: 20°C, despejado."), \
             patch.object(self.mod, "_obtener_llm", side_effect=obtener_llm_falso):
            respuesta = self.mod.invocar_ia("dime el clima")

        self.assertEqual(respuesta, "Clima actual: 20°C, despejado.")
        self.assertEqual(llamadas, [])

    def test_clima_directo_sin_datos(self):
        real_config = self.mod.cargar_configuracion

        def config_sin_api_clima(*a, **k):
            c = dict(real_config(*a, **k))
            c["api_para_clima"] = False
            return c

        with patch.object(self.mod, "cargar_configuracion",
                          side_effect=config_sin_api_clima), \
             patch.object(self.mod, "obtener_clima_actual", return_value=""):
            respuesta = self.mod.invocar_ia("dime el clima")

        self.assertEqual(respuesta, "No pude obtener el clima ahora mismo.")

    def test_obtener_llm_rutea_a_api_y_avisa(self):
        import contextlib
        import io

        api = self._config_api_valida()
        buffer = io.StringIO()
        with patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "obtener_config_api", return_value=api), \
             patch.object(self.mod, "_llm_cache", {}), \
             contextlib.redirect_stdout(buffer):
            cliente = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.5)

        self.assertIsInstance(cliente, self.mod.ClienteAPIOnline)
        self.assertIn("[API] Modo API -> chat", buffer.getvalue())

    def test_chat_tab_importa_guardar_configuracion(self):
        chat_tab = importar("view.tabs.chat_tab", self)
        self.assertTrue(
            callable(getattr(chat_tab, "guardar_configuracion", None)))

    def test_descargar_modelo_local_existe(self):
        self.assertTrue(callable(self.mod.descargar_modelo_local))

    def _capturar_llm(self, consulta, *, api_activo=True, rol_api="chat",
                      contexto_web=None, respuesta_llm="ok"):
        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = respuesta_llm

                return R()

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = api_activo
            return c

        parches = [
            patch.object(self.mod, "cargar_configuracion", side_effect=cfg),
            patch.object(self.mod, "_rol_api_para_modelo",
                         return_value=(rol_api if api_activo else None)),
            patch.object(self.mod, "_hay_internet", return_value=True),
            patch.object(self.mod, "obtener_config_api",
                         return_value=self._config_api_valida()),
            patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()),
        ]
        if contexto_web is not None:
            parches.append(patch.object(
                self.mod, "obtener_contexto_factual", return_value=contexto_web))

        for p in parches:
            p.start()
        try:
            respuesta = self.mod.invocar_ia(consulta, de_voz=True)
        finally:
            for p in parches:
                p.stop()
        return capturado.get("texto", ""), respuesta

    def test_receta_con_api_la_genera_la_api(self):
        with patch.object(self.mod, "obtener_receta_estructurada") as receta_mock, \
             patch.object(self.mod, "obtener_chiste") as chiste_mock:
            texto, _ = self._capturar_llm("dame una receta de pastel de chocolate")
        self.assertFalse(receta_mock.called)
        self.assertIn("dame una receta de pastel de chocolate", texto)

    def test_chiste_con_api_lo_cuenta_la_api(self):
        with patch.object(self.mod, "obtener_chiste") as chiste_mock:
            texto, _ = self._capturar_llm("cuéntame un chiste")
        self.assertFalse(chiste_mock.called)
        self.assertIn("cuéntame un chiste", texto)

    def test_chat_creativo_conserva_contexto_de_la_conversacion(self):
        from langchain_core.messages import HumanMessage as HM, AIMessage as AM
        self.mod.reiniciar_memoria()
        with self.mod._historial_lock:
            self.mod._historial_chat.append(HM(content="¿qué es Lilligant?"))
            self.mod._historial_chat.append(AM(content="Lilligant es un Pokémon de tipo Planta."))
        try:
            texto, _ = self._capturar_llm("cuéntame un chiste")
            self.assertIn("Lilligant", texto)
            self.assertIn("cuéntame un chiste", texto)
        finally:
            self.mod.reiniciar_memoria()

    def test_chiste_con_api_no_se_corta_el_remate(self):
        chiste = (
            "Un hombre va al médico y le dice: doctor, tengo una noticia buena y una mala. "
            "El médico le responde: dígame la buena. El médico: me llamo Juan. "
            "El hombre: ¿y la mala? El médico: soy malísimo poniendo nombres. "
            "Moraleja: nunca confíes en un doctor con sentido del humor."
        )
        _, respuesta = self._capturar_llm("cuéntame un chiste", respuesta_llm=chiste)
        self.assertEqual(respuesta, chiste)

    def test_gate_no_pide_repetir_con_api(self):
        _, respuesta = self._capturar_llm("ahí cuánta muchis de")
        self.assertEqual(respuesta, "ok")

    def _capturar_llm_busqueda(self, consulta, contexto_web="Star Wars Galaxies fue un MMO de 2003."):
        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                return R()

            def stream(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                yield R()

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()), \
             patch.object(
                 self.mod, "obtener_contexto_factual",
                 return_value=contexto_web
             ) as busqueda_mock:
            self.mod.invocar_ia(consulta, de_voz=True)
        return busqueda_mock, capturado.get("texto", "")

    def test_pregunta_simple_api_no_busca(self):
        busqueda, texto = self._capturar_llm_busqueda("¿qué es Spore?")
        self.assertFalse(busqueda.called)
        self.assertNotIn("INFORMACIÓN DE INTERNET", texto)

    def test_pregunta_simple_cotidiana_no_busca(self):
        busqueda, _ = self._capturar_llm_busqueda("qué es por el juego de galaxia")
        self.assertFalse(busqueda.called)

    def test_pide_busqueda_explicita(self):
        self.assertTrue(
            self.mod._pide_busqueda_explicita("qué es spore en internet"))
        self.assertTrue(
            self.mod._pide_busqueda_explicita("cuál es el precio del dólar hoy"))
        self.assertFalse(self.mod._pide_busqueda_explicita("qué es spore"))

    def test_pregunta_larga_api_si_busca(self):
        busqueda, _ = self._capturar_llm_busqueda(
            "cuéntame cuándo nació Kerygma Flores y en dónde estudió "
            "actuación profesional y doblaje")
        self.assertTrue(busqueda.called)

    def test_web_api_alta_relevancia_inyecta_con_libertad(self):
        busqueda, texto = self._capturar_llm_busqueda(
            "cuéntame cuándo nació Kerygma Flores y en dónde estudió "
            "actuación profesional y doblaje",
            contexto_web="Kerygma Flores nació en México y estudió actuación "
                         "profesional y doblaje.")
        self.assertTrue(busqueda.called)
        self.assertIn("referencia opcional", texto)
        self.assertIn("LIBERTAD", texto)

    def test_web_api_baja_relevancia_no_inyecta(self):
        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                return R()

            def stream(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                yield R()

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()), \
             patch.object(
                 self.mod, "obtener_contexto_factual",
                 return_value="El clima en Torreón es caluroso durante el verano."
             ) as busqueda_mock:
            self.mod.invocar_ia(
                "cuéntame cuándo nació Kerygma Flores y en dónde estudió "
                "actuación profesional y doblaje", de_voz=True)

        self.assertTrue(busqueda_mock.called)
        self.assertIn("no dio datos claros", capturado["texto"])

    def test_corrector_genero_no_toca_api(self):
        clase_respuesta = type("R", (), {"content": "Espero que mejor que el mío."})
        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "_obtener_llm", return_value=cliente), \
             patch.object(cliente, "invoke", return_value=clase_respuesta()), \
             patch.object(self.mod, "corregir_genero") as genero_mock:
            respuesta = self.mod.invocar_ia("hola, ¿cómo estás?")

        self.assertFalse(genero_mock.called)
        self.assertIn("Espero que mejor", respuesta)

    def test_corrector_genero_si_aplica_a_local(self):
        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, _mensajes):
                return type("R", (), {"content": "Espero que mejor que el mío."})()

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = False
            c["corregir_gramatica"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value=None), \
             patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()), \
             patch.object(self.mod, "corregir_genero",
                          side_effect=lambda t, *a, **k: t) as genero_mock:
            self.mod.invocar_ia("hola, ¿cómo estás?")

        self.assertTrue(genero_mock.called)

    def test_invocar_con_stream_local_acumula_fragmentos(self):
        class Trozo:
            def __init__(self, content):
                self.content = content

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def stream(self, mensajes):
                yield Trozo("Hola")
                yield Trozo("")
                yield Trozo(None)
                yield Trozo(" mundo")

        recibidos = []
        total = self.mod._invocar_con_stream(
            LLMFalso(), ["m"], recibidos.append)
        self.assertEqual(total, "Hola mundo")
        self.assertEqual(recibidos, ["Hola", " mundo"])

    def test_invocar_con_stream_sin_callback_usa_invoke(self):
        class Resultado:
            content = "hola"

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                return Resultado()

            def stream(self, mensajes):
                raise AssertionError("sin on_token no debe streamear")

        self.assertEqual(
            self.mod._invocar_con_stream(LLMFalso(), ["m"]), "hola")

    def test_invocar_ia_emite_tokens_en_streaming(self):
        self.mod.reiniciar_memoria()

        class Trozo:
            def __init__(self, content):
                self.content = content

        class LLMFalsoStream:
            def stream(self, mensajes):
                yield Trozo("Hola")
                yield Trozo(" mundo")

            def invoke(self, mensajes):
                raise AssertionError("con on_token debe streamear")

        real_config = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real_config(*a, **k))
            c["modo_api_chat"] = False
            return c

        emitidos = []
        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value=None), \
             patch.object(self.mod, "_obtener_llm",
                          return_value=LLMFalsoStream()), \
             patch.object(self.mod, "corregir_genero",
                          side_effect=lambda t, *a, **k: t):
            respuesta = self.mod.invocar_ia(
                "hola, ¿cómo estás?", on_token=emitidos.append)
        # El contrato ahora es snapshot: cada emisión es el texto visible
        # completo, no un fragmento suelto.
        self.assertEqual(emitidos, ["Hola", "Hola mundo"])
        self.assertIn("Hola", respuesta)

    def test_invocar_ia_acepta_on_token_en_ruta_directa(self):
        recibidos = []
        respuesta = self.mod.invocar_ia(
            "hora", de_voz=True, on_token=recibidos.append)
        self.assertIn("Son las", respuesta)
        self.assertEqual(recibidos, [])

    def _corrector_chat(self, **over):
        base = dict(
            nombre_ia="Zerai", nombre_usuario="Ana", tono="neutral",
            mensaje_usuario="hola", api=False, max_oraciones=2,
            sin_tope=False, cabecera="", prefill="",
            sexo_ia="Femenino", sexo_usuario="Masculino", msg_exito="",
        )
        base.update(over)
        return self.mod.CorrectorProgresivo(**base)

    def test_corrector_progresivo_quita_frase_prohibida(self):
        c = self._corrector_chat()
        ultimo = None
        for ch in ["Ho", "la, ", "¿cómo ", "est", "ás? ", "Todo ", "bien."]:
            s = c.alimentar(ch)
            if s is not None:
                ultimo = s
        self.assertIsNotNone(ultimo)
        self.assertNotIn("cómo estás", ultimo.lower())
        self.assertIn("Todo bien", ultimo)

    def test_corrector_progresivo_tope_oraciones(self):
        c = self._corrector_chat(max_oraciones=2)
        ultimo = None
        for ch in ["Uno. ", "Dos. ", "Tres. ", "Cuatro. "]:
            s = c.alimentar(ch)
            if s is not None:
                ultimo = s
        self.assertIn("Uno.", ultimo)
        self.assertIn("Dos.", ultimo)
        self.assertNotIn("Tres", ultimo)
        self.assertNotIn("Cuatro", ultimo)

    def test_corrector_progresivo_converge_con_pipeline_final(self):
        texto = "Claro que sí. Aquí tienes la información que pediste."
        c = self._corrector_chat(mensaje_usuario="dime algo", sin_tope=True)
        for i in range(0, len(texto), 3):
            c.alimentar(texto[i:i + 3])
        vivo = c.finalizar()
        final = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "Ana", "neutral", "dime algo", max_oraciones=2)
        self.assertEqual(vivo, final)

    def test_corrector_progresivo_cabecera_exito(self):
        c = self._corrector_chat(
            cabecera="¡Listo, tarea completada!", sin_tope=True)
        s = c.alimentar("Hecho. ")
        self.assertTrue(s.startswith("¡Listo, tarea completada!"))
        self.assertIn("Hecho.", s)

    def test_prompt_tecnico_api_incluye_personalidad(self):
        from unittest.mock import patch
        comun = dict(
            nombre="Zerai", nombre_usuario="Ana",
            personalidad="Soy dulce pero rigurosa.", memoria_texto="",
            es_tecnico=True, tono="tierno",
        )
        con_api = self.mod._construir_instruccion_sistema(es_api=True, **comun)
        sin_api = self.mod._construir_instruccion_sistema(es_api=False, **comun)
        self.assertIn("Soy dulce pero rigurosa.", con_api)
        self.assertIn("tierno", con_api)
        self.assertNotIn("Soy dulce pero rigurosa.", sin_api)

    def test_contexto_tecnico_api_incluye_historial(self):
        from unittest.mock import patch
        from langchain_core.messages import HumanMessage, AIMessage

        self.mod.reiniciar_memoria()
        with self.mod._historial_lock:
            self.mod._historial_tecnico.append(
                HumanMessage(content="turno previo del usuario"))
            self.mod._historial_tecnico.append(
                AIMessage(content="respuesta previa de la ia"))

        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)
                return type("R", (), {"content": "ok"})()

            def stream(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)
                yield type("R", (), {"content": "ok"})()

        real = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real(*a, **k))
            c["modo_api_codigo"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo",
                          return_value="codigo"), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "verificar_codigo", return_value=""), \
             patch.object(self.mod, "_obtener_llm",
                          return_value=LLMFalso()):
            self.mod.invocar_ia("sigue con el codigo", modo_codigo=True)

        self.assertIn("turno previo del usuario", capturado.get("texto", ""))
        self.assertIn("respuesta previa de la ia", capturado.get("texto", ""))

    def test_cache_api_cambia_al_cambiar_key(self):
        self.mod.invalidar_cache_llm()
        base = self._config_api_valida()
        with patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"):
            with patch.object(self.mod, "obtener_config_api",
                              return_value=dict(base, api_key="sk-uno")):
                c1 = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.7)
            with patch.object(self.mod, "obtener_config_api",
                              return_value=dict(base, api_key="sk-dos")):
                c2 = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.7)
        self.assertIsNot(c1, c2)
        self.assertEqual(c1.api_key, "sk-uno")
        self.assertEqual(c2.api_key, "sk-dos")

    def test_invalidar_cache_api(self):
        self.mod.invalidar_cache_llm()
        base = self._config_api_valida()
        with patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "obtener_config_api", return_value=base):
            c1 = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.7)
            c2 = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.7)
            self.assertIs(c1, c2)
            self.mod.invalidar_cache_llm()
            c3 = self.mod._obtener_llm(self.const.MODELO_CHAT, 0.7)
        self.assertIsNot(c1, c3)

    def test_contexto_tecnico_local_incluye_historial(self):
        # El modelo local YA recibe contexto de turnos técnicos anteriores
        # (presupuestado por tamaño): antes iba en limpio y olvidaba todo.
        from unittest.mock import patch
        from langchain_core.messages import HumanMessage, AIMessage

        self.mod.reiniciar_memoria()
        with self.mod._historial_lock:
            self.mod._historial_tecnico.append(
                HumanMessage(content="turno previo del usuario"))
            self.mod._historial_tecnico.append(
                AIMessage(content="respuesta previa de la ia"))

        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)
                return type("R", (), {"content": "ok"})()

            def stream(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)
                yield type("R", (), {"content": "ok"})()

        real = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real(*a, **k))
            c["modo_api_codigo"] = False
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value=None), \
             patch.object(self.mod, "verificar_codigo", return_value=""), \
             patch.object(self.mod, "_obtener_llm",
                           return_value=LLMFalso()):
            self.mod.invocar_ia("sigue con el codigo", modo_codigo=True)

        self.assertIn("turno previo del usuario", capturado.get("texto", ""))
        self.assertIn("respuesta previa de la ia", capturado.get("texto", ""))

    def test_recortar_historial_por_tokens(self):
        from langchain_core.messages import HumanMessage, AIMessage
        msgs = [HumanMessage(content="a" * 100), AIMessage(content="b" * 100),
                HumanMessage(content="c" * 100), AIMessage(content="d" * 100)]
        # presupuesto para ~2 mensajes: conserva los últimos y no empieza en AI
        recorte = self.mod._recortar_historial_por_tokens(msgs, 250)
        self.assertTrue(recorte)
        self.assertNotIsInstance(recorte[0], AIMessage)
        self.assertEqual(recorte[-1].content, "d" * 100)
        # presupuesto enorme: entran todos (máx 12)
        completo = self.mod._recortar_historial_por_tokens(msgs, 10_000)
        self.assertEqual(len(completo), 4)

    def test_limpiador_api_conserva_parentesis(self):
        texto = "Claro (esto es una prueba) y sigue."
        self.assertIn("(esto es una prueba)",
                      self.mod._limpiar_respuesta_chat(
                          texto, "Zerai", "GalindG", "neutral", "hola", api=True))
        self.assertNotIn("(esto es una prueba)",
                         self.mod._limpiar_respuesta_chat(
                             texto, "Zerai", "GalindG", "neutral", "hola"))

    def test_es_pregunta_explicativa(self):
        for caso in ("qué es Spore", "quién es Peña Nieto", "por qué el cielo es azul",
                     "cómo funciona un motor", "cuál es la capital de Francia"):
            with self.subTest(caso=caso):
                self.assertTrue(self.mod._es_pregunta_explicativa(caso))
        for caso in ("hola cómo estás", "cuéntame un chiste", "qué hora es",
                     "dime el clima"):
            with self.subTest(caso=caso):
                self.assertFalse(self.mod._es_pregunta_explicativa(caso))

    def _prompt_con_config(self, consulta, api=True, vocab=None):
        capturado = {}

        class LLMFalso:
            num_ctx = 32768
            max_tokens = 400
            def invoke(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                return R()

            def stream(self, mensajes):
                capturado["texto"] = "\n".join(
                    getattr(m, "content", "") for m in mensajes)

                class R:
                    content = "ok"

                yield R()

        real = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real(*a, **k))
            c["modo_api_chat"] = api
            if vocab is not None:
                c["vocabulario_extra"] = list(vocab)
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo",
                          return_value=("chat" if api else None)), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()), \
             patch.object(self.mod, "obtener_contexto_factual", return_value=""):
            self.mod.reiniciar_memoria()
            self.mod.invocar_ia(consulta, de_voz=True)
        return capturado.get("texto", "")

    def test_api_prompt_descifra_dictado_sin_vocabulario(self):
        texto = self._prompt_con_config(
            "¿qué es esporre el juego de galaxias?", api=True,
            vocab=["Spore", "Lilligant"])
        self.assertIn("¿qué es esporre el juego de galaxias?", texto)
        self.assertNotIn("TÉRMINOS QUE EL USUARIO SUELE USAR", texto)

    def test_local_prompt_sin_reglas_api(self):
        texto = self._prompt_con_config("hola, ¿cómo estás?", api=False)
        self.assertNotIn("ENTENDER EL DICTADO", texto)
        self.assertNotIn("PREGUNTAS EXPLICATIVAS", texto)
        self.assertNotIn("[TÉRMINOS QUE EL USUARIO SUELE USAR]", texto)

    def test_limpiador_api_explicativo_largo(self):
        texto = " ".join(f"Oración número {i} de prueba." for i in range(1, 11))
        salida = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "GalindG", "neutral", "qué es Spore",
            api=True, max_oraciones=12)
        self.assertIn("Oración número 10", salida)

    def test_forzar_brevedad_sin_tope_no_corta(self):
        texto = "Hablamos de el Zelda y Dices Spore, " + ("palabra " * 80) + "final."
        sin_tope = self.mod._forzar_brevedad(
            texto, maximo_oraciones=12, maximo_caracteres=None)
        self.assertTrue(sin_tope.endswith("final."))
        self.assertNotIn("...", sin_tope)

        con_tope = self.mod._forzar_brevedad(
            texto, maximo_oraciones=12, maximo_caracteres=350)
        self.assertTrue(con_tope.endswith("..."))

    def test_limpiador_api_simple_si_recorta(self):
        texto = "Hablamos de el Zelda Dices Spore " + ("palabra " * 80) + "final."
        con_tope = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "GalindG", "neutral", "hola",
            api=True, max_oraciones=3)
        self.assertTrue(con_tope.endswith("..."))

    def test_api_explicativa_no_se_corta(self):
        cola = "Y cierra con la Trifuerza y Ganondorf."
        relleno = ("Este es un relleno de detalle bastante largo para superar "
                   "el limite de caracteres. ")
        contenido = "Dices Spore y el Zelda. " + (relleno * 8) + cola
        clase_respuesta = type("R", (), {"content": contenido})
        cliente = self.mod.ClienteAPIOnline(
            api_key="x", base_url="https://x/v1", modelo="m")

        real = self.mod.cargar_configuracion

        def cfg(*a, **k):
            c = dict(real(*a, **k))
            c["modo_api_chat"] = True
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg), \
             patch.object(self.mod, "_rol_api_para_modelo", return_value="chat"), \
             patch.object(self.mod, "_hay_internet", return_value=True), \
             patch.object(self.mod, "obtener_config_api",
                          return_value=self._config_api_valida()), \
             patch.object(self.mod, "_obtener_llm", return_value=cliente), \
             patch.object(cliente, "invoke", return_value=clase_respuesta()), \
             patch.object(self.mod, "obtener_contexto_factual", return_value=""):
            self.mod.reiniciar_memoria()
            salida = self.mod.invocar_ia("¿qué es Spore?", de_voz=False)

        self.assertIn("Ganondorf", salida)
        self.assertNotIn("...", salida)

    def test_ventana_api_acotada(self):
        from langchain_core.messages import HumanMessage as HM, AIMessage as AM

        self.assertEqual(self.mod._VENTANA_OBJETIVO_API, 40)
        historial = []
        for i in range(30):
            historial.append(HM(content=f"usuario {i}"))
            historial.append(AM(content=f"asistente {i}"))
        with patch.object(self.mod, "_api_chat_activo", return_value=True):
            self.mod._gestionar_ventana_deslizante(historial)
        self.assertEqual(len(historial), self.mod._RECIENTES_API)
