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
import json
import os
import random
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

    @property
    def pages(self):
        return list(self.ctx.pages)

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

        if page is not None and motor_usado == "google":
            page.wait_for_timeout(1200)
            resumen_ia = _leer_texto_ia_estable(page)
            pagina_ia = page
            if len(resumen_ia) < 120:
                pagina_ia = _abrir_modo_ia(page, context)
                resumen_ia = _leer_texto_ia_estable(pagina_ia)
            if len(resumen_ia) >= 120:
                aviso("Google devolvio un resumen de IA; se usara como fuente.")
                time.sleep(random.uniform(1.4, 3.2))
                fuentes.append({
                    "url": f"https://www.google.com/search?q={quote_plus(consulta)}",
                    "titulo": "Google IA",
                    "texto": resumen_ia,
                })
            if pagina_ia is not page:
                _cerrar_page(pagina_ia)
        enlaces = _enlaces_resultados(page, motor_usado, consulta)
        _cerrar_page(page)

        if not enlaces and motor_usado == "google" and context is not None:
            page = _buscar(context, "bing", consulta)
            motor_usado = "bing"
            if page is not None:
                enlaces = _enlaces_resultados(page, "bing", consulta)
                _cerrar_page(page)

        if not enlaces:
            if fuentes:
                if context is not None:
                    context.close()
                return _formatear(consulta, fuentes, motor_usado, captcha_resuelto)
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
        (f"{consulta} noticias recientes", "noticias recientes", "noticia"),
        (f"{consulta} noticias últimas 2 semanas", "noticias de las últimas 2 semanas",
         "noticia"),
        (f"{consulta} noticias {anio}", "noticias del año", "noticia"),
    ]
    if permitir_ingles:
        consultas += [
            (f"{consulta} latest news", "latest news (EN)", "noticia_en"),
            (f"{consulta} news last two weeks", "news last two weeks (EN)",
             "noticia_en"),
        ]
    return consultas


def _consultas_tema_ingles(consulta):
    return [
        (f"{consulta} history development gameplay",
         "tema en inglés (EN)", "tema_en"),
    ]


def _cliente_rapido():
    try:
        from model.provider_config import api_disponible, obtener_config_api
        from services.api_client import ClienteAPIOnline
        for rol in ("chat", "codigo"):
            perfil = obtener_config_api(rol)
            if not api_disponible(perfil):
                continue
            modelo = perfil.get("modelo_chat") or perfil.get("modelo_codigo")
            if not modelo:
                continue
            return ClienteAPIOnline(
                api_key=perfil.get("api_key", ""),
                base_url=perfil.get("base_url", ""), modelo=modelo,
                temperature=0.0, max_tokens=500, timeout=35,
                token_param=perfil.get("token_param", "max_tokens"),
                context_window=int(perfil.get("context_window") or 32768),
                rol=rol)
    except Exception:
        pass
    return None


def _planificar_investigacion(consulta, instruccion):
    """Plan corto: tema, consultas y si hace falta actualidad."""
    base = {"tema": str(consulta or "").strip(), "consultas": [],
            "necesita_actualidad": False, "fuentes_recomendadas": []}
    cliente = _cliente_rapido()
    if cliente is None:
        return base
    prompt = (
        "Planifica una investigaci?n web. Devuelve SOLO JSON v?lido con: "
        '{"tema":"tema central en una frase nominal breve",'
        '"consultas":["consulta tecnica 1","consulta tecnica 2","consulta tecnica 3"],'
        '"necesita_actualidad":false,'
        '"fuentes_recomendadas":["dominio oficial o fuente fiable"]}. '
        "Elimina de 'tema' las instrucciones de entrega, el formato PDF, el "
        "escritorio, el nombre del usuario, el n?mero de control y cualquier "
        "petici?n de portada. No copies el mensaje completo. Las consultas deben "
        "ser espec?ficas y ?tiles para responder la petici?n. Marca "
        "necesita_actualidad solo si el usuario pide noticias, cambios recientes "
        "o datos actuales. No inventes fuentes.\n\n"
        f"Petici?n del usuario:\n{str(instruccion or consulta)[:2500]}"
    )
    try:
        respuesta = cliente.invoke([{"role": "user", "content": prompt}])
        texto = str(getattr(respuesta, "content", respuesta) or "")
        match = re.search(r"\{.*\}", texto, re.DOTALL)
        if not match:
            return base
        datos = json.loads(match.group())
        tema = str(datos.get("tema") or "").strip()
        consultas = [str(q).strip() for q in (datos.get("consultas") or [])
                     if str(q).strip()][:5]
        fuentes = [str(d).strip() for d in (datos.get("fuentes_recomendadas") or [])
                   if str(d).strip()][:5]
        return {
            "tema": tema or base["tema"],
            "consultas": consultas,
            "necesita_actualidad": bool(datos.get("necesita_actualidad")),
            "fuentes_recomendadas": fuentes,
        }
    except Exception:
        return base


def _agregar_resumen_google(resultado, consulta, resumen):
    if not isinstance(resultado, dict) or not resumen:
        return resultado
    fuentes = resultado.setdefault("fuentes", [])
    url = f"https://www.google.com/search?q={quote_plus(consulta)}"
    fuente = {
        "titulo": f"Google IA: {consulta}"[:200],
        "url": url, "dominio": "google.com",
        "fragmento": resumen, "contenido": resumen,
        "tipo": "google_ai", "categoria": "tema", "score": 3.0,
    }
    if not any(f.get("tipo") == "google_ai" for f in fuentes if isinstance(f, dict)):
        fuentes.insert(0, fuente)
    resultado["ok"] = True
    return resultado


def _consultas_solicitadas(consulta, instruccion):
    texto = re.sub(r"\s+", " ", str(instruccion or "").lower())
    salida = []
    for clave, patron, etiqueta, _cobertura in _PEDIDOS_TEMA:
        if not re.search(patron, texto):
            continue
        if clave == "carreras":
            salida.append((f"{consulta} carreras", "carreras", "tema"))
            salida.append((f"{consulta} oferta educativa", "oferta educativa", "tema"))
            salida.append((f"{consulta} licenciaturas ingenierías", "licenciaturas e ingenierías", "tema"))
        else:
            salida.append((f"{consulta} {etiqueta}", etiqueta, "tema"))
    return salida


_PEDIDOS_TEMA = (
    ("carreras", r"\bcarreras?\b|\boferta\s+educativa\b", "carreras ofrecidas",
     r"\bcarreras?\b|\bingenier|\blicenciatura|\bposgrado|\bmaestria|"
     r"\bdoctorado|\boferta\s+educativa"),
    ("historia", r"\bhistoria\b", "historia",
     r"\bhistoria|\bfundacion|\bfundado|\borigen|\bcreado"),
    ("instalaciones", r"\binstalaciones\b", "instalaciones",
     r"\binstalacion|\blaboratorio|\bcampus|\bedificio|\baulas?\b"),
    ("servicios", r"\bservicios\b", "servicios",
     r"\bservicios?\b|\bbiblioteca|\bdeporte|\bcomedor|\bresidencia"),
    ("misión y visión", r"\bmision\b|\bvision\b", "misión y visión",
     r"\bmision|\bvision"),
    ("contacto", r"\bcontacto\b|\bubicacion\b", "contacto y ubicación",
     r"\bcontacto|\bdireccion|\btelefono|\bubicacion|\bdomicilio"),
)


def _temas_solicitados(instruccion):
    texto = re.sub(r"\s+", " ", str(instruccion or "").lower())
    return [
        (clave, etiqueta, cobertura)
        for clave, patron, etiqueta, cobertura in _PEDIDOS_TEMA
        if re.search(patron, texto)
    ]


def _texto_resumen_ia(page):
    try:
        return page.evaluate("""
            () => {
              const etiquetas = [
                "Visión general creada por IA", "Visión general de IA",
                "Visión general", "AI Overview", "Vista general de IA",
                "Vista general creada con IA",
                "Descripción general creada con IA",
                "Descripción general de IA", "Resumen de IA"
              ];
              const nodos = Array.from(document.querySelectorAll('div, section, main'));
              const candidatos = nodos.map(n => ({
                nodo: n, texto: (n.innerText || '').trim()
              })).filter(x => x.texto.length > 80 && x.texto.length < 20000 &&
                etiquetas.some(e => x.texto.toLowerCase().includes(e.toLowerCase())))
                .sort((a, b) => a.texto.length - b.texto.length);
              if (!candidatos.length) {
                const directo = document.querySelector(
                  "div[data-attrid*='AIOverview'], div[aria-label*='AI Overview'], " +
                  "div[aria-label*='Vista general'], [data-test-id*='ai-mode']");
                return directo ? (directo.innerText || '').trim() : '';
              }
              let texto = candidatos[0].texto;
              for (const etiqueta of etiquetas) {
                const i = texto.toLowerCase().indexOf(etiqueta.toLowerCase());
                if (i >= 0) {
                  texto = texto.slice(i + etiqueta.length).trim();
                  break;
                }
              }
              return texto;
            }
        """) or ""
    except Exception:
        return ""


def _expandir_resumen_ia(page):
    try:
        page.evaluate("""
            () => {
              const labels = ["mostrar m\u00e1s", "mostrar mas", "show more"];
              const els = Array.from(document.querySelectorAll("button, a, [role='button']"));
              for (const el of els) {
                const t = ((el.innerText || el.getAttribute('aria-label') || '')
                  .trim().toLowerCase());
                if (labels.some(l => t === l || t.includes(l))) {
                  el.click();
                  return true;
                }
              }
              return false;
            }
        """)
    except Exception:
        pass


def _leer_texto_ia_estable(page, timeout=12.0):
    fin = time.monotonic() + timeout
    ultimo = ""
    iguales = 0
    while time.monotonic() < fin:
        texto = _texto_resumen_ia(page)
        _expandir_resumen_ia(page)
        if len(texto) >= 120 and texto == ultimo:
            iguales += 1
            if iguales >= 2:
                return texto
        else:
            iguales = 0
        ultimo = texto
        page.wait_for_timeout(int(random.uniform(450, 900)))
    return ultimo if len(ultimo) >= 120 else ""


def _abrir_modo_ia(page, context):
    antes = set(context.pages)
    try:
        click = page.evaluate("""
            () => {
              const labels = ["modo ia", "ai mode", "vista general de ia",
                              "vista general creada con ia"];
              const els = Array.from(document.querySelectorAll(
                "a, button, [role='button'], [role='tab']"));
              for (const el of els) {
                const t = ((el.innerText || el.getAttribute('aria-label') || '')
                  .trim().toLowerCase());
                if (labels.some(l => t === l || t.includes(l))) {
                  el.click();
                  return true;
                }
              }
              return false;
            }
        """)
        if not click:
            return page
        page.wait_for_timeout(int(random.uniform(1200, 2300)))
        nuevas = [p for p in context.pages if p not in antes]
        return nuevas[-1] if nuevas else page
    except Exception:
        return page


def buscar_resumen_google(consulta, aviso=None):
    """Lee Google AI Overview o entra en Modo IA si el bloque no aparece."""
    consulta = str(consulta or "").strip()
    if not consulta:
        return ""
    avisar = aviso or _avisar
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ""
    with sync_playwright() as pw:
        context = _lanzar(pw, headless=True)
        if context is None:
            return ""
        page = _buscar(context, "google", consulta)
        if page is None:
            context.close()
            return ""
        extra = None
        try:
            if _es_captcha(page):
                _cerrar_page(page)
                context.close()
                time.sleep(1.0)
                context = _lanzar(pw, headless=False)
                if context is None:
                    return ""
                page = _buscar(context, "google", consulta)
                if page is not None and _es_captcha(page):
                    if not _esperar_resolucion(page, avisar):
                        return ""
            elif page is None:
                return ""
            page.wait_for_timeout(1600)
            resumen = _leer_texto_ia_estable(page)
            if len(resumen) < 120:
                nueva = _abrir_modo_ia(page, context)
                if nueva is not page:
                    extra = nueva
                resumen = _leer_texto_ia_estable(nueva)
            resumen = re.sub(r"\n{3,}", "\n\n", str(resumen or "")).strip()
            if len(resumen) >= 120:
                avisar("Google devolvio un resumen de IA; se usara como fuente principal.")
                time.sleep(random.uniform(1.4, 3.2))
                return resumen
            return ""
        except Exception as exc:
            print(f"[INVESTIGACION] Resumen de Google no disponible: {type(exc).__name__}")
            return ""
        finally:
            _cerrar_page(extra)
            _cerrar_page(page)
            context.close()


def _texto_fuentes_resultado(resultado):
    partes = []
    for fuente in (resultado or {}).get("fuentes") or []:
        if not isinstance(fuente, dict):
            continue
        partes.append(str(fuente.get("titulo") or ""))
        partes.append(str(fuente.get("contenido") or fuente.get("fragmento") or ""))
    return "\n".join(partes)


def _tema_esta_cubierto(clave, cobertura, texto):
    if clave == "carreras":
        return len(_programas_mencionados(texto)) >= 4
    coincidencias = re.findall(cobertura, texto)
    return len(coincidencias) >= 1


def _programas_mencionados(texto):
    from services.entidades import _normalizar as _norm
    texto = re.sub(r"-\s*\n\s*", "", str(texto or ""))
    genericas = {
        "la", "el", "los", "las", "en", "de", "del", "que", "y", "e",
        "para", "con", "por", "programa", "programas", "esta", "este",
        "una", "un", "superior", "tecnologica", "tecnologico", "modalidad",
        "nivel", "educativa", "educacion", "acreditacion", "cacei",
        "mencionado", "mencionada", "informacion", "fuente",
    }
    programas = set()
    patron = re.compile(
        r"\b(?:ingenier[ií]a|licenciatura)\b\s*(?:en\s+)?", re.I)
    for m in patron.finditer(texto):
        resto = re.split(r"[,;.:\n()]", texto[m.end():], maxsplit=1)[0]
        palabras = []
        for palabra in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", resto):
            if palabra.casefold() in genericas:
                break
            palabras.append(palabra)
            if len(palabras) >= 2:
                break
        if palabras:
            programas.add(_norm(" ".join(palabras)))
    return programas


def _completar_con_google_ai(resultado, consulta, instruccion, aviso=None):
    """Si falta un tema pedido, consulta el resumen de IA de Google y lo añade."""
    if not isinstance(resultado, dict) or not resultado.get("ok"):
        return
    temas = _temas_solicitados(instruccion)
    if not temas:
        return
    from services.entidades import _normalizar as _norm
    texto_actual = _norm(_texto_fuentes_resultado(resultado))
    faltantes = [
        (clave, etiqueta)
        for clave, etiqueta, cobertura in temas
        if not _tema_esta_cubierto(clave, cobertura, texto_actual)
    ]
    if not faltantes:
        return
    avisar = aviso or _avisar
    fuentes = resultado.setdefault("fuentes", [])
    for clave, etiqueta in faltantes:
        consulta_ai = f"{consulta} {etiqueta}"
        avisar(f"Falta información sobre {etiqueta}; consultando el resumen de Google…")
        resumen = buscar_resumen_google(consulta_ai, avisar)
        if not resumen:
            continue
        url = f"https://www.google.com/search?q={quote_plus(consulta_ai)}"
        fuentes.append({
            "titulo": f"Resumen de Google IA: {etiqueta}",
            "url": url,
            "dominio": "google.com",
            "fragmento": resumen,
            "tipo": "google_ai",
            "categoria": "tema",
            "score": 1.5,
        })
        avisar(f"Resumen de Google añadido para {etiqueta}.")
        texto_actual = _norm(_texto_fuentes_resultado(resultado))


def _formatear_profundo(resultado, consulta, instruccion=""):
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
    if instruccion:
        lineas.append("Petición exacta del usuario:\n" + str(instruccion)[:2000])
    lineas.append(
        "REGLAS DE SELECCIÓN: usa solo fuentes que correspondan exactamente al "
        "tema, institución, ciudad o persona solicitada. Descarta homónimos, "
        "otras sedes y páginas genéricas. Las noticias de las últimas dos "
        "semanas son opcionales: en temas físicos, técnicos, científicos o "
        "legales úsalas solo si aportan un cambio importante; no rellenes con "
        "ellas. Respeta la estructura que pidió el usuario.")
    for i, fuente in enumerate(fuentes, 1):
        titulo = fuente.get("titulo") or fuente.get("url")
        texto = (fuente.get("contenido") or fuente.get("fragmento") or "")
        if perfil_web:
            clave_tema = _norm(f"{titulo} {texto[:8000]}")
            conservar_lista = any(
                marca in clave_tema for marca in
                ("carrera", "oferta educativa", "plan de estudios",
                 "nivel licenciatura", "ingenieria"))
            if not conservar_lista:
                try:
                    from services.web_summarizer import WebSummarizer
                    resumen = WebSummarizer(
                        perfil_web, objetivo=consulta).extraer(
                            fuente.get("url") or "", texto=texto,
                            titulo=titulo or "", forzar=len(texto) > 1500)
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


def investigar(consulta, profundidad="completa", aviso_cb=None, instruccion="", *, contrastar=False, enlaces=()):
    from services.entidades import canonicalizar_tema

    consulta = (consulta or "").strip()
    if not consulta:
        return "ERROR: falta 'consulta' (qu? investigar)."
    if profundidad not in ("completa", "rapida"):
        profundidad = "completa"
    aviso = aviso_cb or _avisar

    plan = _planificar_investigacion(consulta, instruccion)
    tema_plan = plan.get("tema") or consulta
    if tema_plan != consulta:
        aviso(f"Tema de b?squeda: ?{tema_plan}?.")
    consulta_busqueda = canonicalizar_tema(tema_plan)
    if consulta_busqueda != tema_plan:
        aviso(f"Tema normalizado: ?{consulta_busqueda}?.")
    consulta = consulta_busqueda or tema_plan

    from services.web_summarizer import comenzar_investigacion
    comenzar_investigacion(consulta)

    try:
        from model.config_manager import cargar_configuracion
        config = cargar_configuracion()
        permitir_ingles = bool(config.get("modo_api_chat")
                               or config.get("modo_api_codigo"))
    except Exception:
        permitir_ingles = False

    aviso("Consultando Google IA / Modo IA.")
    resumen_google = buscar_resumen_google(consulta, aviso)
    consultas_plan = []
    for q in plan.get("consultas") or []:
        q = str(q).strip()
        if q and q != consulta and all(q != x for x, _, _ in consultas_plan):
            consultas_plan.append((q, "consulta planificada", "tema"))

    if not resumen_google and consultas_plan:
        alternativa = consultas_plan[0][0]
        aviso("Google IA no devolvio texto; reintentando con otra formulacion.")
        resumen_google = buscar_resumen_google(alternativa, aviso)
    if resumen_google and len(resumen_google) >= 800 and not contrastar:
        resultado = {"ok": True, "fuentes": []}
        _agregar_resumen_google(resultado, consulta, resumen_google)
        texto = _formatear_profundo(resultado, consulta, instruccion)
        if texto:
            aviso("Usando la respuesta completa de Google IA como base.")
            return texto
    extras = list(consultas_plan)
    for item in _consultas_solicitadas(consulta, instruccion):
        if item[0] not in {q for q, _, _ in extras}:
            extras.append(item)
    if plan.get("necesita_actualidad"):
        extras += _consultas_recientes(consulta, permitir_ingles)

    resultado = {}
    try:
        from services.web_search import obtener_investigacion_profunda
        aviso("Buscando fuentes adicionales.")
        resultado = obtener_investigacion_profunda(
            consulta, max_fuentes=8 if profundidad == "completa" else 6,
            callback_progreso=aviso,
            consultas_extra=extras,
            permitir_ingles=permitir_ingles,
            **({"enlaces": enlaces} if enlaces else {}))
        _agregar_resumen_google(resultado, consulta, resumen_google)
        if resultado.get("ok"):
            _completar_con_google_ai(resultado, consulta, instruccion, aviso)
            texto = _formatear_profundo(resultado, consulta, instruccion)
            if texto:
                return texto
    except Exception as exc:
        aviso(f"La b?squeda profunda no est? disponible: {type(exc).__name__}")

    # Si Gemini/Modo IA dio una respuesta, no la tiramos aunque falle el resto.
    if resumen_google:
        resultado = _agregar_resumen_google(resultado, consulta, resumen_google)
        texto = _formatear_profundo(resultado, consulta, instruccion)
        if texto:
            return texto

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
