"""Pipeline de búsqueda: planificación -> candidatos -> fragmentos -> rerank.

La parte pesada (motores, caché y descarga) vive en ``web_providers``,
``cache``, ``fetcher`` y ``rank``. Aquí se orquesta:

- ``planear``: reescritura de la consulta con el LLM del asistente si está
  disponible (llamada corta, sin herramientas, con timeout) o con un fallback
  mínimo por regex.
- ``construir_contexto``: convierte candidatos (snippets de los motores) en un
  contexto con fragmentos de las páginas descargadas, rerankeados híbridamente.
  SIEMPRE conserva el snippet del motor para cada fuente (respaldo si la
  descarga falla o es pobre).
"""

from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from . import rank

TIMEOUT_REESCRITURA = 3.0
MAX_PAGINAS_DESCARGA = 3
MAX_CHARS_CONTEXTO = 1500
DEADLINE_RAPIDO = 6.0

# Palabras funcionales: no cuentan como términos de contenido para medir
# relevancia de un fragmento.
_STOPWORDS = {
    "para", "con", "del", "de", "la", "el", "los", "las", "un", "una", "unos",
    "unas", "y", "o", "al", "a", "en", "que", "es", "son", "como", "cual",
    "cuales", "quien", "quienes", "sobre", "acerca", "por", "favor", "porfa",
    "quiero", "necesito", "dame", "busca", "buscar", "dime", "cuentame",
    "cuanto", "cuantos", "cuanta", "cuantas", "cual", "donde", "cuando", "the",
    "of", "and", "or", "to", "in", "is", "are", "was", "were",
}
_MAPA_ACENTOS = str.maketrans("áéíóúüñ", "aeiouun")

# Marcas típicas de bibliografía/referencias de Wikipedia y similares: no
# aportan a la respuesta y antes acaparaban el contexto.
_PATRONES_RUIDO = (
    "consultado el", "archivado desde", "recuperado el", "isbn ", "doi:",
    "pmid", "↑", "en inglés).", "fifa.com", "baltimoresun",
)

PROMPT_REESCRITURA = (
    "Eres el planificador de búsqueda de un asistente. Dada la pregunta del "
    "usuario (puede venir de voz, con muletillas), responde SOLO un JSON:\n"
    '{"queries": ["1 a 3 consultas web óptimas"], '
    '"intent": "hecho|noticia|precio|howto|receta|persona|local|otro", '
    '"frescura": "d|w|m|y|null"}\n'
    "Pregunta: "
)


def _dominio(url: str) -> str:
    try:
        return urlsplit(url or "").netloc.lower().replace("www.", "")
    except Exception:
        return ""


def _es_ruido(texto: str) -> bool:
    t = (texto or "").lower()
    coincidencias = sum(1 for p in _PATRONES_RUIDO if p in t)
    return coincidencias >= 2


def _tokens(texto: str) -> list:
    base = (texto or "").lower().translate(_MAPA_ACENTOS)
    return re.findall(r"[a-z0-9]+", base)


def _terminos_contenido(texto: str) -> set:
    # len >= 4: descarta siglas cortas y ruido; los términos de 1-3 letras
    # (y, zzz, ...) no sirven para medir relevancia.
    return {t for t in _tokens(texto) if len(t) >= 4 and t not in _STOPWORDS}


def _fragmento_relevante(texto: str, terminos: set, necesario: int) -> bool:
    if not terminos:
        return True
    presentes = set(_tokens(texto))
    return sum(1 for t in terminos if t in presentes) >= necesario


_VOCALES = set("aeiou")


def _token_gibberish(t: str) -> bool:
    """True si el token parece un mash de teclado (sin vocales o 5+ consonantes)."""
    if len(t) < 4 or t.isdigit():
        return False
    if not any(c in _VOCALES for c in t):
        return True
    corrida = max_corrida = 0
    for c in t:
        if c in _VOCALES:
            corrida = 0
        else:
            corrida += 1
            max_corrida = max(max_corrida, corrida)
    return max_corrida >= 5


def _consulta_es_gibberish(terminos: set) -> bool:
    """True si la mayoría de los términos parecen tecleo sin sentido."""
    alfabeticos = [t for t in terminos if t.isalpha()]
    if not alfabeticos:
        return False
    malos = sum(1 for t in alfabeticos if _token_gibberish(t))
    return malos * 2 >= len(alfabeticos)


def _llamar_llm(llm_fn, prompt: str, timeout: float = TIMEOUT_REESCRITURA) -> str:
    """Llamada corta y aislada al LLM. Sin streaming/herramientas. Con timeout."""
    if llm_fn is None:
        return ""
    caja = {}

    def _run():
        try:
            caja["t"] = llm_fn(prompt)
        except Exception:
            caja["t"] = ""

    hilo = threading.Thread(target=_run, daemon=True)
    hilo.start()
    hilo.join(timeout)
    return caja.get("t", "") or ""


def planear(consulta: str, llm_fn=None) -> dict:
    """Devuelve ``{queries, intent, frescura}``. Nunca lanza."""
    if llm_fn is not None:
        try:
            bruto = _llamar_llm(llm_fn, PROMPT_REESCRITURA + consulta,
                                timeout=TIMEOUT_REESCRITURA)
            match = re.search(r"\{.*\}", bruto or "", re.S)
            if match:
                plan = json.loads(match.group(0))
                if plan.get("queries"):
                    plan.setdefault("intent", "otro")
                    plan.setdefault("frescura", None)
                    return plan
        except Exception:
            pass

    limpio = re.sub(r"[¿?¡!]+", " ", consulta or "")
    limpio = re.sub(
        r"\b(oye|zerai|dime|por favor|porfa|búscame|busca|dame|cuéntame)\b",
        " ", limpio, flags=re.IGNORECASE,
    )
    limpio = re.sub(r"\s+", " ", limpio).strip(" ,.;:")
    return {
        "queries": [(limpio or (consulta or "").strip())],
        "intent": "otro",
        "frescura": None,
    }


def _descargar_varios(urls: list, timeout: float = 5.0,
                      deadline: float | None = None,
                      permitir_js: bool = False) -> list:
    """Descarga en paralelo. Devuelve ``[(url, texto|None), ...]``.

    Respeta ``deadline`` (``time.monotonic()``): si se agota, no arranca.
    ``permitir_js`` se desactiva por defecto: el render de Playwright es
    serializado y caro, y no cabe en el presupuesto del modo rápido.
    """
    if not urls:
        return []
    if deadline is not None:
        restante = deadline - time.monotonic()
        if restante <= 0.5:
            return []
        timeout = min(timeout, restante)
    from . import fetcher
    salida = []
    with ThreadPoolExecutor(max_workers=min(MAX_PAGINAS_DESCARGA, len(urls))) as pool:
        futuros = {pool.submit(fetcher.descargar, u, timeout, permitir_js): u
                   for u in urls}
        for fut, url in futuros.items():
            try:
                salida.append((url, fut.result(timeout=timeout + 2)))
            except Exception:
                salida.append((url, None))
    return salida


def construir_contexto(termino: str, candidatos: list, max_fuentes: int = 5,
                       permitir_descarga: bool = True, max_paginas: int = MAX_PAGINAS_DESCARGA,
                       deadline: float | None = None) -> dict:
    """Contexto con fragmentos rerankeados. Devuelve ``{ok, contexto, fuentes}``.

    ``ok=False`` si no hay evidencia suficiente: ningún fragmento final contiene
    al menos la mitad de los términos de contenido de la consulta.
    """
    t0 = time.perf_counter()
    tiempos = {}
    candidatos = [c for c in (candidatos or []) if c.get("url")]
    if not candidatos:
        return {"ok": False, "contexto": "", "fuentes": [], "tiempos": tiempos}

    terminos = _terminos_contenido(termino)
    if _consulta_es_gibberish(terminos):
        print(f"[BÚSQUEDA t] consulta sin sentido {termino!r}; sin evidencia.")
        return {"ok": False, "contexto": "", "fuentes": [], "tiempos": tiempos}

    fragmentos = []
    urls = []
    for c in candidatos[:max_fuentes]:
        url = c.get("url")
        if url:
            urls.append(url)
        snippet = (c.get("snippet") or "").strip()
        if snippet and not _es_ruido(snippet):
            fragmentos.append({
                "texto": snippet,
                "url": url,
                "titulo": (c.get("titulo") or "").strip(),
                "dominio": _dominio(url),
                "tipo": "snippet",
            })

    # Descarga de páginas completas: da contexto tipo Perplexity. Se omite con
    # un solo candidato (basta el snippet y evita descargas inútiles).
    if permitir_descarga and len(candidatos) >= 2:
        objetivos = urls[:max_paginas]
        for url, texto in _descargar_varios(objetivos, timeout=3.0,
                                            deadline=deadline):
            if not texto:
                continue
            for trozo in rank.trocear(texto):
                if _es_ruido(trozo):
                    continue
                fragmentos.append({
                    "texto": trozo,
                    "url": url,
                    "titulo": "",
                    "dominio": _dominio(url),
                    "tipo": "pagina",
                })
    tiempos["descargar"] = round((time.perf_counter() - t0) * 1000)

    if not fragmentos:
        return {"ok": False, "contexto": "", "fuentes": urls, "tiempos": tiempos}

    t_rank = time.perf_counter()
    try:
        top = rank.rankear(termino, fragmentos, k=max_fuentes)
    except Exception:
        top = fragmentos[:max_fuentes]
    tiempos["rankear"] = round((time.perf_counter() - t_rank) * 1000)

    # Prioriza fuentes no-wikipedia cuando existen: los artículos de Wikipedia
    # traen fragmentos bibliográficos fuera de tema (p. ej. "Kimbra" para GOTY).
    no_wiki = [f for f in top if "wikipedia.org" not in (f.get("dominio") or "")]
    if no_wiki:
        top = no_wiki

    # Umbral de relevancia: al menos la mitad de los términos de contenido deben
    # aparecer en algún fragmento final; si no, no hay evidencia (evita tomar
    # basura de Urban Dictionary como respuesta).
    # Umbral de relevancia: la MAYORÍA ESTRICTA de los términos de contenido deben
    # aparecer en algún fragmento final; si no, no hay evidencia (evita tomar
    # resultados de un apellido común o basura de Urban Dictionary como respuesta).
    terminos = _terminos_contenido(termino)
    necesario = (len(terminos) // 2 + 1) if terminos else 0
    relevantes = [f for f in top if _fragmento_relevante(
        f.get("texto", ""), terminos, necesario)]
    tiempos["total"] = round((time.perf_counter() - t0) * 1000)
    if terminos and not relevantes:
        print(f"[BÚSQUEDA t] sin evidencia relevante para {termino!r} "
              f"(términos={sorted(terminos)}); tiempos={tiempos}")
        return {"ok": False, "contexto": "", "fuentes": urls, "tiempos": tiempos}

    lineas = []
    total = 0
    for i, frag in enumerate(relevantes or top):
        prefijo = frag.get("dominio") or str(i + 1)
        titulo = frag.get("titulo") or ""
        texto = (frag.get("texto") or "").strip()
        if not texto:
            continue
        linea = (f"[{prefijo}] {titulo}: {texto}" if titulo
                 else f"[{prefijo}] {texto}")
        if total + len(linea) > MAX_CHARS_CONTEXTO:
            linea = linea[: max(0, MAX_CHARS_CONTEXTO - total)].rstrip()
        if linea:
            lineas.append(linea)
            total += len(linea)
        if total >= MAX_CHARS_CONTEXTO:
            break

    return {
        "ok": bool(lineas),
        "contexto": "\n".join(lineas),
        "fuentes": list(dict.fromkeys(urls)),
        "tiempos": tiempos,
    }
