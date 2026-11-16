import tempfile
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class ConfigManagerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.config_manager", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_perfiles = self.mod.PERFILES_DIR
        self.old_activo = self.mod.ACTIVO_PATH
        self.mod.PERFILES_DIR = str(Path(self.tmp.name) / "perfiles")
        self.mod.ACTIVO_PATH = str(Path(self.tmp.name) / "perfil_activo.txt")
        self.addCleanup(self._restore)

    def _restore(self):
        self.mod.PERFILES_DIR = self.old_perfiles
        self.mod.ACTIVO_PATH = self.old_activo

    def test_sanitizar_nombre(self):
        self.assertEqual(
            self.mod._sanitizar_nombre("  Mi Perfil!! 2026 "),
            "Mi_Perfil_2026",
        )
        self.assertEqual(self.mod._sanitizar_nombre("   "), "perfil")

    def test_ruta_perfil_usa_json_y_nombre_sanitizado(self):
        ruta = self.mod._ruta_perfil(" Mi Perfil ")
        self.assertTrue(ruta.endswith("Mi_Perfil.json"))

    def test_crear_y_cargar_perfil(self):
        config = self.mod.crear_perfil(
            "Pruebas",
            {"nombre_ia": "Zerai", "programas": {}},
        )
        self.assertEqual(config["nombre_ia"], "Zerai")
        self.assertIn("Pruebas", self.mod.listar_perfiles())

        cargada = self.mod.cargar_configuracion("Pruebas")
        self.assertEqual(cargada["_perfil"], "Pruebas")
        self.assertEqual(cargada["nombre_ia"], "Zerai")

    def test_guardar_configuracion_no_persiste_perfil_interno(self):
        self.mod.guardar_configuracion(
            {"nombre_ia": "Zerai", "_perfil": "prueba"},
            "prueba",
        )
        texto = (
            Path(self.mod.PERFILES_DIR) / "prueba.json"
        ).read_text(encoding="utf-8")
        self.assertNotIn('"_perfil"', texto)
        self.assertIn("Zerai", texto)

    def test_perfil_activo_se_guarda_y_recupera(self):
        self.mod.crear_perfil("Uno")
        self.mod.crear_perfil("Dos")
        self.mod.establecer_perfil_activo("Dos")
        self.assertEqual(self.mod.obtener_perfil_activo(), "Dos")

    def test_nombre_perfil_unico_no_sobrescribe(self):
        self.mod.crear_perfil("ZeraiMini_copia")
        self.assertEqual(self.mod.nombre_perfil_unico("ZeraiMini_copia"),
                         "ZeraiMini_copia_2")
        self.mod.crear_perfil("ZeraiMini_copia_2")
        self.assertEqual(self.mod.nombre_perfil_unico("ZeraiMini_copia"),
                         "ZeraiMini_copia_3")

    def test_renombrar_perfil_activo_conserva_contenido(self):
        self.mod.crear_perfil("Viejo")
        cfg = self.mod.cargar_configuracion("Viejo")
        cfg["personalidad"] = "personalidad intacta"
        self.mod.guardar_configuracion(cfg, "Viejo")
        self.mod.establecer_perfil_activo("Viejo")

        nuevo = self.mod.renombrar_perfil("Viejo", "Nuevo nombre")

        self.assertEqual(nuevo, "Nuevo_nombre")
        self.assertEqual(self.mod.obtener_perfil_activo(), "Nuevo_nombre")
        self.assertNotIn("Viejo", self.mod.listar_perfiles())
        self.assertEqual(
            self.mod.cargar_configuracion("Nuevo_nombre")["personalidad"],
            "personalidad intacta")

    def test_renombrar_perfil_no_sobrescribe_otro(self):
        self.mod.crear_perfil("Uno")
        self.mod.crear_perfil("Dos")
        with self.assertRaises(FileExistsError):
            self.mod.renombrar_perfil("Uno", "Dos")

    def test_crear_perfil_heredando_conserva_datos_del_usuario(self):
        origen = self.mod.cargar_configuracion()
        origen.update({
            "nombre_usuario": "GalindG",
            "sexo_usuario": "Masculino",
            "voz_velocidad": 1.25,
            "microfono_nombre": "Micro Real",
            "nombre_ia": "Zerai",
            "personalidad": "personalidad del perfil viejo",
        })
        self.mod.guardar_configuracion(origen, "Origen")

        nuevo = self.mod.crear_perfil_heredando("Nuevo", origen)

        self.assertEqual(nuevo["nombre_usuario"], "GalindG")
        self.assertEqual(nuevo["sexo_usuario"], "Masculino")
        self.assertEqual(nuevo["voz_velocidad"], 1.25)
        self.assertEqual(nuevo["microfono_nombre"], "Micro Real")
        self.assertEqual(nuevo["nombre_ia"], self.mod.DEFAULT_CONFIG["nombre_ia"])
        self.assertEqual(
            nuevo["personalidad"], self.mod.DEFAULT_CONFIG["personalidad"])

        desde_disco = self.mod.cargar_configuracion("Nuevo")
        self.assertEqual(desde_disco["nombre_usuario"], "GalindG")

    def test_agregar_y_eliminar_programa(self):
        config = {"_perfil": "test", "programas": {}}

        with patch.object(self.mod, "cargar_configuracion",
                          return_value={"programas": {}}), \
                patch.object(self.mod, "guardar_configuracion"):
            resultado = self.mod.agregar_programa(
                config,
                "  Chrome  ",
                "  C:/Chrome/chrome.exe  ",
            )

        self.assertEqual(
            resultado["programas"]["chrome"],
            "C:/Chrome/chrome.exe",
        )

        with patch.object(self.mod, "guardar_configuracion"):
            resultado = self.mod.eliminar_programa(config, "CHROME")

        self.assertNotIn("chrome", resultado["programas"])

    def test_agregar_programa_conserva_los_ya_guardados(self):
        config = {"_perfil": "test", "programas": {}}
        disco = {"programas": {"firefox": "C:/Firefox/firefox.exe"}}
        with patch.object(self.mod, "cargar_configuracion",
                          return_value=disco), \
                patch.object(self.mod, "guardar_configuracion"):
            resultado = self.mod.agregar_programa(
                config, "discord", "C:/Discord/Discord.exe")
        self.assertEqual(resultado["programas"]["firefox"],
                         "C:/Firefox/firefox.exe")
        self.assertEqual(resultado["programas"]["discord"],
                         "C:/Discord/Discord.exe")


class MemoryManagerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.memory_manager", cls)

    def test_limitar_lista_no_hace_nada_si_cabe(self):
        valores = ["a", "b"]
        self.assertFalse(self.mod._limitar_lista(valores, 2))
        self.assertEqual(valores, ["a", "b"])

    def test_limitar_lista_elimina_los_mas_antiguos(self):
        valores = ["a", "b", "c"]
        self.assertTrue(self.mod._limitar_lista(valores, 2))
        self.assertEqual(valores, ["b", "c"])

    def test_agregar_a_lista_no_duplica(self):
        memoria = {}
        self.assertTrue(
            self.mod._agregar_a_lista_con_tope(
                memoria, "gustos", "uno", 3
            )
        )
        self.assertFalse(
            self.mod._agregar_a_lista_con_tope(
                memoria, "gustos", "uno", 3
            )
        )
        self.assertEqual(memoria["gustos"], ["uno"])

    def test_agregar_a_lista_aplica_tope(self):
        memoria = {}
        for valor in ("uno", "dos", "tres"):
            self.mod._agregar_a_lista_con_tope(
                memoria, "gustos", valor, 2
            )
        self.assertEqual(memoria["gustos"], ["dos", "tres"])

    def test_marcar_uso_mueve_clave_al_final(self):
        memoria = {"_orden_uso": ["a", "b"]}
        self.mod._marcar_uso(memoria, "a")
        self.assertEqual(memoria["_orden_uso"], ["b", "a"])

    def test_podar_memoria_respeta_claves_prioritarias(self):
        memoria = {
            "confesiones": ["importante"],
            "secretos": ["también"],
            "_orden_uso": [],
        }
        for i in range(self.mod.MAX_CLAVES_MEMORIA + 5):
            memoria[f"clave_{i}"] = i

        self.assertTrue(self.mod._podar_memoria_si_excede(memoria))
        claves = [k for k in memoria if k != "_orden_uso"]
        self.assertLessEqual(len(claves), self.mod.MAX_CLAVES_MEMORIA)
        self.assertIn("confesiones", memoria)
        self.assertIn("secretos", memoria)

    def test_formatear_memoria_vacia(self):
        self.assertEqual(
            self.mod.formatear_memoria_para_prompt({}),
            "",
        )

    def test_cargar_y_guardar_memoria_usa_ruta_temporal(self):
        with tempfile.TemporaryDirectory() as td:
            original = self.mod.MEMORIA_PATH
            self.mod.MEMORIA_PATH = str(Path(td) / "memoria.json")
            try:
                datos = {"ciudad": "Torreón"}
                self.mod.guardar_memoria(datos)
                self.assertEqual(self.mod.cargar_memoria(), datos)
            finally:
                self.mod.MEMORIA_PATH = original


class TaskManagerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("model.task_manager", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_path = self.mod.TAREAS_PATH
        self.mod.TAREAS_PATH = str(Path(self.tmp.name) / "tareas.json")
        self.addCleanup(self._restore)

    def _restore(self):
        self.mod.TAREAS_PATH = self.old_path

    def test_cargar_tareas_sin_archivo_devuelve_lista_vacia(self):
        self.assertEqual(self.mod.cargar_tareas(), [])

    def test_guardar_y_cargar_tareas(self):
        datos = [{"id": 1, "descripcion": "Prueba", "timestamp": 0, "notificada": False}]
        self.mod.guardar_tareas(datos)
        self.assertEqual(self.mod.cargar_tareas(), datos)

    def test_agregar_tarea_crea_id_y_queda_sin_notificar(self):
        self.mod.agregar_tarea("Probar", time.time() + 3600)
        tareas = self.mod.cargar_tareas()
        self.assertEqual(len(tareas), 1)
        self.assertIsInstance(tareas[0]["id"], int)
        self.assertFalse(tareas[0]["notificada"])

    def test_convertir_primera_a_segunda_persona(self):
        casos = {
            "Tengo que hacer la tarea de física": "Tienes que hacer la tarea de física",
            "que tengo que irme a dormir": "que tienes que irte a dormir",
            "debo entregar mi reporte": "debes entregar tu reporte",
            "necesito comprar mis cosas": "necesitas comprar tus cosas",
            "mañana yo estudio": "mañana tú estudias",
            "estaba por salir conmigo": "estabas por salir contigo",
            "puedo repasar ndome algo": "puedes repasar ndome algo",
            "voy a estar bañándome": "vas a estar bañándote",
        }
        for origen, esperado in casos.items():
            with self.subTest(origen=origen):
                self.assertEqual(
                    self.mod.convertir_primera_a_segunda_persona(origen), esperado)

    def test_agregar_tarea_guarda_en_segunda_persona(self):
        self.mod.agregar_tarea("Tengo que irme a dormir", time.time() + 3600)
        tareas = self.mod.cargar_tareas()
        self.assertEqual(tareas[0]["descripcion"], "Tienes que irte a dormir")

    def test_obtener_tareas_vencidas_ignora_las_ya_notificadas(self):
        ahora = time.time()
        self.mod.guardar_tareas([
            {"id": 1, "descripcion": "Vencida", "timestamp": ahora - 10, "notificada": False},
            {"id": 2, "descripcion": "Ya avisada", "timestamp": ahora - 10, "notificada": True},
            {"id": 3, "descripcion": "Futura", "timestamp": ahora + 3600, "notificada": False},
        ])
        vencidas = self.mod.obtener_tareas_vencidas()
        self.assertEqual([x["id"] for x in vencidas], [1])

    def test_marcar_notificada(self):
        self.mod.guardar_tareas([
            {"id": 5, "descripcion": "Prueba", "timestamp": 0, "notificada": False}
        ])
        self.mod.marcar_notificada(5)
        self.assertTrue(self.mod.cargar_tareas()[0]["notificada"])

    def test_formatear_pendientes_sin_tareas(self):
        self.assertEqual(
            self.mod.formatear_pendientes_texto(),
            "No hay tareas pendientes.",
        )
