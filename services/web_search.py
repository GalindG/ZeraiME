import re
import time
import socket
import threading
import requests
import difflib
import json
import os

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
    r'historia\s+de|'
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

# ==========================================
# CONVERSIÓN DE UNIDADES Y MONEDAS
# ==========================================

# Factor de conversión hacia una unidad base por categoría (metros, gramos, mililitros)
_UNIDADES = {
    # longitud (base: metro)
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

    # masa (base: gramo)
    "miligramo": ("masa", 0.001), "miligramos": ("masa", 0.001),
    "gramo": ("masa", 1.0), "gramos": ("masa", 1.0),
    "kilogramo": ("masa", 1000.0), "kilogramos": ("masa", 1000.0),
    "kilo": ("masa", 1000.0), "kilos": ("masa", 1000.0),
    "tonelada": ("masa", 1_000_000.0), "toneladas": ("masa", 1_000_000.0),
    "libra": ("masa", 453.592), "libras": ("masa", 453.592),
    "onza": ("masa", 28.3495), "onzas": ("masa", 28.3495),

    # volumen (base: mililitro)
    "mililitro": ("volumen", 1.0), "mililitros": ("volumen", 1.0),
    "litro": ("volumen", 1000.0), "litros": ("volumen", 1000.0),
    "galon": ("volumen", 3785.41), "galones": ("volumen", 3785.41),
    "galón": ("volumen", 3785.41),
}

_MAPA_MONEDAS = {
    # Monedas que ya tenías
    "dolar": "USD", "dólar": "USD", "dolares": "USD", "dólares": "USD",
    "peso": "MXN", "pesos": "MXN", "peso mexicano": "MXN", "pesos mexicanos": "MXN",
    "euro": "EUR", "euros": "EUR",
    "libra esterlina": "GBP", "libras esterlinas": "GBP",
    "yen": "JPY", "yenes": "JPY",

    # --- NUEVAS MONEDAS AGREGADAS ---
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

_NUMERO_PATRON = r'(\d+(?:[.,]\d+)?)'
_CONECTOR_OPCIONAL = r'(?:de\s+|del\s+|el\s+|la\s+|los\s+|las\s+)*'

_STOPWORDS_SLUG = {"receta","recetas","como","preparar","hacer","para","con","del","de","la","el",
                   "los","las","un","una","y","al"}

def _termino_parece_valido(termino: str) -> bool:
    """Filtra términos mal formados antes de guardarlos en o compararlos
    contra info_aprendida.json -- típicamente restos de una transcripción
    de voz cortada ('¿ spore', 'hola zerai. ¿'). Si esto se persiste,
    contamina futuras búsquedas por similitud (ver caso Talmud). No valida
    idioma ni sentido, solo descarta lo obviamente roto:
      - vacío o solo signos de puntuación sueltos
      - muy corto para ser una consulta real (menos de 3 letras/dígitos)
      - un "¿" o "¡" de apertura sin su cierre correspondiente en el mismo
        término -- señal típica de frase cortada a la mitad
    """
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
    texto = _limpiar_termino(consulta)  # reusa tu limpieza de prefijos de pregunta
    palabras = [p for p in re.findall(r"[a-záéíóúñ]+", texto.lower())
                if p not in _PALABRAS_RELLENO_RECETA]
    return " ".join(palabras).strip()

# ==========================================
# RECETAS: extracción de contenido REAL (no del snippet corto de DDG)
# ==========================================
# El snippet de búsqueda (meta description) casi nunca trae ingredientes con
# cantidades ni pasos numerados -- suele ser solo el título/gancho de la
# página ("Ingredientes necesarios para..."). Validar contra ESE texto
# acepta páginas que en realidad no traen ninguna cantidad medible, y el
# modelo termina inventando todo. Por eso aquí bajamos a la página real.

from html.parser import HTMLParser

class _ExtractorTextoPlano(HTMLParser):
    """Extrae el texto visible de un HTML, descartando script/style/nav/etc.

    TAMBIÉN recupera el atributo alt="" de las imágenes (<img>). Varios
    sitios de recetas -- sobre todo los patrocinados por una marca -- meten
    el nombre del producto (ej. "chocolate ABUELITA®") como un logo/imagen
    dentro de la lista de ingredientes, en vez de como texto plano. Como
    HTMLParser.handle_data() nunca ve el contenido de una imagen, ese
    nombre desaparecía por completo y el ingrediente quedaba con la
    cantidad pero sin nombre (ej. "200 gramos de" y nada más). Insertando
    el alt como si fuera un fragmento de texto normal, en el mismo lugar
    del documento donde aparece la imagen, se recupera el nombre real.
    """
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


def _extraer_texto_pagina(url: str, timeout: float = 5.0) -> str:
    """Descarga la página y devuelve su texto visible real (sin nav/menu/footer)."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (ZeraiME asistente local)"}
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code != 200 or "text/html" not in resp.headers.get("Content-Type", ""):
            return ""
        parser = _ExtractorTextoPlano()
        parser.feed(resp.text)
        texto = parser.obtener_texto()
        return re.sub(r'\n{2,}', '\n', texto)
    except Exception as e:
        print(f"[ERROR FETCH RECETA] {url}: {type(e).__name__}: {e}")
        return ""


_PATRON_CANTIDAD = re.compile(
    r'\b\d+([.,]\d+)?\s*(g|gr|gramos?|kg|kilos?|ml|l|litros?|taza[s]?|cucharad[ao]s?|'
    r'cdta[s]?|cda[s]?|onza[s]?|libra[s]?|unidad(?:es)?|piezas?)\b',
    re.IGNORECASE,
)
# NOTA: se agregó un grupo de captura para el número del paso (\d{1,2}).
# Antes el dígito real nunca se guardaba, solo se usaba la POSICIÓN del
# match -- por eso el código no tenía forma de notar cuando la numeración
# se reiniciaba (ej. "Tips" empezando otra vez en "1.") y dejaba pasar esas
# secciones como si fueran más pasos de la receta.
_PATRON_PASO_NUMERADO = re.compile(r'(?:^|\n)\s*(?:paso\s*)?(\d{1,2})[.\-)]\s+\S', re.IGNORECASE)

def _parsear_pasos(texto: str) -> list:
    """
    ANTES: se tomaban TODAS las posiciones de números encontrados en el
    texto como fronteras entre pasos, sin importar el valor del número.
    Si el sitio tenía, después del último paso real, otra lista numerada
    (tips, sustituciones, etc.) que también arrancaba con "1.", "2."...,
    esos ítems se colaban como si fueran pasos 8, 9, 10... de la receta.

    AHORA: los pasos reales de preparación SIEMPRE van en orden ascendente
    (1, 2, 3...). En cuanto el número deja de subir (se reinicia o se
    repite), se corta ahí -- es la señal más confiable de que ya se dejó
    la lista de preparación, sin depender de adivinar la frase exacta con
    la que cada sitio distinto anuncia la siguiente sección.
    """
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
    """Antes dividía por '\n' y exigía la cantidad EN LA MISMA línea que el
    nombre del ingrediente. Eso perdía ingredientes cuando el extractor de
    HTML metía un salto de línea entre la cantidad y el nombre (ej. marcas
    en <sup>/<span> separado: '200 gramos de' \n 'chocolate Abuelita®').
    Ahora se usan las posiciones de las cantidades como frontera entre un
    ingrediente y el siguiente, sobre el texto aplanado (sin depender de
    dónde cayeron los saltos de línea)."""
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
    """Corta el texto en el primer indicio de que la página pasó de la
    receta a otra sección (tips, nutrición, FAQ, comentarios, recetas
    relacionadas...). Sin esto, cualquier lista numerada de esas secciones
    se colaba como si fueran más 'pasos' de la preparación. Esta es la
    PRIMERA línea de defensa (barata, por texto); la segunda línea es el
    corte por reinicio de numeración dentro de `_parsear_pasos`, que actúa
    como respaldo cuando el sitio anuncia esa sección con otra frase."""
    match = _MARCADORES_FIN_RECETA.search(texto)
    return texto[:match.start()] if match else texto


def _parsear_receta_estructurada(texto_pagina: str) -> dict:
    """Usa las posiciones REALES de los pasos numerados como frontera para
    separar ingredientes de preparación -- en vez de dejar que el LLM
    (poco confiable con listas largas) intente reformatear/parafrasear."""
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
    """Antes bastaba con muchas cantidades (num_cantidades >= 3), lo que
    aceptaba tablas de proporciones/comparativas sin pasos reales. Ahora
    se exige que ADEMÁS haya una secuencia real de pasos numerados —
    una receta usable siempre los tiene, un artículo editorial no."""
    num_cantidades = len(_PATRON_CANTIDAD.findall(texto))
    num_pasos = len(_PATRON_PASO_NUMERADO.findall(texto))
    return num_cantidades >= 2 and num_pasos >= 3


def _extraer_seccion_receta(texto: str, max_chars: int = 1600) -> str:
    match = _PATRON_CANTIDAD.search(texto)
    if not match:
        return ""
    inicio = max(0, match.start() - 200)
    seccion = texto[inicio:inicio + max_chars].strip()
    # Verifica que el RECORTE (no solo la página completa) tenga la receta real
    if not _parece_receta_valida_estricta(seccion):
        return ""
    return seccion

def obtener_receta_estructurada(consulta: str) -> dict:
    termino = _limpiar_termino_receta(consulta)
    if not termino:
        return {}

    clave_aprendida = f"receta_v2::{termino}"

    # AHORA se carga lo guardado SIEMPRE, antes de tocar la red, igual que
    # ya hace obtener_contexto_factual -- así hay algo con qué comparar al
    # final, y también sirve de respaldo si internet no trae nada mejor.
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

    # COMPARACIÓN DE CALIDAD contra lo guardado, en vez de sobrescribir a
    # ciegas. Solo se actualiza el archivo si la nueva realmente puntúa
    # mejor; si no, se conserva la guardada aunque internet haya traído
    # una fuente distinta.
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
    """Detecta bloques de 'palabras clave' de SEO (listas separadas por comas
    sin oraciones reales), como 'Keywords: X, Y, Z, W...'."""
    texto_l = texto.lower().strip()
    if texto_l.startswith(("keywords:", "etiquetas:", "tags:", "palabras clave:")):
        return True
    # Muchas comas y ningún punto = casi siempre es una lista, no prosa real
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

# ==========================================
# CONECTIVIDAD: chequeo barato antes de golpear la red de verdad
# ==========================================
# Un timeout de requests contra Wikipedia/DDG cuando NO hay internet puede
# tardar varios segundos por intento (y aquí se intenta varias veces:
# wikipedia, ddg, ddg con sesgo, ddg en inglés). Este chequeo, en cambio,
# solo intenta abrir un socket TCP a un DNS público con un timeout corto:
# si falla, sabemos casi al instante que no hay red y nos ahorramos toda
# la cascada de intentos fallidos, saltando directo al respaldo offline.

def verificar_conexion(host: str = "8.8.8.8", puerto: int = 53, timeout: float = 1.5) -> bool:
    try:
        socket.setdefaulttimeout(timeout)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((host, puerto))
        return True
    except OSError:
        return False


# ==========================================
# CACHÉ SIMPLE EN MEMORIA (con TTL) — SOLO PARA TIPO DE CAMBIO DE MONEDAS
# ==========================================
# Para el tipo de cambio SÍ tiene sentido un TTL corto (los valores se
# mueven), a diferencia de lo factual (que ahora se persiste en disco, ver
# más abajo la sección de "INFO APRENDIDA").

_cache_lock = threading.Lock()
_cache_contexto: dict = {}   # clave -> (marca_tiempo, ttl_segundos, valor)

TTL_CACHE_MONEDA_SEGUNDOS = 600     # 10 min: los tipos de cambio sí se mueven más seguido
MAX_ENTRADAS_CACHE = 200            # tope simple para no crecer sin límite en sesiones muy largas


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
        return ""  # no tiene sentido convertir masa a longitud, por ejemplo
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
    """Detecta y resuelve conversiones de unidades (matemática pura, sin red)
    o de monedas (requiere una consulta rápida a una API de tipo de cambio).
    Devuelve texto listo para usar como dato verificado, o '' si no aplica."""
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

# ==========================================
# INFO APRENDIDA: persistencia en disco de datos factuales ya encontrados
# ==========================================
# A diferencia del caché de monedas (arriba), esto es PERMANENTE (no tiene
# TTL): una vez que se resuelve "qué es Torreón" con internet, esa respuesta
# queda guardada en data/info_aprendida.json y sigue disponible offline
# indefinidamente, hasta que tú borres el archivo o se sobreescriba con una
# respuesta más nueva y mejor para el mismo término (ver
# _puntuar_calidad_texto y obtener_contexto_factual más abajo).
#
# A propósito NO vive en la memoria conversacional (memory_manager.py): no
# se le suma a lo que se manda como tokens en el system prompt / historial,
# solo se consulta puntualmente cuando toca resolver una pregunta factual.

from utils.paths_utils import get_appdata_dir
RUTA_INFO_APRENDIDA = os.path.join(get_appdata_dir(), "data", "info_aprendida.json")
_lock_info_aprendida = threading.Lock()
MAX_ENTRADAS_INFO_APRENDIDA = 500  # tope simple, mismo espíritu que MAX_ENTRADAS_CACHE


def _cargar_info_aprendida() -> dict:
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
    try:
        os.makedirs(os.path.dirname(RUTA_INFO_APRENDIDA), exist_ok=True)
        with open(RUTA_INFO_APRENDIDA, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERROR INFO APRENDIDA] No se pudo guardar {RUTA_INFO_APRENDIDA}: {e}")


def _guardar_dato_aprendido(termino: str, contexto: str) -> None:
    with _lock_info_aprendida:
        datos = _cargar_info_aprendida()
        datos[termino] = contexto
        if len(datos) > MAX_ENTRADAS_INFO_APRENDIDA:
            # Tope simple: si se pasa del límite, se descarta una entrada
            # cualquiera (no hay orden temporal fiable en un dict de JSON
            # recién cargado) en vez de crecer el archivo sin límite.
            clave_a_quitar = next(iter(datos))
            del datos[clave_a_quitar]
        _guardar_info_aprendida_disco(datos)


def _buscar_en_info_aprendida(termino: str) -> str:
    """Busca el término guardado, primero exacto y luego por similitud
    (mismo criterio que ya se usa para validar candidatos de Wikipedia:
    similitud de texto O solapamiento de palabras clave)."""
    with _lock_info_aprendida:
        datos = _cargar_info_aprendida()

    if not datos:
        return ""

    if termino in datos:
        print(f"[INFO APRENDIDA] Coincidencia exacta para '{termino}'.")
        return datos[termino]

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    mejor_clave, mejor_puntaje = None, 0.0

    for clave in datos:
        similitud = difflib.SequenceMatcher(None, termino.lower(), clave.lower()).ratio()
        solapamiento = 0.0
        if palabras_termino:
            palabras_clave = {p for p in re.findall(r'\w+', clave.lower()) if len(p) > 2}
            if palabras_clave:
                solapamiento = len(palabras_termino & palabras_clave) / len(palabras_termino)
        puntaje = max(similitud, solapamiento)
        if puntaje > mejor_puntaje:
            mejor_puntaje, mejor_clave = puntaje, clave

    if mejor_clave and mejor_puntaje >= 0.5:
        print(f"[INFO APRENDIDA] Coincidencia por similitud: '{termino}' -> '{mejor_clave}' "
              f"(score={mejor_puntaje:.2f})")
        return datos[mejor_clave]

    print(f"[INFO APRENDIDA] Sin coincidencia guardada para '{termino}'.")
    return ""


# ==========================================
# BÚSQUEDA GENERAL (Wikipedia / DuckDuckGo)
# ==========================================

def _parece_opinion_personal(texto: str) -> bool:
    """Descarta snippets de narrativa/opinión personal (blogs de 'mi experiencia
    viviendo en X') en vez de datos objetivos — pueden ser subjetivos, no
    verificados, y hasta difamatorios sobre lugares reales."""
    return bool(_PATRONES_OPINION_PERSONAL.search(texto))

def _parece_spam_o_anuncio(texto: str) -> bool:
    """Descarta resultados tipo anuncio/SEO-spam (hashtags, listas de keywords) en vez
    de contenido informativo real."""
    if _PATRONES_SPAM.search(texto):
        return True
    if texto.count('#') >= 2:
        return True
    return False

def _es_boilerplate_navegacion(texto: str) -> bool:
    """Detecta menús de navegación de sitios (Wikipedia u otros) en vez de contenido real."""
    texto_l = texto.lower()
    return sum(1 for frase in _FRASES_BASURA_NAVEGACION if frase in texto_l) >= 3

def _limpiar_termino(consulta: str) -> str:
    texto = consulta.lower().strip(" ?¿.!")
    # Quita uno o más vocativos encadenados al inicio (ej. "mi amor, mi cielo, ")
    texto = re.sub(r'^(?:[a-záéíóúñ ]{1,25},\s*)+', '', texto)
    texto = _PREFIJOS_PREGUNTA.sub(' ', texto)
    texto = re.sub(r'\s+', ' ', texto).strip()
    texto = re.sub(r'^(?:de\s+|del\s+|en\s+|la\s+|el\s+|los\s+|las\s+)+', '', texto)
    return texto.strip()

def _limpiar_texto_extraido(texto: str) -> str:
    """Limpia el texto de basura como menús, estadísticas repetitivas o referencias."""
    if not texto:
        return ""
    texto = re.sub(r'\s+', ' ', texto)
    texto = re.sub(r'(PS \· Ataque \· Defensa.*?Velocidad \·)+', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'N\.º \d+\s*\·.*?\·', '', texto)
    texto = re.sub(r'\[\w+\s*.*?\]|\[\d+\]', '', texto)
    return texto.strip()

def _es_snippet_en_espanol(texto: str) -> bool:
    """Heurística barata para descartar snippets en inglés o sin señales claras de idioma."""
    texto_l = f" {texto.lower()} "
    marcadores_es = (" el ", " la ", " de ", " que ", " es ", " en ", " los ", " las ", " del ", " con ")
    marcadores_en = (" the ", " is ", " of ", " and ", " in ", " was ", " are ", " with ")
    puntaje_es = sum(texto_l.count(m) for m in marcadores_es)
    puntaje_en = sum(texto_l.count(m) for m in marcadores_en)
    return puntaje_es > 0 and puntaje_es >= puntaje_en


# ---------- WIKIPEDIA: ahora prueba varios candidatos, no solo el primero ----------

def _validar_relevancia_wikipedia(termino: str, titulo: str, extracto: str) -> bool:
    """
    ANTES se comparaba SOLO el título contra el término buscado con difflib, y
    si la similitud de caracteres era baja, se descartaba el candidato (aunque
    el artículo sí hablara del tema, con un título distinto: sinónimos,
    nombres oficiales, títulos en otro registro, etc.).

    AHORA aceptamos el candidato si CUALQUIERA de estas dos señales es fuerte:
    - el título se parece razonablemente al término buscado (como antes), o
    - las palabras clave del término aparecen en el título o el inicio del
      extracto (evidencia de que el artículo sí trata el tema buscado, aunque
      el título en sí no sea parecido carácter a carácter).
    """
    similitud = difflib.SequenceMatcher(None, termino.lower(), titulo.lower()).ratio()
    if similitud >= 0.45:
        return True

    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if not palabras_termino:
        return similitud >= 0.35

    texto_relevancia = f"{titulo} {extracto[:250]}".lower()
    coincidencias = sum(1 for p in palabras_termino if p in texto_relevancia)
    proporcion = coincidencias / len(palabras_termino)

    # Con que la mitad de las palabras clave del término aparezcan en el
    # título + inicio del extracto, lo consideramos relevante.
    return proporcion >= 0.5


def _buscar_wikipedia(termino: str, max_candidatos: int = 4) -> str:
    """
    Busca en Wikipedia ES y prueba VARIOS candidatos en orden, no solo el
    primero. Antes, si el resultado #1 que traía MediaWiki no calzaba con el
    término (ej. "lilligant" -> "Jugabilidad de Pokémon"), se descartaba TODO
    sin intentar con el #2 o #3, que podían ser mejores.

    Ojo: esto no garantiza encontrar algo cuando genuinamente no existe un
    buen artículo en Wikipedia ES para el término (ese sigue siendo el caso
    real de "lilligant": la fuente correcta era un wiki especializado de
    Pokémon, no Wikipedia). Lo que sí evita es descartar de forma prematura
    los casos donde el candidato correcto SÍ estaba, solo que en la posición
    2 o 3 de los resultados.
    """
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


# ---------- DUCKDUCKGO: ahora puntúa candidatos y elige el mejor, no el primero ----------

def _puntuar_candidato_ddg(cuerpo: str, href: str, termino: str) -> float:
    """
    ANTES: se devolvía el PRIMER resultado que pasara los filtros de calidad,
    en el orden en que ddgs (scraping, sin API oficial) los entregara esa vez.
    Ese orden NO es estable entre una búsqueda y otra para el mismo término,
    así que la respuesta cambiaba sin ningún criterio real de cuál era mejor
    (ej. a veces la definición general de Lilligant, otras veces un dato
    lateral sobre el aroma de su aceite esencial — dependía de la suerte del
    scraping, no de cuál fuente era más completa).

    AHORA: se recolectan TODOS los candidatos que pasan los filtros duros y se
    puntúan con esta heurística para elegir siempre el mismo tipo de
    candidato, sin importar el orden en que haya llegado desde DDG.
    """
    puntaje = 0.0
    longitud = len(cuerpo)

    # Preferimos snippets de longitud moderada: ni tan cortos que estén a
    # medias, ni tan largos que probablemente sean listados/ruido.
    if 120 <= longitud <= 500:
        puntaje += 3.0
    elif 60 <= longitud < 120 or 500 < longitud <= 800:
        puntaje += 1.5
    else:
        puntaje += 0.3

    # Solapamiento de palabras clave del término buscado dentro del cuerpo:
    # la señal más directa de que el snippet SÍ habla de lo que se preguntó.
    palabras_termino = {p for p in re.findall(r'\w+', termino.lower()) if len(p) > 2}
    if palabras_termino:
        palabras_cuerpo = set(re.findall(r'\w+', cuerpo.lower()))
        solapamiento = len(palabras_termino & palabras_cuerpo) / len(palabras_termino)
        puntaje += solapamiento * 4.0

    # Bonus por dominios que solemos considerar más enciclopédicos/confiables,
    # incluyendo wikis de nicho (útiles para videojuegos, anime, etc.) que en
    # el flujo normal en español rara vez aparecen, pero si aparecen suelen
    # ser mejores que un blog genérico.
    dominio = href.lower()
    if "wikipedia.org" in dominio:
        puntaje += 2.5
    elif any(d in dominio for d in ("wikidex", "fandom.com", "bulbapedia", "pokemondb")):
        puntaje += 1.5
    elif dominio.endswith((".gob.mx", ".edu", ".gov")):
        puntaje += 2.0

    # Penaliza levemente si el cuerpo arranca a media frase (snippet cortado
    # sin sentido, probablemente el motor de búsqueda lo recortó mal).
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


def _buscar_online(termino: str):
    """Ejecuta la cascada de búsqueda en vivo (Wikipedia -> DDG -> DDG con
    sesgo a español -> DDG en inglés como último recurso). Devuelve una
    tupla (texto_crudo, fue_fuente_no_espanola). A propósito NO trunca ni
    agrega el prefijo '[EN] ' -- eso lo hace quien llama, después de saber
    si este resultado gana o pierde la comparación contra lo guardado."""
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
    """Heurística de calidad para decidir si una receta estructurada nueva
    (recién extraída de internet) es mejor que una ya guardada en disco
    para el mismo término -- mismo espíritu que _puntuar_calidad_texto,
    pero adaptada a ingredientes/pasos en vez de texto plano. No mide qué
    tan actualizada está (eso no se puede saber de un texto), solo qué tan
    completa y bien formada se ve: más ingredientes/pasos, pasos con
    detalle real (no solo 'Y listo!'), y relevancia frente al término."""
    ingredientes = estructura.get("ingredientes") or []
    pasos = estructura.get("pasos") or []
    if not ingredientes or not pasos:
        return -999.0

    puntaje = 0.0
    puntaje += min(len(ingredientes), 12) * 0.6
    puntaje += min(len(pasos), 12) * 0.8

    promedio_paso = sum(len(p) for p in pasos) / len(pasos)
    # Pasos muy cortos ("Y listo!", "Sirve.") delatan una receta pobre o
    # mal recortada; pasos con explicación real suman más.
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
    """Decide cuál de dos textos factuales (el guardado en disco vs. el
    recién encontrado en internet) es 'mejor'. Reusa el mismo criterio que
    ya usas para puntuar candidatos de DDG (longitud razonable +
    solapamiento de palabras con el término), más señales pensadas
    específicamente para esta comparación:
      - más oraciones completas = texto más desarrollado, no un fragmento
        cortado a medias. IMPORTANTE: se cuenta por RACHAS de puntuación
        ([.!?]+), no por carácter -- "etc..." cuenta como 1 fin de oración,
        no como 3. Contarlo por carácter fue el bug real que hizo perder a
        Lilligant: un snippet de DDG cortado a la mitad y terminado en
        elipsis ("...formas, datos, etc...") sumaba +1.5 solo por los 3
        puntos, más que el texto bueno con sus 2 oraciones normales (+1.0).
      - penalización si el texto TERMINA en "..." o "…": es la señal más
        confiable de que es una meta-description/teaser de un agregador
        ("Toda la información sobre X en todos los juegos de...") y no
        contenido real -- debe restar, no sumar.
      - penalización fuerte si el texto quedó marcado '[EN] ' (fuente en
        inglés sin traducir): ante empate, siempre gana el español.
    NO mide qué tan actualizado está el dato -- eso ninguna heurística de
    texto puede saberlo, solo qué tan bien formado y relevante se ve."""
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
    """
    Punto de entrada único para el resto de la app.
    Devuelve texto REAL extraído de internet (o del respaldo local en disco),
    o calculado, o "" si no se encontró nada.

    ORDEN: con internet, SIEMPRE se hace la búsqueda en vivo y se compara
    contra lo guardado en data/info_aprendida.json (si había algo); gana el
    que tenga mejor puntaje de calidad. Sin internet, se usa lo guardado
    tal cual, sin comparar.

    Si el dato terminó saliendo de una fuente en inglés (último recurso, ver
    más abajo), el texto devuelto viene con el prefijo interno "[EN] " al
    principio. ia_agent.py debe detectar ese prefijo, quitarlo antes de
    mostrarlo, y pedirle al modelo que traduzca en vez de repetirlo tal cual.
    """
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

    contexto_online_crudo, fuente_no_espanola = _buscar_online(termino)

    if not contexto_online_crudo:
        print("[BÚSQUEDA] Hay internet pero sin resultados nuevos, se usa lo guardado localmente.")
        return contexto_local

    contexto_online = _preparar_contexto(contexto_online_crudo, fuente_no_espanola)

    if not termino_valido:
        # El resultado online puede usarse para ESTA respuesta, pero no se
        # persiste: guardarlo dejaría una entrada indexada por un texto
        # roto que luego haría match por similitud con preguntas futuras
        # que no tienen nada que ver.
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

# ======================================================================
# INVESTIGACIÓN PROFUNDA PARA EL BOTÓN 🧠 DE CHAT_TAB
# ======================================================================
# Pensado para equipos de bajos recursos:
# - Máximo 4 fuentes finales.
# - Máximo ~950 caracteres por fuente.
# - Descarta páginas enormes.
# - Usa timeouts cortos.
# - Imprime logs para depuración.
# ======================================================================

_MAX_FUENTES_INVESTIGACION = 4
_MAX_CHARS_FRAGMENTO_INVESTIGACION = 950
_MAX_CHARS_PAGINA_INVESTIGACION = 1_200_000
_TIMEOUT_INVESTIGACION = 5.0

_DOMINIOS_INVESTIGACION_BAJA_CALIDAD = (
    "tripadvisor", "pinterest", "facebook", "quora", "reddit",
    "amazon.", "mercadolibre", "youtube.com", "twitter.com", "x.com",
)

_STOPWORDS_INVESTIGACION = {
    "para", "con", "del", "de", "la", "el", "los", "las", "un", "una",
    "y", "al", "a", "en", "que", "es", "son", "como", "cómo", "cuál",
    "cual", "sobre", "acerca", "por", "favor", "porfa", "quiero",
    "necesito", "dame", "busca", "buscar", "investiga", "investigar",
    "investigación", "investigacion", "información", "informacion",
    "detalles", "todo", "todos", "todas", "me", "mi", "su", "sus",
    "hazme", "realiza", "genera", "dime"
}


def _limpiar_consulta_investigacion(consulta: str) -> str:
    """
    Normaliza la consulta para investigación.
    Quita verbos de petición y ruido, pero conserva el tema central.
    """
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
    """
    Extrae palabras clave reales de la consulta, ignorando stopwords.
    """
    palabras = re.findall(r'[a-záéíóúñ0-9]+', (consulta or '').lower())
    return {
        p for p in palabras
        if len(p) > 2 and p not in _STOPWORDS_INVESTIGACION
    }


def _normalizar_texto_investigacion(texto: str) -> str:
    """
    Limpia saltos múltiples, espacios dobles y normaliza el texto.
    """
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
    """
    Extrae la ventana de texto más relevante alrededor de las palabras clave.
    Esto evita meter basura al prompt de Qwen.
    """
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

    # Prioriza términos largos; si no aparece ninguno, usa el inicio.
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
        timeout: float = _TIMEOUT_INVESTIGACION
):
    """
    Descarga una página y devuelve:
    - título
    - texto visible

    Optimizado para no procesar páginas gigantes.
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (ZeraiME investigador local)"
        }
        resp = requests.get(url, headers=headers, timeout=timeout)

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

        titulo = ""
        match_title = re.search(
            r'<title[^>]*>(.*?)</title>',
            resp.text,
            re.IGNORECASE | re.DOTALL
        )
        if match_title:
            import html as _html
            titulo = _html.unescape(match_title.group(1)).strip()

        parser = _ExtractorTextoPlano()
        parser.feed(resp.text)
        texto = parser.obtener_texto()
        texto = re.sub(r'\n{2,}', '\n', texto)

        return titulo, texto

    except Exception as e:
        print(f"[INVESTIGACION] Error descargando {url}: {type(e).__name__}: {e}")
        return "", ""


def _dominio_de_url(url: str) -> str:
    """
    Extrae el dominio de una URL para mostrarlo en UI y scoring.
    """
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
    """
    Puntúa una fuente para investigación.
    """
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
    """
    Compara similitud entre dos fragmentos para evitar fuentes duplicadas.
    """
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
    """
    Busca fuentes en Wikipedia para investigación profunda.
    """
    termino = _limpiar_consulta_investigacion(consulta)
    fuentes = []

    try:
        resp = requests.get(
            "https://es.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": termino,
                "format": "json",
                "srlimit": max_resultados
            },
            headers=_HEADERS_WIKIPEDIA,
            timeout=TIMEOUT_SEGUNDOS,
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
                resp_resumen = requests.get(
                    f"https://es.wikipedia.org/api/rest_v1/page/summary/{titulo}",
                    headers=_HEADERS_WIKIPEDIA,
                    timeout=TIMEOUT_SEGUNDOS,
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
    """
    Agrega una fuente si no está duplicada y si hay espacio.
    """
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


def obtener_investigacion_profunda(
        consulta: str,
        max_fuentes: int = _MAX_FUENTES_INVESTIGACION
) -> dict:
    """
    Función principal de investigación profunda.

    Devuelve:
    {
        "ok": True/False,
        "consulta": ...,
        "termino": ...,
        "fuentes": [...],
        "contexto": ...,
    }
    """
    consulta = (consulta or "").strip()

    print(f"[INVESTIGACION] ===== Iniciando investigación: '{consulta}' =====")

    if not consulta:
        return {
            "ok": False,
            "error": "La consulta de investigación está vacía."
        }

    if not verificar_conexion():
        return {
            "ok": False,
            "error": "No hay conexión a internet para investigar."
        }

    fuentes = []
    urls_vistas = set()

    termino = _limpiar_consulta_investigacion(consulta)
    print(f"[INVESTIGACION] Término normalizado: '{termino}'")

    # ------------------------------------------------------------------
    # 1) Wikipedia: fuente estable, rápida y confiable
    # ------------------------------------------------------------------
    for fuente_wiki in _buscar_wikipedia_investigacion(termino, max_resultados=2):
        _agregar_fuente_investigacion(
            fuentes,
            urls_vistas,
            fuente_wiki,
            max_fuentes
        )

    # ------------------------------------------------------------------
    # 2) DuckDuckGo + descarga real de páginas
    # ------------------------------------------------------------------
    variantes = [
        "información",
        "wiki",
        "datos",
    ]

    for variante in variantes:
        if len(fuentes) >= max_fuentes:
            break

        print(f"[INVESTIGACION] Buscando en DDG: '{termino} {variante}'")

        candidatos = _recolectar_candidatos_ddg(
            termino,
            max_resultados=6,
            sufijo_busqueda=variante,
            permitir_no_espanol=False,
        )

        if not candidatos:
            print("[INVESTIGACION] DDG no devolvió candidatos.")
            continue

        candidatos.sort(key=lambda c: c[0], reverse=True)

        for puntaje_snippet, href, body, preview in candidatos[:5]:
            if len(fuentes) >= max_fuentes:
                break

            if href in urls_vistas:
                continue

            print(f"[INVESTIGACION] Descargando candidato DDG: {href}")

            titulo_pagina, texto_pagina = _extraer_texto_pagina_con_titulo(href)

            if not texto_pagina:
                print(f"[INVESTIGACION] Sin texto útil en: {href}")
                continue

            texto_inicial = texto_pagina[:700]

            if _es_boilerplate_navegacion(texto_inicial):
                print(f"[INVESTIGACION] Descartado por boilerplate: {href}")
                continue

            if _parece_spam_o_anuncio(texto_inicial):
                print(f"[INVESTIGACION] Descartado por spam/anuncio: {href}")
                continue

            if _parece_opinion_personal(texto_inicial):
                print(f"[INVESTIGACION] Descartado por opinión personal: {href}")
                continue

            if _parece_lista_palabras_clave(texto_inicial):
                print(f"[INVESTIGACION] Descartado por lista de keywords: {href}")
                continue

            fragmento = _extraer_fragmento_relevante(
                texto_pagina,
                consulta,
                _MAX_CHARS_FRAGMENTO_INVESTIGACION
            )

            if len(fragmento) < 120:
                print(f"[INVESTIGACION] Fragmento demasiado corto: {href}")
                continue

            titulo = (
                    titulo_pagina
                    or body[:80]
                    or _dominio_de_url(href)
            )

            score = _score_fuente_investigacion(
                titulo,
                fragmento,
                href,
                consulta
            ) + (puntaje_snippet * 0.25)

            candidato = {
                "titulo": _normalizar_texto_investigacion(titulo)[:160],
                "url": href,
                "dominio": _dominio_de_url(href),
                "fragmento": fragmento,
                "tipo": "web",
                "score": score,
            }

            _agregar_fuente_investigacion(
                fuentes,
                urls_vistas,
                candidato,
                max_fuentes
            )

    # ------------------------------------------------------------------
    # 3) Último recurso: inglés si todavía hay muy pocas fuentes
    # ------------------------------------------------------------------
    if len(fuentes) < 2:
        print(
            "[INVESTIGACION] Muy pocas fuentes en español, "
            "intentando inglés como último recurso."
        )

        candidatos = _recolectar_candidatos_ddg(
            termino,
            max_resultados=6,
            sufijo_busqueda="information",
            permitir_no_espanol=True,
        )

        if candidatos:
            candidatos.sort(key=lambda c: c[0], reverse=True)

            for puntaje_snippet, href, body, preview in candidatos[:4]:
                if len(fuentes) >= max_fuentes:
                    break

                if href in urls_vistas:
                    continue

                titulo_pagina, texto_pagina = _extraer_texto_pagina_con_titulo(href)

                if not texto_pagina:
                    continue

                fragmento = _extraer_fragmento_relevante(
                    texto_pagina,
                    consulta,
                    _MAX_CHARS_FRAGMENTO_INVESTIGACION
                )

                if len(fragmento) < 120:
                    continue

                titulo = (
                        titulo_pagina
                        or body[:80]
                        or _dominio_de_url(href)
                )

                score = _score_fuente_investigacion(
                    titulo,
                    fragmento,
                    href,
                    consulta
                ) + (puntaje_snippet * 0.25) - 1.0

                candidato = {
                    "titulo": _normalizar_texto_investigacion(titulo)[:160],
                    "url": href,
                    "dominio": _dominio_de_url(href),
                    "fragmento": fragmento,
                    "tipo": "web_en",
                    "score": score,
                }

                _agregar_fuente_investigacion(
                    fuentes,
                    urls_vistas,
                    candidato,
                    max_fuentes
                )

    # ------------------------------------------------------------------
    # Orden final por score
    # ------------------------------------------------------------------
    fuentes.sort(key=lambda f: f.get("score", 0), reverse=True)
    fuentes = fuentes[:max_fuentes]

    if not fuentes:
        print("[INVESTIGACION] No se consiguió ninguna fuente válida.")
        return {
            "ok": False,
            "error": "No encontré fuentes confiables para esa investigación."
        }

    # ------------------------------------------------------------------
    # Construir contexto compacto para Qwen
    # ------------------------------------------------------------------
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