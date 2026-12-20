"""Restricciones de edición cuando la petición excluye la terminal."""
import os
import re
from pathlib import Path


HERRAMIENTAS = frozenset({
    "leer", "listar", "buscar", "localizar", "buscar_archivos",
    "crear", "editar", "agregar", "mkdir", "plan", "plan_marcar", "actualizar_plan",
})

GUIA = (
    "El usuario restringió la tarea a edición de archivos. Lee los archivos existentes antes de "
    "modificarlos. Conserva las funciones y constantes ajenas al cambio. Para archivos nuevos, "
    "escribe directamente la implementación completa con crear. Entrega todos los módulos indicados. "
    "Antes de escribir, simula a mano un caso normal y dos casos límite. Revisa tipos, formatos, "
    "entradas vacías y qué resultado o excepción debe producir cada caso. Prefiere algoritmos sencillos, "
    "sin pasos redundantes. No ejecutes código ni propongas comandos. Al terminar usa responder. "
    "Las pruebas de ejecución quedan pendientes."
)


def sin_terminal(objetivo):
    actual = (objetivo or "").rsplit("Petición actual:\n", 1)[-1]
    return bool(re.search(
        r"\b(?:sin (?:usar (?:la )?)?(?:terminal|consola|comandos)|"
        r"no (?:uses|utilices|abras) (?:la )?(?:terminal|consola)|"
        r"no ejecutes (?:el )?(?:c[oó]digo|comandos|pruebas)|"
        r"(?:without|no) (?:shell|terminal)|do not run (?:commands|tests|code))\b",
        actual, re.I))


def revisar(nombre, texto):
    """Valida sin importar el módulo ni escribir bytecode en el proyecto."""
    if Path(nombre).suffix.lower() != ".py":
        return None
    if not texto.strip():
        return False, "El módulo está vacío."
    try:
        compile(texto, nombre, "exec", dont_inherit=True)
    except (SyntaxError, ValueError, OverflowError, RecursionError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return True, "Sintaxis Python correcta. Ejecución pendiente."


def destinos_explicitos(objetivo, nombres):
    """Restringir escrituras solo si el usuario ha cerrado la lista de archivos."""
    actual = (objetivo or "").rsplit("Petición actual:\n", 1)[-1]
    if not re.search(r"\b(?:s[oó]lo|[uú]nicamente|exclusivamente)\s+"
                     r"(?:(?:modifica|edita|crea)\s+)?(?:los archivos (?:solicitados|indicados)|"
                     r"(?:ese|este) archivo)\b", actual, re.I):
        return set()
    return {normalizar(n) for n in nombres}


def normalizar(nombre):
    from utils.workspace import ruta_base
    return os.path.normcase(os.path.normpath(os.path.join(ruta_base(), nombre)))
