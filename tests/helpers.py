from __future__ import annotations

import importlib
import sys
from pathlib import Path
from unittest import TestCase, SkipTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def importar(nombre: str, test: TestCase):
    """
    Importa un módulo del proyecto.

    Un fallo de importación por un módulo local es un FAIL.
    Si falta una dependencia externa opcional, el test queda SKIP con el
    nombre de la dependencia. Así no se esconden errores del propio código.
    """
    try:
        return importlib.import_module(nombre)
    except ModuleNotFoundError as exc:
        faltante = exc.name or ""
        modulos_propios = (
            "model", "services", "utils", "view",
        )
        if faltante.startswith(modulos_propios):
            raise
        reason = (
            f"Dependencia externa no instalada: {faltante}. "
            f"El módulo {nombre} no puede probarse en este entorno."
        )
        if isinstance(test, type):
            raise SkipTest(reason)
        test.skipTest(reason)


def recargar(nombre: str, test: TestCase):
    sys.modules.pop(nombre, None)
    return importar(nombre, test)


def assert_contains(test: TestCase, texto: str, *partes: str):
    for parte in partes:
        test.assertIn(parte, texto, f"No apareció {parte!r} en: {texto!r}")
