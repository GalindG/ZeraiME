"""Ejecuta tareas compuestas como investigar y crear un PDF en el escritorio."""

from __future__ import annotations

import json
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
    s = re.sub(r"\s+(?:por\s+favor|porfa|porfavor)\b.*$", "", s,
               flags=re.IGNORECASE)
    s = re.split(
        r"(?i)\b(?:pon|ponlo|ponla|poner|guardar|guarda|crear|crea|"
        r"hacer|hazme|pdf|portada|escritorio|porfa|por\s+favor)\b",
        s, maxsplit=1)[0]
    s = re.sub(r"\s+", " ", s).strip(" \t\r\n.,;:¡!¿?\"'")
    if len(s) > 180:
        s = s[:180].rsplit(" ", 1)[0].strip()
    return s


def _extraer_tema(mensaje):
    texto = str(mensaje or "").strip()
    m = re.search(
        r"\binvestigaci[oó]n\s+(?:de|del|sobre)\s+(.+?)"
        r"(?=\s+(?:en\s+(?:un\s+|una\s+|el\s+|la\s+)?pdf\b|"
        r"y\s+(?:pon|ponlo|ponla|guarda|guardar|crea|crear|haz|hacer|"
        r"manda|enviar|env[ií]a|necesito|quiero)\b)|"
        r"\s+(?:porfa|por\s+favor)\b|[.,;!?]|$)",
        texto, re.IGNORECASE | re.DOTALL)
    if m:
        tema = _limpiar_tema(m.group(1))
        if tema:
            return tema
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


def _detectar_estructura(texto):
    bajo = _normalizar(texto)
    secciones = [
        ("Portada", r"\bportada\b"),
        ("Introducción", r"\bintroduccion\b"),
        ("Objetivos", r"\bobjetivos?\b"),
        ("Marco teórico", r"\bmarco\s+teorico\b"),
        ("Metodología", r"\bmetodologia\b"),
        ("Desarrollo", r"\bdesarrollo\b"),
        ("Resultados", r"\bresultados?\b"),
        ("Discusión", r"\bdiscusion\b"),
        ("Conclusión", r"\bconclusion(?:es)?\b"),
        ("Bibliografía", r"\bbibliografia\b|\breferencias\b"),
        ("Anexos", r"\banexos?\b"),
    ]
    encontradas = []
    vistos = set()
    for titulo, patron in secciones:
        m = re.search(patron, bajo)
        if m and titulo not in vistos:
            encontradas.append((m.start(), titulo))
            vistos.add(titulo)
    encontradas.sort(key=lambda item: item[0])
    titulos = [titulo for _, titulo in encontradas]
    destinos = []
    for m in re.finditer(
            r"\bimagen(?:es)?\s+(?:en|dentro\s+de|despues\s+de|antes\s+de|"
            r"al\s+final\s+de)\s+(?:el|la|los|las)?\s*"
            r"(marco\s+teorico|introduccion|desarrollo|resultados|"
            r"discusion|conclusion|metodologia|objetivos)\b", bajo):
        destino = m.group(1).replace("teorico", "teórico")
        destino = destino[:1].upper() + destino[1:]
        if destino not in destinos:
            destinos.append(destino)
    temas = []
    for tema, patron in (
            ("carreras", r"\bcarreras?\b|\boferta\s+educativa\b"),
            ("historia", r"\bhistoria\b"),
            ("misión y visión", r"\bmision\b|\bvision\b"),
            ("instalaciones", r"\binstalaciones\b"),
            ("contacto", r"\bcontacto\b|\bubicacion\b"),
            ("servicios", r"\bservicios\b")):
        if re.search(patron, bajo) and tema not in temas:
            temas.append(tema)
    redactar = bool(re.search(
        r"\b(?:bastante|mucha|completa|detallada|amplia)\s+informacion\b|"
        r"\b(?:busca|incluye|incluir|agrega|anade|habla\s+de|escribe\s+sobre|"
        r"que\s+carreras|oferta\s+educativa|carreras|historia|mision|vision|"
        r"instalaciones|contacto|servicios)\b", bajo))
    return {
        "pedida": bool(titulos),
        "redactar": redactar,
        "portada": "Portada" in titulos,
        "secciones": [t for t in titulos if t != "Portada"],
        "temas": temas,
        "tablas": bool(re.search(r"\btablas?\b", bajo)),
        "imagenes": bool(re.search(r"\bimagen(?:es)?\b", bajo)),
        "explicar_imagenes": bool(re.search(
            r"\bimagen(?:es)?\b.*\b(?:explica|explicar|descripcion|describir)\b|"
            r"\b(?:explica|explicar|descripcion|describir)\b.*\bimagen(?:es)?\b",
            bajo)),
        "imagenes_en": destinos,
    }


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
        r"(?:mi\s+)?nombre(?:\s+(?:en\s+la\s+portada|al\s+documento|"
        r"en\s+el\s+documento))?\s*:?\s*"
        r"(?P<autor>.+?)"
        r"(?=\s*,?\s*(?:y\s+)?(?:mi\s+)?(?:n[uú]mero|numero)\s+de\s+control|"
        r"\s*,?\s*porfa\b|\s*$)",
        texto, re.IGNORECASE)
    if m:
        autor = _limpiar_tema(m.group("autor"))
        autor = re.sub(r"\s*[,;]\s*$", "", autor).strip()
        autor = re.sub(r"^(?:,?\s*(?:que\s+es|es|soy)\s+)", "", autor,
                       flags=re.IGNORECASE).strip()
    control = ""
    m = re.search(
        r"(?:mi\s+)?(?:n[uú]mero|numero)\s+de\s+control\s*:?\s*"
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
        "instruccion": texto,
        "estructura": _detectar_estructura(texto),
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


def _explicar_imagen(ruta):
    try:
        from model.config_manager import cargar_configuracion
        from services import image_vision as iv
        config = cargar_configuracion()
        perfil = iv.preparar_vision("chat", bool(config.get("modo_api_chat")))
        return iv.analizar_imagen_elegida(
            str(ruta),
            "Describe brevemente qué muestra la imagen y qué aporta al tema del documento.",
            perfil)
    except Exception:
        return ""


def _insertar_imagenes(secciones, imagenes, estructura=None):
    estructura = estructura or {}
    destinos = [s for s in secciones
                if _normalizar(s.get("titulo") or "") not in (
                    "bibliografia", "referencias")]
    pedidos = [p for p in estructura.get("imagenes_en") or [] if p]
    if not destinos:
        destino = {"titulo": "Imágenes", "texto": ""}
        secciones.append(destino)
        destinos.append(destino)
    for i, ruta in enumerate(imagenes):
        destino = None
        if pedidos:
            pedido = _normalizar(pedidos[i % len(pedidos)])
            destino = next(
                (s for s in destinos
                 if pedido and pedido in _normalizar(s.get("titulo") or "")),
                None)
        if destino is None:
            candidatos = [s for s in destinos
                          if _normalizar(s.get("titulo") or "") != "introduccion"] \
                or destinos
            destino = candidatos[i % len(candidatos)]
        entrada = {
            "ruta": ruta,
            "leyenda": _leyenda_imagen(ruta),
        }
        if estructura.get("explicar_imagenes"):
            explicacion = _explicar_imagen(ruta)
            if explicacion:
                entrada["explicacion"] = explicacion
        destino.setdefault("imagenes", []).append(entrada)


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


def _referencias_investigacion(investigacion):
    refs = []
    patron = re.compile(
        r"\[(\d+)\]\s*(.*?)\nURL:\s*(\S+)", re.DOTALL)
    for m in patron.finditer(str(investigacion or "")):
        titulo = (m.group(2) or "").strip().splitlines()[0]
        url = (m.group(3) or "").strip()
        ref = f"{titulo or url}. {url}"
        if ref not in refs:
            refs.append(ref)
    return refs


def _perfil_redaccion():
    try:
        from model.provider_config import api_disponible, obtener_config_api
        for rol in ("chat", "codigo"):
            perfil = obtener_config_api(rol)
            if api_disponible(perfil):
                return perfil
    except Exception:
        pass
    return None


def _parsear_json_documento(texto):
    texto = str(texto or "").strip()
    texto = re.sub(r"^```(?:json)?\s*", "", texto, flags=re.I)
    texto = re.sub(r"\s*```$", "", texto)
    inicio = texto.find("{")
    fin = texto.rfind("}")
    if inicio < 0 or fin <= inicio:
        return None
    try:
        datos = json.loads(texto[inicio:fin + 1])
    except (TypeError, ValueError):
        return None
    return datos if isinstance(datos, dict) else None


def _titulo_es_fuente(titulo):
    normalizado = _normalizar(titulo)
    return bool(re.match(
        r"^(?:fuente|noticia|source|article)\s*(?:\d+\b|:)", normalizado))


def _normalizar_tabla(tabla):
    if not isinstance(tabla, list) or len(tabla) < 2:
        return None
    filas = []
    ancho = 0
    for fila in tabla:
        if not isinstance(fila, list):
            return None
        celdas = [str(celda).strip() for celda in fila]
        if len(celdas) < 2 or not any(celdas):
            return None
        if not ancho:
            ancho = len(celdas)
        if len(celdas) != ancho:
            return None
        filas.append(celdas)
    return filas if len(filas) >= 2 else None


def _normalizar_grafica(grafica):
    if not isinstance(grafica, dict):
        return None
    etiquetas = grafica.get("etiquetas") or grafica.get("labels")
    valores = grafica.get("valores") or grafica.get("values")
    if not isinstance(etiquetas, list) or not isinstance(valores, list):
        return None
    if not (2 <= len(etiquetas) <= 12) or len(etiquetas) != len(valores):
        return None
    etiquetas_limpias = [str(e).strip() for e in etiquetas]
    if not all(etiquetas_limpias):
        return None
    numeros = []
    for valor in valores:
        try:
            numero = float(str(valor).replace(",", "."))
        except (TypeError, ValueError):
            return None
        if numero != numero or numero in (float("inf"), float("-inf")):
            return None
        numeros.append(numero)
    return {
        "titulo": str(grafica.get("titulo") or grafica.get("title") or "").strip(),
        "etiquetas": etiquetas_limpias,
        "valores": numeros,
        "unidad": str(grafica.get("unidad") or "").strip(),
        "fuente": str(grafica.get("fuente") or "").strip(),
    }


def _normalizar_subseccion(item):
    if not isinstance(item, dict):
        return None
    titulo = str(item.get("titulo") or item.get("title") or "").strip()
    if not titulo or _normalizar(titulo) == "portada" or _titulo_es_fuente(titulo):
        return None
    texto = _limpiar_texto(item.get("texto") or item.get("text") or "")
    bullets = item.get("bullets")
    bullets = [str(b).strip() for b in bullets if str(b).strip()] \
        if isinstance(bullets, list) else []
    tabla = _normalizar_tabla(item.get("tabla") or item.get("table"))
    grafica = _normalizar_grafica(item.get("grafica") or item.get("chart"))
    if not texto and not bullets and not tabla and not grafica:
        return None
    subseccion = {"titulo": titulo[:160]}
    if texto:
        subseccion["texto"] = texto
    if bullets:
        subseccion["bullets"] = bullets
    if tabla:
        subseccion["tabla"] = tabla
    if grafica:
        subseccion["grafica"] = grafica
    return subseccion


def _normalizar_seccion(item):
    if not isinstance(item, dict):
        return None
    titulo = str(item.get("titulo") or item.get("title") or "").strip()
    if not titulo or _normalizar(titulo) == "portada" or _titulo_es_fuente(titulo):
        return None
    texto = _limpiar_texto(item.get("texto") or item.get("text") or "")
    subsecciones = []
    for sub in item.get("subsecciones") or item.get("subsections") or []:
        normalizada = _normalizar_subseccion(sub)
        if normalizada:
            subsecciones.append(normalizada)
    bullets = item.get("bullets")
    bullets = [str(b).strip() for b in bullets if str(b).strip()] \
        if isinstance(bullets, list) else []
    tabla = _normalizar_tabla(item.get("tabla") or item.get("table"))
    grafica = _normalizar_grafica(item.get("grafica") or item.get("chart"))
    if not texto and not bullets and not tabla and not grafica and not subsecciones:
        return None
    seccion = {"titulo": titulo[:160]}
    if texto:
        seccion["texto"] = texto
    if bullets:
        seccion["bullets"] = bullets
    if tabla:
        seccion["tabla"] = tabla
    if grafica:
        seccion["grafica"] = grafica
    if subsecciones:
        seccion["subsecciones"] = subsecciones
    return seccion


def _titulo_limpio(tema, instruccion=""):
    texto = _limpiar_tema(tema or "")
    texto = re.sub(r"^(?:por\s+qu\w*|porque|como|c\w*mo|cu\w*l|que)\s+",
                   "", texto, flags=re.IGNORECASE)
    texto = re.split(
        r"(?i)\b(?:pon|ponlo|ponla|guarda|guardar|crea|crear|hazme|hacer|"
        r"pdf|portada|escritorio|porfa|por\s+favor)\b", texto, maxsplit=1)[0]
    texto = re.sub(r"\s+", " ", texto).strip(" .,;:-")
    if not texto:
        texto = "Investigacion"
    palabras = texto.split()
    texto = " ".join(palabras[:12]).strip()
    return texto[:1].upper() + texto[1:] if texto else "Investigacion"


def _titulo_final(tema, instruccion, investigacion):
    """Genera un titulo editorial a partir de las fuentes, no del prompt."""
    perfil = _perfil_redaccion()
    if not perfil:
        return ""
    modelo = perfil.get("modelo_chat") or perfil.get("modelo_codigo")
    if not modelo:
        return ""
    try:
        from services.api_client import ClienteAPIOnline
        cliente = ClienteAPIOnline(
            api_key=perfil.get("api_key", ""),
            base_url=perfil.get("base_url", ""), modelo=modelo,
            temperature=0.2, max_tokens=120, timeout=60,
            token_param=perfil.get("token_param", "max_tokens"),
            context_window=int(perfil.get("context_window") or 32768),
            rol="chat")
        material = str(investigacion or "")[:6000]
        respuesta = cliente.invoke([
            {"role": "system", "content": (
                "Eres editor de documentos. Crea un titulo breve y especifico "
                "para el informe, basado en el contenido investigado. No copies "
                "la peticion del usuario, no incluyas instrucciones de entrega, "
                "nombres de personas, 'PDF', 'escritorio', 'porfa' ni el formato. "
                "Devuelve solo el titulo, sin comillas ni explicacion.")},
            {"role": "user", "content": (
                f"Tema: {tema}\nPeticion: {str(instruccion or '')[:1200]}\n\n"
                f"Material investigado:\n{material}")},
        ])
        titulo = str(getattr(respuesta, "content", respuesta) or "").strip()
        titulo = titulo.splitlines()[0].strip().strip('"\'` ')
        titulo = re.sub(r"^#+\s*", "", titulo).strip()
        bajo = _normalizar(titulo)
        prohibidos = ("pon el pdf", "porfa", "escritorio", "numero de control",
                      "nombre en la portada")
        if (not titulo or len(titulo) > 120 or len(titulo.split()) > 14
                or any(p in bajo for p in prohibidos)
                or bajo.endswith(" pdf")):
            return ""
        return titulo
    except Exception:
        return ""


def _secciones_con_llm(tema, instruccion, estructura, investigacion):
    perfil = _perfil_redaccion()
    if not perfil:
        return None
    modelo = perfil.get("modelo_chat") or perfil.get("modelo_codigo")
    if not modelo:
        return None
    try:
        from services.api_client import ClienteAPIOnline
        cliente = ClienteAPIOnline(
            api_key=perfil.get("api_key", ""),
            base_url=perfil.get("base_url", ""),
            modelo=modelo,
            temperature=0.25,
            max_tokens=min(16000, int(perfil.get("max_tokens") or 8192)),
            timeout=180,
            token_param=perfil.get("token_param", "max_tokens"),
            context_window=int(perfil.get("context_window") or 32768),
            rol="chat",
        )
        estructura_txt = "\n".join(
            f"- {titulo}" for titulo in (estructura or {}).get("secciones") or [])
        temas_txt = ", ".join((estructura or {}).get("temas") or [])
        material = str(investigacion or "")[:24000]
        sistema = (
            "Eres un redactor académico y verificador de fuentes. Escribes "
            "documentos claros usando SOLO el material aportado. No inventas "
            "datos, URLs, fechas, cifras ni citas. Manten el idioma de la "
            "peticion del usuario y redacta en tercera persona. Si una fuente no corresponde "
            "exactamente al tema o a la entidad/ubicación solicitada, la "
            "descartas. Devuelves JSON válido."
        )
        usuario = (
            f"Tema solicitado: {tema}\n"
            f"Petición completa del usuario: {instruccion or tema}\n\n"
            "Estructura solicitada (respeta el orden y los títulos; si está "
            "vacía diseña tú la estructura más adecuada para la petición, sin "
            "plantilla fija):\n"
            f"{estructura_txt or '(libre)'}\n\n"
            f"Contenido que el usuario pidió incluir: "
            f"{temas_txt or '(decide tú lo relevante)'}\n\n"
            "Reglas de contenido:\n"
            "1. Antes de usar una fuente, comprueba que sea del mismo tema y de "
            "la misma institución, ciudad o persona. Descarta homónimos y otras "
            "sedes (por ejemplo, no mezcles Tecnológico de La Laguna con "
            "Tecnológico de Veracruz).\n"
            "2. No rellenes con información general ni con fuentes dudosas.\n"
            "3. Las noticias recientes de las últimas dos semanas solo se usan "
            "si son relevantes. En temas físicos, técnicos, científicos o "
            "legales, úsalas únicamente si aportan un cambio importante; no las "
            "incluyas como relleno.\n"
            "4. Respeta las peticiones del usuario sobre portada, marco "
            "teórico, imágenes, explicaciones de imágenes, tablas, orden de "
            "secciones y bibliografía.\n"
            "5. Si el usuario pide bastante información, desarrolla el tema a "
            "fondo y organiza secciones completas; no te limites a copiar "
            "fragmentos de las fuentes.\n"
            "6. Redacta con tus propias palabras; puedes sintetizar y ordenar, "
            "pero no inventes datos ni atribuyas afirmaciones a una fuente que "
            "no las contiene.\n"
            "7. La bibliografía debe usar solo URLs presentes en el material.\n"
            "8. Todo el documento debe estar escrito en el mismo idioma de la "
            "petición completa del usuario. Si una fuente está en otro idioma, "
            "traduce y parafrasea su contenido; no dejes titulares, frases ni "
            "párrafos en el idioma original.\n"
            "9. Crea tú todos los títulos de las secciones. No uses como título "
            "la primera frase o línea del texto, el titular de la fuente ni un "
            "fragmento copiado. El título debe describir el contenido con tus "
            "propias palabras.\n"
            "10. Redacta como documento expositivo en tercera persona. No "
            "incorpores testimonios en primera persona, opiniones de empleados, "
            "blogueros o usuarios como si fueran texto propio. Si una cita "
            "textual fuera imprescindible, ponla entre comillas y añade el autor "
            "o la fuente entre paréntesis; si no es imprescindible, "
            "parafraséala o descártala.\n"
            "11. No copies menús, navegación, avisos legales, datos bursátiles "
            "en bruto ni fragmentos de páginas. Sintetiza y redacta.\n"
            "12. Organiza el documento por temas y subtemas, nunca por fuentes. "
            "No crees secciones llamadas 'Fuente 1', 'Noticia 2', 'Fuente: ...' "
            "ni uses la URL o el nombre del sitio como título. Las fuentes se "
            "integran en el texto y se ordenan en la bibliografía final.\n"
            "13. Cada sección debe funcionar como un apartado de informe: "
            "párrafo introductorio, desarrollo analítico y, si hay varios "
            "aspectos, subsecciones. No unas párrafos de distintas fuentes sin "
            "transición ni repitas la misma idea en secciones distintas.\n"
            "14. Integra la evidencia en la narración: menciona la fuente en el "
            "texto (por ejemplo, 'según el portal institucional' o "
            "'(Autor, año)') y remite a la bibliografía. No pongas bloques de "
            "'Fuente 1: texto'.\n"
            "15. Usa listas con viñetas para enumeraciones y tablas comparativas "
            "cuando compares conceptos, opciones, periodos, características o "
            "cifras. Las tablas deben tener encabezados y datos del material.\n"
            "16. Incluye una gráfica solo si hay datos numéricos comparables. "
            "Debe tener título, etiquetas, valores, unidad y fuente; no inventes "
            "cifras ni proporciones. Si no hay datos, usa una tabla o texto y "
            "omite la gráfica.\n"
            "17. La estructura global debe tener introducción, cuerpo temático "
            "con subsecciones, síntesis o conclusión y bibliografía. No dejes "
            "secciones vacías ni conviertas el documento en un volcado de "
            "fuentes.\n"
            "18. Si el material contiene un resumen de Google IA, usalo como "
            "fuente principal. No escribas una seccion sobre falta de fuentes "
            "ni limites el documento si hay contenido util en el material. Si "
            "hay evidencia parcial, redacta lo verificado sin inventar y sin "
            "declarar que la investigacion fue imposible.\n"
            "19. Antes de responder, revisa el JSON completo: mismo idioma que "
            "la petición, títulos originales, sin primera persona cruda, sin "
            "secciones 'Fuente N' o 'Noticia N', sin frases en otro idioma y "
            "con bibliografía. Si algo falla, corrígelo antes de devolverlo.\n\n"
            "Devuelve SOLO este JSON:\n"
            '{"secciones":[{"titulo":"...","texto":"...",'
            '"bullets":["..."],"tabla":[["celda","celda"]],'
            '"subsecciones":[{"titulo":"...","texto":"...",'
            '"bullets":["..."],"tabla":[["celda","celda"]]}],'
            '"grafica":{"titulo":"...","etiquetas":["..."],"valores":[0],'
            '"unidad":"...","fuente":"..."}}],'
            '"bibliografia":[{"titulo":"...","url":"..."}]}\n\n'
            "MATERIAL DE FUENTES:\n" + material
        )
        respuesta = cliente.invoke([
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ])
        datos = _parsear_json_documento(getattr(respuesta, "content", respuesta))
        if not datos:
            return None
        secciones = []
        for item in datos.get("secciones") or datos.get("sections") or []:
            seccion = _normalizar_seccion(item)
            if seccion:
                secciones.append(seccion)
        if not secciones:
            return None
        bibliografia = []
        for item in datos.get("bibliografia") or datos.get("bibliography") or []:
            if isinstance(item, dict):
                titulo = str(item.get("titulo") or item.get("title") or "").strip()
                url = str(item.get("url") or "").strip()
                if url:
                    bibliografia.append(f"{titulo + '. ' if titulo else ''}{url}")
            elif str(item).strip():
                bibliografia.append(str(item).strip())
        return secciones, bibliografia
    except Exception as exc:
        print(f"[DOCUMENTO] Síntesis con IA no disponible: {type(exc).__name__}")
        return None


def _titulos_temas(estructura):
    mapa = {
        "carreras": "Carreras ofrecidas",
        "historia": "Historia",
        "instalaciones": "Instalaciones",
        "servicios": "Servicios",
        "misión y visión": "Misión y visión",
        "contacto": "Contacto y ubicación",
    }
    return [mapa.get(tema, str(tema).capitalize())
            for tema in (estructura or {}).get("temas") or []]


def _reorganizar_secciones(secciones, tema, estructura, fuentes):
    pedidas = [t for t in (estructura or {}).get("secciones") or []
               if _normalizar(t) not in ("bibliografia", "referencias")
               and not _titulo_es_fuente(t)]
    if not pedidas:
        pedidas = ["Introducción"]
        for titulo in _titulos_temas(estructura):
            if titulo not in pedidas:
                pedidas.append(titulo)
        pedidas.extend(["Desarrollo", "Conclusión"])
    if not pedidas:
        return secciones, fuentes
    textos = [_limpiar_texto(s.get("texto") or "")[:2600]
              for s in secciones
              if s.get("texto") and _normalizar(s.get("titulo") or "") not in (
                  "introduccion", "bibliografia")]
    nuevas = []
    for i, titulo in enumerate(pedidas):
        if _normalizar(titulo) == "introduccion":
            cuerpo = (f"Este documento presenta una investigación sobre {tema}. "
                      "La información se organiza según la estructura solicitada.")
            if textos:
                cuerpo += "\n\n" + textos[0]
        elif _normalizar(titulo) == "conclusion":
            base = "Con base en la información recopilada, "
            cuerpo = (base + (textos[-1] if textos else
                              f"se presenta el tema {tema} con los datos disponibles."))
        elif "carrera" in _normalizar(titulo):
            candidatos = [t for t in textos
                          if re.search(r"\b(carrera|ingenier|licenciatura|"
                                       r"posgrado|maestria|doctorado)\b",
                                       _normalizar(t))]
            cuerpo = "\n\n".join(candidatos[:2]) if candidatos else (
                "\n\n".join(textos[:2]) if textos else
                f"No se encontró un listado completo de carreras de {tema}.")
        elif textos:
            inicio = i % len(textos)
            cuerpo = "\n\n".join(textos[inicio:inicio + 2])
        else:
            cuerpo = f"Información disponible sobre {tema}."
        nuevas.append({"titulo": titulo, "texto": cuerpo})
    return nuevas, fuentes


def _secciones_documento(investigacion, tema, instruccion, estructura):
    secciones, fuentes = _secciones_investigacion(investigacion, tema)
    sintetizadas = _secciones_con_llm(tema, instruccion, estructura, investigacion)
    if sintetizadas:
        secciones, bibliografia = sintetizadas
    else:
        secciones, fuentes = _reorganizar_secciones(
            secciones, tema, estructura, fuentes)
        bibliografia = _referencias_investigacion(investigacion)
    if bibliografia and not any(
            _normalizar(s.get("titulo") or "") in (
                "bibliografia", "referencias") for s in secciones):
        secciones.append({"titulo": "Bibliografía", "bullets": bibliografia})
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


def _leer_texto_pdf(pdf):
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        with fitz.open(str(pdf)) as documento:
            return "\n".join(pagina.get_text() for pagina in documento)
    except Exception:
        return ""


def _problemas_documento(pdf, tarea, estructura):
    from services.investigacion import _tema_esta_cubierto, _temas_solicitados

    texto = _leer_texto_pdf(pdf)
    problemas = []
    if len(texto.strip()) < 900:
        problemas.append("el documento tiene muy poco contenido")
    autor = str((tarea or {}).get("autor") or "").strip()
    control = str((tarea or {}).get("numero_control") or "").strip()
    texto_plano = re.sub(r"\s+", " ", texto)
    if autor and autor not in texto_plano:
        problemas.append("falta el nombre del autor")
    if control and control not in texto_plano:
        problemas.append("falta el número de control")
    if not re.search(r"\b(Bibliograf[ií]a|Referencias)\b", texto, re.I):
        problemas.append("falta la bibliografía")
    if re.search(
            r"no se pudo completar|no se localiz|no guarda relaci|"
            r"fuentes (?:no relacionadas|ajenas)|limitaci[oó]n de (?:las )?fuentes|"
            r"no existe evidencia|no hay informaci[oó]n suficiente",
            texto, re.I):
        problemas.append("el documento declara que no pudo completar la investigación")
    if re.search(
            r"(?m)^\s*(?:\d+\.\s*)?(?:Fuente|Noticia|Source)\s*(?:\d+\b|:)",
            texto, re.I):
        problemas.append("hay secciones de fuentes sin organizar")
    instruccion = str((tarea or {}).get("instruccion") or "")
    normalizado = _normalizar(texto)
    for clave, etiqueta, cobertura in _temas_solicitados(instruccion):
        if not _tema_esta_cubierto(clave, cobertura, normalizado):
            problemas.append(f"falta información sobre {etiqueta}")
    for titulo in (estructura or {}).get("secciones") or []:
        if _normalizar(titulo) not in normalizado:
            problemas.append(f"falta la sección {titulo}")
    return problemas


def _crear_pdf_secciones(destino, titulo, autor, secciones, portada,
                         imagen_portada):
    try:
        from services.tools.latex_pdf import crear_pdf_latex
        resultado = crear_pdf_latex(
            str(destino), titulo=titulo, autor=autor,
            secciones=secciones, portada=portada,
            imagen_portada=imagen_portada)
        if resultado.get("ok"):
            return Path(destino), True, ""
        error = resultado.get("error") or "LaTeX no pudo crear el PDF"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    try:
        from services.tools.documentos import crear_pdf
        pdf = Path(crear_pdf(
            str(destino), titulo, secciones, autor=autor, portada=portada,
            imagen_portada=imagen_portada))
        return pdf, pdf.is_file(), "" if pdf.is_file() else "PDF simple vacío"
    except Exception as exc:
        return Path(destino), False, f"{error}; {type(exc).__name__}: {exc}"


def ejecutar_investigacion_pdf(tarea, traza_cb=None, debe_detenerse=None,
                               imagenes=None):
    from services.tools.traza import Traza

    traza = Traza(emitir=traza_cb)
    tema_original = (tarea or {}).get("tema") or ""
    tema = canonicalizar_tema(tema_original)
    titulo = (tarea or {}).get("titulo") or tema or "Investigación"
    instruccion = (tarea or {}).get("instruccion") or ""
    estructura = (tarea or {}).get("estructura") or {}
    portada = not bool(re.search(r"\bsin\s+portada\b", instruccion, re.I))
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
            tema, profundidad="rapida", instruccion=instruccion,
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
        return ("No encontré información fiable sobre el tema después de "
                "intentar Google IA, Modo IA y varias búsquedas. No generé un "
                "PDF con material irrelevante. Puedes darme otra formulación o "
                "más contexto para reintentarlo.")
    titulo_final = _titulo_final(tema, instruccion, investigacion)
    if titulo_final:
        titulo = titulo_final
    elif (len(str(titulo).split()) > 10
          or re.search(r"\b(?:pon|pdf|porfa|escritorio)\b", str(titulo), re.I)):
        titulo = _titulo_limpio(tema, instruccion)
    secciones, fuentes = _secciones_documento(
        investigacion, tema, instruccion, estructura)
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
            _insertar_imagenes(secciones, imagenes_contenido, estructura)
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
            secciones=secciones, portada=portada,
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
                str(destino), titulo, secciones, autor=autor, portada=portada,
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

    problemas_pdf = []
    if pdf.is_file():
        for intento in range(2):
            problemas_pdf = _problemas_documento(pdf, tarea, estructura)
            if not problemas_pdf:
                break
            traza.aviso("Revisión del PDF: " + "; ".join(problemas_pdf)
                        + ". Corrigiendo y regenerando.")
            correccion = (
                instruccion
                + "\n\nCORRECCIÓN OBLIGATORIA DEL DOCUMENTO: "
                + "; ".join(problemas_pdf)
                + ". Reorganiza por temas, no por fuentes. No copies secciones "
                  "crudas tipo 'Fuente 1' ni 'Noticia 2'; usa subsecciones, "
                  "listas y tablas cuando ayuden a leer. Incluye todos los "
                  "temas pedidos y la bibliografía."
            )
            secciones_corr, fuentes_corr = _secciones_documento(
                investigacion, tema, correccion, estructura)
            if total_imagenes:
                _insertar_imagenes(secciones_corr, imagenes_contenido, estructura)
            pdf, corregido, error_correccion = _crear_pdf_secciones(
                destino, titulo, autor, secciones_corr, portada, imagen_portada)
            if not corregido:
                traza.aviso(f"No pude regenerar el PDF: {error_correccion}")
                break
            fuentes = fuentes_corr or fuentes
        problemas_pdf = _problemas_documento(pdf, tarea, estructura)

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
        revision = (" Revisión pendiente: " + "; ".join(problemas_pdf)
                    if problemas_pdf else "")
        if ok_investigacion:
            return (f"Listo. Investigué «{tema}» y creé el PDF en {pdf} "
                    f"({len(fuentes)} fuentes{extra}).{revision}")
        return (f"Creé el PDF en {pdf} con el material disponible{extra}, pero la "
                f"investigación no devolvió todas las fuentes.{revision}")
    return f"No pude verificar el PDF final en {pdf}."
