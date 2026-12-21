"""Pruebas unitarias de Rust aisladas del equipo mediante WASI."""

import difflib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from services.run_context import comprobar


def contrato(root):
    """Un solo flujo de entrada/salida, independiente de las pruebas generadas."""
    ruta = root / "tests" / "entrada_salida.json"
    if not ruta.exists():
        return None
    if (
        ruta.is_symlink()
        or ruta.parent.is_symlink()
        or not ruta.is_file()
        or not ruta.resolve().is_relative_to(root.resolve())
        or ruta.stat().st_size > 8192
    ):
        raise ValueError("Archivo de pruebas no admitido")
    datos = json.loads(ruta.read_text(encoding="utf8"))
    if (
        not isinstance(datos, dict)
        or set(datos) != {"entrada", "salida"}
        or not all(isinstance(v, str) for v in datos.values())
    ):
        raise ValueError("Se requieren cadenas de entrada y salida")
    return datos


def ejecutar(fuente, compilador, caso=None):
    import wasmtime as w

    comprobar()
    cfg = w.Config()
    cfg.consume_fuel = True
    engine = w.Engine(cfg)
    linker = w.Linker(engine)
    linker.define_wasi()
    with tempfile.TemporaryDirectory(prefix="ZeraiME-unit-") as td:
        Path(td, "main.rs").write_text(fuente, encoding="utf8")
        res = subprocess.run(
            [
                compilador,
                "--target=wasm32-wasip1",
                "--edition=2021",
                *(["--test"] if caso is None else []),
                "main.rs",
            ],
            cwd=td,
            check=False,
            capture_output=True,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode:
            error = res.stderr.decode("utf8", "replace")
            if "E0463" in error and "wasm32-wasip1" in error:
                raise OSError("Falta el destino wasm32-wasip1.")
            return False, error[:1500]
        programa = w.Module.from_file(engine, str(Path(td, "main.wasm")))
        salida = bytearray()

        def capturar(data):
            salida.extend(data[: max(0, 8192 - len(salida))])
            return len(data)

        with w.Store(engine) as store:
            store.set_limits(memory_size=64 * 1024 * 1024)
            store.set_fuel(50_000_000)
            wasi = w.WasiConfig()
            if caso is None:
                wasi.argv = ["tests", "--test-threads=1", "--nocapture"]
            else:
                wasi.argv = ["programa"]
                entrada = Path(td, "entrada.txt")
                entrada.write_bytes(caso["entrada"].encode("utf8"))
                wasi.stdin_file = str(entrada)
            wasi.stdout_custom = capturar
            wasi.stderr_custom = capturar
            store.set_wasi(wasi)
            ok = True
            try:
                instancia = linker.instantiate(store, programa)
                instancia.exports(store)["_start"](store)
            except w.ExitTrap as exc:
                ok = exc.code == 0
            except (w.Trap, w.WasmtimeError):
                ok = False
            resultado = salida.decode("utf8", "replace")
            if caso is not None:
                coincide = resultado.splitlines() == caso["salida"].splitlines()
                detalle = (
                    f"Entrada completa: {caso['entrada']!r}\nSalida esperada: {caso['salida']!r}\n"
                    f"Salida observada: {resultado!r}"
                )
                return ok and coincide, detalle
            return bool(
                ok
                and re.search(
                    r"test result: ok\. [1-9]\d* passed; 0 failed; 0 ignored", resultado
                )
            ), resultado


def funcion_unica(codigo):
    cuerpo = re.split(r"(?m)^\s*#\[(?:cfg\(test\)|test)\]", codigo, maxsplit=1)[0]
    funciones = [
        m
        for m in re.finditer(r"(?ms)^(?:pub +)?fn +(\w+) *\([^\n]*\{ *\n.*?^\}", cuerpo)
        if m[1] != "main"
    ]
    return funciones[0] if len(funciones) == 1 else None


def quitar_cambio_independiente(original, nuevo):
    """Prueba a revertir un bloque si una reparación rompió pruebas que ya pasaban."""
    a, b = original.splitlines(True), nuevo.splitlines(True)
    grupos = list(
        difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(1)
    )
    if 2 <= len(grupos) <= 5:
        for grupo in reversed(grupos):
            _, i, _, j, _ = grupo[0]
            _, _, fin_i, _, fin_j = grupo[-1]
            yield "".join(b[:j] + a[i:fin_i] + b[fin_j:])


def revisar(fuente, compilador, pedido, generar, remoto, traza, caso=None):
    from services.entrega_directa import bloque, comprobar_rust

    minimo = max(1, fuente.count("#[test]"))
    candidato = fuente
    error = ""
    vistos = set()
    for intento in range(3):
        comprobar()
        if traza:
            traza(
                {
                    "tipo": "aviso",
                    "texto": "Ejecutando pruebas unitarias de Rust en WASI…",
                }
            )
        ok, diagnostico = ejecutar(candidato, compilador)
        if error:
            ok, diagnostico = False, error + "\n" + diagnostico
        if intento == 0:
            unidades_ok = ok
        elif unidades_ok and not ok and caso is not None:
            for parcial in quitar_cambio_independiente(fuente, candidato):
                if parcial in vistos:
                    continue
                vistos.add(parcial)
                if (
                    ejecutar(parcial, compilador)[0]
                    and ejecutar(parcial, compilador, caso)[0]
                    and comprobar_rust(parcial, compilador) == (parcial, "")
                ):
                    return (
                        parcial,
                        "Pasaron las pruebas unitarias y de entrada/salida de Rust en WASI tras descartar un cambio que rompía las pruebas.",
                    )
        if caso is not None:
            pasa, detalle = ejecutar(candidato, compilador, caso)
            if not pasa:
                diagnostico = detalle + "\n" + diagnostico
                ok = False
            if ok:
                return (
                    candidato,
                    "Pasaron las pruebas unitarias y de entrada/salida de Rust en WASI.",
                )
        if ok:
            return candidato, "Pasaron las pruebas unitarias de Rust en WASI."
        vistos.add(candidato)
        if intento == 2:
            break
        orden = (
            pedido
            + "\nCorrige los fallos de las pruebas. Devuelve un solo bloque rust completo, "
            "incluyendo main y todas las pruebas originales. No elimines, ignores ni debilites "
            "pruebas. Usa la misma función de producción en main y en las pruebas."
        )
        foco = funcion_unica(candidato) if "#[test]" in candidato else None
        if foco:
            orden = (
                pedido
                + f"\nDevuelve únicamente la función {foco[1]} completa corregida en un bloque rust. Conserva su firma. Valida antes de indexar o modificar datos. Retorna de inmediato ante errores. Omite main, imports y tests."
            )
        nuevo = bloque(
            generar(
                orden,
                diagnostico[:1300] + "\n" + (foco[0] if foco else candidato),
                remoto,
            ),
            "rs",
        )
        if foco:
            cambio = funcion_unica(nuevo)
            if not cambio or cambio[1] != foco[1]:
                break
            nuevo = candidato[: foco.start()] + cambio[0] + candidato[foco.end() :]
        elif (
            "#[test]" in fuente
            and nuevo[nuevo.find("#[test]") :] != fuente[fuente.find("#[test]") :]
        ):
            break
        if nuevo in vistos or nuevo.count("#[test]") < minimo or "#[ignore" in nuevo:
            break
        candidato, error = comprobar_rust(nuevo, compilador)
        if error and intento == 1:
            break
    return fuente, "Las pruebas de Rust no pasaron. Conservé la versión original."
