"""Catálogo de tools de ZeraiME. Handlers que REUTILIZAN lo ya existente.

Registrar aquí es suficiente: el prompt (registro.catalogo_texto), el
autocorrector (nombres + params) y el bucle agéntico lo consumen solos.
Todos los handlers devuelven str (lo que verá el modelo como resultado).
"""

import os

from services.tools.registro import Tool, registrar


def _ok(d: dict) -> str:
    if not d.get("ok"):
        return f"ERROR: {d.get('error', 'operación fallida')}"
    rel = d.get("rel") or d.get("ruta") or ""
    extra = ""
    if d.get("sobrescrito"):
        extra = " (sobrescrito)"
    linea1 = f"OK {rel}{extra}".strip()
    # El conteo va en OTRA línea para no contaminar la extracción del nombre
    # real del archivo (primera línea "OK <archivo>").
    pie = ""
    try:
        from utils.workspace import leer_archivo_ws
        r = leer_archivo_ws(rel)
        if r.get("ok") and isinstance(r.get("texto"), str):
            n = r["texto"].count("\n") + 1
            pie = f"\n[líneas: {n}]"
    except Exception:
        pass
    return linea1 + pie


# ----------------------------------------------------------------- archivos

def _h_leer(p):
    from utils.workspace import leer_archivo_ws, resolver_seguro
    nombre = p.get("nombre", "")
    ruta, _base = resolver_seguro(nombre)
    if ruta is None:
        return _leer_externo(nombre, p)
    r = leer_archivo_ws(nombre)
    if not r.get("ok"):
        return f"ERROR: {r.get('error')}"
    texto = r.get("texto", "")
    total = texto.count("\n") + 1
    rango = p.get("lineas")
    inicio = fin = None
    if rango:
        try:
            inicio, fin = (rango if isinstance(rango, tuple)
                           else (int(rango), None))
            lineas = texto.splitlines()
            if fin is None:
                fin = len(lineas)
            texto = "\n".join(lineas[inicio - 1:fin])
        except Exception:
            inicio = fin = None
    # Numerado opcional: ayuda a editar con `lineas: A-B`.
    numerado = str(p.get("numerado", "")).strip().lower() in (
        "1", "true", "si", "sí", "yes", "on")
    if numerado:
        base = inicio or 1
        texto = "\n".join(f"{base + i:5d}| {l}"
                          for i, l in enumerate(texto.splitlines()))
    pie = f"[fin de {nombre} · {total} líneas"
    if inicio and fin:
        pie += f" · mostrando {inicio}-{fin}"
    pie += "]"
    return texto + "\n\n" + pie


def _leer_externo(nombre, p):
    from pathlib import Path
    from services.confirmaciones import autorizar
    from utils.file_reader import extraer_texto_archivo
    ruta = Path(os.path.expandvars(os.path.expanduser(str(nombre)))).resolve()
    if not ruta.is_file():
        return f"ERROR: no existe el archivo {ruta}"
    if not autorizar("leer_externo", {"ruta": str(ruta)}):
        return "CANCELADO: el usuario no autorizó leer fuera del proyecto."
    try:
        texto = extraer_texto_archivo(str(ruta))
    except Exception as exc:
        return f"ERROR al leer {ruta}: {exc}"
    total = texto.count("\n") + 1
    rango = p.get("lineas")
    inicio = fin = None
    if rango:
        try:
            inicio, fin = (rango if isinstance(rango, tuple)
                           else (int(rango), None))
            lineas = texto.splitlines()
            if fin is None:
                fin = len(lineas)
            texto = "\n".join(lineas[inicio - 1:fin])
        except Exception:
            inicio = fin = None
    numerado = str(p.get("numerado", "")).strip().lower() in (
        "1", "true", "si", "sí", "yes", "on")
    if numerado:
        base = inicio or 1
        texto = "\n".join(f"{base + i:5d}| {l}"
                          for i, l in enumerate(texto.splitlines()))
    pie = f"[fin de {ruta} · {total} líneas"
    if inicio and fin:
        pie += f" · mostrando {inicio}-{fin}"
    pie += "]"
    return texto + "\n\n" + pie


def _h_listar(p):
    from utils.workspace import listar_ws, formatear_listado, resolver_seguro
    sub = p.get("subcarpeta", "") or ""
    if sub:
        ruta, _base = resolver_seguro(sub)
        if ruta is None:
            return _listar_externo(sub)
    return formatear_listado(listar_ws(sub))


def _listar_externo(sub):
    from pathlib import Path
    from services.confirmaciones import autorizar
    ruta = Path(os.path.expandvars(os.path.expanduser(str(sub)))).resolve()
    if not ruta.is_dir():
        return f"ERROR: no existe la carpeta {ruta}"
    if not autorizar("listar_externo", {"ruta": str(ruta)}):
        return "CANCELADO: el usuario no autorizó listar fuera del proyecto."
    try:
        nombres = sorted(os.listdir(ruta), key=lambda s: s.lower())
    except OSError as exc:
        return f"ERROR al listar {ruta}: {exc}"
    lineas = [f"Contenido de {ruta}:"]
    for nombre in nombres[:40]:
        item = ruta / nombre
        if item.is_dir():
            lineas.append(f"📁 {nombre}/")
        else:
            try:
                kb = max(1, item.stat().st_size // 1024)
            except OSError:
                kb = 1
            lineas.append(f"📄 {nombre} ({kb} KB)")
    if len(nombres) > 40:
        lineas.append(f"… y {len(nombres) - 40} más.")
    return "\n".join(lineas)


def _inferir_extension_contenido(contenido: str) -> str:
    """Extensión por el tipo real del contenido (no por palabras sueltas)."""
    import re
    c = (contenido or "")[:2500]
    bajo = c.lower()
    if "<!doctype html" in bajo or "<html" in bajo:
        return ".html"
    if re.search(r"\bdef\s+\w+\s*\(|^\s*import\s+\w+\b|^\s*from\s+\w+\s+import",
                 c, re.M):
        return ".py"
    if re.search(r"\bfunction\s*\w*\s*\(|\bconst\s+\w|\blet\s+\w+\s*="
                 r"|document\.get|=>\s*{", c):
        return ".js"
    if bajo.lstrip().startswith("{") and bajo.rstrip().endswith("}"):
        return ".json"
    if re.search(r"[\w#.\-]+\s*\{[^}]*:", c) and ("body" in bajo or "color" in bajo):
        return ".css"
    return ""


def nombre_unico(sugerido: str) -> str:
    """Evita pisar archivos existentes: agrega _2, _3... si ya existe."""
    from utils.workspace import resolver_seguro
    base, ext = os.path.splitext(sugerido)
    candidato = sugerido
    i = 2
    while i <= 20:
        ruta, _b = resolver_seguro(candidato)
        if ruta and not os.path.exists(ruta):
            return candidato
        candidato = f"{base}_{i}{ext}"
        i += 1
    return sugerido


# Tokens universales de programación/markup: no distinguen un proyecto de
# otro, así que se excluyen de la similitud (evita que DOS juegos distintos
# en JS "se parezcan" solo por compartir document/function/canvas...).
_TOKENS_BOILERPLATE = frozenset((
    "function", "return", "document", "window", "const", "let", "var",
    "class", "import", "from", "export", "def", "self", "print", "else",
    "elif", "while", "for", "true", "false", "null", "none", "this",
    "typeof", "undefined", "getElementById", "querySelector", "console",
    "length", "forEach", "setTimeout", "setInterval", "Math", "floor",
    "random", "addEventListener", "style", "width", "height", "border",
    "color", "background", "position", "display", "margin", "padding",
    "content", "html", "head", "body", "meta", "charset", "title",
    "script", "src", "div", "canvas", "getContext", "fillRect",
    "clearRect", "fillStyle", "string", "number", "boolean", "object",
    "array", "dict", "list", "tuple", "with", "try", "catch", "except",
    "throw", "new", "delete", "void", "public", "private", "static",
))


def _similitud_contenido(nuevo: str, viejo: str) -> float:
    """Similitud por identificadores distintivos (0..1)."""
    import re
    tok_n = set(t.lower() for t in re.findall(r"[A-Za-z_]{4,}", nuevo[:6000])
                if t.lower() not in _TOKENS_BOILERPLATE)
    tok_v = set(t.lower() for t in re.findall(r"[A-Za-z_]{4,}", viejo[:6000])
                if t.lower() not in _TOKENS_BOILERPLATE)
    if not tok_n or not tok_v:
        return 0.0
    return len(tok_n & tok_v) / min(len(tok_n), len(tok_v))


# Palabras que NO aportan identidad al nombre de un archivo ("codigo",
# "juego", "javascript"...): al filtrarlas, "hazme un tetris" produce
# tetris.js en vez de codigo_javascript_jugar.js.
_GENERICAS_NOMBRE = frozenset((
    "codigo", "código", "javascript", "python", "java", "html", "css",
    "programa", "script", "juego", "jugar", "pagina", "página", "web",
    "hazme", "hacer", "haz", "crear", "crea", "dame", "quiero", "necesito",
    "archivo", "archivos", "completo", "completa", "favor", "puedes",
    "nuevo", "nueva", "simple", "sencillo", "basico", "básico", "funcional",
    "pequeno", "pequeño", "grande", "bueno", "bonito", "ahora", "aqui",
    "aquí", "puedo", "quieres", "vamos", "vuelve", "pide", "usando",
    "sobre", "hacerlo", "hazmelo", "construir", "desarrollar", "implementar",
    "generar", "escribir", "poner", "ponle", "agregar", "agrega", "editar",
    "modifica", "cambia", "boton", "botón", "tecla", "sistema", "haga",
    "guarda", "guardar", "mis", "tus", "mismo", "llamado", "llamada",
    "cosa", "cosas", "pueda", "hagas", "tenga", "tener", "este", "esta",
))


def _archivo_existente_incompleto(texto: str) -> bool:
    try:
        from services.tools import asistente_local
        return not asistente_local._llaves_balanceadas(texto or "")
    except Exception:
        return False


def nombre_desde_objetivo(objetivo: str, ext: str = "",
                          contenido_nuevo: str = "") -> str:
    """Nombre de archivo a partir de las palabras ESPECÍFICAS del objetivo.

    Si el nombre ya existe, decide entre SOBRESCRIBIR (es un reintento del
    mismo archivo: contenido parecido o archivo existente incompleto) o crear
    uno nuevo único (es otro proyecto: no se pisa nada).
    """
    import re as _re
    base = ""
    try:
        from utils.workspace import sugerir_nombre_archivo
        palabras = [w for w in _re.findall(
            r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9]{3,}", objetivo or "")
            if w.lower() not in _GENERICAS_NOMBRE]
        if palabras:
            base = sugerir_nombre_archivo(" ".join(palabras[:4]))
    except Exception:
        base = ""
    if not base:
        base = "codigo"
    if ext and not base.lower().endswith(ext):
        base = os.path.splitext(base)[0] + ext
    try:
        from utils.workspace import leer_archivo_ws, resolver_seguro
        ruta, _b = resolver_seguro(base)
        if ruta and os.path.exists(ruta):
            viejo = leer_archivo_ws(base)
            if viejo.get("ok"):
                texto_viejo = viejo.get("texto", "")
                similitud = _similitud_contenido(contenido_nuevo or "",
                                                 texto_viejo)
                if (similitud >= 0.25
                        or _archivo_existente_incompleto(texto_viejo)):
                    # Reintento del mismo archivo (o el guardado está roto):
                    # se sobrescribe en vez de multiplicar huérfanos _2/_3.
                    return base
        return nombre_unico(base)
    except Exception:
        return base


def _reparar_nombre_archivo(nombre: str, contenido: str,
                            objetivo: str = "") -> str:
    """El modelo pequeño a veces manda el contenido como 'nombre'.

    Repara el nombre: 1) token con extensión en la primera línea, 2) NOMBRE DE
    LA SESIÓN ANTERIOR si el contenido nuevo se parece al del archivo (>=25%
    de líneas compartidas: continuidad real del proyecto, sin pisar proyectos
    distintos), 3) nombre nuevo derivado del objetivo ACTUAL, único.
    """
    import re
    nombre = (nombre or "").strip().strip("\"'`")
    largo_raro = len(nombre) > 120 or "\n" in nombre
    sin_extension = not re.search(r"\.[A-Za-z0-9]{1,8}\s*$", nombre.split("\n")[0])
    contaminado = (nombre.lower().startswith(("contenido", "content", "codigo",
                                              "código"))
                   or "<" in nombre[:80] or ":" in nombre[:80])
    if nombre and not (largo_raro or contaminado or (sin_extension and len(nombre) > 40)):
        return nombre

    # El código puede venir en 'contenido' o fusionado dentro de 'nombre'.
    texto_nuevo = (contenido or "").strip() or nombre
    ext = _inferir_extension_contenido(texto_nuevo)

    # 1) token con extensión al final de la primera línea del valor malformado
    primera = nombre.split("\n")[0][:120]
    m = re.search(r"([\w\-.]{1,80}\.[A-Za-z0-9]{1,6})\s*$", primera)
    if m and "<" not in m.group(1) and ":" not in m.group(1):
        cand = m.group(1).strip()
        if 3 <= len(cand) <= 100:
            if not ext or cand.lower().endswith(ext):
                return cand

    # 2) continuidad del proyecto: reutilizar nombre de la sesión anterior,
    #    pero SOLO si el contenido nuevo se parece al del archivo existente.
    sesion = {}
    try:
        from services.tools import cache_proyecto
        sesion = cache_proyecto.cargar_sesion() or {}
    except Exception:
        sesion = {}
    if ext:
        lineas_nuevas = set(l.strip() for l in texto_nuevo.splitlines()
                            if l.strip())
        for anterior in sesion.get("archivos") or []:
            anterior = str(anterior)
            if not anterior.lower().endswith(ext):
                continue
            try:
                from utils.workspace import leer_archivo_ws
                viejo = leer_archivo_ws(anterior)
                if not viejo.get("ok"):
                    continue
                texto_viejo = viejo.get("texto", "")
                lineas_viejas = set(l.strip() for l in
                                    texto_viejo.splitlines() if l.strip())
                solapamiento = 0.0
                if lineas_nuevas and lineas_viejas:
                    solapamiento = len(lineas_nuevas & lineas_viejas) / max(
                        1, min(len(lineas_nuevas), len(lineas_viejas)))
                similitud = _similitud_contenido(texto_nuevo, texto_viejo)
                if solapamiento >= 0.25 or similitud >= 0.35:
                    return anterior
            except Exception:
                continue

    # 3) nombre nuevo: palabras ESPECÍFICAS del objetivo ACTUAL (no del de la
    #    sesión vieja, que causaba colisiones) + extensión inferida; sobrescribe
    #    si es un reintento del mismo archivo, único si es otro proyecto.
    return nombre_desde_objetivo(objetivo, ext, contenido_nuevo=texto_nuevo)


def _h_crear(p):
    from utils.workspace import crear_archivo_ws, crear_pdf_ws
    nombre = p.get("nombre", "") or ""
    contenido = p.get("contenido", "") or ""
    objetivo = str(p.get("_objetivo") or "")
    # El modelo pequeño a veces mete el contenido en 'nombre': se rescata.
    if not contenido.strip() and ("\n" in nombre or len(nombre) > 200):
        contenido = nombre
        bajo = contenido.lstrip().lower()
        for prefijo in ("contenido:", "content:", "codigo:", "código:"):
            if bajo.startswith(prefijo):
                contenido = contenido.lstrip()[len(prefijo):]
                break
        contenido = contenido.lstrip("\n")
        nombre = ""
    # El modelo copia a veces el código NUMERADO de la inyección de proyecto
    # ("1| const canvas..."): se pelan los prefijos antes de guardar.
    from services.tools import protocolo as _proto
    contenido = _proto.quitar_numeros_de_linea(contenido)
    nombre_original = nombre.strip()
    nombre = _reparar_nombre_archivo(nombre, contenido, objetivo)
    reparado = nombre != nombre_original.split("\n")[0].strip()
    # crear == guardar: sobrescribe por defecto (salvo sobrescribir: false
    # explícito). El modelo pequeño casi nunca manda el flag y perdía archivos.
    sobrescribir = p.get("sobrescribir")
    if isinstance(sobrescribir, str):
        sobrescribir = sobrescribir.strip().lower() not in ("false", "no", "0", "")
    else:
        sobrescribir = True if sobrescribir is None else bool(sobrescribir)
    if nombre.lower().endswith(".pdf"):
        res = crear_pdf_ws(nombre, "", contenido)
    else:
        res = crear_archivo_ws(nombre, contenido, sobrescribir=sobrescribir)
    salida = _ok(res)
    if res.get("ok") and reparado:
        # AVISO en línea aparte: la primera línea "OK <rel>" queda parseable
        # por el bucle para registrar el nombre REAL guardado.
        salida += (f"\n(AVISO: el 'nombre' que enviaste era inválido; lo guardé "
                   f"como {res.get('rel')}. La próxima manda solo el nombre, "
                   f"ej: archivo: juego.html)")
    return salida


def _editar_aproximado(nombre: str, anterior: str, nuevo: str):
    """Fallback fuzzy: aplica el cambio sobre la región más parecida.

    El modelo pequeño rara vez cita el texto EXACTO del archivo; en vez de
    fallar el paso (y gastar otra generación), Python busca la ventana de
    líneas más similar y la reemplaza. Devuelve dict resultado o None.
    """
    import difflib
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    lec = leer_archivo_ws(nombre)
    if not lec.get("ok"):
        return None
    texto_original = lec.get("texto", "")
    lineas_archivo = texto_original.splitlines()
    lineas_obj = anterior.splitlines()
    n = len(lineas_obj)
    if not n or len(lineas_archivo) > 4000:
        return None
    mejor_ratio, mejor_i = 0.0, -1
    if n == 1:
        for i, ln in enumerate(lineas_archivo):
            r = difflib.SequenceMatcher(None, ln.strip(),
                                        lineas_obj[0].strip()).ratio()
            if r > mejor_ratio:
                mejor_ratio, mejor_i = r, i
    else:
        for i in range(0, max(1, len(lineas_archivo) - n + 1)):
            ventana = "\n".join(lineas_archivo[i:i + n])
            r = difflib.SequenceMatcher(None, ventana, anterior).ratio()
            if r > mejor_ratio:
                mejor_ratio, mejor_i = r, i
    if mejor_ratio < 0.72 or mejor_i < 0:
        return None
    nuevas = (lineas_archivo[:mejor_i] + nuevo.splitlines()
              + lineas_archivo[mejor_i + n:])
    contenido = "\n".join(nuevas)
    if texto_original.endswith("\n"):
        contenido += "\n"
    res = crear_archivo_ws(nombre, contenido, sobrescribir=True)
    if not res.get("ok"):
        return None
    rel = res.get("rel") or nombre
    return {"ok": True, "rel": rel,
            "aviso": (f"«anterior» no coincidía exactamente; Python aplicó el "
                      f"cambio sobre la región más parecida (similitud "
                      f"{int(mejor_ratio * 100)}%). Para la próxima, cita el "
                      f"texto exacto del archivo (lee antes de editar).")}


def _editar_por_lineas(nombre: str, rango, nuevo: str):
    """Reemplaza un rango de líneas [ini, fin] (1-based, inclusivo)."""
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    if isinstance(rango, tuple) and len(rango) == 2:
        ini, fin = rango
    else:
        try:
            ini = fin = int(rango)
        except (TypeError, ValueError):
            return "ERROR: 'lineas' debe ser un rango como 10-20."
    lec = leer_archivo_ws(nombre)
    if not lec.get("ok"):
        return f"ERROR: {lec.get('error')}"
    texto_original = lec.get("texto", "")
    todas = texto_original.splitlines()
    if not todas:
        return "ERROR: el archivo está vacío."
    try:
        ini, fin = int(ini), int(fin)
    except (TypeError, ValueError):
        return "ERROR: rango de líneas inválido."
    if ini < 1 or ini > len(todas) or fin < ini or fin > len(todas):
        return (f"ERROR: rango {ini}-{fin} fuera del archivo "
                f"(tiene {len(todas)} líneas).")
    resultado = todas[:ini - 1] + str(nuevo).splitlines() + todas[fin:]
    texto = "\n".join(resultado)
    if texto_original.endswith("\n"):
        texto += "\n"
    res = crear_archivo_ws(nombre, texto, sobrescribir=True)
    if not res.get("ok"):
        return _ok(res)
    # Nota en línea aparte: la primera línea "OK <rel>" queda limpia para el
    # parseo del bucle.
    return f"OK {res.get('rel')}\n(reemplazadas líneas {ini}-{fin})"


def _es_placeholder(texto: str) -> bool:
    """True si el valor es un marcador de posición copiado del ejemplo
    ("<la línea corregida>", "<texto exacto>"...): el modelo pequeño copia
    las plantillas literalmente y hay que rechazárselas con claridad."""
    import re as _re
    t = (texto or "").strip()
    return bool(_re.fullmatch(r"<[^>]{0,80}>", t))


def _h_editar(p):
    from utils.workspace import editar_archivo_ws
    from services.tools import protocolo as _proto
    nombre = p.get("nombre", "")
    anterior = p.get("anterior", "")
    nuevo = p.get("nuevo", "")
    lineas = p.get("lineas")
    # El modelo copia a veces los números de línea de la inyección/feedback.
    anterior = _proto.quitar_numeros_de_linea(anterior)
    nuevo = _proto.quitar_numeros_de_linea(nuevo)
    if _es_placeholder(nuevo) or _es_placeholder(anterior):
        return ("ERROR: enviaste un marcador de posición (<...>) copiado del "
                "ejemplo en vez de código real. Escribe el código REAL que "
                "sustituye a esas líneas (sin <> ni explicaciones).")
    # Modo 1: por rango de líneas (el más fácil para el modelo pequeño;
    # la inyección de archivos del proyecto muestra los números de línea).
    if lineas:
        if nuevo is None or str(nuevo) == "":
            return ("ERROR: con 'lineas' también hace falta 'nuevo' "
                    "(el texto que sustituye a esas líneas).")
        return _editar_por_lineas(nombre, lineas, nuevo)
    if not anterior:
        return ("ERROR: falta 'anterior' (texto exacto a reemplazar) o "
                "'lineas' (rango a sustituir, ej: lineas: 10-20 con nuevo).")
    res = editar_archivo_ws(nombre, anterior, nuevo)
    if res.get("ok"):
        return _ok(res)
    if "No encontré" in str(res.get("error", "")) and anterior:
        aproximado = _editar_aproximado(nombre, anterior, nuevo)
        if aproximado:
            return f"OK {aproximado['rel']}\n(AVISO: {aproximado['aviso']})"
        return (f"ERROR: {res.get('error')} Consejo: usa "
                f"[TOOL: leer | archivo: {nombre}] y copia el texto EXACTO "
                f"(espacios y saltos de línea incluidos), o edita por líneas "
                f"con [TOOL: editar | archivo: {nombre} | lineas: 10-20 | "
                f"nuevo: ...].")
    return _ok(res)


def _h_agregar(p):
    from utils.workspace import modificar_archivo_ws
    return _ok(modificar_archivo_ws(p.get("nombre", ""), agregar=p.get("contenido", "")))


def _h_mover(p):
    from utils.workspace import renombrar_ws
    return _ok(renombrar_ws(p.get("origen", ""), p.get("destino", "")))


def _h_mkdir(p):
    from utils.workspace import crear_carpeta_ws
    return _ok(crear_carpeta_ws(p.get("nombre", "")))


def _h_eliminar(p):
    from utils.workspace import eliminar_archivo_ws
    return _ok(eliminar_archivo_ws(p.get("nombre", "")))


# ---------------------------------------------------------------- búsqueda

def _h_buscar(p):
    from utils.workspace import buscar_regex_ws
    r = buscar_regex_ws(p.get("patron", ""), p.get("subcarpeta", ""),
                        p.get("extensiones", ""))
    if not r.get("ok"):
        return f"ERROR: {r.get('error')}"
    if not r["resultados"]:
        return "Sin coincidencias."
    return "\n".join(r["resultados"])


def _h_localizar(p):
    from utils.workspace import localizar_glob_ws
    r = localizar_glob_ws(p.get("patron", "**/*"), p.get("subcarpeta", ""))
    if not r.get("ok"):
        return f"ERROR: {r.get('error')}"
    if not r["resultados"]:
        return "Sin archivos que coincidan."
    return "\n".join(r["resultados"])


def _h_simbolos(p):
    from utils.workspace import buscar_regex_ws
    patron = r"^\s*(def|class|function|public|private|func)\s+\w+"
    r = buscar_regex_ws(patron, p.get("subcarpeta", ""),
                        p.get("extensiones", ""))
    if not r.get("ok"):
        return f"ERROR: {r.get('error')}"
    return "\n".join(r["resultados"]) or "Sin símbolos."


def _h_buscar_archivos(p):
    try:
        from services.file_search_engine import (
            FileIndexer, interpretar_consulta, ejecutar_filtro,
            formatear_resultado_legible,
        )
        from utils.workspace import ruta_base
        idx = FileIndexer()
        # El índice del buscador de escritorio puede contener otras ubicaciones.
        idx.reindexar([ruta_base()], persistir=False)
        filtro = interpretar_consulta(p.get("consulta", ""))
        coincidencias = ejecutar_filtro(idx.archivos, filtro)
        return "\n".join(formatear_resultado_legible(a) for a in coincidencias[:20]) \
            or "Sin coincidencias."
    except Exception as e:
        return f"ERROR: {e}"


# --------------------------------------------------------------- ejecución

def _h_verificar(p):
    from model.code_verifier import verificar_codigo
    lenguaje = (p.get("lenguaje") or "python").strip()
    codigo = p.get("codigo", "")
    md = f"```{lenguaje}\n{codigo}\n```"
    resultado = verificar_codigo(md)
    return resultado or "Sin salida del verificador (¿Piston apagado?)."


def _h_ejecutar_python(p):
    return _h_verificar({"lenguaje": "python", "codigo": p.get("codigo", "")})


# --------------------------------------------------------------- memoria / tareas

def _h_memoria_leer(p):
    from model.memory_manager import cargar_memoria
    mem = cargar_memoria()
    clave = (p.get("clave") or "").strip().lower()
    if clave:
        return f"{clave}: {mem.get(clave, '(no guardado)')}"
    if not mem:
        return "Memoria vacía."
    return "\n".join(f"- {k}: {v}" for k, v in mem.items())


def _h_memoria_guardar(p):
    from model.memory_manager import agregar_nota
    agregar_nota(p.get("clave", ""), p.get("valor", ""))
    return f"OK guardé {p.get('clave')}."


def _h_tarea_crear(p):
    from model.task_manager import agregar_tarea
    import time
    ts = p.get("timestamp")
    try:
        ts = float(ts) if ts else time.time() + 3600
    except (TypeError, ValueError):
        ts = time.time() + 3600
    agregar_tarea(p.get("descripcion", ""), ts)
    return f"OK tarea creada: {p.get('descripcion')}"


def _h_tarea_listar(p):
    from model.task_manager import formatear_pendientes_texto
    return formatear_pendientes_texto() or "Sin tareas pendientes."


# --------------------------------------------------------------- sistema / web

def _h_hora(p):
    from datetime import datetime
    return datetime.now().strftime("%I:%M %p")


def _h_clima(p):
    from utils.system_tools import obtener_clima_actual
    return obtener_clima_actual() or "No pude obtener el clima."


def _h_buscar_web(p):
    from services.web_search import obtener_contexto_factual, verificar_conexion
    consulta = p.get("consulta", "")
    if not verificar_conexion():
        cached = obtener_contexto_factual(consulta) or ""
        if cached:
            return (f"(SIN INTERNET: dato de la cache local, puede estar "
                    f"desactualizado)\n{cached}")
        return ("SIN INTERNET: no pude buscar. Trabaja con tu conocimiento "
                "local y con las notas del proyecto (notas_leer); no inventes "
                "datos que no puedas verificar.")
    return obtener_contexto_factual(consulta) or "Sin resultados."


def _h_leer_web(p):
    from services.web_search import _extraer_texto_pagina_con_titulo
    url = (p.get("url") or "").strip()
    if not url:
        return "ERROR: falta 'url'."
    titulo, texto = _extraer_texto_pagina_con_titulo(url)
    if not texto:
        return f"ERROR: no pude extraer texto de {url}"
    return (f"{titulo}\n\n{texto}" if titulo else texto)[:20000]


def _h_buscar_imagenes(p):
    """Busca imágenes de referencia en internet y las analiza con visión.

    Sirve para que el agente tenga una REFERENCIA visual real (estilo, paleta,
    composición) antes de diseñar algo bonito. Descarga a cache/referencias/.
    """
    from services import image_search
    consulta = (p.get("consulta") or p.get("query")
                or p.get("busqueda") or "").strip()
    if not consulta:
        return ("ERROR: falta 'consulta' (qué quieres buscar, ej. 'chica "
                "anime corriendo neón').")
    try:
        cantidad = int(p.get("cantidad") or 6)
    except (TypeError, ValueError):
        cantidad = 6
    resultados = image_search.buscar_imagenes(consulta, cantidad)
    if not resultados:
        return ("No pude descargar imágenes de referencia (sin internet o "
                "proveedor bloqueado). Sigue con tu conocimiento y la "
                "biblioteca de técnicas.")
    lineas = [f"Imágenes de referencia descargadas en cache/referencias/ "
              f"(búscalas por nombre):"]
    analizar = min(3, len(resultados))
    for i, it in enumerate(resultados):
        lineas.append(f"- {it['rel']}")
        if i < analizar:
            try:
                from services.image_vision import (analizar_con_pregunta,
                                                   PROMPT_ARTE)
                desc = analizar_con_pregunta(it["ruta"], PROMPT_ARTE)
                if desc:
                    lineas.append("  estilo: " + str(desc)[:400])
            except Exception as e:
                print(f"[IMG] análisis de referencia falló: {e}")
    lineas.append("Úsalas como GUÍA de arte (paleta, formas, composición, "
                  "iluminación) para lo que construyas.")
    return "\n".join(lineas)


# ------------------------------------------------------------------- plan

def _h_plan(p):
    # El plan real lo mantiene el bucle (y lo persiste en cache/plan.json);
    # este handler solo devuelve el texto pedido.
    items = p.get("items") or p.get("pasos") or ""
    if isinstance(items, str):
        items = [t for t in items.replace(";", "\n").split("\n") if t.strip()]
    return "Plan propuesto:\n" + "\n".join(f"- {i}" for i in items)


def _h_plan_marcar(p):
    return f"OK marco como hecho: {p.get('texto', '')}"


def _h_plan_eliminar(p):
    return "OK plan eliminado."


def _h_plan_leer(p):
    from services.tools import cache_proyecto
    plan = cache_proyecto.cargar_plan_dict()
    if not plan or not plan.get("items"):
        return "No hay ningún plan guardado en cache/plan.json."
    lineas = [f"[{'x' if it.get('hecho') else ' '}] {it.get('texto', '')}"
              for it in plan["items"]]
    return "Plan guardado:\n" + "\n".join(lineas)


# ------------------------------------------------- notas del proyecto (cache)

def _h_notas_guardar(p):
    from services.tools import cache_proyecto
    clave = (p.get("clave") or "").strip()
    valor = p.get("valor") or p.get("contenido") or p.get("texto") or ""
    if not clave or not str(valor).strip():
        return "ERROR: faltan 'clave' o 'valor'."
    if cache_proyecto.guardar_nota(clave, valor):
        return f"OK nota guardada en cache/notas.json: {clave}"
    return "ERROR: no pude guardar la nota."


def _h_notas_leer(p):
    from services.tools import cache_proyecto
    clave = (p.get("clave") or "").strip()
    if clave:
        entrada = cache_proyecto.leer_nota(clave)
        if not entrada:
            return f"No hay notas con la clave '{clave}'."
        return f"{clave}: {entrada.get('valor', '')}"
    notas = cache_proyecto.cargar_notas()
    if not notas:
        return "No hay notas del proyecto todavía (cache/notas.json vacío)."
    lineas = [f"- {k}: {str(v.get('valor', ''))[:200]}" for k, v in notas.items()]
    return "\n".join(lineas)


def _h_sql_ejecutar(p):
    """SQL REAL (SQLite) dentro de la carpeta de trabajo.

    Todoterreno para proyectos con datos: crea el .db (y su subcarpeta),
    ejecuta DDL/DML por lotes y devuelve filas para SELECT. Enjaulado por
    resolver_seguro: nunca toca nada fuera del workspace.
    """
    import re as _re
    import sqlite3
    from utils.workspace import resolver_seguro
    base = str(p.get("base") or p.get("nombre") or p.get("archivo")
               or "datos.db").strip()
    sql = str(p.get("sql") or p.get("sentencia") or p.get("consulta") or "")
    if not sql.strip():
        return "ERROR: falta el parámetro 'sql' con las sentencias."
    if not base.lower().endswith((".db", ".sqlite", ".sqlite3")):
        base += ".db"
    ruta, _base_ws = resolver_seguro(base)
    if not ruta:
        return f"ERROR: '{base}' queda fuera de la carpeta de trabajo."
    try:
        carpeta = os.path.dirname(ruta)
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
        from services.run_context import comprobar, cancelado
        comprobar()
        con = sqlite3.connect(ruta, timeout=10)
        con.set_progress_handler(lambda: 1 if cancelado() else 0, 1000)
        try:
            cur = con.cursor()
            if _re.match(r"^\s*(select|with|pragma)\b", sql, _re.IGNORECASE):
                cur.execute(sql)
                filas = cur.fetchmany(50)
                cols = [d[0] for d in (cur.description or [])]
                lineas = [" | ".join(str(c) for c in cols)] if cols else []
                lineas += [" | ".join("" if v is None else str(v)
                                      for v in fila) for fila in filas]
                salida = "\n".join(lineas) if lineas else "(consulta sin filas)"
                return (f"OK consulta en {base} ({len(filas)} filas):\n"
                        + salida[:2500])
            comprobar()
            cur.executescript(sql)
            comprobar()
            con.commit()
            afectadas = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            return (f"OK SQL ejecutado en {base}"
                    + (f" ({afectadas} filas afectadas)" if afectadas else ""))
        finally:
            con.close()
    except sqlite3.Error as e:
        return f"ERROR SQL en {base}: {e}"
    except OSError as e:
        return f"ERROR: no pude abrir {base}: {e}"


def _h_procesos(p):
    """Lista los procesos abiertos (solo lectura): PID, RAM, CPU."""
    import psutil
    filtro = str(p.get("filtro") or p.get("nombre") or "").strip().lower()
    try:
        limite = max(1, min(int(p.get("limite") or 25), 100))
    except (TypeError, ValueError):
        limite = 25
    filas = []
    for proc in psutil.process_iter(["pid", "name", "memory_info",
                                     "cpu_percent"]):
        try:
            info = proc.info
            nombre = str(info.get("name") or "")
            if filtro and filtro not in nombre.lower():
                continue
            mem_info = info.get("memory_info")
            mem_mb = (mem_info.rss // (1024 * 1024)) if mem_info else 0
            filas.append((mem_mb, info.get("pid"), nombre,
                          float(info.get("cpu_percent") or 0.0)))
        except (psutil.NoSuchProcess, psutil.AccessDenied,
                psutil.ZombieProcess):
            continue
    if not filas:
        return ("No encontré procesos abiertos"
                + (f" que coincidan con '{filtro}'." if filtro else "."))
    filas.sort(reverse=True)
    lineas = [f"{pid:>7} | {mem:>6} MB | {cpu:>5.1f}% | {nom}"
              for mem, pid, nom, cpu in filas[:limite]]
    encabezado = (f"Procesos abiertos ({len(filas)} en total"
                  + (f" con '{filtro}'" if filtro else "")
                  + f", top {min(limite, len(filas))} por RAM):")
    return encabezado + "\n" + "\n".join(lineas)


def _h_info_sistema(p):
    """Estado del equipo: SO, CPU, RAM, disco, batería (solo lectura)."""
    import platform
    import psutil
    try:
        cpu_pct = psutil.cpu_percent(interval=0.3)
    except Exception:
        cpu_pct = 0.0
    vm = psutil.virtual_memory()
    try:
        raiz = os.path.abspath(os.sep)
        du = psutil.disk_usage(raiz)
        disco = (f"\nDisco ({raiz}): {du.used // 2**30} GB usados de "
                 f"{du.total // 2**30} GB ({du.percent}%)")
    except Exception:
        disco = ""
    bateria = ""
    try:
        b = psutil.sensors_battery()
        if b is not None:
            estado = "cargando" if b.power_plugged else "en uso"
            bateria = f"\nBatería: {b.percent:.0f}% ({estado})"
    except Exception:
        pass
    return (f"SO: {platform.system()} {platform.release()} "
            f"({platform.machine()})\n"
            f"CPU: {cpu_pct}% en uso ({psutil.cpu_count(logical=True)} hilos)\n"
            f"RAM: {vm.used // 2**20} MB de {vm.total // 2**20} MB "
            f"({vm.percent}%)" + disco + bateria)


def _h_finalizar_proceso(p):
    """Cierra un proceso por PID o nombre (destructivo → confirma la UI)."""
    import psutil
    pid = p.get("pid")
    nombre = str(p.get("nombre") or "").strip()
    objetivos = []
    try:
        if pid:
            objetivos.append(psutil.Process(int(pid)))
        elif nombre:
            bajo = nombre.lower()
            if not bajo.endswith(".exe"):
                bajo_con = bajo + ".exe"
            else:
                bajo_con = bajo
            for proc in psutil.process_iter(["pid", "name"]):
                n = str((proc.info or {}).get("name") or "").lower()
                if n == bajo or n == bajo_con:
                    objetivos.append(proc)
                if len(objetivos) >= 10:
                    break
    except (ValueError, TypeError):
        return "ERROR: 'pid' debe ser un número."
    except psutil.NoSuchProcess:
        return f"ERROR: no existe el proceso {pid}."
    if not objetivos:
        return ("ERROR: indícame el 'pid' o el 'nombre' exacto del proceso "
                "(usa primero la tool procesos para verlo).")
    try:
        propio = psutil.Process()
        protegidos = {propio.pid} | {p.pid for p in propio.parents()}
    except Exception:
        protegidos = {os.getpid()}
    objetivos = [p for p in objetivos if p.pid not in protegidos]
    if not objetivos:
        return ("ERROR: el objetivo incluye el proceso del propio agente; "
                "usa el PID exacto del programa que quieres cerrar.")
    cerrados = []
    for proc in objetivos:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except psutil.TimeoutExpired:
                proc.kill()
            cerrados.append(str(proc.pid))
        except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
            return f"ERROR: no pude cerrar el proceso {proc.pid}: {e}"
    return f"OK proceso(s) finalizado(s): {', '.join(cerrados)}"


def _h_capturar_pagina(p):
    """Captura REAL de un HTML del workspace (navegador headless) + visión.

    El modelo puede verse a sí mismo: reproducir un flujo con acciones
    genéricas del DOM (click/fill/wait) y recibir qué se ve en la captura.
    """
    from services.tools import verificador_visual as vv
    from services.tools.protocolo import parsear_acciones
    archivo = str(p.get("archivo") or p.get("nombre") or "").strip()
    if not archivo:
        return "ERROR: falta 'archivo' (el HTML a capturar, ej: index.html)."
    acciones, error_acciones = parsear_acciones(p.get("acciones"))
    if error_acciones:
        return ("ERROR: " + error_acciones + ". Ejemplo: "
                "[{\"click\": \"#pestana\"}, {\"fill\": {\"selector\": "
                "\"#campo\", \"valor\": \"2\"}}, {\"click\": \"#boton\"}]")
    if isinstance(acciones, dict):
        acciones = [acciones]
    pregunta = str(p.get("pregunta") or "").strip()
    if not pregunta:
        pregunta = ("Describe qué se ve en esta captura de pantalla de la "
                    "página: contenido, estado de la UI y cualquier error o "
                    "aviso visible.")
    # Playwright primero: el motor viejo depende de Chrome/Edge y falla con
    # Edge. Si Playwright no está, se usa el driver antiguo como fallback.
    try:
        from services.tools.navegador import _h_ui_web
        salida = _h_ui_web({
            "archivo": archivo,
            "acciones": acciones,
            "pregunta": pregunta,
            "analizar": True,
            "capturas": True,
        })
        if salida and not salida.startswith("ERROR de UI web"):
            return salida
    except Exception as e:
        print(f"[CAPTURA] Playwright no disponible: {e}")
    if not vv.navegador_disponible():
        return ("ERROR: no pude capturar con Playwright y no hay navegador "
                "(Chrome/Edge) para el fallback.")
    capturas = vv.capturar_pagina(archivo, acciones=acciones,
                                  pregunta=pregunta)
    if not capturas:
        return ("ERROR: no pude tomar la captura (revisa que el archivo "
                "exista y tenga HTML válido).")
    lineas = []
    for cap in capturas:
        analisis = cap.get("analisis") or {}
        etiqueta = cap.get("etiqueta") or f"estado {cap.get('estado')}"
        if analisis:
            extra = ""
            if analisis.get("puntaje") is not None:
                extra = f" puntaje={analisis.get('puntaje')}/5"
            lineas.append(
                f"- {etiqueta}: canvas_vacio="
                f"{analisis.get('canvas_vacio')} renderizado="
                f"{analisis.get('renderizado')}{extra} | "
                f"{str(analisis.get('descripcion', ''))[:180]}")
            if analisis.get("criticas"):
                lineas.append("  mejoras de aspecto: "
                              + "; ".join(analisis["criticas"][:3]))
            if analisis.get("zonas_vacias"):
                lineas.append("  zonas vacías: "
                              + "; ".join(analisis["zonas_vacias"][:3]))
            if analisis.get("errores_visibles"):
                lineas.append("  errores visibles: "
                              + "; ".join(analisis["errores_visibles"][:3]))
        else:
            lineas.append(f"- {etiqueta}: captura guardada (sin visión "
                          f"disponible para analizarla)")
    return ("Capturas reales tomadas (guardadas en cache/capturas/):\n"
            + "\n".join(lineas))


def _h_capturar_pantalla(p):
    """Captura de la PANTALLA completa (para apps fuera del navegador)."""
    from services.tools import verificador_visual as vv
    pregunta = str(p.get("pregunta") or p.get("consulta") or "").strip()
    ruta = vv.capturar_pantalla_real()
    if not ruta:
        detalle = getattr(vv, "_ULTIMO_ERROR_CAPTURA", "") or "motivo desconocido"
        return f"ERROR: no pude capturar la pantalla: {detalle}"
    if not pregunta:
        pregunta = ("Describe qué se ve en esta captura de pantalla del "
                    "equipo: ventanas y programas abiertos, contenido, y "
                    "cualquier error o aviso visible.")
    try:
        from services.image_vision import analizar_con_pregunta
        analisis = analizar_con_pregunta(ruta, pregunta)
    except Exception as e:
        analisis = f""
        print(f"[VISUAL] análisis de pantalla falló: {e}")
    ubicacion = ruta
    try:
        from utils.workspace import ruta_base
        ubicacion = os.path.relpath(ruta, ruta_base()).replace("\\", "/")
    except Exception:
        pass
    return (f"Captura de pantalla guardada en {ubicacion}\n"
            f"Análisis: "
            + (analisis[:700] if analisis else "sin visión disponible"))


from services.tools.registro import catalogo_atomico


@catalogo_atomico
def registrar_catalogo():
    """Registra todas las tools (idempotente)."""
    from services.tools import registro
    if registro.obtener("notas_leer"):
        return

    E = {"tipo": "string", "requerido": True}
    O = {"tipo": "string", "requerido": False}
    R = {"tipo": "range", "requerido": False}
    B = {"tipo": "boolean", "requerido": False}

    registrar(Tool("leer", "Lee un archivo de la carpeta de trabajo. Con "
                           "'lineas: A-B' lee un rango; con 'numerado: true' "
                           "devuelve números de línea (útil para editar). "
                           "También acepta rutas absolutas fuera del proyecto "
                           "con autorización del usuario.",
                   _h_leer, {"nombre": E, "lineas": R, "numerado": B},
                   ("read", "ver"), riesgo="auto"))
    registrar(Tool("listar", "Lista archivos/carpetas del workspace. "
                             "También acepta una ruta absoluta fuera del proyecto "
                             "con autorización del usuario.",
                   _h_listar, {"subcarpeta": O}, ("ls", "dir"), riesgo="auto"))
    registrar(Tool("crear", "Crea/guarda un archivo con su contenido completo "
                            "(código, md, txt, pdf). Sobrescribe si ya existe.",
                   _h_crear, {"nombre": E, "contenido": {**E, "permitir_vacio": True}, "sobrescribir": B},
                   ("write", "escribir", "guardar", "save"), riesgo="auto"))
    registrar(Tool("editar", "Reemplaza texto exacto (anterior/nuevo) o un "
                             "rango real de líneas (lineas: inicio-fin + nuevo) en un "
                             "archivo.",
                   _h_editar, {"nombre": E, "lineas": R, "anterior": O,
                               "nuevo": E},
                   ("edit",), riesgo="auto", requiere_uno=("lineas", "anterior")))
    registrar(Tool("agregar", "Agrega contenido al final de un archivo.",
                   _h_agregar, {"nombre": E, "contenido": E}, ("append",),
                   riesgo="auto"))
    registrar(Tool("mover", "Mueve/renombra un archivo dentro del workspace.",
                   _h_mover, {"origen": E, "destino": E},
                   ("renombrar", "rename"), riesgo="auto"))
    registrar(Tool("mkdir", "Crea una carpeta en el workspace.",
                   _h_mkdir, {"nombre": E}, ("crear_carpeta",), riesgo="auto"))
    registrar(Tool("eliminar", "Elimina un archivo del workspace.",
                   _h_eliminar, {"nombre": E}, ("borrar", "delete"),
                   riesgo="confirmar"))

    registrar(Tool("buscar", "Busca un patrón regex en los archivos.",
                   _h_buscar, {"patron": E, "subcarpeta": O, "extensiones": O},
                   ("grep",), riesgo="auto"))
    registrar(Tool("localizar", "Busca archivos por patrón glob.",
                   _h_localizar, {"patron": E, "subcarpeta": O},
                   ("glob", "find"), riesgo="auto"))
    registrar(Tool("simbolos", "Lista def/class/funciones del código.",
                   _h_simbolos, {"subcarpeta": O, "extensiones": O},
                   ("símbolos", "symbols"), riesgo="auto"))
    registrar(Tool("buscar_archivos", "Búsqueda semántica de archivos por nombre/tipo/fecha.",
                   _h_buscar_archivos, {"consulta": E}, (), riesgo="auto"))

    registrar(Tool("verificar", "Compila/ejecuta código con el verificador Piston.",
                   _h_verificar, {"lenguaje": E, "codigo": E}, ("verify",),
                   riesgo="auto"))
    registrar(Tool("ejecutar_python", "Ejecuta un snippet de Python en Piston.",
                   _h_ejecutar_python, {"codigo": E}, ("run_python",),
                   riesgo="auto"))
    from services.tools.ejecutar import _h_ejecutar, _h_procesos_agente
    registrar(Tool("ejecutar",
                   "Ejecuta un comando REAL en la carpeta de trabajo (build, "
                   "tests, instalar, levantar un servidor). 'cwd' debe estar "
                   "dentro del workspace. Usa 'segundo_plano: true' para "
                   "servidores; 'puerto: auto' elige uno libre y 'reusar' "
                   "(por defecto) reutiliza el servidor del mismo proyecto si "
                   "ya está escuchando. 'reiniciar: true' lo reinicia para "
                   "cargar código nuevo. Los procesos se cierran al terminar el turno "
                   "salvo que solicites persistente: true. Usa interprete cmd o powershell. "
                   "La interfaz puede solicitar permiso para la orden exacta.",
                   _h_ejecutar,
                   {"comando": E, "cwd": O, "timeout": O, "segundo_plano": B,
                    "puerto": O, "esperar": O, "entorno": O, "reusar": B,
                    "reiniciar": B, "persistente": B, "interprete": O},
                   ("run", "terminal", "shell", "cmd", "consola", "exec"),
                   riesgo="auto"))
    registrar(Tool("procesos_agente",
                   "Lista los procesos/servidores que el agente dejó en "
                   "segundo plano (PID, comando y log).",
                   _h_procesos_agente, {},
                   ("servidores", "background", "procesos_fondo"),
                   riesgo="auto"))
    from services.tools.entorno import _h_entorno, _h_instalar
    registrar(Tool("entorno",
                   "Detecta el lenguaje, manifiestos, runtimes instalados y "
                   "devuelve la RECETA del proyecto: instalar, compilar, "
                   "probar, ejecutar y si la UI es web/escritorio/CLI. Úsala "
                   "antes de construir o verificar.",
                   _h_entorno, {"proyecto": O, "detallado": B},
                   ("detectar", "receta", "proyecto", "entorno_proyecto"),
                   riesgo="auto"))
    registrar(Tool("instalar",
                   "Instala una dependencia de Python con 'paquete' (por ejemplo pygame) "
                   "en el entorno virtual de 'proyecto'. También acepta 'lenguajes' "
                   "(toolchains) o 'comando' explícito para gestores y manifiestos.",
                   _h_instalar, {"lenguajes": O, "paquete": O, "comando": O, "proyecto": O},
                   ("install", "instalar_toolchain", "dependencias"),
                   riesgo="confirmar"))
    from services.tools.descargas import _h_descargar
    registrar(Tool("descargar",
                   "Descarga una URL HTTP/HTTPS a 'destino', ruta relativa dentro del proyecto. "
                   "Sirve para recursos, modelos, datos, archivos ZIP o ruedas Python. "
                   "Opcional: sha256 esperado, timeout en segundos y reemplazar.",
                   _h_descargar, {"url": E, "destino": E, "sha256": O,
                                  "timeout": {"tipo": "integer"}, "reemplazar": B},
                   ("download",), riesgo="confirmar"))
    from services.tools.pruebas import _h_probar
    registrar(Tool("probar",
                   "Ejecuta los tests REALES del proyecto (detecta pytest, "
                   "unittest, npm test, dotnet test, go test, cargo test, "
                   "etc.) y devuelve passed/failed y los fallos con su "
                   "archivo. Úsala antes de entregar.",
                   _h_probar, {"comando": O, "cwd": O, "timeout": O},
                   ("test", "tests", "pytest", "run_tests",
                    "verificar_tests"), riesgo="auto"))
    registrar(Tool("sql_ejecutar",
                   "Ejecuta SQL REAL (SQLite) en la carpeta de trabajo: crea "
                   "tablas, inserta y consulta. base: archivo .db (se crea "
                   "solo, puede ir en subcarpeta); sql: sentencias.",
                   _h_sql_ejecutar, {"base": O, "sql": E},
                   ("sql", "ejecutar_sql", "db", "database"), riesgo="auto"))

    registrar(Tool("procesos",
                   "Lista los procesos/programas ABIERTOS del equipo (PID, "
                   "RAM, CPU). filtro: texto para buscar por nombre; "
                   "limite: cuántos mostrar (25 por defecto).",
                   _h_procesos, {"filtro": O, "limite": O},
                   ("tasks", "tasklist", "procesos_abiertos", "ps"),
                   riesgo="auto"))
    registrar(Tool("info_sistema",
                   "Estado del equipo: sistema operativo, CPU, RAM, disco y "
                   "batería.",
                   _h_info_sistema, {}, ("sistema", "sysinfo", "recursos"),
                   riesgo="auto"))
    registrar(Tool("finalizar_proceso",
                   "Cierra un programa/proceso por pid o por nombre exacto "
                   "(pide confirmación al usuario).",
                   _h_finalizar_proceso, {"pid": O, "nombre": O},
                   ("matar_proceso", "kill", "cerrar_proceso"),
                   riesgo="confirmar"))

    registrar(Tool("capturar_pagina",
                   "Toma una CAPTURA REAL de una página del workspace en un "
                   "navegador (headless) y la analiza con visión: detecta "
                   "canvas vacíos, páginas en blanco y errores visibles. "
                   "archivo: HTML; acciones: lista JSON para reproducir un "
                   "flujo, ej: [{\"click\": \"#pestana\"}, {\"fill\": "
                   "{\"selector\": \"#campo\", \"valor\": \"2\"}}, "
                   "{\"click\": \"#boton\"}, {\"wait\": 300}]; pregunta: qué "
                   "quieres comprobar.",
                   _h_capturar_pagina,
                   {"archivo": E, "acciones": O, "pregunta": O},
                   ("screenshot_web", "captura_web", "ver_pagina",
                    "capturar_web"), riesgo="auto"))
    registrar(Tool("capturar_pantalla",
                   "Toma una captura de la PANTALLA completa del equipo y la "
                   "analiza con visión (ver qué programas hay abiertos, "
                   "errores visibles, etc.).",
                   _h_capturar_pantalla, {"pregunta": O},
                   ("screenshot", "captura_pantalla", "ver_pantalla"),
                   riesgo="auto"))
    from services.tools.navegador import _h_ui_web
    registrar(Tool("ui_web",
                   "Prueba una UI web REAL con Playwright: abre la página, "
                   "hace click/rellena/teclea, ejecuta asserts, captura "
                   "errores de consola/red y guarda screenshots. 'acciones' "
                   "es una lista JSON: click, fill, type, press, wait, "
                   "assert_text, assert_visible, assert_value, assert_url, "
                   "assert_no_console_errors. Sin 'acciones' hace un smoke "
                   "test automático de botones y campos.",
                   _h_ui_web,
                   {"archivo": O, "url": O, "acciones": O, "pregunta": O,
                    "navegador": O, "headless": B, "analizar": B},
                   ("playwright", "probar_web", "interactuar_web",
                    "navegar", "ui_web"), riesgo="auto"))
    from services.tools.escritorio import ejecutar_ui
    registrar(Tool("ui_escritorio",
                   "Prueba la app de escritorio del proyecto. comando/cwd abre, "
                   "captura y cierra. Para probar el flujo usa acciones JSON: "
                   "abrir, click (x/y de la captura), press (key/segundos), type, "
                   "wait (segundos), assert_title, assert_text, screenshot, close. "
                   "pregunta analiza la última captura con visión. Requiere permiso.",
                   ejecutar_ui,
                   {"comando": O, "cwd": O, "titulo": O, "sesion": O,
                    "acciones": O, "pregunta": O, "mantener_abierta": B},
                   ("escritorio", "gui", "pyautogui", "pywinauto",
                    "interactuar_escritorio"), riesgo="confirmar"))

    registrar(Tool("memoria_leer", "Lee la memoria del usuario.",
                   _h_memoria_leer, {"clave": O}, (), riesgo="auto"))
    registrar(Tool("memoria_guardar", "Guarda un dato en la memoria.",
                   _h_memoria_guardar, {"clave": E, "valor": E}, ("recordar",),
                   riesgo="auto"))
    registrar(Tool("tarea_crear", "Crea una tarea/recordatorio.",
                   _h_tarea_crear, {"descripcion": E, "timestamp": O}, (),
                   riesgo="auto"))
    registrar(Tool("tarea_listar", "Lista tareas pendientes.",
                   _h_tarea_listar, {}, (), riesgo="auto"))

    registrar(Tool("hora", "Devuelve la hora actual.", _h_hora, {}, (),
                   riesgo="auto"))
    registrar(Tool("clima", "Devuelve el clima actual.", _h_clima, {}, (),
                   riesgo="auto"))
    registrar(Tool("buscar_web", "Busca información en internet.",
                   _h_buscar_web, {"consulta": E}, ("web",), riesgo="auto"))
    registrar(Tool("leer_web", "Lee y extrae el contenido de una URL.",
                   _h_leer_web, {"url": E}, ("web_fetch",), riesgo="auto"))
    registrar(Tool("buscar_imagenes",
                   "Busca imágenes de REFERENCIA en internet y las analiza "
                   "(estilo, paleta, composición). Úsala para ver cómo debe "
                   "verse algo bonito antes de diseñarlo.",
                   _h_buscar_imagenes, {"consulta": E, "cantidad": O},
                   ("imagenes", "referencias", "image_search"),
                   riesgo="auto"))

    registrar(Tool("plan", "Crea/actualiza el plan (checklist). Por defecto "
                           "FUSIONA con el plan existente; usa accion: "
                           "reemplazar para uno nuevo o accion: eliminar para "
                           "borrarlo. Úsala antes de construir y al cambiar "
                           "el plan pedido por el usuario.",
                   _h_plan, {"items": E, "accion": O}, ("todo",),
                   riesgo="auto"))
    registrar(Tool("plan_marcar", "Marca un paso del plan como hecho "
                                  "(hecho: false lo vuelve a pendiente).",
                   _h_plan_marcar, {"texto": E, "hecho": B}, (),
                   riesgo="auto"))
    registrar(Tool("plan_eliminar", "Elimina/borra el plan actual.",
                   _h_plan_eliminar, {},
                   ("borrar_plan", "eliminar_plan", "plan_borrar"),
                   riesgo="auto"))
    registrar(Tool("plan_leer", "Lee el plan guardado en cache/plan.json.",
                   _h_plan_leer, {}, (), riesgo="auto"))

    registrar(Tool("notas_guardar", "Guarda una nota del proyecto en "
                                    "cache/notas.json (memoria de trabajo).",
                   _h_notas_guardar, {"clave": E, "valor": E},
                   ("nota_guardar", "recordar_proyecto"), riesgo="auto"))
    registrar(Tool("notas_leer", "Lee las notas guardadas del proyecto "
                                 "(cache/notas.json).",
                   _h_notas_leer, {"clave": O}, ("nota_leer",), riesgo="auto"))

    # ------------------------------------------- control total del equipo (A)
    from services.tools import control_equipo as ce
    N = {"tipo": "integer", "requerido": False}
    registrar(Tool("volumen",
                   "Controla el volumen del equipo. nivel: 0-100 absoluto; "
                   "delta: cambio (+/-); texto: orden natural ('súbelo un "
                   "poquito', 'ponlo en 20', 'máximo', 'silencia'); "
                   "silenciar: true/false; dispositivo: salida de audio.",
                   ce._h_volumen,
                   {"nivel": N, "delta": N, "texto": O, "silenciar": B,
                    "dispositivo": O},
                   ("volume", "sonido", "audio"), riesgo="auto"))
    registrar(Tool("abrir_carpeta", "Abre una carpeta del equipo en el "
                   "Explorador. ruta: carpeta a abrir.",
                   ce._h_abrir_carpeta, {"ruta": E},
                   ("explorador", "open_folder"), riesgo="auto"))
    registrar(Tool("abrir_programa", "Abre un programa instalado por su "
                   "nombre/alias (config o menú Inicio).",
                   ce._h_abrir_programa, {"nombre": E},
                   ("launch", "ejecutar_programa", "app"), riesgo="auto"))
    registrar(Tool("abrir", "Abre una ruta, archivo, carpeta, programa o URL. "
                   "Si es http(s) lo abre en el navegador; si es ms-settings "
                   "abre esa configuración; si es ruta existente la abre.",
                   ce._h_abrir, {"ruta": O, "url": O, "nombre": O},
                   ("open", "abrir_archivo"), riesgo="auto",
                   requiere_uno=("ruta", "url", "nombre")))
    registrar(Tool("red", "Red del equipo. accion: estado (lista adaptadores), "
                   "config (abre ms-settings), conectar/desconectar "
                   "(adaptador + habilitar, pide permiso).",
                   ce._h_red, {"accion": O, "adaptador": O, "habilitar": B},
                   ("network", "wifi", "internet"), riesgo="auto"))
    registrar(Tool("diagnosticar", "Diagnóstico de solo lectura del equipo. "
                   "tema: ram, disco, procesos, puertos o red.",
                   ce._h_diagnosticar, {"tema": O},
                   ("diagnostico", "diag"), riesgo="auto"))
    registrar(Tool("recordatorio", "Crea un recordatorio/tarea con fecha. "
                   "descripcion: texto; fecha: ISO 8601 futuro (opcional, "
                   "por defecto +1h).",
                   ce._h_recordatorio, {"descripcion": E, "fecha": O},
                   ("reminder", "alarma", "tarea"), riesgo="auto"))
    registrar(Tool("excel", "Crea/lee/modifica archivos .xlsx reales con "
                   "openpyxl. accion: crear (datos: filas JSON), leer, "
                   "hojas, modificar (celda+valor o datos; pide permiso). "
                   "ruta: archivo; hoja: nombre de hoja.",
                   ce._h_excel,
                   {"accion": O, "ruta": E, "hoja": O, "datos": O,
                    "celda": O, "valor": O},
                   ("xlsx", "spreadsheet", "hoja_calculo"), riesgo="auto"))
    registrar(Tool("organizar_archivos",
                   "Organiza archivos de una carpeta con reglas reversibles "
                   "(diario WAL + deshacer). carpeta: objetivo; reglas: JSON "
                   "[{extensiones, contiene, destino}] (por defecto por "
                   "extensión); accion: deshacer revierte la última. Pide permiso.",
                   ce._h_organizar_archivos,
                   {"carpeta": O, "ruta": O, "reglas": O, "recursivo": B,
                    "accion": O, "diario": O},
                   ("organizar", "ordenar", "clasificar"), riesgo="confirmar"))
    registrar(Tool("control_sistema",
                   "Control del sistema. accion: wifi, red, bluetooth, bateria, "
                   "energia, activacion, windowsupdate, pantalla, fondo, apps, "
                   "modo_avion, sonido, dispositivos, fecha, idioma, privacidad, "
                   "cuentas, almacenamiento (abren ms-settings); taskmgr, "
                   "captura, info, procesos; brillo (nivel), apagar, reiniciar, "
                   "suspender, hibernar, bloquear, vaciar_papelera (piden permiso).",
                   ce._h_control_sistema, {"accion": E, "nivel": O},
                   ("sistema", "configuracion", "settings", "windows"),
                   riesgo="auto"))
    registrar(Tool("investigar",
                   "Investiga un tema en internet con navegador real: busca en "
                   "Google/Bing, lee páginas completas y sintetiza con citas. "
                   "consulta: qué investigar; profundidad: completa o rapida.",
                   ce._h_investigar, {"consulta": E, "profundidad": O},
                   ("investigacion", "research", "investiga"), riesgo="auto"))
    registrar(Tool("buscar_archivo",
                   "Busca archivos REALES del equipo por nombre (índice SQLite "
                   "con fallback). consulta: nombre o frase (limpia verbos); "
                   "carpeta: limitar a una carpeta; limite: cuántos; "
                   "refrescar: true reindexa. Reporta rutas encontradas.",
                   ce._h_buscar_archivo,
                   {"consulta": E, "carpeta": O, "limite": N, "refrescar": B},
                   ("buscar_fichero", "find_file", "localizar_archivo",
                    "buscar_archivo_equipo"), riesgo="auto"))
