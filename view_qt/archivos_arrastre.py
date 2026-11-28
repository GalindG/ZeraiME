"""Rutas locales que Windows entrega en una operación de arrastre."""

from pathlib import Path


def archivos_locales(rutas):
    return [str(p) for p in dict.fromkeys(Path(r) for r in rutas) if p.is_file()]


def rutas_mime(mime):
    return archivos_locales(u.toLocalFile() for u in mime.urls() if u.isLocalFile())
