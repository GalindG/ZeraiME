import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.context_budget import estimar_tokens
from services.context_manager import GestorContexto, PoliticaContexto
from services.api_client import ErrorContexto, ErrorAPI


class PoliticaTests(TestCase):
    def test_perfil_deepseek_migra_defaults_y_conserva_contexto(self):
        politica = PoliticaContexto.desde_perfil({
            "context_window": 1000000, "max_tokens": 65536,
            "contexto": {"tokens_salida_protegidos": 1234},
        })
        self.assertEqual(politica.ventana, 1000000)
        self.assertEqual(politica.reserva_salida, 65536)
        self.assertEqual(politica.tokens_salida_protegidos, 1234)
        self.assertEqual(politica.tokens_imagen, 1024)


class GestorTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.gestor = GestorContexto(
            PoliticaContexto(ventana=3000, reserva_salida=300,
                             umbral_compactacion=0.7,
                             limite_salida_tool=200,
                             tokens_salida_protegidos=100,
                             max_resumen=200, mensajes_recientes=4),
            workspace=self.tmp.name, session_id="test",
            resumir_cb=lambda prompt: "## Objetivo\nResumen de prueba\n"
                                      "## Pendientes\nTerminar")

    def test_compacta_antes_de_llamar_y_conserva_ultimo_turno(self):
        mensajes = [{"role": "system", "content": "instrucciones"}]
        for i in range(20):
            mensajes += [{"role": "user", "content": f"peticion {i} " + "x" * 120},
                         {"role": "assistant", "content": "respuesta " + "y" * 120}]
        mensajes.append({"role": "user", "content": "petición actual importante"})
        resultado = self.gestor.preparar(mensajes, tools=[], objetivo="tarea")
        self.assertLessEqual(estimar_tokens(resultado),
                             self.gestor.limite_entrada([]))
        self.assertEqual(resultado[-1]["content"], "petición actual importante")
        self.assertTrue(any(str(m.get("content", "")).startswith("RESUMEN ACUMULADO")
                            for m in resultado))

    def test_plan_y_notas_sobreviven_a_compactacion(self):
        mensajes = [
            {"role": "system", "content": "instrucciones"},
            {"role": "system", "content": "PLAN GUARDADO: paso pendiente"},
            {"role": "system", "content": "NOTAS DEL PROYECTO: dato exacto"},
        ]
        for i in range(10):
            mensajes += [{"role": "user", "content": "peticion " + "x" * 150},
                         {"role": "assistant", "content": "respuesta " + "y" * 150}]
        mensajes.append({"role": "user", "content": "petición actual"})
        resultado = self.gestor.preparar(mensajes, tools=[], forzar=True)
        texto = "\n".join(str(m.get("content", "")) for m in resultado)
        self.assertIn("PLAN GUARDADO", texto)
        self.assertIn("NOTAS DEL PROYECTO", texto)

    def test_calibra_factor_con_usage_real(self):
        self.gestor._ultimo_estimado = 100
        for reales in (100, 104, 103, 105, 200, 101, 104, 106, 102, 103):
            self.gestor.registrar_usage({"prompt_tokens": reales, "completion_tokens": 20})
        for origen in ("compactacion", "resumen", "verificacion"):
            self.gestor.registrar_usage({"prompt_tokens": 900}, origen=origen)
        self.assertAlmostEqual(self.gestor._factor, 1.03, places=2)
        self.assertEqual(len(self.gestor._muestras), 10)

    def test_varias_compactaciones_y_reapertura_conservan_pares_y_pendientes(self):
        mensajes = [{"role": "system", "content": "instrucciones"},
                    {"role": "system", "content": "PLAN GUARDADO: verificar cambios"},
                    {"role": "user", "content": "Petición vigente exacta"}]
        for turno in range(3):
            mensajes.extend({"role": "assistant", "content": f"detalle {i} " + "l" * 300}
                            for i in range(20 * turno, 20 * (turno + 1)))
            call = {"id": f"c{turno}", "type": "function",
                    "function": {"name": "probar", "arguments": "{}"}}
            mensajes += [{"role": "assistant", "content": "", "tool_calls": [call]},
                         {"role": "tool", "tool_call_id": call["id"], "content": "prueba observada"}]
            vista = self.gestor.preparar(mensajes, forzar=True)
            self.assertTrue(any("verificar cambios" in m["content"] for m in vista))
            self.assertTrue(any(m["content"] == "Petición vigente exacta" for m in vista))
            self.assertIn(call["id"], {m.get("tool_call_id") for m in vista})
        reabierto = GestorContexto(self.gestor.politica, workspace=self.tmp.name, session_id="test")
        self.assertTrue(reabierto._resumen)
        vista = reabierto.preparar(mensajes, forzar=True)
        self.assertTrue(any("verificar cambios" in m["content"] for m in vista))
        self.assertEqual(self.gestor._resumen, reabierto._resumen)

    def test_registra_usage_real_sin_romper_contexto(self):
        self.gestor.registrar_usage({
            "prompt_tokens": 123, "completion_tokens": 45,
            "prompt_cache_hit_tokens": 100, "prompt_cache_miss_tokens": 23,
        })
        self.assertTrue(self.gestor._eventos_path.is_file())
        self.assertIn('"tipo": "usage"',
                      self.gestor._eventos_path.read_text(encoding="utf-8"))

    def test_resumen_de_fase_se_conserva(self):
        self.gestor.resumir_fase("proyecto", "plan_marcar: estructura lista")
        self.assertIn("plan_marcar: estructura lista", self.gestor._resumen)
        self.gestor.resumir_fase("proyecto", "investigar: fuentes leídas")
        self.assertIn("## Fases completadas", self.gestor._resumen)
        self.assertIn("investigar: fuentes leídas", self.gestor._resumen)

    def test_poda_salidas_viejas_y_conserva_recientes(self):
        mensajes = [{"role": "system", "content": "s"}]
        for i in range(5):
            call = {"id": f"c{i}", "type": "function",
                    "function": {"name": "leer", "arguments": "{}"}}
            mensajes.append({"role": "assistant", "content": "", "tool_calls": [call]})
            mensajes.append({"role": "tool", "tool_call_id": f"c{i}",
                             "content": "z" * 1200})
        podados = self.gestor.podar_salidas(mensajes)
        self.assertTrue(any("salida omitida" in str(m.get("content", ""))
                            for m in podados))
        self.assertEqual(podados[-1]["role"], "tool")

    def test_truncado_en_origen_y_lectura_por_rangos(self):
        texto = "\n".join(f"linea {i} " + "x" * 50 for i in range(100))
        recortado = self.gestor.limitar_salida("leer", {"nombre": "a.txt"}, texto)
        self.assertIn("salida truncada", recortado)
        cache_id = recortado.split("id='", 1)[1].split("'", 1)[0]
        parte = self.gestor.leer_cache(cache_id, 2, 3)
        self.assertIn("líneas 2-4", parte)
        self.assertIn("linea 1", parte)

    def test_error_contexto_se_reconoce(self):
        class Respuesta:
            status_code = 400
            text = '{"error":{"message":"maximum context length exceeded"}}'
            def json(self):
                return {"error": {"message": "maximum context length exceeded"}}
        cliente = __import__("services.api_client", fromlist=["ClienteAPIOnline"]).ClienteAPIOnline(
            "x", "https://x/v1", "m")
        error = cliente._error_http(Respuesta())
        self.assertIsInstance(error, ErrorContexto)
        self.assertTrue(error.reintentable)
        self.assertIsInstance(ErrorAPI("normal", 400), ErrorAPI)

