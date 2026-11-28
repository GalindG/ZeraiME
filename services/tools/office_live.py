"""Control de Office en vivo por COM y exportación a PDF/PNG."""
import json
import os
import shutil
from pathlib import Path

from services.pdf_sesion import registrar
from services.tools.archivos_util import resolver_entrada, resolver_salida


def _com():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    return win32com.client


def _autorizar(archivo, acciones):
    from services.confirmaciones import autorizar
    if not autorizar("office_live", {"archivo": str(archivo), "acciones": acciones}, obligatoria=True):
        raise PermissionError("El usuario no autorizó modificar Office.")


def _backup(ruta):
    ruta = Path(ruta)
    if ruta.exists():
        copia = ruta.with_suffix(ruta.suffix + ".bak")
        shutil.copy2(ruta, copia)
        return copia
    return None


def _word_app(client, crear=True):
    try:
        return client.GetActiveObject("Word.Application")
    except Exception:
        if not crear:
            raise
        return client.DispatchEx("Word.Application")


def _excel_app(client, crear=True):
    try:
        return client.GetActiveObject("Excel.Application")
    except Exception:
        if not crear:
            raise
        return client.DispatchEx("Excel.Application")


def _ppt_app(client, crear=True):
    try:
        return client.GetActiveObject("PowerPoint.Application")
    except Exception:
        if not crear:
            raise
        return client.DispatchEx("PowerPoint.Application")


@registrar("Exportación")
def exportar_pdf(origen, destino):
    src = resolver_entrada(origen)
    dst = resolver_salida(destino)
    ext = src.suffix.lower()
    if ext not in (".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"):
        raise ValueError("Office→PDF solo acepta Word, Excel o PowerPoint.")
    if dst.suffix.lower() != ".pdf":
        dst = dst.with_suffix(".pdf")
    _autorizar(src, "exportar_pdf")
    client = _com()
    if ext in (".doc", ".docx"):
        app = _word_app(client)
        abierto = False
        try:
            doc = app.Documents(str(src))
        except Exception:
            doc = app.Documents.Open(str(src), ReadOnly=True, AddToRecentFiles=False)
            abierto = True
        try:
            doc.ExportAsFixedFormat(str(dst), 17)
        finally:
            if abierto:
                doc.Close(False)
    elif ext in (".xls", ".xlsx"):
        app = _excel_app(client)
        abierta = False
        try:
            wb = app.Workbooks(str(src))
        except Exception:
            wb = app.Workbooks.Open(str(src), ReadOnly=True)
            abierta = True
        try:
            wb.ExportAsFixedFormat(0, str(dst))
        finally:
            if abierta:
                wb.Close(False)
    else:
        app = _ppt_app(client)
        abierta = False
        try:
            prs = app.Presentations(str(src))
        except Exception:
            prs = app.Presentations.Open(str(src), ReadOnly=True, WithWindow=False)
            abierta = True
        try:
            prs.SaveAs(str(dst), 32)
        finally:
            if abierta:
                prs.Close()
    return dst


def slides_a_png(origen, destino):
    src = resolver_entrada(origen)
    dst = resolver_salida(destino)
    _autorizar(src, "slides_a_png")
    client = _com()
    app = _ppt_app(client)
    abierta = False
    try:
        prs = app.Presentations(str(src))
    except Exception:
        prs = app.Presentations.Open(str(src), ReadOnly=True, WithWindow=False)
        abierta = True
    salidas = []
    try:
        for i, slide in enumerate(prs.Slides, start=1):
            ruta = dst if len(prs.Slides) == 1 else dst.with_name(
                f"{dst.stem}_p{i:02d}.png")
            slide.Export(str(ruta), "PNG", 1600, 900)
            salidas.append(str(ruta))
    finally:
        if abierta:
            prs.Close()
    return salidas


def _ops(valor):
    if isinstance(valor, str):
        try:
            return json.loads(valor)
        except ValueError:
            return [{"accion": "texto", "texto": valor}]
    return valor or []


def editar_powerpoint(archivo, operaciones):
    src = resolver_entrada(archivo)
    _autorizar(src, operaciones)
    _backup(src)
    client = _com()
    app = _ppt_app(client)
    abierta = False
    try:
        prs = app.Presentations(str(src))
    except Exception:
        prs = app.Presentations.Open(str(src), WithWindow=True)
        abierta = True
    resultados = []
    try:
        for op in _ops(operaciones):
            accion = (op.get("accion") or "texto").lower()
            if accion in ("titulo", "title"):
                indice = max(1, int(op.get("slide") or 1))
                prs.Slides(indice).Shapes.Title.TextFrame.TextRange.Text = str(op.get("texto") or "")
                resultados.append(f"título slide {indice}")
            elif accion in ("reemplazar", "replace"):
                viejo, nuevo = str(op.get("buscar") or ""), str(op.get("nuevo") or "")
                tocados = 0
                for slide in prs.Slides:
                    for shape in slide.Shapes:
                        if shape.HasTextFrame and shape.TextFrame.HasText:
                            rango = shape.TextFrame.TextRange
                            if viejo and viejo in rango.Text:
                                rango.Text = rango.Text.replace(viejo, nuevo)
                                tocados += 1
                resultados.append(f"reemplazos: {tocados}")
            elif accion in ("agregar_diapositiva", "add_slide"):
                indice = int(op.get("posicion") or prs.Slides.Count + 1)
                slide = prs.Slides.Add(indice, 2)
                slide.Shapes.Title.TextFrame.TextRange.Text = str(op.get("titulo") or "Diapositiva")
                cuerpo = slide.Shapes.Placeholders(2).TextFrame.TextRange
                cuerpo.Text = "\r".join(str(b) for b in (op.get("bullets") or []))
                resultados.append(f"slide añadido en {indice}")
            elif accion in ("eliminar", "delete"):
                prs.Slides(int(op.get("slide") or 1)).Delete()
                resultados.append("slide eliminado")
            elif accion in ("mover", "move"):
                prs.Slides(int(op.get("slide") or 1)).MoveTo(int(op.get("posicion") or 1))
                resultados.append("slide movido")
            elif accion in ("imagen", "image"):
                slide = prs.Slides(int(op.get("slide") or 1))
                slide.Shapes.AddPicture(str(resolver_entrada(op.get("ruta"))),
                                        False, True, 40, 60, 700, 400)
                resultados.append("imagen añadida")
            elif accion in ("pdf", "exportar_pdf"):
                destino = resolver_salida(op.get("ruta") or src.with_suffix(".pdf"))
                prs.SaveAs(str(destino), 32)
                resultados.append(f"PDF: {destino}")
            elif accion in ("guardar", "save"):
                prs.Save()
                resultados.append("guardado")
            elif accion in ("cerrar", "close"):
                prs.Close()
                abierta = False
                resultados.append("cerrado")
            else:
                resultados.append(f"acción desconocida: {accion}")
        if abierta:
            prs.Save()
    finally:
        pass
    return resultados


def editar_word(archivo, operaciones):
    src = resolver_entrada(archivo)
    _autorizar(src, operaciones)
    _backup(src)
    client = _com()
    app = _word_app(client)
    abierto = False
    try:
        doc = app.Documents(str(src))
    except Exception:
        doc = app.Documents.Open(str(src))
        abierto = True
    resultados = []
    for op in _ops(operaciones):
        accion = (op.get("accion") or "reemplazar").lower()
        if accion in ("reemplazar", "replace"):
            viejo, nuevo = str(op.get("buscar") or ""), str(op.get("nuevo") or "")
            encontrado = doc.Content.Find
            encontrado.Text = viejo
            encontrado.Replacement.Text = nuevo
            encontrado.Execute(Replace=2)
            resultados.append("reemplazo")
        elif accion in ("agregar", "append"):
            doc.Content.InsertAfter("\r" + str(op.get("texto") or ""))
            resultados.append("texto añadido")
        elif accion in ("pdf", "exportar_pdf"):
            destino = resolver_salida(op.get("ruta") or src.with_suffix(".pdf"))
            doc.ExportAsFixedFormat(str(destino), 17)
            resultados.append(f"PDF: {destino}")
        elif accion in ("guardar", "save"):
            doc.Save()
            resultados.append("guardado")
    if abierto:
        doc.Save()
    return resultados


def editar_excel(archivo, operaciones):
    src = resolver_entrada(archivo)
    _autorizar(src, operaciones)
    _backup(src)
    client = _com()
    app = _excel_app(client)
    abierta = False
    try:
        wb = app.Workbooks(str(src))
    except Exception:
        wb = app.Workbooks.Open(str(src))
        abierta = True
    resultados = []
    for op in _ops(operaciones):
        accion = (op.get("accion") or "celda").lower()
        if accion in ("celda", "cell"):
            hoja = op.get("hoja") or wb.ActiveSheet.Name
            wb.Worksheets(hoja).Range(str(op.get("celda") or "A1")).Value = op.get("valor")
            resultados.append("celda")
        elif accion in ("hoja", "sheet"):
            wb.Worksheets.Add().Name = str(op.get("nombre") or "Hoja")
            resultados.append("hoja añadida")
        elif accion in ("pdf", "exportar_pdf"):
            destino = resolver_salida(op.get("ruta") or src.with_suffix(".pdf"))
            wb.ExportAsFixedFormat(0, str(destino))
            resultados.append(f"PDF: {destino}")
        elif accion in ("guardar", "save"):
            wb.Save()
            resultados.append("guardado")
    if abierta:
        wb.Save()
    return resultados


def estado_office():
    client = _com()
    estado = {}
    for nombre, progid, coleccion in (
            ("Word", "Word.Application", "Documents"),
            ("Excel", "Excel.Application", "Workbooks"),
            ("PowerPoint", "PowerPoint.Application", "Presentations")):
        try:
            app = client.GetActiveObject(progid)
            items = getattr(app, coleccion)
            estado[nombre] = [items(i + 1).Name for i in range(items.Count)]
        except Exception:
            estado[nombre] = []
    return estado


def _h_office_estado(p):
    estado = estado_office()
    return "\n".join(f"{k}: {', '.join(v) if v else 'sin documentos abiertos'}"
                     for k, v in estado.items())


def _h_office_editar(p):
    from services.tools.avanzado import exigir
    exigir()
    archivo = p.get("archivo") or p.get("ruta") or p.get("nombre")
    if not archivo:
        return "ERROR: falta 'archivo'."
    ext = Path(str(archivo)).suffix.lower()
    try:
        if ext == ".pptx":
            return "OK " + ", ".join(editar_powerpoint(archivo, p.get("operaciones") or p.get("acciones")))
        if ext == ".docx":
            return "OK " + ", ".join(editar_word(archivo, p.get("operaciones") or p.get("acciones")))
        if ext in (".xlsx", ".xlsm"):
            return "OK " + ", ".join(editar_excel(archivo, p.get("operaciones") or p.get("acciones")))
        return "ERROR: solo .pptx, .docx y .xlsx."
    except Exception as exc:
        return f"ERROR Office: {exc}"


def _h_office_pdf(p):
    from services.tools.avanzado import exigir
    exigir()
    try:
        ruta = exportar_pdf(p.get("archivo") or p.get("ruta"),
                            p.get("destino") or "documento.pdf")
        return f"OK PDF: {ruta}"
    except Exception as exc:
        return f"ERROR Office→PDF: {exc}"
