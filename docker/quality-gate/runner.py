"""Quality gate para proyectos generados por ZeraiME."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MARCA = "__ZERAI_QUALITY__"
FIN = "__ZERAI_END__"
MAX_FILES = 250
EXT_IGNORADAS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".bmp",
    ".wav",
    ".mp3",
    ".mp4",
    ".zip",
    ".7z",
    ".pdf",
    ".ttf",
    ".woff",
    ".woff2",
}


def _leer_texto(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _ejecutar(cmd, cwd=None, timeout=60, limit=4000):
    try:
        r = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        salida = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
        return r.returncode == 0, salida[:limit]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _archivos(root, elegidos):
    if elegidos:
        return [p for p in elegidos if p.is_relative_to(root) and p.is_file()]
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [
            d
            for d in dirs
            if d
            not in {
                ".git",
                ".venv",
                "node_modules",
                "cache",
                "__pycache__",
                "dist",
                "build",
                "target",
                ".idea",
            }
        ]
        for name in files:
            p = Path(base) / name
            if p.is_symlink() or p.suffix.lower() in EXT_IGNORADAS:
                continue
            out.append(p)
            if len(out) >= MAX_FILES:
                return out
    return out


def _json_subprocess(cmd, cwd, timeout=90):
    ok, salida = _ejecutar(cmd, cwd=cwd, timeout=timeout, limit=2_000_000)
    try:
        inicio = salida.find("{")
        if inicio >= 0:
            return json.JSONDecoder().raw_decode(salida[inicio:])[0]
    except Exception:
        pass
    return {
        "ok": False,
        "problemas": [f"{Path(cmd[1]).name}: informe inválido. {salida[:400]}"],
    }


def _revisar_archivo(path, root, mode, problemas, pasos, capturas):
    ext = path.suffix.lower()
    rel = str(path.relative_to(root)).replace("\\", "/")
    checks = {
        ".rs": [
            "rustc",
            "--edition=2021",
            "--crate-type=lib",
            "--emit=metadata",
            "--crate-name=revision",
            "--out-dir=/tmp",
            str(path),
        ],
        ".go": ["gofmt", "-e", "-l", str(path)],
        ".c": ["gcc", "-fsyntax-only", str(path)],
        ".cpp": ["g++", "-std=c++20", "-fsyntax-only", str(path)],
        ".java": ["javac", "-proc:none", "-d", "/tmp", str(path)],
        ".php": ["php", "-l", str(path)],
        ".rb": ["ruby", "-c", str(path)],
        ".lua": ["luac5.4", "-p", str(path)],
    }
    if ext in checks:
        if ext == ".rs" and (root / "Cargo.toml").is_file():
            return
        ok, detalle = _ejecutar(checks[ext], cwd=root)
        pasos.append(
            {"nombre": f"{checks[ext][0]} {rel}", "ok": ok, "detalle": detalle[:600]}
        )
        if not ok:
            problemas.append(f"{rel}: {detalle[:400]}")
    elif ext == ".py":
        ok, detalle = _ejecutar(
            [sys.executable, "-m", "py_compile", str(path)], cwd=root
        )
        pasos.append({"nombre": f"Python {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: error de sintaxis Python: {detalle[:300]}")
        ok2, detalle2 = _ejecutar(
            [
                "ruff",
                "check",
                "--select",
                "E9,F63,F7,F82",
                "--output-format",
                "concise",
                str(path),
            ],
            cwd=root,
        )
        pasos.append({"nombre": f"Ruff {rel}", "ok": ok2, "detalle": detalle2[:600]})
        if not ok2:
            problemas.append(f"{rel}: Ruff: {detalle2[:300]}")
    elif ext in (".js", ".mjs", ".cjs"):
        ok, detalle = _ejecutar(["node", "--check", str(path)], cwd=root)
        pasos.append({"nombre": f"JS {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: error de sintaxis JS: {detalle[:300]}")
        ok2, detalle2 = _ejecutar(["biome", "lint", str(path)], cwd=root, timeout=45)
        pasos.append({"nombre": f"Biome {rel}", "ok": ok2, "detalle": detalle2[:600]})
    elif ext == ".ts":
        ok, detalle = _ejecutar(["biome", "lint", str(path)], cwd=root, timeout=45)
        pasos.append({"nombre": f"Biome {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: Biome: {detalle[:300]}")
    elif ext in (".html", ".htm"):
        ok, detalle = _ejecutar(
            [
                "html-validate",
                "--formatter",
                "json",
                "--config",
                "/opt/quality/htmlvalidate.json",
                str(path),
            ],
            cwd=root,
            timeout=45,
            limit=2_000_000,
        )
        try:
            hallazgos = [
                f"{rel}:{m['line']}:{m['column']} [{m['ruleId']}] {m['message']}"
                for fichero in json.loads(detalle)
                for m in fichero["messages"]
            ]
            detalle = "\n".join(hallazgos[:10])
        except (ValueError, KeyError, TypeError):
            ok = False
        pasos.append({"nombre": f"HTML {rel}", "ok": ok, "detalle": detalle[:800]})
        if not ok:
            problemas.append(f"{rel}: HTML: {detalle[:1600]}")
        smoke = _json_subprocess(
            ["node", "/opt/quality/web_smoke.js", str(path)], cwd=root, timeout=45
        )
        pasos.append(
            {
                "nombre": f"Interacción DOM {rel}",
                "ok": bool(smoke.get("ok", False)),
                "detalle": json.dumps(smoke, ensure_ascii=False)[:1000],
            }
        )
        for p in smoke.get("problemas") or []:
            problemas.append(f"{rel}: {p}")
        if mode == "complete":
            navegador = _json_subprocess(
                ["node", "/opt/quality/browser_smoke.js", str(path)],
                cwd=root,
                timeout=120,
            )
            pasos.append(
                {
                    "nombre": f"Navegador real {rel}",
                    "ok": bool(navegador.get("ok", False)),
                    "detalle": json.dumps(navegador, ensure_ascii=False)[:1200],
                }
            )
            for p in navegador.get("problemas") or []:
                problemas.append(f"{rel}: {p}")
            capturas.extend(navegador.get("capturas") or [])
    elif ext == ".css":
        ok, detalle = _ejecutar(
            ["stylelint", "--config", "/opt/quality/stylelint.config.js", str(path)],
            cwd=root,
            timeout=45,
        )
        pasos.append({"nombre": f"CSS {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: CSS: {detalle[:300]}")
    elif ext == ".java":
        with tempfile.TemporaryDirectory() as td:
            ok, detalle = _ejecutar(
                ["javac", "-d", td, str(path)], cwd=root, timeout=90
            )
        pasos.append({"nombre": f"Java {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: Java: {detalle[:400]}")
        elif not re.search(r"static\s+void\s+main\s*\(", _leer_texto(path)):
            problemas.append(
                f"{rel}: Java compila pero no tiene punto de entrada "
                f"public static void main; no es un programa ejecutable."
            )
    if ext in (".html", ".htm") or (ext in (".js", ".mjs", ".cjs") and ok):
        ast = _json_subprocess(
            ["node", "/opt/quality/web_ast.js", str(path)], cwd=root, timeout=45
        )
        if not ast.get("skip"):
            pasos.append(
                {
                    "nombre": f"AST {rel}",
                    "ok": bool(ast.get("ok", False)),
                    "detalle": json.dumps(ast, ensure_ascii=False)[:800],
                }
            )
            for p in ast.get("problemas") or []:
                problemas.append(f"{rel}: {p}")
    elif ext in (".cc", ".cxx"):
        ok, detalle = _ejecutar(["g++", "-fsyntax-only", str(path)], cwd=root)
        pasos.append({"nombre": f"C++ {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: C++: {detalle[:300]}")
    elif ext == ".json":
        try:
            json.loads(path.read_text(encoding="utf-8", errors="replace"))
            pasos.append({"nombre": f"JSON {rel}", "ok": True, "detalle": ""})
        except Exception as e:
            pasos.append({"nombre": f"JSON {rel}", "ok": False, "detalle": str(e)})
            problemas.append(f"{rel}: JSON inválido: {e}")
    elif ext in (".sh", ".bash"):
        ok, detalle = _ejecutar(["bash", "-n", str(path)], cwd=root)
        pasos.append({"nombre": f"Shell {rel}", "ok": ok, "detalle": detalle[:400]})
        if not ok:
            problemas.append(f"{rel}: Shell: {detalle[:250]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/workspace")
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--mode", choices=["fast", "complete"], default="fast")
    ap.add_argument("--fase", default="")
    ns = ap.parse_args()

    root = Path(ns.root).resolve()
    if not root.is_dir():
        print(MARCA)
        print(
            json.dumps(
                {"ok": False, "problemas": [f"No existe {root}"]}, ensure_ascii=False
            )
        )
        print(FIN)
        return 1

    archivos = _archivos(root, [Path(p).resolve() for p in ns.files])
    problemas, pasos, capturas = [], [], []

    def registrar(nombre, ok, detalle):
        pasos.append({"nombre": nombre, "ok": ok, "detalle": detalle[:1600]})
        if not ok:
            problemas.append(f"{nombre}: {detalle[:1600]}")

    for manifest, cmd in [
        ("Cargo.toml", ["cargo", "test"]),
        ("go.mod", ["go", "test", "./..."]),
    ]:
        if (root / manifest).is_file() and ns.mode == "complete":
            if manifest == "Cargo.toml":
                cmd.extend(["--offline", "--target-dir", "/tmp/target"])
                if not (root / "Cargo.lock").is_file() or (root / ".cargo").is_dir():
                    import shutil

                    copy = Path("/tmp/rust-project")
                    shutil.copytree(
                        root,
                        copy,
                        symlinks=True,
                        ignore=shutil.ignore_patterns(
                            ".git", "target", "node_modules", "cache"
                        ),
                    )
                else:
                    copy = root
            else:
                copy = root
            ok, detalle = _ejecutar(cmd, cwd=copy, timeout=90)
            registrar(" ".join(cmd[:2]), ok, detalle)
    for path in archivos:
        try:
            _revisar_archivo(path, root, ns.mode, problemas, pasos, capturas)
        except Exception as e:
            problemas.append(f"{path.name}: {type(e).__name__}: {e}")

    if archivos:
        relativos = [str(p.relative_to(root)).replace("\\", "/") for p in archivos]
        chequeo = _json_subprocess(
            [
                sys.executable,
                "/opt/quality/static_checks.py",
                "--root",
                str(root),
                "--files",
                *relativos,
            ],
            cwd=root,
            timeout=60,
        )
        pasos.append(
            {
                "nombre": "Consistencia HTML/JS",
                "ok": bool(chequeo.get("ok", False)),
                "detalle": json.dumps(chequeo, ensure_ascii=False)[:1200],
            }
        )
        for p in chequeo.get("problemas") or []:
            problemas.append(p)

    if ns.mode == "complete":
        from program_checks import check_programs

        check_programs(root, archivos, registrar)
        checks = []
        for path in archivos:
            rel = path.relative_to(root).as_posix()
            ext = path.suffix.lower()
            if ext == ".py" and not (
                rel.startswith("tests/") or path.name.startswith("test_")
            ):
                fuente = _leer_texto(path)
                if ">>>" in fuente:
                    checks.append(
                        (f"doctest {rel}", [sys.executable, "-m", "doctest", str(path)])
                    )
                if "def " in fuente and "->" in fuente:
                    datos = _json_subprocess(
                        [sys.executable, "/opt/quality/method_checks.py", str(path)],
                        root,
                        15,
                    )
                    if datos.get("funciones"):
                        fallos = datos.get("incidencias", [])
                        registrar(
                            f"Hypothesis {rel}",
                            not fallos,
                            "\n".join(fallos) or json.dumps(datos, ensure_ascii=False),
                        )
                    else:
                        pasos.append(
                            {
                                "nombre": f"Hypothesis {rel}",
                                "omitido": True,
                                "detalle": str(
                                    datos.get("problemas") or "Sin firmas compatibles"
                                )[:400],
                            }
                        )
            elif (
                ext == ".rs"
                and not (root / "Cargo.toml").exists()
                and "#[test]" in _leer_texto(path)
            ):
                ok, detail = _ejecutar(
                    [
                        "rustc",
                        "--edition=2021",
                        "--test",
                        str(path),
                        "-o",
                        "/tmp/unit-rs",
                    ],
                    root,
                )
                if ok:
                    ok, detail = _ejecutar(
                        ["/tmp/unit-rs", "--test-threads=1"], root, 20
                    )
                registrar(f"Rust tests {rel}", ok, detail)
            elif ext in (".c", ".cc", ".cpp", ".cxx"):
                checks.append(
                    (
                        f"Cppcheck {rel}",
                        ["cppcheck", "--error-exitcode=1", "--template=gcc", str(path)],
                    )
                )
            elif ext in (".sh", ".bash"):
                checks.append(
                    (
                        f"ShellCheck {rel}",
                        ["shellcheck", "-S", "error", "-f", "gcc", str(path)],
                    )
                )
        if (root / "go.mod").exists():
            checks.append(("go vet", ["go", "vet", "./..."]))
        if (root / "tsconfig.json").is_file():
            checks.append(("TypeScript", ["tsc", "--noEmit", "--pretty", "false"]))
        else:
            ts = [str(p) for p in archivos if p.suffix == ".ts"]
            if ts:
                checks.append(
                    (
                        "TypeScript",
                        [
                            "tsc",
                            "--noEmit",
                            "--pretty",
                            "false",
                            "--target",
                            "ES2022",
                            *ts,
                        ],
                    )
                )
        if any(root.glob("test_*.py")) or any((root / "tests").glob("test_*.py")):
            checks.append(
                (
                    "pytest",
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        "--timeout=10",
                        "--tb=short",
                        "-p",
                        "no:cacheprovider",
                    ],
                )
            )
        if any(root.glob("*.test.js")) or any((root / "tests").glob("*.test.js")):
            checks.append(("Node tests", ["node", "--test"]))
        for nombre, cmd in checks:
            ok, detalle = _ejecutar(cmd, cwd=root, timeout=45)
            pasos.append({"nombre": nombre, "ok": ok, "detalle": detalle[-1400:]})
            if not ok:
                problemas.append(f"{nombre}: {detalle[-600:]}")
    vistos, unicos = set(), []
    for paso in pasos:
        if not paso.get("ok") and not paso.get("omitido") and not problemas:
            problemas.append(
                f"{paso['nombre']}: {paso.get('detalle') or 'comprobación fallida'}"
            )
    for p in problemas:
        clave = str(p)[:140]
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(str(p))
    resultado = {
        "ok": not unicos,
        "modo": ns.mode,
        "ejecucion_docker": any(
            p.get("ok")
            and p["nombre"].startswith(
                (
                    "pytest",
                    "Node tests",
                    "cargo test",
                    "go test",
                    "Rust tests ",
                    "Entrada/salida ",
                    "doctest ",
                    "Hypothesis ",
                    "Navegador real ",
                )
            )
            for p in pasos
        ),
        "fase": ns.fase,
        "archivos": [str(p.relative_to(root)).replace("\\", "/") for p in archivos],
        "problemas": unicos[:40],
        "pasos": pasos,
        "capturas": capturas,
    }
    print(MARCA)
    print(json.dumps(resultado, ensure_ascii=False))
    print(FIN)
    return 0 if resultado["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
