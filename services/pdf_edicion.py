"""Edición de páginas y recuperación de escaneos mediante herramientas locales."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from services.pdf_sesion import registrar, trabajo, verificar_pdf
from services.run_context import comprobar
from services.tools.archivos_util import destino_unico, resolver_entrada, resolver_salida


def _pagina(doc, numero):
    if type(numero) is not int or not 1 <= numero <= len(doc):
        raise ValueError(f"Indica una hoja física entre 1 y {len(doc)}.")
    return doc[numero - 1]


def _rectangulo(pagina, valores):
    import pymupdf
    rect = pymupdf.Rect(valores)
    caja = pagina.rect * pagina.derotation_matrix
    if rect.is_empty or not caja.contains(rect):
        raise ValueError("La región debe quedar dentro de la página.")
    return rect


def _poner_texto(pagina, rect, texto, tamano):
    if pagina.insert_textbox(rect, str(texto), fontname="helv", fontsize=tamano) < 0:
        raise ValueError(f"El texto no cabe en la región de la hoja {pagina.number + 1}.")


def _reemplazar(pagina, anterior, nuevo):
    import pymupdf
    cajas = []
    for coincidencia in pagina.search_for(anterior):
        texto = pagina.get_text("text", clip=coincidencia + (-0.5, -0.5, 0.5, 0.5))
        if texto.strip() == anterior:
            cajas.append(coincidencia)
    if len(cajas) != 1:
        raise ValueError(f"Se encontraron {len(cajas)} coincidencias exactas en la hoja {pagina.number + 1}.")
    caja = cajas[0]
    fuente = pymupdf.Font("helv")
    tamano = caja.height / (fuente.ascender - fuente.descender)
    if fuente.text_length(nuevo, fontsize=tamano) > caja.width + 0.05:
        raise ValueError(f"El texto de reemplazo no cabe en la hoja {pagina.number + 1}.")
    pagina.add_redact_annot(caja, fill=False, cross_out=False)
    pagina.apply_redactions(images=0, graphics=0)
    if nuevo:
        pagina.insert_text((caja.x0, caja.y0 + tamano * fuente.ascender), nuevo,
                           fontname="helv", fontsize=tamano)


def _rellenar(pagina, campos):
    widgets = {}
    for campo in pagina.widgets() or []:
        widgets.setdefault(campo.field_name, []).append(campo)
    for nombre, valor in campos.items():
        coincidencias = widgets.get(nombre, [])
        if len(coincidencias) != 1:
            raise ValueError(f"Identifica un campo único llamado {nombre} en la hoja {pagina.number + 1}.")
        campo = coincidencias[0]
        campo.field_value = valor
        campo.update()


@registrar("Edición")
def editar_pdf(origen, destino=None, *, cambios=(), paginas=None, ocr=None, idioma="spa+eng"):
    import pymupdf
    fuente = resolver_entrada(origen)
    salida = resolver_salida(destino or destino_unico(fuente.with_stem(f"{fuente.stem}_editado")))
    if fuente == salida or salida.exists() or salida.suffix.lower() != ".pdf":
        raise ValueError("Elige el nombre de un PDF nuevo para guardar la edición.")
    if not cambios and not ocr:
        raise ValueError("Indica qué cambios aplicar al PDF.")
    if ocr not in (None, "ocr", "reconstruir"):
        raise ValueError("Selecciona OCR o reconstrucción.")
    with trabajo() as cache, pymupdf.open(fuente) as doc:
        if not doc.is_pdf or doc.needs_pass:
            raise ValueError("Se necesita un PDF que se pueda abrir sin contraseña.")
        if ocr:
            _reconocer(doc, cache, paginas, ocr, idioma)
        for cambio in cambios:
            comprobar()
            pagina = _pagina(doc, cambio["pagina"])
            accion = cambio["accion"]
            if accion == "texto":
                _poner_texto(pagina, _rectangulo(pagina, cambio["region"]), cambio["texto"],
                             float(cambio.get("tamano") or 11))
            elif accion == "imagen":
                pagina.insert_image(_rectangulo(pagina, cambio["region"]),
                                     filename=str(resolver_entrada(cambio["archivo"])))
            elif accion == "reemplazar":
                _reemplazar(pagina, cambio["anterior"], cambio["nuevo"])
            elif accion == "campos":
                _rellenar(pagina, cambio["campos"])
            else:
                raise ValueError(f"Edición desconocida: {accion}")
        with tempfile.TemporaryDirectory(dir=salida.parent) as temporal:
            candidato = Path(temporal) / salida.name
            doc.save(candidato, garbage=4, deflate=True)
            verificar_pdf(candidato)
            comprobar()
            if os.name == "nt":
                candidato.rename(salida)
            else:
                os.link(candidato, salida)
    return salida


def _tesseract():
    ruta = shutil.which("tesseract")
    if ruta:
        return ruta
    for carpeta in ("ProgramFiles", "ProgramFiles(x86)"):
        opcion = Path(os.environ.get(carpeta, "")) / "Tesseract-OCR" / "tesseract.exe"
        if opcion.is_file():
            return str(opcion)
    raise ValueError("Instala Tesseract OCR y agrega su carpeta al PATH para reconocer escaneos.")


def _ejecutar_ocr(exe, *argumentos, aceptar_error=False):
    from services.run_context import comunicar
    from services.tools.ejecutar import _matar_arbol

    with subprocess.Popen([exe, *map(str, argumentos)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", errors="replace", start_new_session=os.name != "nt",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proceso:
        try:
            salida, error = comunicar(proceso, 120, _matar_arbol)
        except subprocess.TimeoutExpired as exc:
            _matar_arbol(proceso)
            raise ValueError("Tesseract excedió el tiempo de reconocimiento de la hoja.") from exc
        if proceso.returncode and not aceptar_error:
            raise ValueError(f"Tesseract no completó el reconocimiento: {error.strip()[-360:]}")
    return salida


def _reconocer(doc, cache, paginas, modo, idioma):
    import pymupdf
    from PIL import Image, ImageChops, ImageOps

    exe = _tesseract()
    disponibles = _ejecutar_ocr(exe, "--list-langs").splitlines()
    faltan = set(idioma.split("+")) - set(s.strip() for s in disponibles)
    if faltan:
        raise ValueError("Faltan los idiomas de Tesseract: " + ", ".join(sorted(faltan)))
    numeros = sorted(set(paginas if paginas is not None else range(1, len(doc) + 1)))
    for numero in numeros:
        _pagina(doc, numero)
    for numero in numeros:
        comprobar()
        original = _pagina(doc, numero)
        if original.get_text().strip():
            continue
        base = cache / f"ocr-{numero}"
        imagen = base.with_suffix(".png")
        original.get_pixmap(dpi=300, alpha=False).save(imagen)
        if modo == "reconstruir":
            osd = _ejecutar_ocr(exe, imagen, "stdout", "--psm", "0", aceptar_error=True)
            rotacion = re.search(r"Rotate:\s*(90|180|270)", osd)
            with Image.open(imagen) as foto:
                foto = ImageOps.exif_transpose(foto).convert("RGB")
                if rotacion:
                    foto = foto.rotate(-int(rotacion[1]), expand=True, fillcolor="white")
                fondo = Image.new("L", foto.size, 255)
                margen = ImageChops.difference(foto.convert("L"), fondo).point(
                    lambda v: 255 if v > 45 else 0).getbbox()
                if margen:
                    x0, y0, x1, y1 = margen
                    foto = foto.crop((max(0, x0 - 30), max(0, y0 - 30),
                                      min(foto.width, x1 + 30), min(foto.height, y1 + 30)))
                foto.save(imagen, dpi=(300, 300))
        _ejecutar_ocr(exe, imagen, base, "-l", idioma, "--dpi", "300", "pdf", "tsv")
        reemplazo = base.with_suffix(".pdf")
        with pymupdf.open(reemplazo) as reconocida:
            if modo == "ocr" and not reconocida[0].get_text().strip():
                raise ValueError(f"No se pudo reconocer texto en la hoja {numero}.")
            if modo == "reconstruir":
                _reconstruir_pagina(reconocida[0], base.with_suffix(".tsv"), imagen)
                datos = reconocida.tobytes()
                with pymupdf.open(stream=datos, filetype="pdf") as corregida:
                    doc.insert_pdf(corregida, start_at=numero - 1)
            else:
                # Conserva la página original y superpone solo el texto reconocido.
                import csv
                with base.with_suffix(".tsv").open(encoding="utf-8", newline="") as flujo:
                    if not _insertar_ocr(original, csv.DictReader(flujo, delimiter="\t"), imagen, visible=False):
                        raise ValueError(f"No se pudo reconocer texto legible en la hoja {numero}.")
        if modo == "reconstruir":
            doc.delete_page(numero)


def _insertar_ocr(pagina, filas, imagen, *, visible):
    import pymupdf
    from PIL import Image
    with Image.open(imagen) as foto:
        sx, sy = pagina.rect.width / foto.width, pagina.rect.height / foto.height
    palabras = []
    for fila in filas:
        if not (fila.get("text") or "").strip():
            continue
        x, y, ancho, alto = (int(fila[k]) for k in ("left", "top", "width", "height"))
        texto = fila["text"].strip()
        if float(fila["conf"]) < 40:
            if not visible:
                continue
            texto = "[ilegible]"
        caja = pymupdf.Rect(x*sx, y*sy, (x+ancho)*sx, (y+alto)*sy)
        if visible:
            pagina.draw_rect(caja + (-1, -1, 1, 1), color=None, fill=(1, 1, 1), overlay=True)
        palabras.append((caja, texto))
    for caja, texto in palabras:
        tamano = min(caja.height, caja.width / max(0.1, pymupdf.get_text_length(texto)))
        pagina.insert_text(caja.bl + (0, -caja.height * .14), texto,
                           fontsize=max(1, tamano), render_mode=0 if visible else 3)
    return len(palabras)


def _reconstruir_pagina(pagina, tsv, imagen):
    import csv
    # El PDF OCR contiene una capa de texto invisible. Retírala antes de recomponer.
    pagina.add_redact_annot(pagina.rect, fill=False, cross_out=False)
    pagina.apply_redactions(images=0, graphics=0)
    with tsv.open(encoding="utf-8", newline="") as flujo:
        cantidad = _insertar_ocr(pagina, csv.DictReader(flujo, delimiter="\t"), imagen, visible=True)
    if not cantidad:
        pagina.insert_text((24, 24), "[Texto ilegible en esta hoja]", fontsize=10)
