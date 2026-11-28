"""Composición de una portada a partir de datos y rasgos gráficos medidos."""

from datetime import date
import html
from pathlib import Path
import re

_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
_EQUIPO = re.compile(r"^(?:(?:miembros|integrantes)(?:\s+del\s+equipo)?|equipo(?:\s+de\s+trabajo)?|"
                     r"alumnos?|estudiantes?|autores?)\s*[:.–-]?\s*$", re.I)
_OTRO_DATO = re.compile(r"^(?:materia|asignatura|grupo|semestre|docente|profesor[ae]?|"
                         r"fecha|instituci[oó]n|carrera|curso|facultad)\s*[:.–-]", re.I)
_FECHA = re.compile(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\Z")
_ID = re.compile(r"^(?:(?:matr[ií]cula|control|ID)\s*[:#-]?\s*)?[A-Z]{0,4}\d{4,}[\w-]*$", re.I)


def _lineas(pagina):
    for bloque in pagina.get_text("dict", flags=0)["blocks"]:
        for linea in bloque.get("lines", []):
            spans = [s for s in linea["spans"] if s["text"].strip()]
            if spans:
                estilo = max(spans, key=lambda s: s["size"])
                yield " ".join(s["text"].strip() for s in spans), linea["bbox"], estilo


def _fuente(nombre):
    nombre = nombre.lower()
    if "courier" in nombre or "mono" in nombre:
        return "Courier"
    if "times" in nombre or "serif" in nombre:
        return "Times"
    return "Helvetica"


def _segmentos(lineas, rect):
    candidatas = [l for l in lineas if len(l[0]) > 4 and
                  not re.fullmatch(r"(?:p[aá]gina\s+)?\d+", l[0], re.I)]
    if not candidatas:
        return []
    seleccion = max(candidatas, key=lambda l: l[2]["size"])
    r = seleccion[1]
    parecidas = sorted((l for l in candidatas if abs(l[2]["size"] - seleccion[2]["size"]) < 1
                        and abs(l[1][0] - r[0]) < rect.width * .20), key=lambda l: l[1][1])
    i = j = parecidas.index(seleccion)
    margen = seleccion[2]["size"] * 1.6
    while i and parecidas[i][1][1] - parecidas[i - 1][1][1] < margen:
        i -= 1
    while j + 1 < len(parecidas) and parecidas[j + 1][1][1] - parecidas[j][1][1] < margen:
        j += 1
    return parecidas[i:j+1]


def leer_portada(pagina, carpeta, *, titulo="", numero=""):
    """Lee datos locales, incluido un logo utilizable que ya esté incrustado."""
    lineas = list(_lineas(pagina))
    mayores = _segmentos(lineas, pagina.rect)
    textos_titulo = {l[0] for l in mayores}
    entradas = [l[0] for l in lineas if l[0] not in textos_titulo
                and not (titulo and len(l[0]) >= 15 and titulo.casefold().endswith(l[0].casefold()))]
    etiqueta = re.compile(r"^(?:pr[aá]ctica|informe|reporte|proyecto)\s+(?:n[.º°]\s*)?\d+\s*[:.]?$", re.I)
    numero = numero or next((l.rstrip(":") for l in entradas if etiqueta.fullmatch(l)), "")
    if numero:
        entradas = [l for l in entradas if l.rstrip(":") != numero.rstrip(":")]
    grupos = []
    for entrada in entradas:
        if not re.fullmatch(r"(?:p[aá]gina\s+)?\d+", entrada, re.I) or len(entrada) > 4:
            grupos.append(entrada)
    logo = extraer_logo(pagina, carpeta)
    return {
        "titulo": titulo or " ".join(l[0] for l in mayores) or "",
        "numero": numero,
        "campos": grupos,
        "logo": logo,
        "fecha": False,
    }


def pide_lista_integrantes(pedido):
    return bool(re.search(r"\b(?:nombres|integrantes|equipo|alumnos|autores)\b", pedido, re.I)
                and re.search(r"\b(?:lista|tarjet\w*|filas?|columnas?|vi[ñn]etas?|numerad\w*|"
                              r"separad\w*|format\w*|dise[ñn]o)\b", pedido, re.I))


def _equipo(campos):
    """Extrae las filas de la sección de equipo y mantiene cada matrícula con su nombre."""
    encabezado = next((n for n, campo in enumerate(campos) if _EQUIPO.fullmatch(campo)), None)
    if encabezado is None:
        return campos, [], []
    filas = []
    i = encabezado + 1
    while i < len(campos):
        dato = campos[i]
        if _OTRO_DATO.match(dato) or _FECHA.fullmatch(dato):
            break
        if _ID.fullmatch(dato) and filas and not filas[-1][1]:
            filas[-1] = filas[-1][0], dato
        else:
            juntos = re.fullmatch(r"(.+?)\s+((?:[A-Z]{0,4})\d{4,}[\w-]*)", dato)
            filas.append(juntos.groups() if juntos else (dato, ""))
        i += 1
    return (campos[:encabezado], filas, campos[i:]) if filas else (campos, [], [])


def extraer_logo(pagina, carpeta):
    import pymupdf

    total = pagina.rect.get_area()
    candidatas = []
    for imagen in pagina.get_image_info(xrefs=True):
        rect = pymupdf.Rect(imagen["bbox"]) & pagina.rect
        proporcion = rect.get_area() / total
        if not .0015 <= proporcion <= .15 or rect.y1 > pagina.rect.height * .55:
            continue
        candidatas.append((proporcion, rect, imagen["xref"]))
    if not candidatas:
        return None
    _, rect, xref = max(candidatas, key=lambda x: x[0])
    ruta = carpeta / "logo-portada.png"
    imagen = pagina.parent.extract_image(xref) if xref else None
    if imagen and not imagen["smask"]:
        ruta = ruta.with_suffix("." + imagen["ext"])
        ruta.write_bytes(imagen["image"])
    elif imagen:
        pix = pymupdf.Pixmap(pagina.parent, xref)
        mascara = pymupdf.Pixmap(pagina.parent, imagen["smask"])
        pymupdf.Pixmap(pix, mascara).save(ruta)
    else:
        pagina.get_pixmap(clip=rect, dpi=180, alpha=False).save(ruta)
    return str(ruta)


def estilo_de_pdf(ruta):
    """Describe la geometría y la tipografía de referencia sin copiar su texto."""
    import pymupdf

    with pymupdf.open(ruta) as pdf:
        pagina = pdf[0]
        ancho, alto = pagina.rect.width, pagina.rect.height
        lineas = list(_lineas(pagina))
        destacadas = _segmentos(lineas, pagina.rect)
        textos = {l[0] for l in destacadas}
        titulo = destacadas[0] if destacadas else None
        otras = [l for l in lineas if l[0] not in textos]
        fondo, formas = "#ffffff", []
        for dibujo in pagina.get_drawings():
            rect = dibujo["rect"]
            color = dibujo.get("fill")
            if color and rect.width * rect.height >= ancho * alto * .85:
                fondo = _hex_rgb(color)
                formas.clear()
            elif (color and dibujo.get("items") and len(dibujo["items"]) == 1
                  and dibujo["items"][0][0] == "re" and rect.width > ancho * .04
                  and 1 < rect.height < alto * .8):
                formas.append({"x": rect.x0 / ancho, "y": rect.y0 / alto,
                               "w": rect.width / ancho, "h": rect.height / alto,
                               "color": _hex_rgb(color)})
        estilo = {"fondo": fondo, "formas": formas[:8]}
        if titulo:
            _, caja, span = titulo
            centrado = abs((caja[0] + caja[2]) / 2 - ancho / 2) < ancho * .08
            estilo.update(alinear="centro" if centrado else "izquierda",
                          familia=_fuente(span["font"]), titulo_y=caja[1] / alto,
                          titulo_tamano=span["size"], texto=f"#{span['color']:06x}",
                          margen=(.12 if centrado else caja[0] / ancho))
            if otras:
                arriba = [l for l in otras if l[1][3] < caja[1]]
                abajo = [l for l in otras if l[1][1] >= destacadas[-1][1][3]]
                if arriba:
                    estilo.update(cabecera_y=arriba[0][1][1] / alto,
                                  campos_arriba=min(len(arriba), 3))
                if abajo:
                    estilo["datos_y"] = abajo[0][1][1] / alto
                    estilo["detalle_tamano"] = max(9, min(18, abajo[0][2]["size"]))
        imagenes = [i["bbox"] for i in pagina.get_image_info()
                    if 0 < (i["bbox"][2] - i["bbox"][0]) < ancho * .5]
        if imagenes:
            x0, y0, x1, _ = imagenes[0]
            estilo.update(logo_y=y0 / alto, logo_ancho=(x1 - x0) / ancho,
                          logo_x=x0 / ancho)
        return estilo


def _hex_rgb(color):
    return "#" + "".join(f"{round(255 * n):02x}" for n in color[:3])


def disenio(redactor, pedido, datos, referencia=None, *, anterior=None):
    if referencia:
        return estilo_de_pdf(referencia)
    _, personas, _ = _equipo(datos.get("campos") or [])
    evidencia = {"tiene_logo": bool(datos.get("logo")),
                 "lineas": len(datos.get("campos", [])),
                 "integrantes": len(personas),
                 "tiene_matriculas": any(identificador for _, identificador in personas),
                 "tiene_etiqueta": bool(datos.get("numero")),
                 "longitud_del_titulo": len(datos.get("titulo", ""))}
    if anterior:
        evidencia["diseno_anterior"] = anterior
    formato = ('{"fondo":"#RRGGBB","texto":"#RRGGBB","acento":"#RRGGBB",'
               '"familia":"Helvetica|Times|Courier","alinear":"izquierda|centro",'
               '"margen":0.10,"titulo_y":0.28,"titulo_tamano":40,"datos_y":0.56,'
               '"detalle_tamano":11,"logo_y":0.08,"logo_ancho":0.13,'
               '"integrantes":{"estilo":"tarjeta|lista|simple","columnas":1,"numerar":true,'
               '"fondo":"#RRGGBB","texto":"#RRGGBB","separador":"#RRGGBB","tinta_indice":"#RRGGBB"},'
               '"formas":[{"x":0.1,"y":0.2,"w":0.8,"h":0.005,"color":"#RRGGBB"}]}')
    propuesta = redactor.pedir(
        pedido + "\nCompón una sola portada editorial atractiva y legible, con título dominante, "
        "espacio en blanco y jerarquía clara. Elige paleta, composición, tipografía y motivos "
        "geométricos según el pedido. Las coordenadas son proporciones de página desde arriba "
        "y desde la izquierda. Reserva altura para los datos; deben caber completos. "
        "Evita un bloque plano para el equipo: organiza a los integrantes en filas y conserva cada "
        "matrícula junto a su nombre. Decide si sirven separadores, numeración y una o dos columnas. "
        "Cuando sea un rediseño, cambia visiblemente lo solicitado respecto de la portada anterior. "
        "Usa texto de alto contraste con el fondo. Coloca los motivos pequeños fuera de las zonas "
        "de título, datos y logo. Devuelve solo el diseño; el software colocará los datos locales.",
        formato, [str(evidencia)], disenando=True)
    grupo = propuesta.get("integrantes")
    if personas and pide_lista_integrantes(pedido):
        grupo = grupo if isinstance(grupo, dict) else {}
        if grupo.get("estilo") not in {"tarjeta", "lista"}:
            grupo["estilo"] = "tarjeta"
        grupo.setdefault("numerar", True)
        propuesta["integrantes"] = grupo
    return propuesta


def pintar(ruta, tamano, datos, estilo):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Paragraph

    def numero(clave, por_defecto, bajo, alto, entrada=estilo):
        try:
            return min(alto, max(bajo, float(entrada.get(clave, por_defecto))))
        except (TypeError, ValueError):
            return por_defecto

    def color(clave, por_defecto, entrada=estilo):
        valor = str(entrada.get(clave, ""))
        return HexColor(valor if _HEX.fullmatch(valor) else por_defecto)

    w, h = tamano
    c = Canvas(str(ruta), pagesize=(w, h))
    fondo = color("fondo", "#ffffff")
    texto = color("texto", "#172331")
    acento = color("acento", "#23618a")

    def luz(c):
        return sum(k * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
                   for k, v in zip((.2126, .7152, .0722), c.rgb()))

    claro = luz(fondo)
    def contraste(tinta):
        osc = luz(tinta)
        return (max(claro, osc) + .05) / (min(claro, osc) + .05)

    if contraste(texto) < 4.5:
        texto = max((HexColor("#121212"), HexColor("#ffffff")), key=contraste)
    if contraste(acento) < 4.5:
        acento = texto
    c.setFillColor(fondo)
    c.rect(0, 0, w, h, stroke=0, fill=1)
    for forma in (estilo.get("formas") or [])[:8]:
        if not isinstance(forma, dict):
            continue
        x = numero("x", .1, 0, 1, forma)
        y = numero("y", .1, 0, 1, forma)
        a = numero("w", .5, 0, 1 - x, forma)
        b = numero("h", .01, 0, 1 - y, forma)
        c.setFillColor(color("color", "#e8f1f6", forma))
        c.rect(x*w, (1-y-b)*h, a*w, b*h, fill=1, stroke=0)

    centro = estilo.get("alinear", "centro") == "centro"
    margen = numero("margen", .12, .05, .24) * w
    ancho = w - margen - w * .07 if not centro else w - 2 * margen
    familia = estilo.get("familia")
    normal, negrita = {"Times": ("Times-Roman", "Times-Bold"), "Courier": ("Courier", "Courier-Bold")
                       }.get(familia, ("Helvetica", "Helvetica-Bold"))

    def parrafo(valor, size, tint, bold=False):
        return Paragraph(html.escape(str(valor)), ParagraphStyle(
            "portada", fontName=negrita if bold else normal, fontSize=size, leading=size*1.17,
            textColor=tint, alignment=TA_CENTER if centro else TA_LEFT,
        ))

    def escribir(p, y, x=margen, ancho_elemento=ancho):
        _, alto = p.wrap(ancho_elemento, h)
        p.drawOn(c, x, h-y-alto)
        return y + alto

    fin_logo = 0
    if datos.get("logo") and Path(datos["logo"]).is_file():
        imagen = ImageReader(datos["logo"])
        iw, ih = imagen.getSize()
        escala = min(w*numero("logo_ancho", .14, .05, .25)/iw, h*.15/ih)
        iw, ih = iw*escala, ih*escala
        x = numero("logo_x", .0, 0, 1-iw/w)*w if "logo_x" in estilo else (w-iw)/2 if centro else margen
        y = numero("logo_y", .08, .035, .42)*h
        c.drawImage(imagen, x, h-y-ih, iw, ih, mask="auto")
        fin_logo = y+ih

    campos = list(datos.get("campos") or [])
    estilo_equipo = estilo.get("integrantes")
    estilo_equipo = estilo_equipo if isinstance(estilo_equipo, dict) else {}
    previos, personas, siguientes = _equipo(campos)
    mostrar_equipo = bool(personas and estilo_equipo.get("estilo") in {"tarjeta", "lista"})
    if mostrar_equipo:
        campos = previos
    cuantos = int(numero("campos_arriba", 0, 0, min(3, len(campos))))
    arriba, campos = campos[:cuantos], campos[cuantos:]
    detalle = numero("detalle_tamano", 11, 8, 18)
    y = numero("cabecera_y", .20, .07, .44)*h
    for linea in arriba:
        y = escribir(parrafo(linea, detalle, texto), y) + 3
    inicio = max(fin_logo+16, y+10 if arriba else 0, numero("titulo_y", .29, .13, .57)*h)
    if datos.get("numero"):
        inicio = escribir(parrafo(datos["numero"], detalle, acento, True), inicio) + 9
    tit = numero("titulo_tamano", 34, 15, 52)
    p = parrafo(datos["titulo"], tit, texto, True)
    while p.wrap(ancho, h)[1] > h*.2 and tit > 15:
        tit -= 1
        p = parrafo(datos["titulo"], tit, texto, True)
    fin = escribir(p, inicio)
    y = max(fin + 18, numero("datos_y", .52, .28, .76)*h)
    if datos.get("fecha"):
        (siguientes if mostrar_equipo else campos).append(date.today().strftime("%d/%m/%Y"))

    def bloque_equipo(size):
        separacion = 14
        cols = int(numero("columnas", 2 if len(personas) >= 4 else 1, 1, 2, estilo_equipo))
        ancho_columna = (ancho - 26 - (cols - 1) * separacion) / cols
        numerar = bool(estilo_equipo.get("numerar", True))
        ancho_indice = 25 if numerar else 0
        ancho_texto = ancho_columna - ancho_indice
        fondo_tarjeta = color("fondo", "#eaf1f6" if claro > .2 else "#243747", estilo_equipo)
        fondo_grupo = fondo_tarjeta if estilo_equipo["estilo"] == "tarjeta" else fondo
        tinte = color("texto", "#172331", estilo_equipo)
        if (max(luz(tinte), luz(fondo_grupo)) + .05) / (min(luz(tinte), luz(fondo_grupo)) + .05) < 4.5:
            tinte = HexColor("#131b23" if luz(fondo_grupo) > .18 else "#ffffff")
        linea = color("separador", "#758798", estilo_equipo)
        indice = color("tinta_indice", "#1b4568", estilo_equipo)
        if (max(luz(indice), luz(fondo_grupo)) + .05) / (min(luz(indice), luz(fondo_grupo)) + .05) < 4.5:
            indice = tinte
        filas = []
        for n in range(0, len(personas), cols):
            parrafos = [(parrafo(nombre, size + .7, tinte, True),
                         parrafo(codigo, max(7, size - 1.2), tinte) if codigo else None)
                        for nombre, codigo in personas[n:n+cols]]
            alto = max(a.wrap(ancho_texto, h)[1] + (b.wrap(ancho_texto, h)[1] + 1 if b else 0)
                       for a, b in parrafos) + 8
            filas.append((parrafos, alto))
        alto_total = 33 + sum(alto for _, alto in filas)

        def dibujar(top):
            if estilo_equipo["estilo"] == "tarjeta":
                c.setFillColor(fondo_tarjeta)
                c.roundRect(margen, h-top-alto_total, ancho, alto_total, 9, fill=1, stroke=0)
            c.setFillColor(tinte)
            c.setFont(negrita, max(10, size))
            c.drawString(margen+13, h-top-19, "Integrantes")
            top += 27
            posicion = 0
            for row, alto in filas:
                c.setStrokeColor(linea)
                c.setLineWidth(.4)
                c.line(margen+13, h-top, margen+ancho-13, h-top)
                for col, (nombre, codigo) in enumerate(row):
                    posicion += 1
                    x = margen + 13 + col * (ancho_columna + separacion)
                    if numerar:
                        c.setFillColor(indice)
                        c.setFont(negrita, max(8, size-1))
                        c.drawString(x, h-top-5-size, f"{posicion:02d}")
                    fin_nombre = escribir(nombre, top+4, x+ancho_indice, ancho_texto)
                    if codigo:
                        escribir(codigo, fin_nombre+1, x+ancho_indice, ancho_texto)
                top += alto

        return alto_total, dibujar

    def cuerpo_con_altura(size):
        cuerpo = [parrafo(l, size, texto) for l in campos]
        pie = [parrafo(l, max(8, size-.5), texto) for l in siguientes]
        alto = sum(elemento.wrap(ancho, h)[1]+3 for elemento in cuerpo + pie)
        equipo = bloque_equipo(size) if mostrar_equipo else None
        return cuerpo, pie, equipo, alto + (equipo[0]+18 if equipo else 0)

    cuerpo, pie, equipo, alto = cuerpo_con_altura(detalle)
    y = max(fin+10, min(y, h*.95-alto))
    while y+alto > h*.96 and detalle > 7:
        detalle -= .5
        cuerpo, pie, equipo, alto = cuerpo_con_altura(detalle)
    if y + alto > h*.96:
        raise ValueError("Los datos de portada requieren más espacio. Reduce su longitud o el tamaño del texto.")
    for bloque in cuerpo:
        y = escribir(bloque, y) + 3
    if equipo:
        equipo[1](y + 6)
        y += equipo[0] + 13
    for bloque in pie:
        y = escribir(bloque, y) + 3
    c.showPage()
    c.save()
