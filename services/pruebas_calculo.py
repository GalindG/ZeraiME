"""Pruebas portátiles de calculadoras. Ejecutar con Python 3, Playwright y Wasmtime."""
import json
import math
import operator
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "^": operator.pow}
NOMBRES = {"+": "add", "-": "subtract", "*": "multiply", "/": "divide", "^": "pow"}
BASE = ["4+7", "9-4", "6*7", "9/3", "2^8", "9/0", "5^0", "0.5+1", "sqrt(81)", "sin(0)"]


def caso(expr):
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{1,3})?)([+*/^-])(\d{1,3}(?:\.\d{1,3})?)", expr)
    if not m:
        u = re.fullmatch(r"(sqrt|sin)\((\d{1,3})\)", expr)
        if not u:
            raise ValueError(expr)
        x = int(u[2])
        return [u[1], str(x), "0"], getattr(math, u[1])(x)
    x, op, y = m.groups()
    if op == "^" and float(y) > 10:
        raise ValueError(expr)
    try:
        valor = OPS[op](float(x), float(y))
    except ZeroDivisionError:
        valor = "Error"
    return [NOMBRES[op], x, y], valor


def preparar(propuesta):
    pruebas = {expr: {"origen": "contrato", "esperado": caso(expr)[1]} for expr in BASE}
    for linea in propuesta.splitlines():
        m = re.fullmatch(r"\s*(\d[\d.]*\s*[+*/^-]\s*\d[\d.]*)\s*=\s*([-\d.]+|error)\s*", linea, re.I)
        if not m:
            continue
        expr = m[1].replace(" ", "")
        try:
            esperado = caso(expr)[1]
        except ValueError:
            continue
        if expr not in pruebas:
            pruebas[expr] = {"origen": "modelo", "propuesto": m[2], "esperado": esperado,
                             "corregido": not coincide(m[2], esperado)}
        if len(pruebas) >= len(BASE)+8:
            break
    return pruebas


def coincide(texto, esperado):
    if esperado == "Error":
        return bool(re.search(r"error|inválid|no válida|cero|indefinid", texto, re.I))
    numeros = re.findall(r"-?\d+(?:\.\d+)?(?:e[+-]?\d+)?", texto, re.I)
    return bool(numeros and math.isclose(float(numeros[-1]), esperado, rel_tol=1e-8, abs_tol=1e-9))


def rust(fuente, casos, compilador):
    import wasmtime as w
    cfg = w.Config()
    cfg.consume_fuel = True
    engine = w.Engine(cfg)
    linker = w.Linker(engine)
    linker.define_wasi()
    with tempfile.TemporaryDirectory() as td:
        Path(td, "main.rs").write_text(fuente, encoding="utf8")
        res = subprocess.run([compilador, "--target=wasm32-wasip1", "--edition=2021", "main.rs"],
                             cwd=td, capture_output=True, timeout=60,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode:
            raise RuntimeError("Se necesita Rust con destino wasm32-wasip1")
        programa = w.Module.from_file(engine, str(Path(td, "main.wasm")))
        resultados = {}
        for expr, datos in casos.items():
            store = w.Store(engine)
            store.set_limits(memory_size=32*1024*1024)
            store.set_fuel(2_000_000)
            wasi = w.WasiConfig()
            args, esperado = caso(expr)
            wasi.argv = ["calculadora", *args]
            salida = bytearray()
            def capturar(data):
                salida.extend(data[:max(0,4096-len(salida))])
                return len(data)
            wasi.stdout_custom = capturar
            wasi.stderr_custom = capturar
            store.set_wasi(wasi)
            try:
                instancia = linker.instantiate(store, programa)
                instancia.exports(store)["_start"](store)
                valor = salida.decode("utf8", "replace").strip()
            except w.ExitTrap as salida_programa:
                valor = salida.decode("utf8", "replace").strip()
                if salida_programa.code and esperado != "Error":
                    valor = "terminación inesperada"
            except (w.Trap, w.WasmtimeError):
                valor = "ejecución interrumpida"
            resultados[expr] = {"ok": coincide(valor, esperado), "salida": valor[:140]}
            store.close()
        return resultados


def web(fuente, casos):
    from playwright.sync_api import sync_playwright
    resultados = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else None, chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True, accept_downloads=False, service_workers="block",
                                    viewport={"width":360,"height":740})
            page.route("**/*",lambda r:r.abort())
            page.set_default_timeout(2500)
            page.set_content(fuente)
            if not page.locator("#z-out,#out,#display,output,.display,#result").count():
                return {"visor": {"ok": False, "salida": "No se encontró un visor de resultados"}}
            for expr in casos:
                _, esperado = caso(expr)
                for metodo in ("teclado", "botones"):
                    unaria = "(" in expr
                    if unaria and metodo == "teclado":
                        continue
                    if metodo == "teclado":
                        for key in ["Escape",*expr,"Enter"]:
                            page.keyboard.press(key)
                    else:
                        operaciones = [*expr,"="]
                        if unaria:
                            op, x = expr[:-1].split("(")
                            operaciones = [*x, "√" if op == "sqrt" else op]
                        for key in ["C", *operaciones]:
                            boton = {"*":"×", "/":"÷", "-":"−"}.get(key,key)
                            control = page.locator("button").filter(has_text=re.compile("^"+re.escape(boton)+"$")).first
                            if not control.count():
                                return {"control "+boton: {"ok": False, "salida":"Control ausente"}}
                            control.click()
                    visor = page.locator("#z-out,#out,#display,output,.display,#result").first
                    salida = visor.evaluate("e => e.value || e.innerText")
                    resultados[metodo+" "+expr] = {"ok": coincide(salida,esperado), "salida":salida}
        finally:
            browser.close()
    return resultados


if __name__ == "__main__":
    carpeta = Path(__file__).resolve().parent
    casos = json.loads((carpeta/"casos.json").read_text(encoding="utf8"))
    compilador = shutil.which("rustc") or str(Path(os.environ.get("LOCALAPPDATA",""),"ZeraiME/rust-portable/bin/rustc.exe"))
    resultados = {}
    for nombre, funcion in (("main.rs",rust),("index.html",web)):
        ruta = carpeta.parent/nombre
        if ruta.exists():
            args = [compilador] if funcion == rust else []
            resultados[nombre] = funcion(ruta.read_text(encoding="utf8"), casos,*args)
    print(json.dumps(resultados, indent=2, ensure_ascii=False))
    raise SystemExit(0 if resultados and all(d["ok"] for r in resultados.values() for d in r.values()) else 1)
