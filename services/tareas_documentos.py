"""Ejecuta tareas compuestas como investigar y crear un PDF en el escritorio."""

from __future__ import annotations

import os
import re
import threading
import time
import unicodedata
from pathlib import Path

from services.entidades import canonicalizar_tema
from services.tools.archivos_util import destino_unico


def _normalizar(texto):
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.casefold()).strip()


def carpeta_escritorio():
    try:
        import winreg
        clave = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        try:
            ruta = os.path.expandvars(str(winreg.QueryValueEx(clave, "Desktop")[0]))
        finally:
            clave.Close()
        if Path(ruta).is_dir():
            return Path(ruta)
    except Exception:
        pass
    for candidata in (
            Path.home() / "Desktop",
            Path.home() / "Escritorio",
            Path.home() / "OneDrive" / "Desktop",
            Path.home() / "OneDrive" / "Escritorio"):
        if candidata.is_dir():
            return candidata
    return Path.home() / "Desktop"


def _slug(texto):
    s = _normalizar(texto)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return (s[:70] or "investigacion")


def _cortar_acciones(texto):
    patron = (
        r"\s+(?:y|,|;|\bpara\b)\s*(?:que\s+)?(?:me\s+)?"
        r"(?:crea|crear|crees|cr[eé]ame|haz|hazme|haces|hagas|hacer|prepara|"
        r"preparame|prepares|genera|generame|generes|guarda|guardar|guardes|"
        r"exporta|exportar|exportes|pon|ponlo|ponla|manda|mandame|env[ií]a|"
        r"env[ií]ame|necesito|quiero|usa|utiliza|coloca|incluye|inserta|"
        r"un\s+pdf|el\s+pdf|archivo\s+pdf)\b"
    )
    return re.split(patron, texto, maxsplit=1, flags=re.IGNORECASE)[0]


def _limpiar_tema(texto):
    s = str(texto or "").strip(" \t\r\n.,;:¡!¿?\"'")
    s = re.sub(r"^(?:el|la|los|las)\s+(?:tema|obra|juego)\s+(?:de\s+)?",
               "", s, flags=re.IGNORECASE)
    s = _cortar_acciones(s)
    s = re.sub(r"\b[\w.-]+\.(?:png|jpe?g|gif|webp|bmp)\b", " ", s,
               flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:y\s+)?(?:usa|utiliza|coloca|incluye|inserta)\b.*$",
               "", s, flags=re.IGNORECASE)
    s = re.split(
        r"\s+(?:y\s+)?(?:como\s+fue|hazla|hazlo|con\s+fechas|ponle|"
        r"en\s+formato|todo\s+en|bibliograf[ií]a|porfa|debe\s+ser|"
        r"que\s+sea|incluye|incluir|agrega|añade|anade)\b.*$",
        s, maxsplit=1, flags=re.IGNORECASE)[0]
    s = re.split(
        r"\s+(?:y\s+)?(?:con\s+(?:portada|la\s+imagen|esta\s+imagen|"
        r"referencias|bibliograf[ií]a)|usa\s+la\s+imagen|"
        r"pon\s+la\s+imagen)\b.*$",
        s, maxsplit=1, flags=re.IGNORECASE)[0]
    s = re.sub(r"\s+(?:en|sobre)\s+(?:mi|el)\s+escritorio\b.*$", "",
               s, flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:en|al)\s+desktop\b.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:por\s+favor|porfa|porfavor)\b.*$", "",
               s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" \t\r\n.,;:¡!¿?\"'")
    if len(s) > 180:
        s = s[:180].rsplit(" ", 1)[0].strip()
    return s


def _extraer_tema(mensaje):
    texto = str(mensaje or "").strip()
    m = re.search(r"\b(?:sobre|acerca\s+de)\s+(.+)$", texto, re.IGNORECASE | re.DOTALL)
    if m:
        tema = _limpiar_tema(m.group(1))
        if tema:
            return tema
    m = re.search(
        r"\b(?:investiga(?:r|me|rme|s)?|investigues|investigue|"
        r"averigua(?:r|me)?|averig[uü]es|averig[uü]e)\s+"
        r"(?:(?:sobre|acerca\s+de)\s+)?(.+)$",
        texto, re.IGNORECASE | re.DOTALL)
    if m:
        tema = _limpiar_tema(m.group(1))
        if tema:
            return tema
    tema = _limpiar_tema(texto)
    tema = re.sub(
        r"^(?:hola\s+)?(?:zerai[,\s]+)?(?:necesito|quiero|puedes|podr[ií]as|"
        r"ay[uú]dame|hazme|hacer|haz|crea|crear|genera|prepara)\s+",
        "", tema, flags=re.IGNORECASE)
    tema = re.sub(
        r"^(?:una\s+)?investigaci[oó]n\s+(?:y\s+)?", "", tema, flags=re.IGNORECASE)
    tema = re.sub(r"^(?:de|del|sobre)\s+", "", tema, flags=re.IGNORECASE)
    return _limpiar_tema(tema)


def detectar_tarea_investigacion_pdf(mensaje, permitir_sin_investigacion=False):
    texto = str(mensaje or "").strip()
    if not texto:
        return None
    bajo = _normalizar(texto)
    if not any(p in bajo for p in ("pdf", "presentacion", "diapositiva")):
        return None
    tiene_investigacion = bool(re.search(
        r"\b(investiga|investigar|investigues|investigacion|averigua|averiguar|"
        r"averigues|informate|informarme|busca\s+informacion|buscar\s+informacion)\b",
        bajo))
    if not re.search(
            r"\b(crea|crear|crees|creame|haz|hazme|haces|hagas|hacer|prepara|elabora|elaborar|redacta|redactar|escribe|escribir|realiza|realizar|"
            r"preparame|prepares|genera|generame|generes|guarda|guardar|guardes|"
            r"exporta|exportar|exportes|pon|ponlo|ponla|manda|mandame|envia|"
            r"enviame|necesito|quiero)\b",
            bajo):
        return None
    tema = _extraer_tema(texto)
    tema_norm = _normalizar(tema)
    tiene_sobre = bool(re.search(r"\b(?:sobre|acerca\s+de)\b", texto,
                                 re.IGNORECASE))
    solo_pdf = "pdf" in bajo
    if (not tiene_investigacion and not permitir_sin_investigacion
            and not (tiene_sobre and solo_pdf)):
        return None
    if (not tiene_sobre and any(p in tema_norm.split() for p in (
            "pdf", "imagen", "imagenes", "foto", "fotos", "archivo",
            "presentacion", "diapositiva"))):
        return None
    if not tema or tema_norm in {
            "esta imagen", "estas imagenes", "la imagen", "las imagenes",
            "mis imagenes", "foto", "fotos", "esto", "esto de arriba",
            "el archivo", "este archivo", "pdf"}:
        return None
    autor = ""
    m = re.search(
        r"(?:mi\s+)?nombre(?:\s+en\s+la\s+portada)?\s*:\s*"
        r"(?P<autor>.+?)(?=\s+y\s+mi\s+(?:n[uú]mero|numero)|$)",
        texto, re.IGNORECASE)
    if m:
        autor = _limpiar_tema(m.group("autor"))
    control = ""
    m = re.search(
        r"(?:mi\s+)?(?:n[uú]mero|numero)\s+de\s+control\s*:\s*"
        r"(?P<control>[A-Za-z0-9-]+)", texto, re.IGNORECASE)
    if m:
        control = m.group("control")
    return {
        "tipo": "investigacion_pdf",
        "tema": tema,
        "titulo": tema[:1].upper() + tema[1:] if tema else "Investigación",
        "escritorio": (bool(re.search(r"\b(escritorio|desktop)\b", bajo))
                       or not re.search(
                           r"\b(proyecto|carpeta\s+de\s+trabajo|workspace)\b",
                           bajo)),
        "autor": autor,
        "numero_control": control,
        "formato_apa": bool(re.search(r"\bapa\s*7?\b", bajo)),
        "imagen_portada": bool(re.search(
            r"\bportada\b.*\bimagen\b|\bimagen\b.*\bportada\b", bajo)),
    }


def detectar_tarea_desde_plan(mensaje):
    bajo = _normalizar(mensaje)
    if not re.search(
            r"\b(reanud\w*|continu\w*|intenta\w*|complet\w*|sigue|otra\s+vez|"
            r"de\s+nuevo)\b", bajo):
        return None
    try:
        from services.tools import cache_proyecto
        plan = cache_proyecto.cargar_plan_dict() or {}
    except Exception:
        return None
    items = []
    for item in plan.get("items") or []:
        if isinstance(item, dict):
            items.append(str(item.get("texto") or item.get("titulo") or ""))
        else:
            items.append(str(item))
    plan_texto = _normalizar(" ".join(items))
    if "pdf" not in plan_texto or "investig" not in plan_texto:
        return None
    tema = ""
    for item in items:
        m = re.search(r"investigar\s+(?:sobre\s+)?(.+)$", item,
                      re.IGNORECASE)
        if m:
            tema = _limpiar_tema(m.group(1))
            if tema:
                break
    if not tema:
        return None
    return {
        "tipo": "investigacion_pdf",
        "tema": tema,
        "titulo": tema[:1].upper() + tema[1:],
        "escritorio": "escritorio" in plan_texto or "desktop" in plan_texto,
    }


_EXTENSIONES_IMAGEN = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def _clasificar_imagenes(imagenes):
    portada = None
    contenido = []
    for ruta in imagenes or []:
        p = Path(str(ruta))
        try:
            if not p.is_file() or p.suffix.lower() not in _EXTENSIONES_IMAGEN:
                continue
        except OSError:
            continue
        clave = _normalizar(p.stem)
        if portada is None and any(m in clave for m in (
                "logo", "marca", "brand", "portada", "cabecera")):
            portada = str(p)
        else:
            contenido.append(str(p))
    return portada, contenido


def _leyenda_imagen(ruta):
    nombre = re.sub(r"[_-]+", " ", Path(ruta).stem).strip()
    return nombre[:1].upper() + nombre[1:] if nombre else ""


def _insertar_imagenes(secciones, imagenes):
    destinos = [s for s in secciones
                if s.get("titulo") not in ("Introducción", "Bibliografía")]
    if not destinos:
        destino = {"titulo": "Imágenes", "texto": ""}
        secciones.append(destino)
        destinos.append(destino)
    for i, ruta in enumerate(imagenes):
        destino = destinos[i % len(destinos)]
        destino.setdefault("imagenes", []).append({
            "ruta": ruta,
            "leyenda": _leyenda_imagen(ruta),
        })


def detectar_tarea_documento_imagen(mensaje):
    texto = str(mensaje or "").strip()
    bajo = _normalizar(texto)
    if not bajo or not any(p in bajo for p in ("pdf", "documento")):
        return None
    if not re.search(
            r"\b(crea|crear|crees|creame|haz|hazme|haces|hagas|hacer|prepara|elabora|elaborar|redacta|redactar|escribe|escribir|realiza|realizar|"
            r"preparame|prepares|genera|generame|generes|guarda|guardar|guardes|"
            r"exporta|exportar|exportes|necesito|quiero)\b", bajo):
        return None
    if not any(p in bajo for p in ("imagen", "foto", "captura", "adjunt")):
        return None
    return {
        "tipo": "documento_imagen",
        "titulo": "Descripción de la imagen",
        "escritorio": "escritorio" in bajo or "desktop" in bajo,
    }


def _descripcion_adjuntos(texto, imagenes):
    texto = str(texto or "").strip()
    bloques = re.findall(
        r"===\s*.*?\s*===\s*(.*?)(?=\n===\s*|\Z)", texto, re.DOTALL)
    descripciones = [b.strip() for b in bloques if b.strip()]
    if descripciones:
        return "\n\n".join(descripciones)
    if texto:
        return texto
    return "Imagen adjunta: " + ", ".join(Path(r).name for r in imagenes)


def _limpiar_texto(texto):
    texto = str(texto or "")
    reemplazos = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "--", "\u2026": "...", "\u00a0": " ",
        "\u2022": "- ",
    }
    for viejo, nuevo in reemplazos.items():
        texto = texto.replace(viejo, nuevo)
    texto = "".join(c if (c in "\n\t" or 32 <= ord(c) <= 0x024F) else " "
                    for c in texto)
    texto = re.sub(r"\[\d{1,3}\]", "", texto)
    lineas = []
    for linea in texto.splitlines():
        limpia = linea.strip()
        if re.fullmatch(r"\|?[\s:|\-]+\|[\s:|\-]+", limpia):
            continue
        if limpia.count("|") >= 2:
            celdas = [c.strip() for c in limpia.strip("|").split("|") if c.strip()]
            if celdas:
                lineas.append(": ".join(celdas))
            continue
        lineas.append(linea)
    texto = "\n".join(lineas)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r" *\n *", "\n", texto)
    return texto.strip()


def _secciones_investigacion(investigacion, tema):
    texto_bruto = str(investigacion or "")
    patron = re.compile(
        r"\[(\d+)\]\s*(.*?)\nURL:\s*(\S+)\n"
        r"(?:CATEGORIA:\s*(\S+)\n)?(.*?)(?=\n\[\d+\]\s*|\nSintetiza|\Z)",
        re.DOTALL)
    secciones = [{
        "titulo": "Introducción",
        "texto": (f"Este documento reúne los resultados de una investigación sobre "
                  f"{tema}. La información procede de fuentes públicas consultadas "
                  f"durante la preparación del documento."),
    }]
    fuentes = []
    referencias = []
    encontrados = 0
    for m in patron.finditer(texto_bruto):
        numero, titulo, url, categoria, cuerpo = m.groups()
        cuerpo = _limpiar_texto(cuerpo)
        if not cuerpo:
            continue
        encontrados += 1
        fuentes.append(url)
        referencia = f"{titulo or url}. {url}"
        if referencia not in referencias:
            referencias.append(referencia)
        etiqueta = "Noticia" if str(categoria or "").startswith("noticia") \
            else "Fuente"
        secciones.append({
            "titulo": f"{etiqueta} {numero}: {titulo or url}",
            "texto": cuerpo,
        })
    if not encontrados:
        secciones.append({
            "titulo": "Investigación",
            "texto": _limpiar_texto(texto_bruto)
            or f"No se obtuvieron datos suficientes sobre {tema}.",
        })
    if not fuentes:
        fuentes = list(dict.fromkeys(
            re.findall(r"https?://[^\s\)\]\}]+", texto_bruto)))[:30]
        referencias = list(fuentes)
    if referencias:
        secciones.append({"titulo": "Bibliografía", "bullets": referencias})
    return secciones, fuentes


def _guardar_plan(pasos):
    try:
        from services.run_context import actual
        if actual() is None:
            return
        from services.tools import cache_proyecto
        cache_proyecto.guardar_plan({
            "items": [dict(paso) for paso in pasos],
            "actualizado": time.time(),
        })
    except Exception:
        pass


def _marcar(pasos, indice, traza):
    if 0 <= indice < len(pasos):
        pasos[indice]["hecho"] = True
    traza.plan(pasos)
    _guardar_plan(pasos)


def _latido(etiqueta, traza, intervalo=6.0):
    detener = threading.Event()
    inicio = time.monotonic()

    def emitir():
        while not detener.wait(intervalo):
            traza.aviso(f"{etiqueta} ({int(time.monotonic() - inicio)} s)…")

    hilo = threading.Thread(target=emitir, daemon=True)
    hilo.start()
    return detener, hilo


def _parar_latido(detener, hilo):
    detener.set()
    hilo.join(timeout=1.0)


def _limpiar_auxiliares(pdf):
    for sufijo in (".aux", ".log", ".out", ".toc", ".tex", ".fls",
                   ".fdb_latexmk", ".synctex.gz"):
        try:
            pdf.with_suffix(sufijo).unlink(missing_ok=True)
        except OSError:
            pass


def ejecutar_documento_imagenes(tarea, imagenes, descripcion="", traza_cb=None,
                                debe_detenerse=None):
    from services.tools.traza import Traza

    imagenes = [str(r) for r in (imagenes or [])
                if Path(str(r)).is_file()
                and Path(str(r)).suffix.lower() in _EXTENSIONES_IMAGEN]
    if not imagenes:
        return "No recibí ninguna imagen válida para crear el documento."
    traza = Traza(emitir=traza_cb)
    titulo = (tarea or {}).get("titulo") or "Descripción de la imagen"
    texto = _descripcion_adjuntos(descripcion, imagenes)
    pasos = [
        {"texto": "Preparar la descripción de la imagen", "hecho": False},
        {"texto": "Crear el PDF", "hecho": False},
        {"texto": "Colocar las imágenes en la última página", "hecho": False},
        {"texto": "Verificar el archivo final", "hecho": False},
    ]
    traza.pensamiento(
        "Recibí imágenes adjuntas. Voy a crear el documento directamente, "
        "sin pedirle al modelo que busque la ruta.")
    traza.plan(pasos)
    _guardar_plan(pasos)
    traza.tool_inicio("adjuntos", {"imagenes": [Path(r).name for r in imagenes]})
    traza.tool_fin("adjuntos", True,
                   f"{len(imagenes)} imagen(es) recibidas", 0.0)
    secciones = [{
        "titulo": "Descripción de la imagen",
        "texto": texto,
    }]
    secciones.append({
        "titulo": "Imagen",
        "texto": "",
        "nueva_pagina": True,
        "imagenes": [{"ruta": r, "leyenda": _leyenda_imagen(r)}
                     for r in imagenes],
    })
    _marcar(pasos, 0, traza)
    if debe_detenerse and debe_detenerse():
        return "Acción cancelada."
    if (tarea or {}).get("escritorio"):
        carpeta = carpeta_escritorio()
    else:
        from utils.workspace import ruta_base
        carpeta = Path(ruta_base())
        if not carpeta.is_dir():
            carpeta = Path.home() / "Downloads"
    destino = destino_unico(carpeta / f"{_slug(titulo)}.pdf")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return f"No pude preparar la carpeta de destino: {exc}"
    traza.aviso(f"Creando el PDF con {len(imagenes)} imagen(es)…")
    traza.tool_inicio("pdf_latex_crear", {
        "ruta": str(destino), "titulo": titulo, "imagenes": len(imagenes)})
    inicio = time.monotonic()
    latido, hilo_latido = _latido("Generando el PDF con LaTeX", traza)
    latex_ok = False
    latex_error = ""
    try:
        from services.tools.latex_pdf import crear_pdf_latex
        resultado = crear_pdf_latex(
            str(destino), titulo=titulo, autor="ZeraiME",
            secciones=secciones, portada=True)
        latex_ok = bool(resultado.get("ok"))
        latex_error = resultado.get("error") or ""
    except Exception as exc:
        latex_error = f"{type(exc).__name__}: {exc}"
    finally:
        _parar_latido(latido, hilo_latido)
    traza.tool_fin("pdf_latex_crear", latex_ok,
                   str(destino) if latex_ok else latex_error,
                   time.monotonic() - inicio)
    pdf = Path(destino)
    if not latex_ok:
        traza.aviso("LaTeX no pudo generar el PDF; usando PDF simple.")
        traza.tool_inicio("documento_crear", {"tipo": "PDF",
                                               "ruta": str(destino)})
        inicio = time.monotonic()
        try:
            from services.tools.documentos import crear_pdf
            pdf = Path(crear_pdf(str(destino), titulo, secciones,
                                 autor="ZeraiME", portada=True))
            simple_ok = pdf.is_file()
            simple_error = ""
        except Exception as exc:
            simple_ok = False
            simple_error = f"{type(exc).__name__}: {exc}"
        traza.tool_fin("documento_crear", simple_ok,
                       str(pdf) if simple_ok else simple_error,
                       time.monotonic() - inicio)
        if not simple_ok:
            return f"No pude crear el PDF: {simple_error}"
    _marcar(pasos, 1, traza)
    _marcar(pasos, 2, traza)
    try:
        tamano = pdf.stat().st_size
        verificado = pdf.is_file() and tamano > 0
    except OSError:
        tamano = 0
        verificado = False
    traza.verificacion(
        verificado, f"{pdf} ({tamano} bytes, {len(imagenes)} imágenes)"
        if verificado else f"No se encontró el PDF en {pdf}")
    if not verificado:
        return f"No pude verificar el PDF final en {pdf}."
    _limpiar_auxiliares(pdf)
    traza.archivo("crear", str(pdf))
    _marcar(pasos, 3, traza)
    traza.fin("PDF creado")
    return (f"Listo. Creé el PDF con la descripción y las imágenes en la "
            f"última página: {pdf}")


def ejecutar_investigacion_pdf(tarea, traza_cb=None, debe_detenerse=None,
                               imagenes=None):
    from services.tools.traza import Traza

    traza = Traza(emitir=traza_cb)
    tema_original = (tarea or {}).get("tema") or ""
    tema = canonicalizar_tema(tema_original)
    titulo = (tarea or {}).get("titulo") or tema or "Investigación"
    if tema and tema != tema_original:
        titulo = tema
        traza.aviso(f"Título normalizado: «{tema}».")
    en_escritorio = bool((tarea or {}).get("escritorio"))
    autor = (tarea or {}).get("autor") or "ZeraiME"
    control = (tarea or {}).get("numero_control") or ""
    if control:
        autor = f"{autor} · N.º control {control}"
    imagen_portada, imagenes_contenido = _clasificar_imagenes(imagenes)
    if (tarea or {}).get("imagen_portada") and imagenes:
        imagen_portada = imagen_portada or str(imagenes[0])
        imagenes_contenido = [r for r in imagenes_contenido
                              if str(r) != str(imagen_portada)]
        if not imagenes_contenido:
            imagenes_contenido = [str(r) for r in imagenes
                                  if str(r) != str(imagen_portada)]
    pasos = [
        {"texto": f"Investigar {tema} (tema y noticias recientes)", "hecho": False},
        {"texto": "Redactar el documento con las fuentes", "hecho": False},
    ]
    indice_imagenes = None
    if imagen_portada or imagenes_contenido:
        indice_imagenes = len(pasos)
        pasos.append({"texto": "Colocar imágenes en portada y contenido",
                      "hecho": False})
    indice_pdf = len(pasos)
    pasos.append({"texto": "Crear el PDF", "hecho": False})
    indice_verificacion = len(pasos)
    pasos.append({"texto": "Verificar el archivo final", "hecho": False})
    traza.pensamiento(
        "Detecté una tarea compuesta de investigación y PDF. La ejecuto con "
        "herramientas reales, sin limitarme a describir los pasos.")
    traza.plan(pasos)
    _guardar_plan(pasos)

    def cancelado():
        return bool(debe_detenerse and debe_detenerse())

    if cancelado():
        return "Acción cancelada."

    traza.aviso(f"Investigando «{tema}» en internet…")
    traza.tool_inicio("investigar", {"consulta": tema, "profundidad": "rapida"})
    inicio = time.monotonic()
    investigacion = ""
    latido, hilo_latido = _latido("Investigación en curso", traza)
    try:
        from services.investigacion import investigar
        investigacion = investigar(
            tema, profundidad="rapida",
            aviso_cb=lambda texto: traza.aviso(texto))
        inicio_texto = (investigacion or "").strip().lower()
        ok_investigacion = (bool(investigacion)
                            and not inicio_texto.startswith("error")
                            and not inicio_texto.startswith("no pude completar")
                            and not inicio_texto.startswith("no encontré fuentes"))
    except Exception as exc:
        ok_investigacion = False
        investigacion = f"ERROR al investigar: {type(exc).__name__}: {exc}"
    finally:
        _parar_latido(latido, hilo_latido)
    traza.tool_fin("investigar", ok_investigacion, investigacion,
                   time.monotonic() - inicio)
    _marcar(pasos, 0, traza)
    if cancelado():
        return "Acción cancelada."

    if not ok_investigacion:
        traza.aviso("La investigación no devolvió fuentes completas; "
                    "crearé el PDF con el material disponible.")
    secciones, fuentes = _secciones_investigacion(investigacion, tema)
    _marcar(pasos, 1, traza)
    total_imagenes = int(bool(imagen_portada)) + len(imagenes_contenido)
    if total_imagenes:
        traza.tool_inicio("imagenes", {
            "portada": Path(imagen_portada).name if imagen_portada else "",
            "contenido": [Path(r).name for r in imagenes_contenido],
        })
        if imagen_portada:
            traza.aviso(f"Logo para portada: {Path(imagen_portada).name}")
        if imagenes_contenido:
            _insertar_imagenes(secciones, imagenes_contenido)
            traza.aviso("Imágenes para el contenido: " + ", ".join(
                Path(r).name for r in imagenes_contenido))
        traza.tool_fin("imagenes", True,
                       f"{total_imagenes} imagen(es) preparadas", 0.0)
        _marcar(pasos, indice_imagenes, traza)

    if en_escritorio:
        carpeta = carpeta_escritorio()
    else:
        from utils.workspace import ruta_base
        carpeta = Path(ruta_base())
        if not carpeta.is_dir():
            carpeta = Path.home() / "Downloads"
    destino = destino_unico(carpeta / f"{_slug(titulo)}.pdf")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return f"No pude preparar la carpeta de destino: {exc}"

    traza.aviso(f"Generando el PDF en {destino}…")
    traza.tool_inicio("pdf_latex_crear", {
        "ruta": str(destino), "titulo": titulo,
        "secciones": len(secciones), "investigar": False})
    inicio = time.monotonic()
    latex_ok = False
    latex_error = ""
    latido, hilo_latido = _latido("Generando el PDF con LaTeX", traza)
    try:
        from services.tools.latex_pdf import crear_pdf_latex
        resultado = crear_pdf_latex(
            str(destino), titulo=titulo, autor=autor,
            secciones=secciones, portada=True,
            imagen_portada=imagen_portada)
        latex_ok = bool(resultado.get("ok"))
        latex_error = resultado.get("error") or ""
    except Exception as exc:
        latex_error = f"{type(exc).__name__}: {exc}"
    finally:
        _parar_latido(latido, hilo_latido)
    traza.tool_fin("pdf_latex_crear", latex_ok,
                   str(destino) if latex_ok else latex_error,
                   time.monotonic() - inicio)

    pdf = Path(destino)
    if not latex_ok:
        traza.aviso("LaTeX no pudo generar el PDF; usando el motor PDF simple.")
        traza.tool_inicio("documento_crear", {
            "tipo": "PDF", "ruta": str(destino)})
        inicio = time.monotonic()
        latido, hilo_latido = _latido("Generando el PDF simple", traza)
        try:
            from services.tools.documentos import crear_pdf
            pdf = Path(crear_pdf(
                str(destino), titulo, secciones, autor=autor, portada=True,
                imagen_portada=imagen_portada))
            simple_ok = pdf.is_file()
            simple_error = ""
        except Exception as exc:
            simple_ok = False
            simple_error = f"{type(exc).__name__}: {exc}"
        finally:
            _parar_latido(latido, hilo_latido)
        traza.tool_fin("documento_crear", simple_ok,
                       str(pdf) if simple_ok else simple_error,
                       time.monotonic() - inicio)
        if not simple_ok:
            traza.verificacion(False, f"No se pudo crear el PDF: {simple_error}")
            return f"No pude crear el PDF. Detalle: {simple_error}"
    _marcar(pasos, indice_pdf, traza)

    try:
        tamano = pdf.stat().st_size
        verificado = pdf.is_file() and tamano > 0
    except OSError:
        tamano = 0
        verificado = False
    traza.verificacion(
        verificado,
        f"{pdf} ({tamano} bytes, {len(fuentes)} fuentes)" if verificado
        else f"No se encontró el PDF final en {pdf}")
    if verificado:
        _limpiar_auxiliares(pdf)
        traza.archivo("crear", str(pdf))
        _marcar(pasos, indice_verificacion, traza)
        traza.fin("PDF creado")
        extra = f", {total_imagenes} imagen(es)" if total_imagenes else ""
        if ok_investigacion:
            return (f"Listo. Investigué «{tema}» y creé el PDF en {pdf} "
                    f"({len(fuentes)} fuentes{extra}).")
        return (f"Creé el PDF en {pdf} con el material disponible{extra}, pero la "
                f"investigación no devolvió todas las fuentes.")
    return f"No pude verificar el PDF final en {pdf}."
