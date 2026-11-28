"""Conversor amplio: imÃ¡genes, PDF, audio/vÃ­deo, Office, texto y comprimidos."""
import csv
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

from services.tools.archivos_util import destino_unico, resolver_entrada, resolver_salida
from services.pdf_sesion import registrar
from services.run_context import comprobar

IMAGENES = {"png", "jpg", "jpeg", "webp", "bmp", "tiff", "tif", "ico", "gif"}
AUDIO = {"mp3", "wav", "ogg", "flac", "m4a", "aac"}
VIDEO = {"mp4", "avi", "mkv", "mov", "webm", "gif"}
OFFICE = {"doc", "docx", "xls", "xlsx", "ppt", "pptx"}
PDF = {"pdf"}


def _ext(ruta):
    return Path(str(ruta)).suffix.lower().lstrip(".")


def _ffmpeg():
    ruta = shutil.which("ffmpeg")
    if ruta:
        return ruta
    candidato = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe"
    return str(candidato) if candidato.exists() else None


def _run(cmd, timeout=900):
    proceso = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if proceso.returncode != 0:
        detalle = (proceso.stderr or proceso.stdout or "").strip()
        raise ValueError(f"Falló {' '.join(cmd[:2])}: {detalle[-800:]}")
    return proceso


def _convertir_imagen(origen, destino, formato, calidad=90):
    from PIL import Image
    img = Image.open(origen)
    formato = formato.lower()
    if formato in ("jpg", "jpeg"):
        img = img.convert("RGB")
        img.save(destino, "JPEG", quality=calidad, optimize=True)
    elif formato == "ico":
        img.save(destino, "ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    elif formato == "gif" and getattr(img, "is_animated", False):
        cuadros = []
        for i in range(1, getattr(img, "n_frames", 1)):
            img.seek(i)
            cuadros.append(img.copy())
        img.seek(0)
        img.save(destino, "GIF", save_all=True, append_images=cuadros)
    else:
        img.convert("RGBA" if formato in ("png", "webp", "gif") else "RGB").save(
            destino, formato.upper(), quality=calidad)
    return destino


def _pdf_a_imagenes(origen, destino, formato, ancho=None):
    import pymupdf
    doc = pymupdf.open(origen)
    salidas = []
    for i, pagina in enumerate(doc, start=1):
        zoom = 2.0
        if ancho:
            zoom = max(0.5, float(ancho) / max(1, pagina.rect.width))
        pix = pagina.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        destino_i = destino if len(doc) == 1 else destino.with_name(
            f"{destino.stem}_p{i:02d}{destino.suffix}")
        pix.save(str(destino_i))
        salidas.append(str(destino_i))
    doc.close()
    return salidas


def _pdf_a_texto(origen, destino):
    import pymupdf
    doc = pymupdf.open(origen)
    texto = "\n\n".join(pagina.get_text("text") for pagina in doc)
    doc.close()
    Path(destino).write_text(texto, encoding="utf-8")
    return destino


def _pdf_a_docx(origen, destino):
    import pymupdf
    from docx import Document
    doc = pymupdf.open(origen)
    salida = Document()
    for i, pagina in enumerate(doc, start=1):
        salida.add_heading(f"PÃ¡gina {i}", level=2)
        for bloque in pagina.get_text("blocks"):
            texto = (bloque[4] or "").strip()
            if texto:
                salida.add_paragraph(texto)
    doc.close()
    salida.save(destino)
    return destino


def _pdf_a_pptx(origen, destino):
    import pymupdf
    from pptx import Presentation
    doc = pymupdf.open(origen)
    prs = Presentation()
    for i, pagina in enumerate(doc, start=1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        cuadro = slide.shapes.add_textbox(30, 30, 640, 420)
        cuadro.text_frame.text = f"PÃ¡gina {i}\n\n" + pagina.get_text("text")[:1800]
    doc.close()
    prs.save(destino)
    return destino


def _portada_pdf(portada):
    if not portada:
        return None
    import pymupdf
    ruta = resolver_entrada(portada)
    with pymupdf.open(ruta) as caratula:
        if not caratula.is_pdf or caratula.page_count != 1:
            raise ValueError("La portada debe ser un PDF de una sola página.")
    return ruta


def _pdf_operar(origen, destino, accion, paginas=None, angulo=90, *, portada=None):
    import pymupdf

    ruta_portada = _portada_pdf(portada) if accion == "dividir" else None
    with pymupdf.open(origen) as doc:
        if accion == "unir":
            for extra in paginas or []:
                with pymupdf.open(extra) as anexo:
                    doc.insert_pdf(anexo)
        elif accion == "dividir":
            salidas = []
            try:
                for i in range(len(doc)):
                    comprobar()
                    salida = destino.with_name(f"{destino.stem}_{i + 1:02d}{destino.suffix}")
                    if salida.resolve() == Path(origen).resolve():
                        raise ValueError("El nombre de la división coincide con el PDF original.")
                    with pymupdf.open() as nuevo:
                        if ruta_portada:
                            with pymupdf.open(ruta_portada) as caratula:
                                nuevo.insert_pdf(caratula)
                        nuevo.insert_pdf(doc, from_page=i, to_page=i)
                        nuevo.save(salida)
                    salidas.append(str(salida))
            except (OSError, ValueError, RuntimeError) as exc:
                exc.salidas_pdf = salidas
                raise
            return salidas
        elif accion == "rotar":
            for pagina in doc:
                pagina.set_rotation(angulo)
        if accion == "comprimir":
            doc.save(destino, garbage=4, deflate=True, clean=True)
        else:
            doc.save(destino)
    return destino


def _imagenes_a_pdf(origenes, destino):
    import pymupdf
    doc = pymupdf.open()
    for origen in origenes:
        img = pymupdf.open(origen)
        rect = img[0].rect
        pagina = doc.new_page(width=rect.width, height=rect.height)
        pagina.insert_image(pagina.rect, filename=str(origen))
        img.close()
    doc.save(destino)
    doc.close()
    return destino


@registrar("Imágenes a PDF")
def imagenes_a_pdf(origenes, destino):
    from services.tools.avanzado import exigir
    exigir()
    salida = resolver_salida(destino)
    _imagenes_a_pdf([resolver_entrada(o) for o in origenes], salida)
    return salida


@registrar("Unión")
def unir_pdfs(origenes, destino, *, portada=None):
    from services.tools.avanzado import exigir
    exigir()
    import pymupdf
    salida = resolver_salida(destino)
    doc = pymupdf.open()
    with doc:
        for origen in origenes:
            with pymupdf.open(resolver_entrada(origen)) as fuente:
                doc.insert_pdf(fuente)
        ruta_portada = _portada_pdf(portada)
        if ruta_portada:
            with pymupdf.open(ruta_portada) as caratula:
                doc.insert_pdf(caratula, start_at=0)
        doc.save(salida)
    return salida


@registrar("Operación sobre PDF")
def pdf_operar(accion, origen, destino, paginas=None, angulo=90, *, portada=None):
    from services.tools.avanzado import exigir
    exigir()
    return _pdf_operar(resolver_entrada(origen), resolver_salida(destino),
                       accion, paginas, angulo, portada=portada)


def _h_pdf_operar(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        accion = (p.get("accion") or "unir").lower()
        destino = p.get("destino") or p.get("salida") or "resultado.pdf"
        if accion == "unir":
            origenes = p.get("origenes") or p.get("archivos") or []
            if isinstance(origenes, str):
                origenes = [x.strip() for x in origenes.split(";") if x.strip()]
            return f"OK PDF unido: {unir_pdfs(origenes, destino, portada=p.get('portada'))}"
        if accion == "imagenes_a_pdf":
            origenes = p.get("origenes") or p.get("archivos") or []
            if isinstance(origenes, str):
                origenes = [x.strip() for x in origenes.split(";") if x.strip()]
            return f"OK PDF: {imagenes_a_pdf(origenes, destino)}"
        if accion == "dividir":
            return "OK PDF dividido: " + ", ".join(
                str(x) for x in pdf_operar("dividir", p.get("origen") or p.get("archivo"),
                                           destino, portada=p.get("portada")))
        return f"OK PDF: {pdf_operar(accion, p.get('origen') or p.get('archivo'),
                                     destino, p.get('paginas'), int(p.get('angulo') or 90))}"
    except Exception as exc:
        return f"ERROR PDF: {exc}"


def _texto_a_pdf(origen, destino, titulo=None):
    import html
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    texto = Path(origen).read_text(encoding="utf-8", errors="ignore")
    doc = SimpleDocTemplate(str(destino), pagesize=letter,
                            leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    estilos = getSampleStyleSheet()
    flujo = []
    if titulo:
        flujo += [Paragraph(html.escape(titulo), estilos["Title"]), Spacer(1, 12)]
    for bloque in texto.split("\n\n"):
        contenido = html.escape(bloque).replace("\n", "<br/>") or " "
        flujo.append(Paragraph(contenido, estilos["BodyText"]))
        flujo.append(Spacer(1, 6))
    doc.build(flujo)
    return destino


def _office_a_pdf(origen, destino):
    from services.tools import office_live
    return office_live.exportar_pdf(origen, destino)


def _office_a_imagenes(origen, destino):
    from services.tools import office_live
    return office_live.slides_a_png(origen, destino)


def _csv_xlsx(origen, destino, a_xlsx=True):
    import openpyxl
    if a_xlsx:
        wb = openpyxl.Workbook()
        ws = wb.active
        with open(origen, encoding="utf-8-sig", newline="") as f:
            for fila in csv.reader(f):
                ws.append(fila)
        wb.save(destino)
    else:
        wb = openpyxl.load_workbook(origen, read_only=True, data_only=True)
        ws = wb.active
        with open(destino, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(ws.iter_rows(values_only=True))
        wb.close()
    return destino


def _json_xlsx(origen, destino):
    import openpyxl
    datos = json.loads(Path(origen).read_text(encoding="utf-8"))
    wb = openpyxl.Workbook()
    ws = wb.active
    if isinstance(datos, list) and datos and isinstance(datos[0], dict):
        claves = list(datos[0])
        ws.append(claves)
        for fila in datos:
            ws.append([fila.get(c) for c in claves])
    elif isinstance(datos, list):
        for fila in datos:
            ws.append(fila if isinstance(fila, list) else [fila])
    else:
        ws.append([json.dumps(datos, ensure_ascii=False)])
    wb.save(destino)
    return destino


def _audio_video(origen, destino, formato, calidad=23, ancho=None, alto=None):
    ff = _ffmpeg()
    if not ff:
        raise ValueError("ffmpeg no está instalado o no está en PATH.")
    cmd = [ff, "-y", "-i", str(origen)]
    if formato in AUDIO:
        cmd += ["-vn", "-b:a", "192k"]
    elif formato == "gif":
        cmd += ["-vf", "fps=12,scale=960:-1:flags=lanczos"]
    else:
        cmd += ["-c:v", "libx264",
                "-crf", str(max(18, min(35, 51 - int(calidad * 0.35)))),
                "-c:a", "aac", "-b:a", "160k"]
        if ancho or alto:
            cmd += ["-vf", f"scale={ancho or -1}:{alto or -1}"]
    cmd.append(str(destino))
    _run(cmd)
    return destino


@registrar("Conversión", lambda p: _ext(p["origen"]) == "pdf"
           or str(p["formato"] or _ext(p["destino"])).lower().lstrip(".") == "pdf")
def convertir_archivo(origen, destino, formato=None, calidad=90, ancho=None, alto=None,
                      accion_pdf=None, paginas=None):
    src = resolver_entrada(origen)
    dst = resolver_salida(destino)
    e_origen = _ext(src)
    e_destino = (formato or _ext(dst)).lower().lstrip(".")
    if not e_destino:
        raise ValueError("Indica el formato de destino.")
    if e_destino == e_origen and src == dst:
        raise ValueError("El origen y el destino son el mismo archivo.")
    detalle = f"{e_origen or '?'} → {e_destino}"
    salidas = [dst]
    if e_destino == "pdf" and e_origen in IMAGENES:
        from PIL import Image
        img = Image.open(src).convert("RGB")
        img.save(dst, "PDF", resolution=150)
    elif e_destino in IMAGENES and e_origen in ("pdf",):
        salidas = _pdf_a_imagenes(src, dst, e_destino, ancho)
    elif e_destino == "pdf" and e_origen in OFFICE:
        _office_a_pdf(src, dst)
    elif e_destino in IMAGENES and e_origen in ("pptx", "ppt"):
        salidas = _office_a_imagenes(src, dst)
    elif e_destino == "docx" and e_origen == "pdf":
        _pdf_a_docx(src, dst)
    elif e_destino == "pptx" and e_origen == "pdf":
        _pdf_a_pptx(src, dst)
    elif e_destino == "txt" and e_origen == "pdf":
        _pdf_a_texto(src, dst)
    elif e_destino == "pdf" and e_origen in ("txt", "md"):
        _texto_a_pdf(src, dst, src.stem)
    elif e_destino == "xlsx" and e_origen == "csv":
        _csv_xlsx(src, dst, True)
    elif e_destino == "csv" and e_origen in ("xlsx", "xls"):
        _csv_xlsx(src, dst, False)
    elif e_destino == "xlsx" and e_origen == "json":
        _json_xlsx(src, dst)
    elif e_origen in IMAGENES and e_destino in IMAGENES:
        _convertir_imagen(src, dst, e_destino, calidad)
    elif e_origen in VIDEO and e_destino in IMAGENES:
        ff = _ffmpeg()
        if not ff:
            raise ValueError("ffmpeg no está instalado.")
        _run([ff, "-y", "-i", str(src), "-frames:v", "1", str(dst)])
    elif e_origen in (AUDIO | VIDEO) and e_destino in AUDIO:
        _audio_video(src, dst, e_destino, calidad, ancho, alto)
    elif e_origen in VIDEO and e_destino in VIDEO:
        _audio_video(src, dst, e_destino, calidad, ancho, alto)
    elif e_destino == "zip":
        from services.tools.archivos_util import comprimir_zip
        comprimir_zip([str(src)], str(dst))
    elif accion_pdf and e_destino == "pdf" and e_origen == "pdf":
        resultado = _pdf_operar(src, dst, accion_pdf, paginas)
        salidas = resultado if isinstance(resultado, list) else [resultado]
    else:
        raise ValueError(f"Conversión no soportada: {detalle}")
    return {"ok": True, "detalle": detalle, "salidas": [str(s) for s in salidas]}


@registrar("Conversión por lote", lambda p: p["formato"].lower().lstrip(".") == "pdf"
           or (isinstance(p["origenes"], (list, tuple)) and any(_ext(x) == "pdf" for x in p["origenes"])))
def convertir_lote(origenes, carpeta_destino, formato, calidad=90, ancho=None):
    salida_dir = resolver_salida(carpeta_destino)
    salida_dir.mkdir(parents=True, exist_ok=True)
    resultados = []
    for origen in origenes:
        try:
            src = resolver_entrada(origen)
            destino = destino_unico(salida_dir / f"{src.stem}.{formato.lstrip('.')}")
            resultados.append(convertir_archivo(src, destino, formato, calidad, ancho))
        except Exception as exc:
            resultados.append({"ok": False, "origen": str(origen), "error": str(exc)})
    return resultados


def formatos():
    return {
        "imagenes": sorted(IMAGENES),
        "audio": sorted(AUDIO),
        "video": sorted(VIDEO),
        "office": sorted(OFFICE),
        "pdf": sorted(PDF),
        "datos": ["csv", "xlsx", "json", "txt", "md", "pdf"],
    }


def _h_convertir(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        r = convertir_archivo(
            p.get("origen") or p.get("archivo") or p.get("ruta"),
            p.get("destino") or p.get("salida"),
            p.get("formato"), int(p.get("calidad") or 90),
            p.get("ancho"), p.get("alto"), p.get("accion_pdf"), p.get("paginas"))
        return "OK conversión: " + ", ".join(r.get("salidas") or [])
    except Exception as exc:
        return f"ERROR al convertir: {exc}"


def _h_convertir_lote(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        origenes = p.get("origenes") or p.get("archivos") or []
        if isinstance(origenes, str):
            origenes = [x.strip() for x in origenes.split(";") if x.strip()]
        resultados = convertir_lote(origenes, p.get("carpeta") or p.get("destino") or ".",
                                    p.get("formato") or "pdf",
                                    int(p.get("calidad") or 90), p.get("ancho"))
        ok = sum(1 for r in resultados if r.get("ok"))
        errores = [r for r in resultados if not r.get("ok")]
        texto = f"OK lote: {ok}/{len(resultados)} conversiones."
        if errores:
            texto += "\nErrores: " + "; ".join(str(e.get("error")) for e in errores[:5])
        return texto
    except Exception as exc:
        return f"ERROR en lote: {exc}"


