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
import json
import hashlib
import os
import re
import time

from services.tools import (asistente_local, autocorrector, cache_proyecto,
                            permisos, protocolo, registro)
from services.tools.catalogo import registrar_catalogo
from services.tools.plan import Plan
from services.tools.traza import Traza
from services.generation import ResultadoGeneracion

MAX_PASOS = 14
# Modo API código: el modelo grande sí aprovecha más pasos para leer varios
# archivos, diagnosticar, reescribir y verificar sin quedarse a medias.
MAX_PASOS_API = 200

# --- Presupuesto de asistencia (ÚNICO lugar donde se ajusta) ----------------
# Regla de coste: el hardware mínimo es CPU sin GPU (8-15 t/s); todo gasto
# extra de generación debe poder reducirse automáticamente en equipo lento.
MAX_CANDIDATOS_POR_RONDA = 2      # variantes quirúrgicas probadas por ronda
MAX_RONDAS_CIRUGIA = 2            # rondas de re-muestreo por problema
SEGUNDOS_MAX_POR_RONDA = 240.0    # techo de pared por ronda quirúrgica
SEGUNDOS_PASO_LENTO = 90.0        # generación más larga que esto → señal lenta
MAX_CANDIDATOS_EQUIPO_LENTO = 1   # reducción automática en equipo lento
FALLOS_VERIF_PARA_CEDER = 4       # intentos fallidos del modelo sobre el MISMO
                                  # archivo antes de que Python tome el control

# Puerta visual (capturas reales + visión) en la verificación final. Los
# tests la desactivan porque usa navegador y visión reales.
VISUAL_GATE_ACTIVO = True

# Aprobación humana: en proyectos visuales, antes de entregar se muestra la
# captura al usuario para que APRUEBE o RECHAZE. Si rechaza, el modelo debe
# esforzarse más (detalle/calidad) hasta MAX_RECHAZOS_VISUALES.
VISUAL_APROBACION_ACTIVA = True
MAX_RECHAZOS_VISUALES = 5

_TOOLS_ESCRITURA = ("crear", "editar", "agregar", "mover", "renombrar", "mkdir")

# Herramientas de SOLO LECTURA: si el modelo las repite sin escribir nada, se
# le fuerza a pasar a la acción (el bucle muerto típico del modelo pequeño).
_TOOLS_LECTURA = ("leer", "listar", "buscar", "localizar", "simbolos",
                  "buscar_archivos", "plan_leer", "entorno",
                  "procesos_agente", "ver", "read", "ls", "dir")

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
    # Todoterreno: datos y otros lenguajes (Piston compila/ejecuta los que
    # tenga instalados; el resto cae en verificación estática).
    ".sql": "sql", ".json": "json", ".xml": "xml", ".toml": "toml",
    ".yaml": "yaml", ".yml": "yaml",
    ".kt": "kotlin", ".swift": "swift", ".lua": "lua", ".r": "r",
    ".pl": "perl", ".dart": "dart", ".scala": "scala", ".groovy": "groovy",
    ".hs": "haskell", ".ex": "elixir", ".exs": "elixir", ".clj": "clojure",
    ".sh": "bash", ".ps1": "powershell",
}

_EXT_POR_LENGUAJE = {
    "javascript": ".js", "js": ".js", "typescript": ".ts", "ts": ".ts",
    "python": ".py", "py": ".py", "html": ".html", "htm": ".html",
    "css": ".css", "java": ".java", "json": ".json", "sql": ".sql",
    "c": ".c", "cpp": ".cpp", "c++": ".cpp", "csharp": ".cs", "cs": ".cs",
    "go": ".go", "rust": ".rs", "ruby": ".rb", "php": ".php", "xml": ".xml",
    "markdown": ".md", "md": ".md", "texto": ".txt", "text": ".txt",
    "plaintext": ".txt",
    # Más lenguajes/formatos (para no limitar a "ciertos archivos").
    "jsx": ".jsx", "tsx": ".tsx", "vue": ".vue", "svelte": ".svelte",
    "astro": ".astro", "dart": ".dart", "kotlin": ".kt", "kt": ".kt",
    "swift": ".swift", "scala": ".scala", "groovy": ".groovy",
    "elixir": ".ex", "ex": ".ex", "exs": ".exs", "clojure": ".clj",
    "clj": ".clj", "haskell": ".hs", "hs": ".hs", "elm": ".elm",
    "julia": ".jl", "jl": ".jl", "zig": ".zig", "nim": ".nim",
    "solidity": ".sol", "sol": ".sol", "asm": ".asm", "nasm": ".asm",
    "wat": ".wat", "wgsl": ".wgsl", "glsl": ".glsl", "hlsl": ".hlsl",
    "shader": ".glsl", "cuda": ".cu", "opencl": ".cl", "arduino": ".ino",
    "processing": ".pde", "graphql": ".graphql", "gql": ".graphql",
    "proto": ".proto", "protobuf": ".proto", "toml": ".toml",
    "yaml": ".yml", "yml": ".yml", "ini": ".ini", "scss": ".scss",
    "sass": ".sass", "less": ".less", "styl": ".styl", "dockerfile": ".dockerfile",
    "makefile": ".mk", "cmake": ".cmake", "gradle": ".gradle",
    "objective-c": ".m", "objc": ".m", "matlab": ".m", "octave": ".m",
    "fortran": ".f90", "pascal": ".pas", "delphi": ".pas", "vb": ".vb",
    "vbnet": ".vb", "fsharp": ".fs", "fs": ".fs", "ocaml": ".ml",
    "ml": ".ml", "reason": ".re", "rescript": ".res", "crystal": ".cr",
    "racket": ".rkt", "scheme": ".scm", "lisp": ".lisp", "prolog": ".pl",
    "perl": ".pl", "pl": ".pl", "tcl": ".tcl", "awk": ".awk",
    "vhdl": ".vhd", "verilog": ".v", "systemverilog": ".sv",
    "purescript": ".purs", "raku": ".raku", "cobol": ".cob",
}


def _extension_desde_lenguaje(lenguaje: str) -> str:
    """Extensión para un lenguaje de cerca; usa el propio nombre si es plausible.

    Evita que un lenguaje fuera del mapa (vue, glsl, dart, etc.) se guarde como
    .txt: si el identificador es válido, se usa como extensión.
    """
    lang = (lenguaje or "").strip().lower()
    if not lang:
        return ""
    ext = _EXT_POR_LENGUAJE.get(lang)
    if ext:
        return ext
    if lang in _LENGUAJES_NO_CODIGO:
        return ""
    if re.fullmatch(r"[a-z0-9_+#.-]{1,14}", lang):
        return "." + lang.replace("c++", "cpp").replace("c#", "cs")
    return ""


_SEÑALES_CONSTRUCCION = (
    "crea", "crear", "genera", "generar", "haz", "hacer", "hazme",
    "construye", "construir", "desarrolla", "escribe", "escribir",
    "programa", "implementa", "archivo", "página", "pagina", "web",
    "juego", "código", "codigo", "script", "app", "aplicación", "aplicacion",
    "html", "javascript", "python", "tetris", "edita", "editar", "corrige",
    "modifica", "agrega", "mueve", "proyecto",
    # Continuaciones de una tarea ya empezada (follow-ups que antes se
    # clasificaban como charla y desactivaban las guardas de cierre).
    "termina", "terminar", "terminalo", "completa", "completar", "continua",
    "continúa", "sigue", "arregla", "arreglar",
)


def _cumple(detener) -> bool:
    try:
        return bool(detener()) if detener else False
    except Exception:
        return False


_MAPA_ACENTOS_BUCLE = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ",
                                    "aeiouunAEIOUUN")


def _sin_acentos(texto: str) -> str:
    """Normaliza acentos: 'corrígelo'→'corrigelo' para que las señales
    ('corrige') coincidan aunque el usuario escriba con tildes."""
    return (texto or "").translate(_MAPA_ACENTOS_BUCLE)


def _es_error_de_conexion(e) -> bool:
    """True si el error es de red/servidor (reintentable sin límite).

    Distingue un corte de conexión (DNS, timeout, 5xx, 429...) de un error
    PERMANENTE (401 clave inválida, 400 petición mal formada): solo el primero
    se reintenta indefinidamente hasta que vuelva Internet.
    """
    msg = f"{type(e).__name__}: {e}".lower()
    transitorios = (
        "no se pudo conectar", "connection", "conectar", "conexion",
        "conexión", "sin conexion", "sin conexión", "offline",
        "resolve", "getaddrinfo", "name resolution", "temporary failure",
        "timed out", "timeout", "max retries", "unreachable", "reset",
        "broken pipe", "ssl", "network", "errno 11001", "errno 10054",
        "errno 10060", "respondió 500", "respondió 502", "respondió 503",
        "respondió 504", "respondió 429", "too many requests",
        "service unavailable", "bad gateway", "gateway timeout",
    )
    return any(m in msg for m in transitorios)


def _es_tarea_construccion(objetivo: str) -> bool:
    low = _sin_acentos(objetivo).lower()
    return any(_sin_acentos(s) in low for s in _SEÑALES_CONSTRUCCION)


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
    # Paréntesis finales son NOTAS del handler ("(sobrescrito)",
    # "(reemplazadas líneas 2-2)"), no parte del nombre del archivo.
    rel = re.sub(r"\s*\([^()]*\)\s*$", "", rel).strip()
    if "\n" in rel or len(rel) > 200 or not rel:
        return None
    return rel.replace("\\", "/")


_TOOLS_CON_RUTA = ("crear", "editar", "agregar", "leer", "eliminar",
                   "mover", "renombrar", "mkdir", "capturar_pagina",
                   "ui_web")
_TOOLS_CON_SUBCARPETA = ("listar", "buscar", "localizar", "simbolos")
_TOOLS_CON_PROYECTO = ("probar", "entorno", "ejecutar", "ui_escritorio")


def _aplicar_carpeta_activa(nombre: str, params: dict, carpeta: str) -> dict:
    """Prefija nombres simples con la carpeta del proyecto creada en el turno.

    Evita el fallo típico: `mkdir PROYECTO` y luego `crear motor.js`, que
    dejaba los archivos en la raíz. Una ruta con '/' o '\\' se respeta.
    """
    if not carpeta:
        return params
    nuevos = dict(params or {})
    for clave in ("nombre", "archivo", "origen", "destino"):
        valor = str(nuevos.get(clave) or "").strip()
        if not valor or "/" in valor or "\\" in valor:
            continue
        if valor in (".", "..") or valor.startswith(("./", "../")):
            continue
        nuevos[clave] = carpeta.rstrip("/") + "/" + valor
    if nombre in _TOOLS_CON_SUBCARPETA and not nuevos.get("subcarpeta"):
        nuevos["subcarpeta"] = carpeta
    if nombre in _TOOLS_CON_PROYECTO:
        for clave in ("cwd", "proyecto", "ruta"):
            valor = str(nuevos.get(clave) or "").strip()
            if not valor:
                nuevos[clave] = carpeta
            elif "/" not in valor and "\\" not in valor:
                nuevos[clave] = carpeta.rstrip("/") + "/" + valor
    return nuevos


def _tool_resultado_ok(nombre: str, res_str: str) -> bool:
    """¿La tool tuvo éxito REAL? (más allá de que no empiece por 'ERROR')."""
    texto = str(res_str or "").lstrip()
    bajo = texto.upper()
    if bajo.startswith(("ERROR", "FALLÓ", "FALLO", "TIMEOUT")):
        return False
    if nombre in ("ejecutar", "terminal", "run"):
        m = re.match(r"exit\s+(-?\d+)", texto, re.IGNORECASE)
        if m:
            try:
                return int(m.group(1)) == 0
            except ValueError:
                return False
        return not bajo.startswith("ERROR")
    if nombre in ("probar", "ui_web", "capturar_pagina", "instalar"):
        return not ("FALLÓ" in bajo or "FALLO" in bajo)
    return True


def _archivo_de_servidor(nombre: str) -> bool:
    return str(nombre or "").lower().endswith(
        (".py", ".html", ".htm", ".js", ".css", ".ts", ".jsx", ".tsx"))


def _problema_servidor_sin_reinicio(es_api: bool, tocado: bool,
                                    reiniciado: bool) -> list:
    if es_api and tocado and not reiniciado:
        return ["El código del servidor cambió, pero el dashboard/servidor "
                "sigue ejecutándose con la versión anterior. Reinícialo con "
                "[TOOL: ejecutar | comando: venv\\Scripts\\python.exe main.py "
                "--port 8000 | segundo_plano: true | puerto: 8000 | "
                "reiniciar: true] y verifica la raíz / de nuevo."]
    return []


def _verificar_archivo(nombre, tr, paso):
    """Verifica el archivo tocado; devuelve (ok, detalle) o None si no aplica."""
    if not nombre:
        return None
    from utils.workspace import leer_archivo_ws
    r = leer_archivo_ws(nombre)
    if not r.get("ok"):
        return None
    ext = os.path.splitext(nombre)[1].lower()
    texto = r.get("texto", "")
    if ext == ".js" and texto.strip():
        # Verificación REAL con Node: sintaxis + ejecución simulada usando el
        # HTML del proyecto como referencia (getContext sobre <div> falla
        # igual que en el navegador → se caza el rectángulo negro al guardar).
        try:
            from services.tools import verificador_js
            html_ref = verificador_js.buscar_html_referencia(nombre)
            resultado = verificador_js.verificar_js(texto, html_ref)
        except Exception:
            resultado = None
        if resultado is not None:
            ok, detalle = resultado
            tr.verificacion(ok, detalle, paso)
            return ok, detalle
    lenguaje = _LENGUAJE_POR_EXT.get(ext)
    if not lenguaje:
        return None
    ok, detalle = asistente_local.verificar(lenguaje, texto)
    tr.verificacion(ok, detalle, paso)
    return ok, detalle


def _leer_texto_ws(nombre):
    try:
        from utils.workspace import leer_archivo_ws
        r = leer_archivo_ws(nombre or "")
        return r.get("texto", "") if r.get("ok") else ""
    except Exception:
        return ""


_FRASES_NARRA_ACCION = (
    "voy a", "vamos a", "ahora reviso", "ahora leo", "ahora creo",
    "ahora edito", "ahora agrego", "ahora voy", "ahora guardo",
    "los leo", "lo leo", "la leo", "déjame", "dejame", "procedo a",
    "continuaré", "continuare", "para completar lo que falta",
    "a continuación", "a continuacion", "lo siguiente es", "sigo con",
    "reviso el", "reviso la", "reviso los", "leo el", "leo la",
    "voy a revisar", "me falta", "falta completar",
)


def _anuncia_continuacion(texto: str) -> bool:
    """True si el modelo NARRA su próxima acción en vez de ejecutarla.

    Patrón típico (sobre todo en API): responde "Ahí están, los leo." sin
    llamada a tool → el bucle terminaba y el usuario tenía que escribir
    "Continua". Genérico: frases de intención inmediata en primera persona.
    """
    bajo = " " + (texto or "").lower().strip() + " "
    if len(bajo.strip()) < 4:
        return False
    return any(f in bajo for f in _FRASES_NARRA_ACCION)


def _hay_llamada_incompleta(texto: str) -> bool:
    """True si queda algún [TOOL sin parsear (respuesta CORTADA a mitad).

    Los proveedores de API a veces truncan el stream a mitad de un bloque de
    tool (stop/length/filtro): el modelo no puede evitarlo. Se detecta para
    que Python pida la continuación exacta y FUSIONE, en vez de obligar al
    modelo a reescribir todo (que es lo que termina haciendo mal).
    """
    if "[TOOL" not in (texto or "").upper():
        return False
    llamadas = protocolo.extraer_llamadas(texto)
    residual = texto
    for ll in llamadas:
        crudo = ll.get("crudo") or ""
        if crudo:
            residual = residual.replace(crudo, "", 1)
    return "[TOOL" in residual.upper()


_MENSAJO_ACTUA_YA = (
    "NO narres lo que vas a hacer: HAZLO AHORA con la herramienta "
    "correspondiente en tu próxima respuesta (lee o escribe de verdad, con "
    "bloques [TOOL]). Si YA terminaste todo el trabajo, responde ÚNICAMENTE "
    "el resumen final breve para el usuario, sin anunciar más acciones.")


def _presupuesto_inicial() -> dict:
    """Presupuesto de asistencia: reducido si el equipo ya está marcado como
    lento (persistente en cache/rendimiento.json entre turnos y sesiones)."""
    lento = False
    try:
        lento = bool((cache_proyecto.cargar_rendimiento()
                      or {}).get("equipo_lento"))
    except Exception:
        lento = False
    return {
        "lento": lento,
        "max_candidatos": (MAX_CANDIDATOS_EQUIPO_LENTO if lento
                           else MAX_CANDIDATOS_POR_RONDA),
        "segundos_por_ronda": SEGUNDOS_MAX_POR_RONDA,
        "max_rondas": MAX_RONDAS_CIRUGIA,
        # None → verificador_js decide por el flag persistido (20/50 ticks).
        "ticks_arnes": None,
    }


def _registrar_generacion(presupuesto: dict, segundos: float):
    """Medición CENTRALIZADA: toda generación real pasa por aquí.

    Dos generaciones lentas seguidas marcan el equipo (persistente); una
    rápida reinicia el contador (la lentitud puntual no lo condena).
    """
    try:
        datos = cache_proyecto.registrar_rendimiento(segundos,
                                                     SEGUNDOS_PASO_LENTO)
        lento = bool(datos.get("equipo_lento"))
    except Exception:
        lento = bool(presupuesto.get("lento"))
    if lento != presupuesto.get("lento"):
        presupuesto["lento"] = lento
        presupuesto["max_candidatos"] = (MAX_CANDIDATOS_EQUIPO_LENTO if lento
                                         else MAX_CANDIDATOS_POR_RONDA)
        try:
            from services.tools import verificador_js
            verificador_js.invalidar_cache_rendimiento()
        except Exception:
            pass


def _verificar_silencioso(nombre):
    """Como _verificar_archivo pero sin emitir eventos (uso interno)."""
    from utils.workspace import leer_archivo_ws
    r = leer_archivo_ws(nombre or "")
    if not r.get("ok"):
        return None
    ext = os.path.splitext(nombre)[1].lower()
    texto = r.get("texto", "")
    if ext == ".js" and texto.strip():
        try:
            from services.tools import verificador_js
            resultado = verificador_js.verificar_js(
                texto, verificador_js.buscar_html_referencia(nombre))
            if resultado is not None:
                return resultado
        except Exception:
            pass
    lenguaje = _LENGUAJE_POR_EXT.get(ext)
    if not lenguaje:
        return None
    try:
        return asistente_local.verificar(lenguaje, texto)
    except Exception:
        return None


def _cerrar_pendientes(texto: str) -> str:
    """Cierra al final los ( [ { ' " ` y /* que quedaron abiertos.

    El modelo pequeño corta el código a mitad y deja pendientes sin cerrar;
    al reensamblar con el texto suelto, cerrarlos hace el resultado parseable.
    """
    pila = []
    i, n = 0, len(texto or "")
    while i < n:
        c = texto[i]
        if c == "/" and texto[i + 1:i + 2] == "/":
            j = texto.find("\n", i)
            if j < 0:
                break
            i = j + 1
            continue
        if c == "/" and texto[i + 1:i + 2] == "*":
            j = texto.find("*/", i + 2)
            if j < 0:
                pila.append("/*")
                break
            i = j + 2
            continue
        if c in "\"'`":
            quote = c
            i += 1
            cerrada = False
            while i < n:
                if texto[i] == "\\":
                    i += 2
                    continue
                if texto[i] == quote:
                    cerrada = True
                    i += 1
                    break
                if quote != "`" and texto[i] == "\n":
                    break
                i += 1
            if not cerrada:
                pila.append(quote)
            continue
        if c in "([{":
            pila.append(c)
        elif c in ")]}":
            esperado = {"(": ")", "[": "]", "{": "}"}
            if pila and esperado.get(pila[-1]) == c:
                pila.pop()
            # un cierre sin apertura se ignora: ya lo reportará Node
        i += 1
    mapa = {"(": ")", "[": "]", "{": "}", "'": "'", '"': '"', "`": "`",
            "/*": "\n*/"}
    return (texto or "") + "".join(mapa[x] for x in reversed(pila) if x in mapa)


def _codigo_suelto_util(limpio: str) -> str:
    """Texto visible (sin bloques [TOOL]) cuando es código rescatable.

    Patrón común del modelo pequeño: el bloque [TOOL] se corta a mitad y el
    RESTO del código sigue escrito como texto suelto en la misma respuesta.
    """
    if not limpio or len(limpio) < 60:
        return ""
    if "```" in limpio:
        return ""  # las cercas ya las gestiona _rescatar_codigo
    if not _bloque_es_codigo("", limpio):
        return ""
    return protocolo.quitar_numeros_de_linea(limpio)


def _fusionar_codigo_suelto(nombre, suelto: str, tr, paso) -> bool:
    """Reensambla un archivo truncado con el código suelto de la respuesta."""
    from utils.workspace import crear_archivo_ws
    actual = _leer_texto_ws(nombre)
    if not actual or suelto.strip()[:80] in actual:
        return False
    ext = os.path.splitext(nombre)[1].lower()
    base_cerrada = actual if ext == ".py" else _cerrar_pendientes(actual)
    variantes = [base_cerrada.rstrip("\n") + "\n" + suelto]
    if base_cerrada != actual:
        # El código suelto puede traer SUS propios cierres (p. ej. empieza
        # con "];"): se prueba también sin el auto-cierre de Python.
        variantes.append(actual.rstrip("\n") + "\n" + suelto)
    ok_final = False
    for candidato in variantes:
        res = crear_archivo_ws(nombre, candidato, sobrescribir=True)
        if not res.get("ok"):
            continue
        ver = _verificar_silencioso(nombre)
        if ver and ver[0]:
            ok_final = True
            break
    if not ok_final and variantes:
        # Dejar al menos la versión con pendientes cerrados (más cercana a
        # código válido) para que la auto-continuación trabaje sobre ella.
        crear_archivo_ws(nombre, variantes[0], sobrescribir=True)
    tr.aviso(f"Python reensambló {nombre} con el código que el modelo dejó "
             f"fuera del bloque (+{suelto.count(chr(10)) + 1} líneas)", paso)
    return ok_final


_FIRMAS_TRUNCADO = (
    "unexpected end of input", "unexpected end of file", "unterminated",
    "reached end of file", "unexpected eof", "eof while scanning",
    "eof while parsing", "was never closed", "unclosed", "unexpected token eof",
    "expected expression, found", "invalid or incomplete",
)


def _es_error_truncado(detalle: str) -> bool:
    bajo = (detalle or "").lower()
    return any(f in bajo for f in _FIRMAS_TRUNCADO)


def _es_error_sintaxis(detalle: str) -> bool:
    bajo = (detalle or "").lower()
    return "error de sintaxis" in bajo or "syntaxerror" in bajo


def _contenido_previo_sano(texto: str, nombre: str) -> bool:
    """¿El contenido anterior era al menos PARSEABLE? (para restaurarlo si una
    edición rompe la sintaxis). Un archivo con bug de ejecución pero sintaxis
    válida es mejor base que uno con sintaxis rota: la cirugía necesita
    parsear para corregir."""
    if not (texto or "").strip():
        return False
    ext = os.path.splitext(nombre or "")[1].lower()
    if ext == ".js":
        try:
            from services.tools import verificador_js
            r = verificador_js.verificar_sintaxis_js(texto)
            if r is not None:
                return bool(r[0])
        except Exception:
            pass
    elif ext == ".py":
        try:
            import ast
            ast.parse(texto)
            return True
        except Exception:
            return False
    try:
        return asistente_local._llaves_balanceadas(texto)
    except Exception:
        return True


def _autocontinuar_archivo(nombre, generar, tr, paso, debe_detenerse=None,
                           max_rondas: int = 4):
    """El modelo pequeño se CORTA a mitad del código (EOS prematuro).

    Python pide la continuación en llamadas cortas y la pega al mismo archivo
    hasta que la sintaxis pase (o se agoten las rondas). El modelo no tiene
    que darse cuenta de nada: asistencia pura de código. Devuelve True si el
    archivo quedó verificado OK.
    """
    from utils.workspace import crear_archivo_ws
    if generar is None:
        return False
    ext = os.path.splitext(nombre)[1].lower()
    if ext not in _LENGUAJE_POR_EXT:
        return False
    avance_total = 0
    for ronda in range(1, max_rondas + 1):
        if _cumple(debe_detenerse):
            break
        texto = _leer_texto_ws(nombre)
        if not texto.strip():
            break
        ver = _verificar_silencioso(nombre)
        if ver is None:
            break
        if ver[0]:
            if avance_total:
                tr.verificacion(
                    True, f"{nombre}: Python completó el código cortado "
                    f"(+{avance_total} líneas) y ahora verifica OK", paso)
            return True
        if not _es_error_truncado(ver[1]):
            break
        cola = "\n".join(texto.splitlines()[-25:])
        mensajes_cont = [
            {"role": "system", "content": (
                "Eres un completador de código. El código del archivo se cortó "
                "a mitad por límite de generación. Devuelve SOLO la "
                "continuación exacta desde el último carácter: SIN repetir lo "
                "anterior, SIN explicaciones, SIN cercas ```, SIN volver a "
                "empezar el archivo. Código limpio y directo.")},
            {"role": "user", "content": (
                f"Final del archivo {nombre} (cortado):\n{cola}\n\n"
                f"Continuación exacta:")},
        ]
        try:
            continuacion = generar(mensajes_cont) or ""
        except Exception:
            break
        continuacion = protocolo.limpiar_bloques(continuacion).strip("\n")
        bloques = _bloques_codigo(continuacion, incluir_incompletos=False)
        if bloques:
            continuacion = max((c for _l, c in bloques), key=len)
        continuacion = asistente_local.recortar_duplicado(texto, continuacion)
        if not continuacion.strip():
            break
        # Concatenación DIRECTA: la continuación es el texto exacto que falta
        # (el corte pudo ser a media línea o a media palabra).
        nuevo_texto = texto + continuacion
        res = crear_archivo_ws(nombre, nuevo_texto, sobrescribir=True)
        if not res.get("ok"):
            break
        lineas_nuevas = continuacion.count("\n") + 1
        avance_total += lineas_nuevas
        tr.aviso(f"Python continuó el código cortado de {nombre} "
                 f"(ronda {ronda}, +{lineas_nuevas} líneas)", paso)
    ver = _verificar_silencioso(nombre)
    return bool(ver and ver[0])


def _ids_que_usan_contexto(js_texto: str) -> set:
    """Ids del DOM sobre los que el JS llama realmente a getContext().

    Cubre las dos formas típicas:
      document.getElementById('x').getContext('2d')
      let c = document.getElementById('x'); ... c.getContext('2d')
    Así NO se confunden con ids de marcadores (<span id="score">) que el
    modelo también toca con getElementById pero para .textContent/.value.
    """
    ids = set()
    if ".getContext(" not in (js_texto or ""):
        return ids
    for m in re.finditer(
            r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)\s*\.\s*getContext",
            js_texto):
        ids.add(m.group(1))
    vars_ctx = set(re.findall(r"(\w+)\s*\.\s*getContext\s*\(", js_texto))
    if vars_ctx:
        for m in re.finditer(
                r"(\w+)\s*=\s*document\s*\.\s*getElementById\(\s*"
                r"[\"']([^\"']+)[\"']\s*\)", js_texto):
            if m.group(1) in vars_ctx:
                ids.add(m.group(2))
    return ids


def _ids_que_usan_value(js_texto: str) -> set:
    """Ids del DOM sobre los que el JS lee/escribe ``.value``."""
    ids = set(re.findall(
        r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)\s*\.\s*value",
        js_texto or ""))
    vars_value = set(re.findall(r"(\w+)\s*\.\s*value\b", js_texto or ""))
    if vars_value:
        for m in re.finditer(
                r"(\w+)\s*=\s*document\s*\.\s*getElementById\(\s*"
                r"[\"']([^\"']+)[\"']\s*\)", js_texto or ""):
            if m.group(1) in vars_value:
                ids.add(m.group(2))
    return ids


def _ids_que_usan_click(js_texto: str) -> set:
    """Ids del DOM a los que el JS les escucha el click."""
    ids = set(re.findall(
        r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)\s*\.\s*"
        r"addEventListener\s*\(\s*[\"']click", js_texto or ""))
    vars_click = set(re.findall(
        r"(\w+)\s*\.\s*addEventListener\s*\(\s*[\"']click", js_texto or ""))
    if vars_click:
        for m in re.finditer(
                r"(\w+)\s*=\s*document\s*\.\s*getElementById\(\s*"
                r"[\"']([^\"']+)[\"']\s*\)", js_texto or ""):
            if m.group(1) in vars_click:
                ids.add(m.group(2))
    return ids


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
        raiz_proyecto = _raiz_proyecto(archivos)
        for html_nombre, html_texto in htmls.items():
            carpeta_html = os.path.dirname(str(html_nombre))
            for src in _re.findall(r"<script[^>]+src\s*=\s*[\"']([^\"']+)[\"']",
                                   html_texto, _re.IGNORECASE):
                if src.startswith(("http://", "https://", "//", "data:")):
                    continue
                if src.startswith("/") and src.startswith(
                        ("/api/", "/docs", "/openapi", "/redoc", "/ws")):
                    continue
                # Los src relativos son al HTML; los absolutos (/static/...)
                # son a la RAÍZ DEL PROYECTO (FastAPI/Flask), no a templates/.
                if src.startswith("/"):
                    candidato = (os.path.join(raiz_proyecto, src.lstrip("/"))
                                 if raiz_proyecto not in ("", ".")
                                 else src.lstrip("/"))
                else:
                    candidato = (os.path.join(carpeta_html, src)
                                 if carpeta_html else src)
                ruta, _b = resolver_seguro(candidato)
                nombre_js = candidato
                if not ruta or not os.path.exists(ruta):
                    # Fallback: relativo a la raíz del proyecto.
                    alterno = (os.path.join(raiz_proyecto, src.lstrip("/"))
                               if raiz_proyecto not in ("", ".")
                               else src.lstrip("/"))
                    ruta, _b = resolver_seguro(alterno)
                    nombre_js = alterno
                if not ruta or not os.path.exists(ruta):
                    problemas.append(
                        f"{html_nombre} carga <script src=\"{src}\"> pero ese "
                        f"archivo no existe en la carpeta de trabajo.")
                elif nombre_js not in jss:
                    # El HTML referencia un JS del proyecto que no se tocó
                    # este turno: también se revisa (el proyecto es uno solo).
                    texto_js = _leer_texto_ws(nombre_js)
                    if texto_js:
                        jss[nombre_js] = texto_js

        for js_nombre, js_texto in jss.items():
            ids_canvas = _ids_que_usan_contexto(js_texto)
            ids_value = _ids_que_usan_value(js_texto)
            for m in _re.finditer(
                    r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)", js_texto):
                id_ref = m.group(1)
                if id_ref not in tipos_por_id:
                    etiqueta = "canvas" if id_ref in ids_canvas else "elemento"
                    problemas.append(
                        f"{js_nombre} usa getElementById('{id_ref}') pero "
                        f"ningún HTML del proyecto tiene id=\"{id_ref}\" "
                        f"(debe existir un <{etiqueta} id=\"{id_ref}\">).")
                elif id_ref in ids_canvas and tipos_por_id[id_ref] != "canvas":
                    problemas.append(
                        f"{js_nombre} llama getContext() sobre "
                        f"getElementById('{id_ref}'), pero en el HTML ese id "
                        f"es <{tipos_por_id[id_ref]}>. getContext() solo "
                        f"funciona en <canvas id=\"{id_ref}\">: cambia la "
                        f"etiqueta del HTML a <canvas>.")
                elif (id_ref in ids_value
                        and tipos_por_id[id_ref] not in ("input", "textarea",
                                                         "select")):
                    problemas.append(
                        f"{js_nombre} usa .value de getElementById('{id_ref}') "
                        f"pero en el HTML es <{tipos_por_id[id_ref]}>: .value "
                        f"solo existe en <input>, <textarea> o <select>.")
    except Exception:
        return []
    return problemas[:6]


def _verificacion_entrega_api(archivos: list, tr, paso) -> list:
    """Contrato de entrega EXTRA para el Modo API código (rigor tipo senior).

    Reutiliza la consistencia cruzada que ya existe y añade dos fallos que
    rompen la entrega aunque cada archivo 'compile' por separado:
      - clases usadas por el JS (classList/querySelector/className) que no
        existen en ningún CSS ni HTML → estilos y selecciones que no hacen nada;
      - handlers enlazados (addEventListener(fn) / onclick="fn(") cuya función
        NO está definida en ningún JS → botones/eventos que no responden.
    Devuelve problemas en lenguaje claro (máx. 6)."""
    problemas = []
    try:
        htmls, csss, jss = {}, {}, {}
        for nombre in archivos or []:
            nombre = str(nombre)
            ext = os.path.splitext(nombre)[1].lower()
            texto = _leer_texto_ws(nombre)
            if not texto:
                continue
            if ext in (".html", ".htm"):
                htmls[nombre] = texto
            elif ext == ".css":
                csss[nombre] = texto
            elif ext == ".js":
                jss[nombre] = texto
        if not jss:
            return problemas

        todo_css = "\n".join(csss.values())
        todo_html = "\n".join(htmls.values())
        todo_js = "\n".join(jss.values())
        # El CSS/JS puede venir EMBEBIDO en el HTML (<style>/<script>). Sin
        # esto, una clase definida en <style> se reportaba como inexistente y
        # el modelo gastaba pasos (y creaba archivos extra) persiguiendo un
        # falso positivo.
        for texto_html in htmls.values():
            for m in re.finditer(r"<style\b[^>]*>(.*?)</style>",
                                 texto_html, re.DOTALL | re.IGNORECASE):
                todo_css += "\n" + m.group(1)
            for m in re.finditer(r"<script\b[^>]*>(.*?)</script>",
                                 texto_html, re.DOTALL | re.IGNORECASE):
                todo_js += "\n" + m.group(1)

        # --- 1) clases usadas en JS que no existen en CSS ni HTML ----------
        clases_usadas = set()
        for js_texto in jss.values():
            clases_usadas |= set(re.findall(
                r"classList\s*\.\s*(?:add|remove|toggle|contains)\s*\(\s*"
                r"[\"']([\w-]+)[\"']", js_texto))
            clases_usadas |= set(re.findall(
                r"querySelector(?:All)?\s*\(\s*[\"']\.([\w-]+)[\"']", js_texto))
            clases_usadas |= set(re.findall(
                r"className\s*=\s*[\"']([\w-]+)[\"']", js_texto))
        for cls in sorted(clases_usadas):
            en_css = re.search(r"[.#]" + re.escape(cls) + r"(?![\w-])", todo_css)
            en_html = re.search(
                r"class\s*=\s*[\"'][^\"']*(?<![\w-])" + re.escape(cls)
                + r"(?![\w-])", todo_html)
            if not en_css and not en_html:
                problemas.append(
                    f"El JS usa la clase '{cls}' (classList/querySelector) pero "
                    f"no existe en ningún CSS ni HTML del proyecto: esos estilos "
                    f"o esa selección no harán nada. Añádela al CSS/HTML o "
                    f"corrige el nombre.")

        # --- 2) handlers enlazados cuya función no está definida -----------
        funciones = set(re.findall(
            r"function\s+([A-Za-z_$][\w$]*)\s*\(", todo_js))
        funciones |= set(re.findall(
            r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
            r"(?:async\s+)?(?:function|\([^)]*\)\s*=>|\(\)\s*=>)", todo_js))
        handlers = set(re.findall(
            r"addEventListener\s*\(\s*[\"'][^\"']+[\"']\s*,\s*"
            r"(?<![.\w$])([A-Za-z_$][\w$]*)\s*[),]", todo_js))
        handlers |= set(re.findall(
            r"\bon\w+\s*=\s*[\"']\s*(?<![.\w$])([A-Za-z_$][\w$]*)\s*\(",
            todo_html))
        for fn in sorted(handlers):
            if fn in funciones:
                continue
            problemas.append(
                f"Se enlaza el handler '{fn}' (addEventListener/onclick) pero "
                f"no está definido como función en ningún JS del proyecto: ese "
                f"botón o evento no hará nada. Define '{fn}()' o corrige el "
                f"nombre.")

        # dedupe conservando orden
        vistos, unicos = set(), []
        for p in problemas:
            clave = p[:120]
            if clave not in vistos:
                vistos.add(clave)
                unicos.append(p)
        return unicos[:6]
    except Exception:
        return []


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
                     incluir_incompletos: bool = True,
                     carpeta_activa: str = "") -> list:
    """Guarda por su cuenta el código que el modelo escribió en la respuesta.

    El modelo pequeño suele volcar el código en el chat en vez de usar la
    tool crear (o la usa malformada). Python lo rescata: extrae las cercas
    de código, las guarda en el workspace con nombre sugerido y emite los
    mismos eventos que una tool (diff/archivo/verificación) para que la UI
    muestre etapas y tarjetas de archivo. Devuelve los nombres relativos
    guardados.
    """
    guardados = []
    if not carpeta_activa:
        try:
            sesion_rescate = cache_proyecto.cargar_sesion() or {}
            inferida = _raiz_proyecto(sesion_rescate.get("archivos") or [])
            carpeta_activa = "" if inferida == "." else inferida
        except Exception:
            carpeta_activa = ""
    try:
        from utils.workspace import crear_archivo_ws, sugerir_nombre_archivo
    except Exception:
        return guardados
    bloques = [b for b in _bloques_codigo(texto, incluir_incompletos)
               if _bloque_es_codigo(b[0], b[1])
               and (len(b[1]) >= _MIN_CHARS_RESCATE
                    or b[1].count("\n") + 1 >= _MIN_LINEAS_RESCATE)]
    if not bloques:
        # El modelo no usó cercas ni bloques: si el texto visible es código
        # sustancial, se rescata igual (el usuario SIEMPRE recibe sus archivos).
        limpio = protocolo.limpiar_bloques(texto or "").strip()
        if len(limpio) >= _MIN_CHARS_RESCATE and _bloque_es_codigo("", limpio):
            try:
                from services.tools.catalogo import _inferir_extension_contenido
                ext_inf = _inferir_extension_contenido(limpio)
            except Exception:
                ext_inf = ""
            lang_proxy = {".js": "javascript", ".py": "python",
                          ".html": "html", ".css": "css"}.get(ext_inf, "")
            bloques = [(lang_proxy, limpio)]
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
        # de sugerir_nombre_archivo clasificaba mal los fragmentos). El nombre
        # sale de las palabras ESPECÍFICAS del objetivo ("tetris", no "codigo").
        ext_forzada = _extension_desde_lenguaje(lenguaje)
        try:
            from services.tools.catalogo import nombre_desde_objetivo
            nombre = nombre_desde_objetivo(objetivo, ext_forzada,
                                           contenido_nuevo=codigo)
        except Exception:
            base = sugerir_nombre_archivo(objetivo) or "archivo.txt"
            if ext_forzada:
                base = os.path.splitext(base)[0] + ext_forzada
            nombre = _nombre_unico(base)
        if (carpeta_activa and nombre and "/" not in nombre
                and "\\" not in nombre):
            nombre = carpeta_activa.rstrip("/") + "/" + nombre
        res = crear_archivo_ws(nombre, codigo, sobrescribir=False)
        if not res.get("ok"):
            continue
        rel = (res.get("rel") or nombre).replace("\\", "/")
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
        # SOLO los ids sobre los que de verdad se llama getContext(): así no
        # se convierten en canvas los <span>/<div> de marcadores o botones.
        ids_contexto = set()
        for js_texto in jss.values():
            ids_contexto |= _ids_que_usan_contexto(js_texto)
        if not ids_contexto:
            return corregidos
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


def _reparar_referencias_colgantes(htmls: dict, csss: dict, jss: dict,
                                   tr, paso) -> dict:
    """Repara <script src>/<link href> que apuntan a archivos inexistentes.

    El modelo pequeño escribe en el HTML un nombre distinto del que terminó
    guardado (p. ej. "juego.js" cuando el archivo es "tetris.js"). Si hay UN
    ÚNICO candidato del tipo correcto sin referenciar, Python redirige la
    referencia (asistencia mecánica, sin adivinar). Devuelve los HTML
    actualizados.
    """
    from utils.workspace import crear_archivo_ws, resolver_seguro

    def _base(ruta):
        return str(ruta).replace("\\", "/").split("/")[-1]

    referenciados = set()
    for texto in htmls.values():
        for ref in re.findall(r"(?:src|href)\s*=\s*[\"']([^\"']+)[\"']",
                              texto, re.IGNORECASE):
            referenciados.add(_base(ref).lower())

    actualizados = dict(htmls)
    for html_nombre, html_texto in htmls.items():
        nuevo = html_texto
        refs = re.findall(r"<(?:script[^>]+src|link[^>]+href)\s*=\s*"
                          r"[\"']([^\"']+)[\"']", nuevo, re.IGNORECASE)
        for ref in refs:
            if ref.lower().startswith(("http://", "https://", "//", "data:")):
                continue
            # La referencia puede ser relativa al HTML (subcarpeta de proyecto).
            carpeta_html = os.path.dirname(html_nombre)
            if carpeta_html:
                ruta_rel, _b2 = resolver_seguro(os.path.join(carpeta_html,
                                                               ref))
                if ruta_rel and os.path.exists(ruta_rel):
                    continue
            ruta, _b = resolver_seguro(ref)
            if ruta and os.path.exists(ruta):
                continue
            ext_ref = os.path.splitext(ref)[1].lower()
            pool = {".js": jss, ".css": csss}.get(ext_ref, {})
            candidatos = [n for n in pool
                          if _base(n).lower() not in referenciados]
            if len(candidatos) == 1:
                reemplazo = _base(candidatos[0])
                nuevo = nuevo.replace(f'"{ref}"', f'"{reemplazo}"')
                nuevo = nuevo.replace(f"'{ref}'", f"'{reemplazo}'")
                referenciados.add(reemplazo.lower())
                tr.aviso(f"Python reparó la referencia colgante {ref} → "
                         f"{reemplazo} en {html_nombre}", paso)
        if nuevo != html_texto:
            res = crear_archivo_ws(html_nombre, nuevo, sobrescribir=True)
            if res.get("ok"):
                actualizados[html_nombre] = nuevo
    return actualizados


def _auto_ensamblar_proyecto(archivos: list, tr, paso) -> list:
    """UNE los archivos del proyecto mecánicamente (asistencia Python).

    El modelo pequeño suele crear HTML, CSS y JS por separado y olvida
    referenciarlos. Python ensambla solo:
      - inserta <link rel="stylesheet"> de cada .css del proyecto no citado;
      - inserta <script src> de cada .js del proyecto no citado;
      - inserta <canvas id="X"> cuando el JS hace getContext sobre un id que
        no existe en ningún HTML (otra causa de "rectángulo negro": no hay
        nada que dibujar).
    Devuelve los nombres de los HTML modificados.
    """
    modificados = []
    try:
        from utils.workspace import crear_archivo_ws
        htmls, csss, jss = {}, {}, {}
        for nombre in archivos or []:
            nombre = str(nombre)
            ext = os.path.splitext(nombre)[1].lower()
            texto = _leer_texto_ws(nombre)
            if not texto:
                continue
            if ext in (".html", ".htm"):
                htmls[nombre] = texto
            elif ext == ".css":
                csss[nombre] = texto
            elif ext == ".js":
                jss[nombre] = texto
        if not htmls:
            return modificados

        # 0) referencias colgantes: el HTML apunta a un nombre distinto del
        #    guardado; con candidato único Python lo redirige solo.
        htmls = _reparar_referencias_colgantes(htmls, csss, jss, tr, paso)

        todo_js = "\n".join(jss.values())
        todo_css = "\n".join(csss.values())
        todo_html = "\n".join(htmls.values())

        def _existe_id(id_ref):
            return bool(re.search(r"\bid\s*=\s*[\"']" + re.escape(id_ref)
                                  + r"[\"']", todo_html))

        # Ids que el JS referencia pero NO existen en ningún HTML: Python
        # CREA el elemento que falta con la etiqueta que su USO implica
        # (semántica DOM genérica, no conocimiento de la tarea):
        #   .getContext → canvas | .value → input | click → button | resto → div
        ids_contexto, ids_value, ids_click, ids_todos = set(), set(), set(), set()
        for js_texto in jss.values():
            ids_contexto |= _ids_que_usan_contexto(js_texto)
            ids_value |= _ids_que_usan_value(js_texto)
            ids_click |= _ids_que_usan_click(js_texto)
            ids_todos |= set(re.findall(
                r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)", js_texto))
        elementos_faltantes = {}
        for id_ref in sorted(ids_todos):
            if _existe_id(id_ref):
                continue
            if id_ref in ids_contexto:
                elementos_faltantes[id_ref] = "canvas"
            elif id_ref in ids_value:
                elementos_faltantes[id_ref] = "input"
            elif id_ref in ids_click:
                elementos_faltantes[id_ref] = "button"
            else:
                elementos_faltantes[id_ref] = "div"

        for html_nombre, html_texto in htmls.items():
            nuevo = html_texto
            # Auto-cierre de etiquetas cortadas (HTML truncado por EOS):
            # sin </body>/</html> el navegador igual renderiza, pero las
            # inserciones posteriores necesitan los anclajes.
            bajo = nuevo.lower()
            if "<body" in bajo and "</body>" not in bajo:
                nuevo = nuevo.rstrip() + "\n</body>"
                bajo = nuevo.lower()
            if "<html" in bajo and "</html>" not in bajo:
                nuevo = nuevo.rstrip() + "\n</html>"
            cerro_etiquetas = nuevo != html_texto
            referencias_css = set(
                s.replace("\\", "/").split("/")[-1].lower() for s in
                re.findall(r"<link[^>]+href\s*=\s*[\"']([^\"']+)[\"']",
                           nuevo, re.IGNORECASE))
            referencias_js = set(
                s.replace("\\", "/").split("/")[-1].lower() for s in
                re.findall(r"<script[^>]+src\s*=\s*[\"']([^\"']+)[\"']",
                           nuevo, re.IGNORECASE))

            def _base(ruta):
                return str(ruta).replace("\\", "/").split("/")[-1]

            lineas_css = [f'<link rel="stylesheet" href="{_base(n)}">'
                          for n in csss if _base(n).lower() not in referencias_css]
            bloques_js = [f'<script src="{_base(n)}"></script>'
                          for n in jss if _base(n).lower() not in referencias_js]
            bloques_elementos = []
            for i, etiqueta in elementos_faltantes.items():
                if etiqueta == "input":
                    bloques_elementos.append(f'<input id="{i}" />')
                else:
                    bloques_elementos.append(f'<{etiqueta} id="{i}"></{etiqueta}>')

            # CSS: antes de </head> (o al final).
            if lineas_css:
                insercion = "\n".join(lineas_css)
                m = re.search(r"</\s*head\s*>", nuevo, re.IGNORECASE)
                if m:
                    nuevo = nuevo[:m.start()] + insercion + "\n" + nuevo[m.start():]
                else:
                    nuevo = insercion + "\n" + nuevo

            # Elementos faltantes y JS: ANTES del primer <script> existente
            # (el DOM debe existir cuando el JS corre); si no, antes de
            # </body>; si no, al final.
            cuerpo = bloques_elementos + bloques_js
            if cuerpo:
                insercion = "\n".join(cuerpo)
                m_script = re.search(r"<\s*script\b", nuevo, re.IGNORECASE)
                m_body = re.search(r"</\s*body\s*>", nuevo, re.IGNORECASE)
                if m_script:
                    nuevo = (nuevo[:m_script.start()] + insercion + "\n"
                             + nuevo[m_script.start():])
                elif m_body:
                    nuevo = (nuevo[:m_body.start()] + insercion + "\n"
                             + nuevo[m_body.start():])
                else:
                    nuevo = nuevo.rstrip() + "\n" + insercion + "\n"

            # Canvas sin dimensiones: si el CSS define tamaño en px para su
            # id, se copia a los atributos width/height. El canvas DIBUJA con
            # sus atributos (300x150 por defecto) y el CSS solo lo estira:
            # sin esto el juego sale deformado o recortado.
            def _dims_css(id_canvas):
                for fuente in (nuevo, todo_css):
                    mc = re.search(
                        r"#" + re.escape(id_canvas) + r"\s*\{([^}]*)\}",
                        fuente, re.IGNORECASE)
                    if not mc:
                        continue
                    w = re.search(r"\bwidth\s*:\s*(\d+)\s*px", mc.group(1),
                                  re.IGNORECASE)
                    h = re.search(r"\bheight\s*:\s*(\d+)\s*px", mc.group(1),
                                  re.IGNORECASE)
                    if w and h:
                        return w.group(1), h.group(1)
                return None

            reemplazos_canvas = []
            for mc in re.finditer(r"<\s*canvas\b([^>]*)>", nuevo,
                                  re.IGNORECASE):
                attrs = mc.group(1)
                if re.search(r"\bwidth\s*=", attrs, re.IGNORECASE):
                    continue
                mid = re.search(r"\bid\s*=\s*[\"']([^\"']+)[\"']", attrs)
                if not mid:
                    continue
                dims = _dims_css(mid.group(1))
                if dims:
                    reemplazos_canvas.append(
                        (mc.start(), mc.end(),
                         f'<canvas{attrs} width="{dims[0]}" '
                         f'height="{dims[1]}">'))
            for ini, fin, tag in reversed(reemplazos_canvas):
                nuevo = nuevo[:ini] + tag + nuevo[fin:]

            if nuevo == html_texto:
                continue

            res = crear_archivo_ws(html_nombre, nuevo, sobrescribir=True)
            if res.get("ok"):
                rel = res.get("rel") or html_nombre
                modificados.append(rel)
                hechos = []
                if lineas_css:
                    hechos.append(f"{len(lineas_css)} CSS enlazado(s)")
                if bloques_js:
                    hechos.append(f"{len(bloques_js)} JS referenciado(s)")
                if bloques_elementos:
                    hechos.append("elemento(s) que el JS necesita creado(s) "
                                  "en el HTML: "
                                  + ", ".join(f"<{t} id='{i}'>" for i, t in
                                              sorted(elementos_faltantes.items())))
                if reemplazos_canvas:
                    hechos.append(f"{len(reemplazos_canvas)} canvas "
                                  f"dimensionado(s) desde el CSS")
                if cerro_etiquetas and not hechos:
                    hechos.append("HTML truncado cerrado (</body></html>)")
                tr.aviso(f"Python unió los archivos del proyecto en {rel}: "
                         f"{'; '.join(hechos)}", paso)
    except Exception:
        return modificados
    return modificados


_MAX_CORRECCIONES_CALIDAD = 6


_MAX_CHARS_CANDIDATO = 60000


def _regenerar_archivo_completo(nombre, error, objetivo, generar_alterno,
                                html_referencia, tr, paso, presupuesto=None,
                                debe_detenerse=None, generar=None) -> bool:
    """ÚLTIMA RED: reescritura COMPLETA del archivo con best-of-N.

    La cirugía por líneas no puede reconstruir lógica que nunca fue conectada
    (p. ej. un juego cuyo spawn de pieza no existe: no crashea, pero tampoco
    dibuja nada). Clave anti-anclaje: el código roto NO se le muestra (el
    modelo de 3B lo copia literal); se le da el objetivo, el contrato del
    HTML real (ids exactos) y el error a evitar. Candidato 1 por el canal
    normal (temp 0, contexto limpio) y los siguientes por el alterno
    (temp alta = diversos). Cada candidata se verifica EN MEMORIA con Node;
    se instala la primera que pase. Si ninguna pasa, el original queda
    INTACTO (nunca peor). Solo JS (es lo que tiene oráculo real).
    """
    if generar_alterno is None and generar is None:
        return False
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    pres = presupuesto or {}
    max_candidatos = int(pres.get("max_candidatos") or MAX_CANDIDATOS_POR_RONDA)
    ticks = pres.get("ticks_arnes")
    original = leer_archivo_ws(nombre)
    if not original.get("ok"):
        return False
    texto_original = original.get("texto", "")
    if not texto_original.strip():
        return False
    if not str(nombre).lower().endswith(".js"):
        return False
    try:
        from services.tools import verificador_js
        if not verificador_js.node_disponible():
            return False
    except Exception:
        return False
    # Contrato del proyecto: ids reales del HTML (el JS debe encajar con ellos).
    ids_html = re.findall(
        r"<\s*(\w+)[^>]*\bid\s*=\s*[\"']([^\"']+)[\"']",
        html_referencia or "", re.IGNORECASE)
    contrato = ""
    if ids_html:
        partes = [f"<{tag} id='{i}'>" for tag, i in ids_html[:10]]
        contrato = ("El HTML del proyecto YA existe (no lo reescribas) y "
                    "contiene estos elementos: " + ", ".join(partes) + ". "
                    "Tu código debe usar getElementById con esos ids "
                    "EXACTOS (el <canvas> es el que se usa con getContext).")
    msgs_base = [
        {"role": "system", "content": (
            "Escribe desde cero el código COMPLETO de un archivo JavaScript. "
            "Reglas: funcional de una sola vez; sin explicaciones; sin "
            "marcadores ni '...'; sin funciones a medias. La versión "
            "anterior de este archivo estaba rota y fue DESCARTADA: escribe "
            "tu mejor versión nueva.\n"
            "Un verificador automático ejecutará tu código en un simulador "
            "del navegador: lo carga, corre ~50 frames de "
            "requestAnimationFrame/setInterval, RELLENA los campos de "
            "entrada con valores de ejemplo, despacha teclas (flechas, "
            "espacio, Enter, Escape), input/change y hace click en TODOS los "
            "botones. Detecta: errores dentro de tus handlers de eventos, "
            "funciones compiladas dinámicamente que devuelven NaN (gráfica "
            "vacía en silencio) y ausencia total de dibujo. Tu código DEBE "
            "funcionar bajo esa simulación, sin depender de fetch ni "
            "promesas.\n"
            "Dibuja algo visible YA en el primer frame (el estado inicial "
            "debe estar completo ANTES de arrancar el bucle) y vuelve a "
            "dibujar en cada frame. No condicionales el primer dibujo a "
            "eventos futuros.")},
        {"role": "user", "content": (
            f"Tarea del usuario: {objetivo or '(sin especificar)'}\n\n"
            f"{contrato}\n\n"
            f"Error que tenía la versión descartada (NO lo repitas): "
            f"{error[:300]}\n\n"
            f"Escribe el archivo {nombre} completo. Responde SOLO con el "
            f"código, nada más.")},
    ]
    tr.aviso(f"Python está regenerando {nombre} completo (best-of-"
             f"{max_candidatos} con verificación Node)", paso)
    fallo_anterior = ""
    for candidato_n in range(1, max_candidatos + 1):
        if _cumple(debe_detenerse):
            break
        # Candidato 1: canal normal (temp 0) con contexto LIMPIO (sin el
        # historial que corrompió la generación original). Siguientes: canal
        # alterno (temperatura alta) para diversidad real.
        fn = (generar if (candidato_n == 1 and generar is not None)
              else (generar_alterno or generar))
        msgs = list(msgs_base)
        if fallo_anterior:
            msgs.append({"role": "system", "content": (
                f"Tu intento anterior FALLÓ la verificación: "
                f"{fallo_anterior}. Escribe una versión DISTINTA que evite "
                f"ese fallo, completa y funcional.")})
        try:
            respuesta = fn(msgs) or ""
        except Exception:
            break
        codigo = protocolo.limpiar_bloques(respuesta).strip()
        bloques = _bloques_codigo(respuesta, incluir_incompletos=False)
        if bloques:
            codigo = max((c for _l, c in bloques), key=len).strip()
        codigo = protocolo.quitar_numeros_de_linea(codigo)
        if not codigo:
            fallo_anterior = "respuesta vacía"
        elif len(codigo) > _MAX_CHARS_CANDIDATO:
            fallo_anterior = "candidato demasiado grande"
        elif codigo == texto_original.strip():
            fallo_anterior = "idéntico al archivo roto"
        elif not _bloque_es_codigo("javascript", codigo):
            fallo_anterior = "no parece código"
        else:
            try:
                resultado = verificador_js.verificar_js(
                    codigo, html_referencia or "", ticks=ticks)
            except Exception:
                resultado = None
            if resultado and resultado[0]:
                res = crear_archivo_ws(nombre, codigo + "\n",
                                       sobrescribir=True)
                if res.get("ok"):
                    tr.aviso(f"Python regeneró {nombre} completo (candidato "
                             f"{candidato_n}/{max_candidatos}) y Node lo "
                             f"verifica OK", paso)
                    tr.verificacion(True, f"{nombre}: reescrito por Python "
                                    f"(best-of-N) y verificado con Node", paso)
                    return True
                fallo_anterior = "no se pudo guardar"
            else:
                fallo_anterior = (resultado[1][:200] if resultado
                                  else "sin verificación")
        tr.aviso(f"Candidato {candidato_n}/{max_candidatos} para {nombre} "
                 f"descartado: {fallo_anterior[:120]}", paso)
    tr.aviso(f"Python no logró regenerar {nombre} con candidatos válidos; "
             f"el archivo original se conserva", paso)
    return False


_FALSOS_POSITIVOS_MAIN = (
    "could not find or load main class",
    "does not contain a static 'main' method",
    "main method not found",
    "no main manifest attribute",
    "undefined reference to `main'",
    "undefined symbol: main",
)


def _es_falso_positivo_compilado(detalle: str) -> bool:
    """Archivos de biblioteca sin main() NO son un error: Piston los compila
    y se queja al ejecutar por la falta de punto de entrada."""
    bajo = (detalle or "").lower()
    return any(f in bajo for f in _FALSOS_POSITIVOS_MAIN)


def _verificacion_final_archivos(archivos: list, tr, paso, generar=None,
                                 debe_detenerse=None, generar_alterno=None,
                                 presupuesto=None, objetivo="") -> list:
    """Verificación REAL previa a entregar: Node para JS, ast/Piston para py.

    Si un JS está CORTADO (sintaxis 'Unexpected end of input'), Python intenta
    continuarlo él mismo antes de reportarlo como problema."""
    problemas = []
    ticks_arnes = (presupuesto or {}).get("ticks_arnes")
    htmls = [str(a) for a in archivos or []
             if str(a).lower().endswith((".html", ".htm"))]

    def _html_para(nombre_js):
        base = str(nombre_js).replace("\\", "/").split("/")[-1]
        for h in htmls:
            texto_h = _leer_texto_ws(h)
            if base in texto_h:
                return texto_h
        return _leer_texto_ws(htmls[0]) if htmls else ""

    for nombre in archivos or []:
        nombre = str(nombre)
        ext = os.path.splitext(nombre)[1].lower()
        texto = _leer_texto_ws(nombre)
        if not texto.strip():
            continue
        if ext == ".js":
            try:
                from services.tools import verificador_js
                if not verificador_js.node_disponible():
                    continue
                resultado = verificador_js.verificar_js(
                    texto, _html_para(nombre)
                    or verificador_js.buscar_html_referencia(nombre),
                    ticks=ticks_arnes)
            except Exception:
                resultado = None
            if resultado is None:
                continue
            ok, detalle = resultado
            if not ok and _es_error_truncado(detalle) and generar is not None:
                if _autocontinuar_archivo(nombre, generar, tr, paso,
                                          debe_detenerse):
                    resultado = _verificar_silencioso(nombre) or resultado
                    ok, detalle = resultado
            if not ok:
                m = re.search(r"l[íi]nea (\d+)", detalle)
                # 1) recursión infinita del patrón bucle-de-juego: arreglo
                #    mecánico (sin LLM), probado y revertible.
                if m and "call stack" in detalle.lower():
                    if _reparar_recursion_de_reinicio(nombre,
                                                      int(m.group(1)),
                                                      tr, paso):
                        ok = True
                        detalle = ("recursión infinita reparada por Python "
                                   "y verificada con Node")
                # 1b) lectura de propiedad sobre null/undefined: guardas
                #     defensivas mecánicas en cadena (probadas y revertibles).
                if not ok and m and _es_error_nulo(detalle):
                    if _reparar_nulos_en_cadena(nombre, detalle, tr, paso):
                        ok = True
                        detalle = ("crash de null reparado por Python "
                                   "(guardas defensivas) y verificado con Node")
                # 2) cirugía menor: el modelo propone solo las líneas de
                #    reemplazo; Python las aplica y reverifica con Node.
                if not ok and m and generar is not None:
                    if _corregir_error_puntual(
                            nombre, int(m.group(1)), detalle, generar, tr,
                            paso, debe_detenerse,
                            generar_alterno=generar_alterno,
                            presupuesto=presupuesto):
                        ok = True
                        detalle = "corregido por Python (edición quirúrgica)"
                # 3) ÚLTIMA RED: regeneración COMPLETA best-of-N (lógica
                #    nunca conectada no se reconstruye por líneas).
                if not ok and generar_alterno is not None:
                    if _regenerar_archivo_completo(
                            nombre, detalle, objetivo, generar_alterno,
                            _html_para(nombre)
                            or verificador_js.buscar_html_referencia(nombre),
                            tr, paso, presupuesto, debe_detenerse):
                        ver_n = _verificar_silencioso(nombre)
                        if ver_n and ver_n[0]:
                            ok = True
                            detalle = ("regenerado por Python (best-of-N) "
                                       "y verificado con Node")
            tr.verificacion(ok, f"{nombre}: {detalle}"[:300], paso)
            if not ok:
                problemas.append(f"{nombre}: {detalle}")
        elif ext == ".py":
            # Python: comprobar SINTAXIS con el intérprete del proyecto
            # (venv) o el local. Piston no tiene las dependencias del venv y
            # producía falsos "falta fastapi/uvicorn".
            import sys as _sys
            from utils.workspace import resolver_seguro
            from services.tools.ejecutar import ejecutar_sync
            interprete = _python_venv_proyecto(archivos) or _sys.executable
            ruta_abs, _b = resolver_seguro(nombre)
            if ruta_abs:
                res = ejecutar_sync(
                    f'"{interprete}" -m py_compile "{ruta_abs}"',
                    cwd=_raiz_proyecto(archivos) or ".", timeout=60)
                ok = bool(res.get("ok"))
                detalle = (res.get("stderr") or res.get("stdout")
                           or res.get("error") or "py_compile OK")[:300]
            else:
                ok, detalle = asistente_local.verificar("python", texto)
            tr.verificacion(ok, f"{nombre}: {detalle}"[:300], paso)
            if not ok:
                problemas.append(f"{nombre}: {detalle}")
        elif ext in _LENGUAJE_POR_EXT:
            # Todoterreno: Java/C/C++/C#/SQL/JSON/XML/YAML/... vía
            # Piston (compilación/ejecución real si el runtime está instalado)
            # o verificación estática específica.
            lenguaje = _LENGUAJE_POR_EXT[ext]
            try:
                ok, detalle = asistente_local.verificar(lenguaje, texto)
                if not ok and _es_falso_positivo_compilado(detalle):
                    ok = True
                    detalle = ("compila OK (sin punto de entrada main: es un "
                               "archivo de biblioteca, no un error)")
                tr.verificacion(ok, f"{nombre}: {detalle}"[:300], paso)
                if not ok:
                    problemas.append(f"{nombre}: {detalle}")
            except Exception:
                pass
    return problemas


def _parsear_variantes_reemplazo(respuesta: str, numero: int,
                                 rango_default=None) -> list:
    """[(r_ini, r_fin, cuerpo)] de una respuesta quirúrgica del modelo.

    Acepta una variante suelta o varias separadas por 'VARIANTE n:'.
    Cada variante lleva 'DESDE n HASTA m:' + código de reemplazo.
    """
    texto = protocolo.limpiar_bloques(respuesta or "").strip()
    bloques = _bloques_codigo(texto, incluir_incompletos=False)
    if bloques:
        texto = max((c for _l, c in bloques), key=len).strip()
    trozos = re.split(r"(?im)^\s*VARIANTE\s*\d+\s*:?\s*$", texto)
    if len(trozos) <= 1:
        trozos = [texto]
    variantes = []
    for trozo in trozos:
        trozo = trozo.strip()
        if not trozo:
            continue
        m = re.match(r"(?is)DESDE\s+(\d+)\s+HASTA\s+(\d+)\s*:?\s*", trozo)
        if m:
            r_ini, r_fin = int(m.group(1)), int(m.group(2))
            cuerpo = trozo[m.end():].strip("\n")
        else:
            r_ini, r_fin = rango_default or (numero, numero)
            cuerpo = trozo
        if cuerpo:
            variantes.append((r_ini, r_fin, cuerpo))
    return variantes


def _reparar_recursion_de_reinicio(nombre, numero, tr, paso) -> bool:
    """Arreglo MECÁNICO del patrón de recursión infinita de bucle de juego.

    Patrón genérico (tetris, snake, pong... todo juego con bucle):
        function F() {
            if (!V) { V = ...; ... }   // guardia de inicio diferido
            ...
            } else { ...; F(); }       // re-entrada SÍNCRONA sin resetear V
        }
    La re-entrada síncrona sin resetear V revienta el stack (el navegador se
    congela). Arreglo: ``V = null;`` antes de cada auto-llamada síncrona que
    no lo tenga. SOLO se aplica cuando Node ya PROBÓ el crash (RangeError en
    esa línea) y el resultado se reverifica con Node; si no pasa, se revierte.
    """
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    lec = leer_archivo_ws(nombre)
    if not lec.get("ok"):
        return False
    texto = lec.get("texto", "")
    lineas = texto.splitlines()
    rango = _rango_funcion_contenedora(lineas, numero)
    if not rango:
        return False
    ini, fin = rango
    cuerpo = lineas[ini - 1:fin]
    if not cuerpo:
        return False
    m_fn = re.search(r"function\s+([A-Za-z_$][\w$]*)", cuerpo[0])
    if not m_fn:
        return False
    fn = m_fn.group(1)
    # Variable de estado de la guardia inicial: if (!V) / if (V === null)
    variable = None
    for ln in cuerpo[:8]:
        m_g = (re.search(r"if\s*\(\s*!\s*([A-Za-z_$][\w$]*)\s*\)", ln)
               or re.search(r"if\s*\(\s*([A-Za-z_$][\w$]*)\s*===?\s*null\s*\)",
                            ln))
        if m_g:
            variable = m_g.group(1)
            break
    if not variable:
        return False
    patron_llamada = re.compile(
        r"^(\s*)" + re.escape(fn) + r"\s*\(\s*\)\s*;\s*$")
    nuevas = list(lineas)
    cambiadas = 0
    for idx in range(ini, fin):  # sin la línea de la definición
        m_ll = patron_llamada.match(lineas[idx])
        if not m_ll:
            continue
        previa = lineas[idx - 1] if idx > 0 else ""
        if variable in previa and "=" in previa:
            continue  # ya resetea antes de llamar
        nuevas[idx] = f"{m_ll.group(1)}{variable} = null;\n{lineas[idx]}"
        cambiadas += 1
    if not cambiadas:
        return False
    candidato = "\n".join(nuevas) + ("\n" if texto.endswith("\n") else "")
    res = crear_archivo_ws(nombre, candidato, sobrescribir=True)
    if not res.get("ok"):
        return False
    ver = _verificar_silencioso(nombre)
    if ver and ver[0]:
        tr.aviso(f"Python reparó la recursión infinita en {nombre}: resetea "
                 f"'{variable} = null' antes de reinvocar {fn}() "
                 f"({cambiadas} sitio(s))", paso)
        tr.verificacion(True, f"{nombre}: recursión reparada por Python y "
                        f"verificada con Node", paso)
        return True
    crear_archivo_ws(nombre, texto, sobrescribir=True)  # revertir
    return False


_FIRMAS_NULO = (
    "cannot read properties of null", "cannot read properties of undefined",
    "cannot read property",
)


def _es_error_nulo(detalle: str) -> bool:
    bajo = (detalle or "").lower()
    return any(f in bajo for f in _FIRMAS_NULO)


def _reparar_acceso_a_nulo(nombre, numero, error, tr, paso) -> bool:
    """Arreglo MECÁNICO del crash más común del modelo pequeño en JS:
    leer una propiedad de null/undefined (``Cannot read properties of null
    (reading 'X')``).

    Genérico (idioma del lenguaje, no de la tarea): localiza la variable base
    en la línea del error y añade una guarda defensiva ``if (!VAR) return;``
    al inicio de la función contenedora. SOLO se aplica con el crash ya
    probado por Node; el resultado se reverifica y se revierte si no pasa.
    """
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    m_prop = (re.search(r"reading '([^']+)'", error or "")
              or re.search(r"Cannot read property '([^']+)'", error or ""))
    if not m_prop:
        return False
    prop = m_prop.group(1)
    lec = leer_archivo_ws(nombre)
    if not lec.get("ok"):
        return False
    texto = lec.get("texto", "")
    lineas = texto.splitlines()
    if not (1 <= numero <= len(lineas)):
        return False
    linea_error = lineas[numero - 1]
    m_var = re.search(
        r"([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*\.\s*"
        + re.escape(prop) + r"\b", linea_error)
    if not m_var:
        return False
    var = re.match(r"[A-Za-z_$][\w$]*", m_var.group(1)).group(0)
    if var in ("this", "window", "document", "console", "Math", "JSON",
               "Object", "Array", "String", "Number", "Boolean"):
        return False
    rango = _rango_funcion_contenedora(lineas, numero)
    if not rango:
        return False
    idx_def = rango[0] - 1
    if "{" not in lineas[idx_def]:
        idx_def = next((k for k in range(idx_def, min(len(lineas),
                                                       idx_def + 3))
                        if "{" in lineas[k]), None)
        if idx_def is None:
            return False
    guarda = f"if (!{var}) {{ return; }}"
    linea_def = lineas[idx_def]
    if f"if (!{var})" in linea_def or any(
            f"if (!{var})" in lineas[k]
            for k in range(idx_def + 1, min(len(lineas), idx_def + 3))):
        return False  # la guarda ya existe
    # ¿La función abre Y cierra en la misma línea? (function f() { ... })
    pos_llave = linea_def.find("{")
    profundidad = 0
    cierra_en_def = False
    for ch in linea_def[pos_llave:]:
        if ch == "{":
            profundidad += 1
        elif ch == "}":
            profundidad -= 1
        if profundidad == 0:
            cierra_en_def = True
            break
    if cierra_en_def:
        # Guarda DENTRO de las llaves, en la misma línea.
        nueva_linea = (linea_def[:pos_llave + 1] + " " + guarda + " "
                       + linea_def[pos_llave + 1:])
        nuevas = (lineas[:idx_def] + [nueva_linea] + lineas[idx_def + 1:])
    else:
        nuevas = (lineas[:idx_def + 1] + ["    " + guarda]
                  + lineas[idx_def + 1:])
    candidato = "\n".join(nuevas) + ("\n" if texto.endswith("\n") else "")
    res = crear_archivo_ws(nombre, candidato, sobrescribir=True)
    if not res.get("ok"):
        return False
    ver = _verificar_silencioso(nombre)
    if ver and ver[0]:
        tr.aviso(f"Python añadió una guarda defensiva en {nombre}: "
                 f"'if (!{var}) return;' (crash al leer '{prop}' de null)",
                 paso)
        tr.verificacion(True, f"{nombre}: crash de null reparado por Python "
                        f"y verificado con Node", paso)
        return True
    if ver and ver[1][:80] != (error or "")[:80]:
        # Este crash concreto YA se resolvió; queda otro error distinto.
        # La guarda es progreso real: se CONSERVA (nunca empeora el archivo)
        # y la cadena/puerta se ocupa del siguiente error.
        tr.aviso(f"Python añadió una guarda en {nombre} ('if (!{var}) "
                 f"return;'): ese crash quedó resuelto. Queda: "
                 f"{ver[1][:110]}", paso)
        return False
    crear_archivo_ws(nombre, texto, sobrescribir=True)  # sin progreso: revertir
    return False


def _reparar_nulos_en_cadena(nombre, error, tr, paso, maximo: int = 3) -> bool:
    """Encadena varias guardas defensivas en la misma pasada: los juegos del
    modelo pequeño suelen leer null en 2-3 funciones seguidas (la pieza no
    existe todavía). Devuelve True si el archivo termina verificado OK."""
    actual = error or ""
    for _intento in range(maximo):
        m = re.search(r"l[íi]nea (\d+)", actual)
        if not m or not _es_error_nulo(actual):
            break
        previo = actual
        if _reparar_acceso_a_nulo(nombre, int(m.group(1)), actual, tr, paso):
            return True
        ver = _verificar_silencioso(nombre)
        if not ver:
            break
        actual = ver[1]
        if actual == previo:
            break  # sin progreso: detener la cadena
    ver = _verificar_silencioso(nombre)
    return bool(ver and ver[0])


def _variante_tramposa(cuerpo: str, lineas: list, r_ini: int, r_fin: int) -> str:
    """Detecta 'arreglos' que MUTILAN el programa para callar el error.

    Trampa típica del modelo pequeño: redefinir la función fallida como un
    stub vacío fuera de su sitio (shadowing) — Node ya no truena, pero el
    programa queda muerto. Se rechaza la variante si redefine una función
    que ya existe fuera del rango reemplazado.
    """
    if re.fullmatch(r"<[^>]{0,80}>", (cuerpo or "").strip()):
        return "es un marcador de posición (<...>), no código real"
    resto = "\n".join(lineas[:r_ini - 1] + lineas[r_fin:])
    for m in re.finditer(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(", cuerpo or ""):
        nombre_fn = m.group(1)
        if re.search(r"\bfunction\s+" + re.escape(nombre_fn) + r"\s*\(",
                     resto):
            return (f"redefine '{nombre_fn}' que ya existe en el archivo "
                    f"(mutila el programa en vez de arreglarlo)")
    return ""


def _rango_funcion_contenedora(lineas: list, numero: int):
    """(ini, fin) 1-based de la función que contiene la línea ``numero``.

    Heurística sencilla (búsqueda hacia arriba de la definición + balance de
    llaves): suficiente para pedirle al modelo que reescriba la FUNCIÓN
    COMPLETA, la unidad de código que mejor maneja.
    """
    if not (1 <= numero <= len(lineas)):
        return None
    ini = None
    patron_fn = re.compile(r"\bfunction\s+[A-Za-z_$][\w$]*\s*\(")
    patron_arrow = re.compile(
        r"(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=\s*(?:function|\([^)]*\)\s*=>)")
    for i in range(numero - 1, -1, -1):
        if patron_fn.search(lineas[i]) or patron_arrow.search(lineas[i]):
            ini = i
            break
    if ini is None:
        return None
    profundidad = 0
    abierto = False
    for j in range(ini, len(lineas)):
        for ch in lineas[j]:
            if ch == "{":
                profundidad += 1
                abierto = True
            elif ch == "}":
                profundidad -= 1
        if abierto and profundidad <= 0:
            return (ini + 1, j + 1)
    return None


def _corregir_error_puntual(nombre, numero, error, generar, tr, paso,
                            debe_detenerse=None, max_intentos=None,
                            radio: int = 6, generar_alterno=None,
                            presupuesto=None):
    """Cirugía menor con Node como ORÁCULO (generar → probar → revertir).

    Pedirle al modelo pequeño un [TOOL: editar] bien formado suele fallar; en
    cambio se le da bien COMPLETAR código. Python le muestra el error real y
    el código numerado alrededor y le pide variantes de reemplazo; las prueba
    una por una con verificación Node real y SE QUEDA con la que pase. Si
    ninguna pasa, revierte al estado anterior (el archivo NUNCA queda peor) y
    reintenta mostrándole al modelo sus variantes fallidas.

    Diversidad: la ronda 1 usa la generación normal (temperatura 0); las
    rondas siguientes usan ``generar_alterno`` (temperatura alta), porque a
    temperatura 0 el modelo pequeño repite exactamente el mismo fallo.
    El presupuesto (candidatos/rondas/segundos) viene de las constantes de
    módulo y del estado de equipo lento; en equipo lento se reduce a 1
    candidato por ronda.
    """
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    if generar is None:
        return False
    pres = presupuesto or {}
    rondas = (int(max_intentos) if max_intentos is not None
              else int(pres.get("max_rondas") or MAX_RONDAS_CIRUGIA))
    candidatos_por_ronda = int(pres.get("max_candidatos")
                               or MAX_CANDIDATOS_POR_RONDA)
    segundos_ronda = float(pres.get("segundos_por_ronda")
                           or SEGUNDOS_MAX_POR_RONDA)
    bajo_error = (error or "").lower()
    es_recursion = "recursi" in bajo_error or "call stack" in bajo_error
    fallidos = []
    for intento in range(1, rondas + 1):
        if _cumple(debe_detenerse):
            return False
        t_ronda = time.monotonic()
        # Ronda 1: generación normal (temp 0). Rondas siguientes: canal
        # alterno (temperatura alta) para obtener variantes DISTINTAS.
        gen = (generar if (intento == 1 or generar_alterno is None)
               else generar_alterno)
        lec = leer_archivo_ws(nombre)
        if not lec.get("ok"):
            return False
        texto_original = lec.get("texto", "")
        lineas = texto_original.splitlines()
        if not (1 <= numero <= len(lineas)):
            return False
        # Desde el 2º intento se pide la FUNCIÓN COMPLETA (la unidad que el
        # modelo pequeño maneja mejor); Python calcula su rango exacto.
        rango_fn = (_rango_funcion_contenedora(lineas, numero)
                    if intento >= 2 else None)
        if rango_fn:
            ini = max(1, rango_fn[0] - 2)
            fin = min(len(lineas), rango_fn[1] + 2)
        else:
            # En recursión el inicio de la función suele estar lejos de la
            # línea donde revienta el stack: ampliar la ventana hacia arriba.
            radio_up = 30 if es_recursion else radio
            ini = max(1, numero - radio_up)
            fin = min(len(lineas), numero + radio)
        ctx = "\n".join(
            f"{i:4d}| {lineas[i - 1]}" + ("   <<<< ERROR AQUÍ"
                                          if i == numero else "")
            for i in range(ini, fin + 1))
        pista_recursion = (
            "\n\nPISTA (recursión infinita): la función se llama a sí misma "
            "sin que nada cambie. Mira ARRIBA el inicio de la función: casi "
            "siempre falta RESETEAR una variable de estado antes de la "
            "llamada recursiva, o falta un return.\n"
            "Ejemplo GENÉRICO (no es tu código, es el patrón):\n"
            "  ROMPE:  } else { limpiar(); ciclo(); }\n"
            "  CURA:   } else { limpiar(); estadoActual = null; ciclo(); }\n"
            "Busca la variable que la función comprueba al inicio (p. ej. "
            "'if (!estado) {...}') y resétala ANTES de la llamada recursiva."
            if es_recursion else "")
        aviso_intento = ""
        if fallidos:
            aviso_intento = (
                "\n\nTUS VARIANTES ANTERIORES FALLARON (probadas de verdad):\n"
                + "\n".join(fallidos[-4:])
                + "\nPropón variantes DISTINTAS. Si el arreglo puntual no "
                  "basta, reemplaza la FUNCIÓN COMPLETA que contiene el error "
                  "(DESDE su línea 'function ...' HASTA su '}' de cierre).")
        msgs = [
            {"role": "system", "content": (
                "Eres un corrector quirúrgico de código. Recibes un error de "
                "ejecución REAL (detectado al ejecutar con Node) y el código "
                "numerado alrededor. Propón 2 o 3 VARIANTES de arreglo: cada "
                "variante en su propia sección 'VARIANTE n:' con primera "
                "línea 'DESDE n HASTA m:' (rango exacto de líneas que "
                "reemplazas) y debajo el código de reemplazo (sin números de "
                "línea, sin cercas ```, sin explicaciones). Python las "
                "probará una por una y se quedará con la que elimine el error. "
                "Cambia lo MÍNIMO indispensable.")},
            {"role": "user", "content": (
                f"Archivo: {nombre}\n"
                f"Error real al ejecutar con Node: {error[:400]}\n\n"
                f"Código (líneas {ini} a {fin}):\n{ctx}"
                f"{pista_recursion}{aviso_intento}\n\n"
                + (f"Reescribe la FUNCIÓN COMPLETA (líneas {rango_fn[0]} a "
                   f"{rango_fn[1]}) ya corregida, sin omitir ninguna parte. "
                   f"Primera línea de cada variante: DESDE {rango_fn[0]} "
                   f"HASTA {rango_fn[1]}:"
                   if rango_fn else
                   "Tu respuesta (VARIANTE 1: / DESDE n HASTA m: / "
                   "código...):"))},
        ]
        try:
            respuesta = gen(msgs) or ""
        except Exception:
            return False
        probadas = 0
        for r_ini, r_fin, cuerpo in _parsear_variantes_reemplazo(
                respuesta, numero, rango_default=rango_fn):
            # El modelo puede copiar los números de línea del contexto.
            cuerpo = protocolo.quitar_numeros_de_linea(cuerpo)
            if probadas >= candidatos_por_ronda:
                break
            if time.monotonic() - t_ronda > segundos_ronda:
                tr.aviso("Presupuesto de tiempo de la ronda quirúrgica "
                         "agotado; se deja el archivo en su estado sano", paso)
                break
            limite_lineas = 80 if rango_fn else 40
            if (len(cuerpo.splitlines()) > limite_lineas
                    or not (1 <= r_ini <= r_fin <= len(lineas))):
                continue
            trampa = _variante_tramposa(cuerpo, lineas, r_ini, r_fin)
            if trampa:
                fallidos.append(f"- DESDE {r_ini} HASTA {r_fin}: RECHAZADA, "
                                f"{trampa}")
                tr.aviso(f"Python rechazó una variante tramposa en {nombre}: "
                         f"{trampa}", paso)
                continue
            probadas += 1
            nuevas = (lineas[:r_ini - 1] + cuerpo.splitlines()
                      + lineas[r_fin:])
            texto_nuevo = "\n".join(nuevas)
            if texto_original.endswith("\n"):
                texto_nuevo += "\n"
            res = crear_archivo_ws(nombre, texto_nuevo, sobrescribir=True)
            if not res.get("ok"):
                continue
            ver = _verificar_silencioso(nombre)
            if ver and ver[0]:
                tr.aviso(f"Python corrigió {nombre} en cirugía menor "
                         f"(líneas {r_ini}-{r_fin}, intento {intento}) y "
                         f"Node lo verifica OK", paso)
                tr.verificacion(True, f"{nombre}: corregido por Python "
                                f"(edición quirúrgica) y verificado con Node",
                                paso)
                return True
            # Nunca dejar el archivo peor: revertir al estado pre-cirugía.
            crear_archivo_ws(nombre, texto_original, sobrescribir=True)
            detalle_ver = (ver[1][:120] if ver else "sin cambio")
            fallidos.append(f"- DESDE {r_ini} HASTA {r_fin} "
                            f"({cuerpo[:80]!r}) → sigue: {detalle_ver}")
            tr.aviso(f"Python probó una variante en {nombre} y la revirtió "
                     f"(no pasaba la verificación)", paso)
        if not probadas:
            return False
    return False


_MARCADORES_ESQUELETO = (
    "todo:", "fixme", "placeholder", "aqui va", "aquí va", "tu codigo",
    "tu código", "your code", "completa esta", "completar esta",
    "implementar aqui", "implementar aquí", "pending implementation",
    "esqueleto", "code here",
)


def _chequear_completitud(archivos: list) -> list:
    """Detecta proyectos a MEDIAS: funciones vacías y marcadores de código
    por completar. Un esqueleto no truena en Node pero tampoco funciona:
    la completitud también se verifica (genérico, cualquier lenguaje/tarea).
    """
    problemas = []
    for nombre in archivos or []:
        nombre = str(nombre)
        ext = os.path.splitext(nombre)[1].lower()
        if ext not in (".js", ".py", ".css", ".html", ".htm", ".java", ".ts"):
            continue
        texto = _leer_texto_ws(nombre)
        if not texto.strip():
            continue
        # 1) marcadores de "aquí falta código" en comentarios
        for i, linea in enumerate(texto.splitlines(), start=1):
            bajo = linea.strip().lower()
            es_comentario = bajo.startswith(("//", "#", "/*", "*", "<!--"))
            if es_comentario and any(m in bajo for m in _MARCADORES_ESQUELETO):
                problemas.append(
                    f"{nombre}: línea {i}: comentario de código incompleto "
                    f"(«{linea.strip()[:70]}»): impleméntalo de verdad con "
                    f"la tool editar.")
                break  # uno por archivo basta
        # 2) funciones con cuerpo vacío en JS (esqueletos clásicos)
        if ext == ".js":
            vacias = re.findall(
                r"function\s+([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*"
                r"\{\s*(?://[^\n]*\n\s*)*\}", texto)
            if vacias:
                problemas.append(
                    f"{nombre}: hay {len(vacias)} función(es) VACÍA(S) "
                    f"({', '.join(vacias[:4])}): el proyecto está a medias; "
                    f"impleméntalas completas con la tool editar.")
    return problemas[:4]


def _puerta_de_calidad(archivos: list, tr, paso, generar=None,
                       debe_detenerse=None, generar_alterno=None,
                       presupuesto=None, objetivo="", es_api=False) -> list:
    """Revisión FINAL antes de entregar: primero Python arregla todo lo
    mecánico (ensamblar archivos, canvas, etiquetas) y después verifica de
    verdad (consistencia cruzada + Node/Piston), auto-completando código
    cortado si hace falta. Devuelve problemas restantes; lista vacía =
    proyecto entregable.

    ``es_api``: en Modo API código se añade la verificación de entrega extra
    (contrato de clases CSS↔JS y de handlers realmente definidos)."""
    _auto_ensamblar_proyecto(archivos, tr, paso)
    _auto_corregir_consistencia(archivos, tr, paso)
    problemas = _chequear_consistencia_proyecto(archivos)
    problemas += _chequear_completitud(archivos)
    if es_api:
        # Rigor extra en modo API: nada de entregar una página que "compila"
        # pero cuyos estilos/clases o eventos no están enlazados.
        problemas += _verificacion_entrega_api(archivos, tr, paso)
    problemas += _verificacion_final_archivos(archivos, tr, paso, generar,
                                              debe_detenerse,
                                              generar_alterno, presupuesto,
                                              objetivo)
    if not problemas and es_api:
        # Verificación REAL del proyecto: build, tests y smoke run con la
        # receta detectada. Si no hay evidencia, no se entrega.
        problemas += _verificacion_ejecutable(archivos, tr, paso)
        if not problemas and VISUAL_GATE_ACTIVO:
            # Interacción real con la UI web (Playwright): botones, campos,
            # errores de consola y recursos que no cargan.
            problemas += _verificacion_ui_web(archivos, tr, paso)
    if not problemas and VISUAL_GATE_ACTIVO:
        # Con el código ya válido, se mira la página REAL (capturas + visión):
        # un canvas vacío o una página rota no se entrega.
        problemas += _verificacion_visual_proyecto(archivos, tr, paso,
                                                   presupuesto)
    # dedupe conservando orden
    vistos = set()
    unicos = []
    for p in problemas:
        clave = p[:120]
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(p)
    return unicos[:8]


def _contexto_lineas(nombre: str, numero: int, radio: int = 3) -> str:
    """Fragmento numerado alrededor de la línea del error (feedback rico)."""
    texto = _leer_texto_ws(nombre)
    if not texto or not numero:
        return ""
    lineas = texto.splitlines()
    ini = max(0, numero - radio - 1)
    fin = min(len(lineas), numero + radio)
    partes = []
    for i in range(ini, fin):
        marca = "   <<<< ERROR AQUÍ" if i + 1 == numero else ""
        partes.append(f"{i + 1:4d}| {lineas[i]}{marca}")
    return "\n".join(partes)


def _python_venv_proyecto(archivos: list) -> str:
    """Intérprete del venv del proyecto (venv/ o .venv/), si existe."""
    raiz = _raiz_proyecto(archivos)
    try:
        from utils.workspace import resolver_seguro
        for rel in ("venv/Scripts/python.exe", ".venv/Scripts/python.exe",
                    "venv/bin/python", ".venv/bin/python"):
            candidato = (os.path.join(raiz, rel)
                         if raiz not in ("", ".") else rel)
            ruta, _b = resolver_seguro(candidato)
            if ruta and os.path.isfile(ruta):
                return ruta
    except Exception:
        pass
    return ""


def _raiz_proyecto(archivos: list) -> str:
    """Carpeta común de los archivos tocados (para build/tests)."""
    carpetas = []
    for a in archivos or []:
        partes = str(a).replace("\\", "/").split("/")[:-1]
        if partes:
            carpetas.append(partes)
    if not carpetas:
        return "."
    comun = os.path.commonprefix(carpetas)
    return "/".join(comun) if comun else "."


def _evidencia_tool(tr, nombres, paso, ventana: int = 8) -> str:
    for ev in reversed(getattr(tr, "eventos", [])[-60:]):
        if (ev.get("tipo") == "tool_fin" and ev.get("ok")
                and ev.get("nombre") in nombres):
            try:
                if paso - int(ev.get("paso") or 0) <= ventana:
                    return str(ev.get("nombre"))
            except (TypeError, ValueError):
                return str(ev.get("nombre"))
    return ""


def _es_proyecto_servidor(archivos: list) -> bool:
    """¿El proyecto se sirve con FastAPI/Flask/Express (no es HTML estático)?"""
    rutas = [str(a).replace("\\", "/").lower() for a in (archivos or [])]
    if any("/templates/" in a or a.startswith("templates/") for a in rutas):
        return True
    texto = ""
    for a in (archivos or []):
        if str(a).lower().endswith((".py", ".js", ".ts")):
            texto += "\n" + _leer_texto_ws(str(a))
    return bool(re.search(
        r"\b(fastapi|flask|uvicorn|django|starlette|express|nest)\b",
        texto, re.IGNORECASE))


def _url_servidor_activo() -> str:
    """URL de un servidor persistente del agente o de 8000-8010."""
    try:
        from services.tools import ejecutar as _ej
        for p in _ej.listar_procesos():
            if p.get("puerto"):
                return f"http://127.0.0.1:{int(p['puerto'])}"
    except Exception:
        pass
    try:
        from services.tools.ejecutar import _puerto_abierto
        for puerto in range(8000, 8011):
            if _puerto_abierto("127.0.0.1", puerto):
                return f"http://127.0.0.1:{puerto}"
    except Exception:
        pass
    return ""


def _verificacion_ui_web(archivos: list, tr, paso) -> list:
    """Interacción REAL con Playwright en la puerta de calidad."""
    problemas = []
    htmls = [str(a) for a in (archivos or [])
             if str(a).lower().endswith((".html", ".htm"))]
    if not htmls:
        return problemas
    es_servidor = _es_proyecto_servidor(archivos)
    url = _url_servidor_activo() if es_servidor else ""
    if es_servidor and not url:
        tr.aviso("Proyecto con servidor: no hay dashboard en ejecución; "
                 "la verificación UI debe hacerse con 'ui_web' explícito.")
        return problemas
    try:
        from services.tools import navegador as nav
        if es_servidor:
            datos = nav.ejecutar_ui(url=url, acciones=None, analizar=False,
                                    capturas=False, timeout=90)
        else:
            datos = nav.ejecutar_ui(htmls[0], acciones=None, analizar=False,
                                    capturas=False, timeout=90)
    except Exception as e:
        print(f"[UI-WEB] Playwright no disponible: {e}")
        return problemas
    if not datos or datos.get("error"):
        return problemas

    for e in (datos.get("page_errors") or [])[:3]:
        problemas.append(f"Error de JavaScript en la página: {str(e)[:300]}")
    for c in datos.get("consola") or []:
        if c.get("tipo") != "error":
            continue
        texto = str(c.get("texto") or "")
        ubic = str(c.get("ubicacion") or "")
        if "favicon" in (texto + " " + ubic).lower():
            continue
        problemas.append(f"Error de consola: {texto[:300]}")
    for r in (datos.get("requests_fallidos") or []):
        url = str(r.get("url") or "")
        if "favicon" in url.lower():
            continue
        problemas.append(f"Recurso no cargó: {r.get('metodo')} {url} "
                         f"({r.get('error')})")
    fallos = [p for p in (datos.get("pasos") or []) if not p.get("ok")]
    # El auto-smoke es un extra: sus clics no accionables son AVISOS, no
    # fallos de entrega. Solo un fallo de carga (goto) es duro.
    for f in fallos:
        if str(f.get("accion", "")).startswith("goto"):
            problemas.append(
                "La página no cargó en el navegador: "
                + str(f.get("error", ""))[:300])
            break
    if fallos:
        tr.aviso("Auto-interacción con avisos: "
                 + "; ".join(str(f.get("accion") or "?")
                             for f in fallos[:3]))
    vistos, unicos = set(), []
    for p in problemas:
        if p[:120] not in vistos:
            vistos.add(p[:120])
            unicos.append(p)
    tr.verificacion(
        not unicos,
        f"UI web Playwright: {len(datos.get('pasos') or [])} paso(s)"
        + (" todo OK" if not unicos else " con problemas"), paso)
    return unicos[:3]


def _verificacion_ejecutable(archivos: list, tr, paso) -> list:
    """Build/tests/run reales según la receta detectada (Modo API)."""
    problemas = []
    try:
        from services.tools import entorno, pruebas
        from services.tools.ejecutar import ejecutar_sync
    except Exception:
        return problemas
    raiz = _raiz_proyecto(archivos)
    datos = entorno.detectar(raiz or ".", detallado=True)
    if not datos.get("ok"):
        return problemas
    receta = datos.get("receta") or {}
    ui = datos.get("ui")

    # 1) Tests si existen (web, desktop, CLI o librería).
    if receta.get("probar"):
        salida = pruebas._h_probar({"cwd": raiz or "."})
        ok = bool(salida) and salida.startswith("OK")
        tr.verificacion(ok, (salida.splitlines()[0] if salida else "")[:300],
                        paso)
        if not ok:
            problemas.append("Los tests fallaron. Corrige y vuelve a probar:\n"
                             + salida[:1500])
            return problemas

    # 2) Build si aplica.
    for cmd in (receta.get("compilar") or [])[:1]:
        res = ejecutar_sync(cmd, cwd=raiz or ".", timeout=180)
        tr.verificacion(res.get("ok"), f"build: {cmd}", paso)
        if not res.get("ok"):
            detalle = (res.get("stderr") or res.get("stdout")
                       or res.get("error") or "")
            problemas.append(f"El build falló ({cmd}):\n{detalle[:1200]}")
            return problemas

    # 3) UI web: la interacción la verifica la puerta visual/Playwright.
    if ui == "web":
        if not receta.get("probar") and not receta.get("compilar"):
            tr.verificacion(True, "UI web: interacción verificada con Playwright",
                            paso)
        return problemas

    # 4) UI de escritorio: exigir evidencia de haberla abierto y tocado.
    if ui == "desktop":
        evidencia = _evidencia_tool(tr, ("ui_escritorio",), paso)
        if not evidencia:
            problemas.append(
                "Es una app de ESCRITORIO y no hay evidencia de ejecución: "
                "ábrela y pruébala con 'ui_escritorio' (clic, teclado, "
                "captura, assert_text) o con 'ejecutar' antes de entregar.")
            tr.verificacion(False, "sin evidencia de UI escritorio", paso)
        else:
            tr.verificacion(True, f"UI escritorio verificada con {evidencia}",
                            paso)
        return problemas

    # 5) CLI/librería sin tests: smoke run.
    if not receta.get("probar"):
        if receta.get("ejecutar"):
            cmd = receta["ejecutar"][0]
            res = ejecutar_sync(cmd, cwd=raiz or ".", timeout=20)
            if res.get("timed_out"):
                problemas.append(
                    f"'{cmd}' no terminó en 20s. Si es un servidor, usa "
                    f"'ejecutar' con segundo_plano y 'ui_web'; si es una "
                    f"app de escritorio, usa 'ui_escritorio'.")
                tr.verificacion(False, f"run: {cmd} (timeout)", paso)
            elif not res.get("ok"):
                detalle = (res.get("stderr") or res.get("stdout")
                           or res.get("error") or "")
                problemas.append(f"La ejecución falló ({cmd}):\n{detalle[:1200]}")
                tr.verificacion(False, f"run: {cmd}", paso)
            else:
                tr.verificacion(True, f"run: {cmd}", paso)
        elif not receta.get("compilar"):
            problemas.append(
                "No pude verificar ejecutando: no detecté build/test/run. "
                "Crea un punto de entrada y usa 'probar' o 'ejecutar'.")
            tr.verificacion(False, "sin receta ejecutable", paso)
    return problemas


def _verificacion_visual_proyecto(archivos: list, tr, paso,
                                  presupuesto=None) -> list:
    """Captura REAL del navegador + visión: no entregar una app que se ve
    vacía o rota. El arnés Node no ve CSS, pestañas ocultas ni tamaños
    reales; esta comprobación mira la página como el usuario."""
    problemas = []
    try:
        from services.tools import verificador_visual as vv
        if not vv.navegador_disponible():
            return problemas
        htmls = [str(a) for a in (archivos or [])
                 if str(a).lower().endswith((".html", ".htm"))]
        if not htmls:
            return problemas
        if _es_proyecto_servidor(archivos):
            # Plantilla de servidor (FastAPI/Flask): capturarla como archivo
            # estático produce 404 falsos; la prueba real es ui_web/URL.
            return problemas
        pres = presupuesto or {}
        if pres.get("lento"):
            # En equipo lento, la visión local es demasiado pesada: solo se
            # verifica visualmente si hay visión por API.
            try:
                from services.image_vision import _api_vision_activa
                if not _api_vision_activa():
                    return problemas
            except Exception:
                return problemas
        capturas = vv.capturar_pagina(
            htmls[0], max_estados=int(pres.get("visual_max_estados")
                                      or vv.VISUAL_MAX_ESTADOS))
        for cap in capturas:
            analisis = cap.get("analisis") or {}
            etiqueta = cap.get("etiqueta") or f"estado {cap.get('estado')}"
            if cap.get("png"):
                try:
                    from utils.workspace import ruta_base
                    rel = os.path.relpath(cap["png"],
                                          ruta_base()).replace("\\", "/")
                    tr.archivo("crear", rel, 0, 0, paso)
                except Exception:
                    pass
            if not analisis:
                continue
            descripcion = str(analisis.get("descripcion", ""))[:200]
            # La carga inicial solo informa (un canvas puede empezar vacío a
            # propósito); los estados con acción sí se evalúan.
            if analisis.get("renderizado") is False:
                problemas.append(
                    f"En la captura REAL del navegador ({etiqueta}) la "
                    f"página se ve vacía o rota: {descripcion}")
            elif int(cap.get("estado") or 0) > 0 and analisis.get("canvas_vacio"):
                problemas.append(
                    f"En la captura REAL del navegador ({etiqueta}) hay un "
                    f"canvas/área de dibujo VISIBLE PERO VACÍA (la acción no "
                    f"dibujó nada): {descripcion}")
            elif analisis.get("errores_visibles"):
                errores = "; ".join(str(e) for e in
                                    analisis["errores_visibles"][:2])
                problemas.append(
                    f"En la captura REAL del navegador ({etiqueta}) se ven "
                    f"errores: {errores[:200]}")
            # ESTÉTICA: si se ve bien pero es simplón/feo, se pide mejorarlo.
            if (analisis.get("renderizado") is not False
                    and not analisis.get("errores_visibles")):
                puntaje = analisis.get("puntaje")
                if (isinstance(puntaje, int)
                        and puntaje < vv.VISUAL_PUNTAJE_MINIMO):
                    criticas = "; ".join(analisis.get("criticas") or [])[:300]
                    problemas.append(
                        f"ASPECTO MEJORABLE ({etiqueta}): calidad visual "
                        f"{puntaje}/5 (mínimo {vv.VISUAL_PUNTAJE_MINIMO}). Se "
                        f"ve simplón o feo: hazlo MÁS detallado y bonito "
                        f"(composición, paleta, iluminación/sombreado, "
                        f"detalle y acabado). Críticas: {criticas}")
        if capturas:
            tr.verificacion(
                not problemas,
                f"capturas reales del navegador: {len(capturas)} estado(s), "
                + ("todo se ve bien" if not problemas
                   else "problemas visuales detectados"), paso)
    except Exception as e:
        print(f"[VISUAL] verificación visual no disponible: {e}")
    return problemas[:3]


def _lista_proyecto(tocados: list, previos: list) -> list:
    """Une los archivos tocados este turno con los del proyecto de la sesión.

    Así la captura de aprobación encuentra el HTML principal aunque en esta
    corrección solo se hayan tocado JS/CSS.
    """
    vistos = []
    for a in (tocados or []):
        if a not in vistos:
            vistos.append(a)
    for a in (previos or []):
        if a not in vistos:
            vistos.append(a)
    return vistos


def _revision_visual_humana(archivos: list, tr, paso, revisar_visual_cb):
    """Captura final del proyecto y pide al usuario APROBAR o RECHAZAR.

    Devuelve (aprobado, motivo, ruta_png). Si no hay callback/navegador/captura
    se considera aprobado (no bloquea la entrega)."""
    if not revisar_visual_cb or not VISUAL_APROBACION_ACTIVA:
        return True, "", ""
    try:
        from services.tools import verificador_visual as vv
        if not vv.navegador_disponible():
            return True, "", ""
        htmls = [str(a) for a in (archivos or [])
                 if str(a).lower().endswith((".html", ".htm"))]
        if not htmls:
            # App de escritorio: mostrar la última captura real de ui_escritorio.
            try:
                import glob
                from utils.workspace import ruta_base
                capturas_gui = sorted(
                    glob.glob(os.path.join(ruta_base(), "cache", "capturas",
                                           "gui_*.png")),
                    key=os.path.getmtime)
                if capturas_gui:
                    png = capturas_gui[-1]
                    aprobado, motivo = revisar_visual_cb(
                        png, "Captura REAL de la app de escritorio. Revisa que "
                             "la ventana y sus controles se vean bien y que el "
                             "flujo probado haya funcionado.")
                    return bool(aprobado), (motivo or ""), png
            except Exception:
                pass
            return True, "", ""
        if _es_proyecto_servidor(archivos):
            # Dashboard servido por FastAPI/Flask: capturar AHORA la raíz.
            # Nunca reutilizar web_*.png: puede ser un /api/... en JSON o una
            # captura vieja (el bug que mostró un JSON como "dashboard").
            url = _url_servidor_activo()
            if not url:
                if tr is not None:
                    tr.aviso("No hay dashboard en ejecución para la captura "
                             "final; no se ofrece aprobación visual.")
                return True, "", ""
            try:
                from services.tools import navegador as nav
                datos = nav.ejecutar_ui(
                    url=url.rstrip("/") + "/", acciones=[{"wait": 900}],
                    capturas=True, timeout=60)
                if (not datos or not datos.get("ok")
                        or datos.get("es_json")
                        or not datos.get("capturas")):
                    if tr is not None:
                        tr.aviso("La captura final no es un dashboard HTML "
                                 "válido (posible JSON/API); no se ofrece "
                                 "aprobación.")
                    return True, "", ""
                png = datos["capturas"][-1]
                aprobado, motivo = revisar_visual_cb(
                    png, "Captura FRESCA del dashboard real en " + url +
                         ". Revisa que se vea bien y que el flujo probado "
                         "haya funcionado.")
                return bool(aprobado), (motivo or ""), png
            except Exception as e:
                print(f"[VISUAL] captura fresca del dashboard falló: {e}")
                if tr is not None:
                    tr.aviso("No pude capturar el dashboard real para "
                             "aprobación.")
                return True, "", ""
        capturas = vv.capturar_pagina(htmls[0], max_estados=1, analizar=False)
        if not capturas:
            return True, "", ""
        cap = capturas[0]
        png = cap.get("png") or ""
        analisis = cap.get("analisis") or {}
        partes = []
        if analisis.get("puntaje") is not None:
            partes.append(f"Calidad estimada: {analisis['puntaje']}/5")
        if analisis.get("descripcion"):
            partes.append(str(analisis["descripcion"]))
        if analisis.get("criticas"):
            partes.append("Mejoras sugeridas: "
                          + "; ".join(analisis["criticas"]))
        aprobado, motivo = revisar_visual_cb(png, "\n".join(partes))
        return bool(aprobado), (motivo or ""), png
    except Exception as e:
        print(f"[VISUAL] revisión humana no disponible: {e}")
        return True, "", ""


def _mensaje_correccion_calidad(problemas: list) -> str:
    bloques = []
    for p in problemas[:4]:
        bloque = "- " + p
        m = re.match(r"^(.*?\.(?:js|py|html|css|java|ts)):", p)
        m_linea = re.search(r"l[íi]nea (\d+)", p)
        if m and m_linea:
            archivo, numero = m.group(1), int(m_linea.group(1))
            ctx = _contexto_lineas(archivo, numero)
            if ctx:
                bloque += ("\n  Código alrededor del error:\n"
                           + "\n".join("    " + l for l in ctx.splitlines())
                           + "\n  Corrige SOLO esa parte así (en 'nuevo' va "
                           "el código REAL, nunca texto entre <>):\n"
                           f"    [TOOL: editar | archivo: {archivo} | "
                           f"lineas: {numero}-{numero} | nuevo: ...código "
                           f"real aquí...]")
        bloques.append(bloque)
    lista = "\n".join(bloques)
    return (
        "CONTROL DE CALIDAD (Python ejecutó y revisó tu código de verdad): "
        "los archivos están guardados pero TODAVÍA NO funcionan:\n" + lista +
        "\nCorrige CADA punto con la tool editar POR LÍNEAS (como se indica "
        "arriba). NO reescribas archivos completos: solo las líneas rotas. "
        "Si el problema es visual (algo se ve vacío o no aparece), puedes "
        "reproducir el flujo con la tool 'capturar_pagina' (acciones: click "
        "en la pestaña, escribir en el campo, click en el botón) y te diré "
        "exactamente qué se ve en la captura real. Cuando no queden errores, "
        "responde al usuario con una confirmación breve, sin usar "
        "herramientas.")


def _cierre_con_problemas(archivos: list, problemas: list,
                          ultima_respuesta: str) -> str:
    """Cierre HONESTO: se agotaron las rondas de corrección y aún hay
    errores. Nunca se entrega un 'Listo' falso."""
    base = _respuesta_cierre(archivos, ultima_respuesta)
    detalle = "\n".join(f"- {p}" for p in problemas[:4])
    return (base + "\n\nAVISO IMPORTANTE: la verificación automática todavía "
            "detecta estos problemas:\n" + detalle +
            "\nDime \"corrige los errores\" y sigo con ello.")


# Frases del sistema que el modelo pequeño a veces REPITE como respuesta final
# (ecos del recordatorio/protocolo): nunca deben entregarse al usuario.
_ECOS_SISTEMA = (
    "continúa con el siguiente paso", "continua con el siguiente paso",
    "recordatorio de estado", "[resultado de herramienta",
    "ok marco como hecho", "plan propuesto", "[verificacion]",
    "siguiente paso pendiente",
)


def _respuesta_cierre(archivos: list, ultima_respuesta: str) -> str:
    """Respuesta final cuando Python converge el bucle (archivos ya guardados)."""
    limpia = protocolo.limpiar_bloques(ultima_respuesta or "").strip()
    # texto utilizable: prosa real, sin cercas ni restos del protocolo
    palabras = [w for w in re.split(r"\W+", limpia.lower()) if len(w) >= 3]
    bajo = limpia.lower()
    util = (bool(palabras) and len(palabras) >= 3
            and "```" not in limpia and "[TOOL" not in limpia.upper()
            and "[RESULTADO" not in limpia.upper()
            and not any(eco in bajo for eco in _ECOS_SISTEMA)
            and not _anuncia_continuacion(limpia))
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

# Quejas/fallos: si el usuario dice que algo NO funciona, es una corrección
# del proyecto existente aunque no use un verbo de edición explícito.
_SEÑALES_PROBLEMA = (
    "no funciona", "no funcina", "no sirve", "no corre", "no carga",
    "no se ve", "no aparece", "no anda", "no va", "esta mal", "está mal",
    "falla", "falló", "fallo", "se rompió", "se rompio", "rompiste",
    "se ve mal", "se ve raro", "está roto", "esta roto", "no responde",
    "no hace nada", "cuadrado negro", "pantalla negra", "broken",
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
    """True si la petición actual edita el proyecto de la sesión previa.

    El llamante ya comprobó que hay archivos en la sesión previa. Antes se
    exigía solapamiento de palabras, así que "corrígelo" o "no funciona" NO se
    trataban como corrección del proyecto y el modelo trabajaba a ciegas (sin
    el contenido actual de los archivos). Ahora cualquier verbo de edición,
    queja de fallo o referencia al proyecto cuenta como continuación.
    """
    low = _sin_acentos(objetivo).lower()
    señales = (_VERBOS_EDICION_SEGUIMIENTO + _SEÑALES_PROBLEMA
               + _REFERENCIAS_PROYECTO)
    return any(_sin_acentos(s) in low for s in señales)


def _inyeccion_archivos_proyecto(archivos: list, max_por_archivo: int = 40000,
                                 max_total: int = 150000) -> str:
    """Contenido actual de los archivos del proyecto, con líneas numeradas.

    Los números de línea permiten que el modelo edite con
    ``[TOOL: editar | archivo: X | lineas: 10-20 | nuevo: ...]`` sin tener
    que citar texto exacto (mucho más fácil para un modelo pequeño).
    """
    partes = []
    total = 0
    for nombre in archivos[:12]:
        texto = _leer_texto_ws(str(nombre))
        if not texto:
            continue
        lineas = texto.splitlines()
        if len(texto) > max_por_archivo:
            # conservar cabeza y cola (los edits típicos están en ambos extremos)
            cabeza = lineas[:max(10, len(lineas) // 2)]
            cola = lineas[-max(10, len(lineas) // 4):]
            numeradas = [(i + 1, l) for i, l in enumerate(cabeza)]
            numeradas.append((-1, "[...líneas intermedias omitidas; si las "
                                   "NECESITAS usa leer con lineas: X-Y ...]"))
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
            "usuario es sobre ESTOS archivos: modifícalos con la tool editar "
            "(ya tienes su contenido aquí; puedes releerlos si lo necesitas). "
            "Dos formas de editar:\n"
            "  a) POR LÍNEAS (preferida): [TOOL: editar | archivo: juego.js | "
            "lineas: 45-50 | nuevo: ...] usando los números de la izquierda "
            "(NO incluyas los números ni la barra en el texto nuevo).\n"
            "  b) Por texto exacto: anterior: ... | nuevo: ...\n"
            "Puedes leer completo o por rangos (lineas: X-Y) las veces que "
            "haga falta; nada te impide releer.\n"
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
                   objetivo: str = "", generar_alterno=None,
                   presupuesto=None, es_api: bool = False,
                   revisar_visual_cb=None) -> dict:
    """Ejecuta el bucle. Devuelve {respuesta, pasos, plan, eventos, agotado, archivos}.

    ``generar_alterno``: canal opcional con OTRA temperatura para los reintentos
    quirúrgicos (a temperatura 0 el modelo pequeño repite el mismo fallo).
    ``presupuesto``: inyectable (tests); por defecto se deriva del estado de
    rendimiento persistido (cache/rendimiento.json).
    ``es_api``: True en Modo API código (modelo grande). Activa la verificación
    de entrega extra (contrato de clases CSS↔JS y handlers enlazados).
    """
    registrar_catalogo()
    tr = Traza(emitir=emitir)

    presupuesto = presupuesto if isinstance(presupuesto, dict) \
        else _presupuesto_inicial()

    def generar_medido(msgs):
        t_gen = time.monotonic()
        try:
            return generar(msgs)
        finally:
            _registrar_generacion(presupuesto, time.monotonic() - t_gen)

    def alterno_medido(msgs):
        fn = generar_alterno if generar_alterno is not None else generar
        t_gen = time.monotonic()
        try:
            return fn(msgs)
        finally:
            _registrar_generacion(presupuesto, time.monotonic() - t_gen)

    # Plan: el que traiga el caller > el persistido en cache/plan.json > vacío.
    plan_proporcionado = plan is not None
    if plan is None:
        plan_cache = cache_proyecto.cargar_plan_dict()
        # Cargar TAMBIÉN un plan completo: la sesión debe conservarlo y la
        # UI mostrarlo; no solo se carga cuando hay pendientes.
        plan = (Plan.from_dict(plan_cache)
                if plan_cache and plan_cache.get("items") else Plan())
    p = plan

    scratch = list(mensajes)

    # Modo API: reconocer el entorno ANTES de escribir. La receta evita que el
    # modelo invente comandos o entregue sin compilar/probar.
    if es_api:
        try:
            from services.tools import entorno as _entorno_mod
            _datos_entorno = _entorno_mod.detectar("", detallado=True)
            if _datos_entorno.get("ok"):
                _texto_entorno = _entorno_mod.receta_texto(_datos_entorno)
                if _texto_entorno:
                    scratch.append({"role": "system", "content": (
                        "ENTORNO DEL PROYECTO (detectado automáticamente; "
                        "úsalo para verificar de verdad):\n"
                        + _texto_entorno + "\n\n"
                        "Si falta un runtime, usa [TOOL: instalar | lenguajes: "
                        "...] (pide confirmación) o [TOOL: ejecutar | comando: "
                        "...]. No entregues sin build, tests y UI comprobados.")})
                    tr.contexto("Entorno detectado: "
                                + ", ".join(_datos_entorno.get("lenguajes") or [])
                                + " · UI " + str(_datos_entorno.get("ui")), 0)
        except Exception as e:
            print(f"[ENTORNO] no pude detectar el proyecto: {e}")

    es_construccion = _es_tarea_construccion(objetivo)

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

    # Si el usuario RETOMÓ una sesión del historial (combobox), el siguiente
    # turno SIEMPRE continúa esa sesión, aunque el texto no parezca follow-up.
    try:
        if cache_proyecto.consumir_marcador_continuacion():
            es_seguimiento = True
            es_construccion = True
    except Exception:
        pass

    # Un follow-up que modifica un proyecto existente ES trabajo de
    # construcción: activa las guardas de cierre/rescate aunque el mensaje del
    # usuario ("continúa", "ya faltó tal cosa") no traiga señal explícita.
    if es_seguimiento:
        es_construccion = True
    elif es_construccion:
        # Proyecto NUEVO: se crea una sesión nueva en el historial (se guarda
        # automáticamente al terminar el turno) y el plan anterior NO se hereda.
        try:
            cache_proyecto.nueva_sesion(objetivo, canal="tecnico")
        except Exception:
            pass
        if not plan_proporcionado:
            p = Plan()

    # Pintar el plan SOLO después de decidir si es continuación o proyecto
    # nuevo (un plan viejo completo no debe aparecer en una obra nueva).
    if p.items:
        tr.plan(p.items, 0)
        pendientes_plan = sum(1 for it in p.items if not it["hecho"])
        if pendientes_plan:
            tr.contexto(f"Continuando plan guardado: "
                        f"{pendientes_plan} pendiente(s)", 0)

    # Memoria del proyecto (cache/). En un proyecto NUEVO distinto al de la
    # sesión anterior, la memoria completa CONFUNDE al modelo pequeño (cree
    # que debe seguir con el proyecto viejo): se sustituye por una aclaración
    # corta de "no toques los archivos anteriores".
    resumen_cache = cache_proyecto.resumen_para_prompt()
    if es_construccion and not es_seguimiento and sesion_previa.get("archivos"):
        previos = ", ".join(str(a) for a in sesion_previa["archivos"][:6])
        scratch.append({"role": "system", "content": (
            "ATENCIÓN: en esta carpeta existe OTRO proyecto anterior ("
            + previos + "). La petición actual es un proyecto NUEVO e "
            "independiente: crea archivos NUEVOS con nombres propios del "
            "nuevo proyecto (por ejemplo snake.html y snake.js). NO "
            "modifiques NI sobrescribas los archivos del proyecto anterior.")})
        tr.contexto("Proyecto nuevo: se aclaró no tocar el proyecto anterior",
                    0)
    elif resumen_cache:
        scratch.append({"role": "system",
                        "content": ("MEMORIA DEL PROYECTO (carpeta cache/ del "
                                    "workspace). Úsala para retomar el trabajo:\n"
                                    + resumen_cache)})
        tr.contexto("cache del proyecto cargada", 0)

    if es_seguimiento:
        # Contexto explícito de RETOMAR: el modelo no debe empezar de cero.
        _archivos_prev = [str(a) for a in (sesion_previa.get("archivos") or [])]
        _pend = [it.get("texto", "") for it in p.items if not it.get("hecho")]
        retomar = (
            "RETOMANDO PROYECTO EXISTENTE (no empieces de cero). "
            "Archivos del proyecto: " + ", ".join(_archivos_prev[:12]) + ". "
            + ("Continúa desde el estado actual; el plan tiene pendientes: "
               + "; ".join(_pend[:8]) + ". " if _pend else "")
            + "Aplica cambios sobre lo que ya existe (editar); solo crea algo "
              "nuevo si de verdad falta.")
        scratch.append({"role": "system", "content": retomar})
        tr.contexto("Retomando proyecto existente", 0)
        inyeccion = _inyeccion_archivos_proyecto(sesion_previa["archivos"])
        if inyeccion:
            scratch.append({"role": "system", "content": inyeccion})
            tr.contexto("Archivos del proyecto inyectados (edición directa)", 0)
    ultima_respuesta = ""
    archivos_tocados = []
    carpeta_activa = ""
    contenidos_guardados = []
    ultimo_resultado = ""
    ultima_tool = None
    repetidas = 0
    ultima_firma_escritura = None
    escrituras_identicas = 0
    ultima_firma_lectura = None
    lecturas_repetidas = 0
    pasos_solo_lectura = 0
    fallo_generacion = False
    rechazos_visuales = 0
    esperando_cambio_visual = False
    esperas_cambio_visual = 0
    ultima_firma_error = None
    archivos_rotos = {}
    fallos_verif = {}
    reintentos_llamada = 0
    continuaciones_truncado = 0
    salidas_falsas = 0
    narraciones = 0
    rechazos = 0
    correcciones_consistencia = 0
    pidio_plan = bool(p.items)
    ultimo_paso_con_progreso = 0
    convergido = False
    servidor_codigo_tocado = False
    servidor_reiniciado = False
    paso_actual = 0

    for paso in range(1, max_pasos + 1):
        if _cumple(debe_detenerse):
            break
        paso_actual = paso
        tr.iteracion(paso, f"Paso {paso} de {max_pasos}", paso)
        # El presupuesto de continuaciones es POR PASO (cada generación puede
        # cortarse; agotarlo en el paso 1 condenaba a todos los demás).
        continuaciones_truncado = 0

        # Asistencia al local: reinyectar estado si se está olvidando (🧭).
        if paso > 1:
            pendientes_n = sum(1 for it in p.items if not it["hecho"])
            if asistente_local.necesita_recordatorio(
                    len(scratch), sum(len(str(m.get("content", ""))) for m in scratch),
                    repetidas, pendientes_n):
                recordatorio = asistente_local.construir_recordatorio(
                    objetivo, p.texto(), archivos_tocados, ultimo_resultado,
                    archivos_rotos=list(archivos_rotos.keys()))
                scratch.append({"role": "system", "content": recordatorio})
                tr.contexto(recordatorio, paso)

        # Reintentos acotados e interrumpibles. Los 4xx permanentes no se repiten.
        texto = None
        ultimo_error_gen = None
        interrumpido = False
        for intento_gen in range(1, 4):
            if _cumple(debe_detenerse):
                interrumpido = True
                break
            try:
                texto = generar_medido(scratch)
                if texto is None:
                    texto = ""
                ultimo_error_gen = None
                break
            except Exception as e:
                ultimo_error_gen = e
                transitorio = getattr(e, "reintentable", _es_error_de_conexion(e))
                if not transitorio or intento_gen == 3:
                    break
                tr.evento("fase", texto=f"reconectando ({intento_gen}/3)", paso=paso)
                limite = time.monotonic() + 2 ** (intento_gen - 1)
                while time.monotonic() < limite and not _cumple(debe_detenerse):
                    time.sleep(min(0.05, max(0, limite - time.monotonic())))
        if isinstance(texto, ResultadoGeneracion) and texto.incompleto:
            interrumpido = texto.estado == "cancelado"
            ultimo_error_gen = RuntimeError(texto.error or f"Generación {texto.estado}; trabajo conservado")
            if not interrumpido:
                tr.aviso(str(ultimo_error_gen), paso)
                fallo_generacion = True
            ultima_respuesta = str(texto)
            break
        if texto is None and not interrumpido:
            tr.pensamiento(f"Se agotaron los reintentos de generación: "
                           f"{ultimo_error_gen}", paso)
            fallo_generacion = True
            break
        if interrumpido:
            break
        ultima_respuesta = texto

        limpio = protocolo.limpiar_bloques(texto).strip()
        tr.pensamiento(limpio[:400] or "(sin texto)", paso)
        narra = _anuncia_continuacion(limpio)

        # RESPUESTA CORTADA a mitad de un bloque [TOOL]: Python pide la
        # continuación exacta y la fusiona (hasta 4 veces). Sin esto, el
        # modelo reescribe todo una y otra vez y el proyecto nunca nace.
        while (_hay_llamada_incompleta(texto) and continuaciones_truncado < 4
                and not _cumple(debe_detenerse)):
            continuaciones_truncado += 1
            tr.aviso(f"La respuesta del modelo llegó cortada a mitad de una "
                     f"tool; Python pidió la continuación "
                     f"({continuaciones_truncado}/4)", paso)
            try:
                continuacion = generar_medido([
                    {"role": "system", "content": (
                        "Tu respuesta anterior se CORTÓ a mitad de un bloque "
                        "[TOOL]. Continúa EXACTAMENTE desde el último carácter "
                        "escrito: sin repetir nada anterior, sin "
                        "explicaciones, sin empezar de nuevo. Empieza directo "
                        "con lo que falta y cierra el bloque con [/TOOL] "
                        "cuando termine el contenido.")},
                    {"role": "assistant", "content": texto[-3000:]},
                    {"role": "user", "content": "Continuación exacta:"},
                ]) or ""
            except Exception:
                continuacion = ""
            if not continuacion.strip():
                break
            continuacion = asistente_local.recortar_duplicado(texto,
                                                              continuacion)
            # Concatenación DIRECTA: la continuación empieza en el carácter
            # exacto donde el proveedor cortó (añadir "\n" partiría tokens).
            texto = texto + continuacion
            ultima_respuesta = texto
            limpio = protocolo.limpiar_bloques(texto).strip()
            narra = _anuncia_continuacion(limpio)

        # Contra-argumento a la negativa del modelo pequeño ("no puedo dar
        # código completo..."): se le corrige hasta 2 veces antes de rendirse.
        if (es_construccion and rechazos < 2 and not archivos_tocados
                and es_negativa_construccion(limpio)):
            rechazos += 1
            tr.aviso(f"El modelo se negó a construir; corrigiéndolo (intento {rechazos}/2)")
            scratch.append({"role": "assistant", "content": texto})
            scratch.append({"role": "system", "content": _CONTRA_NEGATIVA})
            continue

        nativas = texto.tool_calls if isinstance(texto, ResultadoGeneracion) else []
        try:
            llamadas = texto.llamadas() if nativas else protocolo.extraer_llamadas(texto)
        except ValueError as exc:
            tr.aviso(str(exc), paso)
            scratch.append({"role": "system", "content": str(exc) + ". No se ejecutó nada; reemite la llamada completa."})
            continue
        if not llamadas:
            # Llamada INTENTADA pero incompleta (el modelo la cortó o no la
            # cerró: sin ']' ni [/TOOL]): se le pide reenvío completo en
            # formato de bloque, hasta 3 veces. Sin esto, el turno termina
            # sin hacer nada útil.
            if ("[TOOL" in texto.upper() and reintentos_llamada < 3
                    and not _cumple(debe_detenerse)):
                reintentos_llamada += 1
                tr.aviso(f"El modelo envió una tool incompleta; pidiendo "
                         f"reenvío ({reintentos_llamada}/3)", paso)
                scratch.append({"role": "assistant", "content": texto})
                scratch.append({"role": "system", "content": (
                    "Tu llamada a la herramienta quedó INCOMPLETA (sin el "
                    "cierre ']' o sin [/TOOL]) y no se pudo ejecutar. "
                    "Reenvíala COMPLETA usando el formato de bloque, que "
                    "acepta código de varias líneas:\n"
                    "[TOOL]\nnombre: editar\narchivo: juego.js\n"
                    "lineas: 45-50\nnuevo:\n...código real aquí...\n[/TOOL]\n"
                    "NO pongas el código entre ``` cercas dentro de la "
                    "llamada.")})
                continue
            # El modelo NARRA su próxima acción sin ejecutarla ("los leo",
            # "voy a revisar..."): no se corta el turno — se le exige actuar
            # (máximo 2 veces; después se respeta la salida normal).
            if narra and narraciones < 2 and not _cumple(debe_detenerse):
                narraciones += 1
                tr.aviso(f"El modelo narró su siguiente paso sin ejecutarlo; "
                         f"pidiendo acción ({narraciones}/2)", paso)
                scratch.append({"role": "assistant", "content": texto})
                scratch.append({"role": "system",
                                "content": _MENSAJO_ACTUA_YA})
                continue
            # ÚLTIMA RED: construcción sin archivos y sin tools → rescata el
            # código completo (cercas cerradas) que haya escrito en la respuesta.
            if es_construccion and not archivos_tocados:
                rescatados = _rescatar_codigo(texto, objetivo, tr, paso,
                                              contenidos_guardados,
                                              incluir_incompletos=False,
                                              carpeta_activa=carpeta_activa)
                if rescatados:
                    archivos_tocados.extend(rescatados)
                    texto = _respuesta_cierre(archivos_tocados, "")
            # SALIDA EN FALSO: quiso terminar sin haber creado NINGÚN archivo
            # (p. ej. solo hizo la carpeta y el plan). No se entrega: se le
            # exige construcción real (máximo 2 veces; luego cierre honesto).
            plan_terminado = bool(p.items) and all(
                it["hecho"] for it in p.items)
            if (es_construccion and not archivos_tocados and salidas_falsas < 2
                    and not _cumple(debe_detenerse)
                    and not (es_seguimiento and plan_terminado)):
                salidas_falsas += 1
                if es_seguimiento:
                    tr.aviso("El modelo quiso terminar sin CORREGIR nada; "
                             f"exigiendo la edición real ({salidas_falsas}/2)",
                             paso)
                    empuje = (
                        "ALTO: el usuario pidió CORREGIR el proyecto y todavía "
                        "NO has editado ningún archivo. Prohibido responder "
                        "solo con el diagnóstico: APLICA el arreglo AHORA con "
                        "'editar' sobre el archivo real. Usa un cambio pequeño "
                        "y exacto, por líneas:\n[TOOL: editar | archivo: X | "
                        "lineas: A-B | nuevo: ...]\n(o por texto exacto: "
                        "anterior/nuevo). Ya tienes el contenido de los "
                        "archivos; no lo releas.")
                else:
                    tr.aviso("El modelo quiso terminar sin haber creado ningún "
                             f"archivo; exigiendo construcción real "
                             f"({salidas_falsas}/2)", paso)
                    empuje = (
                        "ALTO: todavía NO has creado NINGÚN archivo del "
                        "proyecto (solo carpetas o plan). El usuario espera "
                        "código real y completo. Crea los archivos AHORA con "
                        "llamadas [TOOL] completas y cerradas con [/TOOL]; si "
                        "un archivo es muy largo, divídelo: 'crear' con la "
                        "primera parte y luego 'agregar' con el resto.")
                scratch.append({"role": "assistant", "content": texto})
                scratch.append({"role": "system", "content": empuje})
                continue
            # PUERTA DE CALIDAD: SIEMPRE corre (aunque se haya pedido parada:
            # los arreglos mecánicos no gastan generación y pueden convertir
            # un proyecto roto en funcional). Las rondas de corrección del
            # modelo solo se piden si no se está deteniendo.
            if es_construccion and archivos_tocados:
                deteniendo = _cumple(debe_detenerse)
                problemas = _puerta_de_calidad(
                    archivos_tocados, tr, paso,
                    None if deteniendo else generar_medido, debe_detenerse,
                    None if deteniendo else alterno_medido, presupuesto,
                    objetivo=objetivo, es_api=es_api)
                problemas += _problema_servidor_sin_reinicio(
                    es_api, servidor_codigo_tocado, servidor_reiniciado)
            # Sanear SIEMPRE el texto final si trae protocolo crudo o está
            # vacío (aunque no haya archivos: nunca mostrar [TOOL al usuario).
            if "[TOOL" in texto.upper() or not texto.strip():
                texto = _respuesta_cierre(archivos_tocados, texto)
            if es_construccion and archivos_tocados:
                deteniendo = _cumple(debe_detenerse)
                if (problemas and not deteniendo
                        and correcciones_consistencia
                        < _MAX_CORRECCIONES_CALIDAD):
                    correcciones_consistencia += 1
                    tr.verificacion(False, " ".join(problemas)[:280], paso)
                    scratch.append({"role": "assistant", "content": texto})
                    scratch.append({
                        "role": "system",
                        "content": _mensaje_correccion_calidad(problemas)})
                    continue
                if problemas:
                    tr.verificacion(
                        False, f"Quedan errores tras "
                        f"{correcciones_consistencia} rondas de corrección",
                        paso)
                    texto = _cierre_con_problemas(archivos_tocados, problemas,
                                                  texto)
            # APROBACIÓN HUMANA: SIEMPRE al entregar un proyecto visual.
            if (es_construccion and archivos_tocados
                    and not _cumple(debe_detenerse)
                    and rechazos_visuales < MAX_RECHAZOS_VISUALES
                    and VISUAL_APROBACION_ACTIVA
                    and revisar_visual_cb is not None):
                if (esperando_cambio_visual and not escritura_ok_paso
                        and esperas_cambio_visual < 2):
                    esperas_cambio_visual += 1
                    scratch.append({"role": "system", "content": (
                        "El usuario RECHAZÓ el resultado anterior. Aplica al "
                        "menos un cambio REAL con editar/crear antes de volver "
                        "a mostrar la captura.")})
                    continue
                aprobado, motivo, _png = _revision_visual_humana(
                    _lista_proyecto(archivos_tocados,
                                    sesion_previa.get("archivos")),
                    tr, paso, revisar_visual_cb)
                if not aprobado:
                    rechazos_visuales += 1
                    esperando_cambio_visual = True
                    esperas_cambio_visual = 0
                    tr.aviso("El usuario RECHAZÓ el resultado visual; "
                             f"obedeciendo sus indicaciones ({rechazos_visuales}/"
                             f"{MAX_RECHAZOS_VISUALES})", paso)
                    scratch.append({"role": "assistant", "content": texto})
                    scratch.append({"role": "system", "content": (
                        "El usuario RECHAZÓ el resultado. Obedece EXACTAMENTE "
                        "lo que pidió y aplícalo con editar/crear; luego "
                        "verifica. Su instrucción: "
                        + (motivo or "mejóralo (más detalle, mejor composición, "
                           "paleta, iluminación y acabado)."))})
                    continue
                esperando_cambio_visual = False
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
        reensamblados_paso = []
        # El modelo parte a veces un editar en dos llamadas complementarias:
        # Python las fusiona (menos errores, menos pasos).
        llamadas = llamadas if nativas else _fusionar_editar_complementarias(llamadas)
        # Cercas de código sueltas en la respuesta: se adjuntan a las llamadas
        # crear/agregar que vengan sin contenido (autocorrección, menos carga
        # para el modelo pequeño).
        fences = [codigo for (lang, codigo) in _bloques_codigo(texto)
                  if _bloque_es_codigo(lang, codigo)
                  and (len(codigo) >= _MIN_CHARS_RESCATE
                       or codigo.count("\n") + 1 >= _MIN_LINEAS_RESCATE)]
        fences_usados = set()
        pendientes_antes = sum(1 for it in p.items if not it["hecho"])
        # Lecturas NUEVAS (archivo/rango distinto) en este paso: reconocer el
        # terreno es progreso real (el modelo necesita leer varios archivos
        # para diagnosticar). Sin esto, 3 pasos de diagnóstico mataban la tarea.
        lecturas_nuevas_paso = 0
        lecturas_paso = 0
        for ll in llamadas:
            ll["_event_start"] = len(tr.eventos)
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
            if carpeta_activa and nombre in (
                    _TOOLS_CON_RUTA + _TOOLS_CON_SUBCARPETA
                    + _TOOLS_CON_PROYECTO):
                params = _aplicar_carpeta_activa(
                    nombre, params, carpeta_activa)
            # El handler de crear puede necesitar el objetivo real para
            # reparar/sugerir nombres de archivo con contexto.
            if nombre in ("crear", "agregar"):
                params.setdefault("_objetivo", objetivo)

            # Cortacircuitos de LECTURAS REPETIDAS: si el modelo repite la
            # MISMA lectura (mismo archivo y mismo rango) ya no es progreso:
            # se le prohíbe releer y se le exige aplicar lo que ya recibió.
            es_lectura = nombre in _TOOLS_LECTURA
            if es_lectura:
                lecturas_paso += 1
                firma_lectura = (
                    nombre,
                    str(params.get("nombre") or params.get("archivo")
                        or params.get("subcarpeta") or ""),
                    str(params.get("lineas") or ""))
                if firma_lectura == ultima_firma_lectura:
                    lecturas_repetidas += 1
                else:
                    lecturas_repetidas = 0
                    ultima_firma_lectura = firma_lectura
                    lecturas_nuevas_paso += 1
            else:
                lecturas_repetidas = 0
                ultima_firma_lectura = None

            # Guardia anti-trampa: no se marca "crear archivo X" si no existe
            # ningún archivo creado todavía (el modelo pequeño se autoengaña).
            if (nombre == "plan_marcar" and es_construccion
                    and not archivos_tocados):
                texto_item = str(params.get("texto", "")).lower()
                if any(k in texto_item for k in (
                        "crear", "archivo", "guardar", "escribir", "codigo",
                        "código", ".html", ".js", ".py", ".css", ".json")):
                    permitir = False
                    m_archivo = re.search(
                        r"([\w./\\-]+\.(?:html?|js|css|py|json|ts|tsx|jsx|"
                        r"java|cpp|c|cs|go|rs|sql|md|txt))", texto_item)
                    if m_archivo:
                        # Solo se puede marcar si ESE archivo ya existe.
                        try:
                            from utils.workspace import resolver_seguro
                            ruta_arch, _b = resolver_seguro(m_archivo.group(1))
                            permitir = bool(ruta_arch and os.path.exists(ruta_arch))
                        except Exception:
                            permitir = False
                    elif es_seguimiento and sesion_previa.get("archivos"):
                        # Continuación: el proyecto ya existe; el paso puede
                        # referirse a trabajo previo sin nombrar un archivo.
                        permitir = True
                    if not permitir:
                        tr.tool_inicio(nombre, params, paso)
                        tr.tool_fin(nombre, False,
                                    "Paso NO marcado: falta evidencia",
                                    0.0, paso)
                        resultados.append(
                            "[plan_marcar] ERROR: ese paso NO está hecho: aún "
                            "no has creado ese archivo. Escribe el código "
                            "completo con [TOOL: crear | archivo: nombre.ext | "
                            "contenido: ...] en formato de bloque; el código "
                            "que escribas también se guarda solo.")
                        continue

            if nombre == ultima_tool:
                repetidas += 1
            else:
                repetidas = 0
                ultima_tool = nombre
            tr.tool_inicio(nombre, params, paso)

            if permisos.requiere_confirmacion(nombre, params):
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
            ok = _tool_resultado_ok(nombre, res_str)
            tr.tool_fin(nombre, ok, res_str, time.monotonic() - t0, paso)
            if (ok and es_api and nombre in (
                    "crear", "editar", "agregar", "eliminar", "mover")
                    and any(_archivo_de_servidor(a)
                            for a in archivos_tocados)
                    and _es_proyecto_servidor(archivos_tocados)):
                servidor_codigo_tocado = True
                servidor_reiniciado = False
            if (ok and nombre == "ejecutar" and params.get("puerto")
                    and (params.get("segundo_plano") or params.get("fondo"))):
                if ("YA EN EJECUCIÓN" not in res_str
                        and ("OK en segundo plano" in res_str
                             or bool(params.get("reiniciar")))):
                    servidor_reiniciado = True
            # Al crear una carpeta de proyecto, los archivos simples que
            # vengan después se guardan DENTRO (nunca se quedan en la raíz).
            if (ok and nombre == "mkdir" and es_construccion
                    and not es_seguimiento and not carpeta_activa):
                rel_dir = _extraer_rel_de_resultado(res_str)
                genericos = {"cache", "imagenes", "images", "assets",
                             "static", "public", "css", "js", "temp",
                             "otros", "node_modules", ".git", "dist", "build"}
                if rel_dir and os.path.basename(
                        rel_dir.replace("\\", "/")).lower() not in genericos:
                    try:
                        from utils.workspace import resolver_seguro
                        ruta_dir, _base = resolver_seguro(rel_dir)
                        if (ruta_dir and os.path.isdir(ruta_dir)
                                and not os.listdir(ruta_dir)):
                            carpeta_activa = rel_dir.replace(
                                "\\", "/").strip("/")
                            res_str += (
                                "\n(CARPETA ACTIVA DEL PROYECTO: '"
                                f"{carpeta_activa}/'. Los próximos archivos "
                                "con nombre simple se guardarán ahí; usa una "
                                "ruta con '/' si quieres salir de ella.)")
                            tr.contexto("Carpeta activa del proyecto: "
                                        + carpeta_activa, paso)
                    except Exception:
                        pass
            ultimo_resultado = res_str[:300]

            if nombre in _TOOLS_ESCRITURA:
                if ok:
                    escritura_ok_paso = True
                # Nombre REAL guardado (el handler pudo reparar un nombre
                # malformado del modelo); nunca registrar el param crudo.
                rel_real = (_extraer_rel_de_resultado(res_str)
                            if ok else None) or (
                                str(nombre_archivo).replace("\\", "/")
                                if ok and nombre_archivo
                                and "\n" not in nombre_archivo
                                and len(nombre_archivo) <= 200 else None)
                if rel_real and rel_real not in archivos_tocados:
                    if nombre in ("crear", "editar", "agregar"):
                        # Solo ARCHIVOS cuentan como construcción: una carpeta
                        # (mkdir) no es un proyecto terminado.
                        archivos_tocados.append(rel_real)
                if ok and nombre in ("crear", "editar", "agregar") and rel_real:
                    # La sesión se entera del archivo YA, aunque el turno se
                    # corte antes de guardar el resumen final.
                    try:
                        from services.tools import cache_proyecto as _cache_sesion
                        _cache_sesion.registrar_archivo_sesion(rel_real)
                    except Exception:
                        pass
                    # Cortacircuitos de escrituras IDÉNTICAS: mismo archivo con
                    # el mismo contenido que el intento anterior NO es progreso
                    # (es el bucle muerto típico del modelo pequeño).
                    firma = (nombre, rel_real, hashlib.md5(
                        str(params.get("contenido") or params.get("nuevo")
                            or "").encode("utf-8", "ignore")).hexdigest())
                    if firma == ultima_firma_escritura:
                        escrituras_identicas += 1
                        escritura_ok_paso = False
                        resultados.append(
                            f"[sistema] AVISO: ya guardaste {rel_real} con el "
                            f"MISMO contenido {escrituras_identicas + 1} veces "
                            f"y sigue mal. NO lo repitas: reescribe el archivo "
                            f"COMPLETO con crear (sobrescribe), o crea una "
                            f"parte y añade el resto con agregar.")
                    else:
                        escrituras_identicas = 0
                        ultima_firma_escritura = firma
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
                        # El modelo alterna crear/editar sobre el mismo archivo
                        # sin resolver: tras N fallos, Python toma el control
                        # (el paso deja de contar como progreso → converge a la
                        # puerta de calidad con cirugía y canal alterno).
                        fallos_verif[rel_real] = fallos_verif.get(rel_real, 0) + 1
                        if fallos_verif[rel_real] >= FALLOS_VERIF_PARA_CEDER:
                            escritura_ok_paso = False
                            resultados.append(
                                f"[sistema] Ya intentaste arreglar {rel_real} "
                                f"{fallos_verif[rel_real]} veces sin éxito. "
                                f"DEJA de reescribirlo o editarlo: Python "
                                f"tomará el control de la reparación. Responde "
                                f"SIN herramientas para que Python revise y "
                                f"repare el proyecto, o continúa con OTRA "
                                f"parte de la tarea.")
                        restaurado = False
                        # Edición que ROMPIÓ la sintaxis de un archivo antes
                        # sano: se restaura su contenido previo (nunca dejar
                        # el proyecto peor de como estaba) y se pide un
                        # cambio más pequeño.
                        if (_es_error_sintaxis(ver[1]) and antes.strip()
                                and _contenido_previo_sano(antes, rel_real)):
                            try:
                                from utils.workspace import crear_archivo_ws
                                res_r = crear_archivo_ws(rel_real, antes,
                                                         sobrescribir=True)
                                restaurado = bool(res_r.get("ok"))
                            except Exception:
                                restaurado = False
                            if restaurado:
                                escritura_ok_paso = False
                                archivos_rotos.pop(rel_real, None)
                                tr.aviso(f"Python restauró {rel_real} a su "
                                         f"última versión sana (el cambio "
                                         f"rompió la sintaxis)", paso)
                                resultados.append(
                                    f"[sistema] Tu cambio ROMPIÓ la sintaxis "
                                    f"de {rel_real} ({ver[1][:150]}). Python "
                                    f"restauró la versión anterior sana. Haz "
                                    f"un cambio MÁS PEQUEÑO y preciso con "
                                    f"editar por líneas; escribe código REAL "
                                    f"(prohibido dejar '...' o textos "
                                    f"marcadores en el código).")
                        if restaurado:
                            pass
                        elif _es_error_truncado(ver[1]):
                            completado = False
                            # 1) El modelo suele SEGUIR escribiendo el código
                            #    fuera del bloque cortado: Python reensambla el
                            #    archivo con su propia respuesta (coste cero).
                            suelto = _codigo_suelto_util(limpio)
                            if suelto:
                                completado = _fusionar_codigo_suelto(
                                    rel_real, suelto, tr, paso)
                            # 2) Si sigue cortado, Python pide la continuación
                            #    y la pega hasta que verifique OK.
                            if not completado:
                                completado = _autocontinuar_archivo(
                                    rel_real, generar_medido, tr, paso,
                                    debe_detenerse)
                            if completado:
                                archivos_rotos.pop(rel_real, None)
                                reensamblados_paso.append(rel_real)
                            else:
                                archivos_rotos[rel_real] = "incompleto"
                                resultados.append(
                                    f"[verificacion] {rel_real} quedó "
                                    f"INCOMPLETO (tu generación se cortó) y no "
                                    f"logré completarlo. Reescríbelo COMPLETO "
                                    f"con la tool crear en formato de bloque "
                                    f"(sobrescribe); si es muy largo, créalo "
                                    f"por partes y usa agregar para el resto.")
                        else:
                            # Error de ejecución/sintaxis: antes de devolvérselo
                            # al modelo, Python aplica SUS arreglos mecánicos
                            # (div→canvas, referencias colgantes, ensamblado):
                            # el típico "getContext is not a function" se cura
                            # aquí mismo, sin gastar pasos del modelo.
                            arreglado = False
                            if es_construccion:
                                _auto_ensamblar_proyecto(list(archivos_tocados),
                                                         tr, paso)
                                _auto_corregir_consistencia(
                                    list(archivos_tocados), tr, paso)
                                m_rec = re.search(r"l[íi]nea (\d+)", ver[1])
                                if ("call stack" in ver[1].lower() and m_rec):
                                    _reparar_recursion_de_reinicio(
                                        rel_real, int(m_rec.group(1)),
                                        tr, paso)
                                elif _es_error_nulo(ver[1]) and m_rec:
                                    _reparar_nulos_en_cadena(
                                        rel_real, ver[1], tr, paso)
                                ver2 = _verificar_silencioso(rel_real)
                                if ver2 and ver2[0]:
                                    arreglado = True
                                    tr.verificacion(
                                        True, f"{rel_real}: OK tras el arreglo "
                                        f"mecánico del HTML por Python", paso)
                                    resultados.append(
                                        f"[sistema] El error de {rel_real} "
                                        f"venía del HTML (etiquetas/"
                                        f"referencias): Python YA lo corrigió "
                                        f"y {rel_real} verifica OK. NO "
                                        f"reescribas estos archivos; continúa "
                                        f"con lo pendiente o responde al "
                                        f"usuario si terminaste.")
                            if arreglado:
                                archivos_rotos.pop(rel_real, None)
                            else:
                                # feedback al modelo para que corrija solo
                                archivos_rotos[rel_real] = ver[1][:120]
                                resultados.append(
                                    f"[verificacion] ERROR en {rel_real}: "
                                    f"{ver[1][:300]} — corrígelo con la tool "
                                    f"editar (por líneas si el cambio es "
                                    f"puntual).")
                        # El MISMO error repetido en el mismo archivo no es
                        # progreso (aunque la tool dijera "OK"): converge ya
                        # hacia la puerta completa (con cirugía mayor).
                        firma_error = (rel_real, ver[1][:80])
                        if firma_error == ultima_firma_error:
                            escritura_ok_paso = False
                        ultima_firma_error = firma_error
                    elif ver and ver[0]:
                        archivos_rotos.pop(rel_real, None)
                        fallos_verif.pop(rel_real, None)
                        ultima_firma_error = None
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
                accion = str(params.get("accion") or "").strip().lower()
                if accion in ("eliminar", "borrar", "clear", "delete"):
                    p.eliminar()
                elif accion in ("reemplazar", "nuevo", "crear_nuevo", "reset"):
                    p.reemplazar(items)
                elif (p.items and (es_seguimiento or any(
                        not it["hecho"] for it in p.items))):
                    # Continuación: conservar lo hecho/pendiente y añadir.
                    p.actualizar(items)
                else:
                    p.crear(items)
                pidio_plan = True
                cache_proyecto.guardar_plan(p)
                try:
                    cache_proyecto.actualizar_plan_sesion(p)
                except Exception:
                    pass
                tr.plan(p.items, paso)
            elif nombre == "plan_eliminar":
                p.eliminar()
                pidio_plan = True
                cache_proyecto.guardar_plan(p)
                try:
                    cache_proyecto.actualizar_plan_sesion(p)
                except Exception:
                    pass
                tr.plan([], paso)
            elif nombre == "plan_marcar":
                texto_item = str(params.get("texto", "")).strip().lower()
                hecho_param = params.get("hecho")
                if isinstance(hecho_param, str):
                    hecho = hecho_param.strip().lower() not in (
                        "false", "no", "0", "pendiente", "off")
                else:
                    hecho = True if hecho_param is None else bool(hecho_param)
                ya_marcado = bool(texto_item) and any(
                    it["hecho"] and texto_item in it["texto"].lower()
                    for it in p.items)
                if p.marcar(params.get("texto", ""), hecho):
                    cache_proyecto.guardar_plan(p)
                    try:
                        cache_proyecto.actualizar_plan_sesion(p)
                    except Exception:
                        pass
                tr.plan(p.items, paso)
                if ya_marcado and hecho:
                    resultados.append(
                        "[plan_marcar] AVISO: ese paso YA estaba marcado como "
                        "hecho. No repitas marcas: continúa con lo pendiente "
                        "o, si todo está hecho, responde al usuario con un "
                        "resumen breve SIN usar herramientas.")

            resultados.append(f"[{nombre}] {res_str}")

        # Si el modelo NARRÓ su intención ("voy a revisar...") y este paso solo
        # hizo LECTURAS (no tocó ningún archivo), se le exige pasar a la acción.
        nombres_paso = {autocorrector.autocorregir(ll).get("nombre")
                        for ll in llamadas}
        solo_lecturas = bool(nombres_paso) and nombres_paso.issubset(
            set(_TOOLS_LECTURA))
        if (narra and solo_lecturas and not escritura_ok_paso
                and narraciones < 2 and not _cumple(debe_detenerse)):
            narraciones += 1
            tr.aviso("El modelo narró su paso y solo leyó; exigiendo acción "
                     f"({narraciones}/2)", paso)
            prueba_lectura_actua = True
        else:
            prueba_lectura_actua = False

        # RESCATE AUTOMÁTICO DE CÓDIGO: si es construcción y este paso no
        # guardó nada, Python guarda por su cuenta el código que el modelo
        # escribió en la respuesta (el usuario SIEMPRE recibe sus archivos).
        rescatados = []
        if es_construccion and not escritura_ok_paso:
            rescatados = _rescatar_codigo(texto, objetivo, tr, paso,
                                          contenidos_guardados,
                                          carpeta_activa=carpeta_activa)
            for lenguaje, codigo in extras_rescate[:_MAX_RESCATES_POR_PASO]:
                from utils.workspace import crear_archivo_ws
                try:
                    from services.tools.catalogo import (
                        _inferir_extension_contenido, nombre_desde_objetivo)
                    ext_rescate = (
                        _extension_desde_lenguaje(lenguaje)
                        or _inferir_extension_contenido(codigo) or ".txt")
                    nombre_sugerido = nombre_desde_objetivo(
                        objetivo, ext_rescate, contenido_nuevo=codigo)
                except Exception:
                    nombre_sugerido = _nombre_unico("archivo.txt")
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

        # Freno duro al bucle de escrituras idénticas: al tercer intento igual,
        # instrucción explícita de cambio de estrategia.
        if escrituras_identicas >= 2:
            resultados.append(
                "[sistema] ALTO — BUCLE DETECTADO: es la "
                f"{escrituras_identicas + 1}ª vez que guardas el mismo "
                "contenido. Está PROHIBIDO repetirlo. Estrategia obligatoria: "
                "(1) reescribe el archivo COMPLETO de una sola vez con crear; "
                "(2) si se te corta la generación, crea primero una parte y "
                "usa agregar para añadir el resto; (3) si crees que ya "
                "terminaste, responde al usuario SIN usar herramientas.")
            tr.aviso(f"Python frenó un bucle de escrituras idénticas "
                     f"({escrituras_identicas + 1} intentos)", paso)

        # Guardia de plan: construcción NUEVA sin plan → se le pide. En
        # follow-ups (edición de proyecto existente) no se exige plan nuevo.
        if not pidio_plan and not p.items and es_construccion and not es_seguimiento:
            _extra_api = (
                " Como modelo grande, tu plan debe incluir el DIAGNÓSTICO "
                "(qué necesita de verdad), el CONTRATO entre archivos (ids, "
                "clases, funciones, rutas) y la VERIFICACIÓN ejecutando."
                if es_api else "")
            scratch.append({"role": "system", "content": (
                "ALTO: antes de seguir construyendo, propón el plan de la "
                "tarea con [TOOL: plan | items: paso 1; paso 2; paso 3] "
                "(5-8 pasos cortos que cubran estructura, lógica completa, "
                "diseño y verificación). Después ejecuta el primer paso y ve "
                "marcándolo con [TOOL: plan_marcar | texto: paso]." + _extra_api)})
            tr.contexto("Se pidió al modelo que planee primero", paso)
            pidio_plan = True  # se pide una sola vez

        # ¿Este paso fue SOLO de lectura? Se permite leer mucho, pero tras
        # varias tandas seguidas se le recuerda que debe actuar o responder.
        if lecturas_paso > 0 and not escritura_ok_paso and not rescatados:
            pasos_solo_lectura += 1
        else:
            pasos_solo_lectura = 0

        # Convergencia: si ya hay archivos y el plan terminó (o no hay
        # progreso), se corta el bucle en vez de quemar otra generación.
        pendientes_despues = sum(1 for it in p.items if not it["hecho"])
        hubo_progreso = (escritura_ok_paso or bool(rescatados)
                         or pendientes_despues < pendientes_antes
                         or lecturas_paso > 0
                         or lecturas_nuevas_paso > 0)
        if hubo_progreso:
            ultimo_paso_con_progreso = paso
        sin_progreso = paso - ultimo_paso_con_progreso
        plan_completo = bool(p.items) and pendientes_despues == 0

        if reensamblados_paso:
            # Que el modelo NO vea su bloque truncado en el historial: lo
            # copia tal cual y entra en bucle de escrituras idénticas.
            texto_scratch = (
                "[NOTA DE PYTHON: tu código se guardó COMPLETO en "
                + ", ".join(reensamblados_paso)
                + ". El bloque que escribiste venía cortado y Python lo "
                "reensambló y verificó. NO vuelvas a escribir esos archivos "
                "completos; si queda algún error, corrige SOLO las líneas "
                "indicadas con editar por líneas.]")
        else:
            # Sin recorte: el modelo ve su propia generación COMPLETA. Recortar
            # aquí le ocultaba su propio código y lo llevaba a reescribirlo.
            texto_scratch = texto
        if nativas:
            scratch.append({"role": "assistant", "content": str(texto),
                            "tool_calls": nativas,
                            "reasoning_content": texto.reasoning_content})
            for index, call in enumerate(llamadas):
                inicio = call.get("_event_start", len(tr.eventos))
                fin = (llamadas[index + 1].get("_event_start", len(tr.eventos))
                       if index + 1 < len(llamadas) else len(tr.eventos))
                events = [ev for ev in tr.eventos[inicio:fin] if ev.get("tipo") == "tool_fin"]
                content = events[-1].get("resultado", "") if events else "No ejecutada; revisa los avisos de validación."
                scratch.append({"role": "tool", "tool_call_id": call["id"], "content": content})
        else:
            scratch.append({"role": "assistant", "content": texto_scratch})
            scratch.append({"role": "tool", "content": "\n".join(resultados) or "(sin resultados)"})

        # Narró su intención pero solo leyó: se le exige actuar en el siguiente
        # paso (en vez de dejarlo leyendo indefinidamente).
        if prueba_lectura_actua:
            scratch.append({"role": "system", "content": _MENSAJO_ACTUA_YA})
            continue

        # Lectura prolongada: se le permite leer mucho, pero debe pasar a la
        # acción/responder. Aviso cada 10 pasos; corte de seguridad a los 50.
        if pasos_solo_lectura and pasos_solo_lectura % 10 == 0:
            scratch.append({"role": "system", "content": (
                "Ya llevas varias lecturas seguidas y tienes contexto "
                "suficiente. AHORA aplica los cambios con editar/crear o "
                "responde el resultado al usuario; NO sigas leyendo "
                "indefinidamente.")})
            tr.aviso("Sugerencia: ya leíste suficiente; actúa o responde", paso)
        if pasos_solo_lectura >= 50:
            ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                 ultima_respuesta)
            break

        if archivos_tocados and (plan_completo or sin_progreso >= 2):
            # Si el modelo acaba de anunciar que sigue trabajando, NO se
            # converge: se le exige actuar (máximo 2 veces por turno).
            if narra and narraciones < 2 and not _cumple(debe_detenerse):
                narraciones += 1
                tr.aviso(f"El modelo anunció más trabajo en vez de terminar; "
                         f"pidiendo acción ({narraciones}/2)", paso)
                scratch.append({"role": "system",
                                "content": _MENSAJO_ACTUA_YA})
                continue
            # PUERTA DE CALIDAD antes de cerrar: ensamblado + autocorrecciones
            # mecánicas + verificación REAL (Node/consistencia). No se entrega
            # mientras queden errores; si se agota el presupuesto, cierre
            # honesto con los problemas pendientes (nunca un "Listo" falso).
            if es_construccion:
                deteniendo = _cumple(debe_detenerse)
                problemas = _puerta_de_calidad(
                    archivos_tocados, tr, paso,
                    None if deteniendo else generar_medido, debe_detenerse,
                    None if deteniendo else alterno_medido, presupuesto,
                    objetivo=objetivo, es_api=es_api)
                problemas += _problema_servidor_sin_reinicio(
                    es_api, servidor_codigo_tocado, servidor_reiniciado)
                if (problemas and not deteniendo
                        and correcciones_consistencia
                        < _MAX_CORRECCIONES_CALIDAD):
                    correcciones_consistencia += 1
                    tr.verificacion(False, " ".join(problemas)[:280], paso)
                    scratch.append({
                        "role": "system",
                        "content": _mensaje_correccion_calidad(problemas)})
                    continue
                ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                     ultima_respuesta)
                if problemas:
                    tr.verificacion(
                        False, f"Quedan errores tras "
                        f"{correcciones_consistencia} rondas de corrección",
                        paso)
                    ultima_respuesta = _cierre_con_problemas(
                        archivos_tocados, problemas, ultima_respuesta)
            else:
                ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                     ultima_respuesta)
            # APROBACIÓN HUMANA: SIEMPRE al entregar un proyecto visual.
            if (es_construccion and archivos_tocados
                    and not _cumple(debe_detenerse)
                    and rechazos_visuales < MAX_RECHAZOS_VISUALES
                    and VISUAL_APROBACION_ACTIVA
                    and revisar_visual_cb is not None):
                if (esperando_cambio_visual and not escritura_ok_paso
                        and esperas_cambio_visual < 2):
                    esperas_cambio_visual += 1
                    scratch.append({"role": "system", "content": (
                        "El usuario RECHAZÓ el resultado anterior. Aplica al "
                        "menos un cambio REAL con editar/crear antes de volver "
                        "a mostrar la captura.")})
                    continue
                aprobado, motivo, _png = _revision_visual_humana(
                    _lista_proyecto(archivos_tocados,
                                    sesion_previa.get("archivos")),
                    tr, paso, revisar_visual_cb)
                if not aprobado:
                    rechazos_visuales += 1
                    esperando_cambio_visual = True
                    esperas_cambio_visual = 0
                    tr.aviso("El usuario RECHAZÓ el resultado visual; "
                             f"obedeciendo sus indicaciones ({rechazos_visuales}/"
                             f"{MAX_RECHAZOS_VISUALES})", paso)
                    scratch.append({"role": "assistant",
                                    "content": ultima_respuesta})
                    scratch.append({"role": "system", "content": (
                        "El usuario RECHAZÓ el resultado. Obedece EXACTAMENTE "
                        "lo que pidió y aplícalo con editar/crear; luego "
                        "verifica. Su instrucción: "
                        + (motivo or "mejóralo (más detalle, mejor composición, "
                           "paleta, iluminación y acabado)."))})
                    continue
                esperando_cambio_visual = False
            convergido = True
            break
        if sin_progreso >= 3:
            # El modelo gira sin avanzar y no hay archivos: corte por estancamiento.
            ultima_respuesta = _respuesta_cierre(archivos_tocados, ultima_respuesta)
            break

    # Puerta de calidad también al salir por timeout/agotamiento/estancamiento:
    # las correcciones mecánicas (ensamblar, canvas, referencias) no gastan
    # generación y pueden convertir un proyecto roto en uno funcional.
    # Si se cortó por un fallo de conexión con la API, no se entrega a medias
    # el diagnóstico del modelo: se avisa claramente (y se conserva lo hecho).
    if fallo_generacion and not archivos_tocados:
        ultima_respuesta = (
            "No pude terminar por un problema al contactar la IA "
            f"({ultimo_error_gen}). No se guardó ningún archivo. Revisa tu "
            "clave/conexión y vuelve a decirme \"corrígelo\" para continuar.")
    elif es_construccion and archivos_tocados and not convergido:
        problemas = _puerta_de_calidad(
            archivos_tocados, tr, paso_actual,
            None if _cumple(debe_detenerse) else generar_medido,
            debe_detenerse,
            None if _cumple(debe_detenerse) else alterno_medido, presupuesto,
            objetivo=objetivo, es_api=es_api)
        problemas += _problema_servidor_sin_reinicio(
            es_api, servidor_codigo_tocado, servidor_reiniciado)
        if problemas:
            ultima_respuesta = _cierre_con_problemas(
                archivos_tocados, problemas, ultima_respuesta)
        else:
            ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                 ultima_respuesta)

    # Aprobación final también si el bucle salió por agotamiento/timeout.
    if (es_construccion and archivos_tocados
            and not _cumple(debe_detenerse)
            and rechazos_visuales < MAX_RECHAZOS_VISUALES
            and VISUAL_APROBACION_ACTIVA and revisar_visual_cb is not None):
        aprobado, motivo, _png = _revision_visual_humana(
            _lista_proyecto(archivos_tocados, sesion_previa.get("archivos")),
            tr, paso_actual, revisar_visual_cb)
        if not aprobado:
            tr.aviso("El usuario RECHAZÓ el resultado visual", paso_actual)
            ultima_respuesta = (
                "El usuario rechazó el resultado y pidió: "
                + (motivo or "mejorarlo")
                + ". Dime «continúa» y sigo corrigiéndolo.")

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

