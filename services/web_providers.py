"""Cadena de proveedores de búsqueda con fallback y degradación total.

SearXNG (Docker) → Brave/Tavily (solo si hay key) → DuckDuckGo (ddgs) →
Wikipedia REST (es). Carrera en paralelo, dedupe por URL normalizada, orden
por prioridad, caché TTL y registro en log. Nunca lanza: devuelve [].
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from model.constantes import obtener_config_busqueda

TIMEOUT_PROVIDER = 6.0
CACHE_TTL_SEGUNDOS = 3600
_UA = "ZeraiME/1.0 (+https://github.com; asistente local) requests"

# Proveedores que, al devolver resultados relevantes, permiten cortar la carrera.
_PROVIDERS_PRIMARIOS = ("searxng", "ddgs")


# ------------------------------------------------------------- normalización

def normalizar_url(url: str) -> str:
    u = (url or "").strip().lower()
    if not u:
        return ""
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = u.split("#", 1)[0]
    u = re.sub(r"[?&](utm_[^&]+|fbclid=[^&]+|gclid=[^&]+)", "", u)
    u = u.rstrip("/")
    u = re.sub(r"/+", "/", u)
    return u


# ------------------------------------------------------------------ base

class ProveedorBusqueda:
    nombre = "base"
    prioridad = 0

    def disponible(self) -> bool:
        return False

    def buscar(self, termino: str, max_res: int) -> list:
        return []


# --------------------------------------------------------------- proveedores

class SearXNGProvider(ProveedorBusqueda):
    nombre = "searxng"
    prioridad = 90

    def __init__(self, url: str):
        self.url = (url or "").rstrip("/")

    def disponible(self) -> bool:
        return bool(self.url)

    def _pedir(self, termino: str, max_res: int, idioma) -> list:
        params = {"q": termino, "format": "json", "categories": "general",
                  "pageno": 1, "safesearch": 0}
        if idioma:
            params["language"] = idioma
        resp = requests.get(
            f"{self.url}/search", params=params,
            headers={"User-Agent": _UA, "Accept": "application/json",
                     "X-Forwarded-For": "127.0.0.1"},
            timeout=8,
        )
        if resp.status_code in (403, 429):
            raise RuntimeError(f"SearXNG {resp.status_code}")
        resp.raise_for_status()
        datos = resp.json()

        no_resp = datos.get("unresponsive_engines") or []
        if no_resp:
            nombres = ", ".join(str(e[0]) if isinstance(e, (list, tuple))
                                else str(e) for e in no_resp[:6])
            print(f"[SEARCH] searxng ignora motores: {nombres}")

        salida = []
        for r in (datos.get("results") or [])[:max_res]:
            titulo = (r.get("title") or "").strip()
            url = (r.get("url") or "").strip()
            snippet = (r.get("content") or "").strip()
            if url:
                salida.append({"titulo": titulo, "url": url, "snippet": snippet})
        return salida

    def buscar(self, termino: str, max_res: int) -> list:
        salida = self._pedir(termino, max_res, idioma="es")
        if salida:
            return salida
        # Sin resultados en español: segunda pasada sin filtro de idioma.
        print("[SEARCH] searxng sin resultados en español, reintentando sin idioma")
        return self._pedir(termino, max_res, idioma=None)


class BraveProvider(ProveedorBusqueda):
    nombre = "brave"
    prioridad = 80

    def __init__(self, api_key: str):
        self.api_key = (api_key or "").strip()

    def disponible(self) -> bool:
        return bool(self.api_key)

    def buscar(self, termino: str, max_res: int) -> list:
        resp = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": self.api_key,
                     "Accept": "application/json"},
            params={"q": termino, "count": max_res, "country": "mx",
                    "search_lang": "es"},
            timeout=TIMEOUT_PROVIDER,
        )
        resp.raise_for_status()
        salida = []
        for r in (resp.json().get("web", {}).get("results") or [])[:max_res]:
            salida.append({
                "titulo": (r.get("title") or "").strip(),
                "url": (r.get("url") or "").strip(),
                "snippet": (r.get("description") or "").strip(),
            })
        return salida


class TavilyProvider(ProveedorBusqueda):
    nombre = "tavily"
    prioridad = 78

    def __init__(self, api_key: str):
        self.api_key = (api_key or "").strip()

    def disponible(self) -> bool:
        return bool(self.api_key)

    def buscar(self, termino: str, max_res: int) -> list:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={"api_key": self.api_key, "query": termino,
                  "max_results": max_res, "search_depth": "basic"},
            timeout=TIMEOUT_PROVIDER,
        )
        resp.raise_for_status()
        salida = []
        for r in (resp.json().get("results") or [])[:max_res]:
            salida.append({
                "titulo": (r.get("title") or "").strip(),
                "url": (r.get("url") or "").strip(),
                "snippet": (r.get("content") or "").strip(),
            })
        return salida


class DuckDuckGoProvider(ProveedorBusqueda):
    nombre = "ddgs"
    prioridad = 95

    # Backends de texto válidos en ddgs 9.x (bing/yandex NO son de texto).
    BACKENDS = ("duckduckgo", "brave", "google", "mojeek", "startpage", "yahoo")
    _RRF_K = 60

    def disponible(self) -> bool:
        try:
            import ddgs  # noqa: F401
            return True
        except Exception:
            return False

    def _backend(self, backend: str, termino: str, max_res: int) -> list:
        from ddgs import DDGS
        try:
            with DDGS(timeout=6) as d:
                rs = d.text(termino, region="mx-es", max_results=max_res,
                            backend=backend)
        except Exception:
            return []
        salida = []
        for r in rs or []:
            url = (r.get("href") or r.get("url") or "").strip()
            if url:
                salida.append({
                    "titulo": (r.get("title") or "").strip(),
                    "url": url,
                    "snippet": (r.get("body") or "").strip(),
                })
        return salida

    def buscar(self, termino: str, max_res: int) -> list:
        # Multi-backend en paralelo + fusión RRF + dedupe por URL normalizada.
        vistos = {}
        with ThreadPoolExecutor(max_workers=len(self.BACKENDS)) as pool:
            futuros = {pool.submit(self._backend, b, termino, max_res): b
                       for b in self.BACKENDS}
            for fut in as_completed(futuros):
                try:
                    lista = fut.result() or []
                except Exception:
                    lista = []
                for rank, r in enumerate(lista):
                    norm = normalizar_url(r["url"])
                    if not norm:
                        continue
                    entrada = vistos.setdefault(norm, {**r, "_rrf": 0.0, "_n": 0})
                    entrada["_rrf"] += 1.0 / (self._RRF_K + rank)
                    entrada["_n"] += 1
                    if len(r.get("snippet", "")) > len(entrada.get("snippet", "")):
                        entrada["snippet"] = r["snippet"]

        ordenados = sorted(vistos.values(), key=lambda x: (-x["_n"], -x["_rrf"]))
        for r in ordenados:
            r.pop("_rrf", None)
            r.pop("_n", None)
        return ordenados[: max_res * 2] if max_res else ordenados



_MAPA_ACC = str.maketrans("áéíóúüñ", "aeiouun")

_GITHUB_STOP = {
    "buscame", "busca", "búscame", "dame", "github", "git", "perfil", "profile",
    "info", "informacion", "información", "sobre", "acerca", "tecnologico",
    "tecnológico", "instituto", "laguna", "torreon", "torreón", "estudiante",
    "alumno", "alumna", "usuario", "user", "desarrollador", "programador",
    "programadora", "del", "de", "la", "el", "los", "las", "e", "y", "su",
    "repositorio", "repo", "repos", "codigo", "código",
}


_GH_INTENT = ("github", "perfil", "profile", "usuario", "user", "repositorio",
              "repo", "programador", "programadora", "desarrollador", "developer",
              "codigo", "código", "software", "ingenier")

_GH_CONTEXTO = ("programming", "developer", "software", "robotics", "mentor")

_GH_UBICACION_TOKENS = (
    "torreon", "torreón", "coahuila", "laguna", "tec", "tecnologico",
    "tecnológico", "mexico", "méxico",
)

# Señales de ubicación mexicana / no mexicana para desempatar candidatos.
_GH_MX = ("mexico", "méxico", "coahuila", "torreon", "torreón", "laguna",
          "durango", "chihuahua", "nuevo leon", "nuevo león", "jalisco",
          "cdmx", "guadalajara", "monterrey", "puebla", "queretaro",
          "querétaro", "sonora", "sinaloa", "tamaulipas", "zacatecas")
_GH_NO_MX = ("argentina", "spain", "españa", "france", "francia", "colombia",
             "chile", "peru", "perú", "brasil", "brazil", "madrid",
             "buenos aires", "córdoba", "cordoba", "venezuela", "ecuador",
             "uruguay", "paraguay", "bolivia", "italia", "italy", "germany",
             "alemania", "canada", "canadá", "usa", "united states")


class GitHubProvider(ProveedorBusqueda):
    nombre = "github"
    prioridad = 92

    def disponible(self) -> bool:
        return True

    def _variantes(self, termino: str) -> list:
        toks = [t for t in re.findall(r"[a-záéíóúñ0-9]+", (termino or "").lower())
                if t not in _GITHUB_STOP and len(t) > 2]
        if not toks:
            return []
        base = " ".join(toks)
        candidatas = [base]
        # Variantes cambiando la "z" final por "s" en cada token por separado
        # (cortez->cortes); así se cubre la grafía correcta del apellido.
        for i, t in enumerate(toks):
            if t.endswith("z"):
                alt = list(toks)
                alt[i] = t[:-1] + "s"
                candidatas.append(" ".join(alt))
        candidatas.append(" ".join(
            t[:-1] + "s" if t.endswith("z") else t for t in toks))
        # Nombre abreviado + contexto dev: encuentra cuentas cuyo login NO
        # contiene el nombre completo (ej. "Pablo C programming" -> Chummiestmast33).
        abrev = f"{toks[0]} {toks[1][0]}" if len(toks) >= 2 else ""
        if abrev:
            candidatas.append(f"{abrev} programming")
            candidatas.append(f"{abrev} mentor")
        out, seen = [], set()
        for v in candidatas:
            if v and v not in seen:
                seen.add(v)
                out.append(v)
        return out

    def _buscar_variante(self, variante: str, per_page: int = 6) -> list:
        try:
            datos = requests.get(
                "https://api.github.com/search/users",
                params={"q": variante, "per_page": per_page},
                headers={"Accept": "application/vnd.github+json",
                         "User-Agent": _UA}, timeout=7).json()
            return datos.get("items") or []
        except Exception:
            return []

    def _detalle(self, login: str) -> dict:
        try:
            return requests.get(
                f"https://api.github.com/users/{login}",
                headers={"Accept": "application/vnd.github+json",
                         "User-Agent": _UA}, timeout=6).json()
        except Exception:
            return {}

    def buscar(self, termino: str, max_res: int) -> list:
        low = (termino or "").lower()
        if not any(k in low for k in _GH_INTENT):
            return []

        gh_toks = {t for t in re.findall(r"[a-záéíóúñ0-9]+", low) if len(t) > 2}
        ubic = [t for t in _GH_UBICACION_TOKENS
                if any(t in x for x in gh_toks) or t in low]

        # 1) Búsquedas en PARALELO (rápido) para juntar candidatos.
        variantes = self._variantes(termino)[:4]
        candidatos = {}
        if variantes:
            with ThreadPoolExecutor(max_workers=len(variantes)) as pool:
                for items in pool.map(self._buscar_variante, variantes):
                    for u in items[:6]:
                        login = u.get("login")
                        if login and login not in candidatos:
                            candidatos[login] = u.get("html_url", "")
                    if len(candidatos) >= 12:
                        break

        # 2) Enriquecer en PARALELO y puntuar.
        logins = list(candidatos.items())[:10]
        detalles = {}
        if logins:
            with ThreadPoolExecutor(max_workers=min(10, len(logins))) as pool:
                for (login, _u), det in zip(
                        logins, pool.map(lambda x: self._detalle(x[0]), logins)):
                    detalles[login] = det

        resultados = []
        for login, url in logins:
            det = detalles.get(login) or {}
            nombre = det.get("name") or ""
            loc = det.get("location") or ""
            bio = det.get("bio") or ""
            comp = det.get("company") or ""
            loc_low = loc.lower()
            texto = f"{login} {nombre} {comp} {bio}".lower()
            score = 0.0
            for t in ubic:
                if t in loc_low or t in texto:
                    score += 3.0
            if any(m in loc_low or m in texto for m in _GH_MX):
                score += 3.0
            if any(n in loc_low for n in _GH_NO_MX):
                score -= 1.5
            for t in gh_toks:
                if t in nombre.lower() or t in login.lower():
                    score += 1.0
            for t in _GH_CONTEXTO:
                if t in bio.lower():
                    score += 0.5
            snippet = " · ".join(x for x in (nombre, loc, comp, bio) if x)
            resultados.append((score, {
                "titulo": f"{nombre or login} · GitHub",
                "url": url,
                "snippet": snippet or f"Perfil de GitHub de {login}",
            }))

        resultados.sort(key=lambda x: x[0], reverse=True)
        return [r for _s, r in resultados][:max_res]


class WikipediaRESTProvider(ProveedorBusqueda):
    nombre = "wikipedia"
    prioridad = 30

    def disponible(self) -> bool:
        return True

    def buscar(self, termino: str, max_res: int) -> list:
        resp = requests.get(
            "https://es.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": termino,
                    "format": "json", "srlimit": min(max_res, 3)},
            headers={"User-Agent": _UA, "Accept": "application/json"},
            timeout=TIMEOUT_PROVIDER,
        )
        resp.raise_for_status()
        salida = []
        for r in (resp.json().get("query", {}).get("search") or [])[:max_res]:
            titulo = r.get("title", "")
            if not titulo:
                continue
            snippet = re.sub(r"<[^>]+>", "", r.get("snippet", "") or "").strip()
            url = ("https://es.wikipedia.org/wiki/"
                   + titulo.replace(" ", "_"))
            salida.append({"titulo": titulo, "url": url, "snippet": snippet})
        return salida


# ------------------------------------------------------------------ cadena

def _construir_providers(config: dict) -> list:
    return [
        SearXNGProvider(config.get("searxng_url") or "http://localhost:8888"),
        BraveProvider(config.get("brave_key") or ""),
        TavilyProvider(config.get("tavily_key") or ""),
        GitHubProvider(),
        DuckDuckGoProvider(),
        WikipediaRESTProvider(),
    ]


def _buscar_seguro(provider: ProveedorBusqueda, termino: str, max_res: int):
    import time
    t0 = time.monotonic()
    try:
        resultados = provider.buscar(termino, max_res) or []
    except Exception as e:
        print(f"[SEARCH] provider={provider.nombre} ERROR {type(e).__name__}: {e}")
        return []
    ms = int((time.monotonic() - t0) * 1000)
    print(f"[SEARCH] provider={provider.nombre} ms={ms} resultados={len(resultados)}")
    for r in resultados:
        r["_prioridad"] = provider.prioridad
        r["_provider"] = provider.nombre
    return resultados


def _resultados_relevantes(termino: str, resultados: list) -> bool:
    """True si algún resultado comparte una palabra significativa con la query.

    Sirve para detectar cuando un motor devolvió basura genérica (ej. Bing
    con "Pablo" para "Pablo Cortez Rodriguez") y NO cortar la búsqueda.
    """
    toks = {t for t in re.findall(r"[a-záéíóúñ0-9]+", (termino or "").lower())
            if len(t) > 3}
    if not toks:
        return bool(resultados)
    # Se exigen 2 coincidencias: un solo token genérico ("pablo") no basta.
    necesario = 2 if len(toks) >= 2 else 1
    for r in resultados or []:
        texto = ((r.get("titulo") or "") + " " + (r.get("snippet") or "")).lower()
        if sum(1 for t in toks if t in texto) >= necesario:
            return True
    return False


def buscar_en_cadena(termino: str, max_res: int = 8,
                     timeout_total: float = 9.0) -> list:
    """Busca en la cadena de proveedores. Nunca lanza; devuelve lista de dicts."""
    termino = (termino or "").strip()
    if not termino:
        return []

    clave_cache = "cadena::" + termino.lower()
    try:
        from services.web_search import _cache_obtener
        cacheado = _cache_obtener(clave_cache)
        if cacheado:
            return cacheado
    except Exception:
        _cache_obtener = None

    config = obtener_config_busqueda()
    providers = [p for p in _construir_providers(config)
                 if _disponible_seguro(p)]
    if not providers:
        return []

    # Auto-arranque de SearXNG en segundo plano (no bloquea esta consulta).
    try:
        from services.search_launcher import (
            searxng_responde, asegurar_searxng_fondo)
        if not searxng_responde(timeout=2.0):
            asegurar_searxng_fondo()
    except Exception:
        pass

    bruto = []
    pool = ThreadPoolExecutor(max_workers=len(providers))
    futuros = {pool.submit(_buscar_seguro, p, termino, max_res): p
               for p in providers}
    inicio = time.monotonic()
    try:
        for fut in as_completed(futuros, timeout=timeout_total):
            proveedor = futuros[fut]
            try:
                obtenidos = fut.result() or []
            except Exception:
                continue
            bruto.extend(obtenidos)
            # GitHub pendiente = no cortar: es la fuente que encuentra perfiles
            # por nombre/apodo aunque SearXNG devuelva resultados genéricos.
            github_pendiente = any(
                p.nombre == "github" and not f.done()
                for f, p in futuros.items())
            # Salida temprana SOLO si un proveedor primario devolvió algo
            # relevante y no hay un GitHub en curso.
            if (proveedor.nombre in _PROVIDERS_PRIMARIOS and not github_pendiente
                    and _resultados_relevantes(termino, obtenidos)):
                break
            if time.monotonic() - inicio >= timeout_total:
                break
    except Exception:
        pass
    finally:
        for fut in futuros:
            fut.cancel()
        pool.shutdown(wait=False)

    # Dedupe por URL normalizada (conserva la de mayor prioridad).
    por_url = {}
    for r in bruto:
        url = (r.get("url") or "").strip()
        norm = normalizar_url(url)
        if not norm:
            continue
        actual = por_url.get(norm)
        if actual is None or r.get("_prioridad", 0) > actual.get("_prioridad", 0):
            por_url[norm] = r

    # Intercalado (round-robin) por proveedor: evita que un motor que devuelve
    # muchos resultados genéricos tape a otro con los buenos (ej. ddgs).
    por_proveedor = {}
    for r in por_url.values():
        por_proveedor.setdefault(r.get("_provider", "?"), []).append(r)
    orden_prov = sorted(
        por_proveedor,
        key=lambda k: -max(x.get("_prioridad", 0) for x in por_proveedor[k]))
    for lst in por_proveedor.values():
        lst.sort(key=lambda r: -r.get("_prioridad", 0))

    resultados = []
    while len(resultados) < max_res and any(por_proveedor[p] for p in orden_prov):
        for prov in orden_prov:
            if por_proveedor[prov]:
                resultados.append(por_proveedor[prov].pop(0))
            if len(resultados) >= max_res:
                break

    if resultados:
        try:
            from services.web_search import _cache_guardar
            _cache_guardar(clave_cache, resultados, CACHE_TTL_SEGUNDOS)
        except Exception:
            pass
    else:
        print(f"[SEARCH] sin resultados para: {termino!r}")
    return resultados


def _disponible_seguro(p: ProveedorBusqueda) -> bool:
    try:
        return bool(p.disponible())
    except Exception:
        return False
