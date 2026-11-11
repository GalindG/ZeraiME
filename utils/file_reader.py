
import os

MAX_CARACTERES_EXTRACCION = 20000


def _extraer_pdf(ruta: str) -> str:
    import fitz  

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
    with open(ruta, "r", encoding="utf-8-sig", errors="replace") as archivo:
        return archivo.read(MAX_CARACTERES_EXTRACCION + 1)


def extraer_texto_archivo(ruta: str) -> str:
    from utils.workspace import EXTENSIONES_TEXTO
    extension = os.path.splitext(ruta)[1].lower()

    if extension == ".pdf":
        texto = _extraer_pdf(ruta)
    elif extension == ".docx":
        texto = _extraer_docx(ruta)
    elif extension in EXTENSIONES_TEXTO:
        texto = _extraer_txt(ruta)
    else:
        raise ValueError(f"Formato no soportado: {extension}")

    texto = texto.strip()
    if len(texto) > MAX_CARACTERES_EXTRACCION:
        texto = texto[:MAX_CARACTERES_EXTRACCION].rsplit(" ", 1)[0] + "\n[...documento truncado...]"

    if not texto:
        raise ValueError("El archivo no contiene texto extraíble (¿es un PDF escaneado como imagen?).")

    return texto
