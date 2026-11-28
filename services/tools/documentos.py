"""Creación y edición de Word, Excel, PowerPoint y PDF."""
import json
from pathlib import Path
import re

from services.pdf_sesion import guardar_markdown, registrar
from services.tools.archivos_util import resolver_entrada, resolver_salida


def _secciones(contenido):
    if isinstance(contenido, str):
        try:
            contenido = json.loads(contenido)
        except ValueError:
            return [{"titulo": "Contenido", "texto": contenido}]
    if isinstance(contenido, dict):
        contenido = contenido.get("secciones") or [contenido]
    return contenido or []


def _texto(valor):
    return "" if valor is None else str(valor)


def crear_word(ruta, titulo="Documento", secciones=None, autor=""):
    from docx import Document
    from docx.shared import Inches, Pt
    destino = resolver_salida(ruta)
    doc = Document()
    doc.core_properties.title = titulo
    doc.core_properties.author = autor
    doc.add_heading(titulo, level=0)
    if autor:
        p = doc.add_paragraph(f"Autor: {autor}")
        p.runs[0].font.size = Pt(10)
    for sec in _secciones(secciones):
        if not isinstance(sec, dict):
            doc.add_paragraph(_texto(sec))
            continue
        if sec.get("nueva_pagina"):
            doc.add_page_break()
        if sec.get("titulo"):
            doc.add_heading(_texto(sec["titulo"]), level=1)
        if sec.get("texto"):
            for parrafo in _texto(sec["texto"]).split("\n\n"):
                doc.add_paragraph(parrafo)
        for item in sec.get("bullets") or []:
            doc.add_paragraph(_texto(item), style="List Bullet")
        if sec.get("tabla"):
            filas = sec["tabla"]
            if filas:
                tabla = doc.add_table(rows=len(filas), cols=len(filas[0]))
                tabla.style = "Table Grid"
                for i, fila in enumerate(filas):
                    for j, valor in enumerate(fila):
                        tabla.cell(i, j).text = _texto(valor)
        imagenes = list(sec.get("imagenes") or [])
        if sec.get("imagen"):
            imagenes.insert(0, sec["imagen"])
        for imagen in imagenes:
            ruta_img = imagen.get("ruta") if isinstance(imagen, dict) else imagen
            if not ruta_img:
                continue
            try:
                doc.add_picture(str(resolver_entrada(ruta_img)),
                                width=Inches(5.5))
            except Exception:
                pass
    doc.save(destino)
    return destino


def crear_pptx(ruta, titulo="Presentación", slides=None, autor=""):
    from pptx import Presentation
    from pptx.util import Inches
    destino = resolver_salida(ruta)
    prs = Presentation()
    portada = prs.slides.add_slide(prs.slide_layouts[0])
    portada.shapes.title.text = titulo
    if portada.placeholders and len(portada.placeholders) > 1 and autor:
        portada.placeholders[1].text = autor
    for sec in _secciones(slides):
        if not isinstance(sec, dict):
            sec = {"titulo": "Diapositiva", "bullets": [sec]}
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = _texto(sec.get("titulo") or "Diapositiva")
        cuerpo = slide.placeholders[1].text_frame
        cuerpo.text = ""
        elementos = list(sec.get("bullets") or [])
        if sec.get("texto"):
            elementos = _texto(sec["texto"]).split("\n") + elementos
        for i, item in enumerate(elementos):
            p = cuerpo.paragraphs[0] if i == 0 else cuerpo.add_paragraph()
            p.text = _texto(item)
            p.level = 0
        imagenes = list(sec.get("imagenes") or [])
        if sec.get("imagen"):
            imagenes.insert(0, sec["imagen"])
        for indice, imagen in enumerate(imagenes):
            ruta_img = imagen.get("ruta") if isinstance(imagen, dict) else imagen
            if not ruta_img:
                continue
            try:
                if len(imagenes) == 1:
                    left, top, ancho = Inches(1), Inches(2), Inches(6)
                else:
                    left = Inches(0.6 + (indice % 2) * 4.3)
                    top = Inches(1.5 + (indice // 2) * 1.8)
                    ancho = Inches(3.7)
                slide.shapes.add_picture(str(resolver_entrada(ruta_img)),
                                         left, top, width=ancho)
            except Exception:
                pass
    prs.save(destino)
    return destino


def crear_xlsx(ruta, hojas=None, titulo="Hoja1"):
    import openpyxl
    destino = resolver_salida(ruta)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    hojas = hojas or {"Hoja1": []}
    if isinstance(hojas, str):
        try:
            hojas = json.loads(hojas)
        except ValueError:
            hojas = {"Hoja1": [["Contenido", hojas]]}
    if isinstance(hojas, list):
        hojas = {titulo: hojas}
    for nombre, filas in hojas.items():
        ws = wb.create_sheet(_texto(nombre)[:31])
        for fila in filas or []:
            ws.append(fila if isinstance(fila, list) else [fila])
        for columna in ws.columns:
            maximo = max((len(_texto(c.value)) for c in columna), default=8)
            ws.column_dimensions[columna[0].column_letter].width = min(60, max(10, maximo + 2))
    wb.save(destino)
    return destino


@registrar("Creación", markdown=True)
def crear_pdf(ruta, titulo="Documento", secciones=None, autor="", portada=True,
              imagen_portada=None, *, numerar=True):
    import html
    from datetime import date
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, PageBreak,
                                    Table, TableStyle, Image as RLImage)
    from reportlab.lib import colors
    from PIL import Image as PILImage

    def _imagen_flujo(ruta_img, max_ancho=8 * cm, max_alto=5 * cm):
        try:
            with PILImage.open(ruta_img) as imagen:
                ancho, alto = imagen.size
            escala = min(max_ancho / max(1, ancho), max_alto / max(1, alto))
            return RLImage(str(ruta_img), width=ancho * escala,
                           height=alto * escala)
        except Exception:
            return None

    destino = resolver_salida(ruta)
    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(name="PortadaTitulo", parent=estilos["Title"],
                               fontSize=28, leading=34, spaceAfter=18))
    estilos.add(ParagraphStyle(name="PortadaAutor", parent=estilos["Normal"],
                               fontSize=14, alignment=1, spaceAfter=6))
    estilos.add(ParagraphStyle(name="Cuerpo", parent=estilos["BodyText"],
                               fontSize=11, leading=16, spaceAfter=8))
    estilos.add(ParagraphStyle(name="Tabla", parent=estilos["BodyText"],
                               fontSize=9, leading=11, spaceAfter=0))

    def pie(canvas, doc):
        if not numerar:
            return
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(destino), pagesize=letter,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                            topMargin=2.2 * cm, bottomMargin=2.2 * cm,
                            title=titulo, author=autor)
    flujo = []
    if portada:
        flujo += [Spacer(1, 2 * cm)]
        if imagen_portada:
            logo = _imagen_flujo(imagen_portada, max_ancho=7 * cm,
                                 max_alto=5 * cm)
            if logo is not None:
                flujo += [logo, Spacer(1, 1.5 * cm)]
        flujo += [Paragraph(html.escape(titulo), estilos["PortadaTitulo"]),
                  Paragraph(html.escape(autor or "ZeraiME"), estilos["PortadaAutor"]),
                  Paragraph(date.today().strftime("%d/%m/%Y"), estilos["PortadaAutor"]),
                  PageBreak()]
    else:
        flujo += [Paragraph(html.escape(titulo), estilos["Title"]), Spacer(1, 10)]
    contenido = _secciones(secciones)
    from services.tools.graficas import expandir_graficas
    graficas = expandir_graficas(contenido, destino.parent)

    def _agregar_tabla(filas):
        columnas = max(1, len(filas[0])) if filas else 1
        ancho = doc.width / columnas
        filas = [[Paragraph(html.escape(_texto(c)), estilos["Tabla"])
                  for c in fila] for fila in filas]
        if filas:
            tabla = Table(filas, colWidths=[ancho] * columnas, repeatRows=1)
            tabla.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f2f8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            flujo.extend([Spacer(1, 6), tabla, Spacer(1, 8)])

    def _agregar_cuerpo(sec):
        for parrafo in _texto(sec.get("texto")).split("\n\n"):
            if parrafo.strip():
                flujo.append(Paragraph(
                    html.escape(parrafo).replace("\n", "<br/>"),
                    estilos["Cuerpo"]))
        imagenes_seccion = list(sec.get("imagenes") or [])
        if sec.get("imagen"):
            imagenes_seccion.insert(0, sec["imagen"])
        for imagen in imagenes_seccion:
            ruta_img = imagen.get("ruta") if isinstance(imagen, dict) else imagen
            elemento = _imagen_flujo(ruta_img) if ruta_img else None
            if elemento is not None:
                flujo.extend([Spacer(1, 6), elemento, Spacer(1, 6)])
            explicacion = (imagen.get("explicacion")
                           if isinstance(imagen, dict) else "")
            if explicacion:
                flujo.append(Paragraph(html.escape(_texto(explicacion)),
                                       estilos["Cuerpo"]))
        for item in sec.get("bullets") or []:
            texto = _texto(item)
            enlace = re.search(r"(?:^|\s)(https?://[^\s<>]+)$", texto)
            if enlace:
                titulo = texto[:enlace.start()].strip() or enlace[1]
                texto = f'<link href="{html.escape(enlace[1], quote=True)}">{html.escape(titulo)}</link>'
            else:
                texto = html.escape(texto)
            flujo.append(Paragraph("• " + texto,
                                   estilos["Cuerpo"]))
        if sec.get("tabla"):
            _agregar_tabla(sec["tabla"])

    def _agregar_seccion(sec):
        if sec.get("nueva_pagina"):
            flujo.append(PageBreak())
        if sec.get("titulo"):
            flujo.append(Paragraph(html.escape(_texto(sec["titulo"])),
                                   estilos["Heading2"]))
        _agregar_cuerpo(sec)
        for sub in sec.get("subsecciones") or []:
            if not isinstance(sub, dict):
                continue
            flujo.append(Paragraph(html.escape(_texto(sub.get("titulo"))),
                                   estilos["Heading3"]))
            _agregar_cuerpo(sub)
        flujo.append(Spacer(1, 8))

    try:
        for sec in contenido:
            if not isinstance(sec, dict):
                flujo.append(Paragraph(html.escape(_texto(sec)),
                                       estilos["Cuerpo"]))
                continue
            _agregar_seccion(sec)
        doc.build(flujo, onFirstPage=pie, onLaterPages=pie)
    finally:
        for ruta in graficas:
            try:
                Path(ruta).unlink(missing_ok=True)
            except OSError:
                pass
    from services.pdf_sesion import carpeta_del_trabajo
    from services.run_context import actual
    if actual() and not carpeta_del_trabajo() and destino.suffix.lower() == ".pdf":
        guardar_markdown(destino, titulo, autor, contenido, ["PDF maquetado con ReportLab."])
    return destino



def crear_documento(tipo, ruta, titulo="Documento", contenido=None, autor="", portada=True):
    tipo = (tipo or "pdf").lower().strip().lstrip(".")
    if tipo in ("word", "docx"):
        return crear_word(ruta, titulo, contenido, autor)
    if tipo in ("excel", "xlsx", "hoja"):
        return crear_xlsx(ruta, contenido, "Hoja1")
    if tipo in ("powerpoint", "pptx", "presentacion", "presentación"):
        return crear_pptx(ruta, titulo, contenido, autor)
    if tipo in ("latex", "tex", "pdf_latex"):
        from services.tools.latex_pdf import crear_pdf_latex
        return crear_pdf_latex(ruta, titulo=titulo, autor=autor,
                               secciones=contenido, portada=portada)
    if tipo in ("pdf",):
        return crear_pdf(ruta, titulo, contenido, autor, portada)
    raise ValueError(f"Tipo de documento no soportado: {tipo}")


def editar_documento(ruta, reemplazos=None, agregar_texto=None):
    origen = resolver_entrada(ruta)
    ext = origen.suffix.lower()
    reemplazos = reemplazos or {}
    if isinstance(reemplazos, str):
        try:
            reemplazos = json.loads(reemplazos)
        except ValueError:
            reemplazos = {}
    if ext == ".docx":
        from docx import Document
        doc = Document(origen)
        for parrafo in doc.paragraphs:
            for viejo, nuevo in reemplazos.items():
                if viejo in parrafo.text:
                    for run in parrafo.runs:
                        run.text = run.text.replace(viejo, nuevo)
        for tabla in doc.tables:
            for fila in tabla.rows:
                for celda in fila.cells:
                    for viejo, nuevo in reemplazos.items():
                        if viejo in celda.text:
                            celda.text = celda.text.replace(viejo, nuevo)
        if agregar_texto:
            doc.add_paragraph(_texto(agregar_texto))
        doc.save(origen)
    elif ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(origen)
        for slide in prs.slides:
            for shape in slide.shapes:
                if not getattr(shape, "has_text_frame", False):
                    continue
                for parrafo in shape.text_frame.paragraphs:
                    for viejo, nuevo in reemplazos.items():
                        if viejo in parrafo.text:
                            for run in parrafo.runs:
                                run.text = run.text.replace(viejo, nuevo)
        if agregar_texto:
            slide = prs.slides.add_slide(prs.slide_layouts[6])
            caja = slide.shapes.add_textbox(30, 30, 640, 400)
            caja.text_frame.text = _texto(agregar_texto)
        prs.save(origen)
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(origen)
        for ws in wb.worksheets:
            for fila in ws.iter_rows():
                for celda in fila:
                    if isinstance(celda.value, str):
                        for viejo, nuevo in reemplazos.items():
                            celda.value = celda.value.replace(viejo, nuevo)
        if agregar_texto:
            ws = wb.active
            ws.append([_texto(agregar_texto)])
        wb.save(origen)
    else:
        raise ValueError("Solo puedo editar .docx, .pptx, .xlsx o .xlsm.")
    return origen


def documento_a_texto(ruta):
    origen = resolver_entrada(ruta)
    ext = origen.suffix.lower()
    if ext == ".docx":
        from docx import Document
        return "\n".join(p.text for p in Document(origen).paragraphs)
    if ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(origen)
        partes = []
        for i, slide in enumerate(prs.slides, 1):
            textos = [s.text for s in slide.shapes if getattr(s, "has_text_frame", False)]
            partes.append(f"--- Diapositiva {i} ---\n" + "\n".join(textos))
        return "\n\n".join(partes)
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(origen, read_only=True, data_only=True)
        partes = []
        for ws in wb.worksheets:
            partes.append(f"--- {ws.title} ---")
            for fila in ws.iter_rows(values_only=True):
                partes.append("\t".join(_texto(v) for v in fila))
        wb.close()
        return "\n".join(partes)
    if ext == ".pdf":
        import pymupdf
        doc = pymupdf.open(origen)
        texto = "\n\n".join(p.get_text("text") for p in doc)
        doc.close()
        return texto
    return origen.read_text(encoding="utf-8", errors="ignore")


def _h_documento_crear(p):
    from services.tools.avanzado import exigir
    exigir()
    tipo = p.get("tipo") or p.get("formato") or "pdf"
    ruta = p.get("ruta") or p.get("archivo") or p.get("nombre")
    if not ruta:
        return "ERROR: falta 'ruta' del documento."
    contenido = p.get("contenido") or p.get("secciones") or []
    try:
        destino = crear_documento(tipo, ruta, p.get("titulo") or "Documento",
                                  contenido, p.get("autor") or "",
                                  p.get("portada", True))
        return f"OK documento creado: {destino}"
    except Exception as exc:
        return f"ERROR al crear documento: {exc}"


def _h_documento_editar(p):
    from services.tools.avanzado import exigir
    exigir()
    ruta = p.get("ruta") or p.get("archivo") or p.get("nombre")
    if not ruta:
        return "ERROR: falta 'ruta'."
    try:
        if Path(ruta).suffix.lower() == ".pdf":
            from services.pdf_edicion import editar_pdf
            cambios = p.get("cambios") or []
            destino = editar_pdf(ruta, p.get("destino"), cambios=cambios,
                                  paginas=p.get("paginas"), ocr=p.get("ocr"),
                                  idioma=p.get("idioma") or "spa+eng")
            return f"OK documento editado: {destino}"
        destino = editar_documento(ruta, p.get("reemplazos") or p.get("cambios") or {},
                                   p.get("agregar_texto")) 
        return f"OK documento editado: {destino}"
    except Exception as exc:
        return f"ERROR al editar documento: {exc}"


def _h_documento_leer(p):
    ruta = p.get("ruta") or p.get("archivo") or p.get("nombre")
    if not ruta:
        return "ERROR: falta 'ruta'."
    try:
        return documento_a_texto(ruta)[:20000]
    except Exception as exc:
        return f"ERROR al leer documento: {exc}"
