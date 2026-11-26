import os
import socket
import sys
import tempfile
import time
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


def _puerto_libre():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _cmd_http(puerto):
    if os.name == "nt":
        return f'& "{sys.executable}" -m http.server {puerto}'
    return f'"{sys.executable}" -m http.server {puerto}'


def _cmd_print(valor="12345"):
    if os.name == "nt":
        return f'& "{sys.executable}" -c "print({valor})"'
    return f'"{sys.executable}" -c "print({valor})"'


def _cmd_sleep(segundos=2):
    if os.name == "nt":
        return f'& "{sys.executable}" -c "import time; time.sleep({segundos})"'
    return f'"{sys.executable}" -c "import time; time.sleep({segundos})"'


class EjecutarRiesgoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.ejecutar", cls)

    def test_build_test_run_es_auto(self):
        for cmd in ("npm test", "python -m pytest", "dotnet build",
                    "java -version", "cargo test", "git status", "dir"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.mod.evaluar_riesgo(cmd)["nivel"], "auto")

    def test_instalar_y_red_piden_confirmacion(self):
        for cmd in ("pip install requests", "npm install",
                    "winget install GoLang.Go", "git push origin main",
                    "curl https://x", "docker compose up", "taskkill /PID 1"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.mod.evaluar_riesgo(cmd)["nivel"],
                                 "confirmar")

    def test_destructivos_denegados(self):
        for cmd in ("format C:", "diskpart", "bcdedit", "rm -rf /",
                    "shutdown /s", "mkfs.ext4 /dev/sda"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.mod.evaluar_riesgo(cmd)["nivel"],
                                 "denegado")

    def test_borrados_y_permisos_piden_confirmacion_critica(self):
        for cmd in ("del /f /s /q C:\\temp\\*",
                    "rd /s /q C:\\temp\\basura",
                    "takeown /f C:\\temp /r /d S",
                    "icacls C:\\temp /grant usuario:F /t",
                    "reg add HKLM\\x", "cipher /w:C:\\temp"):
            with self.subTest(cmd=cmd):
                riesgo = self.mod.evaluar_riesgo(cmd)
                self.assertEqual(riesgo["nivel"], "confirmar")
                self.assertTrue(riesgo.get("critico"))

    def test_desconocido_pide_confirmacion(self):
        self.assertEqual(self.mod.evaluar_riesgo("hacer-algo-raro")["nivel"],
                         "confirmar")


class EjecutarComandoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.ejecutar", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.mod.detener_todos)
        self.patch_base = patch("utils.workspace.ruta_base",
                                return_value=self.tmp.name)
        self.patch_base.start()
        self.addCleanup(self.patch_base.stop)
        self.mod._PROCESOS.clear()

    def test_ejecuta_y_captura_salida(self):
        res = self.mod.ejecutar_sync(_cmd_print("12345"))
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["exit"], 0)
        self.assertIn("12345", res["stdout"])

    def test_timeout_mata_el_proceso(self):
        inicio = time.monotonic()
        res = self.mod.ejecutar_sync(_cmd_sleep(5), timeout=1)
        duracion = time.monotonic() - inicio
        self.assertTrue(res["timed_out"])
        self.assertFalse(res["ok"])
        self.assertLess(duracion, 6)

    def test_cwd_fuera_del_workspace_se_rechaza(self):
        res = self.mod.ejecutar_sync(_cmd_print(), cwd="..")
        self.assertFalse(res["ok"])
        self.assertIn("carpeta de trabajo", res["error"])

    def test_cwd_relativo_valido(self):
        sub = os.path.join(self.tmp.name, "sub")
        os.makedirs(sub)
        res = self.mod.ejecutar_sync(_cmd_print("7"), cwd="sub")
        self.assertTrue(res["ok"], res)
        self.assertIn("7", res["stdout"])

    def test_comando_denegado_no_ejecuta(self):
        salida = self.mod._h_ejecutar({"comando": "format C:"})
        self.assertIn("bloqueado", salida.lower())

    def test_handler_formatea_exit_y_salida(self):
        salida = self.mod._h_ejecutar({"comando": _cmd_print("99")})
        self.assertIn("exit 0", salida)
        self.assertIn("99", salida)

    def test_comando_critico_autorizado_se_ejecuta(self):
        from services.confirmaciones import confirmaciones
        sub = os.path.join(self.tmp.name, "borrar")
        os.makedirs(sub)
        with open(os.path.join(sub, "x.txt"), "w", encoding="utf-8") as f:
            f.write("x")
        with confirmaciones(lambda _n, _d: True):
            salida = self.mod._h_ejecutar({
                "comando": 'rd /s /q "borrar"', "interprete": "cmd"})
        self.assertNotIn("bloqueado", salida.lower())
        self.assertFalse(os.path.exists(sub))

    def test_segundo_plano_y_listado(self):
        datos = self.mod.iniciar_segundo_plano(
            _cmd_sleep(3), esperar=0.2, persistente=False)
        self.assertTrue(datos["ok"], datos)
        self.assertIn("pid", datos)
        vivos = self.mod.listar_procesos()
        self.assertEqual(len(vivos), 1)
        self.mod.detener_todos()
        time.sleep(0.3)
        self.assertEqual(self.mod.listar_procesos(), [])

    def test_reutiliza_servidor_del_mismo_proyecto(self):
        puerto = _puerto_libre()
        cmd = _cmd_http(puerto)
        primero = self.mod.iniciar_segundo_plano(
            cmd, esperar=5, puerto=puerto, persistente=False)
        self.assertTrue(primero["ok"], primero)
        self.mod._PROCESOS[str(primero["pid"])]["persistente"] = False
        segundo = self.mod.iniciar_segundo_plano(
            cmd, esperar=2, puerto=puerto, reusar=True, persistente=False)
        self.assertTrue(segundo["ok"], segundo)
        self.assertTrue(segundo.get("reuse"), segundo)
        self.assertEqual(segundo["puerto"], puerto)
        self.assertTrue(segundo["puerto_listo"])
        self.mod.detener_todos(True)

    def test_puerto_ocupado_por_otro_proyecto_no_es_ok(self):
        puerto = _puerto_libre()
        primero = self.mod.iniciar_segundo_plano(
            _cmd_http(puerto), esperar=5, puerto=puerto, persistente=False)
        self.assertTrue(primero["ok"], primero)
        with tempfile.TemporaryDirectory() as otro:
            with patch("utils.workspace.ruta_base", return_value=otro):
                segundo = self.mod.iniciar_segundo_plano(
                    _cmd_http(puerto), esperar=2, puerto=puerto,
                    persistente=False)
        self.assertFalse(segundo["ok"], segundo)
        self.assertIn("ocupado", segundo.get("error", "").lower())
        self.assertTrue(segundo.get("sugerido"))
        self.mod.detener_todos(True)

    def test_puerto_auto_elige_uno_libre(self):
        datos = self.mod.iniciar_segundo_plano(
            _cmd_http("{puerto}"), esperar=5, puerto="auto",
            persistente=False)
        self.assertTrue(datos["ok"], datos)
        self.assertIsInstance(datos.get("puerto"), int)
        self.assertTrue(datos.get("puerto_listo"))
        self.mod.detener_todos(True)

    def test_servidor_sin_puerto_listo_es_timeout_y_libera_proceso_y_log(self):
        from pathlib import Path
        puerto = _puerto_libre()
        datos = self.mod.iniciar_segundo_plano(_cmd_sleep(30), esperar=0.2,
            puerto=puerto, persistente=False)
        self.assertFalse(datos['ok'], datos)
        self.assertTrue(datos['timed_out'])
        self.assertFalse(datos['puerto_listo'])
        self.assertEqual(self.mod.listar_procesos(), [])
        self.assertTrue(self.mod._formatear_fondo(datos, self.tmp.name).startswith('TIMEOUT:'))
        Path(datos['log']).unlink()

    def test_no_adivina_un_puerto_si_no_puede_reservarlo(self):
        with patch.object(self.mod, '_puerto_libre', side_effect=OSError('No se pudo reservar')), patch.object(self.mod.subprocess, 'Popen') as start:
            result = self.mod.iniciar_segundo_plano(_cmd_http('{puerto}'), puerto='auto')
        self.assertFalse(result['ok'])
        self.assertFalse(result['puerto_listo'])
        start.assert_not_called()

    def test_proceso_que_muere_no_se_reporta_ok(self):
        puerto = _puerto_libre()
        datos = self.mod.iniciar_segundo_plano(
            _cmd_print("adios"), esperar=2, puerto=puerto,
            persistente=False)
        self.assertFalse(datos["ok"], datos)
        self.assertIn("terminó", datos.get("error", "") + datos.get("estado", ""))

    def test_detener_todos_respeta_persistentes(self):
        datos = self.mod.iniciar_segundo_plano(
            _cmd_sleep(3), esperar=0.2, persistente=True)
        self.assertTrue(datos["ok"], datos)
        self.mod.detener_todos()
        self.assertEqual(len(self.mod.listar_procesos()), 1)
        self.mod.detener_todos(True)
        time.sleep(0.2)
        self.assertEqual(self.mod.listar_procesos(), [])

    def test_recorte_y_redaccion(self):
        texto = "a" * 100_000
        recortado = self.mod._recortar(texto, 1000)
        self.assertLess(len(recortado), 1200)
        self.assertIn("recortado", recortado)
        self.assertNotIn("sk-abcdefgh1234",
                         self.mod._redactar("api key: sk-abcdefgh1234"))

