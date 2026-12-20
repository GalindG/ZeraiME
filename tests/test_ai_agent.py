from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class AIAgentPureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.ai_agent", cls)

    def test_tiene_tema_definido(self):
        self.assertFalse(self.mod._tiene_tema_definido("pero dime qué es"))
        self.assertFalse(self.mod._tiene_tema_definido("y ahora qué"))
        self.assertFalse(self.mod._tiene_tema_definido("dime"))
        self.assertTrue(self.mod._tiene_tema_definido("qué es Spore"))
        self.assertTrue(self.mod._tiene_tema_definido(
            "qué es The Legend of Zelda Ocarina Of Time"))

    def test_saludo_no_usa_historial_ni_herramientas(self):
        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"_interaccion": "chat",
                                        "programas": {}}), \
                patch.object(self.mod, "_clasificar_charla",
                             return_value=True), \
                patch.object(self.mod, "_invocar_modo_explicito",
                             return_value="Hola") as modo:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Hola hermosa, como estas?")
        self.assertEqual(respuesta, "Hola")
        self.assertFalse(modo.call_args.kwargs["permitir_tools"])
        self.assertFalse(modo.call_args.kwargs["usar_historial"])

    def test_clasificador_semantico_usa_el_modelo_sin_herramientas(self):
        class Resultado:
            def __init__(self, texto):
                self.texto = texto
            def __str__(self):
                return self.texto

        with patch.object(self.mod, "_obtener_llm", return_value=object()), \
                patch.object(self.mod, "_invocar_con_stream",
                             return_value=Resultado('{"tipo":"charla"}')) as stream:
            self.assertTrue(self.mod._clasificar_charla("Hola, ?c?mo est?s?"))
        mensajes = stream.call_args.args[1]
        self.assertIn("Clasifica", mensajes[0].content)
        self.assertNotIn("herramientas", mensajes[1].content.lower())

    def test_roleplay_fuerza_chat_sin_herramientas(self):
        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"_interaccion": "chat",
                                        "roleplay_activo": True,
                                        "programas": {}}), \
                patch.object(self.mod, "_invocar_modo_explicito",
                             return_value="Roleplay") as modo:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Hola, hazme un PDF de prueba")
        self.assertEqual(respuesta, "Roleplay")
        self.assertEqual(modo.call_args.args[0], "chat")
        self.assertFalse(modo.call_args.kwargs["permitir_tools"])
        self.assertTrue(modo.call_args.kwargs["usar_historial"])

    def test_marca_gesto_se_oculta_aunque_no_haya_salto(self):
        for texto in ("[gesto:saludar] Hola.",
                      "[gesto:saludar]\nHola.",
                      "[GESTO:MOLESTA]Hola.",
                      "  [gesto:saludar] Hola."):
            with self.subTest(texto=texto):
                self.assertEqual(
                    self.mod._PATRON_MARCA_GESTO.sub("", texto, count=1), "Hola.",
                )

    def test_info_aprendida_ignora_frases_sin_tema(self):
        web = importar("services.web_search", self)
        datos = {
            "pero dime": "«Dime qué te pasó» es un tema de Wisin & Yandel.",
            "spore": "Spore es un videojuego de simulación de vida.",
        }
        with patch.object(web, "_cargar_info_aprendida", return_value=dict(datos)):
            self.assertEqual(web._buscar_en_info_aprendida("pero dime qué es"), "")
            self.assertIn("Spore", web._buscar_en_info_aprendida("spore"))

    def test_quitar_etiqueta_voz(self):
        casos = [
            (
                "Hola mundo *(Estás hablando con Galin)*",
                "Hola mundo",
            ),
            (
                "Hola mundo *(Quien te habla NO es Galin)*",
                "Hola mundo",
            ),
            (
                "Hola mundo",
                "Hola mundo",
            ),
        ]

        for mensaje, esperado in casos:
            with self.subTest(mensaje=mensaje):
                resultado = self.mod._quitar_etiqueta_voz(mensaje)
                self.assertEqual(resultado, esperado)

    def test_quitar_saludo_vocativo(self):
        self.assertEqual(
            self.mod._quitar_saludo_vocativo(
                "Hola Zerai, ¿qué haces?",
                "Zerai",
            ),
            "¿qué haces?",
        )

        self.assertEqual(
            self.mod._quitar_saludo_vocativo(
                "Zerai, hola",
                "Zerai",
            ),
            "hola",
        )

    def test_consulta_ubicacion(self):
        self.assertTrue(
            self.mod._es_consulta_ubicacion(
                "¿Dónde estoy?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_ubicacion(
                "¿Qué es Python?"
            )
        )

    def test_consulta_hora_directa(self):
        for caso in ("hora", "horas", "zerai hora", "dime la hora",
                     "qué hora es", "hora por favor", "ora",
                     "y hora", "zerai y hora", "y la hora"):
            with self.subTest(caso=caso):
                self.assertTrue(self.mod._es_consulta_hora_directa(caso))

        for caso in ("es hora de dormir", "hora de dormir",
                     "a esta hora trabajo", "cuéntame un chiste",
                     "abre la calculadora ahora", "y", "será y"):
            with self.subTest(caso=caso):
                self.assertFalse(self.mod._es_consulta_hora_directa(caso))

    def test_multi_intencion_detecta_y_acota(self):
        self.assertEqual(
            self.mod._intenciones_directas_presentes("hora y clima"),
            ["hora", "clima"])
        self.assertEqual(
            self.mod._intenciones_directas_presentes("hora hora clima hora clima"),
            ["hora", "clima"])
        self.assertEqual(
            self.mod._intenciones_directas_presentes("dime la hora"),
            ["hora"])
        self.assertTrue(self.mod._es_mensaje_solo_intenciones("hora y clima"))
        self.assertTrue(
            self.mod._es_mensaje_solo_intenciones("hora hora clima hora clima"))
        self.assertFalse(self.mod._es_mensaje_solo_intenciones(
            "recuerda que a esta hora cambia el clima"))

    def test_invocar_ia_multi_devuelve_ambas_respuestas(self):
        original = self.mod.obtener_clima_actual
        self.mod.obtener_clima_actual = lambda: "Clima actual en Prueba: 20°C, soleado."
        try:
            for caso in ("hora y clima", "hora hora clima hora clima",
                         "dime la hora y el clima"):
                with self.subTest(caso=caso):
                    respuesta = self.mod.invocar_ia(caso)
                    self.assertIn("Son las", respuesta)
                    self.assertIn("Clima actual en Prueba", respuesta)
        finally:
            self.mod.obtener_clima_actual = original

    def test_consulta_fecha_directa(self):
        for caso in ("fecha", "zerai fecha", "fecha de hoy", "qué fecha es hoy",
                     "y fecha", "zerai y fecha"):
            with self.subTest(caso=caso):
                self.assertTrue(self.mod._es_consulta_fecha_directa(caso))

        for caso in ("fecha de nacimiento de mi abuela paterna",
                     "es hora de dormir", "y"):
            with self.subTest(caso=caso):
                self.assertFalse(self.mod._es_consulta_fecha_directa(caso))

    def test_es_peticion_investigacion_texto(self):
        positivos = (
            "hazme una investigación sobre el queso",
            "investiga a fondo la historia del queso",
            "quiero que investigues sobre el clima de Marte",
            "haz una investigación profunda",
            "investigación sobre el queso",
            "profundiza en la historia de la imprenta",
            "indaga sobre los mayas",
        )
        for caso in positivos:
            with self.subTest(caso=caso):
                self.assertTrue(self.mod.es_peticion_investigacion_texto(caso))

        negativos = (
            "qué es la investigación científica",
            "dime el clima",
            "cuéntame un chiste",
            "investigación",
            "",
        )
        for caso in negativos:
            with self.subTest(caso=caso):
                self.assertFalse(self.mod.es_peticion_investigacion_texto(caso))

    def test_recortar_cola_trunca(self):
        truncado = (
            "El queso es un producto lácteo muy consumido en todo el mundo y "
            "tiene una historia larga y variada. Su elaboración cambió con los "
            "siglos y las regiones, como en "
        )
        self.assertNotIn("como en", self.mod._recortar_cola_trunca(truncado))

        colon = (
            "El clima en Torreón es agradable durante casi todo el año y la "
            "gente suele salir por las tardes a caminar por la ciudad. "
            "Ahora mismo el reporte del clima indica exactamente lo siguiente:"
        )
        self.assertTrue(self.mod._recortar_cola_trunca(colon).endswith("ciudad."))

        completo = (
            "El queso es un producto lácteo muy consumido en todo el mundo y "
            "tiene una historia larga. Su elaboración cambió con los siglos."
        )
        self.assertEqual(self.mod._recortar_cola_trunca(completo), completo)

        con_codigo = truncado + "```\nprint(1)\n```"
        self.assertEqual(self.mod._recortar_cola_trunca(con_codigo), con_codigo)

        corto = "Hola, ¿cómo estás?"
        self.assertEqual(self.mod._recortar_cola_trunca(corto), corto)

    def test_limpiar_respuesta_aplica_recorte_de_cola(self):
        truncado = (
            "El queso es un producto lácteo muy consumido en todo el mundo y "
            "tiene una historia larga y variada. Su elaboración cambió con los "
            "siglos y las regiones, como en "
        )
        salida = self.mod._limpiar_respuesta_chat(
            truncado, "Zerai", "Usuario", "neutral",
            "explícame el queso paso a paso")
        self.assertNotIn("como en", salida)

    def test_chat_max_tokens_corto_suficiente(self):
        self.assertGreaterEqual(self.mod.CHAT_MAX_TOKENS_CORTO, 120)

    def test_mensaje_poco_claro(self):
        claros = (
            "dime el clima",
            "hora",
            "qué es el spot?",
            "cuéntame un chiste",
            "muy bien",
            "explícame brevemente por qué el cielo es azul",
            "me llamo galin g",
            "qué es lilligant de pokemon",
            "¿qué es esporre?",
        )
        for caso in claros:
            with self.subTest(caso=caso):
                self.assertFalse(self.mod._mensaje_poco_claro(caso))

        raros = (
            "ahí cuánta muchis de",
            "y",
            "dime sobre de",
        )
        for caso in raros:
            with self.subTest(caso=caso):
                self.assertTrue(self.mod._mensaje_poco_claro(caso))

    def test_ventana_historial_api_mas_amplia(self):
        from langchain_core.messages import HumanMessage as HM, AIMessage as AM

        def _historial(n_turnos=10):
            h = []
            for i in range(n_turnos):
                h.append(HM(content=f"usuario {i}"))
                h.append(AM(content=f"asistente {i}"))
            return h

        historial_api = _historial()
        with patch.object(self.mod, "_api_chat_activo", return_value=True):
            self.mod._gestionar_ventana_deslizante(historial_api)
        self.assertEqual(len(historial_api), 20)

        historial_local = _historial()
        with patch.object(self.mod, "_api_chat_activo", return_value=False):
            self.mod._gestionar_ventana_deslizante(historial_local)
        self.assertLess(len(historial_local), 20)

    def test_brevedad_api_permite_mas_oraciones(self):
        texto = "Uno. Dos. Tres. Cuatro. Cinco."
        corto = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "GalindG", "neutral", "dime algo")
        largo = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "GalindG", "neutral", "dime algo", max_oraciones=4)
        self.assertNotIn("Tres", corto)
        self.assertIn("Cuatro", largo)
        self.assertNotIn("Cinco", largo)

    def test_gate_voz_pide_repetir(self):
        real = self.mod.cargar_configuracion

        def cfg_local(*a, **k):
            c = dict(real(*a, **k))
            c["modo_api_chat"] = False
            return c

        with patch.object(self.mod, "cargar_configuracion", side_effect=cfg_local):
            respuesta = self.mod.invocar_ia("ahí cuánta muchis de", de_voz=True)
        self.assertEqual(
            respuesta, "No te entendí bien, ¿me lo repites por favor?")

    def test_gate_voz_no_bloquea_herramientas(self):
        respuesta = self.mod.invocar_ia("hora", de_voz=True)
        self.assertIn("Son las", respuesta)

    def test_relevancia_contexto(self):
        consulta = "qué es the legend of zelda o karina of time"
        contexto = ("Kerygma Flores es una actriz de doblaje mexicana reconocida por "
                    "poner la voz de Urbosa en The Legend of Zelda: Breath of the Wild.")
        media = self.mod._relevancia_contexto(consulta, contexto)
        self.assertGreater(media, 0.3)
        self.assertLess(media, 0.7)

        self.assertEqual(
            self.mod._relevancia_contexto(
                "quién es Kerygma Flores",
                "Kerygma Flores es una actriz de doblaje y locutora mexicana."),
            1.0)
        self.assertEqual(
            self.mod._relevancia_contexto(
                "cuál es la capital de Francia",
                "El clima actual en Torreón: 28°C, despejado."),
            0.0)

    def _capturar_prompt(self, consulta: str, contexto_web: str,
                         rol_api=None, internet: bool = True) -> str:
        capturado = {}

        class LLMFalso:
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

        with patch.object(self.mod, "_rol_api_para_modelo", return_value=rol_api), \
             patch.object(self.mod, "obtener_config_api", return_value={
                 "api_key": "clave-ficticia", "base_url": "https://example.invalid/v1",
                 "modelo_chat": "chat", "modelo_codigo": "codigo"}), \
             patch.object(self.mod, "_hay_internet", return_value=internet), \
             patch.object(self.mod, "obtener_contexto_factual",
                          return_value=contexto_web), \
             patch.object(self.mod, "_obtener_llm", return_value=LLMFalso()):
            self.mod.invocar_ia(consulta)
        return capturado.get("texto", "")

    def test_web_local_usa_dato_estricto(self):
        texto = self._capturar_prompt(
            "qué es the legend of zelda o karina of time",
            "Kerygma Flores es una actriz de doblaje mexicana reconocida por Urbosa "
            "en The Legend of Zelda: Breath of the Wild.")
        self.assertIn("[DATO REAL VERIFICADO DE INTERNET", texto)

    def test_web_sin_relevancia_ignora_dato(self):
        contexto = "El clima actual en Torreón: 28°C, cielo parcialmente cubierto."
        texto = self._capturar_prompt(
            "cuál es la capital de Francia", contexto, rol_api=None)
        self.assertIn("no devolvió datos claros", texto)
        self.assertNotIn(contexto, texto)

    def test_web_relevante_local_estricto(self):
        texto = self._capturar_prompt(
            "quién es Kerygma Flores",
            "Kerygma Flores es una actriz de doblaje y locutora comercial mexicana.")
        self.assertIn("[DATO REAL VERIFICADO DE INTERNET", texto)

    def test_web_api_irrelevante_no_inyecta(self):
        texto = self._capturar_prompt(
            "qué es the legend of zelda o karina of time",
            "Kerygma Flores es una actriz de doblaje mexicana reconocida por Urbosa "
            "en The Legend of Zelda: Breath of the Wild.",
            rol_api="chat")
        self.assertIn("no dio datos claros", texto)
        self.assertNotIn("[INFORMACIÓN DE INTERNET", texto)

    def test_web_api_sin_datos_usa_conocimiento(self):
        texto = self._capturar_prompt(
            "quién es Kerygma Flores", "", rol_api="chat")
        self.assertIn("Responde con tu propio conocimiento", texto)
        self.assertNotIn("no tienes ese dato confirmado", texto)

    def test_detectar_apertura_directa(self):
        programas = {
            "chrome": "C:/Chrome/chrome.exe",
            "discord": "C:/Discord.exe",
        }

        self.assertEqual(
            self.mod._detectar_apertura_directa(
                "abre chrome",
                programas,
            ),
            "chrome",
        )

        self.assertIsNone(
            self.mod._detectar_apertura_directa(
                "qué es chrome",
                programas,
            )
        )

    def test_detectar_apertura_directa_resuelve_instalado(self):
        candidato = {"nombre": "whatRust", "ruta": "C:/whatRust.lnk",
                     "origen": "men? Inicio", "puntaje": 1.0}
        with patch("services.tools.programas.buscar_programas",
                   return_value=[candidato]), \
                patch("services.tools.programas.elegir_programa",
                      return_value=candidato):
            self.assertEqual(
                self.mod._detectar_apertura_directa("abre whatrust", {}),
                "whatRust",
            )

    def test_pide_ver_pantalla_solo_para_observar(self):
        self.assertTrue(self.mod._pide_ver_pantalla(
            "Ve mi pantalla y dime porque sale eso en mi consola"))
        self.assertTrue(self.mod._pide_ver_pantalla("mira mi monitor"))
        self.assertFalse(self.mod._pide_ver_pantalla(
            "abre la configuracion de pantalla"))
        self.assertFalse(self.mod._pide_ver_pantalla(
            "cambia el brillo de la pantalla"))

    def test_ruta_apertura_programa_funciona_en_constructor(self):
        cfg = {"_interaccion": "constructor", "programas": {},
               "tools_activas": True, "nombre_ia": "Zerai",
               "nombre_usuario": "Galin", "personalidad": "",
               "tono_respuesta": "neutral"}
        with patch.object(self.mod, "cargar_configuracion", return_value=cfg), \
                patch.object(self.mod, "_detectar_apertura_directa",
                             return_value="whatRust"), \
                patch("services.tools.control_equipo._h_abrir_programa",
                      return_value="OK abr? whatRust.") as abrir:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "abre whatrust", modo_codigo=True)
        self.assertEqual(respuesta, "OK abr? whatRust.")
        abrir.assert_called_once_with({"nombre": "whatRust"})

    def test_pantalla_desactivada_respeta_privacidad(self):
        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"_interaccion": "constructor", "agente": {"vision_local": False}}), \
                patch("services.tools.catalogo._h_capturar_pantalla") as cap:
            respuesta = self.mod.invocar_ia.__wrapped__("Ve mi pantalla y dime qué ves", modo_codigo=True)
        self.assertIn("No se tomó", respuesta)
        cap.assert_not_called()

    def test_ruta_pantalla_captura_y_analiza(self):
        cfg = {"_interaccion": "constructor", "programas": {},
               "tools_activas": True, "nombre_ia": "Zerai",
               "nombre_usuario": "Galin", "personalidad": "",
               "tono_respuesta": "neutral"}
        cfg["agente"] = {"vision_local": True}
        with patch.object(self.mod, "cargar_configuracion", return_value=cfg), \
                patch("services.tools.catalogo._h_capturar_pantalla",
                      return_value="Captura guardada\nAnalisis: error visible") as cap:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Ve mi pantalla y dime porque sale eso en mi consola",
                modo_codigo=True)
        self.assertIn("Analisis: error visible", respuesta)
        cap.assert_called_once()

    def test_analisis_mcp_no_exige_cambios_de_archivos(self):
        cfg = {"_interaccion": "constructor", "programas": {},
               "tools_activas": True, "nombre_ia": "Zerai",
               "nombre_usuario": "Galin", "personalidad": "",
               "tono_respuesta": "neutral"}
        prep = {"tools": ["native_read"], "contexto": "MCP listo",
                "entries": [{"id": "proteus-mcp"}]}
        with patch.object(self.mod, "cargar_configuracion", return_value=cfg), \
                patch.object(self.mod, "_preparar_mcp_peticion",
                             return_value=prep), \
                patch.object(self.mod, "_invocar_modo_explicito",
                             return_value="EXPLICACION") as modo:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Lee el archivo PRACTICA.pdsprj y explica c?mo funciona",
                modo_codigo=True)
        self.assertEqual(respuesta, "EXPLICACION")
        self.assertEqual(modo.call_args.args[0], "chat")
        self.assertTrue(modo.call_args.kwargs["permitir_tools"])
        self.assertEqual(modo.call_args.kwargs["salida_override"], 4096)

    def test_resumen_live_pdsprj_comprime_componentes_y_redes(self):
        estado = {
            "components": [
                {"ref": "U1", "device": "MM74C922", "address": "0x1",
                 "pins": [{"number": "1", "name": "A", "wire": "0x10"}]},
                {"ref": "R1", "device": "RES", "value": "10k",
                 "address": "0x2",
                 "pins": [{"number": "1", "name": "1", "wire": "0x10"}]},
                {"ref": "D1", "device": "LED", "address": "0x3",
                 "pins": [{"number": "1", "name": "A", "wire": "0x0"}]},
            ],
            "wires": [{
                "address": "0x10",
                "endpoints": [{"owner": "0x1", "xy": [0, 0]},
                              {"owner": "0x2", "xy": [1, 0]}],
                "labels": [{"text": "VCC"}],
            }],
            "objects": [],
        }
        texto = self.mod._resumir_live_pdsprj({"state": estado})
        self.assertIn("3 componentes", texto)
        self.assertIn("MM74C922", texto)
        self.assertIn("R1: RES=10k", texto)
        self.assertIn("Red VCC: U1.1(A), R1.1(1)", texto)

    def test_evidencia_pdsprj_hace_varias_peticiones_y_cierra(self):
        import json
        live = json.dumps({"state": {
            "components": [
                {"ref": "U1", "device": "MM74C922", "address": "0x1",
                 "pins": [{"number": "1", "name": "A", "wire": "0x10"}]},
            ],
            "wires": [{
                "address": "0x10",
                "endpoints": [{"owner": "0x1", "xy": [0, 0]},
                              {"owner": "0x0", "xy": [1, 0]}],
                "labels": [{"text": "VCC"}],
            }],
            "objects": [],
        }})
        prep = {"entries": [{"id": "proteus-mcp"}]}
        with patch("services.mcp.manager.llamar", side_effect=[
                json.dumps({"sha256": "abc"}),
                json.dumps({"session": "s1"}),
                live,
                json.dumps({"status": "closed"})]) as llamar:
            texto = self.mod._evidencia_pdsprj(
                "C:/x/PRACTICA.pdsprj", prep)
        self.assertIn("EVIDENCIA MCP COMPRIMIDA", texto)
        self.assertIn("Red VCC: U1.1(A)", texto)
        self.assertEqual([call.args[1] for call in llamar.call_args_list],
                         ["native_inspect", "project_open", "live_read",
                          "project_close"])

    def test_analisis_con_evidencia_sigue_haciendo_peticiones_y_responde(self):
        cfg = {"_interaccion": "constructor", "programas": {},
               "tools_activas": True, "nombre_ia": "Zerai",
               "nombre_usuario": "Galin", "personalidad": "",
               "tono_respuesta": "neutral"}
        prep = {"tools": ["live_read"], "contexto": "MCP listo",
                "entries": [{"id": "proteus-mcp"}]}
        with patch.object(self.mod, "cargar_configuracion", return_value=cfg), \
                patch.object(self.mod, "_preparar_mcp_peticion",
                             return_value=prep), \
                patch.object(self.mod, "_ultima_ruta_pdsprj",
                             return_value="C:/x/PRACTICA.pdsprj"), \
                patch.object(self.mod, "_evidencia_pdsprj",
                             return_value="EVIDENCIA COMPRIMIDA"), \
                patch.object(self.mod, "_invocar_modo_explicito",
                             side_effect=["", "EXPLICACION COMPLETA"]) as modo:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Analiza y explícame bien el circuito del .pdsprj",
                modo_codigo=True)
        self.assertEqual(respuesta, "EXPLICACION COMPLETA")
        self.assertEqual(modo.call_count, 2)
        self.assertTrue(modo.call_args_list[0].kwargs["permitir_tools"])
        self.assertFalse(modo.call_args_list[1].kwargs["permitir_tools"])
        self.assertIn("EVIDENCIA COMPRIMIDA",
                      modo.call_args_list[0].args[3]["_mcp_context"])

    def test_preflight_activa_mcp_instalado(self):
        entry = {"id": "proteus-mcp", "titulo": "Proteus MCP",
                 "server_name": "proteus-mcp", "tools": ["native_export"]}
        with patch("services.mcp.catalog.listar", return_value=[entry]), \
                patch("services.mcp.catalog.obtener", return_value=entry), \
                patch("services.mcp.manager.registrar_tools") as tools, \
                patch("services.mcp.assistant._consultar_termino",
                      return_value="proteus"):
            prep = self.mod._preparar_mcp_peticion(
                "Usa el MCP de proteus y haz un circuito")
        self.assertIsNotNone(prep)
        self.assertEqual(prep["entries"][0]["id"], "proteus-mcp")
        self.assertIn("native_export", prep["tools"])
        self.assertIn("preguntar_usuario", prep["contexto"])
        tools.assert_called_once_with(entry)

    def test_peticion_markdown_no_entra_al_constructor(self):
        cfg = {"_interaccion": "constructor", "programas": {},
               "tools_activas": True, "nombre_ia": "Zerai",
               "nombre_usuario": "Galin", "personalidad": "",
               "tono_respuesta": "neutral"}
        with patch.object(self.mod, "cargar_configuracion", return_value=cfg), \
                patch.object(self.mod, "_invocar_modo_explicito",
                             return_value="LISTO") as modo:
            respuesta = self.mod.invocar_ia.__wrapped__(
                "Dámelo en markdown porfa", modo_codigo=True)
        self.assertEqual(respuesta, "LISTO")
        self.assertEqual(modo.call_args.args[0], "chat")
        self.assertFalse(modo.call_args.kwargs["permitir_tools"])
        self.assertEqual(modo.call_args.kwargs["salida_override"], 4096)

    def test_peticion_de_codigo_en_markdown_sigue_siendo_codigo(self):
        self.assertFalse(self.mod._es_peticion_formato_o_aclaracion(
            "Dame un código en markdown para ordenar una lista"))
        self.assertTrue(self.mod._es_peticion_formato_o_aclaracion(
            "Dámelo en markdown porfa"))

    def test_peticion_pdf_no_se_confunde_con_formato(self):
        self.assertFalse(self.mod._es_peticion_formato_o_aclaracion(
            "Hazme una investigación de Umamusume en un pdf y ponlo en mi escritorio"))

    def test_tokens_codigo_no_corta(self):
        num_ctx, max_tokens = self.mod._calcular_num_ctx_y_max_tokens_tecnico(
            "hazme un juego tipo tetris en javascript", "")
        self.assertLessEqual(max_tokens, self.mod.obtener_ajustes()["codigo_salida"])
        self.assertGreaterEqual(num_ctx, 4096)

    def test_tokens_edicion_pura_piso_menor(self):
        _ctx, max_tokens = self.mod._calcular_num_ctx_y_max_tokens_tecnico(
            "quita los comentarios", "", piso=self.mod.CODE_MAX_TOKENS)
        self.assertEqual(max_tokens, self.mod.CODE_MAX_TOKENS)

    def test_pregunta_factual(self):
        self.assertTrue(
            self.mod._es_pregunta_factual(
                "¿Cuál es la capital de Francia?"
            )
        )

        self.assertFalse(
            self.mod._es_pregunta_factual(
                "¿Qué opinas de esto?"
            )
        )

    def test_consulta_bateria(self):
        self.assertTrue(
            self.mod._es_consulta_bateria(
                "¿Cuánta batería tengo?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_bateria(
                "abre la configuración de batería"
            )
        )

    def test_consulta_clima(self):
        self.assertTrue(
            self.mod._es_consulta_clima(
                "¿Qué clima hace?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_clima(
                "¿Qué es Python?"
            )
        )

    def test_indicio_de_codigo(self):
        self.assertTrue(
            self.mod._contiene_indicio_de_codigo(
                "```python\nprint('hola')\n```"
            )
        )

        self.assertFalse(
            self.mod._contiene_indicio_de_codigo(
                "hola, ¿cómo estás?"
            )
        )

    def test_mensaje_tecnico(self):
        self.assertTrue(
            self.mod._es_mensaje_tecnico(
                "Tengo un error en Python"
            )
        )

        self.assertFalse(
            self.mod._es_mensaje_tecnico(
                "Cuéntame un chiste"
            )
        )

    def test_comando_os(self):
        self.assertTrue(
            self.mod._es_comando_os(
                "abre el administrador de tareas"
            )
        )

        self.assertFalse(
            self.mod._es_comando_os(
                "explícame qué hace Windows"
            )
        )

    def test_texto_contiene_palabra_no_hace_substring(self):
        self.assertFalse(
            self.mod._texto_contiene_palabra(
                "chromium",
                ("chrome",),
            )
        )

        self.assertTrue(
            self.mod._texto_contiene_palabra(
                "abre Chrome",
                ("chrome",),
            )
        )

    def test_respuestas_similares(self):
        self.assertTrue(
            self.mod._respuestas_son_similares(
                "Hola mundo.",
                "Hola mundo.",
            )
        )

        self.assertFalse(
            self.mod._respuestas_son_similares(
                "",
                "Hola mundo.",
            )
        )

    def test_peticion_receta(self):
        self.assertTrue(
            self.mod._es_peticion_de_receta(
                "Dame una receta de brownies"
            )
        )

        self.assertFalse(
            self.mod._es_peticion_de_receta(
                "¿Qué es un brownie?"
            )
        )

    def test_construir_query_receta(self):
        resultado = self.mod._construir_query_receta(
            "dame una receta de brownies"
        )

        self.assertIn(
            "brownies",
            resultado.lower(),
        )

        self.assertIn(
            "receta",
            resultado.lower(),
        )

    def test_quiere_respuesta_larga(self):
        self.assertTrue(
            self.mod._quiere_respuesta_larga(
                "dame una receta de brownies"
            )
        )

    def test_forzar_brevedad_limita_oraciones(self):
        resultado = self.mod._forzar_brevedad(
            "Una. Dos. Tres.",
            maximo_oraciones=2,
        )

        self.assertEqual(
            resultado,
            "Una. Dos.",
        )

    def test_limpiar_respuesta_chat_quita_basura(self):
        with patch.object(
                self.mod,
                "cargar_configuracion",
                return_value={
                    "mensaje_exito": "Listo, completado."
                },
        ):
            resultado = self.mod._limpiar_respuesta_chat(
                "Zerai: [Neutral] Listo, completado. Hola.",
                "Zerai",
                "Usuario",
                "Neutral",
                mensaje_usuario="hola",
            )

        self.assertNotIn(
            "Listo, completado",
            resultado,
        )

        self.assertNotIn(
            "Zerai:",
            resultado,
        )
class RuteoConstruccionTests(TestCase):
    """Las peticiones de construcción van al MODELO_CODIGO con tools."""

    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.ai_agent", cls)

    def test_peticion_construccion_positivos(self):
        positivos = [
            "Hazme un codigo en javascript para jugar tetris",
            "Dame un codigo en javascript que sea un tetris en 3d muy decorado",
            "genera un archivo html con una pagina web sencilla",
            "creame un script de python que ordene archivos",
            "quiero un juego de snake en html",
            "escribe una aplicacion web con formulario",
        ]
        for mensaje in positivos:
            with self.subTest(mensaje=mensaje):
                self.assertTrue(self.mod._es_peticion_construccion(mensaje))

    def test_peticion_construccion_negativos(self):
        negativos = [
            "hola como estas",
            "cuentame un chiste",
            "que es python",
            "crea una tarea para manana",
            "dime el clima",
        ]
        for mensaje in negativos:
            with self.subTest(mensaje=mensaje):
                self.assertFalse(self.mod._es_peticion_construccion(mensaje))

    def test_gate_tools_ampliado(self):
        config = {"tools_activas": True}
        self.assertTrue(self.mod._debe_usar_tools(
            config, False, "genera un archivo html con mi nombre"))
        self.assertTrue(self.mod._debe_usar_tools(
            config, False, "Hazme un codigo en javascript para jugar tetris"))
        self.assertFalse(self.mod._debe_usar_tools(
            config, False, "hola como estas"))
        self.assertFalse(self.mod._debe_usar_tools(
            {"tools_activas": False}, True, "crea un juego"))

    def test_limpiar_respuesta_chat_protege_codigo(self):
        texto = ("Aquí tienes el juego.\n"
                 "```javascript\nconst a = [1, 2];\nif (a[0]) { f(x); }\n```\n"
                 "Guárdalo y ábrelo en el navegador.")
        resultado = self.mod._limpiar_respuesta_chat(
            texto, "Zerai", "Usuario", "neutral",
            mensaje_usuario="hazme un juego", max_oraciones=2,
            max_caracteres=350)
        self.assertIn("```javascript", resultado)
        self.assertIn("const a = [1, 2];", resultado)
        self.assertIn("a[0]", resultado)

    def test_prompt_tools_incluye_carpeta_y_plan(self):
        prompt = self.mod._prompt_tools()
        self.assertIn("[TOOL", prompt)
        self.assertIn("[/TOOL]", prompt)
        self.assertIn("plan", prompt.lower())
        self.assertIn("cache", prompt)
        self.assertTrue(len(prompt) > 400)

    def test_prompt_tools_compacto_comparte_metodo_y_registro(self):
        from services.context_budget import estimar_tokens
        from services.tools.registro import todos
        local = self.mod._prompt_tools(False)
        nativo = self.mod._prompt_tools(True)
        self.assertEqual(local.split("[FORMATO")[0], nativo.split("[FORMATO")[0])
        self.assertIn("[FORMATO NATIVO]", nativo)
        self.assertNotIn("HERRAMIENTAS DISPONIBLES:", nativo)
        self.assertIn("[FORMATO TEXTO]", local)
        self.assertLess(estimar_tokens(local), 5000)
        for tool in todos():
            self.assertIn(tool.nombre + '(', local)

