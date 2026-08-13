"""
file_reader.py
--------------
Extracción de texto para el sistema RAG ligero de ZeraiME.
Soporta PDF (PyMuPDF), DOCX (python-docx) y TXT plano.

Se ejecuta SIEMPRE en un hilo secundario desde chat_tab.py para no congelar
la interfaz mientras se procesan archivos grandes (requerimiento de UI I/O
asíncrona del stack de customtkinter).

Dependencias nuevas requeridas:
    pip install pymupdf python-docx
"""

import os

# Tope de seguridad ANTES de que el texto llegue a ai_agent.py. ai_agent.py
# vuelve a truncar a su propio límite (MAX_CARACTERES_ARCHIVO_ADJUNTO,
# pensado para no desbordar el num_ctx del modelo); este tope aquí solo
# evita cargar a memoria un PDF/DOCX gigante completo antes de truncarlo.
MAX_CARACTERES_EXTRACCION = 20000


def _extraer_pdf(ruta: str) -> str:
    import fitz  # PyMuPDF

    texto_partes = []
    documento = fitz.open(ruta)
    try:
        for pagina in documento:
            texto_partes.append(pagina.get_text())
            if sum(len(t) for t in texto_partes) > MAX_CARACTERES_EXTRACCION:
                break
    finally:
        documento.close()
    return "\n".join(texto_partes)


def _extraer_docx(ruta: str) -> str:
    import docx

    documento = docx.Document(ruta)
    partes = [p.text for p in documento.paragraphs if p.text.strip()]
    return "\n".join(partes)


def _extraer_txt(ruta: str) -> str:
    with open(ruta, "r", encoding="utf-8", errors="ignore") as archivo:
        return archivo.read()


def extraer_texto_archivo(ruta: str) -> str:
    """Punto de entrada único. Devuelve el texto extraído (truncado a un
    tope de seguridad) o lanza una excepción si el formato no es soportado
    o falla la lectura. Diseñado para llamarse desde un hilo secundario."""
    extension = os.path.splitext(ruta)[1].lower()

    if extension == ".pdf":
        texto = _extraer_pdf(ruta)
    elif extension == ".docx":
        texto = _extraer_docx(ruta)
    elif extension == ".txt":
        texto = _extraer_txt(ruta)
    else:
        raise ValueError(f"Formato no soportado: {extension}")

    texto = texto.strip()
    if len(texto) > MAX_CARACTERES_EXTRACCION:
        texto = texto[:MAX_CARACTERES_EXTRACCION].rsplit(" ", 1)[0] + "\n[...documento truncado...]"

    if not texto:
        raise ValueError("El archivo no contiene texto extraíble (¿es un PDF escaneado como imagen?).")

    return texto