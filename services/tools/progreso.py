"""Mide archivos del proyecto sin incorporar el contenido a los prompts."""

import os
import re
from contextvars import ContextVar
from hashlib import sha256
from itertools import islice
from pathlib import Path

from services.tools.loop_guard import normalizar
from utils.workspace import resolver_seguro, ruta_base

_restriccion = ContextVar("restriccion_herramienta", default=("", ""))
_MAX_ARCHIVOS = 1500
_MAX_MUESTRA = 131072
_IGNORADAS = {".git", ".venv", "venv", "node_modules", "cache", "__pycache__",
              ".pytest_cache", ".mypy_cache", ".worktrees"}


def herramienta_restringida():
    return _restriccion.get()[0]


def herramienta_preferida():
    return _restriccion.get()[1]


class Vigilancia:
    def __init__(self):
        self.base = Path(ruta_base()).resolve()
        self.directorios = {self.base}
        self.archivos = set()
        self._medidas = {}
        self.anterior = self._tomar()

    def registrar(self, nombre, *, externa=False):
        if not nombre or not isinstance(nombre, (str, Path)):
            return
        ruta, _ = resolver_seguro(str(nombre), permitir_raices=True)
        if not ruta:
            if not externa:
                return
            try:
                archivo = Path(nombre).resolve()
                if not archivo.is_file():
                    return
            except (OSError, RuntimeError):
                return
        else:
            archivo = Path(ruta)
            carpeta = archivo if archivo.is_dir() else archivo.parent
            if carpeta not in self.directorios and not carpeta.is_relative_to(self.base):
                self.directorios.add(carpeta)
                for existente in self._recorrer(carpeta):
                    medida = self._medir(existente)
                    if medida is not None:
                        self.anterior.setdefault(existente, medida)
        if archivo.is_dir():
            return
        if archivo not in self.archivos:
            self.archivos.add(archivo)
            medida = self._medir(archivo)
            if medida is not None and archivo not in self.anterior:
                self.anterior[archivo] = medida

    def registrar_llamada(self, nombre, params):
        if nombre in ("leer", "crear", "editar", "agregar", "mover", "abrir",
                      "documento_crear", "documento_editar", "documento_leer",
                      "aplicar_patch", "pdf_latex_crear", "convertir_archivo"):
            for clave in ("nombre", "ruta", "destino", "origen", "ruta_o_url"):
                self.registrar(params.get(clave))
        if nombre == "ejecutar":
            comando = str(params.get("comando") or "")
            cwd, _ = resolver_seguro(params.get("cwd") or ".", permitir_raices=True)
            if cwd:
                for ruta in re.findall(r"""\bPath\s*\(\s*r?['"]([^'"]+)['"]""", comando):
                    self.registrar(Path(cwd) / ruta)

    def avanzar(self):
        actual = self._tomar()
        progreso = any(ruta not in self.anterior or self.anterior[ruta][3] != medida[3]
                       for ruta, medida in actual.items())
        self.anterior = actual
        return progreso

    def existentes(self):
        return sorted(str(ruta) for ruta in self.archivos if ruta in self.anterior)

    def resumen(self):
        return tuple((ruta.name, self.anterior[ruta][0], self.anterior[ruta][1])
                     for ruta in sorted(self.archivos) if ruta in self.anterior)[:12]

    def _tomar(self):
        candidatas = set(self.archivos)
        for directorio in sorted(self.directorios):
            candidatas.update(self._recorrer(directorio))
        resultado = {}
        for archivo in candidatas:
            medida = self._medir(archivo)
            if medida is not None:
                resultado[archivo] = medida
        return resultado

    def _recorrer(self, directorio):
        def archivos():
            for raiz, carpetas, nombres in os.walk(directorio, followlinks=False):
                base = Path(raiz)
                carpetas[:] = [c for c in sorted(carpetas) if c not in _IGNORADAS
                               and self._directa(base / c)]
                for nombre in sorted(nombres):
                    ruta = base / nombre
                    if self._directa(ruta):
                        yield ruta
        return islice(archivos(), _MAX_ARCHIVOS)

    @staticmethod
    def _directa(ruta):
        try:
            return ruta == ruta.resolve()
        except (OSError, RuntimeError):
            return False

    def _medir(self, archivo):
        try:
            stat = archivo.stat()
            sello = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            anterior = self._medidas.get(archivo)
            if anterior and anterior[0] == sello:
                return anterior[1]
            if not archivo.is_file():
                return None
            with archivo.open("rb") as flujo:
                crudo = flujo.read(_MAX_MUESTRA)
                if stat.st_size > _MAX_MUESTRA:
                    flujo.seek(max(_MAX_MUESTRA, stat.st_size - _MAX_MUESTRA))
                    crudo += flujo.read(_MAX_MUESTRA)
            huella = sha256(crudo).hexdigest()
            texto = crudo.decode("utf-8", errors="replace")
            comparable = huella if b"\x00" in crudo else normalizar(texto)
            normalizada = sha256(comparable.encode("utf-8")).hexdigest()
            medida = (stat.st_size, len(texto.splitlines()), huella, normalizada)
            self._medidas[archivo] = (sello, medida)
            return medida
        except (OSError, ValueError):
            return None
