import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class WorkspaceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("utils.workspace", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._patch = patch.object(
            self.mod, "cargar_configuracion",
            return_value={"ruta_archivos": self.tmp.name})
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def _crear(self, rel, contenido="hola"):
        ruta = os.path.join(self.tmp.name, rel)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        return ruta

    def test_ruta_base_configurada(self):
        self.assertEqual(self.mod.ruta_base(),
                         os.path.abspath(self.tmp.name))

    def test_resolver_rechaza_escape(self):
        self.assertIsNone(self.mod.resolver_seguro("..\\secreto.txt")[0])
        self.assertIsNone(self.mod.resolver_seguro("../secreto.txt")[0])
        self.assertIsNone(self.mod.resolver_seguro("sub/../../x.txt")[0])

    def test_resolver_rechaza_absoluta_y_unidad(self):
        self.assertIsNone(self.mod.resolver_seguro("C:\\Windows\\x.txt")[0])
        self.assertIsNone(self.mod.resolver_seguro("\\\\server\\share")[0])

    def test_resolver_acepta_relativa(self):
        ruta, base = self.mod.resolver_seguro("sub/nota.txt")
        self.assertIsNotNone(ruta)
        self.assertTrue(self.mod._esta_dentro(base, ruta))

    def test_resolver_acepta_absoluta_dentro_del_workspace(self):
        ruta, base = self.mod.resolver_seguro(
            os.path.join(self.tmp.name, "sub", "nota.txt"))
        self.assertIsNotNone(ruta)
        self.assertTrue(self.mod._esta_dentro(base, ruta))
        self.assertIsNone(self.mod.resolver_seguro(
            os.path.join(os.path.dirname(self.tmp.name), "fuera.txt"))[0])

    def test_listar_ws(self):
        self._crear("a.txt")
        self._crear("sub/b.py")
        res = self.mod.listar_ws()
        self.assertTrue(res["ok"])
        nombres = {it["nombre"] for it in res["items"]}
        self.assertIn("a.txt", nombres)
        self.assertIn("sub", nombres)

    def test_leer_texto(self):
        self._crear("nota.txt", "contenido de prueba")
        res = self.mod.leer_archivo_ws("nota.txt")
        self.assertTrue(res["ok"])
        self.assertIn("contenido de prueba", res["texto"])

    def test_leer_rechaza_fuera(self):
        self._crear("nota.txt")
        res = self.mod.leer_archivo_ws("../nota.txt")
        self.assertFalse(res["ok"])

    def test_leer_rechaza_carpeta(self):
        os.makedirs(os.path.join(self.tmp.name, "sub"))
        res = self.mod.leer_archivo_ws("sub")
        self.assertFalse(res["ok"])

    def test_leer_rechaza_binario(self):
        # Un binario REAL (con bytes NUL) se rechaza; ya no se rechaza por
        # extensión, para poder leer cualquier archivo de texto.
        with open(os.path.join(self.tmp.name, "foto.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x00")
        res = self.mod.leer_archivo_ws("foto.png")
        self.assertFalse(res["ok"])

    def test_crear_archivo(self):
        res = self.mod.crear_archivo_ws("nuevo.txt", "abc")
        self.assertTrue(res["ok"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "nuevo.txt")))

    def test_crear_no_sobrescribe_sin_permiso(self):
        self._crear("existe.txt", "viejo")
        res = self.mod.crear_archivo_ws("existe.txt", "nuevo")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("existe"))
        with open(os.path.join(self.tmp.name, "existe.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "viejo")

    def test_crear_sobrescribe_con_permiso(self):
        self._crear("existe.txt", "viejo")
        res = self.mod.crear_archivo_ws("existe.txt", "nuevo", sobrescribir=True)
        self.assertTrue(res["ok"])
        self.assertTrue(res["sobrescrito"])

    def test_crear_en_subcarpeta(self):
        res = self.mod.crear_archivo_ws("sub/dir/x.py", "print(1)")
        self.assertTrue(res["ok"])
        self.assertTrue(
            os.path.exists(os.path.join(self.tmp.name, "sub", "dir", "x.py")))

    def test_crear_rechaza_fuera(self):
        res = self.mod.crear_archivo_ws("../evil.txt", "x")
        self.assertFalse(res["ok"])

    # ------------------------------------------------- detección de intención

    def test_detectar_guardado(self):
        self.assertEqual(
            self.mod.detectar_peticion_guardado("guárdalo como tetris.html"),
            {"nombre": "tetris.html"})
        self.assertEqual(
            self.mod.detectar_peticion_guardado("guardalo en main.py"),
            {"nombre": "main.py"})
        self.assertIsNone(
            self.mod.detectar_peticion_guardado("hola cómo estás"))

    def test_detectar_listar(self):
        r = self.mod.detectar_peticion_listar("lista los archivos de mi carpeta")
        self.assertIsNotNone(r)
        self.assertEqual(r["tipo"], "listar")
        self.assertIsNone(self.mod.detectar_peticion_listar("hola"))

    def test_detectar_leer(self):
        r = self.mod.detectar_peticion_leer("lee el archivo informe.pdf")
        self.assertIsNotNone(r)
        self.assertEqual(r["tipo"], "leer")
        self.assertTrue(r["menciona_archivo"])
        r2 = self.mod.detectar_peticion_leer("revisa main.py y dime qué hace")
        self.assertIsNotNone(r2)
        self.assertTrue(r2["tiene_extension"])
        self.assertTrue(r2["pide_accion"])

    # ----------------------------------------------- operaciones nuevas

    def test_crear_carpeta(self):
        res = self.mod.crear_carpeta_ws("proyectos/java")
        self.assertTrue(res["ok"])
        self.assertTrue(os.path.isdir(
            os.path.join(self.tmp.name, "proyectos", "java")))

    def test_crear_carpeta_existente(self):
        os.makedirs(os.path.join(self.tmp.name, "existe"))
        res = self.mod.crear_carpeta_ws("existe")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("existe"))

    def test_crear_carpeta_fuera(self):
        self.assertFalse(self.mod.crear_carpeta_ws("../evil")["ok"])

    def test_modificar_reemplaza_con_conteo(self):
        self._crear("main.py", "foo bar foo")
        res = self.mod.modificar_archivo_ws("main.py", buscar="foo",
                                            reemplazo="baz")
        self.assertTrue(res["ok"])
        self.assertEqual(res["reemplazos"], 2)
        with open(os.path.join(self.tmp.name, "main.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "baz bar baz")

    def test_modificar_agrega_al_final(self):
        self._crear("main.py", "linea1")
        res = self.mod.modificar_archivo_ws("main.py", agregar="linea2")
        self.assertTrue(res["ok"])
        with open(os.path.join(self.tmp.name, "main.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "linea1\nlinea2")

    def test_modificar_no_encontrado(self):
        self._crear("main.py", "hola")
        res = self.mod.modificar_archivo_ws("main.py", buscar="xxx",
                                            reemplazo="y")
        self.assertFalse(res["ok"])

    def test_renombrar(self):
        self._crear("viejo.txt", "x")
        res = self.mod.renombrar_ws("viejo.txt", "nuevo.txt")
        self.assertTrue(res["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "viejo.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "nuevo.txt")))

    def test_renombrar_a_existente(self):
        self._crear("a.txt")
        self._crear("b.txt")
        res = self.mod.renombrar_ws("a.txt", "b.txt")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("existe"))

    def test_eliminar_archivo(self):
        self._crear("basura.txt")
        res = self.mod.eliminar_archivo_ws("basura.txt")
        self.assertTrue(res["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "basura.txt")))

    def test_eliminar_no_borra_carpeta(self):
        os.makedirs(os.path.join(self.tmp.name, "sub"))
        res = self.mod.eliminar_archivo_ws("sub")
        self.assertFalse(res["ok"])

    def test_eliminar_carpeta_con_recursivo(self):
        sub = os.path.join(self.tmp.name, "sub")
        os.makedirs(sub)
        self._crear("sub/dentro.txt", "x")
        res = self.mod.eliminar_archivo_ws("sub", recursivo=True)
        self.assertTrue(res["ok"], res)
        self.assertFalse(os.path.exists(sub))

    def test_crear_pdf(self):
        res = self.mod.crear_pdf_ws("informe.pdf", titulo="Título",
                                    cuerpo="Contenido de prueba del PDF.")
        self.assertTrue(res["ok"])
        ruta = os.path.join(self.tmp.name, "informe.pdf")
        self.assertTrue(os.path.exists(ruta))
        self.assertGreater(os.path.getsize(ruta), 0)
        import fitz
        doc = fitz.open(ruta)
        try:
            texto = "".join(p.get_text() for p in doc)
        finally:
            doc.close()
        self.assertIn("prueba", texto)

    def test_detectar_crear_carpeta(self):
        r = self.mod.detectar_peticion_crear_carpeta("crea la carpeta proyectos")
        self.assertEqual(r, {"nombre": "proyectos"})
        self.assertIsNone(self.mod.detectar_peticion_crear_carpeta("hola"))

    def test_detectar_renombrar(self):
        r = self.mod.detectar_peticion_renombrar("renombra notas.txt a apuntes.txt")
        self.assertEqual(r["origen"], "notas.txt")
        self.assertEqual(r["destino"], "apuntes.txt")

    def test_detectar_eliminar(self):
        r = self.mod.detectar_peticion_eliminar("borra el archivo viejo.txt")
        self.assertEqual(r, {"nombre": "viejo.txt"})
        self.assertIsNone(self.mod.detectar_peticion_eliminar("borra la carpeta"))

    def test_detectar_modificar(self):
        r = self.mod.detectar_peticion_modificar("cambia foo por bar en main.py")
        self.assertEqual(r["tipo"], "reemplazar")
        self.assertEqual(r["buscar"], "foo")
        self.assertEqual(r["archivo"], "main.py")
        r2 = self.mod.detectar_peticion_modificar(
            "agrega al final de main.py: print(1)")
        self.assertEqual(r2["tipo"], "agregar")
        self.assertEqual(r2["contenido"], "print(1)")

    def test_detectar_crear_archivo(self):
        r = self.mod.detectar_peticion_crear_archivo(
            "crea un archivo saludo.py que diga print('hola')")
        self.assertEqual(r["nombre"], "saludo.py")
        self.assertIn("print", r["contenido"])
        r_pdf = self.mod.detectar_peticion_crear_archivo(
            "crea un pdf que diga hola mundo")
        self.assertEqual(r_pdf["extension"], ".pdf")

    # ------------------------------------------- fix de secuestro (F0.5)

    _TETRIS = ("Dame un juego 3d en javascript para correrlo directamente tipo "
               "tetris 3d, con cubos que van cayendo, crea el archivo en la "
               "carpeta porfa")

    def test_extraer_nombre_no_secuestra_mensaje_tetris(self):
        self.assertIsNone(self.mod.detectar_peticion_guardado(self._TETRIS))
        self.assertIsNone(self.mod.detectar_peticion_crear_carpeta(self._TETRIS))

    def test_guardado_nombre_explicito_sigue_funcionando(self):
        self.assertEqual(
            self.mod.detectar_peticion_guardado("guardalo en main.py"),
            {"nombre": "main.py"})
        self.assertEqual(
            self.mod.detectar_peticion_guardado("guardalo como tetris.html"),
            {"nombre": "tetris.html"})

    def test_crear_archivo_en_la_carpeta_sin_nombre(self):
        self.assertIsNone(
            self.mod.detectar_peticion_crear_carpeta(
                "crea el archivo en la carpeta"))

    def test_build_save_detecta_y_sugiere(self):
        r = self.mod.detectar_peticion_build_save(self._TETRIS)
        self.assertIsNotNone(r)
        self.assertTrue(r["sugerencia"].endswith(".html"))

    def test_build_save_no_aplica_a_prosa(self):
        self.assertIsNone(self.mod.detectar_peticion_build_save(
            "escribeme un cuento bonito sobre el mar y guardalo"))
        self.assertIsNone(self.mod.detectar_peticion_build_save("hola como estas"))

    def test_sugerir_nombre_archivo_por_lenguaje(self):
        self.assertTrue(self.mod.sugerir_nombre_archivo(
            "hazme un tetris 3d en javascript").endswith(".html"))
        self.assertTrue(self.mod.sugerir_nombre_archivo(
            "crea un script de python que ordene una lista").endswith(".py"))
        self.assertTrue(self.mod.sugerir_nombre_archivo(
            "hazme un programa en java").endswith(".java"))
