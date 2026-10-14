import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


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
