import re
import difflib
from typing import List, Dict


def extraer_codigo(respuesta_ia: str) -> str:
    patron = re.compile(r"```(?:[a-zA-Z0-9_+-]*)\n?(.*?)```", re.DOTALL)
    bloques = patron.findall(respuesta_ia)

    if not bloques:
        return respuesta_ia.strip()

    bloque_mas_largo = max(bloques, key=len)
    return bloque_mas_largo.strip()


def extraer_bloque_incompleto(respuesta_ia: str):
    """Bloque de código sin cerca de cierre (respuesta cortada).

    Devuelve ``(texto_antes, lenguaje, codigo, "")`` o ``None``. Permite
    renderizar y copiar código que quedó sin el ``` de cierre.
    """
    m = re.search(r"```(\w*)\n?(.*)$", respuesta_ia or "", re.DOTALL)
    if not m:
        return None
    lenguaje = (m.group(1) or "").strip()
    codigo = (m.group(2) or "").strip("\n")
    if not codigo.strip():
        return None
    texto_antes = respuesta_ia[:m.start()].strip()
    return texto_antes, lenguaje, codigo, ""


def generar_diff(codigo_original: str, codigo_nuevo: str) -> List[Dict[str, str]]:
    lineas_originales = codigo_original.splitlines()
    lineas_nuevas = codigo_nuevo.splitlines()

    diferenciador = difflib.Differ()
    resultado_diff = diferenciador.compare(lineas_originales, lineas_nuevas)

    mapa_tipos = {
        "+ ": "añadido",
        "- ": "borrado",
        "  ": "igual",
    }

    cambios: List[Dict[str, str]] = []
    for linea in resultado_diff:
        prefijo = linea[:2]
        if prefijo == "? ":
            continue

        tipo = mapa_tipos.get(prefijo, "igual")
        texto = linea[2:]
        cambios.append({"tipo": tipo, "texto": texto})

    return cambios


def aplicar_cambios(ruta_archivo: str, codigo_nuevo: str) -> bool:
    try:
        with open(ruta_archivo, "w", encoding="utf-8") as archivo:
            archivo.write(codigo_nuevo)
        return True
    except (FileNotFoundError, PermissionError, OSError):
        return False