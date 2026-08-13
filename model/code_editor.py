import re
import difflib
from typing import List, Dict


def extraer_codigo(respuesta_ia: str) -> str:
    """
    Extrae el contenido de bloques de código Markdown (```...```) presentes
    en una respuesta de IA.

    Si existen múltiples bloques de código, se devuelve el más largo
    (en número de caracteres, ya sin los delimitadores). Si no se encuentra
    ningún bloque de código Markdown, se devuelve el string original sin
    espacios en blanco sobrantes al inicio o al final.

    Args:
        respuesta_ia: Texto completo devuelto por el modelo de IA.

    Returns:
        El código extraído del bloque más largo, o el texto original
        (sin espacios sobrantes) si no hay bloques de código.
    """
    patron = re.compile(r"```(?:[a-zA-Z0-9_+-]*)\n?(.*?)```", re.DOTALL)
    bloques = patron.findall(respuesta_ia)

    if not bloques:
        return respuesta_ia.strip()

    bloque_mas_largo = max(bloques, key=len)
    return bloque_mas_largo.strip()


def generar_diff(codigo_original: str, codigo_nuevo: str) -> List[Dict[str, str]]:
    """
    Genera una lista de diferencias línea por línea entre dos versiones
    de código, usando la librería estándar difflib.

    Cada elemento de la lista es un diccionario con las claves:
        - 'tipo': 'añadido', 'borrado' o 'igual'
        - 'texto': el contenido de la línea correspondiente (sin el
          prefijo de dos caracteres que usa difflib internamente)

    Las líneas marcadas como '?' por difflib (indicadores de detalle
    intra-línea) se omiten, ya que no representan contenido real.

    Args:
        codigo_original: Código fuente antes de los cambios.
        codigo_nuevo: Código fuente después de los cambios.

    Returns:
        Lista de diccionarios describiendo cada línea y su estado,
        lista para ser iterada y pintada en una interfaz gráfica.
    """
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
    """
    Sobrescribe de forma segura el archivo indicado con el nuevo código,
    utilizando codificación UTF-8.

    Args:
        ruta_archivo: Ruta al archivo que se desea sobrescribir.
        codigo_nuevo: Contenido que se escribirá en el archivo.

    Returns:
        True si el archivo se guardó correctamente, False si ocurrió
        algún error (archivo no encontrado, permisos insuficientes u
        otro error de E/S).
    """
    try:
        with open(ruta_archivo, "w", encoding="utf-8") as archivo:
            archivo.write(codigo_nuevo)
        return True
    except (FileNotFoundError, PermissionError, OSError):
        return False