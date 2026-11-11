"""Capa persistente de colores elegidos por el usuario."""
from dataclasses import replace
import json
from pathlib import Path
import re

from utils.atomic_store import escribir_json
from utils.paths_utils import get_appdata_dir


CAMPOS_COLOR = {"fondo", "superficie", "texto", "tenue", "acento", "sobre_acento", "borde"}


def _archivo(nombre="tema_personalizado.json"):
    return Path(get_appdata_dir()) / nombre


def _luminancia(color):
    canales = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    lineales = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055)**2.4 for x in canales]
    return sum(peso * valor for peso, valor in zip((0.2126, 0.7152, 0.0722), lineales))


def _contraste(a, b):
    oscuro, claro = sorted((_luminancia(a), _luminancia(b)))
    return (claro + 0.05) / (oscuro + 0.05)


def validar(datos, temas):
    if (not isinstance(datos, dict) or set(datos) - {"base", "colores", "version"}
            or datos.get("version", 1) != 1
            or datos.get("base") not in temas or not isinstance(datos.get("colores"), dict)):
        raise ValueError("El tema requiere un estilo base y un objeto colores.")
    colores = {}
    for campo, valor in datos["colores"].items():
        if campo not in CAMPOS_COLOR or not isinstance(valor, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", valor):
            raise ValueError(f"Color inválido para {campo}. Usa #RRGGBB en los campos de color.")
        colores[campo] = valor.upper()
    tema = replace(temas[datos["base"]], **colores)
    for texto, fondo in (("texto", "fondo"), ("texto", "superficie"),
                         ("tenue", "superficie"), ("sobre_acento", "acento")):
        if _contraste(getattr(tema, texto), getattr(tema, fondo)) < 4.5:
            raise ValueError(f"Contraste insuficiente entre {texto} y {fondo}.")
    return {"version": 1, "base": datos["base"], "colores": colores}, tema


def cargar():
    try:
        return json.loads(_archivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def guardar(datos, anterior, temas):
    normalizado, _ = validar(datos, temas)
    escribir_json(_archivo("tema_personalizado.anterior.json"),
                  {"seleccion": anterior, "personalizado": cargar()})
    escribir_json(_archivo(), normalizado)


def deshacer():
    copia = _archivo("tema_personalizado.anterior.json")
    if not copia.exists():
        raise ValueError("Aún no hay un cambio de tema para deshacer.")
    previo = json.loads(copia.read_text(encoding="utf-8"))
    if previo["personalizado"] is None:
        _archivo().unlink(missing_ok=True)
    else:
        escribir_json(_archivo(), previo["personalizado"])
    copia.unlink()
    return previo["seleccion"]
