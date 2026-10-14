"""Descarga de páginas para la capa de búsqueda.

- ``httpx`` obtiene el HTML; ``trafilatura`` extrae el texto principal.
- Si el texto extraído es pobre (< 400 chars) y hay Playwright + Chromium,
  se renderiza con un navegador headless para páginas dependientes de JS.
- El navegador se abre bajo demanda, se cierra tras ``IDLE`` segundos de
  inactividad y también al apagarse la app (``cerrar()`` + ``atexit``), para no
  dejar procesos de Chromium huérfanos en Windows.

Todo degrada con gracia: si falta ``httpx``, ``trafilatura`` o ``playwright``,
``descargar`` devuelve ``None`` sin lanzar excepciones.
"""

from __future__ import annotations

import atexit
import threading
import time
from concurrent.futures import ThreadPoolExecutor

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Dominios que no vale la pena descargar (redes sociales, tiendas, login).
DOMINIOS_BLOQUEADOS = (
    "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com",
    "linkedin.com", "pinterest.", "amazon.", "mercadolibre.", "youtube.com",
    "play.google.com", "apps.apple.com",
)

MAX_HTML = 1_500_000
MIN_TEXTO = 200
MIN_TEXTO_JS = 400


def _extraer(html: str, url: str) -> str:
    if not html:
        return ""
    try:
        import trafilatura
        return trafilatura.extract(
            html,
            url=url,
            include_tables=True,
            include_comments=False,
            favor_recall=True,
        ) or ""
    except Exception:
        return ""


class Navegador:
    """Chromium headless bajo demanda en UN solo hilo (Playwright sync)."""

    _ex = ThreadPoolExecutor(max_workers=1, thread_name_prefix="zerai-playwright")
    _lock = threading.Lock()
    _cerrar_lock = threading.Lock()
    _pw = None
    _br = None
    _timer: threading.Timer | None = None
    IDLE = 120.0

    @classmethod
    def render(cls, url: str, timeout: float = 8.0) -> str:
        try:
            return cls._ex.submit(cls._render, url, timeout).result(timeout + 10)
        except Exception:
            return ""

    @classmethod
    def _render(cls, url: str, timeout: float) -> str:
        from playwright.sync_api import sync_playwright

        with cls._lock:
            if cls._br is None:
                cls._pw = sync_playwright().start()
                cls._br = cls._pw.chromium.launch(headless=True)
            br = cls._br

        ctx = br.new_context(user_agent=UA, locale="es-MX")
        page = ctx.new_page()
        try:
            page.route(
                "**/*",
                lambda r: r.abort()
                if r.request.resource_type in ("image", "media", "font")
                else r.continue_(),
            )
            page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            page.wait_for_timeout(800)
            return page.content()
        except Exception:
            return ""
        finally:
            try:
                ctx.close()
            except Exception:
                pass
            cls._programar_cierre()

    @classmethod
    def _programar_cierre(cls) -> None:
        with cls._cerrar_lock:
            if cls._timer is not None:
                cls._timer.cancel()
            cls._timer = threading.Timer(cls.IDLE, cls.cerrar)
            cls._timer.daemon = True
            cls._timer.start()

    @classmethod
    def cerrar(cls) -> None:
        with cls._cerrar_lock:
            if cls._timer is not None:
                cls._timer.cancel()
                cls._timer = None
        with cls._lock:
            try:
                if cls._br is not None:
                    cls._br.close()
            except Exception:
                pass
            try:
                if cls._pw is not None:
                    cls._pw.stop()
            except Exception:
                pass
            cls._br = None
            cls._pw = None


def _descargar_http(url: str, timeout: float) -> str:
    try:
        import httpx
    except Exception:
        return ""
    try:
        r = httpx.get(
            url,
            headers={
                "User-Agent": UA,
                "Accept-Language": "es-MX,es;q=0.9,en;q=0.5",
            },
            timeout=timeout,
            follow_redirects=True,
        )
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            return r.text[:MAX_HTML]
    except Exception:
        pass
    return ""


def descargar(url: str, timeout: float = 6.0, permitir_js: bool = True) -> str | None:
    """Devuelve el texto principal de ``url`` o ``None`` si no hay suficiente."""
    if not url or any(d in url.lower() for d in DOMINIOS_BLOQUEADOS):
        return None

    html = _descargar_http(url, timeout)
    texto = _extraer(html, url) if html else ""

    if len(texto) < MIN_TEXTO_JS and permitir_js:
        html_js = Navegador.render(url, timeout=min(timeout + 2, 10.0))
        if html_js:
            texto_js = _extraer(html_js, url)
            if len(texto_js) > len(texto):
                texto = texto_js

    return texto if len(texto) >= MIN_TEXTO else None


def cerrar_navegador() -> None:
    """Cierra el Chromium headless (llamar al apagar la app)."""
    Navegador.cerrar()


atexit.register(cerrar_navegador)
