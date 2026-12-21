"""Bancos de lenguaje detectados localmente y compartidos por Local, API e Híbrido."""

import re
from pathlib import Path

from services.chat_rapido import normalizar

MAX_REFERENCIA = 3600

REGLAS = {
    "html": (
        "HTML5 semántico y completo: <!doctype html>, lang, meta viewport, un solo <main>, "
        "encabezados jerárquicos, formularios con label y botones type. Usa el banco visual local "
        "(z-panel/z-btn/z-input si aplica) y CSS integrado responsive; no dejes controles sin acción."
    ),
    "css": (
        "CSS con variables :root, layout flexible con grid/flex, unidades relativas, foco visible, "
        "contraste suficiente y media queries. Conserva el estilo pedido por el usuario."
    ),
    "javascript": (
        "JavaScript sin dependencias externas: 'use strict', funciones pequeñas, una sola ruta de "
        "eventos para botones y teclado, validación visible, sin eval/Function ni red no solicitada."
    ),
    "typescript": (
        "TypeScript estricto: tipos explícitos en APIs públicas, sin any innecesario, manejo de errores "
        "y pruebas o comandos npm coherentes con package.json."
    ),
    "python": (
        "Python 3 con biblioteca estándar salvo dependencia pedida: funciones pequeñas, main guard, "
        "errores claros, sin eval/exec y pruebas unittest/pytest cuando corresponda."
    ),
    "java": (
        "Java moderno: clase pública en su archivo, main estático, tipos explícitos, Scanner/entrada "
        "validada, sin dependencias externas y compilable con javac."
    ),
    "rust": (
        "Rust edition 2021: fn main, tipos explícitos cuando haya ambigüedad, Result/Option sin panic "
        "en entradas, std cuando sea posible y compilación con rustc/cargo sin warnings graves."
    ),
    "go": (
        "Go idiomático: package main, imports usados, errores comprobados, gofmt, sin dependencias "
        "externas salvo petición y pruebas con go test cuando corresponda."
    ),
    "c": (
        "C estándar: prototipos, comprobación de errores de memoria/entrada, sin desbordamientos y "
        "compilación con gcc/clang."
    ),
    "cpp": (
        "C++ moderno: RAII, contenedores estándar, const-correctness, sin memoria manual innecesaria "
        "y compilación con g++/clang++."
    ),
    "csharp": (
        "C# moderno: tipos explícitos, manejo de excepciones, async cuando aplique y proyecto "
        "compilable con dotnet."
    ),
    "php": (
        "PHP moderno: entrada validada, escape de salida HTML, sin funciones peligrosas y "
        "compatible con PHP 8."
    ),
    "ruby": (
        "Ruby idiomático: métodos pequeños, manejo de errores y pruebas cuando corresponda."
    ),
    "sql": (
        "SQL portable: tablas/columnas explícitas, claves y restricciones, consultas parametrizadas "
        "cuando haya valores del usuario."
    ),
}

ALIAS = {
    "html5": "html",
    "htm": "html",
    "xhtml": "html",
    "css3": "css",
    "js": "javascript",
    "node": "javascript",
    "nodejs": "javascript",
    "jsx": "javascript",
    "ts": "typescript",
    "tsx": "typescript",
    "py": "python",
    "python3": "python",
    "rs": "rust",
    "cargo": "rust",
    "golang": "go",
    "c++": "cpp",
    "cxx": "cpp",
    "cs": "csharp",
    "c#": "csharp",
}

EXTENSIONES = {
    ".html": "html",
    ".htm": "html",
    ".xhtml": "html",
    ".css": "css",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".py": "python",
    ".pyw": "python",
    ".java": "java",
    ".rs": "rust",
    ".go": "go",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".sql": "sql",
}

MANIFIESTOS = {
    "package.json": "javascript",
    "tsconfig.json": "typescript",
    "requirements.txt": "python",
    "pyproject.toml": "python",
    "setup.py": "python",
    "cargo.toml": "rust",
    "go.mod": "go",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "java",
    "index.html": "html",
}

_PATRONES = [
    (
        "html",
        re.compile(
            r"\b(html5?|htm|pagina web|sitio web|landing|interfaz web|frontend|"
            r"aplicacion web|app web|dashboard|tablero|tarjeta|presentacion|"
            r"formulario|diseno web|diseno de pagina|pagina)\b"
        ),
    ),
    ("css", re.compile(r"\b(css3?|hoja de estilos|estilos? visual(?:es)?)\b")),
    (
        "javascript",
        re.compile(
            r"\b(javascript|js|node(?:\.js)?|jsx|ecmascript)\b|\.(?:m?js|jsx)\b"
        ),
    ),
    ("typescript", re.compile(r"\b(typescript|tsx?)\b|\.(?:tsx?)\b")),
    (
        "python",
        re.compile(
            r"\b(python|pytest|django|flask|fastapi|tkinter|pandas|numpy)\b|\.pyw?\b"
        ),
    ),
    (
        "java",
        re.compile(r"\bjava\b(?!script)|\.java\b|javac|\bjdk\b|\bmaven\b|\bgradle\b"),
    ),
    ("rust", re.compile(r"\b(rust|rustc|cargo)\b|\.rs\b|wasm32")),
    (
        "go",
        re.compile(
            r"\bgolang\b|\.go\b|\bgo\s+(?:mod|test|run|build|vet)\b|```go\b|\ben\s+go\b"
        ),
    ),
    ("c", re.compile(r"(?<![\w+])(?:lenguaje\s+)?c\b(?!\+\+|#)|\.c\b|\.h\b|\bgcc\b")),
    ("cpp", re.compile(r"\bc\+\+|cpp\b|\.(?:cpp|cc|cxx|hpp)\b|\bg\+\+\b")),
    ("csharp", re.compile(r"\bc#|csharp|\.cs\b|\.net\b|dotnet")),
    ("php", re.compile(r"\bphp\b|\.php\b")),
    ("ruby", re.compile(r"\bruby\b|\.rb\b")),
    ("sql", re.compile(r"\bsql\b|\.sql\b|sqlite|postgres|mysql")),
]

_DISENO = re.compile(
    r"\b(diseno|bonito|bonita|estilo|paleta|aero|vidrio|tarjeta|pagina|"
    r"presentacion|landing|interfaz|formulario|dashboard|portada)\b"
)


def registrar(nombre, guia, *, alias=(), extensiones=(), patron=None, manifiestos=()):
    """Permite ampliar el banco sin tocar los flujos que lo consumen."""
    clave = ALIAS.get(normalizar(nombre), normalizar(nombre))
    if not clave or not str(guia or "").strip():
        raise ValueError("El banco necesita nombre y guía.")
    REGLAS[clave] = str(guia).strip()
    for item in alias:
        ALIAS[normalizar(item)] = clave
    for ext in extensiones:
        ext = str(ext).lower()
        EXTENSIONES[ext if ext.startswith(".") else "." + ext] = clave
    for archivo in manifiestos:
        MANIFIESTOS[Path(str(archivo)).name.lower()] = clave
    if patron:
        _PATRONES.append((clave, re.compile(patron, re.IGNORECASE)))
    return clave


def _de_ruta(valor):
    nombre = Path(str(valor or "").replace("\\", "/")).name.lower()
    if nombre in MANIFIESTOS:
        return [MANIFIESTOS[nombre]]
    return [lang for ext, lang in EXTENSIONES.items() if nombre.endswith(ext)]


def detectar(texto="", archivos=None, sesion=None):
    """Devuelve lenguajes presentes en el pedido, archivos o sesión, sin duplicados."""
    encontrados = []

    def agregar(lang):
        lang = ALIAS.get(str(lang or "").lower(), str(lang or "").lower())
        if lang in REGLAS and lang not in encontrados:
            encontrados.append(lang)

    crudo = str(texto or "").lower()
    s = normalizar(texto)
    for lang, patron in _PATRONES:
        if patron.search(crudo) or patron.search(s):
            agregar(lang)
    for item in list(archivos or []) + [
        str(x)
        for x in (texto and re.findall(r"[\w./\\-]+\.(?:[\w]+)\b", str(texto)) or [])
    ]:
        for lang in _de_ruta(item):
            agregar(lang)
    if isinstance(sesion, dict):
        for item in sesion.get("archivos") or []:
            for lang in _de_ruta(item):
                agregar(lang)
        for item in sesion.get("lenguajes") or []:
            agregar(item)
        for item in sesion.get("manifiestos") or {}:
            for lang in _de_ruta(item):
                agregar(lang)
    if not encontrados and _DISENO.search(s):
        agregar("html")
        agregar("css")
    # HTML y CSS suelen ir juntos; JS solo si se pidió o hay script.
    if (
        "html" in encontrados
        and "css" not in encontrados
        and re.search(
            r"\b(estilo|diseno|bonit|presentacion|tarjeta|pagina|web)\w*\b", s
        )
    ):
        agregar("css")
    return encontrados


def referencia(texto="", archivos=None, sesion=None, *, max_chars=MAX_REFERENCIA):
    """Guía compacta para el prompt. Vacía si no se detecta lenguaje."""
    lenguajes = detectar(texto, archivos, sesion)
    if not lenguajes:
        return ""
    lineas = [
        "Banco local de lenguajes (obligatorio; aplica estas reglas aunque el usuario no las mencione):"
    ]
    for lang in lenguajes:
        lineas.append(f"- {lang}: {REGLAS[lang]}")
    if "html" in lenguajes:
        lineas.append(
            "- html visual: usa el banco visual local y entrega un documento completo; "
            "reutiliza un archivo existente en vez de crear copias si el usuario lo pide."
        )
    lineas.append(
        "Mantén el lenguaje y los archivos pedidos. Si hay pruebas, ejecútalas y corrige los fallos; "
        "no declares éxito sin verificarlas."
    )
    texto_final = "\n".join(lineas)
    if len(texto_final) > max_chars:
        texto_final = texto_final[: max_chars - 3].rstrip() + "..."
    return texto_final
