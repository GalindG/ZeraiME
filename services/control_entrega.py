"""Ciclo de pruebas de una entrega numérica. El modelo propone datos, nunca órdenes del sistema."""
from pathlib import Path
import json
import subprocess

from services import pruebas_calculo as pruebas
from services.run_context import comprobar


def completar_alias(fuente):
    import re
    grupos = (("add","sum","suma","+"), ("subtract","sub","resta","-"),
              ("multiply","mul","mult","multiplicacion","*"), ("divide","div","division","/"),
              ("pow","power","potencia","^"), ("sqrt","root","raiz"), ("sin","sine","seno"))
    for nombre, *alternativas in grupos:
        if re.search(rf'^\s*\(?\s*"{nombre}"\s*(?:,|=>|\||if)', fuente, re.M):
            continue
        for opcion in alternativas:
            patron = rf'^(\s*\(?\s*)"{re.escape(opcion)}"(?=\s*(?:,|=>|\||if))'
            fuente, cambios = re.subn(patron, rf'\1"{nombre}" | "{opcion}"', fuente, flags=re.M)
            if cambios:
                break
    return fuente


def casos(carpeta, generar, remoto):
    ruta = carpeta / "casos.json"
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf8"))
        if not isinstance(datos, dict) or not set(pruebas.BASE).issubset(datos) or len(datos)>64:
            raise ValueError("Casos de pruebas incompatibles")
        for expresion in datos:
            pruebas.caso(expresion)
        return datos
    propuesta = generar(
        "Genera casos de prueba de calculadora como texto de datos. Devuelve 6 líneas distintas "
        "con este formato exacto: 3+9=12. Cambia números y operaciones. Usa solamente números "
        "positivos pequeños, signos + - * / ^. Incluye potencias y un caso extremo. Sin código.",
        "", remoto) if generar else ""
    datos = pruebas.preparar(propuesta)
    with ruta.open("x", encoding="utf8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    return datos


def comprobar_entrega(root, nombre, fuente, prompt, generar, remoto, permiso, traza, rustc, montar, *, generar_casos=True):
    from services.entrega_directa import bloque
    carpeta = root / "tests"
    if carpeta.resolve() != root.resolve() / "tests" or carpeta.is_symlink():
        return fuente, "La carpeta de pruebas apunta fuera del proyecto."
    if not permiso("crear y ejecutar pruebas", {"ruta": str(carpeta), "archivo": nombre}):
        return fuente, "Pruebas omitidas por decisión del usuario."
    def aviso(texto):
        if traza:
            traza({"tipo": "aviso", "texto": texto})
    mejor_fuente = fuente
    try:
        carpeta.mkdir(exist_ok=True)
        archivo = carpeta / "probar_calculadora.py"
        if archivo.is_symlink() or (carpeta/"casos.json").is_symlink():
            raise ValueError("Ruta enlazada")
        if not archivo.exists():
            with archivo.open("x", encoding="utf8") as f:
                f.write(Path(pruebas.__file__).read_text(encoding="utf8"))
        import tempfile
        historial = Path(tempfile.mkdtemp(dir=carpeta, prefix="intentos-"))
        (historial / (nombre + ".original.txt")).write_text(fuente, encoding="utf8")
        aviso("Preparando casos y comprobando los resultados esperados…")
        datos = casos(carpeta, generar if generar_casos else None, remoto)
        vistos = set()
        estancado = 0
        intento = 0
        mejor = len(datos)*2+1
        web = nombre.endswith(".html")
        while True:
            comprobar()
            intento += 1
            (historial / f"{nombre}.{intento}.txt").write_text(fuente, encoding="utf8")
            aviso("Probando botones y teclado…" if web else "Ejecutando pruebas de Rust en WebAssembly…")
            if web:
                resultado = pruebas.web(fuente, datos)
            else:
                resultado = pruebas.rust(fuente, datos, rustc)
            fallos = [k for k,v in resultado.items() if not v["ok"]]
            with (historial / f"{nombre}.{intento}.json").open("x", encoding="utf8") as f:
                json.dump(resultado, f, ensure_ascii=False, indent=2)
            if not fallos:
                return fuente, f"Pasaron {len(resultado)} pruebas. Guardé los casos y resultados en tests/."
            if len(fallos) < mejor:
                mejor_fuente, mejor, estancado = fuente, len(fallos), 0
            else:
                estancado += 1
            if estancado >= 3 or (web and fuente in vistos):
                return mejor_fuente, f"Conservé la versión con menos fallos. Quedan casos sin resolver en tests/ ({mejor})."
            vistos.add(fuente)
            aviso("Reparando los casos fallidos antes de repetir la batería…")
            if web:
                fuente = montar()
                continue
            errores = [f"{k}: esperado {pruebas.caso(k)[1]}, obtenido {resultado[k]['salida']}" for k in fallos]
            orden = (prompt + "\nRepara las operaciones fallidas manteniendo los demás resultados. "
                     "Nombres CLI: add, subtract, multiply, divide, pow, sqrt, sin. "
                     "No cambies los tests. Devuelve todo el código.\n" + "\n".join(errores[:5]))
            from services.entrega_directa import comprobar_rust
            if all(k.endswith("/0") for k in fallos) and "fn main() {" in fuente:
                guardia = """fn main() {
    let parametros: Vec<_> = std::env::args().collect();
    if parametros.len() == 4 && parametros[1] == "divide" && parametros[3].parse::<f64>() == Ok(0.0) {
        println!("Error: división por cero");
        return;
    }"""
                if guardia not in fuente:
                    corregido, error = comprobar_rust(fuente.replace("fn main() {", guardia, 1), rustc)
                    if not error:
                        fuente = corregido
                        continue
            if estancado:
                orden += "\nReimplementa el cálculo con una estrategia distinta y evita repetir la solución anterior."
            candidato = bloque(generar(orden, mejor_fuente if estancado < 2 else "", remoto), "rs")
            from services.entrega_directa import reparar_rust
            if candidato:
                candidato, error = reparar_rust(completar_alias(candidato), rustc, orden, generar, remoto, traza)
                if not error:
                    fuente = candidato
    except Exception as exc:
        comprobar()
        aviso(f"Pruebas no disponibles: {exc}")
        return mejor_fuente, "No pude ejecutar las pruebas. Revisa las dependencias del proyecto."
