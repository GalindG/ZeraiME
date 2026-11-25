"""Presentación acotada y metadatos comprobables de operaciones de archivos."""

from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path

from model import agent_loop_settings

_lecturas = ContextVar("lecturas_ejecucion", default=None)


class TextoArchivo(str):
    def __new__(cls, texto, datos):
        salida = super().__new__(cls, texto)
        salida.datos = datos
        return salida


def error(codigo, mensaje):
    return TextoArchivo(f"ERROR: {mensaje}", {"ok": False, "codigo": codigo, "mensaje": mensaje})


def sesion_archivos(funcion):
    @wraps(funcion)
    def ejecutar(*args, **kwargs):
        token = _lecturas.set({})
        try:
            with agent_loop_settings.usar():
                return funcion(*args, **kwargs)
        finally:
            _lecturas.reset(token)
    return ejecutar


def presentar_lectura(ruta, texto, params, *, completa=True):
    ajustes = agent_loop_settings.obtener()
    lineas = texto.splitlines()
    total = len(lineas)
    rango = params.get("lineas")
    inicio, fin = rango if isinstance(rango, (tuple, list)) else (rango or 1, None)
    inicio = params.get("desde_linea") or inicio
    fin = params.get("hasta_linea") or fin
    inicio, fin = int(inicio), total if fin is None else int(fin)
    if inicio < 1 or fin < 0 or (total and fin < inicio):
        return error("rango_invalido", "Indica un rango de líneas válido, empezando en 1.")
    contenido = texto.encode("utf-8")
    huella = sha256(contenido).hexdigest()
    ruta = str(Path(ruta).resolve())
    datos = {"ok": True, "ruta": ruta, "lineas": total, "sha256": huella, "bytes": len(contenido)}
    lecturas = _lecturas.get()
    if completa and lecturas is not None and lecturas.get(ruta) == huella:
        return TextoArchivo(f"Sin cambios desde la lectura anterior (hash {huella[:12]}).", datos)
    numerar = str(params.get("numerado", True)).lower() not in ("false", "0", "no", "off")
    seleccion = []
    restantes = ajustes["lectura_bytes"]
    recorte_bytes = False
    for indice, linea in enumerate(lineas[inicio - 1:min(fin, inicio - 1 + ajustes["lectura_lineas"])], inicio):
        linea = f"{indice:5d}| {linea}" if numerar else linea
        crudo = linea.encode("utf-8")
        if restantes <= 0:
            recorte_bytes = True
            break
        if len(crudo) > restantes:
            seleccion.append(crudo[:restantes].decode("utf-8", "ignore"))
            recorte_bytes = True
            break
        seleccion.append(linea)
        restantes -= len(crudo) + 1
    truncado = not completa or recorte_bytes or inicio != 1 or len(seleccion) != total
    if not truncado and lecturas is not None:
        lecturas[ruta] = huella
    aviso = f"\n[TRUNCADO: mostrando {len(seleccion)} de {total} líneas]" if truncado else ""
    etiqueta = params.get("nombre") or ruta
    pie = f"[fin de {etiqueta} · {total} líneas"
    if rango or params.get("desde_linea") or params.get("hasta_linea"):
        pie += f" · mostrando {inicio}-{min(fin, total)}"
    return TextoArchivo("\n".join(seleccion) + "\n\n" + pie + "]" + aviso,
                        {**datos, "truncado": truncado})
