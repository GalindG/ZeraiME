"""Caché persistente con clave EXACTA normalizada y TTL por intención.

Sustituye al caché antiguo con coincidencia difusa (``difflib``), que devolvía
datos de otro tema ("precio del dólar" -> resultados viejos o ajenos). Reglas:

- La clave se normaliza (minúsculas, sin acentos ni puntuación, espacios simples).
- Solo hay coincidencia EXACTA normalizada, sin similitudes difusas.
- Cada entrada nueva guarda ``{valor, ts, ttl}``; las entradas legadas
  ``{termino: "texto"}`` se aceptan tal cual (sin TTL).
- TTL por intención: noticias/precios/clima 30 min; hechos 30 días;
  recetas/howto 90 días.

Sin dependencias de red. Thread-safe.
"""

from __future__ import annotations

import json
import os
import threading
import time

from utils.paths_utils import get_appdata_dir

RUTA_CACHE = os.path.join(get_appdata_dir(), "data", "info_aprendida.json")
MAX_ENTRADAS = 500
_LOCK = threading.RLock()

_MAPA_ACENTOS = str.maketrans(
    "áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN"
)

TTL_POR_INTENT = {
    "noticia": 1800,
    "precio": 1800,
    "clima": 1800,
    "hecho": 30 * 86400,
    "persona": 30 * 86400,
    "receta": 90 * 86400,
    "howto": 90 * 86400,
}
TTL_POR_DEFECTO = 30 * 86400


def normalizar(texto: str) -> str:
    """Clave canónica: minúsculas, sin acentos/puntuación, espacios simples."""
    base = (texto or "").lower().translate(_MAPA_ACENTOS)
    limpio = "".join(c if (c.isalnum() or c.isspace()) else " " for c in base)
    return " ".join(limpio.split())


def ttl_para(intent) -> int:
    return TTL_POR_INTENT.get((intent or "").lower(), TTL_POR_DEFECTO)


def entrada_vigente(valor, ts, ttl) -> bool:
    """True si ``ts + ttl`` aún no venció (reloj de pared, persistente)."""
    try:
        return (time.time() - float(ts)) <= float(ttl)
    except (TypeError, ValueError):
        return False


def _valor_de(entrada):
    """Valor de una entrada nueva (dict con TTL) o legada (str). None si expiró."""
    if isinstance(entrada, dict):
        if entrada_vigente(entrada.get("valor"), entrada.get("ts", 0), entrada.get("ttl", 0)):
            return entrada.get("valor")
        return None
    if isinstance(entrada, str):
        return entrada
    return None


def buscar(datos: dict, termino: str):
    """Coincidencia EXACTA normalizada. Devuelve el valor o ``None``. Sin difflib."""
    if not datos:
        return None
    clave = normalizar(termino)
    if not clave:
        return None
    if clave in datos:
        return _valor_de(datos[clave])
    for k, v in datos.items():
        if normalizar(k) == clave:
            return _valor_de(v)
    return None


def construir_entrada(valor, ttl=None, intent=None) -> dict:
    return {
        "valor": valor,
        "ts": time.time(),
        "ttl": int(ttl if ttl is not None else ttl_para(intent)),
    }


def _podar(datos: dict) -> dict:
    if len(datos) <= MAX_ENTRADAS:
        return datos

    def _ts(item):
        valor = item[1]
        return valor.get("ts", 0) if isinstance(valor, dict) else 0

    sobrantes = len(datos) - MAX_ENTRADAS
    for clave, _ in sorted(datos.items(), key=_ts)[:sobrantes]:
        datos.pop(clave, None)
    return datos


def cargar(ruta: str | None = None) -> dict:
    ruta = ruta or RUTA_CACHE
    if not os.path.exists(ruta):
        return {}
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception as e:
        print(f"[ERROR CACHE] No se pudo leer {ruta}: {e}")
        return {}


def guardar_disco(datos: dict, ruta: str | None = None) -> None:
    ruta = ruta or RUTA_CACHE
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERROR CACHE] No se pudo guardar {ruta}: {e}")


def obtener(termino: str, ruta: str | None = None):
    with _LOCK:
        return buscar(cargar(ruta), termino)


def guardar(termino: str, valor, ttl=None, intent=None,
            ruta: str | None = None) -> None:
    with _LOCK:
        datos = cargar(ruta)
        datos[normalizar(termino)] = construir_entrada(valor, ttl, intent)
        _podar(datos)
        guardar_disco(datos, ruta)


def limpiar_expirados(ruta: str | None = None) -> int:
    """Elimina entradas nuevas vencidas del disco. Devuelve cuántas quitó."""
    with _LOCK:
        datos = cargar(ruta)
        antes = len(datos)
        vigentes = {
            k: v for k, v in datos.items()
            if not isinstance(v, dict)
            or entrada_vigente(v.get("valor"), v.get("ts", 0), v.get("ttl", 0))
        }
        quitadas = antes - len(vigentes)
        if quitadas:
            guardar_disco(vigentes, ruta)
        return quitadas
