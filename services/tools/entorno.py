"""Detección del entorno del proyecto y receta de verificación.

No ejecuta nada por sí solo: mira archivos, manifiestos y runtimes instalados,
y devuelve al agente una receta concreta de instalar/compilar/probar/ejecutar.
Así el bucle deja de adivinar el lenguaje y puede verificar de verdad.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time

from utils.workspace import resolver_seguro

_CACHE = "cache/entorno.json"
_MAX_ARCHIVOS = 5000
_MAX_TEXTO = 300_000
_DIRS_IGNORADAS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "cache", "dist", "build", "target", "bin", "obj", ".idea", ".vscode",
    "imagenes", "coverage", ".next", ".nuxt", ".svelte-kit",
}

_EXT_LENGUAJE = {
    ".py": "python", ".pyw": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".jsx": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".html": "html", ".htm": "html", ".css": "css", ".scss": "css",
    ".vue": "vue", ".svelte": "svelte", ".astro": "astro",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin",
    ".cs": "csharp", ".fs": "fsharp", ".vb": "vbnet",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp",
    ".cc": "cpp", ".go": "go", ".rs": "rust", ".rb": "ruby",
    ".php": "php", ".dart": "dart", ".swift": "swift", ".m": "objc",
    ".lua": "lua", ".r": "r", ".pl": "perl", ".scala": "scala",
    ".groovy": "groovy", ".hs": "haskell", ".ex": "elixir", ".exs": "elixir",
    ".clj": "clojure", ".zig": "zig", ".nim": "nim", ".jl": "julia",
    ".sol": "solidity", ".glsl": "glsl", ".wgsl": "wgsl", ".hlsl": "hlsl",
    ".sql": "sql", ".sh": "bash", ".ps1": "powershell", ".bat": "batch",
}

_RUNTIMES = {
    "python": (("python", "py", "python3"), "--version"),
    "node": (("node",), "--version"),
    "npm": (("npm",), "--version"),
    "java": (("java",), "-version"),
    "javac": (("javac",), "-version"),
    "dotnet": (("dotnet",), "--version"),
    "go": (("go",), "version"),
    "rustc": (("rustc",), "--version"),
    "cargo": (("cargo",), "--version"),
    "php": (("php",), "--version"),
    "ruby": (("ruby",), "--version"),
    "gcc": (("gcc",), "--version"),
    "g++": (("g++",), "--version"),
    "clang": (("clang",), "--version"),
    "cmake": (("cmake",), "--version"),
    "make": (("make",), "--version"),
    "mvn": (("mvn", "mvn.cmd"), "-version"),
    "gradle": (("gradle", "gradle.bat"), "--version"),
    "dart": (("dart",), "--version"),
    "flutter": (("flutter",), "--version"),
    "composer": (("composer",), "--version"),
    "bundle": (("bundle",), "--version"),
    "docker": (("docker",), "--version"),
}

# winget: IDs conocidos; si uno falla, el instalador puede buscar.
_INSTALACION = {
    "python": ["winget install --id Python.Python.3.12 --scope user "
               "--accept-package-agreements --accept-source-agreements"],
    "node": ["winget install --id OpenJS.NodeJS.LTS --scope user "
             "--accept-package-agreements --accept-source-agreements"],
    "java": ["winget install --id EclipseAdoptium.Temurin.21.JDK --scope user "
             "--accept-package-agreements --accept-source-agreements"],
    "csharp": ["winget install --id Microsoft.DotNet.SDK.8 --scope user "
               "--accept-package-agreements --accept-source-agreements"],
    "cpp": ["winget install --id BrechtSanders.WinLibs.POSIX.UCRT --scope user "
            "--accept-package-agreements --accept-source-agreements"],
    "c": ["winget install --id BrechtSanders.WinLibs.POSIX.UCRT --scope user "
          "--accept-package-agreements --accept-source-agreements"],
    "go": ["winget install --id GoLang.Go --scope user "
           "--accept-package-agreements --accept-source-agreements"],
    "rust": ["winget install --id Rustlang.Rustup --scope user "
             "--accept-package-agreements --accept-source-agreements"],
    "php": ["winget install --id PHP.PHP --scope user "
            "--accept-package-agreements --accept-source-agreements"],
    "ruby": ["winget install --id RubyInstallerTeam.Ruby.3.3 --scope user "
             "--accept-package-agreements --accept-source-agreements"],
    "dart": ["winget install --id Google.Dart --scope user "
             "--accept-package-agreements --accept-source-agreements"],
    "docker": ["winget install --id Docker.DockerDesktop "
               "--accept-package-agreements --accept-source-agreements"],
}


# --------------------------------------------------------------- utilidades

def refrescar_path() -> None:
    """Relee PATH del registro en Windows tras instalar con winget.

    El proceso ya está arrancado y no ve el PATH nuevo; sin esto, el agente
    instala Go/Rust y sigue diciendo que no existe hasta reiniciar la app.
    """
    if os.name != "nt":
        return
    try:
        import winreg
    except Exception:
        return

    def _leer(root, clave):
        try:
            with winreg.OpenKey(root, clave) as k:
                valor, _tipo = winreg.QueryValueEx(k, "Path")
                return str(valor or "")
        except Exception:
            return ""

    maquina = _leer(
        winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
    usuario = _leer(winreg.HKEY_CURRENT_USER, "Environment")
    actual = os.environ.get("PATH", "")
    partes = []
    for bloque in (actual, maquina, usuario):
        for p in str(bloque).split(os.pathsep):
            if not p:
                continue
            p = os.path.expandvars(p)
            if p and p not in partes:
                partes.append(p)
    os.environ["PATH"] = os.pathsep.join(partes)


def _norm_rel(ruta: str) -> str:
    return str(ruta or "").replace("\\", "/").strip("/")


def _leer_texto(ruta: str, maximo: int = _MAX_TEXTO) -> str:
    try:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            return f.read(maximo)
    except Exception:
        return ""


def _leer_json(ruta: str):
    try:
        return json.loads(_leer_texto(ruta))
    except Exception:
        return None


def _listar(raiz: str) -> list[str]:
    archivos = []
    inicio = len(os.path.abspath(raiz)) + 1
    for actual, dirs, files in os.walk(raiz):
        rel_dir = actual[inicio:] if len(actual) >= inicio else ""
        profundidad = 0 if not rel_dir else rel_dir.count(os.sep) + 1
        if profundidad > 5:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d.lower() not in _DIRS_IGNORADAS]
        for nombre in files:
            if len(archivos) >= _MAX_ARCHIVOS:
                return archivos
            archivos.append(_norm_rel(os.path.join(rel_dir, nombre)))
    return archivos


def _version(ejecutable: str, flag: str) -> str:
    try:
        proc = subprocess.run(
            [ejecutable, flag], capture_output=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        datos = (proc.stdout or b"") + (proc.stderr or b"")
        texto = datos.decode("utf-8", "replace") or datos.decode("latin-1", "replace")
        return texto.splitlines()[0].strip()[:120] if texto.strip() else ""
    except Exception:
        return ""


def _buscar_runtime(cand):
    ruta = shutil.which(cand)
    if not ruta and cand in ("rustc", "cargo"):
        ruta = shutil.which(cand, path=os.path.expanduser("~/.cargo/bin"))
    return ruta


def _detectar_runtime(nombre: str, detallado: bool) -> dict:
    candidatos, flag = _RUNTIMES[nombre]
    for cand in candidatos:
        ruta = _buscar_runtime(cand)
        if ruta:
            return {"ok": True, "path": ruta,
                    "version": _version(ruta, flag) if detallado else ""}
    return {"ok": False, "path": "", "version": ""}


def _python_proyecto(raiz: str) -> str:
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python",
                "venv/Scripts/python.exe", "venv/bin/python"):
        if os.path.isfile(os.path.join(raiz, rel)):
            return rel.replace("\\", "/")
    return "python"


def _hay(archivos: list[str], *nombres: str) -> bool:
    conjunto = {a.lower() for a in archivos}
    return any(n.lower() in conjunto for n in nombres)


def _alguno(archivos: list[str], patron: str) -> bool:
    rx = re.compile(patron, re.IGNORECASE)
    return any(rx.search(a) for a in archivos)


def _entrada(archivos: list[str], lenguaje: str) -> str:
    preferidos = {
        "python": ("main.py", "app.py", "run.py", "launcher.py", "src/main.py", "src/app.py"),
        "javascript": ("index.js", "server.js", "src/index.js", "src/main.js",
                       "app.js"),
        "typescript": ("src/index.ts", "src/main.ts", "index.ts"),
        "java": ("src/main/java/Main.java", "Main.java", "src/Main.java"),
        "csharp": ("Program.cs", "src/Program.cs"),
        "go": ("main.go", "cmd/main.go"),
        "rust": ("src/main.rs", "main.rs"),
        "php": ("index.php", "public/index.php"),
        "ruby": ("main.rb", "app.rb"),
        "dart": ("bin/main.dart", "lib/main.dart"),
    }
    conjunto = {a.lower(): a for a in archivos}
    for p in preferidos.get(lenguaje, ()):
        if p.lower() in conjunto:
            return conjunto[p.lower()]
    return ""


def _ui(archivos: list[str], raiz: str, lenguaje_principal: str) -> str:
    if _alguno(archivos, r"(^|/)index\.html?$") or any(
            a.lower().endswith((".html", ".htm")) for a in archivos):
        return "web"
    py_texto = ""
    for a in archivos:
        if a.lower().endswith((".py", ".pyw")):
            py_texto += _leer_texto(os.path.join(raiz, a), 60_000)
            if len(py_texto) > 200_000:
                break
    if re.search(r"\b(tkinter|customtkinter|PySide|PyQt|kivy|wxPython)\b",
                 py_texto):
        return "desktop"
    for a in archivos:
        if a.lower().endswith((".csproj", ".vbproj")):
            texto = _leer_texto(os.path.join(raiz, a), 80_000)
            if re.search(r"UseWindowsForms|UseWPF|Microsoft\.NET\.Sdk\.WindowsDesktop",
                         texto, re.IGNORECASE):
                return "desktop"
    paquete = {}
    for a in archivos:
        if a.lower() == "package.json":
            paquete = _leer_json(os.path.join(raiz, a)) or {}
            deps = dict(paquete.get("dependencies") or {})
            deps.update(paquete.get("devDependencies") or {})
            if any(k in deps for k in ("electron", "@tauri-apps/api",
                                       "react-native", "expo")):
                return "desktop"
            if any(k in deps for k in ("react", "react-dom", "vue", "svelte",
                                       "next", "nuxt", "@angular/core",
                                       "solid-js", "astro")):
                return "web"
    if lenguaje_principal in ("html", "vue", "svelte", "astro"):
        return "web"
    if lenguaje_principal in ("javascript", "typescript"):
        # Un proyecto Node con scripts/bin es CLI o servidor, no una web.
        if paquete.get("scripts") or paquete.get("bin"):
            return "cli"
        return "library"
    if lenguaje_principal:
        return "cli"
    return "library"


def _tests_detectados(archivos: list[str]) -> bool:
    return (
        any(a.lower().startswith("tests/") or a.lower().startswith("test/")
            for a in archivos)
        or _alguno(archivos, r"(^|/)(test_[^/]+\.py|[^/]+_test\.py)$")
        or _alguno(archivos, r"(^|/)[^/]+\.(test|spec)\.(js|jsx|ts|tsx)$")
        or _alguno(archivos, r"(^|/)[^/]+Tests?\.(java|cs)$")
    )


def _script_package(raiz: str, nombre: str) -> str:
    datos = _leer_json(os.path.join(raiz, "package.json")) or {}
    return str((datos.get("scripts") or {}).get(nombre) or "")


# ------------------------------------------------------------------ recetas

def _comando_asgi(raiz, archivos, py):
    """Descubre una instancia FastAPI real sin importar ni ejecutar el proyecto."""
    preferred = _entrada(archivos, 'python')
    ordered = ([preferred] if preferred else []) + [rel for rel in archivos if rel != preferred]
    for rel in ordered:
        parts = rel.replace('\\', '/').split('/')
        if any(part in ('tests', 'test') for part in parts[:-1]) or parts[-1].startswith('test_'):
            continue
        if not rel.endswith('.py') or not all(part.isidentifier() for part in rel[:-3].replace('\\', '/').split('/')):
            continue
        source = _leer_texto(os.path.join(raiz, rel))
        if 'fastapi' not in source:
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        factories, modules = set(), set()
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module == 'fastapi':
                factories.update(alias.asname or alias.name for alias in node.names if alias.name == 'FastAPI')
            elif isinstance(node, ast.Import):
                modules.update(alias.asname or alias.name for alias in node.names if alias.name == 'fastapi')
        for node in tree.body:
            value = getattr(node, 'value', None)
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or not isinstance(value, ast.Call):
                continue
            fn = value.func
            constructor = (isinstance(fn, ast.Name) and fn.id in factories or
                isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in modules and fn.attr == 'FastAPI')
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if constructor and len(targets) == 1 and isinstance(targets[0], ast.Name):
                module = rel[:-3].replace('\\', '.').replace('/', '.')
                return f'{py} -m uvicorn {module}:{targets[0].id} --host 127.0.0.1 --port {{puerto}}'
    return ''


def _receta_python(raiz: str, archivos: list[str], entrada: str,
                   instalado: bool) -> dict:
    py = _python_proyecto(raiz) if instalado else "python"
    instalar = []
    py_instalar = py
    if _hay(archivos, "requirements.txt") or _hay(archivos, "pyproject.toml"):
        if not os.path.isdir(os.path.join(raiz, ".venv")) and \
                not os.path.isdir(os.path.join(raiz, "venv")) and instalado:
            instalar.append("python -m venv .venv")
            # La instalación propuesta aún no existe: no usarla para probar.
            py_instalar = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
        if _hay(archivos, "requirements.txt"):
            instalar.append(f"{py_instalar} -m pip install -r requirements.txt")
        if _hay(archivos, "pyproject.toml"):
            instalar.append(f"{py_instalar} -m pip install -e .")
    probar = []
    # Scripts de test propios en la raíz (p. ej. test_mcp.py --verbose):
    # no son pytest/unittest, así que se ejecutan directamente y PRIMERO.
    sueltos = [a for a in archivos
               if re.match(r"(^|/)test_[^/]+\.py$", a)
               and not a.lower().startswith("tests/")]
    for rel in sueltos[:1]:
        texto_test = _leer_texto(os.path.join(raiz, rel), 60_000)
        if "--verbose" in texto_test or "sys.argv" in texto_test:
            probar.append(f"{py} {rel} --verbose")
    if _tests_detectados(archivos):
        fuentes_test = "\n".join(_leer_texto(os.path.join(raiz, a), 60_000)
                                  for a in archivos if re.search(r"(^|/)(test_[^/]+|[^/]+_test)\.py$", a))
        usa_unittest = bool(re.search(r"(?:import|from)\s+unittest\b", fuentes_test))
        usa_pytest = bool(re.search(r"(?:import|from)\s+pytest\b|^def test_", fuentes_test, re.M))
        # Pytest también recoge TestCase. En suites mixtas, detenerse tras
        # unittest dejaría sin ejecutar las funciones de pytest.
        if usa_pytest or not usa_unittest:
            probar.append(f"{py} -m pytest -q")
        else:
            probar.append(f"{py} -m unittest discover -q")
    ejecutar = []
    asgi = _comando_asgi(raiz, archivos, py)
    backend = entrada if entrada.endswith(('.py', '.pyw')) else _entrada(archivos, 'python')
    if asgi:
        ejecutar.append(asgi)
    elif backend:
        ejecutar.append(f"{py} {backend}")
    return {
        "instalar": instalar,
        "compilar": [f"{py} -m compileall -q ."],
        "probar": probar,
        "ejecutar": ejecutar,
        "lint": [f"{py} -m ruff check ."],
        "runtime": py,
    }


def _receta_node(raiz: str, archivos: list[str], entrada: str) -> dict:
    instalar = []
    if not os.path.isdir(os.path.join(raiz, "node_modules")) and \
            _hay(archivos, "package.json"):
        instalar.append("npm install")
    compilar = []
    if _script_package(raiz, "build"):
        compilar.append("npm run build")
    elif _hay(archivos, "tsconfig.json"):
        compilar.append("npx tsc --noEmit")
    probar = []
    if _script_package(raiz, "test"):
        probar.append("npm test")
    elif _hay(archivos, "vitest.config.ts", "vitest.config.js"):
        probar.append("npx vitest run")
    elif _hay(archivos, "jest.config.js", "jest.config.ts"):
        probar.append("npx jest --runInBand")
    ejecutar = []
    if _script_package(raiz, "start"):
        ejecutar.append("npm start")
    elif _script_package(raiz, "dev"):
        ejecutar.append("npm run dev")
    elif entrada:
        ejecutar.append(f"node {entrada}")
    return {
        "instalar": instalar,
        "compilar": compilar,
        "probar": probar,
        "ejecutar": ejecutar,
        "lint": ["npm run lint"] if _script_package(raiz, "lint") else [],
        "runtime": "node",
    }


def _receta_java(raiz: str, archivos: list[str], entrada: str) -> dict:
    if _hay(archivos, "pom.xml"):
        return {"instalar": [], "compilar": ["mvn -q -DskipTests package"],
                "probar": ["mvn test"], "ejecutar": ["mvn -q exec:java"],
                "lint": [], "runtime": "mvn"}
    if _hay(archivos, "build.gradle", "build.gradle.kts"):
        gradle = "gradlew.bat" if os.name == "nt" and \
            _hay(archivos, "gradlew.bat") else (
                "./gradlew" if _hay(archivos, "gradlew") else "gradle")
        return {"instalar": [], "compilar": [f"{gradle} build -x test"],
                "probar": [f"{gradle} test"], "ejecutar": [f"{gradle} run"],
                "lint": [], "runtime": "gradle"}
    clase = ""
    if entrada:
        clase = os.path.splitext(os.path.basename(entrada))[0]
    return {
        "instalar": [],
        "compilar": [f"javac -d out {entrada}"] if entrada else [],
        "probar": [],
        "ejecutar": [f"java -cp out {clase}"] if clase else [],
        "lint": [],
        "runtime": "javac",
    }


def _receta_dotnet(raiz: str, archivos: list[str]) -> dict:
    return {
        "instalar": ["dotnet restore"],
        "compilar": ["dotnet build"],
        "probar": ["dotnet test"],
        "ejecutar": ["dotnet run"],
        "lint": [],
        "runtime": "dotnet",
    }


def _receta_go(raiz: str, archivos: list[str]) -> dict:
    return {
        "instalar": ["go mod download"] if _hay(archivos, "go.mod") else [],
        "compilar": ["go build ./..."],
        "probar": ["go test ./..."],
        "ejecutar": ["go run ."],
        "lint": ["go vet ./..."],
        "runtime": "go",
    }


def _receta_rust(raiz: str, archivos: list[str]) -> dict:
    if not _hay(archivos, "Cargo.toml"):
        return {"instalar": [], "compilar": [], "probar": [], "ejecutar": [],
                "lint": [], "runtime": "rustc"}
    return {
        "instalar": [],
        "compilar": ["cargo build"],
        "probar": ["cargo test"],
        "ejecutar": ["cargo run"],
        "lint": ["cargo clippy"],
        "runtime": "cargo",
    }


def _receta_c(raiz: str, archivos: list[str], lenguaje: str) -> dict:
    if _hay(archivos, "CMakeLists.txt"):
        return {
            "instalar": [],
            "compilar": ["cmake -S . -B build",
                          "cmake --build build"],
            "probar": ["ctest --test-dir build --output-on-failure"],
            "ejecutar": [],
            "lint": [],
            "runtime": "cmake",
        }
    if _hay(archivos, "Makefile", "makefile"):
        return {"instalar": [], "compilar": ["make"],
                "probar": ["make test"], "ejecutar": [], "lint": [],
                "runtime": "make"}
    entrada = _entrada(archivos, lenguaje)
    if lenguaje == "cpp":
        cmd = f"g++ -std=c++17 -O2 -o app {entrada or 'main.cpp'}"
        run = "app.exe" if os.name == "nt" else "./app"
    else:
        cmd = f"gcc -O2 -o app {entrada or 'main.c'}"
        run = "app.exe" if os.name == "nt" else "./app"
    return {"instalar": [], "compilar": [cmd], "probar": [],
            "ejecutar": [run], "lint": [], "runtime": "gcc"}


def _receta_web(archivos: list[str], entrada: str) -> dict:
    return {
        "instalar": [],
        "compilar": [],
        "probar": [],
        "ejecutar": [],
        "lint": [],
        "runtime": "",
        "ui": "web",
        "entrada": entrada or "index.html",
    }


def _elegir_receta(raiz: str, archivos: list[str], lenguajes: list[str],
                   runtimes: dict, ui: str, entrada: str) -> dict:
    principal = lenguajes[0] if lenguajes else ""
    py_ok = runtimes.get("python", {}).get("ok")

    if _hay(archivos, "package.json"):
        return _receta_node(raiz, archivos, entrada)
    if py_ok and (principal == "python" or _hay(
            archivos, "requirements.txt", "pyproject.toml", "setup.py")):
        return _receta_python(raiz, archivos, entrada, py_ok)
    if ui == "web" and not principal:
        return _receta_web(archivos, entrada)
    if _hay(archivos, "pom.xml", "build.gradle", "build.gradle.kts") or \
            principal == "java":
        return _receta_java(raiz, archivos, entrada)
    if _alguno(archivos, r"\.(csproj|sln)$") or principal == "csharp":
        return _receta_dotnet(raiz, archivos)
    if _hay(archivos, "go.mod") or principal == "go":
        return _receta_go(raiz, archivos)
    if principal == "rust" and ui == "web" and not _hay(archivos, "Cargo.toml"):
        return _receta_web(archivos, entrada)
    if _hay(archivos, "Cargo.toml") or principal == "rust":
        return _receta_rust(raiz, archivos)
    if principal in ("c", "cpp") or _hay(
            archivos, "CMakeLists.txt", "Makefile", "makefile"):
        return _receta_c(raiz, archivos, principal or "cpp")
    if principal == "php":
        return {"instalar": ["composer install"] if _hay(
            archivos, "composer.json") else [],
            "compilar": ["php -l " + (entrada or "index.php")],
            "probar": ["vendor/bin/phpunit"] if _hay(
                archivos, "composer.json") else [],
            "ejecutar": ["php " + (entrada or "index.php")],
            "lint": [], "runtime": "php"}
    if principal == "ruby":
        return {"instalar": ["bundle install"] if _hay(
            archivos, "Gemfile") else [],
            "compilar": ["ruby -c " + (entrada or "main.rb")],
            "probar": ["bundle exec rspec"] if _hay(
                archivos, "Gemfile") else [],
            "ejecutar": ["ruby " + (entrada or "main.rb")],
            "lint": [], "runtime": "ruby"}
    if principal == "dart":
        return {"instalar": ["flutter pub get"],
                "compilar": ["flutter build apk --debug"],
                "probar": ["flutter test"], "ejecutar": ["flutter run"],
                "lint": [], "runtime": "flutter"}
    if ui == "web":
        return _receta_web(archivos, entrada)
    return {"instalar": [], "compilar": [], "probar": [], "ejecutar": [],
            "lint": [], "runtime": ""}


def _faltantes(lenguajes: list[str], runtimes: dict, cargo=True) -> list[str]:
    requeridos = {
        "python": ("python",), "javascript": ("node",), "typescript": ("node",),
        "java": ("java", "javac"), "csharp": ("dotnet",), "go": ("go",),
        "rust": ("rustc", "cargo") if cargo else ("rustc",), "php": ("php",), "ruby": ("ruby",),
        "c": ("gcc",), "cpp": ("g++", "gcc"), "dart": ("dart",),
    }
    faltan = []
    for lang in lenguajes:
        for rt in requeridos.get(lang, ()):
            if not runtimes.get(rt, {}).get("ok") and lang not in faltan:
                faltan.append(lang)
                break
    return faltan


def detectar(proyecto: str = "", detallado: bool = True) -> dict:
    refrescar_path()
    raiz, base = resolver_seguro(proyecto or ".")
    if not raiz or not os.path.isdir(raiz):
        return {"ok": False, "error": "el proyecto no existe dentro del workspace",
                "raiz": base}
    archivos = _listar(raiz)

    conteo = {}
    for a in archivos:
        ext = os.path.splitext(a)[1].lower()
        lang = _EXT_LENGUAJE.get(ext)
        if lang:
            conteo[lang] = conteo.get(lang, 0) + 1
    # HTML solo no debería eclipsar al lenguaje real.
    lenguajes = [k for k, _v in sorted(conteo.items(),
                                       key=lambda kv: (-kv[1], kv[0]))
                 if k not in ("css", "html")]
    if conteo.get("html") and not lenguajes:
        lenguajes = ["html"]
    if "html" in conteo and "javascript" in lenguajes:
        lenguajes = [l for l in lenguajes if l != "html"]

    runtimes = {}
    if detallado:
        for nombre in _RUNTIMES:
            runtimes[nombre] = _detectar_runtime(nombre, detallado)
    else:
        for nombre, (cands, _flag) in _RUNTIMES.items():
            runtimes[nombre] = {"ok": any(_buscar_runtime(c) for c in cands),
                                "path": "", "version": ""}

    principal = lenguajes[0] if lenguajes else ""
    ui = _ui(archivos, raiz, principal)
    if ui == "web" and not _hay(archivos, "package.json"):
        htmls = [a for a in archivos
                 if a.lower().endswith((".html", ".htm"))]
        entrada = next((a for a in htmls
                        if os.path.basename(a).lower() == "index.html"),
                       htmls[0] if htmls else "index.html")
    else:
        entrada = _entrada(archivos, principal)
    receta = _elegir_receta(raiz, archivos, lenguajes, runtimes, ui, entrada)
    receta.setdefault("ui", ui)
    receta.setdefault("entrada", entrada)
    faltan = _faltantes(lenguajes, runtimes, _hay(archivos, "Cargo.toml"))
    instalacion = []
    for lang in faltan:
        for cmd in _INSTALACION.get(lang, []):
            if cmd not in instalacion:
                instalacion.append(cmd)

    manifiestos = [a for a in archivos if os.path.basename(a).lower() in {
        "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
        "pyproject.toml", "requirements.txt", "setup.py", "setup.cfg",
        "pom.xml", "build.gradle", "build.gradle.kts", "gradlew",
        "go.mod", "go.sum", "cargo.toml", "cargo.lock", "composer.json",
        "gemfile", "gemfile.lock", "pubspec.yaml", "cmakelists.txt",
        "makefile", "dockerfile", "docker-compose.yml", "docker-compose.yaml",
    }]
    return {
        "ok": True,
        "raiz": raiz,
        "archivos": archivos[:250],
        "total_archivos": len(archivos),
        "manifiestos": manifiestos,
        "lenguajes": lenguajes,
        "principal": principal,
        "ui": ui,
        "entrada": receta.get("entrada", ""),
        "runtimes": runtimes if detallado else {
            k: {"ok": v["ok"]} for k, v in runtimes.items()},
        "faltantes": faltan,
        "instalacion": instalacion,
        "receta": receta,
        "tests_detectados": _tests_detectados(archivos),
        "generado": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def guardar_cache(datos: dict, base: str) -> str:
    try:
        ruta = os.path.join(base, _CACHE)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        return ruta
    except Exception:
        return ""


def receta_texto(datos: dict) -> str:
    if not datos.get("ok"):
        return ""
    r = datos.get("receta") or {}
    lineas = [
        f"Entorno: {', '.join(datos.get('lenguajes') or ['?'])} · "
        f"UI: {datos.get('ui')} · entrada: {datos.get('entrada') or '(auto)'}",
    ]
    for clave, etiqueta in (("instalar", "Instalar"),
                            ("compilar", "Compilar"),
                            ("probar", "Probar"),
                            ("ejecutar", "Ejecutar"),
                            ("lint", "Lint")):
        cmds = r.get(clave) or []
        if cmds:
            lineas.append(f"{etiqueta}: " + " ; ".join(cmds[:4]))
    if datos.get("faltantes"):
        lineas.append("Runtimes faltantes: " + ", ".join(datos["faltantes"]))
        if datos.get("instalacion"):
            lineas.append("Instalación sugerida: " + " ; ".join(
                datos["instalacion"][:4]))
    return "\n".join(lineas)


# ------------------------------------------------------------------ handler

def _h_entorno(p: dict) -> str:
    proyecto = p.get("proyecto") or p.get("subcarpeta") or p.get("ruta") or ""
    detallado = str(p.get("detallado", "true")).strip().lower() not in (
        "0", "false", "no", "off")
    datos = detectar(proyecto, detallado=detallado)
    if not datos.get("ok"):
        return f"ERROR: {datos.get('error')}"
    try:
        from utils.workspace import ruta_base
        guardar_cache(datos, ruta_base())
    except Exception:
        pass
    resumen = receta_texto(datos)
    return (resumen + "\n\nDETALLE:\n"
            + json.dumps(datos, ensure_ascii=False, indent=2)[:14000])


def _h_instalar(p: dict) -> str:
    """Instala toolchains faltantes o dependencias del proyecto."""
    from services.tools.ejecutar import ejecutar_sync, _formatear_resultado

    objetivo = p.get("lenguajes") or p.get("lenguaje") or p.get("paquete") \
        or p.get("comando") or ""
    if not objetivo:
        return ("ERROR: indica 'lenguajes' (ej: go,rust), 'comando' "
                "(ej: pip install requests) o 'paquete'.")
    comandos = []
    if p.get("comando"):
        comandos = [str(p["comando"])]
    elif p.get("paquete"):
        paquete = p["paquete"].strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", paquete):
            return "ERROR: indica el nombre del paquete de Python o usa 'comando' para un requisito específico."
        raiz, _ = resolver_seguro(p.get("proyecto") or ".")
        if not raiz or not os.path.isdir(raiz):
            return "ERROR: el proyecto debe existir dentro del workspace."
        python = _python_proyecto(raiz)
        if python == "python":
            comandos.append("python -m venv .venv")
            python = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
        comandos.append(f"./{python} -m pip install {paquete}")
    else:
        datos = detectar(p.get("proyecto") or "", detallado=True)
        if not datos.get("ok"):
            return f"ERROR: {datos.get('error')}"
        if isinstance(objetivo, (list, tuple, set)):
            pedidos = [str(x).strip().lower() for x in objetivo if str(x).strip()]
        else:
            pedidos = [x.strip().lower()
                       for x in re.split(r"[,; ]+", str(objetivo))
                       if x.strip()]
        for lang in pedidos:
            for cmd in _INSTALACION.get(lang, []):
                if cmd not in comandos:
                    comandos.append(cmd)
        if not comandos:
            for cmd in datos.get("instalacion") or []:
                if cmd not in comandos:
                    comandos.append(cmd)
    if not comandos:
        return ("ERROR: no tengo un comando de instalación para "
                f"'{objetivo}'. Prueba con 'comando' explícito.")
    resultados = []
    for cmd in comandos:
        res = ejecutar_sync(cmd, cwd=p.get("proyecto") or ".",
                            timeout=900)
        resultados.append(f"{cmd}\n{_formatear_resultado(res, limite=2000)}")
        if not res.get("ok"):
            estado = "CANCELADO" if res.get("cancelled") else "TIMEOUT" if res.get("timed_out") else "ERROR"
            return f"{estado}: instalación incompleta.\n\n" + "\n\n".join(resultados)
    refrescar_path()
    return ("Instalación terminada:\n\n" + "\n\n".join(resultados)
            + "\n\nEjecuta [TOOL: entorno] para confirmar que el runtime ya "
              "aparece (el PATH se refresca solo).")
