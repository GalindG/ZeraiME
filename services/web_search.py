import re
import time
import socket
import threading
import unicodedata
import requests
import difflib
import json
import os
from urllib.parse import urlsplit, urlunsplit, quote

try:
    from services.web_providers import buscar_en_cadena
except Exception:  # pragma: no cover - degradación total si falta el módulo
    buscar_en_cadena = None

try:
    from services.websearch import cache as _cache_aprendida
except Exception:  # pragma: no cover - degradación total si falta el paquete
    _cache_aprendida = None

try:
    from services.websearch import pipeline as _pipeline
except Exception:  # pragma: no cover - degradación total si falta el paquete
    _pipeline = None

# Función opcional de llamada corta al LLM (sin streaming ni herramientas).
# La fija la app al arrancar con ``configurar_llm``.
_LLM_FN = None


def configurar_llm(llm_fn) -> None:
    """Registra la llamada corta al LLM usada para reescribir consultas."""
    global _LLM_FN
    _LLM_FN = llm_fn

TIMEOUT_SEGUNDOS = 4
MAX_CARACTERES_CONTEXTO = 600
_PATRON_ORACIONES = re.compile(r'[.!?]+')
_PATRON_TERMINO_INVALIDO = re.compile(r'^[¿?¡!.,;:\s]*$')

_PREFIJOS_PREGUNTA = re.compile(
    r'\b('
    r'qu[eé]\s+(?:es|son|significa)|'
    r'qui[eé]n(?:es)?\s+(?:es|fue|son|fueron)|'
    r'cu[aá]l(?:es)?\s+es|'
    r'cu[aá]ndo\s+(?:fue|es|naci[oó]|muri[oó]|se\s+fund[oó])|'
    r'(?:en\s+)?d[oó]nde\s+(?:queda|est[aá]|se\s+ubica|se\s+encuentra)|'
    r'(?:a\s+)?qu[eé]\s+(?:estado|pa[ií]s|regi[oó]n|municipio|continente)\s+(?:es|pertenece|corresponde)|'
    r'cu[aá]nt[oa]s?\s+(?:mide|pesa|cuesta|vale|equivale|habitantes|poblaci[oó]n|a[ñn]os|kil[oó]metros)|'
    r'la\s+diferencia\s+(?:de|entre|en)|'
    r'qu[eé]\s+tan\s+(?:grande|lejos|cerca)\s+(?:es|est[aá])|'
    r'c[oó]mo\s+se\s+llama|'
    r'significado\s+de|'
    r'capital\s+de|'
    r'poblaci[oó]n\s+de|'
    r'extensi[oó]n\s+de|'
    r'tama[ñn]o\s+de|'
    r'habitantes\s+de'
    r')\b',
    re.IGNORECASE,
)

_DOMINIOS_BAJA_CALIDAD = (
    "tripadvisor", "pinterest", "facebook", "quora", "reddit",
    "amazon.", "mercadolibre", "youtube.com", "twitter.com", "x.com",
)

_FRASES_BASURA_NAVEGACION = (
    "jump to content", "main menu", "move to sidebar", "current events",
    "random article", "about wikipedia", "contact us", "contribute",
    "learn to edit", "community portal", "recent changes", "upload file",
    "special pages", "create account", "log in", "personal tools", "donate",
)

_PATRONES_SPAM = re.compile(
    r'atenci[oó]n\s+por\s+whatsapp|cita\s+rom[aá]ntica|24\s*/\s*7|contáctanos\s+por\s+whatsapp',
    re.IGNORECASE,
)

_PATRONES_OPINION_PERSONAL = re.compile(
    r'\b(en el lugar donde vivo|donde yo vivo|en mi opini[oó]n|yo creo que|para m[ií]|'
    r'siento que|en lo personal|desde mi punto de vista|a mi parecer)\b',
    re.IGNORECASE,
)


_UNIDADES = {
    "milimetro": ("longitud", 0.001), "milimetros": ("longitud", 0.001),
    "milímetro": ("longitud", 0.001), "milímetros": ("longitud", 0.001),
    "centimetro": ("longitud", 0.01), "centimetros": ("longitud", 0.01),
    "centímetro": ("longitud", 0.01), "centímetros": ("longitud", 0.01),
    "metro": ("longitud", 1.0), "metros": ("longitud", 1.0),
    "kilometro": ("longitud", 1000.0), "kilometros": ("longitud", 1000.0),
    "kilómetro": ("longitud", 1000.0), "kilómetros": ("longitud", 1000.0),
    "pulgada": ("longitud", 0.0254), "pulgadas": ("longitud", 0.0254),
    "pie": ("longitud", 0.3048), "pies": ("longitud", 0.3048),
    "milla": ("longitud", 1609.34), "millas": ("longitud", 1609.34),

    "miligramo": ("masa", 0.001), "miligramos": ("masa", 0.001),
    "gramo": ("masa", 1.0), "gramos": ("masa", 1.0),
    "kilogramo": ("masa", 1000.0), "kilogramos": ("masa", 1000.0),
    "kilo": ("masa", 1000.0), "kilos": ("masa", 1000.0),
    "tonelada": ("masa", 1_000_000.0), "toneladas": ("masa", 1_000_000.0),
    "libra": ("masa", 453.592), "libras": ("masa", 453.592),
    "onza": ("masa", 28.3495), "onzas": ("masa", 28.3495),

    "mililitro": ("volumen", 1.0), "mililitros": ("volumen", 1.0),
    "litro": ("volumen", 1000.0), "litros": ("volumen", 1000.0),
    "galon": ("volumen", 3785.41), "galones": ("volumen", 3785.41),
    "galón": ("volumen", 3785.41),
}

_MAPA_MONEDAS = {
    "dolar": "USD", "dólar": "USD", "dolares": "USD", "dólares": "USD",
    "peso": "MXN", "pesos": "MXN", "peso mexicano": "MXN", "pesos mexicanos": "MXN",
    "euro": "EUR", "euros": "EUR",
    "libra esterlina": "GBP", "libras esterlinas": "GBP",
    "yen": "JPY", "yenes": "JPY",

    "peso argentino": "ARS", "pesos argentinos": "ARS",
    "peso chileno": "CLP", "pesos chilenos": "CLP",
    "peso colombiano": "COP", "pesos colombianos": "COP",
    "peso dominicano": "DOP", "pesos dominicanos": "DOP",
    "peso uruguayo": "UYU", "pesos uruguayos": "UYU",
    "peso filipino": "PHP", "pesos filipinos": "PHP",

    "sol": "PEN", "soles": "PEN", "sol peruano": "PEN", "soles peruanos": "PEN",
    "boliviano": "BOB", "bolivianos": "BOB",
    "real": "BRL", "reales": "BRL", "real brasileño": "BRL",
    "quetzal": "GTQ", "quetzales": "GTQ",
    "lempira": "HNL", "lempiras": "HNL",
    "colón": "CRC", "colones": "CRC", "colón costarricense": "CRC",

    "dolar canadiense": "CAD", "dólar canadiense": "CAD", "dolares canadienses": "CAD", "dólares canadienses": "CAD",
    "dolar australiano": "AUD", "dólar australiano": "AUD", "dolares australianos": "AUD", "dólares australianos": "AUD",
    "libra": "GBP", "libras": "GBP",
    "yuan": "CNY", "yuanes": "CNY", "renminbi": "CNY",
    "franco suizo": "CHF", "francos suizos": "CHF",
}

_PALABRAS_INDICADORAS_RECETA = (
    "ingredientes", "ingrediente", "gramos", "gr.", "taza", "tazas",
    "cucharada", "cucharadita", "cdta", "cda", "ml", "horno", "hornear",
    "precalienta", "minutos", "receta", "paso 1", "1.", "mezcla",
)

_HEADERS_WIKIPEDIA = {
    "User-Agent": "ZeraiME/1.0 (asistente de escritorio local para uso personal)"
}


def _wikipedia_get(url, **kwargs):
    kwargs.setdefault("headers", _HEADERS_WIKIPEDIA)
    kwargs.setdefault("timeout", TIMEOUT_SEGUNDOS)
    respuesta = None
    for intento in range(3):
        try:
            respuesta = requests.get(url, **kwargs)
        except requests.RequestException:
            if intento == 2:
                raise
            time.sleep(0.8 * (intento + 1))
            continue
        if respuesta.status_code == 429:
            if intento < 2:
                time.sleep(1.2 * (intento + 1))
                continue
        return respuesta
    return respuesta


_NUMERO_PATRON = r'(\d+(?:[.,]\d+)?)'
_CONECTOR_OPCIONAL = r'(?:de\s+|del\s+|el\s+|la\s+|los\s+|las\s+)*'

_STOPWORDS_SLUG = {"receta","recetas","como","preparar","hacer","para","con","del","de","la","el",
                   "los","las","un","una","y","al"}

def _termino_parece_valido(termino: str) -> bool:
    texto = (termino or "").strip()
    if not texto or _PATRON_TERMINO_INVALIDO.match(texto):
        return False
    letras = re.sub(r'[^a-záéíóúñ0-9]', '', texto.lower())
    if len(letras) < 3:
        return False
    if ('¿' in texto and '?' not in texto) or ('¡' in texto and '!' not in texto):
        return False
    return True

def _contar_palabras_extra(termino: str, href: str) -> int:
    palabras_termino = {p for p in re.findall(r'[a-záéíóúñ]+', termino.lower()) if len(p) > 2}
    slug = re.sub(r'https?://[^/]+/', '', href.lower())
    slug = re.sub(r'[-_/]', ' ', slug)
    palabras_slug = {p for p in re.findall(r'[a-záéíóúñ]+', slug)
                     if len(p) > 2 and p not in _STOPWORDS_SLUG}
    extra = {p for p in (palabras_slug - palabras_termino) if not re.fullmatch(r'[0-9a-f]{6,}', p)}
    return len(extra)

_PALABRAS_RELLENO_RECETA = {
    "una", "un", "unos", "unas", "receta", "recetas", "de", "del",
    "por", "favor", "porfa", "ya", "ahorita", "ahora",
}

def _limpiar_termino_receta(consulta: str) -> str:
    texto = _limpiar_termino(consulta)  
    palabras = [p for p in re.findall(r"[a-záéíóúñ]+", texto.lower())
                if p not in _PALABRAS_RELLENO_RECETA]
    return " ".join(palabras).strip()


from html.parser import HTMLParser

class _ExtractorTextoPlano(HTMLParser):
    _TAGS_IGNORAR = {"script", "style", "nav", "header", "footer", "noscript", "svg", "form", "aside"}

    def __init__(self):
        super().__init__()
        self._ignorar_stack = []
        self.fragmentos = []

    def handle_starttag(self, tag, attrs):
        if tag in self._TAGS_IGNORAR:
            self._ignorar_stack.append(tag)
            return
        if tag == "img" and not self._ignorar_stack:
            alt = (dict(attrs).get("alt") or "").strip()
            if alt:
                self.fragmentos.append(alt)

    def handle_endtag(self, tag):
        if tag in self._TAGS_IGNORAR and self._ignorar_stack and self._ignorar_stack[-1] == tag:
            self._ignorar_stack.pop()

    def handle_data(self, data):
        if self._ignorar_stack:
            return
        texto = data.strip()
        if texto:
            self.fragmentos.append(texto)

    def obtener_texto(self) -> str:
        return "\n".join(self.fragmentos)


def _extraer_html_inteligente(html_text: str, url: str = ""):
    """Devuelve (titulo, texto). Intenta trafilatura; cae al HTMLParser."""
    titulo = ""
    texto = ""
    if html_text:
        try:
            import trafilatura
            texto = trafilatura.extract(
                html_text, url=url or None, include_comments=False,
                include_tables=True, favor_precision=True) or ""
            try:
                meta = trafilatura.extract_metadata(html_text)
                if meta is not None and getattr(meta, "title", None):
                    titulo = (meta.title or "").strip()
            except Exception:
                pass
        except Exception:
            texto = ""
    if not texto or not texto.strip():
        try:
            parser = _ExtractorTextoPlano()
            parser.feed(html_text or "")
            texto = parser.obtener_texto()
        except Exception:
            texto = ""
    texto = re.sub(r'\n{2,}', '\n', texto or "")
    if not titulo:
        m = re.search(r'<title[^>]*>(.*?)</title>', html_text or "",
                      re.IGNORECASE | re.DOTALL)
        if m:
            import html as _html
            titulo = _html.unescape(m.group(1)).strip()
    return titulo, texto


def _extraer_texto_pagina(url: str, timeout: float = 5.0) -> str:
    try:
        headers = {"User-Agent": "Mozilla/5.0 (ZeraiME asistente local)"}
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code != 200 or "text/html" not in resp.headers.get("Content-Type", ""):
            return ""
        _titulo, texto = _extraer_html_inteligente(resp.text, url)
        return texto
    except Exception as e:
        print(f"[ERROR FETCH RECETA] {url}: {type(e).__name__}: {e}")
        return ""


_PATRON_CANTIDAD = re.compile(
    r'\b\d+([.,]\d+)?\s*(g|gr|gramos?|kg|kilos?|ml|l|litros?|taza[s]?|cucharad[ao]s?|'
    r'cdta[s]?|cda[s]?|onza[s]?|libra[s]?|unidad(?:es)?|piezas?)\b',
    re.IGNORECASE,
)
_PATRON_PASO_NUMERADO = re.compile(r'(?:^|\n)\s*(?:paso\s*)?(\d{1,2})[.\-)]\s+\S', re.IGNORECASE)

def _parsear_pasos(texto: str) -> list:
    matches = list(_PATRON_PASO_NUMERADO.finditer(texto))
    if len(matches) < 2:
        return []

    limite = len(matches)
    numero_anterior = int(matches[0].group(1))
    for i in range(1, len(matches)):
        numero_actual = int(matches[i].group(1))
        if numero_actual <= numero_anterior:
            limite = i
            print(f"[RECETA] Numeración de pasos se reinició en '{matches[i].group(0).strip()}' "
                  f"-- se corta ahí, el resto ya no es parte de la preparación.")
            break
        numero_anterior = numero_actual

    matches_validos = matches[:limite]
    if len(matches_validos) < 2:
        return []

    posiciones = [m.start() for m in matches_validos]
    fin_texto_real = matches[limite].start() if limite < len(matches) else len(texto)
    posiciones.append(fin_texto_real)

    pasos = []
    for i in range(len(posiciones) - 1):
        frag = texto[posiciones[i]:posiciones[i + 1]]
        frag = re.sub(r'^\s*(?:paso\s*)?\d{1,2}[.\-)]\s*', '', frag.strip(), flags=re.IGNORECASE)
        frag = re.sub(r'\s+', ' ', frag).strip()
        if frag and len(frag) > 8:
            pasos.append(frag)
    return pasos


def _parsear_ingredientes(texto_antes_de_pasos: str) -> list:
    texto_plano = re.sub(r'\s+', ' ', texto_antes_de_pasos).strip()
    posiciones = [m.start() for m in _PATRON_CANTIDAD.finditer(texto_plano)]
    if not posiciones:
        return []
    posiciones.append(len(texto_plano))
    vistos, resultado = set(), []
    for i in range(len(posiciones) - 1):
        frag = texto_plano[posiciones[i]:posiciones[i + 1]].strip(" -•\t*,.;:")
        if len(frag) > 90:
            frag = frag[:90].rsplit(" ", 1)[0]
        clave = frag.lower()
        if frag and clave not in vistos:
            vistos.add(clave)
            resultado.append(frag)
    return resultado


_MARCADORES_FIN_RECETA = re.compile(
    r'(informaci[oó]n nutricional|tips?\s+y\s|consejos?\s+y\s|'
    r'sustituciones\s+y\s+equivalencias|preguntas\s+frecuentes|'
    r'calificaci[oó]n\s+de\s+la\s+receta|comentarios\s*\(|recetas\s+relacionadas|'
    r'ideas\s+para\s+preparar|qu[eé]\s+quieres\s+hacer\s+con\s+esta\s+receta|'
    r'manda\s+tu\s+versi[oó]n|'
    r'te\s+recomendamos|descargar\s+receta|leer\s+m[aá]s)',
    re.IGNORECASE,
)


def _recortar_a_seccion_receta(texto: str) -> str:
    match = _MARCADORES_FIN_RECETA.search(texto)
    return texto[:match.start()] if match else texto


def _parsear_receta_estructurada(texto_pagina: str) -> dict:
    posiciones_pasos = [m.start() for m in _PATRON_PASO_NUMERADO.finditer(texto_pagina)]
    if len(posiciones_pasos) < 3:
        return {}
    inicio_pasos = posiciones_pasos[0]
    ingredientes = _parsear_ingredientes(texto_pagina[:inicio_pasos])
    texto_pasos_bruto = _recortar_a_seccion_receta(texto_pagina[inicio_pasos:])
    pasos = _parsear_pasos(texto_pasos_bruto)
    if len(ingredientes) < 2 or len(pasos) < 3:
        return {}
    return {"ingredientes": ingredientes, "pasos": pasos}

def _parece_receta_valida_estricta(texto: str) -> bool:
    num_cantidades = len(_PATRON_CANTIDAD.findall(texto))
    num_pasos = len(_PATRON_PASO_NUMERADO.findall(texto))
    return num_cantidades >= 2 and num_pasos >= 3


def _extraer_seccion_receta(texto: str, max_chars: int = 1600) -> str:
    match = _PATRON_CANTIDAD.search(texto)
    if not match:
        return ""
    inicio = max(0, match.start() - 200)
    seccion = texto[inicio:inicio + max_chars].strip()
    if not _parece_receta_valida_estricta(seccion):
        return ""
    return seccion

def obtener_receta_estructurada(consulta: str) -> dict:
    termino = _limpiar_termino_receta(consulta)
    if not termino:
        return {}

    clave_aprendida = f"receta_v2::{termino}"

    guardado_raw = _buscar_en_info_aprendida(clave_aprendida)
    estructura_guardada = {}
    if guardado_raw:
        try:
            estructura_guardada = json.loads(guardado_raw)
        except Exception:
            estructura_guardada = {}

    if not verificar_conexion():
        return estructura_guardada

    candidatos = []
    for sufijo in ("receta clasica ingredientes pasos", "receta tradicional paso a paso"):
        candidatos.extend(_recolectar_candidatos_ddg(
            termino, max_resultados=6, sufijo_busqueda=sufijo, permitir_no_espanol=False
        ))
    if not candidatos:
        return estructura_guardada

    candidatos.sort(key=lambda c: c[0], reverse=True)
    urls_probadas = set()
    validados = []

    for puntaje, href, _body, preview in candidatos[:8]:
        if href in urls_probadas:
            continue
        urls_probadas.add(href)
        print(f"[RECETA] Verificando: {href} | '{preview}'")

        texto_pagina = _extraer_texto_pagina(href)
        if not texto_pagina:
            continue

        estructura = _parsear_receta_estructurada(texto_pagina)
        if not estructura:
            print(f"[RECETA] {href} sin estructura ingredientes/pasos parseable, se descarta")
            continue

        extra = _contar_palabras_extra(termino, href)
        print(f"[RECETA] {href} válido: {len(estructura['ingredientes'])} ingredientes, "
              f"{len(estructura['pasos'])} pasos, {extra} palabra(s) extra")
        validados.append((extra, -puntaje, estructura, href))
        if len(validados) >= 3:
            break

    if not validados:
        return estructura_guardada

    validados.sort(key=lambda v: (v[0], v[1]))
    _extra, _neg, estructura_elegida, href_elegido = validados[0]
    print(f"[RECETA ELEGIDA] {href_elegido}")

    if estructura_guardada:
        score_nueva = _puntuar_calidad_receta(estructura_elegida, termino)
        score_guardada = _puntuar_calidad_receta(estructura_guardada, termino)
        if score_guardada >= score_nueva:
            print(f"[RECETA] Se conserva la guardada localmente para '{termino}' "
                  f"(guardado={score_guardada:.2f} >= nueva={score_nueva:.2f}).")
            return estructura_guardada
        print(f"[RECETA] La nueva de internet es mejor (nueva={score_nueva:.2f} > "
              f"guardado={score_guardada:.2f}). Se actualiza '{termino}'.")

    _guardar_dato_aprendido(clave_aprendida, json.dumps(estructura_elegida, ensure_ascii=False))
    return estructura_elegida

def _parece_lista_palabras_clave(texto: str) -> bool:
    texto_l = texto.lower().strip()
    if texto_l.startswith(("keywords:", "etiquetas:", "tags:", "palabras clave:")):
        return True
    if texto.count(',') >= 4 and '.' not in texto.rstrip('.'):
        return True
    return False

def _construir_patron_conversion():
    entradas = sorted(set(_UNIDADES.keys()) | set(_MAPA_MONEDAS.keys()), key=len, reverse=True)
    alternativas = "|".join(re.escape(e) for e in entradas)
    return re.compile(
        rf'{_NUMERO_PATRON}?\s*{_CONECTOR_OPCIONAL}\b({alternativas})\b\s+(?:a|en)\s+'
        rf'{_CONECTOR_OPCIONAL}\b({alternativas})\b',
        re.IGNORECASE,
    )

_PATRON_CONVERSION = _construir_patron_conversion()


def verificar_conexion(host: str = "8.8.8.8", puerto: int = 53, timeout: float = 1.5) -> bool:
    try:
        socket.setdefaulttimeout(timeout)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((host, puerto))
        return True
    except OSError:
        return False



_cache_lock = threading.Lock()
_cache_contexto: dict = {}   

TTL_CACHE_MONEDA_SEGUNDOS = 600     
MAX_ENTRADAS_CACHE = 200            


def _cache_obtener(clave: str):
    ahora = time.monotonic()
    with _cache_lock:
        entrada = _cache_contexto.get(clave)
        if entrada is None:
            return None
        marca_tiempo, ttl, valor = entrada
        if (ahora - marca_tiempo) > ttl:
            del _cache_contexto[clave]
            return None
        return valor


def _cache_guardar(clave: str, valor, ttl: int) -> None:
    with _cache_lock:
        _cache_contexto[clave] = (time.monotonic(), ttl, valor)
        if len(_cache_contexto) > MAX_ENTRADAS_CACHE:
            clave_mas_vieja = min(_cache_contexto, key=lambda k: _cache_contexto[k][0])
            del _cache_contexto[clave_mas_vieja]


def _convertir_unidad(cantidad: float, origen: str, destino: str) -> str:
    tipo_origen, factor_origen = _UNIDADES[origen]
    tipo_destino, factor_destino = _UNIDADES[destino]
    if tipo_origen != tipo_destino:
        return ""  
    resultado = cantidad * factor_origen / factor_destino
    resultado_fmt = f"{resultado:,.4f}".rstrip("0").rstrip(".")
    return f"{cantidad:g} {origen} equivale(n) a {resultado_fmt} {destino}."

def _convertir_moneda(cantidad: float, origen: str, destino: str) -> str:
    codigo_origen = _MAPA_MONEDAS[origen]
    codigo_destino = _MAPA_MONEDAS[destino]

    clave_cache = f"tasa::{codigo_origen}::{codigo_destino}"
    tasa = _cache_obtener(clave_cache)

    if tasa is None:
        try:
            resp = requests.get(
                f"https://open.er-api.com/v6/latest/{codigo_origen}",
                timeout=TIMEOUT_SEGUNDOS,
            )
            data = resp.json()
            if data.get("result") != "success":
                return ""
            tasa_valor = data.get("rates", {}).get(codigo_destino)
            if not tasa_valor:
                return ""
            _cache_guardar(clave_cache, tasa_valor, TTL_CACHE_MONEDA_SEGUNDOS)
            tasa = tasa_valor
        except Exception:
            return ""
    else:
        print(f"[CACHE MONEDA] Usando tasa en caché {codigo_origen}->{codigo_destino} "
              f"(evita golpear la API externa en cada mensaje)")

    resultado = cantidad * tasa
    return f"{cantidad:g} {origen} equivale(n) a {resultado:,.2f} {destino} al tipo de cambio actual."

def intentar_conversion(consulta: str) -> str:
    texto = consulta.lower()
    match = _PATRON_CONVERSION.search(texto)
    if not match:
        return ""

    numero_str, origen, destino = match.groups()
    cantidad = float(numero_str.replace(",", ".")) if numero_str else 1.0

    if origen in _UNIDADES and destino in _UNIDADES:
        return _convertir_unidad(cantidad, origen, destino)

    if origen in _MAPA_MONEDAS and destino in _MAPA_MONEDAS:
        return _convertir_moneda(cantidad, origen, destino)

    return ""


from utils.paths_utils import get_appdata_dir
RUTA_INFO_APRENDIDA = os.path.join(get_appdata_dir(), "data", "info_aprendida.json")
_lock_info_aprendida = threading.Lock()
MAX_ENTRADAS_INFO_APRENDIDA = 500  


def _cargar_info_aprendida() -> dict:
    if _cache_aprendida is not None:
        return _cache_aprendida.cargar(RUTA_INFO_APRENDIDA)
    if not os.path.exists(RUTA_INFO_APRENDIDA):
        return {}
    try:
        with open(RUTA_INFO_APRENDIDA, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception as e:
        print(f"[ERROR INFO APRENDIDA] No se pudo leer {RUTA_INFO_APRENDIDA}: {e}")
        return {}


def _guardar_info_aprendida_disco(datos: dict) -> None:
    if _cache_aprendida is not None:
        _cache_aprendida.guardar_disco(datos, RUTA_INFO_APRENDIDA)
        return
    try:
        os.makedirs(os.path.dirname(RUTA_INFO_APRENDIDA), exist_ok=True)
        with open(RUTA_INFO_APRENDIDA, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERROR INFO APRENDIDA] No se pudo guardar {RUTA_INFO_APRENDIDA}: {e}")


def _guardar_dato_aprendido(termino: str, contexto: str,
                            intent: str | None = None, ttl: int | None = None) -> None:
    with _lock_info_aprendida:
        datos = _cargar_info_aprendida()
        if _cache_aprendida is not None:
            datos[_cache_aprendida.normalizar(termino)] = _cache_aprendida.construir_entrada(
                contexto, ttl=ttl, intent=intent
            )
            datos = _cache_aprendida._podar(datos)
        else:
            datos[termino] = contexto
            if len(datos) > MAX_ENTRADAS_INFO_APRENDIDA:
                clave_a_quitar = next(iter(datos))
                del datos[clave_a_quitar]
        _guardar_info_aprendida_disco(datos)


_PALABRAS_SIN_TEMA_WEB = frozenset((
    "a al algo como con cual cuando cuanto de del desde donde el la las lo los "
    "es esa ese eso esta este esto fue ha hay le les mas me mi mis mucho muy "
    "nada ni no o os para pero por porque que quien se segun si sin sobre son su "
    "sus te tiene tienen tu tus un una uno unos y ya the of and or to in is are "
    "an online dime dame diga digame cuentame cuentanos explicame explica decime"
).split())

_MAPA_ACENTOS_WEB = str.maketrans("áéíóúüñ", "aeiouun")


def _tema_web(texto: str) -> list:
    base = (texto or "").lower().translate(_MAPA_ACENTOS_WEB)
    return [p for p in re.findall(r"\w+", base)
            if len(p) > 2 and p not in _PALABRAS_SIN_TEMA_WEB]


def _buscar_en_info_aprendida(termino: str) -> str:
    # Frases sin tema concreto ("pero dime qué es", "y ahora qué") no deben
    # devolver ningún dato guardado: provocaba respuestas de temas ajenos.
    palabras_termino = set(_tema_web(termino))
    if not palabras_termino:
        print(f"[INFO APRENDIDA] '{termino}' no tiene tema concreto; se ignora el caché.")
        return ""

    with _lock_info_aprendida:
        datos = _cargar_info_aprendida()

    if not datos:
        return ""

    # Coincidencia EXACTA normalizada (sin difflib): el caché difuso devolvía
    # datos de otro tema y sin TTL. Ver services/websearch/cache.py.
    if _cache_aprendida is not None:
        valor = _cache_aprendida.buscar(datos, termino)
        if valor:
            print(f"[INFO APRENDIDA] Coincidencia exacta para '{termino}'.")
            return valor
        print(f"[INFO APRENDIDA] Sin coincidencia guardada para '{termino}'.")
        return ""

    # Fallback si falta el paquete: coincidencia exacta literal.
    if isinstance(datos.get(termino), str):
        return datos[termino]
    return ""



def _parece_opinion_personal(texto: str) -> bool:
    return bool(_PATRONES_OPINION_PERSONAL.search(texto))

def _parece_spam_o_anuncio(texto: str) -> bool:
    if _PATRONES_SPAM.search(texto):
        return True
    if texto.count('#') >= 2:
        return True
    return False

def _es_boilerplate_navegacion(texto: str) -> bool:
    texto_l = texto.lower()
    return sum(1 for frase in _FRASES_BASURA_NAVEGACION if frase in texto_l) >= 3

def _limpiar_termino(consulta: str) -> str:
    texto = consulta.lower().strip(" ?¿.!")
    texto = re.sub(r'^(?:[a-záéíóúñ ]{1,25},\s*)+', '', texto)
    texto = _PREFIJOS_PREGUNTA.sub(' ', texto)
    texto = re.sub(r'\s+', ' ', texto).strip()
    texto = re.sub(r'^(?:de\s+|del\s+|en\s+|la\s+|el\s+|los\s+|las\s+)+', '', texto)
    return texto.strip()

def _limpiar_texto_extraido(texto: str) -> str:
    if not texto:
        return ""
    texto = re.sub(r'\s+', ' ', texto)
    texto = re.sub(r'(PS \· Ataque \· Defensa.*?Velocidad \·)+', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'N\.º \d+\s*\·.*?\·', '', texto)
    texto = re.sub(r'\[\w+\s*.*?\]|\[\d+\]', '', texto)
    return texto.strip()

def _es_snippet_en_espanol(texto: str) -> bool:
    texto_l = f" {texto.lower()} "
    marcadores_es = (
        " el ", " la ", " de ", " que ", " es ", " en ", " los ", " las ",
        " del ", " con ", " noticias ", " sobre ", " todas ", " todos ",
        " últimas ", " ultimas ", " actualizaciones ", " novedades ",
        " lanzamiento ", " anuncio ", " videojuego ", " desarrollador ",
        " capítulo ", " capitulo ", " pregunta ", " publicadas ", " más ",
        " mas ", " para ", " una ", " sus ",
    )
    marcadores_en = (" the ", " is ", " of ", " and ", " in ", " was ", " are ", " with ")
    puntaje_es = sum(texto_l.count(m) for m in marcadores_es)
    puntaje_en = sum(texto_l.count(m) for m in marcadores_en)
    return puntaje_es > 0 and puntaje_es >= puntaje_en



def _validar_relevancia_wikipedia(termino: str, titulo: str, extracto: str) -> bool:
    similitud = difflib.SequenceMatcher(None, termino.lower(), titulo.lower()).ratio()
    if similitud >= 0.45:
        return True

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if not palabras_termino:
        return similitud >= 0.35

    texto_relevancia = f"{titulo} {extracto[:250]}".lower()
    coincidencias = sum(1 for p in palabras_termino if p in texto_relevancia)
    proporcion = coincidencias / len(palabras_termino)

    return proporcion >= 0.5


def _buscar_wikipedia(termino: str, max_candidatos: int = 4) -> str:
    try:
        resp_busqueda = requests.get(
            "https://es.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": termino,
                    "format": "json", "srlimit": max_candidatos},
            headers=_HEADERS_WIKIPEDIA,
            timeout=TIMEOUT_SEGUNDOS,
        )
        if resp_busqueda.status_code != 200:
            print(f"[BÚSQUEDA WIKI] Status {resp_busqueda.status_code} al buscar '{termino}'")
            return ""

        resultados = resp_busqueda.json().get("query", {}).get("search", [])
        if not resultados:
            print(f"[BÚSQUEDA WIKI] Sin resultados para: '{termino}'")
            return ""

        for indice, resultado in enumerate(resultados, start=1):
            titulo = resultado["title"]

            resp_resumen = requests.get(
                f"https://es.wikipedia.org/api/rest_v1/page/summary/{titulo}",
                headers=_HEADERS_WIKIPEDIA,
                timeout=TIMEOUT_SEGUNDOS,
            )
            if resp_resumen.status_code != 200:
                print(f"[BÚSQUEDA WIKI] Candidato #{indice} '{titulo}': resumen falló "
                      f"({resp_resumen.status_code}), se prueba el siguiente")
                continue

            data = resp_resumen.json()
            if data.get("type") == "disambiguation":
                print(f"[BÚSQUEDA WIKI] Candidato #{indice} '{titulo}' es desambiguación, se prueba el siguiente")
                continue

            extracto_crudo = data.get("extract") or ""
            if len(extracto_crudo) < 40:
                print(f"[BÚSQUEDA WIKI] Candidato #{indice} '{titulo}': extracto muy corto, se prueba el siguiente")
                continue

            if not _validar_relevancia_wikipedia(termino, titulo, extracto_crudo):
                print(f"[BÚSQUEDA WIKI] Candidato #{indice} '{titulo}' descartado por baja relevancia, "
                      f"se prueba el siguiente")
                continue

            print(f"[BÚSQUEDA WIKI] Candidato #{indice} '{titulo}' aceptado")
            return _limpiar_texto_extraido(extracto_crudo)

        print(f"[BÚSQUEDA WIKI] Ninguno de los {len(resultados)} candidato(s) para '{termino}' fue relevante")
        return ""
    except Exception as e:
        print(f"[ERROR WIKI] {type(e).__name__}: {e}")
        return ""



def _puntuar_candidato_ddg(cuerpo: str, href: str, termino: str) -> float:
    puntaje = 0.0
    longitud = len(cuerpo)

    if 120 <= longitud <= 500:
        puntaje += 3.0
    elif 60 <= longitud < 120 or 500 < longitud <= 800:
        puntaje += 1.5
    else:
        puntaje += 0.3

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if palabras_termino:
        palabras_cuerpo = set(re.findall(r'\w+', cuerpo.lower()))
        solapamiento = len(palabras_termino & palabras_cuerpo) / len(palabras_termino)
        puntaje += solapamiento * 4.0

    dominio = href.lower()
    if "wikipedia.org" in dominio:
        puntaje += 2.5
    elif any(d in dominio for d in ("wikidex", "fandom.com", "bulbapedia", "pokemondb")):
        puntaje += 1.5
    elif dominio.endswith((".gob.mx", ".edu", ".gov")):
        puntaje += 2.0

    if cuerpo and not (cuerpo[0].isupper() or cuerpo[0].isdigit()):
        puntaje -= 0.5

    return puntaje


def _recolectar_candidatos_ddg(termino: str, max_resultados: int, sufijo_busqueda: str,
                               permitir_no_espanol: bool) -> list:
    try:
        from ddgs import DDGS
        with DDGS() as motor:
            termino_mejorado = f"{termino} {sufijo_busqueda}"
            resultados = list(motor.text(termino_mejorado, region="mx-es", max_results=max_resultados))
    except Exception as e:
        print(f"[ERROR DDG] {type(e).__name__}: {e}")
        return []

    if not resultados:
        print(f"[BÚSQUEDA DDG] Sin resultados para: '{termino} {sufijo_busqueda}'")
        return []

    candidatos = []
    for r in resultados:
        href = (r.get("href") or "").lower()
        body = (r.get("body") or "").strip()
        preview = body[:80].replace("\n", " ")

        if not body or len(body) < 40:
            print(f"[DDG DESCARTADO] muy corto ({len(body)} chars) | {href}")
            continue
        if any(dominio in href for dominio in _DOMINIOS_BAJA_CALIDAD):
            print(f"[DDG DESCARTADO] dominio de baja calidad | {href}")
            continue
        if _es_boilerplate_navegacion(body):
            print(f"[DDG DESCARTADO] boilerplate de navegación | {href}")
            continue
        if _parece_spam_o_anuncio(body):
            print(f"[DDG DESCARTADO] parece spam/anuncio | {href}")
            continue
        if _parece_opinion_personal(body):
            print(f"[DDG DESCARTADO] parece opinión personal | {href}")
            continue
        if _parece_lista_palabras_clave(body):
            print(f"[DDG DESCARTADO] parece lista de keywords SEO | {href}")
            continue
        if not permitir_no_espanol and not _es_snippet_en_espanol(body):
            print(f"[DDG DESCARTADO] detectado como no-español | {href} | '{preview}'")
            continue

        puntaje = _puntuar_candidato_ddg(body, href, termino)
        candidatos.append((puntaje, href, body, preview))

    return candidatos


def _buscar_duckduckgo(termino: str, max_resultados: int = 5, sufijo_busqueda: str = "wiki",
                       permitir_no_espanol: bool = False) -> str:
    candidatos = _recolectar_candidatos_ddg(termino, max_resultados, sufijo_busqueda, permitir_no_espanol)
    if not candidatos:
        print(f"[BÚSQUEDA DDG] {'(sin filtro de idioma) ' if permitir_no_espanol else ''}"
              f"ningún candidato pasó los filtros para '{termino}'")
        return ""

    candidatos.sort(key=lambda c: c[0], reverse=True)
    puntaje_top, href_top, body_top, preview_top = candidatos[0]
    print(f"[DDG ACEPTADO] score={puntaje_top:.2f} de {len(candidatos)} candidato(s) válido(s) | "
          f"{href_top} | '{preview_top}'")
    return _limpiar_texto_extraido(body_top)


_PREFIJOS_CONVERSACIONALES = re.compile(
    r'^\s*(?:oye|ey|eh|hola|zerai|dime|me\s+puedes\s+decir|'
    r'podr[ií]as\s+decirme|podrias\s+decirme|sabes|a\s+ver|'
    r'qu[eé]\s+es|que\s+es|qui[eé]n\s+es|quien\s+es|cu[aá]l\s+es|'
    r'cual\s+es|cu[aá]nto\s+es|cuanto\s+es)\s+',
    re.IGNORECASE,
)


def _reescribir_consulta(consulta: str) -> str:
    """Quita prefijos conversacionales/vocativos antes de buscar."""
    t = (consulta or "").strip()
    anterior = None
    while anterior != t:
        anterior = t
        t = _PREFIJOS_CONVERSACIONALES.sub("", t, count=1)
    t = re.sub(r'\b(?:por favor|porfa|porfavor)\b', '', t, flags=re.IGNORECASE)
    t = re.sub(r'[¿?¡!]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip(" .,;:").strip("\"'")
    return t


def _tokens(texto: str) -> list:
    return re.findall(r"[a-záéíóúñ0-9]+", (texto or "").lower())


def puntuar_bm25(consulta: str, documentos: list, k1: float = 1.5,
                 b: float = 0.75) -> list:
    """BM25 propio (~sin dependencias). Devuelve un score por documento."""
    consulta_tokens = _tokens(consulta)
    docs_tokens = [_tokens(d) for d in documentos]
    n = len(docs_tokens)
    if n == 0 or not consulta_tokens:
        return [0.0] * n

    longitudes = [len(d) for d in docs_tokens]
    promedio = (sum(longitudes) / n) or 1.0

    df = {}
    for doc in docs_tokens:
        for t in set(doc):
            df[t] = df.get(t, 0) + 1

    import math
    scores = []
    for doc in docs_tokens:
        dl = len(doc) or 1
        tf = {}
        for t in doc:
            tf[t] = tf.get(t, 0) + 1
        score = 0.0
        for t in consulta_tokens:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
            denom = tf[t] + k1 * (1 - b + b * dl / promedio)
            score += idf * (tf[t] * (k1 + 1)) / denom
        scores.append(score)
    return scores


_DOMINIOS_CONFIABLES = (
    "wikipedia.org", ".edu", ".gov", ".gob", ".org", "rae.es",
)


def _heuristica_candidato(c) -> float:
    texto = f"{c.get('titulo', '')} {c.get('snippet', '')}"
    s = 0.0
    if _es_snippet_en_espanol(texto):
        s += 1.0
    if _parece_spam_o_anuncio(texto) or _es_boilerplate_navegacion(texto):
        s -= 2.0
    dominio = _dominio_de_url(c.get("url", ""))
    if any(d in dominio for d in _DOMINIOS_CONFIABLES):
        s += 1.0
    return s


def rerankear(consulta: str, candidatos: list, tope: int = 3) -> list:
    """Ordena candidatos por BM25 (0.6) + heurísticas (0.4) y corta a ``tope``."""
    candidatos = [c for c in (candidatos or []) if c.get("url")]
    if not candidatos:
        return []
    docs = [f"{c.get('titulo', '')} {c.get('snippet', '')} "
            f"{c.get('texto', '')}" for c in candidatos]
    bm25 = puntuar_bm25(consulta, docs)
    max_bm25 = max(bm25) or 1.0
    heur = [_heuristica_candidato(c) for c in candidatos]
    max_heur = max((abs(h) for h in heur), default=1.0) or 1.0
    for c, s, h in zip(candidatos, bm25, heur):
        c["_score"] = 0.6 * (s / max_bm25) + 0.4 * (h / max_heur)
    candidatos.sort(key=lambda c: c.get("_score", 0.0), reverse=True)
    return candidatos[:tope]


def _contexto_de_candidatos(consulta: str, candidatos: list):
    """Construye el contexto factual a partir del top rerankeado."""
    top = rerankear(consulta, candidatos, tope=3)
    if not top:
        return "", False
    lineas = []
    hay_espanol = False
    for c in top:
        dominio = _dominio_de_url(c.get("url", ""))
        titulo = (c.get("titulo") or "").strip()
        snippet = (c.get("snippet") or c.get("texto") or "").strip()
        if not snippet:
            continue
        if _es_snippet_en_espanol(snippet):
            hay_espanol = True
        etiqueta = f"[{dominio}] " if dominio else ""
        if titulo and titulo.lower() not in snippet.lower()[:80]:
            lineas.append(f"{etiqueta}{titulo}: {snippet}")
        else:
            lineas.append(f"{etiqueta}{snippet}")
    contexto = "\n".join(lineas)
    return contexto, (not hay_espanol)


def _contexto_pipeline(termino: str):
    """Contexto factual vía pipeline (motores + descarga + rerank híbrido).

    Devuelve:
    - ``None`` si el pipeline no está disponible o no hubo candidatos
      (el llamador puede usar la ruta legada).
    - ``""`` si corrió pero NO hay evidencia relevante (no se debe inventar).
    - el texto de contexto si hay evidencia.

    Siempre incluye el snippet del motor para cada fuente, de modo que sirve
    como respaldo si la descarga de la página falla o llega pobre.
    """
    if _pipeline is None or buscar_en_cadena is None:
        return None
    t0 = time.perf_counter()
    consulta = termino
    if _LLM_FN is not None:
        try:
            plan = _pipeline.planear(termino, _LLM_FN)
            queries = plan.get("queries") or []
            if queries:
                consulta = queries[0]
        except Exception:
            consulta = termino
    t_plan = int((time.perf_counter() - t0) * 1000)
    busy_ms = t_plan

    deadline = time.monotonic() + _pipeline.DEADLINE_RAPIDO
    t_buscar = time.perf_counter()
    try:
        candidatos = buscar_en_cadena(
            consulta, max_res=8,
            timeout_total=min(4.0, _pipeline.DEADLINE_RAPIDO)) or []
    except Exception:
        candidatos = []
    busy_ms += int((time.perf_counter() - t_buscar) * 1000)
    if not candidatos:
        print(f"[BÚSQUEDA t] planear={t_plan}ms buscar={busy_ms - t_plan}ms "
              f"sin candidatos")
        return None
    try:
        resultado = _pipeline.construir_contexto(
            consulta, candidatos, max_fuentes=5, permitir_descarga=True,
            max_paginas=3, deadline=deadline)
    except Exception:
        return None
    tiempos = resultado.get("tiempos", {}) or {}
    print(f"[BÚSQUEDA t] planear={t_plan}ms buscar={busy_ms - t_plan}ms "
          f"descargar={tiempos.get('descargar')}ms rankear={tiempos.get('rankear')}ms "
          f"total={busy_ms + int(tiempos.get('total', 0))}ms")
    if not resultado.get("ok"):
        return ""
    return resultado.get("contexto", "")


def _buscar_online(termino: str):
    termino = _reescribir_consulta(termino) or termino

    # Cadena nueva (SearXNG → Brave/Tavily → ddgs → Wikipedia).
    if buscar_en_cadena is not None:
        try:
            candidatos = buscar_en_cadena(termino, max_res=8) or []
        except Exception:
            candidatos = []
        if candidatos:
            contexto, fuente_no_espanola = _contexto_de_candidatos(
                termino, candidatos)
            if contexto:
                return contexto, fuente_no_espanola

    # Fallback: camino ddgs + Wikipedia previo (siempre disponible).
    contexto = _buscar_wikipedia(termino)
    if contexto:
        return contexto, False

    contexto = _buscar_duckduckgo(termino, max_resultados=8, sufijo_busqueda="wiki")
    if contexto:
        return contexto, False

    print("[BÚSQUEDA DDG] Reintentando con sesgo hacia español...")
    contexto = _buscar_duckduckgo(termino, max_resultados=8, sufijo_busqueda="en español")
    if contexto:
        return contexto, False

    print("[BÚSQUEDA DDG] Sin resultados en español, se permite fuente en inglés como último recurso...")
    contexto = _buscar_duckduckgo(termino, max_resultados=8, sufijo_busqueda="wiki", permitir_no_espanol=True)
    if contexto:
        return contexto, True

    return "", False


def _preparar_contexto(contexto: str, fuente_no_espanola: bool) -> str:
    if len(contexto) > MAX_CARACTERES_CONTEXTO:
        contexto = contexto[:MAX_CARACTERES_CONTEXTO].rsplit(" ", 1)[0] + "..."
    if fuente_no_espanola:
        contexto = f"[EN] {contexto}"
    return contexto

def _puntuar_calidad_receta(estructura: dict, termino: str) -> float:
    ingredientes = estructura.get("ingredientes") or []
    pasos = estructura.get("pasos") or []
    if not ingredientes or not pasos:
        return -999.0

    puntaje = 0.0
    puntaje += min(len(ingredientes), 12) * 0.6
    puntaje += min(len(pasos), 12) * 0.8

    promedio_paso = sum(len(p) for p in pasos) / len(pasos)
    if promedio_paso >= 80:
        puntaje += 3.0
    elif promedio_paso >= 40:
        puntaje += 1.5
    else:
        puntaje -= 1.0

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if palabras_termino:
        texto_ingredientes = " ".join(ingredientes).lower()
        palabras_presentes = set(re.findall(r'\w+', texto_ingredientes))
        solapamiento = len(palabras_termino & palabras_presentes) / len(palabras_termino)
        puntaje += solapamiento * 2.0

    return puntaje

def _puntuar_calidad_texto(texto: str, termino: str) -> float:
    if not texto:
        return -999.0

    es_ingles = texto.startswith("[EN]")
    texto_comparable = texto[4:].strip() if es_ingles else texto

    puntaje = 0.0
    longitud = len(texto_comparable)
    if 120 <= longitud <= 500:
        puntaje += 3.0
    elif 60 <= longitud < 120 or 500 < longitud <= 800:
        puntaje += 1.5
    else:
        puntaje += 0.3

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if palabras_termino:
        palabras_texto = set(re.findall(r'\w+', texto_comparable.lower()))
        solapamiento = len(palabras_termino & palabras_texto) / len(palabras_termino)
        puntaje += solapamiento * 4.0

    num_oraciones = len(_PATRON_ORACIONES.findall(texto_comparable))
    puntaje += min(num_oraciones, 4) * 0.5

    if texto_comparable.rstrip().endswith(('...', '…')):
        puntaje -= 2.0

    if es_ingles:
        puntaje -= 2.0

    return puntaje


def obtener_contexto_factual(consulta: str) -> str:
    conversion = intentar_conversion(consulta)
    if conversion:
        return conversion

    termino = _limpiar_termino(consulta)
    if not termino:
        return ""

    termino_valido = _termino_parece_valido(termino)
    if not termino_valido:
        print(f"[BÚSQUEDA] Término '{termino}' parece un resto de transcripción cortada "
              f"(muy corto o con puntuación suelta) -- no se guarda ni se compara contra "
              f"info_aprendida.json, para no contaminar el caché.")

    contexto_local = _buscar_en_info_aprendida(termino) if termino_valido else ""

    if not verificar_conexion():
        print("[BÚSQUEDA] Sin conexión a internet, se usa info_aprendida.json tal cual.")
        return contexto_local

    contexto_pipeline = _contexto_pipeline(termino)
    if contexto_pipeline is None:
        # Pipeline no disponible o sin candidatos: ruta legada.
        contexto_online_crudo, fuente_no_espanola = _buscar_online(termino)
        if not contexto_online_crudo:
            print("[BÚSQUEDA] Hay internet pero sin resultados nuevos, se usa lo guardado localmente.")
            return contexto_local
        contexto_online = _preparar_contexto(contexto_online_crudo, fuente_no_espanola)
    elif contexto_pipeline == "":
        # El pipeline corrió pero no halló evidencia relevante: NO inventar.
        # No se devuelve el caché local aquí para no arrastrar datos ajenos.
        print("[BÚSQUEDA] Sin evidencia relevante; no se responde con datos ajenos.")
        return ""
    else:
        # El pipeline ya dimensiona y limpia su contexto (hasta ~1500 chars).
        contexto_online = contexto_pipeline

    if not termino_valido:
        return contexto_online

    if not contexto_local:
        print(f"[INFO APRENDIDA] No había nada guardado para '{termino}', se guarda el resultado nuevo.")
        _guardar_dato_aprendido(termino, contexto_online)
        return contexto_online

    score_online = _puntuar_calidad_texto(contexto_online, termino)
    score_local = _puntuar_calidad_texto(contexto_local, termino)

    if score_online > score_local:
        print(f"[INFO APRENDIDA] El resultado de internet es mejor (online={score_online:.2f} > "
              f"guardado={score_local:.2f}). Se actualiza '{termino}'.")
        _guardar_dato_aprendido(termino, contexto_online)
        return contexto_online

    print(f"[INFO APRENDIDA] Se conserva lo ya guardado para '{termino}' "
          f"(guardado={score_local:.2f} >= online={score_online:.2f}).")
    return contexto_local


_MAX_FUENTES_INVESTIGACION = 4
_MAX_CHARS_FRAGMENTO_INVESTIGACION = 950
_MAX_CHARS_PAGINA_INVESTIGACION = 1_200_000
_TIMEOUT_INVESTIGACION = 5.0

_DOMINIOS_INVESTIGACION_BAJA_CALIDAD = (
    "tripadvisor", "pinterest", "facebook", "quora", "reddit",
    "amazon.", "mercadolibre", "youtube.com", "twitter.com", "x.com",
)

# Ni siquiera se intenta descargar: requieren login, son tiendas o redes
# sociales. Evita timeouts y respuestas 403/999 que solo hacen perder tiempo.
_DOMINIOS_NO_DESCARGAR = _DOMINIOS_INVESTIGACION_BAJA_CALIDAD + (
    "linkedin.com", "play.google", "apps.apple", "instagram.com",
    "tiktok.com", "threads.net", "telegram", "wa.me", "whatsapp",
    "google.com/maps", "booking.com", "ebay.", "aliexpress", "temu.",
)


def _codificar_url(url: str) -> str:
    """Codifica caracteres no ASCII del path (ej. 'ó') para evitar 404."""
    try:
        partes = urlsplit(url)
        ruta = quote(partes.path, safe="/%")
        return urlunsplit((partes.scheme, partes.netloc, ruta,
                           partes.query, partes.fragment))
    except Exception:
        return url


def _url_bloqueada_para_descarga(url: str) -> bool:
    bajo = (url or "").lower()
    try:
        partes = urlsplit(bajo)
    except ValueError:
        return True
    return (partes.scheme not in ("http", "https") or not partes.hostname
            or bool(partes.username or partes.password)
            or any(d in bajo for d in _DOMINIOS_NO_DESCARGAR))


def _enlace_publico_investigacion(url):
    """Los enlaces propuestos deben resolver a una página HTTPS pública."""
    import ipaddress

    try:
        partes = urlsplit(url)
        if (partes.scheme != "https" or not partes.hostname or partes.username
                or partes.password or partes.port not in (None, 443)):
            return False
        direcciones = socket.getaddrinfo(partes.hostname, 443, type=socket.SOCK_STREAM)
        return bool(direcciones) and all(ipaddress.ip_address(info[4][0]).is_global for info in direcciones)
    except (OSError, ValueError):
        return False


def _relevancia_simple(consulta: str, texto: str) -> float:
    """Fracción de palabras clave de la consulta presentes en el texto."""
    claves = _palabras_clave_investigacion(consulta)
    if not claves:
        return 0.0
    presentes = set(re.findall(r'[a-záéíóúñ0-9]+', (texto or "").lower()))
    return len(claves & presentes) / len(claves)


def _construir_variantes_investigacion(termino: str) -> list:
    """Pares (query, etiqueta) ordenados por prioridad de búsqueda."""
    variantes = []
    palabras = [p for p in (termino or "").split() if p]
    contenido = [p for p in palabras
                 if p not in _STOPWORDS_INVESTIGACION and len(p) > 2]
    temporal = bool(contenido) and any(p in termino for p in (
        "año", "años", "ano", "anos", "ultimo", "último", "ultimos",
        "últimos", "reciente", "recientes"))
    # 1) La consulta natural primero: como en Google, suele resolver sin
    # degradar el término a una sola palabra genérica.
    variantes.append((termino, "término directo"))
    # 2) Listado completo genérico (sirve para premios, rankings, deportes...).
    if contenido:
        variantes.append((f"todos los {' '.join(contenido[:4])}", "listado completo"))
    # 3) Búsquedas por año (deterministas) y lista de años si es temporal.
    if temporal:
        from datetime import datetime as _dt
        anio = _dt.now().year
        anios = " ".join(str(anio - 1 - i) for i in range(5))
        for i in range(5):
            y = anio - 1 - i
            variantes.append((f"{' '.join(contenido[:3])} {y}", f"año {y}"))
        variantes.append((f"lista {' '.join(contenido[:4])} {anios}", "lista de años"))
    # 4) Frase exacta solo si es corta.
    if 2 <= len(palabras) <= 4:
        variantes.append((f'"{termino}"', "frase exacta"))
    if len(palabras) > 4 and contenido:
        variantes.append((" ".join(contenido[:4]), "núcleo"))
    if len(palabras) <= 4:
        for sufijo in ("información", "wiki"):
            variantes.append((f"{termino} {sufijo}", sufijo))

    vistos, salida = set(), []
    for query, etiqueta in variantes:
        query = (query or "").strip()
        if query and query not in vistos:
            vistos.add(query)
            salida.append((query, etiqueta))
    return salida

_STOPWORDS_INVESTIGACION = {
    "para", "con", "del", "de", "la", "el", "los", "las", "un", "una",
    "y", "al", "a", "en", "que", "es", "son", "como", "cómo", "cuál",
    "cual", "sobre", "acerca", "por", "favor", "porfa", "quiero",
    "necesito", "dame", "busca", "buscar", "investiga", "investigar",
    "investigación", "investigacion", "información", "informacion",
    "detalles", "todo", "todos", "todas", "me", "mi", "su", "sus",
    "hazme", "realiza", "genera", "dime",
    # temporales y cantidades: no aportan al tema central
    "ultimo", "último", "ultimos", "últimos", "ultima", "última",
    "ultimas", "últimas", "ano", "año", "anos", "años", "mes", "meses",
    "semana", "semanas", "dia", "día", "dias", "días", "reciente",
    "recientes", "actual", "actuales", "dos", "tres", "cuatro", "cinco",
    "seis", "siete", "ocho", "nueve", "diez",
}


def _limpiar_consulta_investigacion(consulta: str) -> str:
    texto = (consulta or "").lower().strip(" ?¿.!")
    texto = re.sub(
        r'\b(?:'
        r'investiga(?:r|me)?|investigación|investigacion|investiga|'
        r'busca(?:r|me)?|dame|quiero|necesito|información|informacion|'
        r'detalles|todo|sobre|acerca\s+de|por\s+favor|porfa|hazme|'
        r'realiza|genera|dime'
        r')\b',
        ' ',
        texto,
        flags=re.IGNORECASE
    )
    texto = _PREFIJOS_PREGUNTA.sub(' ', texto)
    texto = re.sub(r'\s+', ' ', texto).strip(" ,.;:!?¡¿")
    return texto or (consulta or "").strip()


def _palabras_clave_investigacion(consulta: str) -> set:
    palabras = re.findall(r'[a-záéíóúñ0-9]+', (consulta or '').lower())
    return {
        p for p in palabras
        if len(p) > 2 and p not in _STOPWORDS_INVESTIGACION
    }


def _normalizar_texto_investigacion(texto: str) -> str:
    if not texto:
        return ""
    texto = re.sub(r'\s+', ' ', texto)
    texto = re.sub(r'\.{3,}', '...', texto)
    return texto.strip()


def _extraer_fragmento_relevante(
        texto: str,
        consulta: str,
        max_chars: int = _MAX_CHARS_FRAGMENTO_INVESTIGACION
) -> str:
    texto = _normalizar_texto_investigacion(texto)
    if not texto:
        return ""

    if len(texto) <= max_chars:
        return texto

    palabras = sorted(
        _palabras_clave_investigacion(consulta),
        key=len,
        reverse=True
    )

    texto_lower = texto.lower()
    mejor_idx = -1

    for palabra in palabras:
        idx = texto_lower.find(palabra)
        if idx != -1:
            mejor_idx = idx
            break

    if mejor_idx == -1:
        fragmento = texto[:max_chars]
    else:
        inicio = max(0, mejor_idx - 220)
        fragmento = texto[inicio:inicio + max_chars]

    fragmento = fragmento.strip()

    if len(fragmento) == max_chars:
        fragmento = fragmento.rsplit(' ', 1)[0].rstrip(',;:') + "..."

    return fragmento


def _extraer_texto_pagina_con_titulo(
        url: str,
        timeout: float = _TIMEOUT_INVESTIGACION,
        *, redirigir=True
):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (ZeraiME investigador local)"
        }
        resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=redirigir)

        if resp.status_code != 200:
            print(f"[INVESTIGACION] Descartado {url} status {resp.status_code}")
            return "", ""

        content_type = resp.headers.get("Content-Type", "")
        if "text/html" not in content_type and "text/plain" not in content_type:
            print(f"[INVESTIGACION] Descartado {url} por Content-Type {content_type}")
            return "", ""

        if len(resp.text) > _MAX_CHARS_PAGINA_INVESTIGACION:
            print(f"[INVESTIGACION] Descartado {url} por tamaño {len(resp.text)}")
            return "", ""

        titulo, texto = _extraer_html_inteligente(resp.text, url)
        return titulo, texto

    except Exception as e:
        print(f"[INVESTIGACION] Error descargando {url}: {type(e).__name__}: {e}")
        return "", ""


def _dominio_de_url(url: str) -> str:
    try:
        sin_protocolo = url.split("//", 1)[1]
        return sin_protocolo.split("/", 1)[0].lower()
    except Exception:
        return url[:40]


def _score_fuente_investigacion(
        titulo: str,
        fragmento: str,
        url: str,
        consulta: str
) -> float:
    puntaje = 0.0
    largo = len(fragmento)

    if 180 <= largo <= 1300:
        puntaje += 3.0
    elif 100 <= largo < 180 or 1300 < largo <= 1800:
        puntaje += 1.5
    else:
        puntaje += 0.3

    palabras = _palabras_clave_investigacion(consulta)
    if palabras:
        texto_score = f"{titulo} {fragmento[:700]}".lower()
        coincidencias = sum(1 for p in palabras if p in texto_score)
        puntaje += (coincidencias / len(palabras)) * 5.0

    dominio = _dominio_de_url(url)

    if "wikipedia.org" in dominio:
        puntaje += 3.0
    elif dominio.endswith((".edu", ".gov", ".gob.mx", ".org")):
        puntaje += 2.0
    elif any(x in dominio for x in ("wikidex", "fandom.com", "bulbapedia", "pokemondb")):
        puntaje += 1.0

    if not _es_snippet_en_espanol(fragmento):
        puntaje -= 1.5

    if any(d in url.lower() for d in _DOMINIOS_INVESTIGACION_BAJA_CALIDAD):
        puntaje -= 2.0

    return puntaje


def _contenido_similar_investigacion(
        texto_a: str,
        texto_b: str,
        umbral: float = 0.74
) -> bool:
    if not texto_a or not texto_b:
        return False

    return difflib.SequenceMatcher(
        None,
        texto_a[:800],
        texto_b[:800]
    ).ratio() >= umbral


def _buscar_wikipedia_investigacion(
        consulta: str,
        max_resultados: int = 2
) -> list:
    termino = _limpiar_consulta_investigacion(consulta)
    fuentes = []

    try:
        resp = _wikipedia_get(
            "https://es.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": termino,
                "format": "json",
                "srlimit": max_resultados
            },
        )

        if resp.status_code != 200:
            print(f"[INVESTIGACION] Wikipedia búsqueda status {resp.status_code}")
            return []

        resultados = resp.json().get("query", {}).get("search", [])

        for indice, resultado in enumerate(resultados, start=1):
            titulo = resultado.get("title", "")
            if not titulo:
                continue

            try:
                resp_resumen = _wikipedia_get(
                    f"https://es.wikipedia.org/api/rest_v1/page/summary/{titulo}",
                )

                if resp_resumen.status_code != 200:
                    print(
                        f"[INVESTIGACION] Wikipedia candidato #{indice} falló summary: {titulo}"
                    )
                    continue

                data = resp_resumen.json()

                if data.get("type") == "disambiguation":
                    print(
                        f"[INVESTIGACION] Wikipedia candidato #{indice} es desambiguación: {titulo}"
                    )
                    continue

                extracto = _normalizar_texto_investigacion(
                    data.get("extract") or ""
                )

                if len(extracto) < 80:
                    print(
                        f"[INVESTIGACION] Wikipedia candidato #{indice} extracto corto: {titulo}"
                    )
                    continue

                if not _validar_relevancia_wikipedia(
                        termino,
                        titulo,
                        extracto
                ):
                    print(
                        f"[INVESTIGACION] Wikipedia candidato #{indice} poco relevante: {titulo}"
                    )
                    continue

                url = (
                    data.get("content_urls", {})
                    .get("desktop", {})
                    .get("page", "")
                )
                if not url:
                    url = f"https://es.wikipedia.org/wiki/{titulo.replace(' ', '_')}"

                fragmento = _extraer_fragmento_relevante(
                    extracto,
                    consulta,
                    _MAX_CHARS_FRAGMENTO_INVESTIGACION
                )

                if not fragmento:
                    continue

                if not _fuente_es_pertinente(consulta, titulo, url, fragmento):
                    print(
                        f"[INVESTIGACION] Wikipedia candidato #{indice} descartado "
                        f"por no corresponder al tema exacto: {titulo}"
                    )
                    continue

                fuentes.append({
                    "titulo": titulo,
                    "url": url,
                    "dominio": _dominio_de_url(url),
                    "fragmento": fragmento,
                    "tipo": "wikipedia",
                    "score": _score_fuente_investigacion(
                        titulo,
                        fragmento,
                        url,
                        consulta
                    ),
                })

                print(
                    f"[INVESTIGACION] Wikipedia candidato #{indice} aceptado: {titulo}"
                )

            except Exception as e:
                print(
                    f"[INVESTIGACION] Error Wikipedia candidato {titulo}: "
                    f"{type(e).__name__}: {e}"
                )

    except Exception as e:
        print(f"[INVESTIGACION] Error general Wikipedia: {type(e).__name__}: {e}")

    return fuentes


def _agregar_fuente_investigacion(
        fuentes: list,
        urls_vistas: set,
        candidato: dict,
        max_fuentes: int
) -> bool:
    if len(fuentes) >= max_fuentes:
        return False

    url = candidato.get("url", "")
    if not url or url in urls_vistas:
        return False

    for existente in fuentes:
        if _contenido_similar_investigacion(
                existente.get("fragmento", ""),
                candidato.get("fragmento", "")
        ):
            print(
                f"[INVESTIGACION] Fuente descartada por similitud con {existente.get('url')}"
            )
            return False

    urls_vistas.add(url)
    fuentes.append(candidato)
    print(
        f"[INVESTIGACION] Fuente agregada ({len(fuentes)}/{max_fuentes}): {url}"
    )
    return True


_UMBRAL_RELEVANCIA_INVESTIGACION = 0.34
_RELEVANCIA_CACHE = {}


def _normalizar_relevancia(texto):
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s.casefold())
    return " ".join(s.split())


def _claves_relevancia(consulta):
    return {
        p for p in _normalizar_relevancia(consulta).split()
        if len(p) > 2 and p not in _STOPWORDS_INVESTIGACION
    }


def _relevancia_llm(consulta, titulo, url, texto):
    """Pregunta al LLM corto si la fuente trata del tema exacto solicitado."""
    if _LLM_FN is None:
        return None
    clave = (consulta, url)
    if clave in _RELEVANCIA_CACHE:
        return _RELEVANCIA_CACHE[clave]
    prompt = (
        "Eres un verificador de fuentes. Decide si la fuente trata EXACTAMENTE "
        "del tema solicitado, incluida la misma entidad, institución, persona, "
        "ciudad o ubicación. Rechaza homónimos, otra sede, otra institución con "
        "nombre parecido y páginas genéricas.\n\n"
        f"Tema solicitado: {consulta}\n"
        f"Título: {titulo}\n"
        f"URL: {url}\n"
        f"Texto: {str(texto or '')[:1200]}\n\n"
        'Responde SOLO JSON: {"relevante": true} o {"relevante": false}.'
    )
    try:
        respuesta = str(_LLM_FN(prompt) or "").strip()
    except Exception:
        return None
    m = re.search(r'"relevante"\s*:\s*(true|false)', respuesta, re.I)
    if m:
        valor = m.group(1).lower() == "true"
    else:
        bajo = respuesta.lower()
        if re.match(r"^\s*(no|nunca|falso)\b", bajo):
            valor = False
        elif re.match(r"^\s*(s[ií]|verdadero)\b", bajo):
            valor = True
        else:
            valor = None
    if valor is not None:
        _RELEVANCIA_CACHE[clave] = valor
    return valor


def _fuente_es_pertinente(consulta, titulo, url, texto, claves_core=None):
    """Gate estricto por entidad y, si hay API, confirmación del LLM."""
    claves = _claves_relevancia(consulta) or set(claves_core or ())
    if not claves:
        return True
    cuerpo = _normalizar_relevancia(f"{titulo} {url} {texto}")
    presentes = sum(1 for clave in claves if clave in cuerpo)
    necesarias = max(1, (len(claves) * 3 + 3) // 4)
    if presentes == 0:
        return False
    if _LLM_FN is None and presentes < necesarias:
        return False
    veredicto = _relevancia_llm(consulta, titulo, url, texto)
    if veredicto is None:
        return presentes >= necesarias
    return veredicto


def _relevancia_claves(claves, texto: str) -> float:
    if not claves:
        return 1.0
    claves_norm = {_normalizar_relevancia(c) for c in claves if c}
    presentes = set(_normalizar_relevancia(texto).split())
    return len(claves_norm & presentes) / len(claves_norm)


def _score_candidato_inv(titulo: str, url: str, snippet: str, claves) -> float:
    """Puntúa un candidato para investigación: relevancia + señales de listado."""
    texto = f"{titulo} {snippet}"
    score = _relevancia_claves(claves, texto)
    low = texto.lower()
    url_low = (url or "").lower()
    if "wikipedia.org" in url_low:
        score += 0.3            # artículos de referencia
    if "github.com/" in url_low and "/search" not in url_low:
        score += 0.35           # perfiles de GitHub (coincidan o no el título)
    if any(k in low for k in ("lista", "todos los", "historia", "historial",
                              "ganadores del goty", "año por año", "por año")):
        score += 0.25           # listados históricos completos
    if any(k in low for k in ("2025", "2026")) and "lista" not in low:
        score -= 0.1            # noticia de un solo año
    return score


def _candidatos_variante(query: str, permitir_no_espanol: bool = False,
                         max_resultados: int = 6, claves_core=None, *, fallback=True) -> list:
    """Candidatos para investigación vía la cadena nueva; si no, ddgs.

    El gate de relevancia usa el TEMA CENTRAL (``claves_core``), no la
    variante, para no colar páginas no relacionadas (ej. "los últimos años").
    """
    claves = claves_core or _palabras_clave_investigacion(query)
    query_limpia = (_reescribir_consulta(query) or query) if fallback else query
    salida = []
    if buscar_en_cadena is not None:
        try:
            res = buscar_en_cadena(query_limpia, max_res=max_resultados) or []
        except Exception:
            res = []
        for c in res:
            href = (c.get("url") or "").strip()
            if not href:
                continue
            body = (c.get("snippet") or c.get("titulo") or "").strip()
            titulo = (c.get("titulo") or "").strip()
            if not permitir_no_espanol and not _es_snippet_en_espanol(body):
                continue
            # El gate mezcla relevancia por palabras clave + señales fuertes
            # (perfil de GitHub, Wikipedia, listados). NO filtra por idioma.
            score = _score_candidato_inv(titulo, href, body, claves)
            if score < _UMBRAL_RELEVANCIA_INVESTIGACION:
                continue
            salida.append((score, href, body, body[:80]))
        if salida or not fallback:
            return salida

    filtrados = []
    vistos = set()
    for permitir in (False, True):
        for puntaje, href, body, preview in _recolectar_candidatos_ddg(
                query_limpia, max_resultados, "", permitir):
            if href in vistos:
                continue
            score = puntaje * 0.1 + _score_candidato_inv("", href, body, claves)
            if score < _UMBRAL_RELEVANCIA_INVESTIGACION:
                continue
            vistos.add(href)
            filtrados.append((score, href, body, preview))
    return filtrados


_NOTICIAS_HINTS = (
    "news", "noticias", "reuters", "apnews", "efe", "bbc", "cnn", "forbes",
    "bloomberg", "ign.com", "gamespot", "eurogamer", "polygon", "kotaku",
    "theverge", "3djuegos", "vandal", "nintenderos", "levelup", "milenio",
    "eluniversal", "record.com.mx", "infobae", "xataka", "genbeta",
)
_NOTICIAS_MARCADORES = (
    "remake", "remaster", "anuncio", "anunció", "lanzamiento", "nuevo",
    "nueva", "noticia", "news", "trailer", "rumor", "filtración",
    "filtracion", "actualización", "actualizacion", "dlc",
)


def _score_candidato_noticia(titulo, url, body, claves):
    from datetime import datetime

    score = _score_candidato_inv(titulo, url, body, claves)
    texto = f"{titulo} {body}".lower()
    url_low = (url or "").lower()
    if any(h in url_low or h in texto for h in _NOTICIAS_HINTS):
        score += 0.2
    if any(m in texto for m in _NOTICIAS_MARCADORES):
        score += 0.12
    anio = datetime.now().year
    if str(anio) in texto or str(anio - 1) in texto:
        score += 0.1
    if "wikipedia.org" in url_low or "github.com" in url_low:
        score -= 2.0
    return score


def _candidatos_noticia(query, permitir_no_espanol=False, max_resultados=6,
                        claves_core=None):
    claves = claves_core or _palabras_clave_investigacion(query)
    salida = []
    vistos = set()
    if buscar_en_cadena is not None:
        try:
            resultados = buscar_en_cadena(query, max_res=max_resultados) or []
        except Exception:
            resultados = []
        for c in resultados:
            href = (c.get("url") or "").strip()
            if not href or href in vistos:
                continue
            titulo = (c.get("titulo") or "").strip()
            body = (c.get("snippet") or titulo or "").strip()
            if "wikipedia.org" in href.lower() or "github.com" in href.lower():
                continue
            if not permitir_no_espanol and not _es_snippet_en_espanol(body):
                continue
            score = _score_candidato_noticia(titulo, href, body, claves)
            if score < _UMBRAL_RELEVANCIA_INVESTIGACION:
                continue
            vistos.add(href)
            salida.append((score, href, body, body[:80]))
        if salida:
            return salida

    for permitir in ((False, True) if permitir_no_espanol else (False,)):
        for puntaje, href, body, preview in _recolectar_candidatos_ddg(
                query, max_resultados, "", permitir):
            if href in vistos:
                continue
            if "wikipedia.org" in href.lower() or "github.com" in href.lower():
                continue
            score = (puntaje * 0.1
                     + _score_candidato_noticia("", href, body, claves))
            if score < _UMBRAL_RELEVANCIA_INVESTIGACION:
                continue
            vistos.add(href)
            salida.append((score, href, body, preview))
    return salida


def obtener_investigacion_profunda(
        consulta: str,
        max_fuentes: int = _MAX_FUENTES_INVESTIGACION,
        callback_progreso=None,
        *, lectura_completa=False, consultas=(), enlaces=(),
        consultas_extra=(), permitir_ingles=True
) -> dict:
    from services.run_context import comprobar

    consulta = (consulta or "").strip()
    max_fuentes_total = max_fuentes
    reserva_recientes = min(2, max(1, max_fuentes // 4)) if consultas_extra else 0
    max_fuentes_tema = max(2, max_fuentes - reserva_recientes)

    def _avisar(texto: str):
        if callback_progreso is None:
            return
        try:
            callback_progreso(texto)
        except Exception:
            pass

    print(f"[INVESTIGACION] ===== Iniciando investigación: '{consulta}' =====")

    if not consulta:
        return {
            "ok": False,
            "error": "La consulta de investigación está vacía."
        }

    comprobar()
    if not lectura_completa and not verificar_conexion():
        return {
            "ok": False,
            "error": "No hay conexión a internet para investigar."
        }

    fuentes = []
    urls_vistas = set()
    urls_intentadas = set()
    snippets_usados = [0]

    termino = _limpiar_consulta_investigacion(consulta)
    print(f"[INVESTIGACION] Término normalizado: '{termino}'")
    # Preguntas temporales ("últimos N años") necesitan más fuentes (una por
    # edición) para completar el dato con honestidad.
    if any(p in termino for p in ("año", "años", "ano", "anos", "ultimo",
                                  "último", "ultimos", "últimos", "reciente",
                                  "recientes")):
        max_fuentes = max(max_fuentes, 6)
    max_fuentes_total = max(max_fuentes_total, max_fuentes)
    max_fuentes = max(2, max_fuentes_total - reserva_recientes)
    # Tema central para el gate de relevancia (todas las variantes se juzgan
    # contra estas palabras clave, no contra su propia consulta).
    claves_core = _palabras_clave_investigacion(termino)

    if not lectura_completa:
        _avisar("Consultando Wikipedia")
        for fuente_wiki in _buscar_wikipedia_investigacion(termino, max_resultados=2):
            if _agregar_fuente_investigacion(fuentes, urls_vistas, fuente_wiki, max_fuentes):
                _avisar(f"{len(fuentes)}/{max_fuentes} fuentes")
    if fuentes:
        _avisar(f"{len(fuentes)} fuentes encontradas")

    # Preguntas temporales: 1 fuente por variante-año para cubrir cada edición.
    _es_temporal = any(p in termino for p in (
        "año", "años", "ano", "anos", "ultimo", "último", "ultimos",
        "últimos", "reciente", "recientes"))
    _max_por_variante = 1 if _es_temporal else max_fuentes

    def _procesar(query: str, etiqueta: str, permitir_no_espanol: bool = False,
                  penalizacion: float = 0.0, tipo: str = "web", cupo=None,
                  directos=(), categoria: str = "tema"):
        comprobar()
        if len(fuentes) >= max_fuentes:
            return
        _avisar(f"Buscando: {etiqueta}")
        print(f"[INVESTIGACION] Buscando ({etiqueta}): '{query}'")
        if directos:
            candidatos = [(1.0, url, "", "") for url in directos]
        elif str(categoria).startswith("noticia"):
            candidatos = _candidatos_noticia(
                query, permitir_no_espanol=permitir_no_espanol,
                claves_core=None if lectura_completa else claves_core)
        else:
            candidatos = _candidatos_variante(
                query, permitir_no_espanol=permitir_no_espanol,
                claves_core=None if lectura_completa else claves_core,
                fallback=not lectura_completa)
        if not candidatos:
            print("[INVESTIGACION] Sin candidatos.")
            return

        candidatos.sort(key=lambda c: c[0], reverse=True)
        agregadas_aqui = 0

        for puntaje_snippet, href, body, preview in candidatos[:5]:
            comprobar()
            if len(fuentes) >= max_fuentes or agregadas_aqui >= (cupo or _max_por_variante):
                break

            if href in urls_vistas or href in urls_intentadas:
                continue

            if _url_bloqueada_para_descarga(href):
                print(f"[INVESTIGACION] Descartado dominio bloqueado: {href}")
                urls_intentadas.add(href)
                continue
            if directos and not _enlace_publico_investigacion(href):
                continue

            urls_intentadas.add(href)
            _avisar(f"Leyendo fuente {len(fuentes) + 1}/{max_fuentes}")
            print(f"[INVESTIGACION] Leyendo página: {href}")

            titulo_pagina, texto_pagina = _extraer_texto_pagina_con_titulo(
                _codificar_url(href), **({"redirigir": False} if directos else {}))
            comprobar()

            titulo = titulo_pagina or body[:80] or _dominio_de_url(href)

            fragmento = ""
            if texto_pagina:
                texto_inicial = texto_pagina[:700]
                if (_es_boilerplate_navegacion(texto_inicial)
                        or _parece_spam_o_anuncio(texto_inicial)
                        or _parece_opinion_personal(texto_inicial)
                        or _parece_lista_palabras_clave(texto_inicial)):
                    print(f"[INVESTIGACION] Descartado por ruido: {href}")
                    continue
                fragmento = _extraer_fragmento_relevante(
                    texto_pagina, consulta, _MAX_CHARS_FRAGMENTO_INVESTIGACION)

            if len(fragmento) < 120:
                if lectura_completa:
                    continue
                # La descarga falló o no dio texto: usar el snippet de DDG
                # como fuente débil (máximo 2) en vez de perder el dato.
                if snippets_usados[0] >= 2:
                    continue
                frag_snip = _extraer_fragmento_relevante(
                    body, consulta, _MAX_CHARS_FRAGMENTO_INVESTIGACION)
                if len(frag_snip) < 120:
                    print(f"[INVESTIGACION] Sin texto útil en: {href}")
                    continue
                candidato = {
                    "titulo": _normalizar_texto_investigacion(titulo)[:160],
                    "url": href,
                    "dominio": _dominio_de_url(href),
                    "fragmento": frag_snip,
                    "tipo": "snippet",
                    "categoria": categoria,
                    "score": (_score_fuente_investigacion(
                        titulo, frag_snip, href, consulta)
                        + puntaje_snippet * 0.25 + penalizacion - 2.0),
                }
                if not _fuente_es_pertinente(
                        consulta, titulo, href, frag_snip, claves_core):
                    print(f"[INVESTIGACION] Fuente descartada por tema: {href}")
                    continue
                if _agregar_fuente_investigacion(
                        fuentes, urls_vistas, candidato, max_fuentes):
                    snippets_usados[0] += 1
                    agregadas_aqui += 1
                    _avisar(f"{len(fuentes)}/{max_fuentes} fuentes")
                continue

            # El snippet del buscador suele traer el dato clave (nombre,
            # ubicación, bio) que la página no expone: se antepone siempre.
            if not lectura_completa and body and body.strip() and body.strip()[:60].lower() not in \
                    fragmento.lower():
                fragmento = (body.strip() + "\n" + fragmento)[
                    :_MAX_CHARS_FRAGMENTO_INVESTIGACION]

            score = (_score_fuente_investigacion(
                titulo, fragmento, href, consulta)
                + puntaje_snippet * 0.25 + penalizacion)

            candidato = {
                "titulo": _normalizar_texto_investigacion(titulo)[:160],
                "url": href,
                "dominio": _dominio_de_url(href),
                "fragmento": fragmento,
                "tipo": tipo,
                "categoria": categoria,
                "score": score,
            }
            if lectura_completa:
                candidato["contenido"] = texto_pagina
            elif texto_pagina:
                candidato["contenido"] = texto_pagina[:12000]

            if not _fuente_es_pertinente(
                    consulta, titulo, href, fragmento, claves_core):
                print(f"[INVESTIGACION] Fuente descartada por tema: {href}")
                continue

            if _agregar_fuente_investigacion(
                    fuentes, urls_vistas, candidato, max_fuentes):
                agregadas_aqui += 1
                _avisar(f"{len(fuentes)}/{max_fuentes} fuentes")

    if lectura_completa:
        if enlaces:
            _procesar(termino, "enlaces primarios", cupo=2, directos=enlaces)
        for query in dict.fromkeys((*consultas, termino[:180])):
            _procesar(query, "búsqueda web", cupo=2)
    else:
        if enlaces:
            _procesar(termino, "fuentes originales", cupo=2, directos=enlaces)
        for query, etiqueta in _construir_variantes_investigacion(termino):
            if len(fuentes) >= max_fuentes:
                break
            _procesar(query, etiqueta)

    # Refinamiento: si sigue pobre, buscar el núcleo de la entidad.
    if not lectura_completa and len(fuentes) < 2:
        palabras = [p for p in termino.split() if p]
        nucleo = " ".join(palabras[:3])
        if nucleo and nucleo != termino:
            print(f"[INVESTIGACION] Refinando con núcleo: '{nucleo}'")
            _procesar(f'"{nucleo}"', "núcleo exacto")
            _procesar(f"{nucleo} biografía", "núcleo biografía")

    if not lectura_completa and consultas_extra:
        max_fuentes = max_fuentes_total
        for query, etiqueta, categoria in consultas_extra:
            if len(fuentes) >= max_fuentes:
                break
            _procesar(query, etiqueta,
                      permitir_no_espanol=str(categoria).endswith("_en"),
                      cupo=1, categoria=str(categoria))

    # Último recurso: fuentes en inglés (penalizadas).
    if not lectura_completa and len(fuentes) < 2 and permitir_ingles:
        print(
            "[INVESTIGACION] Muy pocas fuentes en español, "
            "intentando inglés como último recurso."
        )
        _procesar(f"{termino} information", "inglés",
                  permitir_no_espanol=True, penalizacion=-1.0, tipo="web_en",
                  categoria="tema_en")

    fuentes.sort(key=lambda f: f.get("score", 0), reverse=True)
    fuentes = fuentes[:max_fuentes_total]
    for fuente in fuentes:
        fuente.setdefault("categoria", "tema")

    if not fuentes:
        print("[INVESTIGACION] No se consiguió ninguna fuente válida.")
        return {
            "ok": False,
            "error": "No encontré fuentes confiables para esa investigación."
        }

    lineas_contexto = []

    for i, fuente in enumerate(fuentes, start=1):
        fuente["id"] = i
        lineas_contexto.append(
            f"[FUENTE {i}] {fuente.get('titulo') or fuente.get('dominio')}\n"
            f"{fuente.get('fragmento', '')}"
        )

    contexto = "\n\n".join(lineas_contexto)

    print(
        f"[INVESTIGACION] ===== Investigación recolectada: "
        f"{len(fuentes)} fuentes, {len(contexto)} chars de contexto ====="
    )

    return {
        "ok": True,
        "consulta": consulta,
        "termino": termino,
        "fuentes": fuentes,
        "contexto": contexto,
    }
