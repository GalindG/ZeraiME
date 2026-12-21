"""Entregas relacionadas y traslado explícito de archivos de la conversación."""
from pathlib import Path
import re

from services.chat_rapido import normalizar
from services.run_context import actual, comprobar
from services.tools import cache_proyecto


def exportar(texto, config, permiso):
    if not config.get("_destino_explicito"):
        return None
    root = Path(actual().workspace)
    origen = Path(config.get("_anterior_proyecto") or root).resolve()
    nombres = config.get("_archivos_anteriores", [])
    if not nombres or not re.search(r"\b(archivos|codigos|generaste|guarda|copia|proyecto)\b", normalizar(texto)):
        return None
    if re.search(r"(nuevo|nueva|otro|otra|desde cero)", normalizar(texto)):
        return None
    candidatos = []
    for nombre in nombres:
        if not re.fullmatch(r"[\w.-]+\.(?:rs|py|html|css|js|go|json|md|ts)|tests/(?:casos.json|probar_calculadora.py)", nombre, re.I):
            continue
        source = origen/nombre
        if (source.is_file() and not source.is_symlink() and source.resolve().is_relative_to(origen)
                and source.stat().st_size <= 4_000_000):
            candidatos.append(nombre)
    if not candidatos:
        return None
    if origen != root:
        if not permiso or not permiso("copiar entrega", {"origen":str(origen), "ruta":str(root), "archivos":candidatos}):
            return "Copia cancelada. Se mantienen los archivos originales."
        for nombre in candidatos:
            destino = root/nombre
            if destino.is_symlink() or not destino.resolve().is_relative_to(root):
                return "El destino contiene un enlace. No se sobrescribió ningún archivo."
            if destino.exists() and (not destino.is_file() or destino.read_bytes() != (origen/nombre).read_bytes()):
                return f"Ya existe otra versión de {nombre} en {root}. Se conservaron ambas."
        for nombre in candidatos:
            comprobar()
            destino = root/nombre
            if not destino.exists():
                destino.parent.mkdir(parents=True,exist_ok=True)
                with destino.open("xb") as salida:
                    salida.write((origen/nombre).read_bytes())
            cache_proyecto.registrar_archivo_sesion(nombre)
    return f"Archivos en {root}\n" + "\n".join(candidatos)


def intentar(texto, config, permiso, generar, traza):
    from services.entrega_directa import intentar as entregar
    resultado = exportar(texto, config, permiso)
    if resultado is not None:
        return resultado
    s = normalizar(texto)
    if not ({"calculadora", "rust", "html"} <= set(s.split())):
        return None
    if re.search(r"\b(no crees|solo explica|sin archivos|modifica|depura|revisa|edita|corrige|un solo archivo)\b", s):
        return None
    if re.search(r"[\w-]+\.(rs|html)\b", texto, re.I):
        return None
    root = Path(actual().workspace)
    if any((root/n).exists() for n in ("main.rs","index.html")):
        return None
    base = dict(config, _revision_api=False, _pruebas_entrega=True)
    cli = ("Crea una calculadora científica en Rust en un solo archivo main.rs. "
           "CLI con operación, x e y como argumentos. Usa add, subtract, multiply, divide, pow, "
           "sqrt y sin (radianes). Devuelve el resultado numérico. Maneja entradas inválidas y división "
           "por cero con un mensaje claro. Acepta decimales. " + texto)
    rust = entregar(cli, base, permiso, generar, traza)
    if not rust or not (root/"main.rs").is_file():
        return rust
    html = ("Crea una interfaz web para la misma calculadora científica en un solo archivo index.html. "
            "Usa los botones del banco visual y admite teclado, Enter para calcular, Escape para borrar "
            "y ^ para elevar a potencia. Muestra Error al dividir entre cero. " + texto)
    cfg = dict(config, _pruebas_entrega=True, _archivo_base="main.rs")
    web = entregar(html, cfg, permiso, generar, traza)
    return f"{rust}\n{web or 'No se pudo crear la interfaz.'}\nCarpeta: {root}"
