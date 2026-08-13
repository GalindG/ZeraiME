"""
chistes_manager.py
--------------------
Obtiene un chiste (general o por tema), primero online y luego offline, con rotación por uso.
Incluye la Opción Nuclear para aniquilar títulos SEO y filtros contra fragmentos huérfanos.
"""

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
_lock_chistes = threading.Lock()
TIMEOUT_SCRAPE = 4

# Guardaremos en memoria el último chiste contado para poder borrarlo si lo pides
_ultimo_chiste_mostrado = ""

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

    # --- LA OPCIÓN NUCLEAR: AUTO-REFERENCIAS Y SEO ---
    "un chiste", "este chiste", "el chiste", "chistes", "soltar carcajadas",
    "te hará reír", "te hara reir", "morir de risa", "para reír", "para reir",
    "broma para"
)

# LISTA NEGRA: Evita chistes infantiles de juegos de palabras o antichistes.
_PALABRAS_CHISTES_MALOS = (
    "taza", "tomate", "pera", "manzana", "plátano", "platano", "uva",
    "limón", "limon", "pez", "pecesito", "pollito", "colmo", "cuchara",
    "da igual"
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
    if len(oraciones) >= 2 or texto.endswith(('.', '!')):
        return True
    return False

def _parece_chiste(texto: str, estricto: bool = False) -> bool:
    # NUEVO: Límite de 80 caracteres mínimo para matar fragmentos
    if not texto or len(texto) < 80 or len(texto) > 800:
        return False
    texto_l = texto.lower()

    # REGLA DE ORO: Filtramos cualquier frase de la lista negra
    if any(f in texto_l for f in _FRASES_NO_CHISTE):
        return False

    # FILTRO LISTA NEGRA: Busca palabras exactas, no fragmentos
    patron_malos = r'\b(?:' + '|'.join(_PALABRAS_CHISTES_MALOS) + r')\b'
    if re.search(patron_malos, texto_l):
        return False

    # NUEVO: FILTRO CONTRA FRAGMENTOS HUÉRFANOS DE DIÁLOGO
    # Si el texto empieza con guion, pero solo tiene un guion en todo el texto, es un fragmento cortado.
    empieza_con_guion = bool(re.match(r'^[-–—]', texto.strip()))
    cantidad_guiones = len(re.findall(r'[-–—]', texto))
    if empieza_con_guion and cantidad_guiones == 1:
        return False

    # REGLA ESTRUCTURAL: Signos ortográficos
    tiene_exclamacion = '¡' in texto or '!' in texto
    tiene_interrogacion = '¿' in texto or '?' in texto

    tiene_dialogo = bool(re.search(r'[-–—]', texto)) or texto.count(':') >= 2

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
                # NUEVO: Límite aplicado también en la extracción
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
            return chiste_potencial

    return ""

def borrar_ultimo_chiste() -> bool:
    """Borra el último chiste contado del archivo JSON."""
    global _ultimo_chiste_mostrado
    if not _ultimo_chiste_mostrado:
        print("[CHISTE] No hay un chiste reciente en memoria para borrar.")
        return False

    with _lock_chistes:
        chistes = _cargar_chistes()
        chistes_filtrados = [c for c in chistes if c.get("chiste") != _ultimo_chiste_mostrado]

        # Si la lista cambió de tamaño, sí lo encontramos y lo borramos
        if len(chistes) != len(chistes_filtrados):
            _guardar_chistes(chistes_filtrados)
            _ultimo_chiste_mostrado = ""
            print("[CHISTE] Último chiste borrado con éxito de chistes.json.")
            return True

    return False

def obtener_chiste(tema: str = "") -> str:
    global _ultimo_chiste_mostrado
    with _lock_chistes:
        chistes = _cargar_chistes()

        if verificar_conexion():
            chiste_online = _buscar_chiste_online(chistes, tema)
            if chiste_online:
                chistes.append({"chiste": chiste_online, "tema": tema, "usos": 1})
                _guardar_chistes(chistes)
                _ultimo_chiste_mostrado = chiste_online
                return chiste_online

        if chistes:
            if tema:
                candidatos_tema = [c for c in chistes if c.get("tema", "").lower() == tema.lower()]
                if candidatos_tema:
                    elegido = _elegir_offline(candidatos_tema)
                    elegido["usos"] = elegido.get("usos", 0) + 1
                    _guardar_chistes(chistes)
                    _ultimo_chiste_mostrado = elegido["chiste"]
                    return elegido["chiste"]

            elegido = _elegir_offline(chistes)
            if elegido:
                elegido["usos"] = elegido.get("usos", 0) + 1
                _guardar_chistes(chistes)
                _ultimo_chiste_mostrado = elegido["chiste"]
                return elegido["chiste"]

        return "Parece que me he quedado sin chistes y mi conexión falló."