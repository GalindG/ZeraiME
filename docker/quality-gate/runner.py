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
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".wav",
    ".mp3", ".mp4", ".zip", ".7z", ".pdf", ".ttf", ".woff", ".woff2",
}


def _leer_texto(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _ejecutar(cmd, cwd=None, timeout=60):
    try:
        r = subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        salida = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
        return r.returncode == 0, salida[:4000]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _archivos(root, elegidos):
    if elegidos:
        return [p for p in elegidos if Path(p).is_file()]
    out = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {
            ".git", ".venv", "node_modules", "cache", "__pycache__",
            "dist", "build", ".idea",
        }]
        for name in files:
            p = Path(base) / name
            if p.suffix.lower() in EXT_IGNORADAS:
                continue
            out.append(p)
            if len(out) >= MAX_FILES:
                return out
    return out


def _json_subprocess(cmd, cwd, timeout=90):
    ok, salida = _ejecutar(cmd, cwd=cwd, timeout=timeout)
    try:
        inicio = salida.find("{")
        return json.loads(salida[inicio:]) if inicio >= 0 else {}
    except Exception:
        return {"ok": ok, "salida": salida}


def _revisar_archivo(path, root, mode, problemas, pasos, capturas):
    ext = path.suffix.lower()
    rel = str(path.relative_to(root)).replace("\\", "/")
    checks = {
        ".rs": ["rustc", "--edition=2021", "--crate-type=lib", "--emit=metadata",
                "--crate-name=revision", "--out-dir=/tmp", str(path)],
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
        pasos.append({"nombre": f"{checks[ext][0]} {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: {detalle[:400]}")
    elif ext == ".py":
        ok, detalle = _ejecutar([sys.executable, "-m", "py_compile", str(path)], cwd=root)
        pasos.append({"nombre": f"Python {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: error de sintaxis Python: {detalle[:300]}")
        ok2, detalle2 = _ejecutar(
            ["ruff", "check", "--select", "E4,E7,E9,F", "--ignore", "E701,E702",
             "--output-format", "concise", str(path)],
            cwd=root)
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
        ok, detalle = _ejecutar(["biome", "check", str(path)], cwd=root, timeout=45)
        pasos.append({"nombre": f"Biome {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: Biome: {detalle[:300]}")
    elif ext in (".html", ".htm"):
        ok, detalle = _ejecutar(
            ["html-validate", "--config", "/opt/quality/htmlvalidate.json", str(path)],
            cwd=root, timeout=45)
        pasos.append({"nombre": f"HTML {rel}", "ok": ok, "detalle": detalle[:800]})
        if not ok:
            problemas.append(f"{rel}: HTML: {detalle[:500]}")
        smoke = _json_subprocess(
            ["node", "/opt/quality/web_smoke.js", str(path)], cwd=root, timeout=45)
        pasos.append({
            "nombre": f"Interacción DOM {rel}",
            "ok": bool(smoke.get("ok", False)),
            "detalle": json.dumps(smoke, ensure_ascii=False)[:1000],
        })
        for p in smoke.get("problemas") or []:
            problemas.append(f"{rel}: {p}")
        if mode == "complete":
            navegador = _json_subprocess(
                ["node", "/opt/quality/browser_smoke.js", str(path)], cwd=root, timeout=120)
            pasos.append({
                "nombre": f"Navegador real {rel}",
                "ok": bool(navegador.get("ok", False)),
                "detalle": json.dumps(navegador, ensure_ascii=False)[:1200],
            })
            for p in navegador.get("problemas") or []:
                problemas.append(f"{rel}: {p}")
            capturas.extend(navegador.get("capturas") or [])
    elif ext == ".css":
        ok, detalle = _ejecutar(
            ["stylelint", "--config", "/opt/quality/stylelint.config.js", str(path)],
            cwd=root, timeout=45)
        pasos.append({"nombre": f"CSS {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: CSS: {detalle[:300]}")
    elif ext == ".java":
        with tempfile.TemporaryDirectory() as td:
            ok, detalle = _ejecutar(["javac", "-d", td, str(path)], cwd=root, timeout=90)
        pasos.append({"nombre": f"Java {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: Java: {detalle[:400]}")
        elif not re.search(r"static\s+void\s+main\s*\(", _leer_texto(path)):
            problemas.append(f"{rel}: Java compila pero no tiene punto de entrada "
                             f"public static void main; no es un programa ejecutable.")
    if (ext in (".html", ".htm")
            or (ext in (".js", ".mjs", ".cjs") and ok)):
        ast = _json_subprocess(["node", "/opt/quality/web_ast.js", str(path)],
                               cwd=root, timeout=45)
        if not ast.get("skip"):
            pasos.append({"nombre": f"AST {rel}", "ok": bool(ast.get("ok", False)),
                          "detalle": json.dumps(ast, ensure_ascii=False)[:800]})
            for p in ast.get("problemas") or []:
                problemas.append(f"{rel}: {p}")
    elif ext == ".c":
        ok, detalle = _ejecutar(["gcc", "-fsyntax-only", str(path)], cwd=root)
        pasos.append({"nombre": f"C {rel}", "ok": ok, "detalle": detalle[:600]})
        if not ok:
            problemas.append(f"{rel}: C: {detalle[:300]}")
    elif ext in (".cpp", ".cc", ".cxx"):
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
        print(json.dumps({"ok": False, "problemas": [f"No existe {root}"]}, ensure_ascii=False))
        print(FIN)
        return 1

    archivos = _archivos(root, [Path(p).resolve() for p in ns.files])
    problemas, pasos, capturas = [], [], []
    for manifest, check, test in [
        ("Cargo.toml", ["cargo", "check"], ["cargo", "test"]),
        ("go.mod", ["go", "vet", "./..."], ["go", "test", "./..."]),
    ]:
        if (root / manifest).is_file():
            cmd = test if ns.mode == "complete" else check
            if manifest == "Cargo.toml":
                cmd.extend(["--offline", "--target-dir", "/tmp/target"])
                if not (root / "Cargo.lock").is_file():
                    import shutil
                    copy = Path("/tmp/rust-project")
                    shutil.copytree(root, copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "target", "node_modules", "cache"))
                else:
                    copy = root
            else:
                copy = root
            ok, detalle = _ejecutar(cmd, cwd=copy, timeout=90)
            pasos.append({"nombre": " ".join(cmd[:2]), "ok": ok, "detalle": detalle[:1000]})
            if not ok:
                problemas.append(f"{manifest}: {detalle[:500]}")
    for path in archivos:
        try:
            _revisar_archivo(path, root, ns.mode, problemas, pasos, capturas)
        except Exception as e:
            problemas.append(f"{path.name}: {type(e).__name__}: {e}")

    if archivos:
        relativos = [str(p.relative_to(root)).replace("\\", "/") for p in archivos]
        chequeo = _json_subprocess(
            [sys.executable, "/opt/quality/static_checks.py", "--root", str(root),
             "--files", *relativos],
            cwd=root, timeout=60)
        pasos.append({
            "nombre": "Consistencia HTML/JS",
            "ok": bool(chequeo.get("ok", False)),
            "detalle": json.dumps(chequeo, ensure_ascii=False)[:1200],
        })
        for p in chequeo.get("problemas") or []:
            problemas.append(p)

    if ns.mode == "complete":
        checks = []
        if (root / "tsconfig.json").is_file():
            checks.append(("TypeScript", ["tsc", "--noEmit", "--pretty", "false"]))
        if any(root.glob("test_*.py")) or any((root / "tests").glob("test_*.py")):
            checks.append(("pytest", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]))
        if any(root.glob("*.test.js")) or any((root / "tests").glob("*.test.js")):
            checks.append(("Node tests", ["node", "--test"]))
        for nombre, cmd in checks:
            ok, detalle = _ejecutar(cmd, cwd=root, timeout=45)
            pasos.append({"nombre": nombre, "ok": ok, "detalle": detalle[-1400:]})
            if not ok:
                problemas.append(f"{nombre}: {detalle[-600:]}")
    vistos, unicos = set(), []
    for paso in pasos:
        if not paso.get("ok") and not problemas:
            problemas.append(f"{paso['nombre']}: comprobación fallida")
    for p in problemas:
        clave = str(p)[:140]
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(str(p))
    resultado = {
        "ok": not unicos,
        "modo": ns.mode,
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
