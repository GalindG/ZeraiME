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