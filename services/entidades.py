"""Canonicaliza títulos y entidades usando Wikipedia OpenSearch."""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher

import requests

_HEADERS = {"User-Agent": "ZeraiME/1.0 (research; local)"}
_CACHE = {}
_CACHE_TTL = 6 * 60 * 60
_CACHE_FALLO_TTL = 5 * 60
_LOCK = threading.RLock()

_STOPWORDS = {
    "the", "of", "and", "a", "an", "la", "el", "los", "las", "de", "del",
    "y", "en", "for", "un", "una",
}


def _normalizar(texto):
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s.casefold())
    return " ".join(s.split())


def _claves(texto):
    return {p for p in _normalizar(texto).split()
            if p not in _STOPWORDS and len(p) > 1}


def _similitud(consulta, titulo):
    a, b = _normalizar(consulta), _normalizar(titulo)
    if not a or not b:
        return 0.0
    ratio = SequenceMatcher(None, a, b).ratio()
    ca, cb = _claves(consulta), _claves(titulo)
    if not ca or not cb:
        return 0.0
    coincidencias = 0
    for token in ca:
        if any(token == otro or SequenceMatcher(None, token, otro).ratio() >= 0.8
               for otro in cb):
            coincidencias += 1
    cobertura = coincidencias / len(ca)
    return 0.55 * ratio + 0.45 * cobertura


def _cache_leer(clave):
    with _LOCK:
        dato = _CACHE.get(clave)
        if not dato:
            return None
        expira, valor = dato
        if expira < time.monotonic():
            _CACHE.pop(clave, None)
            return None
        return valor


def _cache_guardar(clave, valor, segundos=_CACHE_TTL):
    with _LOCK:
        _CACHE[clave] = (time.monotonic() + segundos, valor)


def limpiar_cache():
    with _LOCK:
        _CACHE.clear()


def _opensearch(consulta):
    for intento in range(3):
        try:
            resp = requests.get(
                "https://es.wikipedia.org/w/api.php",
                params={
                    "action": "opensearch",
                    "search": consulta,
                    "namespace": 0,
                    "limit": 6,
                    "format": "json",
                },
                headers=_HEADERS,
                timeout=5,
            )
            if resp.status_code == 429:
                time.sleep(1.2 * (intento + 1))
                continue
            if resp.status_code != 200:
                return ""
            datos = resp.json()
            titulos = datos[1] if isinstance(datos, list) and len(datos) > 1 else []
            candidatos = []
            for posicion, titulo in enumerate(titulos or []):
                if not titulo:
                    continue
                puntaje = _similitud(consulta, titulo) - posicion * 0.015
                candidatos.append((puntaje, titulo))
            if not candidatos:
                return ""
            puntaje, titulo = max(candidatos, key=lambda x: x[0])
            return titulo if puntaje >= 0.82 else ""
        except Exception:
            if intento < 2:
                time.sleep(0.5 * (intento + 1))
                continue
            return ""
    return ""


def _buscar_titulo(consulta):
    """Búsqueda completa de Wikipedia: entiende errores y frases naturales."""
    for intento in range(3):
        try:
            resp = requests.get(
                "https://es.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": consulta,
                    "srlimit": 6,
                    "format": "json",
                },
                headers=_HEADERS,
                timeout=5,
            )
            if resp.status_code == 429:
                time.sleep(1.2 * (intento + 1))
                continue
            if resp.status_code != 200:
                return ""
            datos = resp.json()
            resultados = (datos.get("query", {}).get("search", [])
                          if isinstance(datos, dict) else [])
            candidatos = []
            for posicion, item in enumerate(resultados or []):
                titulo = item.get("title", "")
                if not titulo:
                    continue
                puntaje = _similitud(consulta, titulo) - posicion * 0.015
                candidatos.append((puntaje, titulo))
            if not candidatos:
                return ""
            puntaje, titulo = max(candidatos, key=lambda x: x[0])
            return titulo if puntaje >= 0.65 else ""
        except Exception:
            if intento < 2:
                time.sleep(0.5 * (intento + 1))
                continue
            return ""
    return ""


def canonicalizar_tema(tema):
    original = re.sub(r"\s+", " ", str(tema or "")).strip(" .,;:¡!¿?\"'")
    if not original:
        return original
    clave = _normalizar(original)
    cache = _cache_leer(clave)
    if cache is not None:
        return cache or original

    titulo = _opensearch(original) or _buscar_titulo(original)
    if titulo:
        _cache_guardar(clave, titulo)
        return titulo
    _cache_guardar(clave, "", _CACHE_FALLO_TTL)
    return original
