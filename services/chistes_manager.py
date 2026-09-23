
import collections
import difflib
import json
import os
import random
import re
import threading
import requests
from bs4 import BeautifulSoup
from utils.paths_utils import get_appdata_dir
from services.web_search import (
    verificar_conexion,
    _recolectar_candidatos_ddg,
)


RUTA_CHISTES = os.path.join(get_appdata_dir(), "data", "chistes.json")
RUTA_CHISTES_RECHAZADOS = os.path.join(get_appdata_dir(), "data", "chistes_rechazados.json")
_lock_chistes = threading.Lock()
TIMEOUT_SCRAPE = 4

_ultimo_chiste_mostrado = ""
_historial_servidos = collections.deque(maxlen=6)

_FRASES_NO_CHISTE = (
    "jump to content", "main menu", "move to sidebar", "current events",
    "random article", "about wikipedia", "contact us", "contribute",
    "learn to edit", "community portal", "recent changes", "upload file",
    "special pages", "create account", "log in", "personal tools", "donate",
    "wikipedia", "cookies", "política de privacidad", "politica de privacidad",
    "iniciar sesión", "iniciar sesion", "todos los derechos",
    "términos y condiciones", "terminos y condiciones", "suscríbete", "suscribete",
    "selección de", "lista de", "recopilación de", "los mejores",
    "aquí tienes", "te presentamos", "te ofrecemos", "cortos y graciosos",
    "una selección", "os traemos", "hemos reunido", "divertidos para",
    "ideales para", "perfectos para", "disfruta de", "no te los pierdas",
    "para morirse de risa", "para partirse de risa", "aquí encontrarás",
    "en esta página", "bienvenidos a", "bienvenido a", "diviértete con",
    "diviertete con", "ocurrencias", "aquí va el mío", "aqui va el mio",
    "soy malísimo", "soy malisimo", "oleada de", "mi aporte", "deja tu comentario",
    "comparte este", "te ha gustado", "síguenos", "siguenos", "leer más", "leer mas",
    "me he olvidado del chiste",

    "un chiste", "este chiste", "el chiste", "chistes", "soltar carcajadas",
    "te hará reír", "te hara reir", "morir de risa", "para reír", "para reir",
    "broma para"
)

_PALABRAS_CHISTES_MALOS = (
    "taza", "tomate", "pera", "manzana", "plátano", "platano", "uva",
    "limón", "limon", "pez", "pecesito", "pollito", "colmo", "cuchara",
    "da igual"
)

_SENALES_ENCICLOPEDIA = (
    "álbum", "album", "recopila", "dibujante", "portada", "premio",
    "editorial", "publicada", "publicado", "biografía", "biografia",
    "wikipedia", "enciclopedia", "obra de", "siglo x", "xix", "xx ",
)

def _cargar_chistes() -> list:
    if not os.path.exists(RUTA_CHISTES):
        return []
    try:
        with open(RUTA_CHISTES, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, list) else []
    except Exception as e:
        print(f"[ERROR CHISTES] No se pudo leer {RUTA_CHISTES}: {e}")
        return []

def _guardar_chistes(chistes: list) -> None:
    try:
        os.makedirs(os.path.dirname(RUTA_CHISTES), exist_ok=True)
        with open(RUTA_CHISTES, "w", encoding="utf-8") as f:
            json.dump(chistes, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERROR CHISTES] No se pudo guardar {RUTA_CHISTES}: {e}")

def _buscar_existente(chistes: list, texto: str):
    texto_norm = texto.strip().lower()
    for c in chistes:
        existente = (c.get("chiste") or "").strip().lower()
        if difflib.SequenceMatcher(None, texto_norm, existente).ratio() >= 0.9:
            return c
    return None


def _cargar_rechazados() -> list:
    if not os.path.exists(RUTA_CHISTES_RECHAZADOS):
        return []
    try:
        with open(RUTA_CHISTES_RECHAZADOS, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, list) else []
    except Exception:
        return []


def _guardar_rechazados(lista: list) -> None:
    try:
        os.makedirs(os.path.dirname(RUTA_CHISTES_RECHAZADOS), exist_ok=True)
        with open(RUTA_CHISTES_RECHAZADOS, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERROR CHISTES] No se pudo guardar rechazados: {e}")


def _coincide_lista(texto: str, lista: list, umbral: float = 0.85) -> bool:
    texto_norm = (texto or "").strip().lower()
    if not texto_norm:
        return False
    for elemento in lista:
        if difflib.SequenceMatcher(None, texto_norm, elemento.strip().lower()).ratio() >= umbral:
            return True
    return False


def _esta_rechazado(texto: str) -> bool:
    return _coincide_lista(texto, _cargar_rechazados())


def _ya_servido_reciente(texto: str) -> bool:
    return _coincide_lista(texto, list(_historial_servidos), umbral=0.9)


def rechazar_chiste(texto: str) -> bool:
    """Guarda un chiste en la lista negra para no volver a servirlo nunca."""
    texto = (texto or "").strip()
    if not texto:
        return False
    with _lock_chistes:
        rechazados = _cargar_rechazados()
        if _coincide_lista(texto, rechazados):
            return True
        rechazados.append(texto)
        _guardar_rechazados(rechazados)
        return True

def _elegir_offline(chistes: list):
    if not chistes:
        return None
    usos_min = min(c.get("usos", 0) for c in chistes)
    candidatos = [c for c in chistes if c.get("usos", 0) == usos_min]
    return random.choice(candidatos)

def _chiste_esta_completo(texto: str) -> bool:
    if not texto or len(texto) < 30:
        return False
    texto = texto.strip()
    if not texto.endswith(('.', '!', '?', '…', '...', '."', '!"', '?"')):
        return False
    oraciones = [o.strip() for o in re.split(r'(?<=[.!?])\s+', texto) if o.strip()]
    if len(oraciones) == 1 and texto.endswith('?'):
        return False
    if texto.endswith('...') and len(oraciones) == 1:
        return False
    if oraciones and len(oraciones[-1]) < 15:
        return False
    if len(oraciones) >= 2 or texto.endswith(('.', '!')):
        return True
    return False

def _parece_chiste(texto: str, estricto: bool = False) -> bool:
    if not texto or len(texto) < 80 or len(texto) > 600:
        return False
    texto_l = texto.lower()

    if any(f in texto_l for f in _FRASES_NO_CHISTE):
        return False

    patron_malos = r'\b(?:' + '|'.join(_PALABRAS_CHISTES_MALOS) + r')\b'
    if re.search(patron_malos, texto_l):
        return False

    senales_enciclopedia = sum(1 for s in _SENALES_ENCICLOPEDIA if s in texto_l)
    if senales_enciclopedia >= 2:
        return False

    empieza_con_guion = bool(re.match(r'^[-–—]', texto.strip()))
    cantidad_guiones = len(re.findall(r'(?:^|\n)\s*[-–—]\s', texto))
    if empieza_con_guion and cantidad_guiones <= 1:
        return False

    tiene_exclamacion = '¡' in texto or '!' in texto
    tiene_interrogacion = '¿' in texto or '?' in texto

    tiene_dialogo = (
        bool(re.search(r'(?:^|\n)\s*[-–—]\s', texto))
        or ' — ' in texto
        or texto.count(':') >= 2
    )

    tiene_palabras_chiste = any(p in texto_l for p in [
        'mamá', 'papá', 'suegra', 'borracho', 'jaimito', 'pepito',
        'colorado', 'inglés', 'francés', 'alemán', 'niño', 'niña',
        'doctor', 'abogado', 'policía', 'mesero', 'juez', 'paciente'
    ])
    tiene_frase_chiste = any(f in texto_l for f in [
        'se abre el telón', 'iban dos', 'en un bar', 'le dice',
        'va un', 'y dice', 'y le contesta', 'de repente', 'entonces va',
        'y el otro', 'y la otra', 'y la suegra', 'había una vez', 'estaba un'
    ])

    senales = sum([tiene_exclamacion, tiene_interrogacion, tiene_dialogo,
                   tiene_palabras_chiste, tiene_frase_chiste])

    if senales < 2:
        return False

    palabras_serias = ['herramienta', 'psicológica', 'social', 'cultural',
                       'estudio', 'investigación', 'definición', 'recopilación']
    if sum(1 for p in palabras_serias if p in texto_l) >= 2:
        return False

    return True

def _limpiar_chiste_extraido(texto: str) -> str:
    texto = re.sub(r'^[a-záéíóúñ]{3,9}\s+\d{1,2},\s*\d{4}\s*[-–—]\s*', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'^(chiste|broma|aquí\s+va\s+uno|mira\s+este|te\s+cuento\s+uno)\s*[:–—]\s*', '', texto, flags=re.IGNORECASE)
    return texto.strip()

def _scrape_y_extraer_chistes(url: str) -> list:
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        resp = requests.get(url, timeout=TIMEOUT_SCRAPE, headers=headers)
        if resp.status_code != 200:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.extract()

        chistes_encontrados = []
        for nodo in soup.find_all(['p', 'div', 'li', 'article']):
            texto = nodo.get_text(separator="\n", strip=True)
            texto = re.sub(r'\n+', '\n', texto).strip()

            if _parece_chiste(texto, estricto=True) and _chiste_esta_completo(texto):
                texto_limpio = _limpiar_chiste_extraido(texto)
                if texto_limpio and len(texto_limpio) >= 80:
                    chistes_encontrados.append(texto_limpio)

        return chistes_encontrados
    except Exception as e:
        print(f"[SCRAPE CHISTE] Error al scrapear {url}: {e}")
        return []

def _buscar_chiste_online(chistes_guardados: list = None, tema: str = "") -> str:
    termino_busqueda = f"chistes de {tema}" if tema else "chistes cortos graciosos"
    try:
        candidatos = _recolectar_candidatos_ddg(
            termino=termino_busqueda,
            max_resultados=12,
            sufijo_busqueda="",
            permitir_no_espanol=False,
        )
    except Exception as e:
        print(f"[ERROR CHISTE ONLINE] {type(e).__name__}: {e}")
        return ""

    if not candidatos:
        return ""

    random.shuffle(candidatos)

    for c in candidatos:
        _, href, _, _ = c
        chistes_en_pagina = _scrape_y_extraer_chistes(href)
        random.shuffle(chistes_en_pagina)

        for chiste_potencial in chistes_en_pagina:
            if chistes_guardados is not None and _buscar_existente(chistes_guardados, chiste_potencial):
                continue
            if _esta_rechazado(chiste_potencial):
                continue
            if _ya_servido_reciente(chiste_potencial):
                continue
            return chiste_potencial

    return ""

def borrar_ultimo_chiste() -> bool:
    global _ultimo_chiste_mostrado
    if not _ultimo_chiste_mostrado:
        print("[CHISTE] No hay un chiste reciente en memoria para borrar.")
        return False

    texto_a_rechazar = _ultimo_chiste_mostrado
    with _lock_chistes:
        chistes = _cargar_chistes()
        chistes_filtrados = [c for c in chistes if c.get("chiste") != texto_a_rechazar]

        borrado = len(chistes) != len(chistes_filtrados)
        if borrado:
            _guardar_chistes(chistes_filtrados)

    rechazar_chiste(texto_a_rechazar)
    _ultimo_chiste_mostrado = ""
    print("[CHISTE] Último chiste borrado y añadido a la lista negra.")
    return True

def _sanear_sin_lock() -> int:
    chistes = _cargar_chistes()
    validos = [c for c in chistes if _parece_chiste(c.get("chiste") or "")]
    if len(validos) != len(chistes):
        print(f"[CHISTES] Purga: {len(chistes) - len(validos)} entrada(s) "
              f"inválida(s) eliminada(s) del almacén.")
        _guardar_chistes(validos)
    return len(chistes) - len(validos)


def sanear_almacen() -> int:
    """Elimina del almacén las entradas que ya no pasan el filtro de chiste.

    Devuelve cuántas entradas inválidas se purgaron (p. ej. párrafos de
    Wikipedia que entraron antes de endurecer los filtros).
    """
    with _lock_chistes:
        return _sanear_sin_lock()


def obtener_chiste(tema: str = "") -> str:
    global _ultimo_chiste_mostrado
    with _lock_chistes:
        _sanear_sin_lock()
        chistes = _cargar_chistes()

        if verificar_conexion():
            chiste_online = _buscar_chiste_online(chistes, tema)
            if chiste_online:
                chistes.append({"chiste": chiste_online, "tema": tema, "usos": 1})
                _guardar_chistes(chistes)
                _ultimo_chiste_mostrado = chiste_online
                _historial_servidos.append(chiste_online)
                return chiste_online

        if chistes:
            utilizables = [
                c for c in chistes
                if not _esta_rechazado(c.get("chiste") or "")
                and not _ya_servido_reciente(c.get("chiste") or "")
            ]
            if not utilizables:
                utilizables = [
                    c for c in chistes if not _esta_rechazado(c.get("chiste") or "")
                ]
            if not utilizables:
                utilizables = list(chistes)

            if tema:
                candidatos_tema = [
                    c for c in utilizables if (c.get("tema") or "").lower() == tema.lower()
                ]
                if candidatos_tema:
                    elegido = _elegir_offline(candidatos_tema)
                    elegido["usos"] = elegido.get("usos", 0) + 1
                    _guardar_chistes(chistes)
                    _ultimo_chiste_mostrado = elegido["chiste"]
                    _historial_servidos.append(elegido["chiste"])
                    return elegido["chiste"]

            elegido = _elegir_offline(utilizables)
            if elegido:
                elegido["usos"] = elegido.get("usos", 0) + 1
                _guardar_chistes(chistes)
                _ultimo_chiste_mostrado = elegido["chiste"]
                _historial_servidos.append(elegido["chiste"])
                return elegido["chiste"]

        return "Parece que me he quedado sin chistes y mi conexión falló."