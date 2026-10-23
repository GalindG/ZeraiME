"""Búsqueda y descarga de IMÁGENES de referencia para el agente.

Proveedores en cascada (usa el primero que funcione):
  1. Brave Image Search API (si hay BRAVE_KEY).
  2. SearXNG (si la instancia devuelve categoría imágenes).
  3. DuckDuckGo Images (sin clave).
  4. Bing Images (scrape async, sin clave).

Las imágenes se guardan en <workspace>/cache/referencias/ para que el agente
las analice con visión y las use como guía de arte. Todo degrada sin romper:
si no hay red o el proveedor falla, devuelve lista vacía.
"""
import os
import re
import time

import requests

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")

_EXT_POR_TIPO = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg",
    "image/webp": ".webp", "image/gif": ".gif", "image/bmp": ".bmp",
}
_MIN_BYTES = 1500


def _slug(texto: str) -> str:
    t = re.sub(r"[^a-zA-Z0-9]+", "_", (texto or "").strip().lower())
    return (t.strip("_") or "ref")[:40]


def _brave(consulta: str, cantidad: int, key: str, timeout: float) -> list:
    r = requests.get(
        "https://api.search.brave.com/res/v1/images/search",
        params={"q": consulta, "count": max(1, min(cantidad, 20)),
                "safesearch": "moderate"},
        headers={"X-Subscription-Token": key, "Accept": "application/json"},
        timeout=timeout)
    r.raise_for_status()
    urls = []
    for it in (r.json().get("results") or []):
        url = ((it.get("properties") or {}).get("url")
               or (it.get("thumbnail") or {}).get("src"))
        if url:
            urls.append(url)
    return urls


def _searxng(consulta: str, cantidad: int, base: str, timeout: float) -> list:
    r = requests.get(
        base.rstrip("/") + "/search",
        params={"q": consulta, "format": "json", "categories": "images",
                "safesearch": "1"},
        headers={"User-Agent": _UA}, timeout=timeout)
    r.raise_for_status()
    urls = []
    for it in (r.json().get("results") or []):
        url = it.get("img_src") or it.get("url")
        if url:
            urls.append(url)
    return urls[:cantidad]


def _duckduckgo(consulta: str, cantidad: int, timeout: float) -> list:
    s = requests.Session()
    s.headers.update({"User-Agent": _UA})
    h = s.get("https://duckduckgo.com/",
              params={"q": consulta, "iax": "images", "ia": "images"},
              timeout=timeout).text
    m = re.search(r'vqd=["\']?([\d-]+)', h)
    if not m:
        return []
    vqd = m.group(1)
    r = s.get("https://duckduckgo.com/i.js",
              params={"l": "us-en", "o": "json", "q": consulta, "vqd": vqd,
                      "f": ",,,", "p": "1"},
              headers={"Referer": "https://duckduckgo.com/"},
              timeout=timeout)
    r.raise_for_status()
    urls = []
    for it in (r.json().get("results") or []):
        url = it.get("image")
        if url:
            urls.append(url)
    return urls[:cantidad]


def _bing(consulta: str, cantidad: int, timeout: float) -> list:
    r = requests.get(
        "https://www.bing.com/images/async",
        params={"q": consulta, "count": max(1, cantidad), "first": 0,
                "adlt": "moderate"},
        headers={"User-Agent": _UA}, timeout=timeout)
    r.raise_for_status()
    urls = re.findall(r'murl&quot;:&quot;(.*?)&quot;', r.text)
    if not urls:
        urls = re.findall(r'"murl":"(.*?)"', r.text)
    limpias = []
    for u in urls:
        u = u.replace("\\/", "/").strip()
        if u.startswith("http"):
            limpias.append(u)
    return limpias[:cantidad]


def _descargar(url: str, carpeta: str, base: str, idx: int,
               timeout: float):
    try:
        r = requests.get(url, headers={"User-Agent": _UA}, timeout=timeout,
                         stream=True)
        r.raise_for_status()
        ext = _EXT_POR_TIPO.get(
            (r.headers.get("Content-Type") or "").split(";")[0].strip().lower(),
            ".jpg")
        nombre = f"{base}_{idx}{ext}"
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "wb") as f:
            for chunk in r.iter_content(8192):
                if chunk:
                    f.write(chunk)
        if os.path.getsize(ruta) < _MIN_BYTES:
            os.remove(ruta)
            return None
        return nombre
    except Exception:
        return None


def buscar_imagenes(consulta: str, cantidad: int = 6) -> list:
    """Busca y descarga imágenes de referencia. Devuelve [{url, archivo, ruta}].

    Nunca lanza: si no hay proveedor disponible o red, devuelve [].
    """
    consulta = (consulta or "").strip()
    if not consulta:
        return []
    cantidad = max(1, min(int(cantidad or 6), 12))
    timeout = 12.0

    try:
        from model.constantes import obtener_config_busqueda
        cfg = obtener_config_busqueda()
    except Exception:
        cfg = {}

    urls = []
    # 1) Brave API
    if cfg.get("brave_key") and not urls:
        try:
            urls = _brave(consulta, cantidad, cfg["brave_key"], timeout)
        except Exception as e:
            print(f"[IMG] Brave falló: {e}")
    # 2) SearXNG
    if cfg.get("searxng_url") and not urls:
        try:
            urls = _searxng(consulta, cantidad, cfg["searxng_url"], timeout)
        except Exception as e:
            print(f"[IMG] SearXNG falló: {e}")
    # 3) DuckDuckGo
    if not urls:
        try:
            urls = _duckduckgo(consulta, cantidad, timeout)
        except Exception as e:
            print(f"[IMG] DuckDuckGo falló: {e}")
    # 4) Bing
    if not urls:
        try:
            urls = _bing(consulta, cantidad, timeout)
        except Exception as e:
            print(f"[IMG] Bing falló: {e}")

    if not urls:
        return []

    try:
        from services.tools import cache_proyecto
        carpeta = os.path.join(cache_proyecto.ruta_cache(), "referencias")
        os.makedirs(carpeta, exist_ok=True)
    except Exception:
        import tempfile
        carpeta = os.path.join(tempfile.gettempdir(), "zeraime_referencias")
        os.makedirs(carpeta, exist_ok=True)

    base = _slug(consulta) + "_" + str(int(time.time()))
    resultados = []
    for i, url in enumerate(urls):
        if len(resultados) >= cantidad:
            break
        nombre = _descargar(url, carpeta, base, i, timeout)
        if not nombre:
            continue
        ruta_abs = os.path.join(carpeta, nombre)
        rel = os.path.relpath(ruta_abs, os.path.dirname(os.path.dirname(
            carpeta))).replace("\\", "/")
        resultados.append({"url": url, "archivo": nombre,
                           "ruta": ruta_abs, "rel": rel})
    return resultados
