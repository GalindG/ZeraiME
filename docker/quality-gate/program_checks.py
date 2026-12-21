"""Ejecución de programas en la imagen aislada. Nunca interpreta comandos de las pruebas."""

import json
import subprocess
import sys
import tempfile
from itertools import zip_longest
from pathlib import Path

EXTENSIONS = {
    ".py",
    ".rs",
    ".go",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".java",
    ".php",
    ".rb",
    ".lua",
    ".sh",
}


def commands(path, temp):
    exe = str(temp / "program")
    src = str(path)
    ext = path.suffix.lower()
    if ext in (".c", ".cpp", ".cc", ".cxx"):
        compiler = ["gcc"] if ext == ".c" else ["g++", "-std=c++20"]
        return compiler + [
            "-g",
            "-O1",
            "-fsanitize=address,undefined",
            "-fno-sanitize-recover=all",
            "-fno-omit-frame-pointer",
            "-no-pie",
            src,
            "-o",
            exe,
        ], [exe]
    if ext == ".rs":
        return [
            "rustc",
            "--edition=2021",
            "-C",
            "overflow-checks=yes",
            src,
            "-o",
            exe,
        ], [exe]
    if ext == ".go":
        return ["go", "build", "-o", exe, src], [exe]
    if ext == ".java":
        return ["javac", "-proc:none", "-d", str(temp), src], [
            "java",
            "-cp",
            str(temp),
            path.stem,
        ]
    runner = {
        ".py": sys.executable,
        ".php": "php",
        ".rb": "ruby",
        ".lua": "lua5.4",
        ".sh": "bash",
    }.get(ext, "node")
    return [], [runner, src]


def cases(path):
    if path.stat().st_size > 65536:
        raise ValueError("máximo 64 KiB por contrato")
    data = json.loads(path.read_text(encoding="utf8"))
    rows = data if isinstance(data, list) else [data]
    if not 1 <= len(rows) <= 16:
        raise ValueError("se esperan de 1 a 16 casos")
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"entrada", "salida"}
            or not all(isinstance(v, str) for v in row.values())
        ):
            raise ValueError("cada caso necesita entrada y salida de texto")
    return rows


def run_program(root, path, contract):
    rows = cases(contract)
    with tempfile.TemporaryDirectory() as td:
        compile_cmd, command = commands(path, Path(td))
        if compile_cmd:
            proc = subprocess.run(
                compile_cmd, cwd=root, capture_output=True, timeout=45, check=False
            )
            if proc.returncode:
                return False, proc.stderr.decode("utf8", "replace")[:1600]
        for number, row in enumerate(rows, 1):
            prefix = f"{contract.name}, caso {number}"
            try:
                proc = subprocess.run(
                    command,
                    input=row["entrada"].encode(),
                    cwd=root,
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return False, f"{prefix}: no terminó en 5 segundos"
            if proc.returncode:
                return (
                    False,
                    f"{prefix}: exit {proc.returncode}\n"
                    + proc.stderr.decode("utf8", "replace")[:1600],
                )
            actual = (
                proc.stdout.decode("utf8", "replace").replace("\r\n", "\n").splitlines()
            )
            expected = row["salida"].splitlines()
            for n, (want, got) in enumerate(zip_longest(expected, actual), 1):
                if want != got:
                    inputs = row["entrada"].splitlines()
                    sample = inputs[n - 1][:160] if n <= len(inputs) else ""
                    return (
                        False,
                        f"{prefix}, línea {n}: esperado {str(want)[:160]!r}, observado {str(got)[:160]!r}. Entrada en esa línea: {sample!r}",
                    )
    return True, f"{len(rows)} casos correctos"


def check_programs(root, files, record):
    candidates = [
        p for p in files if p.suffix.lower() in EXTENSIONS and p.parent == root
    ]
    for path in candidates:
        contract = root / "tests" / (path.stem + ".io.json")
        if not contract.is_file() and len(candidates) == 1:
            contract = root / "tests" / "entrada_salida.json"
        if not contract.is_file():
            continue
        try:
            ok, detail = run_program(root, path, contract)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            ok, detail = False, str(exc)
        record(f"Entrada/salida {path.name}", ok, detail)
