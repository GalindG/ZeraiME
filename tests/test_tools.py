import json
import os
import re
import tempfile
import time
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


def setUpModule():
    """La puerta visual usa navegador real + visión (lento y dependiente del
    entorno): se desactiva en los tests del bucle. Se prueba aparte llamando
    ``_verificacion_visual_proyecto`` con capturas simuladas."""
    try:
        from services.tools import bucle as _bucle
        _bucle.VISUAL_GATE_ACTIVO = False
    except Exception:
        pass


class AutocorrectorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = importar("services.tools.registro", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.mod = importar("services.tools.autocorrector", cls)

    def setUp(self):
        self.cat.registrar_catalogo()

    def test_bateria_typos(self):
        casos = {
            "leer_archibo": "leer", "leer_archivo": "leer", "read": "leer",
            "ver": "leer", "rid": "leer", "abrir_archivo": "leer",
            "escribir": "crear", "write": "crear", "crear_archivo": "crear",
            "crear": "crear", "crear_archvo": "crear",
            "edit": "editar", "editar": "editar", "edtiar": "editar",
            "append": "agregar", "agregar": "agregar", "agregr": "agregar",
            "list": "listar", "ls": "listar", "dir": "listar",
            "buscar": "buscar", "grep": "buscar", "buscr": "buscar",
            "search": "buscar", "localizar": "localizar", "glob": "localizar",
            "find": "localizar", "move": "mover", "rename": "mover",
            "renombrar": "mover",
            "delete": "eliminar", "borrar": "eliminar", "remove": "eliminar",
            "verificar": "verificar", "verify": "verificar",
            "run": "ejecutar", "ejecutar": "ejecutar",
            "manifestar": None,   # inventada no debe resolver a cualquier cosa
            "recordar": "memoria_guardar", "web": "buscar_web",
        }
        fallos = []
        for entrada, esperado in casos.items():
            canon, ratio, motivo = self.mod.resolver_tool(entrada)
            if esperado is None:
                continue
            if canon != esperado:
                fallos.append((entrada, canon, esperado, round(ratio, 2), motivo))
        self.assertEqual(fallos, [], f"Correcciones fallidas: {fallos}")

    def test_autocorregir_completa_params(self):
        r = self.mod.autocorregir(
            {"nombre": "leer", "params": {"archivo": "notas.txt"}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["nombre"], "leer")
        self.assertIn("nombre", r["params"])

    def test_autocorregir_falta_param(self):
        r = self.mod.autocorregir({"nombre": "leer", "params": {}})
        self.assertFalse(r["ok"])
        self.assertIn("falta", r["error"].lower())

    def test_coaccion_tipos(self):
        self.assertTrue(self.mod.coaccionar("true", "boolean"))
        self.assertEqual(self.mod.coaccionar("3", "integer"), 3)
        self.assertEqual(self.mod.coaccionar("1-40", "range"), (1, 40))

    def test_salvage_texto_en_campo_archivo(self):
        # El modelo puso el texto viejo en 'nombre' (que es el ARCHIVO).
        r = self.mod.autocorregir({
            "nombre": "editar",
            "params": {"nombre": "anterior: x()\nnuevo: y()", "nuevo": "y()"}})
        self.assertFalse(r["ok"])
        self.assertIn("nombre del archivo", r["error"].lower())


class AsistenteLocalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.asistente_local", cls)

    def test_necesita_recordatorio(self):
        self.assertTrue(self.mod.necesita_recordatorio(4, 100, 0))
        self.assertTrue(self.mod.necesita_recordatorio(1, 3001, 0))
        self.assertTrue(self.mod.necesita_recordatorio(1, 100, 2))
        self.assertFalse(self.mod.necesita_recordatorio(1, 100, 0))

    def test_recordatorio_incluye_objetivo(self):
        texto = self.mod.construir_recordatorio(
            "crear tetris", "- [x] leer\n- [ ] crear", ["app.js"], "OK")
        self.assertIn("tetris", texto)
        self.assertIn("app.js", texto)

    def test_verificar_python_bueno(self):
        ok, _ = self.mod.verificar_estatico("python", "def f():\n    return 1\n")
        self.assertTrue(ok)

    def test_verificar_python_malo(self):
        ok, detalle = self.mod.verificar_estatico("python", "def f(:\n  pass")
        self.assertFalse(ok)
        self.assertTrue(detalle)

    def test_verificar_llaves_desbalanceadas(self):
        ok, detalle = self.mod.verificar_estatico(
            "java", "public class A { void m() { }")
        self.assertFalse(ok)
        self.assertIn("llave", detalle.lower())

    def test_cerca_abierta(self):
        self.assertTrue(self.mod.cerca_abierta("```python\nprint(1)"))
        self.assertFalse(self.mod.cerca_abierta("```python\nprint(1)\n```"))

    def test_recortar_duplicado(self):
        previo = "linea1\nlinea2\nlinea3"
        cont = "linea2\nlinea3\nlinea4"
        self.assertEqual(self.mod.recortar_duplicado(previo, cont), "linea4")

    def test_completar_codigo_cierra_cerca(self):
        texto = "```python\nprint(1)"
        rondas = {"n": 0}

        def gen(ancla):
            rondas["n"] += 1
            return "\nprint(2)\n```"

        res = self.mod.completar_codigo(texto, gen)
        self.assertFalse(self.mod.cerca_abierta(res))
        self.assertIn("print(2)", res)
        self.assertEqual(rondas["n"], 1)

    def test_completar_codigo_antiloop(self):
        texto = "```python\nX\nY"
        avisos = []
        res = self.mod.completar_codigo(
            texto, lambda ancla: "X", emitir=avisos.append)
        self.assertTrue(any(e.get("tipo") == "aviso" for e in avisos))
        self.assertTrue(self.mod.cerca_abierta(res))

    def test_completar_codigo_abort(self):
        texto = "```python\nprint(1)"
        res = self.mod.completar_codigo(
            texto, lambda ancla: "print(2)\n```", debe_detenerse=lambda: True)
        self.assertEqual(res, texto)


class ProtocoloTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.protocolo", cls)

    def test_una_linea(self):
        llamadas = self.mod.extraer_llamadas(
            "Voy: [TOOL: leer | archivo: notas.txt | lineas: 1-40] listo")
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0]["nombre"], "leer")
        self.assertEqual(llamadas[0]["params"]["archivo"], "notas.txt")

    def test_multilinea(self):
        texto = ("[TOOL]\n"
                 "nombre: editar\n"
                 "archivo: main.py\n"
                 "anterior: print(x)\n"
                 "nuevo: print(y)\n"
                 "[/TOOL]")
        llamadas = self.mod.extraer_llamadas(texto)
        self.assertEqual(llamadas[0]["nombre"], "editar")
        self.assertEqual(llamadas[0]["params"]["nuevo"], "print(y)")

    def test_separador_igual(self):
        llamadas = self.mod.extraer_llamadas("[TOOL: leer | archivo = a.txt]")
        self.assertEqual(llamadas[0]["nombre"], "leer")
        self.assertEqual(llamadas[0]["params"]["archivo"], "a.txt")

    def test_una_linea_json_anidado_y_texto_extra(self):
        texto = ('Voy: [TOOL: ui_web | archivo: index.html | acciones: '
                 '[{"click":"#b"},{"assert_text":{"selector":"#out",'
                 '"texto":"ok"}}]] listo')
        llamadas = self.mod.extraer_llamadas(texto)
        self.assertEqual(len(llamadas), 1)
        acciones = llamadas[0]["params"]["acciones"]
        self.assertEqual(json.loads(acciones), [
            {"click": "#b"},
            {"assert_text": {"selector": "#out", "texto": "ok"}},
        ])

    def test_acciones_texto_con_pipe_no_se_corta(self):
        texto = ('[TOOL: ui_web | archivo: index.html | acciones: '
                 '[{"click":"#b"},{"assert_text":{"selector":"#out",'
                 '"texto":"a | b"}}]]')
        llamadas = self.mod.extraer_llamadas(texto)
        acciones = llamadas[0]["params"]["acciones"]
        self.assertIn("a | b", acciones)
        self.assertEqual(json.loads(acciones)[1]["assert_text"]["texto"],
                         "a | b")

    def test_parsear_acciones_repara_cierre_faltante(self):
        acciones, error = self.mod.parsear_acciones('[{"click":"#b"}')
        self.assertEqual(error, "")
        self.assertEqual(acciones, [{"click": "#b"}])

    def test_sin_llamadas(self):
        self.assertEqual(self.mod.extraer_llamadas("hola mundo"), [])

    def test_limpiar_bloques(self):
        texto = "hola [TOOL: leer | archivo: a.txt] adios"
        limpio = self.mod.limpiar_bloques(texto)
        self.assertNotIn("[TOOL", limpio)
        self.assertIn("hola", limpio)
        self.assertIn("adios", limpio)

    def test_bloque_multilinea_con_codigo(self):
        texto = ("[TOOL]\n"
                 "nombre: crear\n"
                 "archivo: juego.js\n"
                 "contenido:\n"
                 "const piezas = [[1,2],[3,4]];\n"
                 "function f() { if (a | b) { g[0] = 1; } }\n"
                 "[/TOOL]\nListo.")
        llamadas = self.mod.extraer_llamadas(texto)
        self.assertEqual(len(llamadas), 1)
        params = llamadas[0]["params"]
        contenido = params.get("contenido") or params.get("texto")
        self.assertIn("const piezas = [[1,2],[3,4]];", contenido)
        self.assertIn("a | b", contenido)

    def test_bloque_multilinea_clave_falsa_no_corta(self):
        # Una línea de código tipo "nombre: x" dentro del contenido no debe
        # interpretarse como otra clave.
        texto = ("[TOOL]\nnombre: crear\narchivo: a.py\ncontenido:\n"
                 "d = {}\n# nombre: comentario\nprint(d)\n[/TOOL]")
        llamadas = self.mod.extraer_llamadas(texto)
        contenido = llamadas[0]["params"].get("contenido", "")
        self.assertIn("# nombre: comentario", contenido)
        self.assertIn("print(d)", contenido)

    def test_limpiar_bloque_incompleto_al_final(self):
        parcial = ("escribiendo... [TOOL]\nnombre: crear\narchivo: a.py\n"
                   "contenido:\nprint(1)")
        limpio = self.mod.limpiar_bloques(parcial)
        self.assertNotIn("[TOOL", limpio)
        self.assertIn("escribiendo", limpio)


class CacheProyectoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.cache_proyecto", cls)
        cls.plan = importar("services.tools.plan", cls)
        cls.ws = importar("utils.workspace", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_carpeta_cache_en_workspace(self):
        ruta = self.mod.ruta_cache()
        self.assertTrue(os.path.isdir(ruta))
        self.assertEqual(os.path.basename(ruta), "cache")
        self.assertEqual(os.path.dirname(ruta), os.path.abspath(self.tmp.name))

    def test_plan_persiste(self):
        p = self.plan.Plan()
        p.crear(["paso uno", "paso dos"])
        p.marcar("paso uno")
        self.assertTrue(self.mod.guardar_plan(p))
        datos = self.mod.cargar_plan_dict()
        self.assertTrue(datos["items"][0]["hecho"])
        self.assertFalse(datos["items"][1]["hecho"])
        p2 = self.plan.Plan.from_dict(datos)
        self.assertEqual(len(p2.items), 2)

    def test_notas(self):
        self.assertTrue(self.mod.guardar_nota("decision", "usar canvas 2d"))
        self.assertEqual(self.mod.leer_nota("decision")["valor"],
                         "usar canvas 2d")
        self.assertIn("decision", self.mod.resumen_para_prompt())
        self.assertTrue(self.mod.eliminar_nota("decision"))
        self.assertIsNone(self.mod.leer_nota("decision"))

    def test_sesion(self):
        self.mod.guardar_sesion({"objetivo": "tetris",
                                 "archivos": ["tetris.js"]})
        s = self.mod.cargar_sesion()
        self.assertEqual(s["objetivo"], "tetris")
        self.assertIn("tetris", self.mod.resumen_para_prompt())

    def test_conserva_archivos_si_el_turno_no_toca_nada(self):
        # Un turno fallido (sin archivos) NO debe borrar la lista del proyecto.
        self.mod.guardar_sesion({"objetivo": "tetris",
                                 "archivos": ["tetris.js"]})
        self.mod.guardar_sesion({"objetivo": "corrígelo", "archivos": []})
        s = self.mod.cargar_sesion()
        self.assertEqual(s["objetivo"], "corrígelo")
        self.assertEqual(s["archivos"], ["tetris.js"])

    def test_historial_de_sesiones_y_retomar(self):
        self.mod.guardar_sesion({"objetivo": "haz un juego de naves",
                                 "archivos": ["naves.js"]})
        sesiones = self.mod.listar_sesiones()
        self.assertTrue(sesiones)
        sid = sesiones[0]["id"]
        self.assertIn("naves.js", sesiones[0]["archivos"])
        self.assertTrue(sesiones[0]["activa"])

        otra = self.mod.nueva_sesion("otro proyecto")
        self.assertNotEqual(otra, sid)

        s = self.mod.retomar_sesion(sid)
        self.assertEqual(s["id"], sid)
        # Restaura el contexto en cache/sesion.json para el siguiente turno.
        actual = self.mod.cargar_sesion()
        self.assertEqual(actual["archivos"], ["naves.js"])
        self.assertIn("haz un juego", actual["objetivo_proyecto"])
        # Marca de continuación consumible una sola vez.
        self.assertTrue(self.mod.consumir_marcador_continuacion())
        self.assertFalse(self.mod.consumir_marcador_continuacion())


class PermisosTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.permisos", cls)
        cls.cat = importar("services.tools.catalogo", cls)

    def setUp(self):
        self.cat.registrar_catalogo()

    def test_escrituras_sandbox_auto(self):
        for nombre in ("crear", "editar", "agregar", "mover", "mkdir",
                       "renombrar", "notas_guardar", "plan"):
            self.assertFalse(self.mod.tool_requiere_confirmacion(nombre),
                             f"{nombre} debería ser auto")

    def test_eliminar_sigue_pidiendo_permiso(self):
        self.assertTrue(self.mod.tool_requiere_confirmacion("eliminar"))


class TrazaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.traza", cls)

    def test_eventos_y_emision(self):
        recibidos = []
        tr = self.mod.Traza(emitir=recibidos.append, guardar_log=False)
        tr.pensamiento("pienso", 1)
        tr.tool_inicio("leer", {"nombre": "a.txt"}, 1)
        tr.tool_fin("leer", True, "ok", 0.1, 1)
        tr.verificacion(True, "compila", 2)
        tr.plan([{"texto": "x", "hecho": False}], 2)
        tipos = [e["tipo"] for e in tr.eventos]
        self.assertEqual(tipos, ["pensamiento", "tool_inicio", "tool_fin",
                                 "verificacion", "plan"])
        self.assertEqual(len(recibidos), 5)

    def test_tool_fin_trunca_resultado(self):
        tr = self.mod.Traza(guardar_log=False)
        ev = tr.tool_fin("leer", True, "x" * 5000, 0.0, 1)
        self.assertLessEqual(len(ev["resultado"]), 3000)


class PlanTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.plan", cls)

    def test_plan_crear_marcar(self):
        p = self.mod.Plan()
        p.crear(["leer", "editar", "verificar"])
        self.assertEqual(len(p.items), 3)
        p.marcar("editar")
        self.assertTrue(p.items[1]["hecho"])
        self.assertIn("[x] editar", p.texto())

    def test_marcar_prioriza_pendiente_sobre_subcadena(self):
        p = self.mod.Plan()
        p.crear(["Reiniciar juego", "Iniciar juego"])
        p.marcar("Reiniciar juego")
        self.assertTrue(p.marcar("Iniciar juego"))
        # NO debe re-marcar "Reiniciar juego" (ya hecho) sino el pendiente
        self.assertTrue(p.items[0]["hecho"])
        self.assertTrue(p.items[1]["hecho"])

    def test_marcar_exacto_gana(self):
        p = self.mod.Plan()
        p.crear(["crear archivo x", "archivo x"])
        p.marcar("archivo x")
        self.assertFalse(p.items[0]["hecho"])
        self.assertTrue(p.items[1]["hecho"])


class BucleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.ws = importar("utils.workspace", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        with open(os.path.join(self.tmp.name, "notas.txt"), "w",
                  encoding="utf-8") as f:
            f.write("hola mundo")

    def test_leer_y_responder(self):
        secuencia = iter([
            "[TOOL: leer | archivo: notas.txt]",
            "Listo, ya lo leí.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "lee notas.txt"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, pedir_permiso=lambda n, p: True)
        self.assertIn("Listo", res["respuesta"])
        self.assertEqual(res["pasos"], 2)
        tipos = [e["tipo"] for e in eventos]
        self.assertIn("tool_inicio", tipos)
        self.assertIn("tool_fin", tipos)

    def test_lectura_repetida_permitida(self):
        # Releer el MISMO archivo está permitido: no debe avisar ni cortar.
        secuencia = iter([
            "[TOOL: leer | archivo: notas.txt]",
            "[TOOL: leer | archivo: notas.txt]",
            "[TOOL: leer | archivo: notas.txt]",
            "Listo, revisé el archivo.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "lee notas.txt"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, pedir_permiso=lambda n, p: True)
        self.assertIn("Listo", res["respuesta"])
        avisos = [e.get("texto", "") for e in eventos if e["tipo"] == "aviso"]
        self.assertFalse(any("lectura repetida" in a.lower() for a in avisos))

    def test_leer_cualquier_extension_y_sin_extension(self):
        with open(os.path.join(self.tmp.name, "App.vue"), "w",
                  encoding="utf-8") as f:
            f.write("<template><div>hola</div></template>")
        with open(os.path.join(self.tmp.name, "Dockerfile"), "w",
                  encoding="utf-8") as f:
            f.write("FROM alpine\n")
        out = self.cat._h_leer({"nombre": "App.vue"})
        self.assertIn("<template>", out)
        out2 = self.cat._h_leer({"nombre": "Dockerfile"})
        self.assertIn("FROM alpine", out2)

    def test_extension_desde_lenguaje(self):
        self.assertEqual(self.mod._extension_desde_lenguaje("vue"), ".vue")
        self.assertEqual(self.mod._extension_desde_lenguaje("glsl"), ".glsl")
        self.assertEqual(self.mod._extension_desde_lenguaje("dart"), ".dart")
        self.assertEqual(self.mod._extension_desde_lenguaje("texto"), ".txt")
        self.assertEqual(self.mod._extension_desde_lenguaje(""), "")

    def test_narracion_no_es_respuesta_final(self):
        secuencia = iter([
            "Voy a leer el resto del archivo para ver qué falta.",
            "Ya terminé de revisar.",
        ])
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "revisa notas.txt"}],
            generar=lambda msgs: next(secuencia),
            pedir_permiso=lambda n, p: True)
        self.assertNotIn("Voy a leer", res["respuesta"])
        self.assertIn("termin", res["respuesta"].lower())

    def test_lectura_completa_sin_truncar(self):
        grande = "linea " + ("x" * 6000) + "\n"
        with open(os.path.join(self.tmp.name, "grande.txt"), "w",
                  encoding="utf-8") as f:
            f.write(grande)
        capturado = []
        estado = {"n": 0}

        def gen(msgs):
            capturado.append([dict(m) for m in msgs])
            estado["n"] += 1
            if estado["n"] == 1:
                return "[TOOL: leer | archivo: grande.txt]"
            return "Listo."

        self.mod.ejecutar_tarea(
            [{"role": "user", "content": "lee grande.txt"}],
            generar=gen, pedir_permiso=lambda n, p: True)
        tool_msgs = [m for m in capturado[-1] if m.get("role") == "tool"]
        self.assertTrue(tool_msgs)
        self.assertIn("x" * 6000, tool_msgs[-1]["content"])

    def test_leer_numerado_y_rango(self):
        with open(os.path.join(self.tmp.name, "n.txt"), "w",
                  encoding="utf-8") as f:
            f.write("uno\ndos\ntres\n")
        out = self.cat._h_leer({"nombre": "n.txt", "numerado": True})
        self.assertIn("1| uno", out)
        self.assertIn("3| tres", out)
        self.assertIn("[fin de n.txt", out)
        out2 = self.cat._h_leer({"nombre": "n.txt", "lineas": (2, 3)})
        self.assertIn("dos", out2)
        self.assertNotIn("uno", out2)

    def test_followup_continuacion_es_construccion(self):
        self.assertTrue(self.mod._es_tarea_construccion(
            "pero terminalo, continua"))
        self.assertTrue(self.mod._es_tarea_construccion("corrige los autos"))

    def _escribir_proyecto_roto(self):
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as f:
            f.write('<!DOCTYPE html><html><body>'
                    '<div id="app"></div>'
                    '<button id="go">Ir</button>'
                    '<script src="game.js"></script></body></html>')
        with open(os.path.join(self.tmp.name, "game.js"), "w",
                  encoding="utf-8") as f:
            f.write("document.getElementById('app').classList.add('panel');\n"
                    "document.getElementById('go')"
                    ".addEventListener('click', startGame);\n")
        with open(os.path.join(self.tmp.name, "style.css"), "w",
                  encoding="utf-8") as f:
            f.write(".otra{color:red}\n")

    def test_verificacion_entrega_api_detecta_contratos_rotos(self):
        self._escribir_proyecto_roto()
        probs = self.mod._verificacion_entrega_api(
            ["index.html", "game.js", "style.css"], None, 1)
        texto = " ".join(probs).lower()
        self.assertIn("panel", texto)          # clase JS ausente en CSS/HTML
        self.assertIn("startgame", texto)      # handler no definido

    def test_entrega_api_ve_css_embebido_en_html(self):
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as f:
            f.write('<html><head><style>#salida.ok{color:#0f0}</style>'
                    '</head><body><p id="salida"></p>'
                    '<script src="app.js"></script></body></html>')
        with open(os.path.join(self.tmp.name, "app.js"), "w",
                  encoding="utf-8") as f:
            f.write("document.getElementById('salida')"
                    ".classList.add('ok');\n")
        probs = self.mod._verificacion_entrega_api(
            ["index.html", "app.js"], None, 1)
        self.assertFalse(any("'ok'" in p for p in probs), probs)

    def test_consistencia_acepta_static_de_servidor(self):
        base = os.path.join(self.tmp.name, "GITHUB_MCP_AERO")
        os.makedirs(os.path.join(base, "templates"), exist_ok=True)
        os.makedirs(os.path.join(base, "static"), exist_ok=True)
        with open(os.path.join(base, "templates", "index.html"), "w",
                  encoding="utf-8") as f:
            f.write('<script src="/static/dashboard.js"></script>')
        with open(os.path.join(base, "static", "dashboard.js"), "w",
                  encoding="utf-8") as f:
            f.write("console.log(1);\n")
        probs = self.mod._chequear_consistencia_proyecto([
            "GITHUB_MCP_AERO/templates/index.html",
            "GITHUB_MCP_AERO/static/dashboard.js",
        ])
        self.assertFalse(any("no existe" in p for p in probs), probs)

    def test_python_venv_proyecto_detecta_venv(self):
        base = os.path.join(self.tmp.name, "GITHUB_MCP_AERO",
                            "venv", "Scripts")
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "python.exe"), "w",
                  encoding="utf-8") as f:
            f.write("")
        ruta = self.mod._python_venv_proyecto(
            ["GITHUB_MCP_AERO/app.py"])
        self.assertTrue(ruta.lower().endswith("python.exe"))

    def test_es_proyecto_servidor(self):
        base = os.path.join(self.tmp.name, "GITHUB_MCP_AERO")
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "main.py"), "w",
                  encoding="utf-8") as f:
            f.write("from fastapi import FastAPI\napp = FastAPI()\n")
        self.assertTrue(self.mod._es_proyecto_servidor(
            ["GITHUB_MCP_AERO/templates/index.html"]))
        self.assertTrue(self.mod._es_proyecto_servidor(
            ["GITHUB_MCP_AERO/main.py"]))
        self.assertFalse(self.mod._es_proyecto_servidor(
            ["index.html", "app.js"]))

    def test_puerta_calidad_api_incluye_contrato(self):
        from services.tools.traza import Traza
        self._escribir_proyecto_roto()
        tr = Traza(guardar_log=False)
        probs_api = self.mod._puerta_de_calidad(
            ["index.html", "game.js", "style.css"], tr, 1, es_api=True)
        probs_local = self.mod._puerta_de_calidad(
            ["index.html", "game.js", "style.css"], tr, 1, es_api=False)
        self.assertTrue(any("panel" in p.lower() for p in probs_api))
        self.assertFalse(any("panel" in p.lower() for p in probs_local))

    def test_reconocimiento_no_mata_la_tarea(self):
        # Leer archivos DISTINTOS (diagnóstico) es progreso: el bucle no debe
        # rendirse tras 3 pasos sin escribir (regresión del "sin avances").
        for n in ("a.txt", "b.txt", "c.txt", "d.txt"):
            with open(os.path.join(self.tmp.name, n), "w",
                      encoding="utf-8") as f:
                f.write("contenido de " + n)
        secuencia = iter([
            "[TOOL: leer | archivo: a.txt]",
            "[TOOL: leer | archivo: b.txt]",
            "[TOOL: leer | archivo: c.txt]",
            "[TOOL: leer | archivo: d.txt]",
            "[TOOL: crear | nombre: nuevo.txt | contenido: hola]",
            "Listo, lo creé.",
        ])
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "revisa los archivos y crea nuevo.txt"}],
            generar=lambda msgs: next(secuencia),
            pedir_permiso=lambda n, p: True)
        self.assertIn("nuevo.txt", res.get("archivos", []))
        self.assertTrue(os.path.exists(
            os.path.join(self.tmp.name, "nuevo.txt")))

    def test_reintenta_generacion_ante_fallo_transitorio(self):
        # Un fallo de conexión NO debe abandonar la tarea: se reintenta.
        estado = {"n": 0}

        def gen(msgs):
            estado["n"] += 1
            if estado["n"] == 1:
                raise RuntimeError("conexión perdida")
            if estado["n"] == 2:
                return "[TOOL: crear | nombre: reintento.txt | contenido: ok]"
            return "Listo."

        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "crea reintento.txt"}],
            generar=gen, pedir_permiso=lambda n, p: True)
        self.assertTrue(os.path.exists(
            os.path.join(self.tmp.name, "reintento.txt")))
        self.assertIn("reintento.txt", res.get("archivos", []))

    def test_detecta_error_de_conexion(self):
        api = importar("services.api_client", self)
        self.assertTrue(self.mod._es_error_de_conexion(
            api.ErrorAPI("No se pudo conectar con la API: getaddrinfo failed")))
        self.assertTrue(self.mod._es_error_de_conexion(
            api.ErrorAPI("La API respondió 503: service unavailable")))
        self.assertFalse(self.mod._es_error_de_conexion(
            api.ErrorAPI("La API respondió 401: invalid api key")))

    def test_construccion_reconoce_acentos(self):
        self.assertTrue(self.mod._es_tarea_construccion("corrígelo"))
        self.assertTrue(self.mod._es_tarea_construccion("arréglalo porfa"))

    def test_revision_visual_humana(self):
        vv = importar("services.tools.verificador_visual", self)
        self.mod.VISUAL_APROBACION_ACTIVA = True

        def fake_capturar(html, max_estados=1, analizar=True):
            return [{"estado": 0, "etiqueta": "carga", "acciones": [],
                     "png": "C:/x/p.png",
                     "analisis": {"renderizado": True, "puntaje": 3,
                                  "descripcion": "ok",
                                  "criticas": ["mas detalle"]}}]

        with patch.object(vv, "navegador_disponible", return_value=True), \
                patch.object(vv, "capturar_pagina", side_effect=fake_capturar):
            # Sin callback → aprobado, no bloquea.
            self.assertTrue(self.mod._revision_visual_humana(
                ["i.html"], None, 1, None)[0])
            # Con callback que rechaza → devuelve (False, motivo).
            aprob, motivo, _png = self.mod._revision_visual_humana(
                ["i.html"], None, 1, lambda p, c: (False, "muy simple"))
            self.assertFalse(aprob)
            self.assertEqual(motivo, "muy simple")

    def test_revision_servidor_captura_fresca_y_rechaza_json(self):
        nav = importar("services.tools.navegador", self)
        self.mod.VISUAL_APROBACION_ACTIVA = True
        self.addCleanup(setattr, self.mod, "VISUAL_APROBACION_ACTIVA", True)
        png_ok = os.path.join(self.tmp.name, "fresca.png")
        llamadas = []

        def fake_ui(**kwargs):
            llamadas.append(kwargs)
            return {"ok": True, "es_json": False, "capturas": [png_ok]}

        with patch.object(self.mod, "_url_servidor_activo",
                          return_value="http://127.0.0.1:8000"), \
                patch.object(nav, "ejecutar_ui", side_effect=fake_ui):
            aprob, _motivo, png = self.mod._revision_visual_humana(
                ["templates/index.html"], None, 1,
                lambda p, c: (True, "ok"))
        self.assertTrue(aprob)
        self.assertEqual(png, png_ok)
        self.assertEqual(llamadas[0]["url"], "http://127.0.0.1:8000/")

        llamadas_cb = []

        def fake_json(**kwargs):
            return {"ok": True, "es_json": True,
                    "capturas": [os.path.join(self.tmp.name, "viejo.png")]}

        with patch.object(self.mod, "_url_servidor_activo",
                          return_value="http://127.0.0.1:8000"), \
                patch.object(nav, "ejecutar_ui", side_effect=fake_json):
            aprob, _motivo, png = self.mod._revision_visual_humana(
                ["templates/index.html"], None, 1,
                lambda p, c: llamadas_cb.append(p) or (True, ""))
        self.assertTrue(aprob)
        self.assertEqual(llamadas_cb, [])
        self.assertEqual(png, "")

    def test_aprobacion_se_ofrece_al_entregar(self):
        # La ventana de aprobación debe invocarse al entregar (sin depender
        # de que no haya problemas), siempre que haya un HTML.
        vv = importar("services.tools.verificador_visual", self)
        self.mod.VISUAL_APROBACION_ACTIVA = True
        self.addCleanup(setattr, self.mod, "VISUAL_APROBACION_ACTIVA", True)
        llamadas = {"n": 0}

        def fake_capturar(html, max_estados=1, analizar=True):
            return [{"estado": 0, "etiqueta": "carga", "acciones": [],
                     "png": os.path.join(self.tmp.name, "cap.png"),
                     "analisis": {}}]

        def revisar(png, critica):
            llamadas["n"] += 1
            return True, ""

        secuencia = iter([
            "[TOOL: crear | nombre: pagina.html | contenido: "
            "<!DOCTYPE html><html><body><h1>Hola</h1></body></html>]",
            "Listo.",
        ])
        with patch.object(self.mod, "_puerta_de_calidad", return_value=[]), \
                patch.object(vv, "navegador_disponible", return_value=True), \
                patch.object(vv, "capturar_pagina", side_effect=fake_capturar):
            self.mod.ejecutar_tarea(
                [{"role": "user", "content": "haz una pagina"}],
                generar=lambda msgs: next(secuencia),
                pedir_permiso=lambda n, p: True,
                objetivo="haz una pagina html",
                revisar_visual_cb=revisar)
        self.assertGreaterEqual(llamadas["n"], 1)

    def test_permiso_denegado(self):
        # crear/editar ya NO piden permiso (sandbox); eliminar sí.
        with open(os.path.join(self.tmp.name, "viejo.txt"), "w",
                  encoding="utf-8") as f:
            f.write("adios")
        secuencia = iter([
            "[TOOL: eliminar | nombre: viejo.txt]",
            "No pude borrar el archivo.",
        ])
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "borra viejo.txt"}],
            generar=lambda msgs: next(secuencia),
            pedir_permiso=lambda n, p: False)
        self.assertIn("No pude", res["respuesta"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "viejo.txt")))

    def test_crear_sin_permiso_funciona(self):
        # Las escrituras dentro del sandbox se auto-aprueban aunque nadie
        # atienda el diálogo de permiso (antes se denegaban por timeout).
        secuencia = iter([
            "[TOOL: crear | nombre: x.txt | contenido: hola]",
            "Archivo creado.",
        ])
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "crea x.txt"}],
            generar=lambda msgs: next(secuencia),
            pedir_permiso=None, objetivo="crea x.txt")
        self.assertIn("Archivo creado", res["respuesta"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "x.txt")))
        self.assertIn("x.txt", res.get("archivos", []))

    def test_tope_de_pasos(self):
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "loop"}],
            generar=lambda msgs: "[TOOL: listar]",
            max_pasos=3, pedir_permiso=lambda n, p: True)
        self.assertTrue(res["agotado"])
        self.assertEqual(res["pasos"], 3)

    def test_debe_detenerse_corta(self):
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "loop"}],
            generar=lambda msgs: "[TOOL: listar]",
            max_pasos=6, debe_detenerse=lambda: True,
            pedir_permiso=lambda n, p: True)
        self.assertEqual(res["eventos"][-1]["tipo"] if res["eventos"] else "", "fin")

    def test_cache_proyecto_se_inyecta_al_iniciar(self):
        from services.tools import cache_proyecto
        cache_proyecto.guardar_nota("decision", "usar canvas 2d")
        vistos = []

        def generar(msgs):
            vistos.append([m.get("content", "") for m in msgs])
            return "Listo."

        self.mod.ejecutar_tarea(
            [{"role": "user", "content": "continua el proyecto"}],
            generar=generar, objetivo="continua el proyecto")
        unidos = "\n".join(vistos[0])
        self.assertIn("MEMORIA DEL PROYECTO", unidos)
        self.assertIn("usar canvas 2d", unidos)

    def test_negativa_se_contraargumenta(self):
        self.assertTrue(self.mod.es_negativa_construccion(
            "Lo siento, pero como asistente de inteligencia artificial, "
            "no puedo proporcionar código completo."))
        self.assertFalse(self.mod.es_negativa_construccion(
            "Listo, creé el archivo juego.html con el código completo."))
        secuencia = iter([
            "Lo siento, como inteligencia artificial no puedo crear archivos "
            "con código completo.",
            "[TOOL]\nnombre: crear\narchivo: ok.txt\ncontenido:\nprint(1)\n[/TOOL]",
            "Archivo creado.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego en python")
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "ok.txt")))
        self.assertTrue(any(e.get("tipo") == "aviso" and "negó" in e.get("texto", "")
                            for e in eventos))

    def test_rescate_de_codigo_inline(self):
        codigo = "function f() {\n" + "\n".join(
            f"    console.log({i});" for i in range(20)) + "\n}"
        secuencia = iter([
            "Aquí está el código:\n```javascript\n" + codigo + "\n```\n",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego en javascript")
        self.assertTrue(res.get("archivos"), "el rescate debió guardar el archivo")
        nombre = res["archivos"][0]
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, nombre)))
        tipos = [e["tipo"] for e in eventos]
        self.assertIn("archivo", tipos)
        # la respuesta final es el cierre limpio, no la negativa/eco
        self.assertIn("Guardé", res["respuesta"])

    def test_plan_marcar_sin_archivos_se_rechaza(self):
        secuencia = iter([
            "[TOOL: plan | items: crear archivo juego.html]\n"
            "[TOOL: plan_marcar | texto: crear archivo juego.html]",
            "[TOOL]\nnombre: crear\narchivo: juego.html\ncontenido:\n<h1>hi</h1>\n[/TOOL]",
            "Listo.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego html")
        # el marcado tramposo se rechazó: el plan NO quedó completo sin archivo
        planes = [e for e in eventos if e["tipo"] == "plan"]
        self.assertTrue(planes)
        primer_plan_items = planes[0]["items"]
        self.assertFalse(primer_plan_items[0]["hecho"],
                         "no debió marcar 'crear archivo' sin haberlo creado")
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "juego.html")))

    def test_plan_completo_se_retoma_y_permite_cerrar(self):
        from services.tools import cache_proyecto
        from services.tools.plan import Plan
        os.makedirs(os.path.join(self.tmp.name, "PROY"), exist_ok=True)
        with open(os.path.join(self.tmp.name, "PROY", "main.py"), "w",
                  encoding="utf-8") as f:
            f.write("print(1)\n")
        sid = cache_proyecto.nueva_sesion("Proyecto PROY", canal="tecnico")
        cache_proyecto.registrar_archivo_sesion("PROY/main.py")
        p = Plan()
        p.crear("a; b")
        p.marcar("a")
        p.marcar("b")
        cache_proyecto.guardar_plan(p)
        cache_proyecto.actualizar_plan_sesion(p)
        cache_proyecto.agregar_mensaje_sesion(
            sid, "usuario", "continua", tipo="tecnico")
        cache_proyecto.retomar_sesion(sid)

        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "continua"}],
            generar=lambda _msgs: "Listo.",
            emitir=eventos.append, objetivo="continua", max_pasos=3,
            es_api=False)
        planes = [e for e in eventos if e.get("tipo") == "plan"]
        self.assertTrue(planes)
        self.assertTrue(all(it["hecho"] for it in planes[0]["items"]))
        self.assertEqual(res.get("respuesta"), "Listo.")
        self.assertFalse(any(
            "sin CORREGIR" in str(e.get("texto", ""))
            for e in eventos if e.get("tipo") == "aviso"))

    def test_gate_servidor_sin_reinicio(self):
        self.assertTrue(self.mod._problema_servidor_sin_reinicio(
            True, True, False))
        self.assertFalse(self.mod._problema_servidor_sin_reinicio(
            True, False, False))
        self.assertFalse(self.mod._problema_servidor_sin_reinicio(
            True, True, True))
        self.assertFalse(self.mod._problema_servidor_sin_reinicio(
            False, True, False))

class ReparacionNombreTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = importar("services.tools.catalogo", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_inferir_extension_por_contenido(self):
        f = self.cat._inferir_extension_contenido
        self.assertEqual(f("<!DOCTYPE html>\n<html><body></body></html>"), ".html")
        self.assertEqual(f("let x = document.getElementById('a');"), ".js")
        self.assertEqual(f("function f() { return 1; }"), ".js")
        self.assertEqual(f("def f():\n    return 1"), ".py")
        self.assertEqual(f("{\n  \"a\": 1\n}"), ".json")
        self.assertEqual(f("texto suelto sin codigo"), "")

    def test_continuidad_con_sesion_anterior(self):
        # La continuidad exige que el archivo exista y el contenido nuevo se
        # le parezca (>=25% de líneas): así se "actualiza" sin pisar otros.
        with open(os.path.join(self.tmp.name, "juego.html"), "w",
                  encoding="utf-8") as fh:
            fh.write("<!DOCTYPE html>\n<html>\n<body>\n<canvas id='x'></canvas>\n</body>\n</html>\n")
        with open(os.path.join(self.tmp.name, "juego.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let canvas = document.getElementById('x');\nlet ctx = canvas.getContext('2d');\n")
        self.cache.guardar_sesion({"objetivo": "tetris",
                                   "archivos": ["juego.html", "juego.js"]})
        nombre_html = self.cat._reparar_nombre_archivo(
            "contenido:\n<!DOCTYPE html>\n<html>\n<body>\n<canvas id='x'></canvas>\n<div>extra</div>\n</body>\n</html>", "")
        self.assertEqual(nombre_html, "juego.html")
        nombre_js = self.cat._reparar_nombre_archivo(
            "contenido:\nlet canvas = document.getElementById('x');\nlet ctx = canvas.getContext('2d');\nlet nivel = 1;", "")
        self.assertEqual(nombre_js, "juego.js")

    def test_nombre_valido_no_se_toca(self):
        self.assertEqual(self.cat._reparar_nombre_archivo("notas.txt", "x"),
                         "notas.txt")

    def test_extraer_rel_de_resultado(self):
        f = self.mod._extraer_rel_de_resultado
        self.assertEqual(f("OK juego.html (sobrescrito)"), "juego.html")
        self.assertEqual(f("OK juego.html\n(AVISO: nombre inválido)"),
                         "juego.html")
        self.assertEqual(f("OK mi archivo.txt"), "mi archivo.txt")
        self.assertIsNone(f("ERROR: no pude"))
        self.assertIsNone(f(""))

    def test_consistencia_div_en_vez_de_canvas(self):
        html = ('<!DOCTYPE html>\n<html><body>\n'
                '<div id="tetris"></div>\n'
                '<script src="juego.js"></script>\n</body></html>')
        js = ("let c = document.getElementById('tetris');\n"
              "let ctx = c.getContext('2d');\n")
        with open(os.path.join(self.tmp.name, "juego.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "juego.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        problemas = self.mod._chequear_consistencia_proyecto(["juego.html"])
        self.assertTrue(any("canvas" in p.lower() for p in problemas),
                        f"debió detectar div-vs-canvas: {problemas}")

    def test_consistencia_script_faltante(self):
        html = '<html><body><script src="noexiste.js"></script></body></html>'
        with open(os.path.join(self.tmp.name, "a.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "b.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let x = 1;")
        problemas = self.mod._chequear_consistencia_proyecto(["a.html", "b.js"])
        self.assertTrue(any("noexiste.js" in p for p in problemas),
                        f"debió detectar script faltante: {problemas}")

    def test_consistencia_ok_sin_problemas(self):
        html = ('<html><body><canvas id="c"></canvas>'
                '<script src="ok.js"></script></body></html>')
        js = "let x = document.getElementById('c'); x.getContext('2d');"
        with open(os.path.join(self.tmp.name, "g.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "ok.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        problemas = self.mod._chequear_consistencia_proyecto(["g.html", "ok.js"])
        self.assertEqual(problemas, [])

class AutocorreccionFuerteTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = importar("services.tools.protocolo", cls)
        cls.plan = importar("services.tools.plan", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_nombre_fusionado_se_repara(self):
        texto = ("[TOOL]\nnombre: plan_marcar | texto: Crear el archivo\n[/TOOL]")
        llamadas = self.proto.extraer_llamadas(texto)
        self.assertEqual(llamadas[0]["nombre"], "plan_marcar")
        self.assertEqual(llamadas[0]["params"].get("texto"), "Crear el archivo")

    def test_plan_crear_respeta_marcas_x(self):
        p = self.plan.Plan()
        p.crear("- [x] paso hecho\n- [ ] paso pendiente")
        self.assertTrue(p.items[0]["hecho"])
        self.assertFalse(p.items[1]["hecho"])
        self.assertEqual(p.items[0]["texto"], "paso hecho")

    def test_bloque_es_codigo_filtra_prosa(self):
        f = self.mod._bloque_es_codigo
        self.assertFalse(f("plaintext", "El formato correcto es [TOOL: ...] y ya."))
        self.assertTrue(f("javascript", "let x = 1;"))
        self.assertTrue(f("", "function f() { return document.body; }"))
        self.assertFalse(f("", "Solo prosa explicativa sin nada de codigo."))

    def test_crear_sin_contenido_adjunta_cerca(self):
        codigo = "function f() {\n" + "\n".join(
            f"    console.log({i});" for i in range(20)) + "\n}"
        secuencia = iter([
            f"Aquí está:\n```javascript\n{codigo}\n```\n"
            f"[TOOL: crear | archivo: juego.js]",
            "Listo.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego en javascript")
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "juego.js")))
        guardado = open(os.path.join(self.tmp.name, "juego.js"),
                        encoding="utf-8").read()
        self.assertIn("console.log", guardado)
        self.assertTrue(any(e.get("tipo") == "contexto"
                            and "adjuntó" in e.get("texto", "")
                            for e in eventos))

    def test_editar_aproximado_funciona(self):
        ruta = os.path.join(self.tmp.name, "app.py")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write("def f():\n    print('hola')\n    return 1\n")
        # 'anterior' con cita imperfecta (comillas dobles en vez de simples)
        r = self.cat._h_editar({
            "nombre": "app.py",
            "anterior": '    print("hola")',
            "nuevo": '    print("adios")',
        })
        self.assertTrue(r.startswith("OK"), r)
        nuevo = open(ruta, encoding="utf-8").read()
        self.assertIn("adios", nuevo)
        self.assertIn("return 1", nuevo)

    def test_continuidad_no_pisa_proyecto_distinto(self):
        # sesión anterior: tetris.js con su contenido
        with open(os.path.join(self.tmp.name, "tetris.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("function tetris() { grid = []; piezas = []; }\n")
        self.cache.guardar_sesion({"objetivo": "tetris",
                                   "archivos": ["tetris.js"]})
        # contenido NUEVO y distinto (otro juego) → no debe reutilizar tetris.js
        nombre = self.cat._reparar_nombre_archivo(
            "contenido:\nfunction snake() { serpiente = []; manzana = 1; }", "")
        self.assertNotEqual(nombre, "tetris.js")
        # contenido SIMILAR (actualización) → sí reutiliza
        nombre2 = self.cat._reparar_nombre_archivo(
            "contenido:\nfunction tetris() { grid = []; piezas = []; niveles = 1; }",
            "")
        self.assertEqual(nombre2, "tetris.js")

class AutoCorreccionConsistenciaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_div_a_canvas_automatico(self):
        html = ('<!DOCTYPE html>\n<html><body>\n'
                '<div id="game-board"></div>\n'
                '<script src="juego.js"></script>\n</body></html>')
        js = ("let board = document.getElementById('game-board');\n"
              "let ctx = board.getContext('2d');\n")
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "juego.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        tr = self.traza.Traza(guardar_log=False)
        corregidos = self.mod._auto_corregir_consistencia(
            ["index.html", "juego.js"], tr, 1)
        self.assertEqual(corregidos, ["index.html"])
        nuevo = open(os.path.join(self.tmp.name, "index.html"),
                     encoding="utf-8").read()
        self.assertIn('<canvas id="game-board">', nuevo)
        self.assertIn("</canvas>", nuevo)
        self.assertNotIn("<div", nuevo)
        # y el chequeo ya no reporta problemas
        self.assertEqual(
            self.mod._chequear_consistencia_proyecto(["index.html", "juego.js"]),
            [])

    def test_canvas_intacto_no_se_toca(self):
        html = ('<html><body><canvas id="c" width="300" height="600"></canvas>'
                '<script src="g.js"></script></body></html>')
        js = "document.getElementById('c').getContext('2d');"
        with open(os.path.join(self.tmp.name, "a.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "g.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        tr = self.traza.Traza(guardar_log=False)
        self.assertEqual(
            self.mod._auto_corregir_consistencia(["a.html", "g.js"], tr, 1), [])
        self.assertEqual(open(os.path.join(self.tmp.name, "a.html"),
                              encoding="utf-8").read(), html)

    def test_similitud_contenido(self):
        f = self.cat._similitud_contenido
        viejo = "function tetris() { grid = []; piezas = []; }\n"
        actualizado = "function tetris() { grid = []; piezas = []; niveles = 1; }\n"
        distinto = "function snake() { serpiente = []; manzana = 1; }\n"
        self.assertGreaterEqual(f(actualizado, viejo), 0.35)
        self.assertLess(f(distinto, viejo), 0.35)

class SeguimientoProyectoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_detecta_seguimiento_por_nombre_archivo(self):
        sesion = {"objetivo": "Hazme un codigo en javascript para jugar tetris",
                  "archivos": ["juego.html", "juego.js", "estilos.css"]}
        self.assertTrue(self.mod._es_seguimiento_de(
            "Agrega al juego que hiciste un boton de pausa con la tecla P",
            sesion))
        self.assertTrue(self.mod._es_seguimiento_de(
            "cambia los estilos del proyecto", sesion))

    def test_no_es_seguimiento_tema_distinto(self):
        sesion = {"objetivo": "Hazme un codigo en javascript para jugar tetris",
                  "archivos": ["juego.html", "juego.js"]}
        self.assertFalse(self.mod._es_seguimiento_de(
            "hazme una pagina web de recetas de cocina", sesion))

    def test_corrigelo_es_seguimiento(self):
        sesion = {"objetivo": "haz un juego de carreras",
                  "archivos": ["game.js", "index.html"]}
        self.assertTrue(self.mod._es_seguimiento_de("corrígelo", sesion))
        self.assertTrue(self.mod._es_seguimiento_de(
            "no funciona bien, hay un cuadrado negro", sesion))
        self.assertTrue(self.mod._es_seguimiento_de("arréglalo", sesion))

    def test_corrigelo_inyecta_archivos(self):
        with open(os.path.join(self.tmp.name, "game.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;")
        self.cache.guardar_sesion({"objetivo": "haz un juego",
                                   "archivos": ["game.js"]})
        vistos = []

        def generar(msgs):
            vistos.append("\n".join(str(m.get("content", "")) for m in msgs))
            return "Listo."

        self.mod.ejecutar_tarea(
            [{"role": "user", "content": "corrígelo"}],
            generar=generar, objetivo="corrígelo")
        self.assertIn("ARCHIVOS DEL PROYECTO", vistos[0])
        self.assertIn("let vidas = 3;", vistos[0])

    def test_inyeccion_archivos_contiene_contenido(self):
        with open(os.path.join(self.tmp.name, "app.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("function inicio() { return 1; }")
        texto = self.mod._inyeccion_archivos_proyecto(["app.js"])
        self.assertIn("app.js", texto)
        self.assertIn("function inicio", texto)
        self.assertIn("editar", texto.lower())

    def test_bucle_inyecta_archivos_en_seguimiento(self):
        with open(os.path.join(self.tmp.name, "app.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;")
        self.cache.guardar_sesion({"objetivo": "hazme un juego sencillo",
                                   "archivos": ["app.js"]})
        vistos = []

        def generar(msgs):
            vistos.append("\n".join(str(m.get("content", "")) for m in msgs))
            return "Listo."

        self.mod.ejecutar_tarea(
            [{"role": "user", "content": "modifica el juego"}],
            generar=generar, objetivo="modifica el juego para tener 5 vidas")
        self.assertIn("let vidas = 3;", vistos[0])
        self.assertIn("ARCHIVOS DEL PROYECTO", vistos[0])

class EditarLineasTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = importar("services.tools.catalogo", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        with open(os.path.join(self.tmp.name, "app.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("linea1\nlinea2\nlinea3\nlinea4\nlinea5\n")

    def test_editar_por_rango_de_lineas(self):
        r = self.cat._h_editar({"nombre": "app.js", "lineas": (2, 3),
                                "nuevo": "NUEVA2\nNUEVA3"})
        self.assertTrue(r.startswith("OK"), r)
        contenido = open(os.path.join(self.tmp.name, "app.js"),
                         encoding="utf-8").read()
        self.assertEqual(contenido, "linea1\nNUEVA2\nNUEVA3\nlinea4\nlinea5\n")

    def test_editar_lineas_fuera_de_rango(self):
        r = self.cat._h_editar({"nombre": "app.js", "lineas": (9, 12),
                                "nuevo": "x"})
        self.assertTrue(r.startswith("ERROR"), r)

    def test_editar_lineas_sin_nuevo(self):
        r = self.cat._h_editar({"nombre": "app.js", "lineas": (2, 3)})
        self.assertTrue(r.startswith("ERROR"), r)

    def test_editar_exacto_sigue_funcionando(self):
        r = self.cat._h_editar({"nombre": "app.js", "anterior": "linea3",
                                "nuevo": "tres"})
        self.assertTrue(r.startswith("OK"), r)

    def test_autocorregir_acepta_lineas_range(self):
        auto = self.mod.autocorrector.autocorregir({
            "nombre": "editar",
            "params": {"archivo": "app.js", "lineas": "2-3", "nuevo": "x"}})
        self.assertTrue(auto["ok"], auto.get("error"))
        self.assertEqual(auto["params"]["lineas"], (2, 3))

    def test_fusion_editar_partido_en_dos(self):
        llamadas = [
            {"nombre": "editar",
             "params": {"archivo": "app.js", "anterior": "linea2"},
             "crudo": "a"},
            {"nombre": "editar",
             "params": {"archivo": "app.js", "nuevo": "dosNueva"},
             "crudo": "b"},
        ]
        fusion = self.mod._fusionar_editar_complementarias(llamadas)
        self.assertEqual(len(fusion), 1)
        self.assertEqual(fusion[0]["params"]["anterior"], "linea2")
        self.assertEqual(fusion[0]["params"]["nuevo"], "dosNueva")

    def test_fusion_no_toca_llamadas_completas(self):
        llamadas = [
            {"nombre": "editar",
             "params": {"nombre": "a.js", "anterior": "x", "nuevo": "y"},
             "crudo": "a"},
            {"nombre": "leer", "params": {"nombre": "b.js"}, "crudo": "b"},
        ]
        self.assertEqual(len(self.mod._fusionar_editar_complementarias(llamadas)), 2)

    def test_inyeccion_con_lineas_numeradas(self):
        texto = self.mod._inyeccion_archivos_proyecto(["app.js"])
        self.assertIn("   1| linea1", texto)
        self.assertIn("   5| linea5", texto)
        self.assertIn("lineas: 45-50", texto)

class PuertaCalidadTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def _escribir(self, nombre, texto):
        with open(os.path.join(self.tmp.name, nombre), "w",
                  encoding="utf-8") as fh:
            fh.write(texto)

    def _leer(self, nombre):
        with open(os.path.join(self.tmp.name, nombre),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_ids_que_usan_contexto(self):
        f = self.mod._ids_que_usan_contexto
        self.assertEqual(
            f("let c = document.getElementById('tetris'); c.getContext('2d');"),
            {"tetris"})
        self.assertEqual(
            f("document.getElementById('x').getContext('2d');"), {"x"})
        self.assertEqual(
            f("let s = document.getElementById('score'); s.textContent = 1;"),
            set())

    def test_ids_que_usan_value(self):
        f = self.mod._ids_que_usan_value
        self.assertEqual(f("document.getElementById('nom').value = 'a';"),
                         {"nom"})
        self.assertEqual(
            f("let i = document.getElementById('edad'); i.value = 3;"),
            {"edad"})

    def test_ensamblar_inserta_link_script_canvas(self):
        self._escribir("index.html",
                       "<!DOCTYPE html><html><head><title>t</title></head>"
                       "<body><script src=\"juego.js\"></script></body></html>")
        self._escribir("estilos.css", "body { margin: 0; }")
        self._escribir("juego.js",
                       "let c = document.getElementById('tablero');\n"
                       "let ctx = c.getContext('2d');\n")
        modificados = self.mod._auto_ensamblar_proyecto(
            ["index.html", "estilos.css", "juego.js"], self.tr, 1)
        self.assertEqual(modificados, ["index.html"])
        nuevo = self._leer("index.html")
        self.assertIn('<link rel="stylesheet" href="estilos.css">', nuevo)
        self.assertIn('<canvas id="tablero"></canvas>', nuevo)
        # el canvas DEBE ir antes del script (el DOM existe cuando JS corre)
        self.assertLess(nuevo.index('<canvas id="tablero">'),
                        nuevo.index('<script src="juego.js">'))
        # idempotente: segunda pasada no vuelve a modificar
        self.assertEqual(self.mod._auto_ensamblar_proyecto(
            ["index.html", "estilos.css", "juego.js"], self.tr, 2), [])

    def test_auto_corregir_no_toca_span_de_marcador(self):
        self._escribir("h.html",
                       '<html><body><span id="score">0</span>'
                       '<div id="board"></div>'
                       '<script src="g.js"></script></body></html>')
        self._escribir("g.js",
                       "let s = document.getElementById('score');\n"
                       "s.textContent = '1';\n"
                       "let b = document.getElementById('board');\n"
                       "let ctx = b.getContext('2d');\n")
        self.mod._auto_corregir_consistencia(["h.html", "g.js"], self.tr, 1)
        nuevo = self._leer("h.html")
        self.assertIn('<span id="score">', nuevo)
        self.assertIn('<canvas id="board">', nuevo)
        self.assertNotIn('<div id="board">', nuevo)

    def test_puerta_autocorrige_div_y_queda_limpia(self):
        self._escribir("i.html",
                       '<html><body><div id="c"></div>'
                       '<script src="j.js"></script></body></html>')
        self._escribir("j.js",
                       "let x = document.getElementById('c');\n"
                       "let ctx = x.getContext('2d');\n"
                       "ctx.fillRect(0, 0, 10, 10);\n")
        problemas = self.mod._puerta_de_calidad(["i.html", "j.js"],
                                                self.tr, 1)
        self.assertEqual(problemas, [])
        self.assertIn('<canvas id="c">', self._leer("i.html"))

    def test_puerta_detecta_js_roto_con_node(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        self._escribir("g.html",
                       '<html><body><canvas id="c"></canvas>'
                       '<script src="r.js"></script></body></html>')
        self._escribir("r.js",
                       "document.getElementById('c').getContext('2d');\n"
                       "funcionFantasma();\n")
        problemas = self.mod._puerta_de_calidad(["g.html", "r.js"],
                                                self.tr, 1)
        self.assertTrue(any("funcionFantasma" in p or "ReferenceError" in p
                            for p in problemas), problemas)

    def test_cierre_con_problemas_es_honesto(self):
        texto = self.mod._cierre_con_problemas(
            ["a.js"], ["a.js: ReferenceError: x is not defined"], "")
        self.assertIn("AVISO IMPORTANTE", texto)
        self.assertIn("ReferenceError", texto)
        self.assertIn("corrige los errores", texto)

class AutocontinuacionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_es_error_truncado(self):
        f = self.mod._es_error_truncado
        self.assertTrue(f("SyntaxError: Unexpected end of input"))
        self.assertTrue(f("unterminated string literal"))
        self.assertFalse(f("ReferenceError: x is not defined"))

    def test_autocontinuar_completa_codigo_cortado(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        with open(os.path.join(self.tmp.name, "t.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let grid = [")

        def generar(msgs):
            self.assertIn("Continuación exacta", str(msgs[-1]))
            return "0, 0, 0];\nfunction draw() { return 1; }\ndraw();\n"

        ok = self.mod._autocontinuar_archivo("t.js", generar, self.tr, 1)
        self.assertTrue(ok)
        contenido = open(os.path.join(self.tmp.name, "t.js"),
                         encoding="utf-8").read()
        self.assertIn("let grid = [0, 0, 0];", contenido)
        self.assertIn("draw();", contenido)

    def test_nombre_desde_objetivo_especifico(self):
        f = self.cat.nombre_desde_objetivo
        objetivo = "Hazme un codigo en javascript para jugar tetris"
        self.assertEqual(f(objetivo, ".js"), "tetris.js")
        self.assertEqual(f(objetivo, ".html"), "tetris.html")
        self.assertTrue(f("guarda mis notas de la reunion", ".txt")
                        .startswith(("notas", "reunion")))

    def test_bucle_frena_escrituras_identicas_y_cierra_honesto(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")

        def generar(msgs):
            contenido = str(msgs[-1].get("content", ""))
            if "Continuación exacta" in contenido:
                return "imposible continuar"
            return ("[TOOL]\nnombre: crear\narchivo: juego.js\ncontenido:\n"
                    "let grid = [\n[/TOOL]")

        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=generar, emitir=eventos.append,
            objetivo="hazme un juego en javascript", max_pasos=12)
        self.assertLessEqual(res["pasos"], 10,
                             f"debió frenar antes de 12 pasos: {res['pasos']}")
        self.assertIn("AVISO IMPORTANTE", res["respuesta"])
        self.assertTrue(any("bucle" in str(e.get("texto", "")).lower()
                            for e in eventos if e.get("tipo") == "aviso"),
                        "debió avisar del bucle frenado")

class ReensambladoTruncadoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.al = importar("services.tools.asistente_local", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_cerrar_pendientes(self):
        f = self.mod._cerrar_pendientes
        self.assertEqual(f("let grid = ["), "let grid = []")
        self.assertEqual(f("function f() { if (x) {"), "function f() { if (x) {}}")
        self.assertEqual(f('let s = "hola'), 'let s = "hola"')
        self.assertEqual(f("let a = 1; // completo"), "let a = 1; // completo")
        self.assertEqual(f("f(1, 2"), "f(1, 2)")

    def test_codigo_suelto_util(self):
        f = self.mod._codigo_suelto_util
        codigo = ("function drawGrid() { ctx.clearRect(0,0,300,600); }\n"
                  "let score = 0;\nfunction move() { score += 1; }\n"
                  "document.getElementById('x');\n" + "// relleno\n" * 30)
        self.assertTrue(f(codigo))
        self.assertEqual(f("Hola, aqui tienes tu juego. Disfrutalo mucho."), "")
        self.assertEqual(f("```js\nlet x=1;\n```"), "")

    def test_fusionar_codigo_suelto_deja_archivo_valido(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        from utils.workspace import crear_archivo_ws
        crear_archivo_ws("t.js", "const canvas = document.getElementById('c');\n"
                                 "const ctx = canvas.getContext('2d');\n"
                                 "let grid = [", sobrescribir=True)
        suelto = (";\nlet currentPiece = null;\n"
                  "function drawGrid() { ctx.clearRect(0, 0, 300, 600);"
                  " ctx.fillRect(0, 0, 20, 20); }\n"
                  "drawGrid();\n")
        ok = self.mod._fusionar_codigo_suelto("t.js", suelto, self.tr, 1)
        self.assertTrue(ok)
        from utils.workspace import leer_archivo_ws
        texto = leer_archivo_ws("t.js")["texto"]
        self.assertIn("let grid = []", texto)
        self.assertIn("drawGrid();", texto)

    def test_nombre_desde_objetivo_sobrescribe_reintento(self):
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        crear_archivo_ws("tetris.js", "let grid = [", sobrescribir=True)
        n = self.cat.nombre_desde_objetivo(
            "Hazme un codigo en javascript para jugar tetris", ".js",
            contenido_nuevo="let grid = [")
        self.assertEqual(n, "tetris.js")  # reintento del mismo archivo roto
        crear_archivo_ws("tetris.js",
                         "function tetris() { grid = []; piezas = []; draw(); }",
                         sobrescribir=True)
        n2 = self.cat.nombre_desde_objetivo(
            "Hazme un codigo en javascript para jugar tetris", ".js",
            contenido_nuevo="function serpiente() { cuerpo = []; manzana = 1; }")
        self.assertNotEqual(n2, "tetris.js")  # proyecto distinto: no lo pisa

    def test_recordatorio_adaptativo(self):
        r_sanos = self.al.construir_recordatorio(
            "tetris", "", ["juego.js"], "")
        self.assertIn("NO lo vuelvas a escribir", r_sanos)
        r_rotos = self.al.construir_recordatorio(
            "tetris", "", ["juego.js"], "", archivos_rotos=["juego.js"])
        self.assertIn("INCOMPLETOS", r_rotos)
        self.assertNotIn("NO lo vuelvas a escribir", r_rotos)

    def test_bucle_reensambla_bloque_cortado_con_suelto(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        respuesta = (
            "[TOOL]\nnombre: crear\narchivo: juego.js\ncontenido:\n"
            "const canvas = document.getElementById('c');\n"
            "const ctx = canvas.getContext('2d');\n"
            "let grid = [\n[/TOOL]\n"
            "];\nlet score = 0;\n"
            "function draw() { ctx.clearRect(0, 0, 300, 600);"
            " ctx.fillRect(0, 0, 20, 20); score += 1; }\n"
            "draw();\n")
        secuencia = iter([respuesta, "Listo."])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego en javascript",
            max_pasos=6)
        from utils.workspace import leer_archivo_ws
        texto = leer_archivo_ws("juego.js")["texto"]
        self.assertIn("function draw()", texto)
        ver = self.vjs.verificar_js(texto, "")
        self.assertTrue(ver[0], ver)
        self.assertTrue(any("reensambl" in str(e.get("texto", "")).lower()
                            for e in eventos if e.get("tipo") == "aviso"))

class ReferenciasColgantesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def _escribir(self, nombre, texto):
        with open(os.path.join(self.tmp.name, nombre), "w",
                  encoding="utf-8") as fh:
            fh.write(texto)

    def test_script_colgante_se_redirige_al_unico_candidato(self):
        html = ('<html><body><canvas id="c"></canvas>'
                '<script src="juego.js"></script></body></html>')
        self._escribir("i.html", html)
        self._escribir("tetris.js", "let x = 1;")
        nuevos = self.mod._reparar_referencias_colgantes(
            {"i.html": html}, {}, {"tetris.js": "let x = 1;"}, self.tr, 1)
        self.assertIn('src="tetris.js"', nuevos["i.html"])
        self.assertNotIn("juego.js", nuevos["i.html"])

    def test_sin_candidato_unico_no_toca(self):
        html = '<html><body><script src="faltan.js"></script></body></html>'
        self._escribir("i.html", html)
        self._escribir("a.js", "let x = 1;")
        self._escribir("b.js", "let y = 2;")
        nuevos = self.mod._reparar_referencias_colgantes(
            {"i.html": html}, {},
            {"a.js": "let x = 1;", "b.js": "let y = 2;"}, self.tr, 1)
        self.assertIn("faltan.js", nuevos["i.html"])

    def test_mensaje_correccion_incluye_contexto_y_plantilla(self):
        self._escribir("app.js", "let a = 1;\nlet b = 2;\nlet c = 3;\n"
                                 "let d = 4;\nfuncionRota();\nlet e = 5;\n")
        msg = self.mod._mensaje_correccion_calidad(
            ["app.js: Error de ejecución en la línea 5 (carga): "
             "ReferenceError: funcionRota is not defined"])
        self.assertIn("ERROR AQUÍ", msg)
        self.assertIn("funcionRota();", msg)
        self.assertIn("lineas: 5-5", msg)
        self.assertIn("editar", msg)

class ParserYCanvasDimsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = importar("services.tools.protocolo", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_cierre_malformado_no_contamina_contenido(self):
        texto = ("[TOOL]\nnombre: crear\narchivo: contenido:\n"
                 "<html><body>hola</body></html>\n[/TOOL\n"
                 "[TOOL]\nnombre: crear\narchivo: contenido:\n"
                 "let x = 1;\n[/TOOL]")
        llamadas = self.proto.extraer_llamadas(texto)
        self.assertEqual(len(llamadas), 2)
        for ll in llamadas:
            for v in ll["params"].values():
                self.assertNotIn("[/TOOL", str(v))
        # y limpiar_bloques tampoco deja basura visible
        limpio = self.proto.limpiar_bloques(texto)
        self.assertNotIn("[/TOOL", limpio)

    def test_canvas_dimensionado_desde_css(self):
        html = ('<html><head><style>#tetris { width: 200px; height: 400px; '
                'border: 1px solid black; }</style></head>'
                '<body><canvas id="tetris"></canvas>'
                '<script src="t.js"></script></body></html>')
        with open(os.path.join(self.tmp.name, "g.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(html)
        with open(os.path.join(self.tmp.name, "t.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let x = 1;")
        self.mod._auto_ensamblar_proyecto(["g.html", "t.js"], self.tr, 1)
        nuevo = open(os.path.join(self.tmp.name, "g.html"),
                     encoding="utf-8").read()
        self.assertIn('width="200"', nuevo)
        self.assertIn('height="400"', nuevo)

    def test_arnes_reporta_recursion_infinita(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("function a() { b(); }\n"
              "function b() { a(); }\n"
              "a();\n")
        ok, detalle = self.vjs.verificar_js(js, "")
        self.assertFalse(ok)
        self.assertIn("RECURSIÓN INFINITA", detalle)

class CorreccionQuirurgicaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_correccion_puntual_aplica_rango_y_verifica(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("function a() { b(); }\n"
              "function b() { a(); }\n"
              "a();\n")
        with open(os.path.join(self.tmp.name, "r.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)

        def generar(msgs):
            user = str(msgs[-1].get("content", ""))
            self.assertIn("RECURSIÓN", user.upper() + user)  # contexto llega
            return ("DESDE 1 HASTA 3:\n"
                    "function a() { return 1; }\n"
                    "function b() { return a(); }\n"
                    "b();\n")

        ok = self.mod._corregir_error_puntual(
            "r.js", 2, "RangeError: Maximum call stack size exceeded - "
            "RECURSIÓN INFINITA: la línea 2 se llamó 5000 veces",
            generar, self.tr, 1)
        self.assertTrue(ok)
        nuevo = open(os.path.join(self.tmp.name, "r.js"),
                     encoding="utf-8").read()
        self.assertIn("return 1;", nuevo)

    def test_puerta_usa_cirugia_cuando_hay_error_puntual(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        with open(os.path.join(self.tmp.name, "g.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;\nfuncionFantasma();\n")

        def generar(msgs):
            contenido = str(msgs[-1].get("content", ""))
            if "Continuación exacta" in contenido:
                return ""
            return "DESDE 2 HASTA 2:\nconsole.log('hola');\n"

        problemas = self.mod._puerta_de_calidad(["g.js"], self.tr, 1,
                                                generar=generar)
        self.assertEqual(problemas, [])
        nuevo = open(os.path.join(self.tmp.name, "g.js"),
                     encoding="utf-8").read()
        self.assertIn("console.log", nuevo)

class FormatoHibridoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = importar("services.tools.protocolo", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def test_hibrido_contenido_completo_sin_corte(self):
        raw = ("[TOOL: crear | archivo: juego.js | contenido:\n"
               "let grid = [];\nfunction f() { return grid[0]; }\nf();\n"
               "[/TOOL]")
        lls = self.proto.extraer_llamadas(raw)
        self.assertEqual(len(lls), 1)
        self.assertEqual(lls[0]["nombre"], "crear")
        self.assertEqual(lls[0]["params"].get("archivo"), "juego.js")
        contenido = lls[0]["params"].get("contenido", "")
        self.assertIn("let grid = [];", contenido)
        self.assertIn("f();", contenido)
        self.assertNotIn("[/TOOL", contenido)

    def test_hibrido_dos_llamadas(self):
        raw = ("[TOOL: crear | archivo: a.html | contenido:\n<html></html>\n[/TOOL]\n\n"
               "[TOOL: crear | archivo: a.js | contenido:\nlet x = [1];\n[/TOOL]")
        lls = self.proto.extraer_llamadas(raw)
        self.assertEqual(len(lls), 2)
        self.assertIn("<html></html>", lls[0]["params"]["contenido"])
        self.assertIn("let x = [1];", lls[1]["params"]["contenido"])

    def test_una_linea_normal_sigue_funcionando(self):
        lls = self.proto.extraer_llamadas("[TOOL: leer | archivo: x.txt]")
        self.assertEqual(len(lls), 1)
        self.assertEqual(lls[0]["nombre"], "leer")

    def test_bloque_normal_sigue_funcionando(self):
        raw = "[TOOL]\nnombre: crear\narchivo: b.js\ncontenido:\nlet a = [1];\n[/TOOL]"
        lls = self.proto.extraer_llamadas(raw)
        self.assertEqual(len(lls), 1)
        self.assertIn("let a = [1];", lls[0]["params"]["contenido"])

    def test_limpiar_bloques_quita_hibrido(self):
        raw = ("antes\n[TOOL: crear | archivo: a.js | contenido:\n"
               "let x = 1;\n[/TOOL]\ndespues")
        limpio = self.proto.limpiar_bloques(raw)
        self.assertNotIn("let x = 1;", limpio)
        self.assertNotIn("[/TOOL", limpio)
        self.assertIn("antes", limpio)
        self.assertIn("despues", limpio)

    def test_variante_tramposa_se_rechaza(self):
        lineas = ["function gameLoop() {", "  hacer();", "}", "gameLoop();"]
        razon = self.mod._variante_tramposa(
            "function gameLoop() {\n  // arreglado\n}", lineas, 4, 4)
        self.assertIn("gameLoop", razon)
        self.assertEqual(
            self.mod._variante_tramposa("currentPiece = null;\ngameLoop();",
                                        lineas, 4, 4), "")
        # reemplazar la definición ORIGINAL no es trampa
        razon2 = self.mod._variante_tramposa(
            "function gameLoop() {\n  if (!p) return;\n}", lineas, 1, 3)
        self.assertEqual(razon2, "")

class ArregloMecanicoEnEscrituraTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.auto = importar("services.tools.autocorrector", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_coaccionar_range_flexible(self):
        f = self.auto.coaccionar
        self.assertEqual(f("(1, 2)", "range"), (1, 2))
        self.assertEqual(f("10 a 20", "range"), (10, 20))
        self.assertEqual(f("5", "range"), (5, 5))
        self.assertEqual(f("[3-9]", "range"), (3, 9))
        self.assertEqual(f("7:12", "range"), (7, 12))

    def test_div_se_convierte_en_canvas_al_escribir_el_js(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        html = ('<html><body><div id="board"></div>'
                '<script src="j.js"></script></body></html>')
        js = ("const c = document.getElementById('board');\n"
              "const ctx = c.getContext('2d');\n"
              "ctx.fillRect(0, 0, 10, 10);\n")
        respuesta = (
            "[TOOL]\nnombre: crear\narchivo: a.html\ncontenido:\n"
            + html + "\n[/TOOL]\n"
            "[TOOL]\nnombre: crear\narchivo: j.js\ncontenido:\n"
            + js + "\n[/TOOL]\nListo, creé el juego.")
        secuencia = iter([respuesta, "Listo."])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un juego"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un juego", max_pasos=6)
        nuevo_html = open(os.path.join(self.tmp.name, "a.html"),
                          encoding="utf-8").read()
        self.assertIn('<canvas id="board">', nuevo_html)
        self.assertNotIn("<div", nuevo_html)
        self.assertNotIn("AVISO IMPORTANTE", res["respuesta"])

class RangoFuncionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)

    def test_rango_funcion_contenedora(self):
        lineas = [
            "let x = 1;",                      # 1
            "function gameLoop() {",           # 2
            "    if (a) {",                    # 3
            "        draw();",                 # 4
            "    } else {",                    # 5
            "        gameLoop();",             # 6
            "    }",                           # 7
            "}",                               # 8
            "gameLoop();",                     # 9
        ]
        self.assertEqual(self.mod._rango_funcion_contenedora(lineas, 6), (2, 8))
        self.assertIsNone(self.mod._rango_funcion_contenedora(lineas, 1))

    def test_parsear_variantes_usa_rango_default(self):
        v = self.mod._parsear_variantes_reemplazo(
            "function f() { return 1; }", 6, rango_default=(2, 8))
        self.assertEqual(v[0][0], 2)
        self.assertEqual(v[0][1], 8)

class RecursionMecanicaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_repara_bucle_de_juego_con_guarda(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = (
            "let pieza = null;\n"
            "let tablero = [0, 0, 0, 0];\n"
            "function nueva() { return 1; }\n"
            "function puede() { return pieza !== null && pieza < 3; }\n"
            "function bucle() {\n"
            "    if (!pieza) {\n"
            "        pieza = nueva();\n"
            "    }\n"
            "    pieza += 1;\n"
            "    if (puede()) {\n"
            "        setTimeout(bucle, 10);\n"
            "    } else {\n"
            "        bucle();\n"
            "    }\n"
            "}\n"
            "bucle();\n")
        with open(os.path.join(self.tmp.name, "s.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        ok_antes, det = self.vjs.verificar_js(js, "")
        self.assertFalse(ok_antes)
        self.assertIn("call stack", det.lower())
        import re as _re
        m = _re.search(r"l[íi]nea (\d+)", det)
        reparado = self.mod._reparar_recursion_de_reinicio(
            "s.js", int(m.group(1)), self.tr, 1)
        self.assertTrue(reparado)
        nuevo = open(os.path.join(self.tmp.name, "s.js"),
                     encoding="utf-8").read()
        self.assertIn("pieza = null;", nuevo)
        ok_despues, det2 = self.vjs.verificar_js(nuevo, "")
        self.assertTrue(ok_despues, det2)

    def test_no_toca_funciones_sin_guarda(self):
        js = ("function f(n) {\n"
              "    if (n <= 0) { return; }\n"
              "    f(n);\n"   # recursion sin guarda de estado nullable
              "}\n"
              "f(5);\n")
        with open(os.path.join(self.tmp.name, "r.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        self.assertFalse(self.mod._reparar_recursion_de_reinicio(
            "r.js", 3, self.tr, 1))

class NumerosLineaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = importar("services.tools.protocolo", cls)

    def test_quita_prefijos_cuando_mayoria(self):
        texto = "  1| const a = 1;\n  2| const b = 2;\n  3| f(a, b);"
        self.assertEqual(self.proto.quitar_numeros_de_linea(texto),
                         "const a = 1;\nconst b = 2;\nf(a, b);")

    def test_no_toca_codigo_normal(self):
        texto = "let x = 1;\nlet y = x | 2;\nconsole.log(y);"
        self.assertEqual(self.proto.quitar_numeros_de_linea(texto), texto)

    def test_mixto_minoritario_no_pela(self):
        texto = "a = 1;\n  2| b = 2;\nc = 3;"
        self.assertEqual(self.proto.quitar_numeros_de_linea(texto), texto)

class ReintentoLlamadaIncompletaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_pide_reenvio_de_llamada_incompleta(self):
        with open(os.path.join(self.tmp.name, "j.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;\n")
        incompleta = "[TOOL: editar | archivo: j.js | lineas: 1-1 | nuevo: ```javascript\nlet vidas = 5;"
        secuencia = iter([
            incompleta,
            "",  # la continuación no aporta nada → se pasa al reenvío
            "[TOOL]\nnombre: editar\narchivo: j.js\nlineas: 1-1\n"
            "nuevo:\nlet vidas = 5;\n[/TOOL]\nListo.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "cambia vidas"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="modifica el juego", max_pasos=6)
        avisos = [str(e.get("texto", "")) for e in eventos
                  if e.get("tipo") == "aviso"]
        self.assertTrue(any("incompleta" in a for a in avisos), avisos)
        contenido = open(os.path.join(self.tmp.name, "j.js"),
                         encoding="utf-8").read()
        self.assertIn("let vidas = 5;", contenido)

class ArnesV2Tests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)
        self.html = '<html><body><canvas id="c"></canvas></body></html>'

    def test_1_juego_sano_con_eventos_pasa(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "let x = 0;\n"
              "document.addEventListener('keydown', (e) => {"
              " if (e.key === 'ArrowLeft') { x -= 10; } e.preventDefault(); });\n"
              "function loop(t) { ctx.clearRect(0,0,300,150);"
              " ctx.fillRect(x,0,20,20); requestAnimationFrame(loop); }\n"
              "requestAnimationFrame(loop);\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=25)
        self.assertTrue(ok, det)
        self.assertGreaterEqual(int(re.search(r"(\d+) ticks", det).group(1)), 25)
        self.assertIn("eventos", det)

    def test_2_dibuja_solo_en_raf_pasa(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "function loop() { ctx.fillRect(0,0,5,5);"
              " requestAnimationFrame(loop); }\n"
              "requestAnimationFrame(loop);\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=10)
        self.assertTrue(ok, det)
        self.assertGreaterEqual(int(re.search(r"(\d+) llamadas de dibujo", det).group(1)), 10)

    def test_3_sin_ninguna_llamada_de_dibujo_falla(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "let s = 0;\nsetInterval(() => { s += 1; }, 50);\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=10)
        self.assertFalse(ok)
        self.assertIn("sin dibujo", det)

    def test_4_error_real_en_handler_es_fallo_duro(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "document.addEventListener('keydown', () => { funcionRota(); });\n"
              "function loop() { ctx.fillRect(0,0,5,5);"
              " requestAnimationFrame(loop); }\n"
              "requestAnimationFrame(loop);\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=10)
        self.assertFalse(ok, det)
        self.assertIn("funcionRota", det)

    def test_5_raf_infinito_no_cuelga(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "function loop() { ctx.fillRect(0,0,1,1);"
              " requestAnimationFrame(loop); }\nloop();\n")
        t0 = time.time()
        ok, _det = self.vjs.verificar_js(js, self.html, ticks=20)
        self.assertTrue(ok)
        self.assertLess(time.time() - t0, 30)

    def test_6_interval_ejecuta_una_vez_por_tick(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "setInterval(() => { ctx.fillRect(0,0,5,5); }, 100);\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=10)
        self.assertTrue(ok, det)
        self.assertGreaterEqual(int(re.search(r"(\d+) llamadas de dibujo", det).group(1)), 10)


class CirugiaAlternaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_7_alterno_arregla_en_segunda_ronda(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        with open(os.path.join(self.tmp.name, "g.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;\nfuncionRota();\n")
        conteo = {"generar": 0, "alterno": 0}

        def generar(msgs):
            conteo["generar"] += 1
            return "DESDE 2 HASTA 2:\ntambienRota();"

        def alterno(msgs):
            conteo["alterno"] += 1
            return "DESDE 2 HASTA 2:\nconsole.log('arreglado');"

        ok = self.mod._corregir_error_puntual(
            "g.js", 2, "ReferenceError: funcionRota is not defined (línea 2)",
            generar, self.tr, 1, generar_alterno=alterno)
        self.assertTrue(ok)
        self.assertEqual(conteo["generar"], 1)
        self.assertEqual(conteo["alterno"], 1)
        nuevo = open(os.path.join(self.tmp.name, "g.js"),
                     encoding="utf-8").read()
        self.assertIn("console.log", nuevo)
        self.assertNotIn("tambienRota", nuevo)  # variante fallida revertida

    def test_8_presupuesto_lento_limita_a_un_candidato(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        with open(os.path.join(self.tmp.name, "g.js"), "w",
                  encoding="utf-8") as fh:
            fh.write("let vidas = 3;\nfuncionRota();\n")
        pres = {"lento": True, "max_candidatos": 1, "max_rondas": 2,
                "segundos_por_ronda": 60}

        def generar(msgs):
            return ("VARIANTE 1:\nDESDE 2 HASTA 2:\nrotaOtraVez();\n\n"
                    "VARIANTE 2:\nDESDE 2 HASTA 2:\nconsole.log('buena');")

        avisos = []
        tr2 = self.traza.Traza(emitir=avisos.append, guardar_log=False)
        ok = self.mod._corregir_error_puntual(
            "g.js", 2, "ReferenceError: funcionRota (línea 2)", generar,
            tr2, 1, presupuesto=pres)
        self.assertFalse(ok)  # solo prueba VARIANTE 1 (falla), nunca la 2
        probadas = sum(1 for e in avisos if e.get("tipo") == "aviso"
                       and "revirtió" in e.get("texto", ""))
        self.assertEqual(probadas, 2)  # 1 candidata × 2 rondas
        # archivo intacto (nunca peor que antes)
        contenido = open(os.path.join(self.tmp.name, "g.js"),
                         encoding="utf-8").read()
        self.assertIn("funcionRota();", contenido)

    def test_9_rendimiento_persistente_dos_lentas_marcan(self):
        self.cache.resetear_rendimiento()
        d = self.cache.registrar_rendimiento(10.0, 90.0)
        self.assertFalse(d["equipo_lento"])
        d = self.cache.registrar_rendimiento(100.0, 90.0)
        self.assertFalse(d["equipo_lento"])   # 1ª lenta: aún no
        d = self.cache.registrar_rendimiento(95.0, 90.0)
        self.assertTrue(d["equipo_lento"])    # 2ª lenta seguida: marcado
        d = self.cache.registrar_rendimiento(5.0, 90.0)
        self.assertTrue(d["equipo_lento"])    # latch hasta reset
        self.assertEqual(d["generaciones_lentas"], 0)
        self.assertTrue(self.cache.resetear_rendimiento())
        self.assertFalse(self.cache.cargar_rendimiento()["equipo_lento"])

    def test_10_presupuesto_inicial_lee_flag_inyectado(self):
        self.cache.registrar_rendimiento(100.0, 90.0)
        self.cache.registrar_rendimiento(100.0, 90.0)
        pres = self.mod._presupuesto_inicial()
        self.assertTrue(pres["lento"])
        self.assertEqual(pres["max_candidatos"], 1)
        self.cache.resetear_rendimiento()
        pres2 = self.mod._presupuesto_inicial()
        self.assertFalse(pres2["lento"])
        self.assertEqual(pres2["max_candidatos"], 2)

class PrevioSanoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)

    def test_previo_sano_exige_solo_sintaxis(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        # Parseable pero con error de ejecución → base sana (restaurable)
        self.assertTrue(self.mod._contenido_previo_sano(
            "funcionInexistente();", "x.js"))
        # Sintaxis rota → no sana
        self.assertFalse(self.mod._contenido_previo_sano(
            "let x = ;", "x.js"))
        # Python: solo sintaxis
        self.assertTrue(self.mod._contenido_previo_sano(
            "def f():\n    return undefined_var\n", "x.py"))
        self.assertFalse(self.mod._contenido_previo_sano(
            "def f(:\n", "x.py"))

class ReparadorNuloTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_inserta_guarda_defensiva_y_verifica(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("let pieza = null;\n"
              "function dibujar() {\n"
              "    pieza.shape.forEach((f) => f);\n"
              "}\n"
              "dibujar();\n")
        with open(os.path.join(self.tmp.name, "n.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        ok0, det0 = self.vjs.verificar_js(js, "")
        self.assertFalse(ok0)
        self.assertTrue(self.mod._es_error_nulo(det0), det0)
        import re as _re
        numero = int(_re.search(r"l[íi]nea (\d+)", det0).group(1))
        reparado = self.mod._reparar_acceso_a_nulo("n.js", numero, det0,
                                                   self.tr, 1)
        self.assertTrue(reparado)
        nuevo = open(os.path.join(self.tmp.name, "n.js"),
                     encoding="utf-8").read()
        self.assertIn("if (!pieza) { return; }", nuevo)
        ok1, det1 = self.vjs.verificar_js(nuevo, "")
        self.assertTrue(ok1, det1)

    def test_no_repara_si_no_hay_funcion(self):
        js = "let x = null;\nx.valor.foo();\n"
        with open(os.path.join(self.tmp.name, "t.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        self.assertFalse(self.mod._reparar_acceso_a_nulo(
            "t.js", 2, "Cannot read properties of null (reading 'foo')",
            self.tr, 1))

    def test_cadena_de_guardas_null(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("let a = null;\n"
              "let b = null;\n"
              "function f1() { return a.x; }\n"
              "function f2() { return b.y; }\n"
              "f1();\n"
              "f2();\n")
        with open(os.path.join(self.tmp.name, "c.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(js)
        ok0, det0 = self.vjs.verificar_js(js, "")
        self.assertFalse(ok0)
        reparado = self.mod._reparar_nulos_en_cadena("c.js", det0, self.tr, 1)
        self.assertTrue(reparado)
        nuevo = open(os.path.join(self.tmp.name, "c.js"),
                     encoding="utf-8").read()
        self.assertIn("if (!a) { return; }", nuevo)
        self.assertIn("if (!b) { return; }", nuevo)

class RegeneracionBestOfNTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)
        self.html = '<html><body><canvas id="c"></canvas></body></html>'
        with open(os.path.join(self.tmp.name, "g.html"), "w",
                  encoding="utf-8") as fh:
            fh.write(self.html)
        self.roto = ("const ctx = document.getElementById('c').getContext('2d');\n"
                     "let pieza = null;\n"
                     "function dibujar() { pieza.shape.forEach(f => f); }\n"
                     "dibujar();\n")
        with open(os.path.join(self.tmp.name, "g.js"), "w",
                  encoding="utf-8") as fh:
            fh.write(self.roto)
        self.bueno = ("const ctx = document.getElementById('c').getContext('2d');\n"
                      "let x = 0;\n"
                      "function loop() { ctx.clearRect(0,0,300,150);"
                      " ctx.fillRect(x, 0, 20, 20); x += 1;"
                      " requestAnimationFrame(loop); }\n"
                      "loop();\n")

    def test_best_of_n_instala_candidato_que_pasa(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        respuestas = iter([
            "Aquí está el código:\n```javascript\nlet z = ;\n```\n",  # syntax inválida
            self.bueno,
        ])
        ok = self.mod._regenerar_archivo_completo(
            "g.js", "TypeError: pieza.shape", "hazme un juego",
            lambda msgs: next(respuestas), self.html, self.tr, 1,
            presupuesto={"max_candidatos": 2})
        self.assertTrue(ok)
        instalado = open(os.path.join(self.tmp.name, "g.js"),
                         encoding="utf-8").read()
        self.assertIn("requestAnimationFrame(loop)", instalado)
        ver = self.vjs.verificar_js(instalado, self.html)
        self.assertTrue(ver[0], ver)

    def test_si_todos_fallan_mantiene_original(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        ok = self.mod._regenerar_archivo_completo(
            "g.js", "TypeError: pieza.shape", "hazme un juego",
            lambda msgs: "function incompleta() { let x = [; }",
            self.html, self.tr, 1, presupuesto={"max_candidatos": 2})
        self.assertFalse(ok)
        contenido = open(os.path.join(self.tmp.name, "g.js"),
                         encoding="utf-8").read()
        self.assertEqual(contenido, self.roto)  # intacto, nunca peor

    def test_ignora_prosa_y_ecos_del_original(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        respuestas = iter([
            "Lo siento, no puedo reescribir el archivo completo.",
            self.roto,       # eco idéntico al original → se ignora
            self.bueno,
        ])
        ok = self.mod._regenerar_archivo_completo(
            "g.js", "TypeError", "juego", lambda msgs: next(respuestas),
            self.html, self.tr, 1, presupuesto={"max_candidatos": 3})
        self.assertTrue(ok)

    def test_codigo_async_sin_dibujo_es_aviso_no_fallo(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "fetch('datos.json').then(r => r.json()).then(d => {"
              " ctx.fillRect(0, 0, d.w, d.h); });\n")
        ok, det = self.vjs.verificar_js(js, self.html, ticks=10)
        self.assertTrue(ok, det)
        self.assertIn("async", det.lower())

class ContenidoCrudoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = importar("services.tools.protocolo", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def test_css_content_no_corta_el_contenido(self):
        raw = ('[TOOL]\nnombre: crear\narchivo: e.css\ncontenido:\n'
               ':root { --x: 1; }\n'
               '.carta::before {\n  content: "?";\n  font-weight: 900;\n}\n'
               '[/TOOL]')
        lls = self.proto.extraer_llamadas(raw)
        self.assertEqual(len(lls), 1)
        params = lls[0]["params"]
        contenido = params.get("contenido") or params.get("content") or ""
        self.assertTrue(contenido.startswith(":root"), contenido[:60])
        self.assertIn('content: "?";', contenido)
        self.assertIn("font-weight: 900;", contenido)

    def test_js_nombre_objeto_no_corta_el_contenido(self):
        raw = ('[TOOL]\nnombre: crear\narchivo: a.js\ncontenido:\n'
               'const cfg = {\n  nombre: "x",\n  texto: "y"\n};\n'
               'console.log(cfg.nombre);\n[/TOOL]')
        lls = self.proto.extraer_llamadas(raw)
        contenido = lls[0]["params"].get("contenido", "")
        self.assertIn('nombre: "x"', contenido)
        self.assertIn("console.log", contenido)

    def test_editar_anterior_nuevo_sigue_cortando(self):
        raw = ('[TOOL]\nnombre: editar\narchivo: a.js\nanterior:\n'
               'let x = 1;\nnuevo:\nlet x = 2;\n[/TOOL]')
        lls = self.proto.extraer_llamadas(raw)
        self.assertEqual(lls[0]["params"]["anterior"], "let x = 1;")
        self.assertEqual(lls[0]["params"]["nuevo"], "let x = 2;")

class CompletitudTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def _escribir(self, nombre, texto):
        with open(os.path.join(self.tmp.name, nombre), "w",
                  encoding="utf-8") as fh:
            fh.write(texto)

    def test_detecta_funcion_vacia(self):
        self._escribir("a.js", "function jugar() {\n    mover();\n}\n"
                               "function mover() {\n}\n")
        problemas = self.mod._chequear_completitud(["a.js"])
        self.assertTrue(any("VACÍA" in p for p in problemas), problemas)

    def test_detecta_marcador_todo(self):
        self._escribir("b.js", "// TODO: implementar el marcador\nlet x = 1;\n")
        problemas = self.mod._chequear_completitud(["b.js"])
        self.assertTrue(any("incompleto" in p for p in problemas), problemas)

    def test_codigo_completo_sin_problemas(self):
        self._escribir("c.js", "function jugar() {\n    return 1;\n}\n"
                               "jugar();\n")
        self.assertEqual(self.mod._chequear_completitud(["c.js"]), [])

    def test_puerta_incluye_completitud(self):
        traza = importar("services.tools.traza", self)
        self._escribir("d.js", "function iniciar() {\n}\n")
        tr = traza.Traza(guardar_log=False)
        problemas = self.mod._puerta_de_calidad(["d.js"], tr, 1)
        self.assertTrue(any("VACÍA" in p for p in problemas), problemas)

class TodoterrenoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.al = importar("services.tools.asistente_local", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def _escribir(self, nombre, texto):
        ruta = os.path.join(self.tmp.name, nombre)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)

    def test_json_xml_reales(self):
        f = self.al.verificar_estatico
        self.assertTrue(f("json", '{"a": 1, "b": [1,2]}')[0])
        self.assertFalse(f("json", '{a: 1,}')[0])
        self.assertTrue(f("xml", "<raiz><a/></raiz>")[0])
        self.assertFalse(f("xml", "<raiz><a></raiz>")[0])
        self.assertTrue(f("sql", "CREATE TABLE t (id INT);")[0])
        self.assertFalse(f("sql", "hola mundo")[0])

    def test_sql_ejecutar_real(self):
        r = self.cat._h_sql_ejecutar({
            "base": "db/tienda.db",
            "sql": ("CREATE TABLE productos(id INTEGER PRIMARY KEY, "
                    "nombre TEXT, precio REAL);"
                    "INSERT INTO productos(nombre, precio) "
                    "VALUES ('A', 10.5), ('B', 7.25);")})
        self.assertTrue(r.startswith("OK"), r)
        self.assertTrue(os.path.exists(
            os.path.join(self.tmp.name, "db", "tienda.db")))
        r2 = self.cat._h_sql_ejecutar({
            "base": "db/tienda.db",
            "sql": "SELECT nombre, precio FROM productos ORDER BY precio DESC;"})
        self.assertIn("A | 10.5", r2)
        r3 = self.cat._h_sql_ejecutar({"base": "x.db",
                                       "sql": "SELECT * FROM noexiste;"})
        self.assertTrue(r3.startswith("ERROR"), r3)

    def test_falso_positivo_main_biblioteca(self):
        f = self.mod._es_falso_positivo_compilado
        self.assertTrue(f("Could not find or load main class Foo"))
        self.assertTrue(f("undefined reference to `main'"))
        self.assertFalse(f("error: ';' expected"))

    def test_elementos_faltantes_por_uso(self):
        html = '<html><body><script src="app.js"></script></body></html>'
        js = ("const err = document.getElementById('msg-error');\n"
              "err.textContent = 'x';\n"
              "const campo = document.getElementById('campo');\n"
              "campo.value = '1';\n"
              "document.getElementById('boton').addEventListener('click', f);\n"
              "function f() {}\n"
              "const c = document.getElementById('lienzo');\n"
              "c.getContext('2d');\n")
        self._escribir("p.html", html)
        self._escribir("app.js", js)
        self.mod._auto_ensamblar_proyecto(["p.html", "app.js"], self.tr, 1)
        nuevo = open(os.path.join(self.tmp.name, "p.html"),
                     encoding="utf-8").read()
        self.assertIn('<div id="msg-error">', nuevo)
        self.assertIn('<input id="campo"', nuevo)
        self.assertIn('<button id="boton">', nuevo)
        self.assertIn('<canvas id="lienzo">', nuevo)
        self.assertLess(nuevo.index('<canvas id="lienzo">'),
                        nuevo.index('<script src="app.js">'))

    def test_anuncia_continuacion(self):
        f = self.mod._anuncia_continuacion
        self.assertTrue(f("Ahí están, en la carpeta. Los leo."))
        self.assertTrue(f("Voy a revisar los ids del HTML."))
        self.assertFalse(f("Listo. Guardé juego.html y juego.js."))
        self.assertFalse(f(""))

    def test_narracion_no_corta_el_turno(self):
        with open(os.path.join(self.tmp.name, "a.js"), "w") as fh:
            pass
        paso1 = ("[TOOL]\nnombre: crear\narchivo: a.js\ncontenido:\n"
                 "let x = 1;\n[/TOOL]")
        secuencia = iter([paso1,
                          "Ahí están los archivos. Los leo para confirmar.",
                          "Listo, todo funciona correctamente."])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme algo"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un script", max_pasos=8)
        self.assertTrue(any("narr" in str(e.get("texto", "")).lower()
                            for e in eventos if e.get("tipo") == "aviso"),
                        [e for e in eventos if e.get("tipo") == "aviso"])
        self.assertIn("Listo", res["respuesta"])

    def test_referencias_en_subcarpeta(self):
        self._escribir("proyecto/index.html",
                       '<html><body><script src="app.js"></script></body></html>')
        self._escribir("proyecto/app.js", "let x = 1;\n")
        problemas = self.mod._chequear_consistencia_proyecto(
            ["proyecto/index.html", "proyecto/app.js"])
        self.assertEqual(problemas, [])

class RespuestaCortadaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)
        cls.vjs = importar("services.tools.verificador_js", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_continuacion_fusiona_bloque_cortado(self):
        secuencia = iter([
            "[TOOL]\nnombre: crear\narchivo: a.js\ncontenido:\nlet x = [",
            "1, 2];\nconsole.log(x);\n[/TOOL]",
            "Listo, creado el archivo.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un script"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un script", max_pasos=6)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "a.js")))
        contenido = open(os.path.join(self.tmp.name, "a.js"),
                         encoding="utf-8").read()
        self.assertIn("let x = [1, 2];", contenido)
        self.assertIn("console.log", contenido)
        self.assertTrue(any("cortada" in str(e.get("texto", ""))
                            for e in eventos if e.get("tipo") == "aviso"))

    def test_salida_en_falso_con_solo_carpeta(self):
        secuencia = iter([
            "[TOOL: mkdir | nombre: proy]",
            "Listo, completado.",
            "[TOOL]\nnombre: crear\narchivo: proy/app.js\ncontenido:\n"
            "let x = 1;\n[/TOOL]",
            "Listo ahora sí, archivo creado.",
        ])
        eventos = []
        res = self.mod.ejecutar_tarea(
            [{"role": "user", "content": "hazme un script"}],
            generar=lambda msgs: next(secuencia),
            emitir=eventos.append, objetivo="hazme un script", max_pasos=8)
        self.assertTrue(any("sin haber creado" in str(e.get("texto", ""))
                            for e in eventos if e.get("tipo") == "aviso"))
        self.assertIn("proy/app.js", [a.replace("\\", "/")
                                      for a in res["archivos"]])
        self.assertNotIn("proy", res["archivos"])

class ArnesV3Tests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vjs = importar("services.tools.verificador_js", cls)

    def setUp(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")

    def test_handler_con_referenceerror_es_fallo_duro(self):
        html = '<html><body><canvas id="c"></canvas></body></html>'
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "document.addEventListener('keydown', () => { funcionInexistente(); });\n"
              "function loop() { ctx.fillRect(0,0,5,5); requestAnimationFrame(loop); }\n"
              "requestAnimationFrame(loop);\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=10)
        self.assertFalse(ok, det)
        self.assertIn("funcionInexistente", det)

    def test_relleno_de_inputs_ejercita_la_logica(self):
        html = ('<html><body><input id="expr" type="number">'
                '<button id="go"></button><canvas id="c"></canvas></body></html>')
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "const entrada = document.getElementById('expr');\n"
              "document.getElementById('go').addEventListener('click', () => {\n"
              "  const v = parseFloat(entrada.value);\n"
              "  if (!isNaN(v)) { ctx.fillRect(0, 0, v, v); }\n"
              "});\n"
              "ctx.fillRect(0,0,1,1);\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=5)
        self.assertTrue(ok, det)
        # con los rellenos numéricos (2, 5, -3) el click debió dibujar de más
        draws = int(re.search(r"(\d+) llamadas de dibujo", det).group(1))
        self.assertGreater(draws, 1)

    def test_detector_nan_en_dibujo(self):
        html = '<html><body><canvas id="c"></canvas></body></html>'
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "for (let i = 0; i < 30; i++) { ctx.lineTo(i, NaN); }\n"
              "ctx.stroke();\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=5)
        self.assertFalse(ok)
        self.assertIn("NaN", det)

    def test_replica_bug_graficadora_math_sin_multiplicado(self):
        # RÉPLICA EXACTA del incidente: la guarda de multiplicación implícita
        # rompe Math.sin(x) -> Math.sin*(x) -> NaN en todo.
        html = ('<html><body><input id="fx" type="text">'
                '<button id="plot"></button><canvas id="c"></canvas></body></html>')
        js = (
            "function compile(expr) {\n"
            "  let s = expr.replace(/sin/g, 'Math.sin');\n"
            "  s = s.replace(/([a-zA-Z])(\\()/g, (m, a) => a + '*(');\n"
            "  return new Function('x', 'Math', 'return (' + s + ');');\n"
            "}\n"
            "const ctx = document.getElementById('c').getContext('2d');\n"
            "const entrada = document.getElementById('fx');\n"
            "document.getElementById('plot').addEventListener('click', () => {\n"
            "  const fn = compile(entrada.value || 'x');\n"
            "  for (let i = 0; i < 50; i++) {\n"
            "    let y; try { y = fn(i / 10, Math); } catch (e) { y = NaN; }\n"
            "    if (isFinite(y)) { ctx.lineTo(i, y); }\n"
            "  }\n"
            "  ctx.stroke();\n"
            "});\n"
            "ctx.fillRect(0,0,1,1);\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=5)
        self.assertFalse(ok, det)
        self.assertIn("Math.sin*", det)  # el cuerpo roto queda evidenciado

    def test_app_de_formulario_sin_canvas_sin_falsos_positivos(self):
        html = ('<html><body><input id="nom" type="text">'
                '<input id="edad" type="number">'
                '<button id="ok"></button><div id="out"></div></body></html>')
        js = (
            "const out = document.getElementById('out');\n"
            "document.getElementById('ok').addEventListener('click', () => {\n"
            "  const n = document.getElementById('nom').value;\n"
            "  const e = parseInt(document.getElementById('edad').value, 10) || 0;\n"
            "  out.textContent = 'Hola ' + n + ' (' + e + ')';\n"
            "});\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=5)
        self.assertTrue(ok, det)

class ToolsSistemaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def test_procesos_lista_algo(self):
        r = self.cat._h_procesos({})
        self.assertTrue(r.startswith("Procesos abiertos"), r[:80])
        self.assertIn("MB", r)

    def test_procesos_con_filtro_inexistente(self):
        r = self.cat._h_procesos({"filtro": "zzz_no_existe_zzz"})
        self.assertIn("No encontré", r)

    def test_info_sistema(self):
        r = self.cat._h_info_sistema({})
        self.assertIn("SO:", r)
        self.assertIn("RAM:", r)
        self.assertIn("CPU:", r)

    def test_finalizar_proceso_pide_datos(self):
        r = self.cat._h_finalizar_proceso({})
        self.assertTrue(r.startswith("ERROR"), r)

    def test_tools_registradas(self):
        from services.tools import registro
        for nombre in ("procesos", "info_sistema", "finalizar_proceso"):
            self.assertIsNotNone(registro.obtener(nombre), nombre)
        from services.tools import permisos
        self.assertFalse(permisos.tool_requiere_confirmacion("procesos"))
        self.assertFalse(permisos.tool_requiere_confirmacion("info_sistema"))
        self.assertTrue(permisos.tool_requiere_confirmacion("finalizar_proceso"))


class VisionAPIFallbackTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vision = importar("services.image_vision", cls)

    def test_api_vision_desactivada_sin_modo_api(self):
        from model import config_manager
        real = config_manager.cargar_configuracion
        with patch.object(config_manager, "cargar_configuracion",
                          return_value={"modo_api_chat": False}):
            self.assertFalse(self.vision._api_vision_activa())

    def test_descripcion_via_api_sin_config_devuelve_vacio(self):
        import services.image_vision as iv
        with patch("model.constantes.obtener_config_api",
                   return_value={"base_url": "", "api_key": "",
                                 "modelo_chat": ""}):
            self.assertEqual(iv._descripcion_via_api("x.png"), "")

class VerificadorVisualTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vv = importar("services.tools.verificador_visual", cls)
        cls.mod = importar("services.tools.bucle", cls)
        cls.traza = importar("services.tools.traza", cls)
        cls.ws = importar("utils.workspace", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.ws, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.tr = self.traza.Traza(guardar_log=False)

    def test_driver_inyectado_con_acciones_y_escapado(self):
        html = "<html><body><h1>x</h1></body></html>"
        acciones = [{"click": "#a"}, {"fill": {"selector": "#b", "valor": "2"}},
                    {"wait": 100}]
        salida = self.vv._inyectar_driver(html, acciones, True)
        self.assertIn('"#a"', salida)
        self.assertIn("</body>", salida)
        self.assertLess(salida.index("<script>"), salida.index("</body>"))
        self.assertIn('var RELLENAR = true', salida)
        # </ dentro del JSON queda escapado (no rompe el HTML)
        salida2 = self.vv._inyectar_driver(html, [{"fill": {"selector": "#x",
                                                            "valor": "</script>"}}], False)
        self.assertNotIn('"valor": "</script>"', salida2)
        self.assertIn("var RELLENAR = false", salida2)

    def test_botones_del_html_con_etiquetas(self):
        html = ('<nav><button class="tab" data-tab="g2d">Gráfica 2D</button>'
                '<button id="plot">Graficar</button></nav>')
        botones = self.vv.botones_del_html(html)
        self.assertEqual(len(botones), 2)
        self.assertEqual(botones[0]["etiqueta"], "Gráfica 2D")
        self.assertEqual(botones[0]["id"], "")
        self.assertEqual(botones[1]["id"], "plot")
        self.assertEqual(botones[1]["etiqueta"], "Graficar")

    def test_estados_automaticos_respetan_tope_y_estado_cero(self):
        html = "".join(f"<button>b{i}</button>" for i in range(10))
        estados = self.vv._estados_automaticos(html, 3)
        self.assertEqual(len(estados), 3)
        self.assertEqual(estados[0]["acciones"], [])
        self.assertFalse(estados[0]["rellenar"])
        self.assertTrue(all(e["rellenar"] for e in estados[1:]))
        self.assertEqual(estados[1]["acciones"][0]["click"], "1")

    def test_parsear_veredicto_json_y_texto(self):
        f = self.vv._parsear_veredicto
        v = f('{"renderizado": true, "canvas_vacio": true, "descripcion": "x", '
              '"zonas_vacias": ["canvas"], "errores_visibles": []}')
        self.assertTrue(v["renderizado"])
        self.assertTrue(v["canvas_vacio"])
        v2 = f("La página está completamente en blanco, no se ve nada")
        self.assertFalse(v2["renderizado"])
        v3 = f('{"renderizado": true, "canvas_vacio": null}')
        self.assertIsNone(v3["canvas_vacio"])

    def test_parsear_veredicto_puntaje_y_criticas(self):
        v = self.vv._parsear_veredicto(
            '{"renderizado": true, "canvas_vacio": false, "descripcion": "x", '
            '"puntaje": 2, "criticas": ["personaje plano", "sin sombreado"]}')
        self.assertEqual(v["puntaje"], 2)
        self.assertIn("personaje plano", v["criticas"])
        self.assertEqual(self.vv.VISUAL_PUNTAJE_MINIMO >= 3, True)

    def test_capturar_pagina_sin_navegador_devuelve_vacio(self):
        with patch.object(self.vv, "_ruta_navegador", return_value=""):
            self.assertEqual(self.vv.capturar_pagina("x.html"), [])

    def test_capturar_pagina_inyecta_y_analiza(self):
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as fh:
            fh.write("<html><body><button id='b'>Ir</button></body></html>")
        pngs = []

        def fake_captura(nav, url, ruta_png, perfil):
            import base64
            from PIL import Image
            Image.new("RGB", (10, 10), (7, 7, 7)).save(ruta_png)
            pngs.append(ruta_png)
            return True

        with patch.object(self.vv, "_ruta_navegador",
                          return_value="C:/falso/chrome.exe"), \
             patch.object(self.vv, "_ejecutar_captura",
                          side_effect=fake_captura), \
             patch.object(self.vv, "vision_disponible", return_value=False):
            capturas = self.vv.capturar_pagina("index.html", max_estados=2)
        self.assertEqual(len(capturas), 2)
        self.assertTrue(all(os.path.exists(c["png"]) for c in capturas))
        self.assertEqual(capturas[0]["analisis"], {})

    def test_puerta_visual_bloquea_canvas_vacio(self):
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as fh:
            fh.write("<html><body><canvas id='c'></canvas></body></html>")
        captura = [{"estado": 1, "etiqueta": "click «Gráfica 2D»",
                    "png": "", "analisis": {
                        "renderizado": True, "canvas_vacio": True,
                        "descripcion": "el área principal está vacía",
                        "zonas_vacias": ["canvas"], "errores_visibles": []}}]
        with patch.object(self.vv, "navegador_disponible", return_value=True), \
             patch.object(self.vv, "capturar_pagina", return_value=captura):
            problemas = self.mod._verificacion_visual_proyecto(
                ["index.html"], self.tr, 1)
        self.assertTrue(any("VACÍA" in p for p in problemas), problemas)

    def test_puerta_visual_ok_no_bloquea(self):
        with open(os.path.join(self.tmp.name, "index.html"), "w",
                  encoding="utf-8") as fh:
            fh.write("<html><body><canvas id='c'></canvas></body></html>")
        captura = [{"estado": 1, "etiqueta": "click «Graficar»", "png": "",
                    "analisis": {"renderizado": True, "canvas_vacio": False,
                                 "descripcion": "se ve una curva azul",
                                 "zonas_vacias": [], "errores_visibles": []}}]
        with patch.object(self.vv, "navegador_disponible", return_value=True), \
             patch.object(self.vv, "capturar_pagina", return_value=captura):
            problemas = self.mod._verificacion_visual_proyecto(
                ["index.html"], self.tr, 1)
        self.assertEqual(problemas, [])

    def test_tools_captura_registradas(self):
        from services.tools import registro, permisos
        for nombre in ("capturar_pagina", "capturar_pantalla"):
            self.assertIsNotNone(registro.obtener(nombre), nombre)
            self.assertFalse(permisos.tool_requiere_confirmacion(nombre))


class ArnesSelectoresTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vjs = importar("services.tools.verificador_js", cls)

    def setUp(self):
        if not self.vjs.node_disponible():
            self.skipTest("node no disponible")

    def test_clase_sin_id_recibe_clicks(self):
        # pestaña por clase (sin id) que al clicarla dibuja: debe contar.
        html = ('<html><body><button class="tab" data-tab="x">Ir</button>'
                '<canvas id="c"></canvas></body></html>')
        js = ("const ctx = document.getElementById('c').getContext('2d');\n"
              "document.querySelectorAll('.tab').forEach(t => "
              "t.addEventListener('click', () => { ctx.fillRect(0,0,5,5); }));\n")
        self.assertTrue(True)
        ok, det = self.vjs.verificar_js(js, html, ticks=5)
        self.assertTrue(ok, det)
        self.assertGreaterEqual(
            int(__import__("re").search(r"(\d+) llamadas de dibujo", det).group(1)), 1)

    def test_dimensiones_canvas_desde_atributos(self):
        html = '<html><body><canvas id="c" width="900" height="520"></canvas></body></html>'
        js = ("const c = document.getElementById('c');\n"
              "const ctx = c.getContext('2d');\n"
              "const r = c.getBoundingClientRect();\n"
              "if (r.width > 500) { ctx.fillRect(0, 0, 10, 10); }\n")
        ok, det = self.vjs.verificar_js(js, html, ticks=3)
        self.assertTrue(ok, det)
        self.assertGreaterEqual(
            int(__import__("re").search(r"(\d+) llamadas de dibujo", det).group(1)), 1)

class ImageSearchTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.image_search", cls)

    def test_slug(self):
        self.assertEqual(self.mod._slug("Anime girl, neon!"),
                         "anime_girl_neon")

    def test_buscar_sin_consulta_devuelve_vacio(self):
        self.assertEqual(self.mod.buscar_imagenes("", 3), [])
