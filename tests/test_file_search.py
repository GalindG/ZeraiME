from datetime import datetime, timedelta
from unittest import TestCase

from .helpers import importar


def archivo(nombre, extension, tamano, modificado=0, ruta=None):
    return {
        "nombre": nombre,
        "ruta": ruta or f"C:/{nombre}",
        "extension": extension,
        "tamano_bytes": tamano,
        "modificado": modificado,
    }


class FileSearchTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.file_search_engine", cls)

    def test_formatear_tamano_kb(self):
        self.assertEqual(self.mod.formatear_tamano(1024), "1 KB")

    def test_formatear_tamano_mb(self):
        self.assertEqual(
            self.mod.formatear_tamano(1024 ** 2),
            "1.0 MB",
        )

    def test_formatear_tamano_gb(self):
        self.assertEqual(
            self.mod.formatear_tamano(1024 ** 3),
            "1.00 GB",
        )

    def test_buscar_por_nombre_ignora_mayusculas_espacios_guiones_y_guiones_bajos(self):
        indice = [
            archivo("Informe_Final-2026.pdf", "pdf", 100),
            archivo("foto.jpg", "jpg", 200),
        ]
        resultado = self.mod.buscar_por_nombre(
            indice,
            "informe final 2026",
        )
        self.assertEqual(
            [x["nombre"] for x in resultado],
            ["Informe_Final-2026.pdf"],
        )

    def test_buscar_por_extension_normaliza_punto(self):
        indice = [
            archivo("a.pdf", "pdf", 100),
            archivo("b.jpg", "jpg", 100),
        ]
        resultado = self.mod.buscar_por_extension(indice, [".PDF"])
        self.assertEqual([x["nombre"] for x in resultado], ["a.pdf"])

    def test_buscar_por_tamano_incluye_los_dos_limites(self):
        mb = 1024 * 1024
        indice = [
            archivo("a.txt", "txt", 1 * mb),
            archivo("b.txt", "txt", 5 * mb),
            archivo("c.txt", "txt", 10 * mb),
        ]
        resultado = self.mod.buscar_por_tamano(
            indice,
            min_mb=5,
            max_mb=10,
        )
        self.assertEqual(
            [x["nombre"] for x in resultado],
            ["b.txt", "c.txt"],
        )

    def test_buscar_por_fecha_incluye_los_limites(self):
        indice = [
            archivo("a.txt", "txt", 1, 10),
            archivo("b.txt", "txt", 1, 20),
            archivo("c.txt", "txt", 1, 30),
        ]
        resultado = self.mod.buscar_por_fecha(indice, 20, 30)
        self.assertEqual(
            [x["nombre"] for x in resultado],
            ["b.txt", "c.txt"],
        )

    def test_detectar_idioma_nombre(self):
        self.assertEqual(
            self.mod.detectar_idioma_nombre("Informe_de_reunión.pdf"),
            "es",
        )
        self.assertEqual(
            self.mod.detectar_idioma_nombre("Project_Report.pdf"),
            "en",
        )
        self.assertEqual(
            self.mod.detectar_idioma_nombre("IMG_1234.jpg"),
            "",
        )

    def test_buscar_por_idioma(self):
        indice = [
            archivo("Informe_de_reunion.pdf", "pdf", 100),
            archivo("Project_Report.pdf", "pdf", 100),
        ]
        self.assertEqual(
            len(self.mod.buscar_por_idioma(indice, "es")),
            1,
        )
        self.assertEqual(
            len(self.mod.buscar_por_idioma(indice, "en")),
            1,
        )
        self.assertIs(
            self.mod.buscar_por_idioma(indice, "fr"),
            indice,
        )

    def test_consulta_tamano_mas_de_5_gb(self):
        resultado = self.mod.interpretar_consulta_tamano(
            "archivos de más de 5 GB"
        )
        self.assertEqual(resultado["min_mb"], 5 * 1024)
        self.assertIsNone(resultado["max_mb"])

    def test_consulta_tamano_menos_de_2_mb(self):
        resultado = self.mod.interpretar_consulta_tamano(
            "archivos de menos de 2 MB"
        )
        self.assertIsNone(resultado["min_mb"])
        self.assertEqual(resultado["max_mb"], 2)

    def test_consulta_tamano_medio_giga_aproximado(self):
        resultado = self.mod.interpretar_consulta_tamano(
            "archivos de aproximadamente medio giga"
        )
        self.assertAlmostEqual(resultado["min_mb"], 409.6, places=2)
        self.assertAlmostEqual(resultado["max_mb"], 614.4, places=2)

    def test_consulta_top_pesados_usa_limite_por_defecto(self):
        resultado = self.mod.interpretar_consulta_top_pesados(
            "los archivos más pesados"
        )
        self.assertEqual(resultado["tipo"], "top_pesados")
        self.assertEqual(
            resultado["limite"],
            self.mod._TOP_PESADOS_LIMITE_DEFAULT,
        )

    def test_consulta_top_pesados_lee_numero(self):
        self.assertEqual(
            self.mod.interpretar_consulta_top_pesados(
                "los 5 archivos más grandes"
            ),
            {"tipo": "top_pesados", "limite": 5},
        )

    def test_consulta_fecha_hoy(self):
        hoy = datetime.now().strftime("%Y-%m-%d")
        resultado = self.mod.interpretar_consulta_fecha("archivos de hoy")
        self.assertEqual(resultado["fecha_desde"], hoy)
        self.assertEqual(resultado["fecha_hasta"], hoy)

    def test_consulta_fecha_ayer(self):
        ayer = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        resultado = self.mod.interpretar_consulta_fecha("archivos de ayer")
        self.assertEqual(resultado["fecha_desde"], ayer)
        self.assertEqual(resultado["fecha_hasta"], ayer)

    def test_consulta_fecha_mes_pasado(self):
        resultado = self.mod.interpretar_consulta_fecha("archivos del mes pasado")
        self.assertIsNotNone(resultado)
        self.assertLessEqual(
            resultado["fecha_desde"],
            resultado["fecha_hasta"],
        )

    def test_consulta_fecha_ano_explicito(self):
        resultado = self.mod.interpretar_consulta_fecha("archivos del año 2024")
        self.assertEqual(resultado["fecha_desde"], "2024-01-01")
        self.assertEqual(resultado["fecha_hasta"], "2024-12-31")

    def test_interpretar_consulta_fecha_sin_fecha(self):
        self.assertIsNone(
            self.mod.interpretar_consulta_fecha("archivos grandes")
        )

    def test_calcular_estructura_acumula_carpetas(self):
        import os
        raiz = os.path.normpath(os.path.join("tmp", "Datos"))
        sub = os.path.join(raiz, "Sub")
        indice = [
            archivo(
                "a.txt", "txt", 100,
                ruta=os.path.join(raiz, "a.txt"),
            ),
            archivo(
                "b.txt", "txt", 300,
                ruta=os.path.join(sub, "b.txt"),
            ),
        ]
        pesos, directos, subcarpetas = self.mod.calcular_estructura_carpetas(
            indice, raiz
        )

        self.assertEqual(pesos[raiz]["tamano_bytes"], 400)
        self.assertEqual(pesos[raiz]["num_archivos"], 2)
        self.assertEqual(len(directos[raiz]), 1)
        self.assertIn(sub, subcarpetas[raiz])

    def test_formatear_resultado_legible(self):
        dato = archivo(
            "documento.pdf",
            "pdf",
            1024 ** 2,
            0,
            ruta=r"C:\Docs\documento.pdf",
        )
        resultado = self.mod.formatear_resultado_legible(dato)
        self.assertIn("documento.pdf", resultado)
        self.assertIn("1.0 MB", resultado)
