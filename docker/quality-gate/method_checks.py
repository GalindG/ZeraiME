"""Sondas reproducibles para módulos Python, solo dentro del contenedor desechable."""

import ast
import contextlib
import importlib.util
import inspect
import json
import os
import sys
import traceback
from pathlib import Path
from typing import get_type_hints

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

STRATEGIES = {
    int: st.integers(-1000, 1000),
    bool: st.booleans(),
    float: st.floats(-1000, 1000, allow_nan=False, allow_infinity=False),
    str: st.text(max_size=16),
    bytes: st.binary(max_size=16),
    list[int]: st.lists(st.integers(-100, 100), max_size=8),
    list[str]: st.lists(st.text(max_size=8), max_size=6),
}


def candidates(module):
    for name, obj in vars(module).copy().items():
        if name.startswith("_") or getattr(obj, "__module__", "") != module.__name__:
            continue
        if inspect.isfunction(obj):
            yield name, obj, None
        elif inspect.isclass(obj):
            for attr, method in vars(obj).copy().items():
                if attr.startswith("_"):
                    continue
                if isinstance(method, (staticmethod, classmethod)):
                    yield name + "." + attr, getattr(obj, attr), None
                elif (
                    inspect.isfunction(method) and not inspect.signature(obj).parameters
                ):
                    yield name + "." + attr, method, obj


def probe(fn, owner, stats):
    if inspect.iscoroutinefunction(fn) or inspect.isgeneratorfunction(fn):
        return
    params = list(inspect.signature(fn).parameters.values())[int(owner is not None) :]
    if (
        not params
        or len(params) > 5
        or any(p.kind not in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY) for p in params)
    ):
        return
    try:
        hints = get_type_hints(fn)
        inputs = {p.name: STRATEGIES[hints[p.name]] for p in params}
    except (NameError, KeyError, TypeError):
        return
    result = hints.get("return")
    stats["funciones"] += 1

    @settings(
        max_examples=32,
        derandomize=True,
        database=None,
        deadline=None,
        report_multiple_bugs=False,
        suppress_health_check=[HealthCheck.too_slow],
    )
    @given(st.fixed_dictionaries(inputs))
    def check(values):
        stats["casos"] += 1
        try:
            out = fn(owner(), **values) if owner else fn(**values)
        except (ValueError, NotImplementedError):
            # Una función puede rechazar entradas fuera de su dominio.
            stats["rechazados"] += 1
            return
        if result in (str, int, float, bytes, bool, type(None)) and not isinstance(
            out, result
        ):
            if result is float and isinstance(out, int):
                return
            raise AssertionError(
                f"retorno declarado {result.__name__}, observado {type(out).__name__}"
            )

    check()


def review(path):
    stats = {"funciones": 0, "casos": 0, "rechazados": 0, "incidencias": []}
    source = path.read_text(encoding="utf8")
    if not any(isinstance(n, ast.FunctionDef) for n in ast.walk(ast.parse(source))):
        return stats
    spec = importlib.util.spec_from_file_location("zeraime_probe", path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    for i, (name, fn, owner) in enumerate(candidates(module)):
        if i >= 24 or len(stats["incidencias"]) >= 4:
            break
        try:
            probe(fn, owner, stats)
        except Exception as exc:  # noqa: BLE001 - el programa evaluado puede lanzar excepciones propias.
            frames = [
                f
                for f in traceback.extract_tb(exc.__traceback__)
                if f.filename == str(path)
            ]
            line = frames[-1].lineno if frames else fn.__code__.co_firstlineno
            examples = " ".join(getattr(exc, "__notes__", [])).split("Explanation:")[0]
            stats["incidencias"].append(
                f"{name}:{line} {type(exc).__name__}: {str(exc)[:160]} {examples[:320]}"
            )
    return stats


if __name__ == "__main__":
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        info = review(Path(sys.argv[1]).resolve())
    print(json.dumps(info, ensure_ascii=False))
