import json
import os
import tempfile
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.sessions import manager, search, store
from services.tools import cache_proyecto


class SessionsManagerTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.env = patch.dict(os.environ, {
            "ZERAIME_SESSIONS_DIR": str(self.root / "sessions")
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.ws = patch("utils.workspace.ruta_base", return_value=str(self.work))
        self.ws.start()
        self.addCleanup(self.ws.stop)
        manager.activar(False)
        self.addCleanup(manager.activar, False)

    def test_guardar_retomar_exacto_resumido_y_plan(self):
        sesion = manager.crear(titulo="Proyecto", objetivo="Hacer la web",
                               workspace=str(self.work))
        sid = sesion["id"]
        manager.agregar_mensaje(sid, "usuario", "Hola")
        manager.agregar_mensaje(sid, "ia", "Voy")
        manager.guardar_plan(sid, {"items": [
            {"texto": "Uno", "hecho": True},
            {"texto": "Dos", "hecho": False},
        ]})
        manager.guardar_notas(sid, {"clave": {"valor": "dato", "ts": 1}})
        manager.guardar_resumen(sid, "Resumen acumulado", tokens=4)
        exacto = manager.retomar(sid, "exacto")
        self.assertEqual([m["texto"] for m in exacto["mensajes"]],
                         ["Hola", "Voy"])
        self.assertIn("Resumen acumulado", exacto["resumen"])
        self.assertEqual(exacto["plan"]["items"][0]["texto"], "Uno")
        self.assertTrue((self.work / "cache" / "plan.json").exists())
        self.assertTrue((self.work / "cache" / "notas.json").exists())
        resumido = manager.retomar(sid, "resumido")
        self.assertEqual(resumido["mensajes"], [])
        self.assertIn("Resumen acumulado", resumido["resumen"])
        self.assertEqual(len(resumido["mensajes_todos"]), 2)
        solo_plan = manager.retomar(sid, "plan")
        self.assertEqual(solo_plan["mensajes"], [])
        self.assertEqual(solo_plan["plan"]["items"][1]["texto"], "Dos")

    def test_bifurcar_conserva_origen_y_copia_hasta_el_mensaje(self):
        sid = manager.crear(titulo="Original", objetivo="Objetivo")["id"]
        for texto in ("uno", "dos", "tres"):
            manager.agregar_mensaje(sid, "usuario", texto)
        manager.guardar_plan(sid, {"items": [{"texto": "Paso", "hecho": False}]})
        manager.guardar_notas(sid, {"nota": {"valor": "valor", "ts": 1}})
        copia = manager.bifurcar(sid, hasta=2, titulo="Rama")
        self.assertNotEqual(copia["id"], sid)
        self.assertEqual(copia["parent_id"], sid)
        self.assertEqual(len(manager.mensajes(copia["id"])), 2)
        self.assertEqual(len(manager.mensajes(sid)), 3)
        self.assertEqual(manager._leer_plan(copia["id"])["items"][0]["texto"], "Paso")
        self.assertEqual(manager._leer_notas(copia["id"])["nota"]["valor"], "valor")

    def test_compresion_gzip_y_busqueda(self):
        sid = manager.crear(titulo="Buscable", objetivo="Tema especial")["id"]
        manager.agregar_mensaje(sid, "usuario", "palabra unica zeta")
        manager.actualizar(sid, status="pausada")
        viejo = time.time() - 40 * 86400
        for nombre in (store.MESSAGES_NAME, store.EVENTS_NAME):
            os.utime(store.ruta(sid, nombre), (viejo, viejo))
        total = store.comprimir_sesion(sid, dias=30, solo_inactivas=False)
        self.assertGreaterEqual(total, 1)
        self.assertTrue(store.ruta(sid, store.MESSAGES_NAME + ".gz").exists())
        self.assertEqual(manager.mensajes(sid)[0]["texto"], "palabra unica zeta")
        resultados = search.buscar("zeta")
        self.assertTrue(any(r["id"] == sid for r in resultados))

    def test_exportar_e_importar(self):
        sid = manager.crear(titulo="Exportable", objetivo="Exportar")["id"]
        manager.agregar_mensaje(sid, "usuario", "contenido")
        manager.guardar_plan(sid, {"items": [{"texto": "Paso", "hecho": True}]})
        datos = manager.exportar_json(sid)
        texto = manager.exportar_markdown(sid)
        self.assertIn("Exportable", texto)
        nuevo = manager.importar(datos, sid="importada")
        self.assertEqual(nuevo["id"], "importada")
        self.assertEqual(manager.mensajes("importada")[0]["texto"], "contenido")
        self.assertEqual(manager._leer_plan("importada")["items"][0]["texto"], "Paso")

    def test_migrar_sesiones_legacy(self):
        cache = self.work / "cache"
        (cache / "mensajes").mkdir(parents=True)
        (cache / "context" / "20260101_000000").mkdir(parents=True)
        (cache / "sesiones.json").write_text(json.dumps({
            "20260101_000000": {
                "titulo": "Antigua",
                "objetivo_proyecto": "Objetivo viejo",
                "archivos": ["nota.txt"],
                "resumen": "resumen viejo",
                "ts_inicio": 1,
                "ts_ultimo": 2,
            }
        }), encoding="utf-8")
        (cache / "mensajes" / "20260101_000000.json").write_text(json.dumps([
            {"rol": "usuario", "texto": "hola viejo", "tipo": "usuario",
             "canal": "chat", "ts": 1},
        ]), encoding="utf-8")
        (cache / "plan.json").write_text(json.dumps({
            "items": [{"texto": "Antiguo", "hecho": True}]
        }), encoding="utf-8")
        (cache / "notas.json").write_text(json.dumps({
            "n": {"valor": "v", "ts": 1}
        }), encoding="utf-8")
        (cache / "context" / "20260101_000000" / "estado.json").write_text(
            json.dumps({"resumen": "contexto viejo", "tokens": 2}),
            encoding="utf-8")
        total = manager.migrar_legacy(str(self.work))
        self.assertEqual(total, 1)
        datos = manager.obtener("20260101_000000")
        self.assertEqual(datos["title"], "Antigua")
        self.assertEqual(manager.mensajes("20260101_000000")[0]["texto"], "hola viejo")
        self.assertIn("contexto viejo", manager.detalle("20260101_000000")["summary"])
        self.assertEqual(manager.migrar_legacy(str(self.work)), 0)

    def test_hooks_desde_cache_proyecto(self):
        manager.activar(True)
        sid = cache_proyecto.nueva_sesion("Objetivo desde cache")
        cache_proyecto.agregar_mensaje_sesion(sid, "usuario", "mensaje")
        cache_proyecto.guardar_plan({"items": [{"texto": "Paso", "hecho": False}]})
        cache_proyecto.guardar_nota("clave", "valor")
        cache_proyecto.guardar_sesion({"objetivo": "Objetivo desde cache",
                                       "resumen": "avance"})
        datos = manager.obtener(sid)
        self.assertTrue(datos)
        self.assertEqual(manager.mensajes(sid)[-1]["texto"], "mensaje")
        self.assertEqual(manager._leer_plan(sid)["items"][0]["texto"], "Paso")
        self.assertEqual(manager._leer_notas(sid)["clave"]["valor"], "valor")
        self.assertEqual(manager.detalle(sid)["summary"], "avance")

    def test_historial_largo_no_se_corta_a_400(self):
        sid = manager.crear(titulo="Larga", objetivo="Historial")["id"]
        manager.escribir_mensajes(sid, [
            {"rol": "usuario", "texto": f"mensaje {i}", "tipo": "usuario"}
            for i in range(450)
        ])
        self.assertEqual(len(manager.mensajes(sid)), 450)
        manager.retomar(sid)
        self.assertEqual(len(cache_proyecto.cargar_mensajes_sesion(sid)), 450)

    def test_eliminar_no_reaparece_al_migrar_el_workspace(self):
        manager.activar(True)
        sid = cache_proyecto.nueva_sesion("Sesión que se borra")
        cache_proyecto.agregar_mensaje_sesion(sid, "usuario", "contenido")
        self.assertTrue(manager.obtener(sid))
        manager.eliminar(sid)
        self.assertIsNone(manager.obtener(sid))
        self.assertTrue(store.esta_eliminada(sid))
        sesiones = json.loads((self.work / "cache" / "sesiones.json").read_text(
            encoding="utf-8"))
        self.assertNotIn(sid, sesiones)
        sesiones[sid] = {"titulo": "Sesión que se borra", "archivos": []}
        (self.work / "cache" / "sesiones.json").write_text(
            json.dumps(sesiones), encoding="utf-8")
        self.assertEqual(manager.migrar_legacy(str(self.work)), 0)
        self.assertIsNone(manager.obtener(sid))

    def test_id_invalido_no_escapa(self):
        with self.assertRaises(ValueError):
            store.carpeta("../fuera")
        with self.assertRaises(ValueError):
            manager.crear(sid="../fuera")
