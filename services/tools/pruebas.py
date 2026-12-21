"""Runner de tests del proyecto y resumen de resultados.

El agente no debe decir "listo" sin pruebas. Esta tool detecta la suite
(``entorno``), la ejecuta con ``ejecutar`` y devuelve un resumen legible con
los fallos para que el modelo los corrija.
"""

from __future__ import annotations

import os
import re
import subprocess

from services.tools import entorno
from services.tools.ejecutar import (comando_denegado, ejecutar_sync,
                                     _recortar, _redactar)

TIMEOUT_DEFAULT = 300
TIMEOUT_MAX = 900


def _entero(valor, defecto: int, minimo: int, maximo: int) -> int:
    try:
        return max(minimo, min(int(valor), maximo))
    except (TypeError, ValueError):
        return defecto


def _lineas_fallo(texto: str, maximo: int = 12) -> list[str]:
    patrones = (
        r"^\s*FAILED\s+.+$",
        r"^\s*FAIL\s+.+$",
        r"^\s*--- FAIL:\s+.+$",
        r"^\s*Failed\s+.+$",
        r"^\s*ERROR\s+.+$",
        r"^\s*E\s{2,}.+$",
        r"^\s*AssertionError.*$",
    )
    vistos, salida = set(), []
    for linea in (texto or "").splitlines():
        limpia = linea.strip()
        if not limpia or len(limpia) > 240:
            continue
        for p in patrones:
            if re.search(p, linea):
                clave = limpia[:160]
                if clave not in vistos:
                    vistos.add(clave)
                    salida.append(limpia)
                break
        if len(salida) >= maximo:
            break
    return salida


def resumir_salida(salida: str, exit_code: int | None,
                   timed_out: bool = False) -> dict:
    texto = salida or ""
    bajo = texto.lower()
    datos = {
        "ok": (exit_code == 0 and not timed_out),
        "exit": exit_code,
        "timed_out": bool(timed_out),
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "total": 0,
        "skipped": 0,
        "fallos": _lineas_fallo(texto),
        "marco": "",
    }

    def _num(patron, defecto=0):
        m = re.search(patron, texto, re.IGNORECASE | re.MULTILINE)
        try:
            return int(m.group(1)) if m else defecto
        except (TypeError, ValueError):
            return defecto

    # El orden importa: cargo/jest/dotnet también dicen "N passed".
    if re.search(r"test result:\s*(ok|FAILED)", texto, re.IGNORECASE):
        datos["marco"] = "cargo"
        suites = re.findall(r"(?im)^\s*test result:\s*(?:ok|FAILED)\.\s*(\d+) passed; (\d+) failed", texto)
        datos["passed"] = sum(int(p) for p, _ in suites) if suites else _num(r"(\d+)\s+passed")
        datos["failed"] = sum(int(f) for _, f in suites) if suites else _num(r"(\d+)\s+failed")
        datos["ok"] = datos["ok"] and not datos["failed"]
        datos["total"] = datos["passed"] + datos["failed"]
    elif re.search(r"^(Passed!|Failed!)", texto,
                   re.IGNORECASE | re.MULTILINE):
        datos["marco"] = "dotnet"
        datos["total"] = _num(r"Total tests:\s*(\d+)")
        datos["failed"] = _num(r"Failed:\s*(\d+)")
        datos["passed"] = _num(r"Passed:\s*(\d+)")
        datos["ok"] = datos["failed"] == 0 and datos["exit"] == 0
    elif re.search(r"^(ok|FAIL)\s+[\w./-]+\s+(?:\d|\[|\(cached\))|^--- FAIL:", texto,
                   re.IGNORECASE | re.MULTILINE):
        datos["marco"] = "go"
        datos["fallos"] = _lineas_fallo(texto)
        datos["ok"] = datos["exit"] == 0 and not datos["fallos"]
    elif re.search(r"\bTests?:\s+.*\b(passed|failed)", texto, re.IGNORECASE):
        datos["marco"] = "jest/vitest"
        datos["failed"] = _num(r"Tests?:\s+(\d+)\s+failed")
        datos["passed"] = _num(r"Tests?:\s+.*?(\d+)\s+passed")
        datos["total"] = datos["passed"] + datos["failed"]
    elif re.search(r"Ran\s+\d+\s+tests?", texto, re.IGNORECASE):
        datos["marco"] = "unittest"
        datos["total"] = _num(r"Ran\s+(\d+)\s+tests?")
        datos["failed"] = _num(r"failures=(\d+)")
        datos["errors"] = _num(r"errors=(\d+)")
        datos["skipped"] = _num(r"skipped=(\d+)")
        datos["passed"] = max(0, datos["total"] - datos["failed"]
                              - datos["errors"] - datos['skipped'])
        if datos['total'] == 0 or datos['passed'] == 0 and datos['skipped'] == datos['total']:
            datos['ok'] = False
            datos['fallos'].append('No se ejecutó ninguna prueba: descubrimiento vacío o todas omitidas.')
    elif re.search(r"\b(\d+)\s+passed\b", texto, re.IGNORECASE):
        datos["marco"] = "pytest"
        datos["passed"] = _num(r"(\d+)\s+passed")
        datos["failed"] = _num(r"(\d+)\s+failed")
        datos["errors"] = _num(r"(\d+)\s+error")
        datos['skipped'] = _num(r"(\d+)\s+skipped")
        datos["total"] = datos["passed"] + datos["failed"] + datos["errors"]
    if not datos["marco"]:
        datos["marco"] = "comando"
    if datos["timed_out"]:
        datos["ok"] = False
    if datos["exit"] not in (0, None) and datos["failed"] == 0:
        datos["failed"] = max(1, datos["failed"])
    return datos


def _formatear(datos: dict, res: dict) -> str:
    estado = "OK" if datos["ok"] else (
        "TIMEOUT" if datos.get("timed_out") else "FALLÓ")
    partes = [
        f"{estado} · {datos.get('marco')} · exit {datos.get('exit')} · "
        f"{res.get('duracion', 0):.2f}s",
        f"comando: {_redactar(res.get('comando', ''))}",
    ]
    if datos.get("total"):
        partes.append(
            f"Resumen: {datos.get('passed', 0)} passed, "
            f"{datos.get('failed', 0)} failed, "
            f"{datos.get('errors', 0)} errors, {datos.get('skipped', 0)} skipped (total {datos['total']})")
    if datos.get("fallos"):
        partes.append("Fallos:\n" + "\n".join(
            " - " + f for f in datos["fallos"][:12]))
    salida = _recortar(_redactar((res.get("stdout") or "")
                                 + (res.get("stderr") or "")), 8000)
    if salida.strip():
        partes.append("Salida:\n" + salida.rstrip())
    if datos.get("timed_out"):
        partes.append("Los tests excedieron el tiempo y fueron detenidos.")
    return "\n".join(partes)


def _fallo_por_falta_de_runner(salida: str) -> bool:
    bajo = (salida or "").lower()
    return any(t in bajo for t in (
        "no module named pytest", "pytest: not found", "no module named unittest",
        "jest: not found", "vitest: not found", "command not found",
        "no se reconoce como un comando",
    ))


def probar_rust_independiente(datos):
    """Prueba un binario Rust de un solo archivo sin inventar un proyecto Cargo."""
    from pathlib import Path

    from services.confirmaciones import autorizar
    from services.entrega_directa import buscar_rustc
    from services.pruebas_rust import contrato, ejecutar

    raiz = Path(datos["raiz"])
    fuentes = [raiz / n for n in datos["archivos"] if n.endswith(".rs")]
    if len(fuentes) != 1 or fuentes[0].parent != raiz:
        return "Falta identificar el archivo de entrada de Rust."
    ruta = fuentes[0]
    compilador = buscar_rustc()
    if not compilador:
        return "No encontré rustc para probar el archivo independiente."
    if not autorizar("probar Rust en WASI", {"ruta":str(ruta), "compilador":compilador}):
        return "No se autorizó la verificación de Rust."
    try:
        if ruta.is_symlink() or not ruta.is_file() or ruta.stat().st_size > 300_000:
            return "No se pudo verificar la fuente Rust."
        codigo = ruta.read_text(encoding="utf8")
        caso = contrato(raiz)
        casos = [None] if "#[test]" in codigo else []
        if caso:
            casos.append(caso)
        if not casos:
            return "El archivo Rust no incluye pruebas ni hay un caso de entrada y salida."
        for prueba in casos:
            ok, detalle = ejecutar(codigo, compilador, prueba)
            if not ok:
                return "Falló la verificación de Rust en WASI. " + _redactar(detalle)[:1200]
        return "OK · Rust en WASI"
    except (OSError, ValueError, ImportError, subprocess.TimeoutExpired) as exc:
        return f"No se pudo probar Rust en WASI. {exc}"


def _h_probar(p: dict) -> str:
    comando = str(p.get("comando") or p.get("cmd") or "").strip()
    cwd = p.get("cwd") or p.get("proyecto") or "."
    timeout = _entero(p.get("timeout"), TIMEOUT_DEFAULT, 5, TIMEOUT_MAX)

    if comando and comando_denegado(comando, cwd):
        return "ERROR: comando de tests bloqueado por seguridad."

    receta = {}
    if not comando:
        datos = entorno.detectar(cwd, detallado=False)
        if not datos.get("ok"):
            return f"ERROR: {datos.get('error')}"
        receta = datos.get("receta") or {}
        if receta.get("runtime") == "rustc":
            return probar_rust_independiente(datos)
        candidatos = list(receta.get("probar") or [])
        if not candidatos:
            candidatos = list(receta.get("compilar") or [])
        if not candidatos:
            if datos.get("ui") == "web":
                return ("No detecté una suite de tests. Para una UI web usa "
                        "[TOOL: ui_web | archivo: "
                        f"{datos.get('entrada') or 'index.html'} | acciones: "
                        "[{\"click\": \"button\"}]] o indica 'comando'.")
            return ("No detecté tests ni comando de compilación. Indica "
                    "'comando' (ej: pytest -q, npm test, dotnet test).")
    else:
        candidatos = [comando]

    res = None
    usados = []
    for cmd in candidatos[:3]:
        usados.append(cmd)
        res = ejecutar_sync(cmd, cwd=cwd, timeout=timeout)
        salida = (res.get("stdout") or "") + (res.get("stderr") or "")
        if res.get("ok"):
            break
        if _fallo_por_falta_de_runner(salida):
            continue
        break
    if res is None:
        return "ERROR: no pude ejecutar ningún comando de tests."

    salida = (res.get("stdout") or "") + (res.get("stderr") or "")
    datos = resumir_salida(salida, res.get("exit"), res.get("timed_out"))
    datos["comando"] = res.get("comando")
    texto = _formatear(datos, res)
    if len(usados) > 1:
        texto += "\nProveedores probados: " + " ; ".join(usados)
    return texto


def _h_probar_handler(p: dict) -> str:
    return _h_probar(p)
