"""Bucle agéntico: planea → razona → usa tools → repite. Scratchpad SEPARADO.

No toca _historial_chat (protege el caché KV de Ollama). El caller pasa un
``generar(mensajes) -> str`` y recibe el texto final + eventos de traza.
Los bloques [TOOL] nunca se muestran en el chat: aquí mismo se limpia la
respuesta final con protocolo.limpiar_bloques.

Asistencia al modelo pequeño (todo desde Python, sin hardcodear la tarea):
  - cache del proyecto en <workspace>/cache/ (plan.json, notas.json, sesion.json)
    cargada al inicio y persistida al avanzar → memoria entre conversaciones
  - guardia de plan: si construye sin haber propuesto plan, se le pide
  - recordatorio de estado cuando se olvida (asistente_local)
  - verificación automática de archivos tocados + feedback del error al modelo
  - eventos diff / archivo para que la UI muestre etapas y entregue archivos
"""

import difflib
import os
import re
import time

from services.tools import (asistente_local, autocorrector, cache_proyecto,
                            permisos, protocolo, registro)
from services.tools.catalogo import registrar_catalogo
from services.tools.plan import Plan
from services.tools.traza import Traza

MAX_PASOS = 14
MAX_RESULTADO_CHARS = 3000

_TOOLS_ESCRITURA = ("crear", "editar", "agregar", "mover", "renombrar", "mkdir")

# Rescate de código: mínimo para considerar que un bloque es "archivo".
_MIN_CHARS_RESCATE = 300
_MIN_LINEAS_RESCATE = 12
_MAX_RESCATES_POR_PASO = 3

_PATRON_CERCA = re.compile(r"```([a-zA-Z0-9_+#-]*)\n?(.*?)```", re.DOTALL)

# Cercas que son explicaciones, no código rescatable.
_LENGUAJES_NO_CODIGO = frozenset((
    "plaintext", "text", "texto", "plain", "md", "markdown", "",
))


def _bloque_es_codigo(lenguaje: str, codigo: str) -> bool:
    if (lenguaje or "").lower() not in _LENGUAJES_NO_CODIGO:
        return True
    # Sin lenguaje declarado: solo rescatar si parece código de verdad
    # (evita guardar explicaciones en prosa del modelo).
    indicadores = ("function ", "def ", "const ", "let ", "var ", "class ",
                   "import ", "<!DOCTYPE", "<html", "print(", "=>",
                   "document.", "for (", "while (", "if (")
    bajo = codigo or ""
    return sum(1 for i in indicadores if i in bajo) >= 2

_LENGUAJE_POR_EXT = {
    ".py": "python", ".java": "java", ".js": "javascript", ".ts": "typescript",
    ".c": "cpp", ".cpp": "cpp", ".cc": "cpp", ".cs": "csharp", ".go": "go",
    ".rs": "rust", ".rb": "ruby", ".php": "php",
}

_EXT_POR_LENGUAJE = {
    "javascript": ".js", "js": ".js", "typescript": ".ts", "ts": ".ts",
    "python": ".py", "py": ".py", "html": ".html", "htm": ".html",
    "css": ".css", "java": ".java", "json": ".json", "sql": ".sql",
    "c": ".c", "cpp": ".cpp", "c++": ".cpp", "csharp": ".cs", "cs": ".cs",
    "go": ".go", "rust": ".rs", "ruby": ".rb", "php": ".php", "xml": ".xml",
    "markdown": ".md", "md": ".md", "texto": ".txt", "text": ".txt",
    "plaintext": ".txt",
}

_SEÑALES_CONSTRUCCION = (
    "crea", "crear", "genera", "generar", "haz", "hacer", "hazme",
    "construye", "construir", "desarrolla", "escribe", "escribir",
    "programa", "implementa", "archivo", "página", "pagina", "web",
    "juego", "código", "codigo", "script", "app", "aplicación", "aplicacion",
    "html", "javascript", "python", "tetris", "edita", "editar", "corrige",
    "modifica", "agrega", "mueve", "proyecto",
)


def _cumple(detener) -> bool:
    try:
        return bool(detener()) if detener else False
    except Exception:
        return False


def _es_tarea_construccion(objetivo: str) -> bool:
    low = (objetivo or "").lower()
    return any(s in low for s in _SEÑALES_CONSTRUCCION)


_CONTRA_NEGATIVA = (
    "SISTEMA: TE EQUIVOCAS. SÍ puedes crear archivos y SÍ puedes escribir "
    "código completo: tienes herramientas REALES que escriben en el disco del "
    "usuario. Está PROHIBIDO decir que no puedes, y también dar solo "
    "esqueletos o ejemplos parciales. Escribe AHORA el código COMPLETO y "
    "funcional en un bloque de herramienta, así:\n"
    "[TOOL]\n"
    "nombre: crear\n"
    "archivo: nombre_del_archivo.ext\n"
    "contenido:\n"
    "...código completo aquí, línea por línea...\n"
    "[/TOOL]\n"
    "Un solo archivo por bloque. Empieza YA por el archivo principal."
)

_MARCAS_NEGATIVA = (
    "como asistente de inteligencia artificial",
    "como inteligencia artificial",
    "como ia, no puedo",
    "no puedo proporcionar archivos",
    "no puedo crear archivos",
    "esqueleto básico", "esqueleto basico",
    "solo puedo proporcionar un esqueleto",
)


def es_negativa_construccion(texto: str) -> bool:
    """Detecta la clásica negativa del modelo pequeño a dar código completo."""
    low = (texto or "").lower()
    if "no puedo" in low or "no soy capaz" in low:
        if any(k in low for k in ("código", "codigo", "archivo", "completo",
                                  "proporcionar", "crear", "escribir")):
            return True
    return any(m in low for m in _MARCAS_NEGATIVA)


def _extraer_rel_de_resultado(res_str: str):
    """De 'OK juego.html (sobrescrito)' extrae 'juego.html' (None si no aplica).

    El handler puede haber reparado un nombre malformado: el nombre REAL es
    el del resultado, no el del parámetro crudo que envió el modelo.
    """
    if not res_str:
        return None
    primera = res_str.split("\n", 1)[0].strip()
    if not primera.upper().startswith("OK"):
        return None
    rel = primera[2:].strip()
    if rel.endswith("(sobrescrito)"):
        rel = rel[:-len("(sobrescrito)")].strip()
    if "\n" in rel or len(rel) > 200 or not rel:
        return None
    return rel


def _verificar_archivo(nombre, tr, paso):
    """Verifica el archivo tocado; devuelve (ok, detalle) o None si no aplica."""
    if not nombre:
        return None
    from utils.workspace import leer_archivo_ws
    r = leer_archivo_ws(nombre)
    if not r.get("ok"):
        return None
    ext = os.path.splitext(nombre)[1].lower()
    lenguaje = _LENGUAJE_POR_EXT.get(ext)
    if not lenguaje:
        return None
    ok, detalle = asistente_local.verificar(lenguaje, r.get("texto", ""))
    tr.verificacion(ok, detalle, paso)
    return ok, detalle


def _leer_texto_ws(nombre):
    try:
        from utils.workspace import leer_archivo_ws
        r = leer_archivo_ws(nombre or "")
        return r.get("texto", "") if r.get("ok") else ""
    except Exception:
        return ""


def _chequear_consistencia_proyecto(archivos: list) -> list:
    """Revisión cruzada genérica HTML↔JS (asistencia al modelo pequeño).

    Detecta errores clásicos que rompen el resultado aunque cada archivo
    "compile" por separado:
      - <script src="x.js"> cuyo archivo no existe
      - getElementById('id') cuyo id no aparece en ningún HTML del proyecto
      - .getContext() sobre un id que en el HTML NO es <canvas> (el clásico
        div en vez de canvas: pantalla negra sin juego)
    Devuelve una lista de problemas en lenguaje claro para reinyectarlos.
    """
    problemas = []
    try:
        htmls, jss = {}, {}
        for nombre in archivos or []:
            nombre = str(nombre)
            ext = os.path.splitext(nombre)[1].lower()
            texto = _leer_texto_ws(nombre)
            if not texto:
                continue
            if ext in (".html", ".htm"):
                htmls[nombre] = texto
            elif ext == ".js":
                jss[nombre] = texto
        if not htmls:
            return problemas

        import re as _re
        todo_html = "\n".join(htmls.values())
        tipos_por_id = {}
        for m in _re.finditer(r"<\s*(\w+)[^>]*\bid\s*=\s*[\"']([^\"']+)[\"']",
                              todo_html, _re.IGNORECASE):
            tipos_por_id.setdefault(m.group(2), m.group(1).lower())

        from utils.workspace import resolver_seguro
        for html_nombre, html_texto in htmls.items():
            for src in _re.findall(r"<script[^>]+src\s*=\s*[\"']([^\"']+)[\"']",
                                   html_texto, _re.IGNORECASE):
                if src.startswith(("http://", "https://", "//")):
                    continue
                ruta, _b = resolver_seguro(src)
                if not ruta or not os.path.exists(ruta):
                    problemas.append(
                        f"{html_nombre} carga <script src=\"{src}\"> pero ese "
                        f"archivo no existe en la carpeta de trabajo.")
                elif src not in jss:
                    # El HTML referencia un JS del proyecto que no se tocó
                    # este turno: también se revisa (el proyecto es uno solo).
                    texto_js = _leer_texto_ws(src)
                    if texto_js:
                        jss[src] = texto_js

        for js_nombre, js_texto in jss.items():
            usa_get_context = ".getContext(" in js_texto
            for m in _re.finditer(
                    r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)", js_texto):
                id_ref = m.group(1)
                if id_ref not in tipos_por_id:
                    problemas.append(
                        f"{js_nombre} usa getElementById('{id_ref}') pero "
                        f"ningún HTML del proyecto tiene id=\"{id_ref}\".")
                elif usa_get_context and tipos_por_id[id_ref] != "canvas":
                    problemas.append(
                        f"{js_nombre} llama getContext() sobre "
                        f"getElementById('{id_ref}'), pero en el HTML ese id "
                        f"es <{tipos_por_id[id_ref]}>. getContext() solo "
                        f"funciona en <canvas id=\"{id_ref}\">: cambia la "
                        f"etiqueta del HTML a <canvas>.")
    except Exception:
        return []
    return problemas[:6]


def _resumen_diff(antes: str, despues: str, max_lineas: int = 12) -> list:
    """Líneas de diff compactas (+/-) para la traza/UI."""
    try:
        diff = difflib.unified_diff(
            (antes or "").splitlines(), (despues or "").splitlines(),
            lineterm="", n=0)
        lineas = [l for l in diff if l[:1] in ("+", "-") and l[:3] not in ("---", "+++")]
        if len(lineas) > max_lineas:
            lineas = lineas[:max_lineas] + [f"… ({len(lineas) - max_lineas} líneas más)"]
        return lineas
    except Exception:
        return []


def _contar_diff(antes: str, despues: str):
    agregadas = eliminadas = 0
    try:
        for l in difflib.unified_diff((antes or "").splitlines(),
                                      (despues or "").splitlines(),
                                      lineterm="", n=0):
            if l.startswith("+") and not l.startswith("+++"):
                agregadas += 1
            elif l.startswith("-") and not l.startswith("---"):
                eliminadas += 1
    except Exception:
        pass
    return agregadas, eliminadas


def _bloques_codigo(texto: str, incluir_incompletos: bool = True) -> list:
    """[(lenguaje, codigo)] de las cercas ``` cerradas (+ bloque incompleto)."""
    bloques = [(m.group(1).strip().lower(), m.group(2).strip("\n"))
               for m in _PATRON_CERCA.finditer(texto or "")]
    if incluir_incompletos:
        try:
            from model.code_editor import extraer_bloque_incompleto
            info = extraer_bloque_incompleto(texto or "")
            if info:
                _antes, lenguaje, codigo, _ = info
                if codigo and codigo.strip():
                    bloques.append(((lenguaje or "").lower(), codigo.strip("\n")))
        except Exception:
            pass
    return bloques


def _nombre_unico(sugerido: str) -> str:
    from services.tools.catalogo import nombre_unico
    return nombre_unico(sugerido)


def _rescatar_codigo(texto: str, objetivo: str, tr, paso: int,
                     contenidos_guardados: list,
                     incluir_incompletos: bool = True) -> list:
    """Guarda por su cuenta el código que el modelo escribió en la respuesta.

    El modelo pequeño suele volcar el código en el chat en vez de usar la
    tool crear (o la usa malformada). Python lo rescata: extrae las cercas
    de código, las guarda en el workspace con nombre sugerido y emite los
    mismos eventos que una tool (diff/archivo/verificación) para que la UI
    muestre etapas y tarjetas de archivo. Devuelve los nombres relativos
    guardados.
    """
    guardados = []
    try:
        from utils.workspace import crear_archivo_ws, sugerir_nombre_archivo
    except Exception:
        return guardados
    bloques = [b for b in _bloques_codigo(texto, incluir_incompletos)
               if _bloque_es_codigo(b[0], b[1])
               and (len(b[1]) >= _MIN_CHARS_RESCATE
                    or b[1].count("\n") + 1 >= _MIN_LINEAS_RESCATE)]
    bloques.sort(key=lambda b: len(b[1]), reverse=True)
    for lenguaje, codigo in bloques[:_MAX_RESCATES_POR_PASO]:
        lineas_codigo = set(codigo.splitlines())
        duplicado = any(
            len(lineas_codigo & set(g.splitlines())) >=
            max(3, int(0.9 * len(lineas_codigo)))
            for g in contenidos_guardados)
        if duplicado:
            continue
        # El lenguaje de la cerca MANDA sobre la extensión: un snippet JS es
        # .js aunque el objetivo diga "juego" (la promoción automática a .html
        # de sugerir_nombre_archivo clasificaba mal los fragmentos).
        ext_forzada = _EXT_POR_LENGUAJE.get((lenguaje or "").lower(), "")
        base = sugerir_nombre_archivo(objetivo) or "archivo.txt"
        if ext_forzada:
            sugerido = os.path.splitext(base)[0] + ext_forzada
        elif (lenguaje in ("html", "htm")
                and not base.lower().endswith((".html", ".htm"))):
            sugerido = os.path.splitext(base)[0] + ".html"
        else:
            sugerido = base
        nombre = _nombre_unico(sugerido)
        res = crear_archivo_ws(nombre, codigo, sobrescribir=False)
        if not res.get("ok"):
            continue
        rel = res.get("rel") or nombre
        guardados.append(rel)
        contenidos_guardados.append(codigo)
        agregadas, _eliminadas = _contar_diff("", codigo)
        tr.tool_inicio("crear", {"nombre": rel,
                                 "contenido": f"<{len(codigo)} caracteres>"}, paso)
        tr.tool_fin("crear", True,
                    f"OK {rel} (guardado automático del código que escribiste)",
                    0.0, paso)
        tr.diff(rel, _resumen_diff("", codigo), paso)
        tr.archivo("crear", rel, agregadas, 0, paso)
        _verificar_archivo(rel, tr, paso)
    return guardados


def _auto_corregir_consistencia(archivos: list, tr, paso) -> list:
    """Correcciones MECÁNICAS HTML↔JS aplicadas por Python directamente.

    El modelo pequeño tarda pasos enteros (minutos) en corregir cosas que son
    deterministas, y a veces ni las corrige. Python las aplica solo:
      - JS llama ``X.getContext(...)`` sobre ``getElementById('id')`` y en el
        HTML ese id es un <div> (u otra etiqueta) → se cambia a <canvas>
        (incluida su etiqueta de cierre).
    Devuelve los nombres de archivo corregidos.
    """
    corregidos = []
    try:
        from utils.workspace import crear_archivo_ws
        htmls, jss = {}, {}
        for nombre in archivos or []:
            nombre = str(nombre)
            ext = os.path.splitext(nombre)[1].lower()
            texto = _leer_texto_ws(nombre)
            if not texto:
                continue
            if ext in (".html", ".htm"):
                htmls[nombre] = texto
            elif ext == ".js":
                jss[nombre] = texto
        # también JS referenciado desde los HTML aunque no se haya tocado
        for html_texto in htmls.values():
            for src in re.findall(r"<script[^>]+src\s*=\s*[\"']([^\"']+)[\"']",
                                  html_texto, re.IGNORECASE):
                if src.startswith(("http://", "https://", "//")) or src in jss:
                    continue
                texto_js = _leer_texto_ws(src)
                if texto_js:
                    jss[src] = texto_js
        if not htmls or not jss:
            return corregidos
        todo_js = "\n".join(jss.values())
        if ".getContext(" not in todo_js:
            return corregidos
        ids_contexto = set(
            re.findall(r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)", todo_js))
        for html_nombre, html_texto in htmls.items():
            nuevo_html = html_texto
            for id_ref in ids_contexto:
                m = re.search(
                    r"<\s*(\w+)((?:[^>]*\bid\s*=\s*[\"']"
                    + re.escape(id_ref) + r"[\"'])[^>]*)>",
                    nuevo_html, re.IGNORECASE)
                if not m:
                    continue
                etiqueta = m.group(1).lower()
                if etiqueta == "canvas":
                    continue
                attrs = m.group(2)
                apertura = f"<canvas{attrs}>"
                nuevo_html = (nuevo_html[:m.start()] + apertura
                              + nuevo_html[m.end():])
                # primera etiqueta de cierre de la etiqueta original → </canvas>
                mc = re.compile(r"</\s*" + etiqueta + r"\s*>",
                                re.IGNORECASE).search(
                                    nuevo_html, m.start() + len(apertura))
                if mc:
                    nuevo_html = (nuevo_html[:mc.start()] + "</canvas>"
                                  + nuevo_html[mc.end():])
            if nuevo_html != html_texto:
                res = crear_archivo_ws(html_nombre, nuevo_html,
                                       sobrescribir=True)
                if res.get("ok"):
                    rel = res.get("rel") or html_nombre
                    corregidos.append(rel)
                    tr.aviso(f"Python corrigió {rel} automáticamente "
                             f"(etiqueta → <canvas> para getContext)", paso)
    except Exception:
        return corregidos
    return corregidos


def _mensaje_correccion_consistencia(problemas: list) -> str:
    lista = "\n".join(f"- {p}" for p in problemas)
    return (
        "REVISIÓN AUTOMÁTICA: los archivos están guardados, pero detecté "
        "problemas de consistencia entre archivos que harían que el proyecto "
        "NO funcione al abrirlo:\n" + lista + "\n"
        "Corrígelos AHORA con la tool editar (texto anterior exacto y texto "
        "nuevo). No reescribas archivos completos si no hace falta. Cuando "
        "estén corregidos, responde al usuario con una confirmación breve, "
        "sin usar herramientas."
    )


def _respuesta_cierre(archivos: list, ultima_respuesta: str) -> str:
    """Respuesta final cuando Python converge el bucle (archivos ya guardados)."""
    limpia = protocolo.limpiar_bloques(ultima_respuesta or "").strip()
    # texto utilizable: prosa real, sin cercas ni restos del protocolo
    palabras = [w for w in re.split(r"\W+", limpia.lower()) if len(w) >= 3]
    util = (bool(palabras) and len(palabras) >= 3
            and "```" not in limpia and len(limpia) <= 600)
    if util:
        return limpia
    if not archivos:
        return ("No logré completar la tarea: me quedé sin avances que "
                "mostrar. ¿La reformulas o la dividimos en pasos más pequeños?")
    nombres = ", ".join(str(a) for a in archivos[:8])
    return (f"Listo. Guardé {nombres} en tu carpeta de trabajo. "
            f"Puedes abrirlos desde las tarjetas del chat.")


def _completar_llamada_con_fences(ll: dict, fences: list, usados: set,
                                   objetivo: str = "", tr=None, paso=None):
    """Autocorrección fuerte de llamadas mal escritas (menos carga al modelo).

    Casos que repara Python solo:
      - crear/agregar SIN contenido: el modelo escribió el código en una
        cerca ``` aparte → se adjunta la cerca siguiente no usada.
      - crear SIN nombre de archivo: se sugiere uno (con continuidad de
        sesión si el contenido se parece al de un archivo del proyecto).
    """
    try:
        canon, _r, _m = autocorrector.resolver_tool(ll.get("nombre", ""))
    except Exception:
        return
    if canon not in ("crear", "agregar"):
        return
    params = ll.setdefault("params", {})
    claves_contenido = ("contenido", "codigo", "código", "texto", "content",
                        "code", "cuerpo", "body")
    claves_nombre = ("nombre", "archivo", "file", "ruta", "path", "filename",
                     "fichero")
    tiene_contenido = any(str(params.get(k) or "").strip()
                          for k in claves_contenido)
    if not tiene_contenido:
        disponibles = [c for c in fences if c not in usados]
        if disponibles:
            codigo = disponibles[0]
            usados.add(codigo)
            params["contenido"] = codigo
            if tr:
                tr.contexto(f"Python adjuntó el bloque de código de la "
                            f"respuesta a '{canon}' (autocorrección)", paso)
    if canon == "crear" and not any(str(params.get(k) or "").strip()
                                    for k in claves_nombre):
        try:
            from services.tools.catalogo import _reparar_nombre_archivo
            sugerido = _reparar_nombre_archivo(
                "", str(params.get("contenido") or ""), objetivo)
            if sugerido:
                params["nombre"] = sugerido
                if tr:
                    tr.contexto(f"Python sugirió el nombre '{sugerido}' "
                                f"(autocorrección)", paso)
        except Exception:
            pass


_STOP_SEGUIMIENTO = frozenset((
    "una", "uno", "unos", "unas", "los", "las", "del", "que", "con", "por",
    "para", "ese", "esa", "esto", "esta", "este", "mio", "mia", "tus", "sus",
    "hazme", "haz", "crea", "crear", "creame", "dame", "quiero", "agrega",
    "agregar", "edita", "editar", "modifica", "modificar", "cambia",
    "cambiar", "pon", "poner", "quita", "quitar", "mejora", "mejorar",
    "corrige", "corregir", "arregla", "arreglar", "actualiza", "actualizar",
    "genera", "generar", "escribe", "escribir", "hacer", "hiciste",
    "necesito", "cada", "lineas", "sistema", "boton", "tecla", "puedes",
    "quieres", "nuevo", "nueva", "favor", "agregale", "anade", "tener",
))

# Un follow-up exige verbo de edición O referencia explícita al proyecto;
# si no, "hazme un juego de snake" parecería continuación del tetris anterior.
_VERBOS_EDICION_SEGUIMIENTO = (
    "agrega", "agregale", "agrégale", "añade", "anade", "edita", "modifica",
    "cambia", "quita", "ponle", "mejora", "corrige", "arregla", "actualiza",
    "agregar", "editar", "modificar", "cambiar", "quitar", "poner",
    "mejorar", "corregir", "arreglar", "actualizar", "completa", "termina",
    "continua", "continúa", "sigue ",
)

_REFERENCIAS_PROYECTO = (
    "hiciste", "creaste", "generaste", "anterior", "existentes", "existente",
    "que hice", "que hicimos", "del proyecto", "al proyecto", "el juego que",
    "mi juego", "mismo juego",
)


def _palabras_significativas(texto: str) -> set:
    return {w for w in re.findall(r"[a-záéíóúñ]{4,}", (texto or "").lower())
            if w not in _STOP_SEGUIMIENTO}


def _es_seguimiento_de(objetivo: str, sesion: dict) -> bool:
    """True si la petición actual edita el proyecto de la sesión previa."""
    low = (objetivo or "").lower()
    es_edicion = (any(v in low for v in _VERBOS_EDICION_SEGUIMIENTO)
                  or any(r in low for r in _REFERENCIAS_PROYECTO))
    if not es_edicion:
        return False
    palabras = _palabras_significativas(objetivo)
    if not palabras:
        return False
    previas = _palabras_significativas(sesion.get("objetivo") or "")
    for arch in sesion.get("archivos") or []:
        nombre = os.path.splitext(str(arch))[0]
        nombre = re.sub(r"[_./\\\-]+", " ", nombre)
        previas |= _palabras_significativas(nombre)
    return bool(palabras & previas)


def _inyeccion_archivos_proyecto(archivos: list, max_por_archivo: int = 2500,
                                 max_total: int = 6000) -> str:
    """Contenido actual de los archivos del proyecto, con líneas numeradas.

    Los números de línea permiten que el modelo edite con
    ``[TOOL: editar | archivo: X | lineas: 10-20 | nuevo: ...]`` sin tener
    que citar texto exacto (mucho más fácil para un modelo pequeño).
    """
    partes = []
    total = 0
    for nombre in archivos[:4]:
        texto = _leer_texto_ws(str(nombre))
        if not texto:
            continue
        lineas = texto.splitlines()
        if len(texto) > max_por_archivo:
            # conservar cabeza y cola (los edits típicos están en ambos extremos)
            cabeza = lineas[:max(10, len(lineas) // 2)]
            cola = lineas[-max(10, len(lineas) // 4):]
            numeradas = [(i + 1, l) for i, l in enumerate(cabeza)]
            numeradas.append((-1, "[...líneas intermedias omitidas; usa leer "
                                   "para verlas...]"))
            numeradas += [(len(lineas) - len(cola) + k + 1, l)
                          for k, l in enumerate(cola)]
        else:
            numeradas = list(enumerate(lineas, start=1))
        fragmento = "\n".join(
            (f"{n:4d}| {l}" if n > 0 else f"     {l}") for n, l in numeradas)
        if total + len(fragmento) > max_total:
            break
        total += len(fragmento)
        partes.append(f"--- {nombre} (contenido ACTUAL, líneas numeradas) ---\n"
                      f"{fragmento}")
    if not partes:
        return ""
    return ("ARCHIVOS DEL PROYECTO EN TU CARPETA DE TRABAJO. La petición del "
            "usuario es sobre ESTOS archivos: modifícalos con la tool editar. "
            "Dos formas de editar:\n"
            "  a) POR LÍNEAS (preferida): [TOOL: editar | archivo: juego.js | "
            "lineas: 45-50 | nuevo: ...] usando los números de la izquierda "
            "(NO incluyas los números ni la barra en el texto nuevo).\n"
            "  b) Por texto exacto: anterior: ... | nuevo: ...\n"
            "NO crees archivos nuevos para lo mismo.\n\n"
            + "\n\n".join(partes))


_CLAVES_ARCHIVO_PARAM = ("nombre", "archivo", "file", "ruta", "path",
                         "filename", "fichero")


def _fusionar_editar_complementarias(llamadas: list) -> list:
    """Fusiona pares de llamadas `editar` que se complementan.

    El modelo pequeño a veces parte un editar en DOS llamadas (una con
    'anterior' y otra con 'nuevo', típicamente del mismo archivo). Python las
    recombina en una sola llamada válida en vez de gastar pasos en errores.
    """
    if len(llamadas) < 2:
        return llamadas
    fusionadas = []
    usado = [False] * len(llamadas)

    def _canon(ll):
        try:
            canon, _r, _m = autocorrector.resolver_tool(ll.get("nombre", ""))
            return canon
        except Exception:
            return None

    def _arch(params):
        for k in _CLAVES_ARCHIVO_PARAM:
            v = str(params.get(k) or "").strip()
            if v:
                return v.lower()
        return ""

    for i, ll in enumerate(llamadas):
        if usado[i]:
            continue
        usado[i] = True
        if _canon(ll) != "editar":
            fusionadas.append(ll)
            continue
        params_i = dict(ll.get("params") or {})
        tiene_anterior = bool(str(params_i.get("anterior") or "").strip())
        tiene_nuevo = bool(str(params_i.get("nuevo") or "").strip())
        if tiene_anterior and tiene_nuevo:
            fusionadas.append(ll)
            continue
        fusion = None
        for j in range(i + 1, len(llamadas)):
            if usado[j] or _canon(llamadas[j]) != "editar":
                continue
            params_j = dict(llamadas[j].get("params") or {})
            arch_i, arch_j = _arch(params_i), _arch(params_j)
            if arch_i and arch_j and arch_i != arch_j:
                continue
            j_anterior = bool(str(params_j.get("anterior") or "").strip())
            j_nuevo = bool(str(params_j.get("nuevo") or "").strip())
            complementaria = ((tiene_anterior and j_nuevo and not j_anterior)
                              or (tiene_nuevo and j_anterior and not j_nuevo))
            if complementaria:
                merged = dict(params_i)
                for k, v in params_j.items():
                    if not str(merged.get(k) or "").strip():
                        merged[k] = v
                fusion = {"nombre": ll.get("nombre"), "params": merged,
                          "crudo": (ll.get("crudo", "")
                                    + llamadas[j].get("crudo", ""))}
                usado[j] = True
                break
        fusionadas.append(fusion or ll)
    return fusionadas


def ejecutar_tarea(mensajes: list, generar, *, emitir=None, max_pasos: int = MAX_PASOS,
                   debe_detenerse=None, pedir_permiso=None, plan: Plan = None,
                   objetivo: str = "") -> dict:
    """Ejecuta el bucle. Devuelve {respuesta, pasos, plan, eventos, agotado, archivos}."""
    registrar_catalogo()
    tr = Traza(emitir=emitir)

    # Plan: el que traiga el caller > el persistido en cache/plan.json > vacío.
    if plan is None:
        plan_cache = cache_proyecto.cargar_plan_dict()
        pendientes = [it for it in (plan_cache or {}).get("items", [])
                      if not it.get("hecho")]
        plan = Plan.from_dict(plan_cache) if pendientes else Plan()
    p = plan

    scratch = list(mensajes)

    # Memoria del proyecto (cache/): se reinyecta al inicio para que el modelo
    # retome el proyecto donde lo dejó.
    resumen_cache = cache_proyecto.resumen_para_prompt()
    if resumen_cache:
        scratch.append({"role": "system",
                        "content": ("MEMORIA DEL PROYECTO (carpeta cache/ del "
                                    "workspace). Úsala para retomar el trabajo:\n"
                                    + resumen_cache)})
        tr.contexto("cache del proyecto cargada", 0)

    # Follow-up sobre el proyecto existente: se inyecta el contenido ACTUAL de
    # sus archivos para que el modelo edite sin ir a ciegas (menos pasos, menos
    # errores) y no se le exige plan nuevo (es una modificación, no una obra).
    es_seguimiento = False
    try:
        sesion_previa = cache_proyecto.cargar_sesion() or {}
    except Exception:
        sesion_previa = {}
    if sesion_previa.get("archivos") and _es_seguimiento_de(objetivo,
                                                             sesion_previa):
        es_seguimiento = True
        inyeccion = _inyeccion_archivos_proyecto(sesion_previa["archivos"])
        if inyeccion:
            scratch.append({"role": "system", "content": inyeccion})
            tr.contexto("Archivos del proyecto inyectados (edición directa)", 0)

    es_construccion = _es_tarea_construccion(objetivo)
    ultima_respuesta = ""
    archivos_tocados = []
    contenidos_guardados = []
    ultimo_resultado = ""
    ultima_tool = None
    repetidas = 0
    rechazos = 0
    correcciones_consistencia = 0
    pidio_plan = bool(p.items)
    ultimo_paso_con_progreso = 0
    convergido = False
    paso_actual = 0

    for paso in range(1, max_pasos + 1):
        if _cumple(debe_detenerse):
            break
        paso_actual = paso
        tr.iteracion(paso, f"Paso {paso} de {max_pasos}", paso)

        # Asistencia al local: reinyectar estado si se está olvidando (🧭).
        if paso > 1:
            pendientes_n = sum(1 for it in p.items if not it["hecho"])
            if asistente_local.necesita_recordatorio(
                    len(scratch), sum(len(str(m.get("content", ""))) for m in scratch),
                    repetidas, pendientes_n):
                recordatorio = asistente_local.construir_recordatorio(
                    objetivo, p.texto(), archivos_tocados, ultimo_resultado)
                scratch.append({"role": "system", "content": recordatorio})
                tr.contexto(recordatorio, paso)

        try:
            texto = generar(scratch) or ""
        except Exception as e:
            tr.pensamiento(f"Error generando: {e}", paso)
            break
        ultima_respuesta = texto

        limpio = protocolo.limpiar_bloques(texto).strip()
        tr.pensamiento(limpio[:400] or "(sin texto)", paso)

        # Contra-argumento a la negativa del modelo pequeño ("no puedo dar
        # código completo..."): se le corrige hasta 2 veces antes de rendirse.
        if (es_construccion and rechazos < 2 and not archivos_tocados
                and es_negativa_construccion(limpio)):
            rechazos += 1
            tr.aviso(f"El modelo se negó a construir; corrigiéndolo (intento {rechazos}/2)")
            scratch.append({"role": "assistant", "content": texto})
            scratch.append({"role": "system", "content": _CONTRA_NEGATIVA})
            continue

        llamadas = protocolo.extraer_llamadas(texto)
        if not llamadas:
            # ÚLTIMA RED: construcción sin archivos y sin tools → rescata el
            # código completo (cercas cerradas) que haya escrito en la respuesta.
            if es_construccion and not archivos_tocados:
                rescatados = _rescatar_codigo(texto, objetivo, tr, paso,
                                              contenidos_guardados,
                                              incluir_incompletos=False)
                if rescatados:
                    archivos_tocados.extend(rescatados)
                    texto = _respuesta_cierre(archivos_tocados, "")
            # Revisión cruzada HTML↔JS: primero Python aplica correcciones
            # mecánicas (inmediatas, sin gastar generación); solo lo que no
            # pueda arreglar solo se le consulta al modelo.
            if (es_construccion and archivos_tocados
                    and not _cumple(debe_detenerse)):
                problemas = _chequear_consistencia_proyecto(archivos_tocados)
                if problemas:
                    corregidos = _auto_corregir_consistencia(
                        archivos_tocados, tr, paso)
                    if corregidos:
                        problemas = _chequear_consistencia_proyecto(
                            archivos_tocados)
                        if not problemas:
                            tr.verificacion(
                                True, "Python corrigió la consistencia "
                                "HTML-JS: " + ", ".join(corregidos), paso)
                if problemas and correcciones_consistencia < 2:
                    correcciones_consistencia += 1
                    tr.verificacion(False, " ".join(problemas)[:280], paso)
                    scratch.append({"role": "assistant", "content": texto})
                    scratch.append({
                        "role": "system",
                        "content": _mensaje_correccion_consistencia(problemas)})
                    continue
            tr.fin(texto, paso)
            cache_proyecto.guardar_sesion({
                "objetivo": objetivo,
                "archivos": archivos_tocados,
                "plan": p.to_dict(),
                "resumen": protocolo.limpiar_bloques(texto)[:400],
            })
            return {"respuesta": protocolo.limpiar_bloques(texto), "pasos": paso,
                    "plan": p, "eventos": tr.eventos, "agotado": False,
                    "archivos": archivos_tocados}

        resultados = []
        escritura_ok_paso = False
        extras_rescate = []
        # El modelo parte a veces un editar en dos llamadas complementarias:
        # Python las fusiona (menos errores, menos pasos).
        llamadas = _fusionar_editar_complementarias(llamadas)
        # Cercas de código sueltas en la respuesta: se adjuntan a las llamadas
        # crear/agregar que vengan sin contenido (autocorrección, menos carga
        # para el modelo pequeño).
        fences = [codigo for (lang, codigo) in _bloques_codigo(texto)
                  if _bloque_es_codigo(lang, codigo)
                  and (len(codigo) >= _MIN_CHARS_RESCATE
                       or codigo.count("\n") + 1 >= _MIN_LINEAS_RESCATE)]
        fences_usados = set()
        pendientes_antes = sum(1 for it in p.items if not it["hecho"])
        for ll in llamadas:
            if _cumple(debe_detenerse):
                break
            _completar_llamada_con_fences(ll, fences, fences_usados,
                                           objetivo, tr, paso)
            auto = autocorrector.autocorregir(ll)
            if not auto.get("ok"):
                tr.tool_fin(ll.get("nombre", "?"), False, auto.get("error", ""),
                            0.0, paso)
                resultados.append(f"[{ll.get('nombre', '?')}] ERROR: {auto.get('error')}")
                continue

            nombre = auto["nombre"]
            params = auto["params"]
            # El handler de crear puede necesitar el objetivo real para
            # reparar/sugerir nombres de archivo con contexto.
            if nombre in ("crear", "agregar"):
                params.setdefault("_objetivo", objetivo)

            # Guardia anti-trampa: no se marca "crear archivo X" si no existe
            # ningún archivo creado todavía (el modelo pequeño se autoengaña).
            if (nombre == "plan_marcar" and es_construccion
                    and not archivos_tocados):
                texto_item = str(params.get("texto", "")).lower()
                if any(k in texto_item for k in (
                        "crear", "archivo", "guardar", "escribir", "codigo",
                        "código", ".html", ".js", ".py", ".css", ".json")):
                    tr.tool_inicio(nombre, params, paso)
                    tr.tool_fin(nombre, False, "Paso NO marcado: falta evidencia",
                                0.0, paso)
                    resultados.append(
                        "[plan_marcar] ERROR: ese paso NO está hecho: aún no "
                        "has creado ningún archivo. Escribe el código completo "
                        "con [TOOL: crear | archivo: nombre.ext | contenido: ...] "
                        "en formato de bloque; el código que escribas también "
                        "se guarda solo.")
                    continue

            if nombre == ultima_tool:
                repetidas += 1
            else:
                repetidas = 0
                ultima_tool = nombre
            tr.tool_inicio(nombre, params, paso)

            if permisos.tool_requiere_confirmacion(nombre):
                permitido = False
                if pedir_permiso is not None:
                    try:
                        permitido = bool(pedir_permiso(nombre, params))
                    except Exception:
                        permitido = False
                if not permitido:
                    tr.tool_fin(nombre, False, "Permiso denegado por el usuario",
                                0.0, paso)
                    resultados.append(f"[{nombre}] Permiso denegado por el usuario.")
                    continue

            # Contenido anterior (para diff) antes de ejecutar escrituras.
            nombre_archivo = (params.get("nombre") or params.get("destino")
                              or params.get("origen"))
            antes = (_leer_texto_ws(nombre_archivo)
                     if nombre in ("crear", "editar", "agregar") else "")

            tool = registro.obtener(nombre)
            t0 = time.monotonic()
            try:
                res = tool.handler(params) if tool else "ERROR: tool inexistente"
            except Exception as e:
                res = f"ERROR: {e}"
            res_str = str(res)
            ok = not res_str.lstrip().upper().startswith("ERROR")
            tr.tool_fin(nombre, ok, res_str, time.monotonic() - t0, paso)
            ultimo_resultado = res_str[:300]

            if nombre in _TOOLS_ESCRITURA:
                if ok:
                    escritura_ok_paso = True
                # Nombre REAL guardado (el handler pudo reparar un nombre
                # malformado del modelo); nunca registrar el param crudo.
                rel_real = (_extraer_rel_de_resultado(res_str)
                            if ok else None) or (
                                nombre_archivo if ok and nombre_archivo
                                and "\n" not in nombre_archivo
                                and len(nombre_archivo) <= 200 else None)
                if rel_real and rel_real not in archivos_tocados:
                    archivos_tocados.append(rel_real)
                if ok and nombre in ("crear", "editar", "agregar") and rel_real:
                    despues = _leer_texto_ws(rel_real)
                    agregadas, eliminadas = _contar_diff(antes, despues)
                    tr.diff(rel_real, _resumen_diff(antes, despues), paso)
                    tr.archivo(nombre, rel_real, agregadas, eliminadas, paso)
                    if despues:
                        contenidos_guardados.append(despues)
                elif ok and nombre in ("mover", "renombrar", "mkdir") and rel_real:
                    tr.archivo(nombre, rel_real, 0, 0, paso)
                if ok and nombre in ("crear", "editar", "agregar") and rel_real:
                    ver = _verificar_archivo(rel_real, tr, paso)
                    if ver and not ver[0]:
                        # feedback al modelo para que corrija solo
                        resultados.append(
                            f"[verificacion] ERROR en {rel_real}: {ver[1][:300]} "
                            f"— corrígelo con la tool editar.")
                if not ok and nombre in ("crear", "editar", "agregar"):
                    # contenido largo atrapado en params malformados → rescate
                    for v in params.values():
                        if isinstance(v, str) and (len(v) >= _MIN_CHARS_RESCATE
                                                   or v.count("\n") >= _MIN_LINEAS_RESCATE):
                            extras_rescate.append(("", v.strip()))
                            break

            # El plan vive en el bucle (checklist visible + persistido en cache).
            if nombre == "plan":
                items = params.get("items") or params.get("pasos") or ""
                p.crear(items)
                pidio_plan = True
                cache_proyecto.guardar_plan(p)
                tr.plan(p.items, paso)
            elif nombre == "plan_marcar":
                texto_item = str(params.get("texto", "")).strip().lower()
                ya_marcado = bool(texto_item) and any(
                    it["hecho"] and texto_item in it["texto"].lower()
                    for it in p.items)
                if p.marcar(params.get("texto", "")):
                    cache_proyecto.guardar_plan(p)
                tr.plan(p.items, paso)
                if ya_marcado:
                    resultados.append(
                        "[plan_marcar] AVISO: ese paso YA estaba marcado como "
                        "hecho. No repitas marcas: continúa con lo pendiente "
                        "o, si todo está hecho, responde al usuario con un "
                        "resumen breve SIN usar herramientas.")

            resultados.append(f"[{nombre}] {res_str[:MAX_RESULTADO_CHARS]}")

        # RESCATE AUTOMÁTICO DE CÓDIGO: si es construcción y este paso no
        # guardó nada, Python guarda por su cuenta el código que el modelo
        # escribió en la respuesta (el usuario SIEMPRE recibe sus archivos).
        rescatados = []
        if es_construccion and not escritura_ok_paso:
            rescatados = _rescatar_codigo(texto, objetivo, tr, paso,
                                          contenidos_guardados)
            for lenguaje, codigo in extras_rescate[:_MAX_RESCATES_POR_PASO]:
                from utils.workspace import crear_archivo_ws, sugerir_nombre_archivo
                nombre_sugerido = _nombre_unico(
                    sugerir_nombre_archivo(f"{lenguaje} {objetivo} {codigo[:200]}")
                    or "archivo.txt")
                res = crear_archivo_ws(nombre_sugerido, codigo, sobrescribir=False)
                if res.get("ok"):
                    rel = res.get("rel") or nombre_sugerido
                    rescatados.append(rel)
                    contenidos_guardados.append(codigo)
                    if rel not in archivos_tocados:
                        archivos_tocados.append(rel)
                    tr.archivo("crear", rel, codigo.count("\n") + 1, 0, paso)
            for rel in rescatados:
                if rel not in archivos_tocados:
                    archivos_tocados.append(rel)
            if rescatados:
                resultados.append(
                    "[sistema] El código que escribiste se guardó "
                    "automáticamente en: " + ", ".join(rescatados)
                    + ". NO lo vuelvas a escribir. Para cambios usa editar, "
                      "y para terminar responde al usuario sin herramientas.")

        # Guardia de plan: construcción NUEVA sin plan → se le pide. En
        # follow-ups (edición de proyecto existente) no se exige plan nuevo.
        if not pidio_plan and not p.items and es_construccion and not es_seguimiento:
            scratch.append({"role": "system", "content": (
                "ALTO: antes de seguir construyendo, propón el plan de la "
                "tarea con [TOOL: plan | items: paso 1; paso 2; paso 3] "
                "(3-6 pasos cortos). Después ejecuta el primer paso y ve "
                "marcándolo con [TOOL: plan_marcar | texto: paso].")})
            tr.contexto("Se pidió al modelo que planee primero", paso)
            pidio_plan = True  # se pide una sola vez

        # Convergencia: si ya hay archivos y el plan terminó (o no hay
        # progreso), se corta el bucle en vez de quemar otra generación.
        pendientes_despues = sum(1 for it in p.items if not it["hecho"])
        hubo_progreso = (escritura_ok_paso or bool(rescatados)
                         or pendientes_despues < pendientes_antes)
        if hubo_progreso:
            ultimo_paso_con_progreso = paso
        sin_progreso = paso - ultimo_paso_con_progreso
        plan_completo = bool(p.items) and pendientes_despues == 0

        scratch.append({"role": "assistant", "content": texto})
        scratch.append({"role": "tool",
                        "content": "\n".join(resultados) or "(sin resultados)"})

        if archivos_tocados and (plan_completo or sin_progreso >= 2):
            # Antes de cerrar: revisión cruzada HTML↔JS. Python aplica primero
            # sus correcciones mecánicas; solo lo restante se consulta al
            # modelo (máximo 2 veces) para no entregar algo que no funcione.
            if es_construccion and not _cumple(debe_detenerse):
                problemas = _chequear_consistencia_proyecto(archivos_tocados)
                if problemas:
                    corregidos = _auto_corregir_consistencia(
                        archivos_tocados, tr, paso)
                    if corregidos:
                        problemas = _chequear_consistencia_proyecto(
                            archivos_tocados)
                        if not problemas:
                            tr.verificacion(
                                True, "Python corrigió la consistencia "
                                "HTML-JS: " + ", ".join(corregidos), paso)
                if problemas and correcciones_consistencia < 2:
                    correcciones_consistencia += 1
                    tr.verificacion(False, " ".join(problemas)[:280], paso)
                    scratch.append({
                        "role": "system",
                        "content": _mensaje_correccion_consistencia(problemas)})
                    continue
            ultima_respuesta = _respuesta_cierre(archivos_tocados, ultima_respuesta)
            convergido = True
            break
        if sin_progreso >= 3:
            # El modelo gira sin avanzar y no hay archivos: corte por estancamiento.
            ultima_respuesta = _respuesta_cierre(archivos_tocados, ultima_respuesta)
            break

    cache_proyecto.guardar_plan(p)
    cache_proyecto.guardar_sesion({
        "objetivo": objetivo,
        "archivos": archivos_tocados,
        "plan": p.to_dict(),
        "resumen": protocolo.limpiar_bloques(ultima_respuesta)[:400],
        "agotado": not convergido,
    })
    tr.fin(ultima_respuesta, paso_actual)
    return {"respuesta": protocolo.limpiar_bloques(ultima_respuesta),
            "pasos": paso_actual, "plan": p, "eventos": tr.eventos,
            "agotado": not convergido, "archivos": archivos_tocados}
