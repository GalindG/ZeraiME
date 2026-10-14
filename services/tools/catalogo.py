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
    return f"OK {rel}{extra}".strip()


# ----------------------------------------------------------------- archivos

def _h_leer(p):
    from utils.workspace import leer_archivo_ws
    r = leer_archivo_ws(p.get("nombre", ""))
    if not r.get("ok"):
        return f"ERROR: {r.get('error')}"
    texto = r.get("texto", "")
    rango = p.get("lineas")
    if rango:
        try:
            inicio, fin = (rango if isinstance(rango, tuple)
                           else (int(rango), None))
            lineas = texto.splitlines()
            texto = "\n".join(lineas[inicio - 1:fin])
        except Exception:
            pass
    return texto


def _h_listar(p):
    from utils.workspace import listar_ws, formatear_listado
    return formatear_listado(listar_ws(p.get("subcarpeta", "") or ""))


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

    # 3) nombre nuevo: palabras del objetivo ACTUAL (no del de la sesión
    #    vieja, que causaba colisiones) + extensión inferida, y único.
    base = ""
    try:
        from utils.workspace import sugerir_nombre_archivo
        if objetivo:
            base = sugerir_nombre_archivo(f"{objetivo} {ext}")
    except Exception:
        base = ""
    if not base:
        base = "codigo" + (ext or ".txt")
    if ext and not base.lower().endswith(ext):
        base = os.path.splitext(base)[0] + ext
    try:
        return nombre_unico(base)
    except Exception:
        return base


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
    return f"OK {res.get('rel')} (reemplazadas líneas {ini}-{fin})"


def _h_editar(p):
    from utils.workspace import editar_archivo_ws
    nombre = p.get("nombre", "")
    anterior = p.get("anterior", "")
    nuevo = p.get("nuevo", "")
    lineas = p.get("lineas")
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
        if not idx.cargar_cache():
            idx.reindexar([ruta_base()])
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
    return (f"{titulo}\n\n{texto}" if titulo else texto)[:6000]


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


def registrar_catalogo():
    """Registra todas las tools (idempotente)."""
    from services.tools import registro
    if registro.todos():
        return

    E = {"tipo": "string", "requerido": True}
    O = {"tipo": "string", "requerido": False}
    R = {"tipo": "range", "requerido": False}
    B = {"tipo": "boolean", "requerido": False}

    registrar(Tool("leer", "Lee un archivo de la carpeta de trabajo.",
                   _h_leer, {"nombre": E, "lineas": R}, ("read", "ver"),
                   riesgo="auto"))
    registrar(Tool("listar", "Lista archivos/carpetas del workspace.",
                   _h_listar, {"subcarpeta": O}, ("ls", "dir"), riesgo="auto"))
    registrar(Tool("crear", "Crea/guarda un archivo con su contenido completo "
                            "(código, md, txt, pdf). Sobrescribe si ya existe.",
                   _h_crear, {"nombre": E, "contenido": O, "sobrescribir": B},
                   ("write", "escribir", "guardar", "save"), riesgo="auto"))
    registrar(Tool("editar", "Reemplaza texto exacto (anterior/nuevo) o un "
                             "rango de líneas (lineas: 10-20 + nuevo) en un "
                             "archivo.",
                   _h_editar, {"nombre": E, "anterior": O, "nuevo": E,
                               "lineas": R},
                   ("edit",), riesgo="auto"))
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

    registrar(Tool("plan", "Propone/actualiza el plan (checklist) de la tarea. "
                           "Úsala ANTES de empezar a construir.",
                   _h_plan, {"items": E}, ("todo",), riesgo="auto"))
    registrar(Tool("plan_marcar", "Marca un paso del plan como hecho.",
                   _h_plan_marcar, {"texto": E}, (), riesgo="auto"))
    registrar(Tool("plan_leer", "Lee el plan guardado en cache/plan.json.",
                   _h_plan_leer, {}, (), riesgo="auto"))

    registrar(Tool("notas_guardar", "Guarda una nota del proyecto en "
                                    "cache/notas.json (memoria de trabajo).",
                   _h_notas_guardar, {"clave": E, "valor": E},
                   ("nota_guardar", "recordar_proyecto"), riesgo="auto"))
    registrar(Tool("notas_leer", "Lee las notas guardadas del proyecto "
                                 "(cache/notas.json).",
                   _h_notas_leer, {"clave": O}, ("nota_leer",), riesgo="auto"))
