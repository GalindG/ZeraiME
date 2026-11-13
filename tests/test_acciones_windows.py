import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest import TestCase, skipUnless
from unittest.mock import patch

from model import paleta_usuario
from services import windows_actions
from services.confirmaciones import confirmaciones
from services.run_context import RunContext, usar
from services.tools import ejecutar
from view.temas import TEMAS


class AccionesWindowsTests(TestCase):
    def test_rejected_command_does_not_start_a_process(self):
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear("permiso", td, {})):
            with confirmaciones(lambda nombre, detalle: False), patch.object(ejecutar.subprocess, "Popen") as popen:
                salida = ejecutar.ejecutar_sync("echo prueba")
                self.assertFalse(salida["ok"])
                self.assertIn("no autorizó", salida["error"])
                popen.assert_not_called()

    @skipUnless(os.name == "nt", "CMD requiere Windows")
    def test_cmd_preserves_operators_and_reports_real_exit(self):
        vistos = []
        def confirmar(accion, detalle):
            vistos.append(detalle)
            return True
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear("cmd", td, {})), confirmaciones(confirmar):
            res = ejecutar.ejecutar_sync("echo ZeraiME && exit /b 7", interprete="cmd")
        self.assertEqual(vistos[0]["comando"], "echo ZeraiME && exit /b 7")
        self.assertEqual(vistos[0]["interprete"], "cmd")
        self.assertEqual(res["exit"], 7)
        self.assertFalse(res["ok"])
        self.assertIn("ZeraiME", res["stdout"])

    @skipUnless(os.name == "nt", "CMD requiere Windows")
    def test_cmd_cancellation_stops_execution(self):
        with tempfile.TemporaryDirectory() as td:
            run = RunContext.crear("cmd-cancel", td, {})
            def confirmar(accion, detalle):
                timer = threading.Timer(0.4, run.cancel)
                timer.daemon = True
                timer.start()
                return True
            with usar(run), confirmaciones(confirmar):
                res = ejecutar.ejecutar_sync(f'"{sys.executable}" -c "import time; time.sleep(20)"',
                                            interprete="cmd", timeout=6)
            self.assertTrue(res["cancelled"], res)
            self.assertFalse(res["ok"])

    def test_file_search_asks_before_opening_any_files(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "acuerdo.txt").write_text("ZeraiME", encoding="utf-8")
            nombre, p = windows_actions.validar({"accion": "buscar",
                "parametros": {"contenido": "zeraime", "extension": "txt"}}, td, {})
            with confirmaciones(lambda *args: False), patch.object(windows_actions, "_buscar") as buscar:
                with self.assertRaises(PermissionError):
                    windows_actions.ejecutar(nombre, p)
                buscar.assert_not_called()
            with confirmaciones(lambda *args: True):
                resultados = windows_actions.ejecutar(nombre, p)
            self.assertEqual(resultados["archivos"], [str(Path(td) / "acuerdo.txt")])

    def test_reconnect_uses_persisted_adapter_without_a_model(self):
        with tempfile.TemporaryDirectory() as td:
            estado = Path(td) / "estado_red.json"
            estado.write_text(json.dumps({"adaptador": "Wi-Fi", "habilitar": True}), encoding="utf-8")
            with patch.object(windows_actions, "_estado_red", return_value=estado), \
                    patch.object(ejecutar, "ejecutar_sync", return_value={"ok": True}) as shell:
                accion, p = windows_actions.validar(windows_actions.red_para_restaurar(), td, {})
                with confirmaciones(lambda *args: True):
                    self.assertTrue(windows_actions.ejecutar(accion, p)["ok"])
                self.assertIn("Enable-NetAdapter", shell.call_args.args[0])
                self.assertIn("'Wi-Fi'", shell.call_args.args[0])

    def test_volume_uses_the_approved_output_device(self):
        with tempfile.TemporaryDirectory() as td, patch.object(windows_actions, "dispositivos_salida",
                return_value={"Altavoces USB": "usb-id"}):
            accion, params = windows_actions.validar({"accion": "volumen",
                "parametros": {"nivel": 35, "dispositivo": "Altavoces USB"}}, td, {})
        vistos = []
        def confirmar(accion, detalle):
            vistos.append((accion, detalle))
            return True
        with confirmaciones(confirmar), patch("utils.system_tools._set_volumen_absoluto", return_value=True) as cambiar, \
                patch("utils.system_tools._obtener_volumen_actual", return_value=0.35):
            self.assertEqual(windows_actions.ejecutar(accion, params)["dispositivo"], "Altavoces USB")
        cambiar.assert_called_once_with(0.35, "usb-id")
        self.assertEqual(vistos, [("volumen", params)])

    def test_quick_volume_requires_a_quantity_or_an_explicit_order(self):
        interpretar = windows_actions.interpretar_volumen
        for entrada, esperado in (
            ("40", {"nivel": 40}), ("+10", {"delta": 10}), ("-10", {"delta": -10}),
            ("sube el volumen 10", {"delta": 10}),
            ("Baja el volumen al 30%.", {"nivel": 30}),
        ):
            with self.subTest(entrada=entrada):
                self.assertEqual(interpretar(entrada, solo_cantidad=True), esperado)
        self.assertIsNone(interpretar("40"))
        self.assertIsNone(interpretar("escribe una función que suba el volumen"))
        self.assertIsNone(interpretar("sube el volumen 10 y abre CMD"))
        for invalido in ("+101", "-101", "150", "sube el volumen", "pon el volumen a 1000"):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError):
                interpretar(invalido, solo_cantidad=True)

    def test_relative_volume_clamps_and_rejection_leaves_device_untouched(self):
        for actual, cambio, final in ((0.95, 10, 1.0), (0.05, -10, 0.0)):
            with self.subTest(actual=actual, cambio=cambio):
                params = windows_actions.validar_volumen({"delta": cambio})
                with patch("utils.system_tools._obtener_volumen_actual", side_effect=[actual, final]) as leer, \
                        patch("utils.system_tools._set_volumen_absoluto", return_value=True) as cambiar:
                    with confirmaciones(lambda *_: False), self.assertRaises(PermissionError):
                        windows_actions.ejecutar("volumen", params)
                    leer.assert_not_called()
                    cambiar.assert_not_called()
                    with confirmaciones(lambda nombre, detalle: nombre == "volumen" and detalle == params):
                        self.assertEqual(windows_actions.ejecutar("volumen", params)["volumen"], final)
                    cambiar.assert_called_once_with(final, None)


class PaletaTests(TestCase):
    def test_inherits_layout_and_restores_previous_selection(self):
        with tempfile.TemporaryDirectory() as td, patch.object(paleta_usuario, "get_appdata_dir", return_value=td):
            datos = {"base": "Aero azul", "colores": {"acento": "#884466"}}
            _, tema = paleta_usuario.validar(datos, TEMAS)
            self.assertTrue(tema.claro)
            self.assertEqual(tema.fondo, TEMAS["Aero azul"].fondo)
            self.assertEqual(tema.acento, "#884466")
            paleta_usuario.guardar(datos, "Oscuro minimalista", TEMAS)
            self.assertEqual(paleta_usuario.cargar()["base"], "Aero azul")
            self.assertEqual(paleta_usuario.deshacer(), "Oscuro minimalista")
            self.assertIsNone(paleta_usuario.cargar())

    def test_rejects_non_colors_and_unreadable_overrides(self):
        for campos in ({"radio": 40}, {"texto": "blue"}, {"texto": TEMAS["Morado"].fondo}):
            with self.subTest(campos=campos), self.assertRaises(ValueError):
                paleta_usuario.validar({"base": "Morado", "colores": campos}, TEMAS)
