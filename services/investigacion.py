"""Investigación con navegador REAL (Etapa A3b).

Flujo: reformular -> Google (hl=es) -> rankear enlaces del DOM en vivo ->
leer páginas completas (trafilatura) -> devolver material con citas -> cerrar.

Regla de URLs: solo se usan google.com / bing.com reales y los enlaces que
aparecen en el DOM de resultados. NUNCA se sustituyen por proxies temporales
(p. ej. routify). Cada investigación parte de la consulta actual.

CAPTCHA asistido: si Google bloquea, se relanza el navegador en modo visible
(headed), se trae al frente, se avisa y se espera a que el usuario lo resuelva;
si agota el tiempo, se continúa con Bing. El perfil es persistente para que las
cookies reduzcan los bloqueos en futuras investigaciones.
"""

from __future__ import annotations

import base64
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, quote_plus, urljoin, urlparse

from utils.paths_utils import carpeta_datos

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

DOMINIOS_BLOQUEADOS = (
    "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com",
    "linkedin.com", "pinterest.", "amazon.", "mercadolibre.", "youtube.com",
    "play.google.com", "apps.apple.com", "accounts.google.com",
)

ESPERA_CAPTCHA = 180.0
MAX_CHARS_TOTAL = 14000
MAX_CHARS_PAGINA = 3500

_ex = ThreadPoolExecutor(max_workers=1, thread_name_prefix="zerai-investigacion")
_lock = threading.Lock()
_aviso_cb = None


def set_aviso_cb(callback):
    global _aviso_cb
    _aviso_cb = callback


def _avisar(texto):
    try:
        if _aviso_cb is not None:
            _aviso_cb(texto)
        else:
            print(f"[INVESTIGAR] {texto}")
    except Exception:
        pass


def _perfil():
    return carpeta_datos("navegador_perfil")


def reformular(consulta):
    texto = (consulta or "").strip()
    texto = re.sub(r"^(investiga|investigar|busca|buscar|averigua|dime|qué es|que es)\s+",
                   "", texto, flags=re.IGNORECASE)
    return texto.strip() or (consulta or "").strip()


def _tokens(texto):
    return [t for t in re.findall(r"[a-z0-9áéíóúñ]{3,}", (texto or "").lower())]


def _es_captcha(page):
    try:
        url = (page.url or "").lower()
        if "sorry.google.com" in url or "/sorry/" in url:
            return True
        contenido = page.content().lower()
        marcadores = ("captcha-form", "g-recaptcha", "unusual traffic",
                      "tráfico inusual", "no es un robot", "not a robot",
                      "verify you are human", "demuestra que no eres un robot")
        return any(m in contenido for m in marcadores)
    except Exception:
        return False


def _esperar_resolucion(page, aviso):
    aviso("Google pidió un CAPTCHA. Abrí el navegador para que lo resuelvas; "
          "continúo solo en cuanto lo completes.")
    try:
        page.bring_to_front()
    except Exception:
        pass
    limite = time.monotonic() + ESPERA_CAPTCHA
    while time.monotonic() < limite:
        time.sleep(2.0)
        try:
            if not _es_captcha(page):
                aviso("CAPTCHA resuelto; continúo la investigación.")
                return True
        except Exception:
            continue
    return False


def _es_dominio_motor(dominio):
    d = (dominio or "").lower()
    if re.search(r"(^|\.)google\.[a-z]{2,}(\.[a-z]{2,})?$", d):
        return True
    if re.search(r"(^|\.)bing\.[a-z]{2,}(\.[a-z]{2,})?$", d):
        return True
    return any(x in d for x in (
        "googleusercontent.com", "gstatic.com", "googleapis.com",
        "googleadservices.com", "doubleclick.net", "msn.com",
        "microsoft.com", "live.com", "bingapis.com"))


def _url_real(href):
    """Desenvuelve el redirect del motor hacia la URL externa REAL.

    Bing usa /ck/a?u=a1<base64> y Google /url?q=<url>. Se devuelve el destino
    real; nunca se conserva la dirección de redirección del buscador.
    """
    href = href or ""
    try:
        parsed = urlparse(href)
        dominio = parsed.netloc.lower()
        qs = parse_qs(parsed.query)
        if "bing.com" in dominio and parsed.path.startswith("/ck/"):
            u = qs.get("u", [""])[0]
            if u.startswith("a1"):
                u = u[2:]
            if u:
                pad = "=" * (-len(u) % 4)
                destino = base64.urlsafe_b64decode(u + pad).decode("utf-8", "replace")
                if destino.startswith("http"):
                    return destino
        if re.search(r"(^|\.)google\.[a-z.]+$", dominio) and parsed.path == "/url":
            q = qs.get("q", [""])[0]
            if q.startswith("http"):
                return q
    except Exception:
        pass
    return href


def _enlaces_resultados(page, base, consulta):
    enlaces = []
    vistos = set()
    if base == "google":
        selectores = ["#rso a[href]", "#search a[href]", "#center_col a[href]"]
    else:
        selectores = ["#b_results li.b_algo a[href]", "#b_results a[href]"]
    anchors = []
    for sel in selectores:
        try:
            anchors = page.eval_on_selector_all(
                sel,
                "els => els.map(e => ({href: e.href, texto: (e.innerText || '').trim()}))")
            if anchors:
                break
        except Exception:
            continue
    if not anchors:
        try:
            anchors = page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => ({href: e.href, texto: (e.innerText || '').trim()}))")
        except Exception:
            anchors = []
    tokens = _tokens(consulta)
    for a in anchors:
        href = _url_real(a.get("href") or "")
        if not href.startswith("http"):
            continue
        try:
            dominio = urlparse(href).netloc.lower()
        except Exception:
            continue
        if not dominio:
            continue
        if any(b in dominio for b in DOMINIOS_BLOQUEADOS):
            continue
        if _es_dominio_motor(dominio):
            continue
        if href in vistos:
            continue
        vistos.add(href)
        titulo = a.get("texto") or ""
        texto_rank = (titulo + " " + href).lower()
        score = sum(1 for t in tokens if t in texto_rank)
        enlaces.append({"url": href, "titulo": titulo[:200], "score": score,
                        "dominio": dominio})
    enlaces.sort(key=lambda e: (-e["score"], e["dominio"]))
    diversidad = []
    dominios_usados = set()
    for e in enlaces:
        if e["dominio"] in dominios_usados and len(diversidad) >= 3:
            continue
        diversidad.append(e)
        dominios_usados.add(e["dominio"])
    return diversidad


def _extraer(html, url):
    if not html:
        return ""
    try:
        import trafilatura
        return trafilatura.extract(
            html, url=url, include_tables=True, include_comments=False,
            favor_recall=True) or ""
    except Exception:
        return ""


def _leer_pagina(context, url):
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(700)
        titulo = ""
        try:
            titulo = page.title() or ""
        except Exception:
            pass
        html = page.content()
        texto = _extraer(html, url)
        if len(texto) < 200:
            texto = re.sub(r"<[^>]+>", " ", html)
            texto = re.sub(r"\s+", " ", texto).strip()
        return {"url": url, "titulo": titulo[:200], "texto": texto[:MAX_CHARS_PAGINA]}
    except Exception:
        return {"url": url, "titulo": "", "texto": ""}
    finally:
        try:
            page.close()
        except Exception:
            pass


def _url_motor(motor, consulta):
    if motor == "google":
        return f"https://www.google.com/search?q={quote_plus(consulta)}&hl=es&num=20"
    return f"https://www.bing.com/search?q={quote_plus(consulta)}"


def _aceptar_consentimiento(page):
    selectores = (
        "button#L2AGLb",
        "button[aria-label='Aceptar todo']",
        "button[aria-label='Accept all']",
        "form[action*='consent'] button[type='submit']",
        "button:has-text('Acepto')",
        "button:has-text('Aceptar todo')",
        "button:has-text('Accept all')",
    )
    for sel in selectores:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=3000)
                page.wait_for_timeout(900)
                return True
        except Exception:
            continue
    return False


def _buscar(context, motor, consulta):
    url = _url_motor(motor, consulta)
    page = context.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(1200)
        if _aceptar_consentimiento(page):
            page.wait_for_timeout(900)
        return page
    except Exception:
        try:
            page.close()
        except Exception:
            pass
        return None


class _Contexto:
    def __init__(self, ctx, br=None):
        self.ctx = ctx
        self.br = br

    def new_page(self):
        return self.ctx.new_page()

    def close(self):
        try:
            self.ctx.close()
        except Exception:
            pass
        if self.br is not None:
            try:
                self.br.close()
            except Exception:
                pass


def _lanzar(pw, headless, intentos=3):
    perfil = _perfil()
    args = ["--disable-blink-features=AutomationControlled"]
    viewport = {"width": 1280, "height": 900}
    for i in range(intentos):
        try:
            ctx = pw.chromium.launch_persistent_context(
                perfil, headless=headless, user_agent=UA, locale="es-ES",
                viewport=viewport, args=args)
            return _Contexto(ctx)
        except Exception:
            time.sleep(1.0 + i)
    try:
        br = pw.chromium.launch(headless=headless, args=args)
        ctx = br.new_context(user_agent=UA, locale="es-ES", viewport=viewport)
        return _Contexto(ctx, br)
    except Exception:
        return None


def _cerrar_page(page):
    try:
        if page is not None:
            page.close()
    except Exception:
        pass


def _investigar_sync(consulta, profundidad, aviso):
    from playwright.sync_api import sync_playwright

    consulta = reformular(consulta)
    if not consulta:
        return "ERROR: falta la consulta a investigar."
    n_paginas = 2 if profundidad == "rapida" else 4
    fuentes = []
    motor_usado = "google"
    captcha_resuelto = False

    with sync_playwright() as pw:
        context = _lanzar(pw, headless=True)
        page = _buscar(context, "google", consulta) if context else None

        if page is not None and _es_captcha(page):
            _cerrar_page(page)
            page = None
            if context is not None:
                context.close()
            context = None
            time.sleep(1.5)
            context = _lanzar(pw, headless=False)
            if context is not None:
                page = _buscar(context, "google", consulta)
                if page is not None and _es_captcha(page):
                    captcha_resuelto = _esperar_resolucion(page, aviso)
                    if not captcha_resuelto:
                        _cerrar_page(page)
                        page = None
                elif page is not None:
                    captcha_resuelto = True
            if page is None:
                if context is None:
                    context = _lanzar(pw, headless=True)
                if context is not None:
                    page = _buscar(context, "bing", consulta)
                    motor_usado = "bing"
        elif page is None and context is not None:
            page = _buscar(context, "bing", consulta)
            motor_usado = "bing"

        if page is None:
            if context is not None:
                context.close()
            return _fallback_snippets(consulta)

        enlaces = _enlaces_resultados(page, motor_usado, consulta)
        _cerrar_page(page)

        if not enlaces and motor_usado == "google" and context is not None:
            page = _buscar(context, "bing", consulta)
            motor_usado = "bing"
            if page is not None:
                enlaces = _enlaces_resultados(page, "bing", consulta)
                _cerrar_page(page)

        if not enlaces:
            if context is not None:
                context.close()
            return _fallback_snippets(consulta)

        for e in enlaces[:n_paginas]:
            if context is None:
                break
            datos = _leer_pagina(context, e["url"])
            if datos.get("texto"):
                datos["titulo"] = datos["titulo"] or e["titulo"]
                fuentes.append(datos)

        if context is not None:
            context.close()

    if not fuentes:
        return _fallback_snippets(consulta)
    return _formatear(consulta, fuentes, motor_usado, captcha_resuelto)


def _formatear(consulta, fuentes, motor, captcha_resuelto):
    partes = [f"Investigación sobre «{consulta}» (motor: {motor})."]
    if captcha_resuelto:
        partes.append("El usuario resolvió un CAPTCHA de Google durante la búsqueda.")
    partes.append("Fuentes leídas (cita estas URL al responder):")
    restantes = MAX_CHARS_TOTAL
    for i, f in enumerate(fuentes, 1):
        bloque = (f"\n[{i}] {f['titulo'] or f['url']}\nURL: {f['url']}\n"
                  f"{f['texto']}")
        if len(bloque) > restantes:
            bloque = bloque[:max(0, restantes)]
        partes.append(bloque)
        restantes -= len(bloque)
        if restantes <= 0:
            break
    partes.append("\nSintetiza una respuesta clara en español citando las URL "
                  "anteriores; no inventes datos que no aparezcan en las fuentes.")
    return "\n".join(partes)


def _fallback_snippets(consulta):
    try:
        from services.web_search import obtener_contexto_factual
        contexto = obtener_contexto_factual(consulta)
        if contexto:
            return (f"Investigación (snippets, navegador no disponible) sobre "
                    f"«{consulta}»:\n{contexto}")
    except Exception:
        pass
    return (f"No pude completar la investigación de «{consulta}» con el navegador "
            f"ni con snippets. Revisa la conexión o inténtalo de nuevo.")


def _consultas_recientes(consulta, permitir_ingles):
    from datetime import datetime

    anio = datetime.now().year
    consultas = [
        (f"{consulta} noticias {anio}", "noticias recientes", "noticia"),
        (f"{consulta} noticias", "noticias", "noticia"),
        (f"{consulta} artículos recientes", "artículos recientes", "noticia"),
        (f"{consulta} novedades {anio}", "novedades", "noticia"),
        (f"{consulta} remake {anio}", "remake reciente", "noticia"),
        (f"{consulta} remake", "remake", "noticia"),
    ]
    if permitir_ingles:
        consultas += [
            (f"{consulta} news {anio}", "recent news (EN)", "noticia_en"),
            (f"{consulta} latest news", "latest news (EN)", "noticia_en"),
            (f"{consulta} remake news", "remake news (EN)", "noticia_en"),
        ]
    return consultas


def _consultas_tema_ingles(consulta):
    return [
        (f"{consulta} history development gameplay",
         "tema en inglés (EN)", "tema_en"),
    ]


def _formatear_profundo(resultado, consulta):
    from services.entidades import _normalizar as _norm

    fuentes = [f for f in (resultado.get("fuentes") or [])
               if f.get("url") and (f.get("fragmento") or f.get("contenido"))]
    if not fuentes:
        return ""
    canon = _norm(consulta)
    marcadores = ("desambiguaci", "master quest", "ura")
    if not any(m in canon for m in marcadores):
        filtradas = [
            f for f in fuentes
            if not any(m in _norm(f.get("titulo") or "") for m in marcadores)
        ]
        if filtradas:
            fuentes = filtradas

    def es_noticia(fuente):
        return str(fuente.get("categoria") or "").startswith("noticia")

    def orden(fuente):
        titulo = fuente.get("titulo") or ""
        exacta = 0 if _norm(titulo) == canon else 1
        return (1 if es_noticia(fuente) else 0, exacta,
                -float(fuente.get("score", 0)))

    fuentes.sort(key=orden)
    from urllib.parse import unquote

    vistos_titulo, vistos_url, unicas = set(), set(), []
    for fuente in fuentes:
        titulo = _norm(fuente.get("titulo") or "")
        titulo = re.sub(r"\bwikipedia\b.*$", "", titulo).strip(" -")
        url = unquote(fuente.get("url") or "").lower().rstrip("/")
        if (titulo and titulo in vistos_titulo) or (url and url in vistos_url):
            continue
        if titulo:
            vistos_titulo.add(titulo)
        if url:
            vistos_url.add(url)
        unicas.append(fuente)
    fuentes = unicas
    perfil_web = None
    try:
        from model.config_manager import cargar_configuracion
        from model.provider_config import api_disponible, obtener_config_api
        config = cargar_configuracion()
        rol = ("codigo" if config.get("modo_api_codigo")
               else "chat" if config.get("modo_api_chat") else None)
        if rol and config.get("api_para_investigacion"):
            candidato = obtener_config_api(rol)
            if api_disponible(candidato):
                perfil_web = candidato
    except Exception:
        perfil_web = None
    lineas = [f"Investigación sobre «{consulta}» (fuentes del tema y prensa reciente).",
              "Fuentes leídas (cita estas URL al responder):"]
    for i, fuente in enumerate(fuentes, 1):
        titulo = fuente.get("titulo") or fuente.get("url")
        texto = fuente.get("fragmento") or fuente.get("contenido") or ""
        if perfil_web:
            try:
                from services.web_summarizer import WebSummarizer
                resumen = WebSummarizer(
                    perfil_web, objetivo=consulta).extraer(
                        fuente.get("url") or "", texto=texto,
                        titulo=titulo or "")
                if resumen.extracto:
                    texto = resumen.extracto
            except Exception as exc:
                print(f"[WEB] extracto no disponible: {type(exc).__name__}")
        categoria = "noticia" if es_noticia(fuente) else "tema"
        lineas.append(f"\n[{i}] {titulo}\nURL: {fuente.get('url')}\n"
                      f"CATEGORIA: {categoria}\n{texto[:6000]}")
    lineas.append("\nSintetiza una respuesta clara en español citando las URL "
                  "anteriores; no inventes datos que no aparezcan en las fuentes.")
    return "\n".join(lineas)


def investigar(consulta, profundidad="completa", aviso_cb=None):
    from services.entidades import canonicalizar_tema

    consulta = (consulta or "").strip()
    if not consulta:
        return "ERROR: falta 'consulta' (qué investigar)."
    if profundidad not in ("completa", "rapida"):
        profundidad = "completa"
    aviso = aviso_cb or _avisar
    original = consulta
    consulta = canonicalizar_tema(consulta)
    if consulta != original:
        aviso(f"Título normalizado: «{consulta}».")
    try:
        from model.config_manager import cargar_configuracion
        config = cargar_configuracion()
        permitir_ingles = bool(config.get("modo_api_chat")
                               or config.get("modo_api_codigo"))
    except Exception:
        permitir_ingles = False
    try:
        from services.web_search import obtener_investigacion_profunda
        aviso("Buscando fuentes del tema y noticias recientes…")
        extras = _consultas_recientes(consulta, permitir_ingles)
        if permitir_ingles:
            extras += _consultas_tema_ingles(consulta)
        resultado = obtener_investigacion_profunda(
            consulta, max_fuentes=10 if profundidad == "completa" else 8,
            callback_progreso=aviso,
            consultas_extra=extras,
            permitir_ingles=permitir_ingles)
        if resultado.get("ok"):
            texto = _formatear_profundo(resultado, consulta)
            if texto:
                return texto
    except Exception as exc:
        aviso(f"La búsqueda profunda no está disponible: {type(exc).__name__}")
    try:
        import playwright  # noqa: F401
    except ImportError:
        return _fallback_snippets(consulta)
    try:
        with _lock:
            futuro = _ex.submit(_investigar_sync, consulta, profundidad, aviso)
            return futuro.result(timeout=ESPERA_CAPTCHA + 180)
    except Exception:
        return _fallback_snippets(consulta)
