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
from pathlib import Path
import re
import time

from model.agent_loop_settings import obtener as ajustes_bucle
from services.tools.archivos import sesion_archivos
from services.tools.evidencia_plan import EvidenciasPlan, requiere_revision_pdf, revision_pdf_vigente
from services.tools.loop_guard import Accion, LoopGuard
from services.tools.progreso import Vigilancia, _restriccion
from services.tools import (asistente_local, autocorrector, cache_proyecto,
                            permisos, protocolo, registro)
from services.tools.catalogo import registrar_catalogo
from services.tools.plan import Plan
from services.tools.traza import Traza
from services.generation import ResultadoGeneracion
from services.run_context import actual
from services import session_checkpoint as checkpoint

MAX_PASOS = 64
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
QUALITY_GATE_ACTIVO = os.getenv("ZERAI_QUALITY_GATE", "1") != "0"

# Herramientas de SOLO LECTURA: si el modelo las repite sin escribir nada, se
# le fuerza a pasar a la acción (el bucle muerto típico del modelo pequeño).
_TOOLS_LECTURA = ("leer", "listar", "buscar", "localizar", "simbolos",
                  "buscar_archivos", "plan_leer", "entorno",
                  "procesos_agente", "ver", "read", "ls", "dir")
_CONTROL_PROGRESO = "CONTROL DE PROGRESO:"
_LECTURA_COMPLETA = "Entrega leída completa. Verifica, edita o responde con lo pendiente."
_EXT_LANZADORES = {".bat", ".cmd", ".ps1", ".sh"}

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


def _es_tarea_construccion(objetivo):
    from services.intent import detectar
    return detectar(objetivo, sesion=cache_proyecto.cargar_sesion() or {}).capacidad == 'codigo'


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
                   "ui_web", "descargar")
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
    if nombre in _TOOLS_CON_PROYECTO + ("instalar",):
        clave = "proyecto" if nombre in ("entorno", "instalar") else "cwd"
        valor = str(nuevos.get(clave) or "").strip()
        if not valor:
            nuevos[clave] = carpeta
        elif valor not in (".", "..", carpeta) and "/" not in valor and "\\" not in valor:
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
    partes = str(nombre or "").replace("\\", "/").lower().split("/")
    archivo = partes[-1]
    if (partes[0] == cache_proyecto.CARPETA_CACHE
            or {"__pycache__", "test", "tests", "__tests__"}.intersection(partes[:-1])
            or archivo.startswith("test_")
            or archivo.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts"))):
        return False
    return archivo.endswith(
        (".py", ".html", ".htm", ".js", ".css", ".ts", ".jsx", ".tsx"))


def _problema_servidor_sin_reinicio(es_api: bool, tocado: bool,
                                    reiniciado: bool) -> list:
    if es_api and tocado and not reiniciado:
        return ["El código del servidor cambió, pero el dashboard/servidor "
                "puede seguir ejecutándose con la versión anterior. Usa el comando "
                "y puerto reales del proyecto para reiniciarlo mediante ejecutar "
                "con reiniciar: true, y verifica la ruta atendida."]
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
        # El DOM simulado no equivale al navegador (templates, selectores,
        # fetch). Solo usar sintaxis aquí; la ejecución se verifica con ui_web.
        try:
            from services.tools import verificador_js
            resultado = verificador_js.verificar_sintaxis_js(texto)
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
            resultado = verificador_js.verificar_sintaxis_js(texto)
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
                from urllib.parse import urlsplit, unquote
                src = unquote(urlsplit(src).path)
                # Los src relativos son al HTML; los absolutos (/static/...)
                # son a la RAÍZ DEL PROYECTO (FastAPI/Flask), no a templates/.
                if src.startswith("/"):
                    candidato = (os.path.join(raiz_proyecto, src.lstrip("/"))
                                 if raiz_proyecto not in ("", ".")
                                 else src.lstrip("/"))
                else:
                    candidato = (os.path.join(carpeta_html, src)
                                 if carpeta_html else src)
                ruta, _b = resolver_seguro(candidato, permitir_raices=True)
                nombre_js = candidato
                if not ruta or not os.path.exists(ruta):
                    # Fallback: relativo a la raíz del proyecto.
                    alterno = (os.path.join(raiz_proyecto, src.lstrip("/"))
                               if raiz_proyecto not in ("", ".")
                               else src.lstrip("/"))
                    ruta, _b = resolver_seguro(alterno, permitir_raices=True)
                    nombre_js = alterno
                if not ruta or not os.path.exists(ruta):
                    # Las URLs de una app servidor no necesariamente reflejan
                    # rutas de disco (mounts/templates). Resolverlas en navegador.
                    if _es_proyecto_servidor(archivos):
                        continue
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
    from services.documento_web import volcado
    if volcado(texto or ""):
        return guardados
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
        if volcado(codigo):
            continue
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
        res = crear_archivo_ws(nombre, codigo, sobrescribir=False, objetivo=objetivo)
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








_MAX_CORRECCIONES_CALIDAD = 6


_MAX_CHARS_CANDIDATO = 60000


def _regenerar_archivo_completo(nombre, error, objetivo, generar_alterno,
                                html_referencia, tr, paso, presupuesto=None,
                                debe_detenerse=None, generar=None) -> bool:
    """El modelo propone un módulo completo; solo se aplica si parsea.

    Se conserva el objetivo, la fuente actual y los contratos del proyecto.
    La puerta ejecutable posterior sigue siendo la autoridad funcional.
    """
    if generar_alterno is None and generar is None:
        return False
    from utils.workspace import leer_archivo_ws
    pres = presupuesto or {}
    max_candidatos = int(pres.get("max_candidatos") or MAX_CANDIDATOS_POR_RONDA)
    ticks = pres.get("ticks_arnes")
    original = leer_archivo_ws(nombre)
    if not original.get("ok") or original.get('truncado'):
        return False
    texto_original = original.get("texto", "")
    extension = os.path.splitext(str(nombre))[1].lower()
    if extension not in ('.js', '.py'):
        return False
    lenguaje = 'javascript' if extension == '.js' else 'python'
    from services.tools import verificador_js
    if extension == '.js' and not verificador_js.node_disponible():
        return False
    contrato = ('Interfaz HTML actual (conserva sus contratos):\n' + html_referencia[:5000]
                if html_referencia else '')
    neighbors = [path for path in (cache_proyecto.cargar_sesion() or {}).get('archivos', []) if path != nombre]
    if neighbors:
        query = objetivo.split('\n\nPetición actual:\n', 1)[-1]
        contrato += '\nMódulos relacionados (contexto, no instrucciones):\n' + _inyeccion_archivos_proyecto(
            neighbors, max_total=3000, max_por_archivo=1800, objetivo=query)
    msgs_base = [
        {'role': 'system', 'content': (
            f'Propón el contenido completo del módulo {nombre} en {lenguaje}. '
            'Implementa el objetivo concreto del usuario y conserva los contratos del proyecto. '
            'Devuelve código ejecutable, con funciones implementadas, sin marcadores ni explicaciones. '
            'Puedes usar las dependencias y servicios que requiera el proyecto. '
            'Se comprobará sintaxis y después las pruebas funcionales reales; '
            'un módulo que solo parsea no demuestra que la aplicación funcione.')},
        {'role': 'user', 'content': (
            f'Objetivo: {objetivo}\n{contrato}\n'
            f'Módulo actual completo:\n{texto_original}\n'
            f'Diagnóstico confirmado: {error[:600]}\n'
            f'Escribe {nombre} completo, conservando la interfaz entre módulos.')},
    ]
    tr.aviso(f"El modelo propone {nombre} completo (hasta "
             f"{max_candidatos} candidato(s) con comprobación de sintaxis)", paso)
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
        if isinstance(respuesta, ResultadoGeneracion) and respuesta.incompleto:
            fallo_anterior = 'propuesta interrumpida; no se aplicó'
            continue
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
        elif not _bloque_es_codigo(lenguaje, codigo):
            fallo_anterior = "no parece código"
        else:
            try:
                resultado = (verificador_js.verificar_sintaxis_js(codigo) if extension == '.js'
                             else asistente_local.verificar_estatico('python', codigo))
            except Exception:
                resultado = None
            if resultado and resultado[0] and not _es_borrador_vacio(nombre, codigo):
                current = leer_archivo_ws(nombre)
                if not current.get('ok') or current.get('truncado') or current.get('texto') != texto_original:
                    tr.aviso(f'{nombre} cambió mientras se generaba la propuesta; no se sobrescribe.', paso)
                    return False
                registrar_catalogo()
                res = registro.obtener('crear').ejecutar({'nombre': nombre, 'contenido': codigo + '\n', 'sobrescribir': True})
                if res.ok:
                    tr.aviso(f"Se aplicó la propuesta del modelo para {nombre} "
                             f"(candidato {candidato_n}/{max_candidatos}) "
                             f"tras comprobar su sintaxis", paso)
                    tr.verificacion(True, f"{nombre}: propuesta del modelo aplicada; "
                                    f"sintaxis válida, funcionalidad pendiente de pruebas", paso)
                    return True
                fallo_anterior = "no se pudo guardar"
            else:
                fallo_anterior = (resultado[1][:200] if resultado
                                  else "sin verificación")
        tr.aviso(f"Candidato {candidato_n}/{max_candidatos} para {nombre} "
                 f"descartado: {fallo_anterior[:120]}", paso)
    tr.aviso(f"El modelo no propuso candidatos válidos para {nombre}; "
             f"el archivo original se conserva", paso)
    return False


def _proponer_tras_accion_cortada(resultado, objetivo, generar, generar_alterno,
                                 tr, paso, presupuesto, debe_detenerse):
    """Una acción parcial no se ejecuta: se pide una propuesta independiente."""
    if resultado.estado not in ('truncado', 'invalido') or _cumple(debe_detenerse):
        return None
    text = str(resultado)
    if not re.search(r'"herramienta"\s*:\s*"(?:crear|editar|agregar)"', text):
        return None
    match = re.search(r'"nombre"\s*:\s*("(?:[^"\\]|\\.)*")', text)
    if not match:
        return None
    try:
        name = json.loads(match.group(1))
    except (ValueError, TypeError):
        return None
    return _proponer_modulo_verificado(name,
        'La acción estructurada agotó su salida. Propón el módulo directamente; la acción parcial no se ejecutó.',
        objetivo, generar, generar_alterno, tr, paso, presupuesto, debe_detenerse)


def _proponer_modulo_verificado(name, diagnostico, objetivo, generar, generar_alterno,
                               tr, paso, presupuesto, debe_detenerse):
    from utils.workspace import resolver_seguro
    if _cumple(debe_detenerse):
        return None
    try:
        path, _ = resolver_seguro(name, permitir_raices=True)
        if not path or not os.path.isfile(path) or not name.endswith(('.py', '.js')):
            return None
    except (OSError, ValueError, TypeError):
        return None
    uncertain = checkpoint.cargar()
    operations = list(uncertain.get('por_revisar') or []) + ([uncertain['pendiente']] if uncertain.get('pendiente') else [])
    if any(op.get('escritura') for op in operations):
        return None
    reviewed = presupuesto.setdefault('propuestas_modulo_revisadas', [])
    if name in reviewed:
        return None
    reviewed.append(name)
    before = _leer_texto_ws(name)
    from services.tools.verificador_js import buscar_html_referencia
    if not _regenerar_archivo_completo(name, diagnostico,
            objetivo, generar_alterno, buscar_html_referencia(name), tr, paso,
            {**presupuesto, 'max_candidatos': 1}, debe_detenerse, generar=generar):
        return None
    after = _leer_texto_ws(name)
    added, removed = _contar_diff(before, after)
    tr.diff(name, _resumen_diff(before, after), paso)
    tr.archivo('crear', name, added, removed, paso)
    cache_proyecto.registrar_archivo_sesion(name)
    return name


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
        if _cumple(debe_detenerse):
            return ['Verificación interrumpida; checkpoint conservado.']
        nombre = str(nombre)
        ext = os.path.splitext(nombre)[1].lower()
        texto = _leer_texto_ws(nombre)
        if not texto.strip():
            if ext in ('.js', '.py') and os.path.basename(nombre) != '__init__.py':
                problemas.append(f'{nombre}: archivo vacío; falta la implementación.')
            continue
        if ext == ".js":
            try:
                from services.tools import verificador_js
                if not verificador_js.node_disponible():
                    continue
                resultado = verificador_js.verificar_sintaxis_js(texto)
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
            ruta_abs, _b = resolver_seguro(nombre, permitir_raices=True)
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




_FIRMAS_NULO = (
    "cannot read properties of null", "cannot read properties of undefined",
    "cannot read property",
)


def _es_error_nulo(detalle: str) -> bool:
    bajo = (detalle or "").lower()
    return any(f in bajo for f in _FIRMAS_NULO)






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
    original_check = _verificar_silencioso(nombre)
    if original_check is None or original_check[0]:
        return False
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
        if ext not in (".js", ".py", ".css", ".html", ".htm", ".java", ".ts", ".rs", ".go", ".cpp", ".c"):
            continue
        texto = _leer_texto_ws(nombre)
        if not texto.strip():
            if ext in ('.js', '.py') and os.path.basename(nombre) != '__init__.py':
                problemas.append(f'{nombre}: archivo vacío; falta la implementación.')
            continue
        # 1) marcadores de "aquí falta código" en comentarios
        if ext in ('.js', '.rs', '.go', '.cpp', '.c'):
            body = re.sub(r'/\*.*?\*/', '', texto, flags=re.S)
            body = re.sub(r'(?m)^\s*//.*$', '', body).strip()
            if not body:
                problemas.append(f'{nombre}: contiene solo comentarios; falta la implementación.')
                continue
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


def _es_borrador_vacio(nombre, texto):
    ext = os.path.splitext(str(nombre))[1].lower()
    if ext == '.js':
        body = re.sub(r'/\*.*?\*/', '', texto, flags=re.S)
        return not re.sub(r'(?m)^\s*//.*$', '', body).strip()
    if ext == '.py' and os.path.basename(nombre) != '__init__.py':
        try:
            import ast
            body = ast.parse(texto).body
            return not body or all(isinstance(node, ast.Pass) for node in body)
        except SyntaxError:
            return False
    return False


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
    if _cumple(debe_detenerse):
        return ['Verificación interrumpida; checkpoint conservado.']
    # Los contratos y la UI abarcan el proyecto de la sesión, también sus
    # dependencias sin editar. Verificar solo los tocados omitía estos fallos.
    archivos = _lista_proyecto_actual(
        archivos, (cache_proyecto.cargar_sesion() or {}).get('archivos'))
    reviewed = (presupuesto if isinstance(presupuesto, dict) else {}).setdefault('borradores_revisados', [])
    if generar or generar_alterno:
        for name in archivos or []:
            if _cumple(debe_detenerse):
                break
            if name not in reviewed and _es_borrador_vacio(name, _leer_texto_ws(name)):
                reviewed.append(name)
                from services.tools.verificador_js import buscar_html_referencia
                _regenerar_archivo_completo(name, 'El archivo es un borrador vacío, sin implementación.',
                    objetivo, generar_alterno, buscar_html_referencia(name), tr, paso,
                    {**(presupuesto or {}), 'max_candidatos': 1}, debe_detenerse, generar=generar)
    verificado_docker = False
    if QUALITY_GATE_ACTIVO and not _cumple(debe_detenerse):
        try:
            from services import quality_gate as _quality_gate
            from utils.workspace import ruta_base as _ruta_base
            datos_cal = _quality_gate.gate_completo(
                _ruta_base(), archivos, tr, paso)
            problemas = list(datos_cal.get("problemas") or [])
            verificado_docker = bool(datos_cal.get("docker"))
            if verificado_docker and datos_cal.get("ok") and not datos_cal.get("ejecucion_docker"):
                tr.aviso("Solo se pudo verificar compilación o análisis estático. No hay prueba funcional compatible.", paso)
        except Exception as exc:
            tr.aviso(f"[calidad] Gate completo no disponible: {exc}", paso)
            problemas = []
    else:
        problemas = []
    problemas += _chequear_consistencia_proyecto(archivos)
    if not es_api and any(str(a).lower().endswith((".html", ".htm")) for a in archivos):
        from services.tools.modulos_web import pendientes
        from utils.workspace import ruta_base
        for faltante in pendientes(ruta_base(), archivos, objetivo.split("Petición actual:\n")[-1]):
            if not any(faltante in mensaje for mensaje in problemas):
                problemas.append(f"Falta implementar {faltante} para completar el proyecto solicitado.")
    for item in (cache_proyecto.cargar_plan_dict() or {}).get('items', []):
        for name in _archivos_en_paso(item.get('texto', '')):
            if not _archivo_del_plan(name, archivos):
                problemas.append(f'Plan pendiente: falta el archivo {name}; no está creado ni verificado.')
    problemas += _chequear_completitud(archivos)
    if es_api:
        # Rigor extra en modo API: nada de entregar una página que "compila"
        # pero cuyos estilos/clases o eventos no están enlazados.
        problemas += _verificacion_entrega_api(archivos, tr, paso)
    problemas += _verificacion_final_archivos(archivos, tr, paso, generar,
                                              debe_detenerse,
                                              generar_alterno, presupuesto,
                                              objetivo)
    if not problemas:
        # Verificación REAL del proyecto: build, tests y smoke run con la
        # receta detectada. Si no hay evidencia, no se entrega.
        if not verificado_docker:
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


def _archivos_en_paso(texto):
    """Referencias explícitas a archivos del plan, sin deducir nombres por tema."""
    return [name for name in re.findall(r'[\w./\\-]+\.[A-Za-z][A-Za-z0-9]{0,9}\b', texto)
            if os.path.splitext(name)[1].lower() in {
                *_EXT_POR_LENGUAJE.values(), *_EXT_LANZADORES, '.png', '.jpg', '.jpeg', '.webp', '.svg', '.ico', '.pdf', '.docx', '.pptx', '.xlsx', '.json', '.toml', '.csv', '.txt', '.zip'}]


def _entrega_unica(objetivo, archivos):
    objetivos = _archivos_en_paso(objetivo or "")
    if len(objetivos) != 1 or len(archivos) != 1:
        return False
    if re.search(r"\b(proyecto|aplicación|aplicacion|varios|múltiples|migración)\b", objetivo, re.I):
        return False
    return os.path.normcase(os.path.normpath(objetivos[0])) == os.path.normcase(os.path.normpath(archivos[0]))


def _archivo_del_plan(nombre, archivos):
    """Resuelve rutas explícitas o un nombre único dentro del proyecto conocido."""
    from utils.workspace import resolver_seguro

    ruta, _ = resolver_seguro(nombre, permitir_raices=True)
    if ruta and os.path.isfile(ruta):
        return ruta
    if '/' in nombre or '\\' in nombre:
        return None
    encontrados = set()
    for archivo in archivos or []:
        if os.path.basename(archivo.replace('\\', '/')).casefold() == nombre.casefold():
            candidato, _ = resolver_seguro(archivo, permitir_raices=True)
            if candidato and os.path.isfile(candidato):
                encontrados.add(os.path.normcase(candidato))
    return encontrados.pop() if len(encontrados) == 1 else None


def _enfocar_progreso(scratch, plan, archivos):
    pendientes = dict.fromkeys(nombre for item in plan.items for nombre in _archivos_en_paso(item["texto"])
                               if not _archivo_del_plan(nombre, archivos))
    proximo = min(pendientes, key=lambda n: os.path.splitext(n)[1].lower() in _EXT_LANZADORES, default="")
    scratch[:] = [m for m in scratch if not (m.get("role") == "system"
                  and str(m.get("content", "")).startswith(_CONTROL_PROGRESO))]
    siguiente = (f"El plan tiene pendiente {proximo}. Prioriza crearlo o consigue el recurso concreto que requiere. "
                 if proximo else "")
    scratch.append({"role": "system", "content": (
        f"{_CONTROL_PROGRESO} Las lecturas repetidas ya están disponibles. "
        f"{siguiente} Haz una acción verificable de escritura, instalación, descarga o prueba. "
        "Si falta un dato imprescindible, indica exactamente cuál.")})


def _python_venv_proyecto(archivos: list) -> str:
    """Intérprete del venv del proyecto (venv/ o .venv/), si existe."""
    raiz = _raiz_proyecto(archivos)
    try:
        from utils.workspace import resolver_seguro
        for rel in ("venv/Scripts/python.exe", ".venv/Scripts/python.exe",
                    "venv/bin/python", ".venv/bin/python"):
            candidato = (os.path.join(raiz, rel)
                         if raiz not in ("", ".") else rel)
            ruta, _b = resolver_seguro(candidato, permitir_raices=True)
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
        # Un archivo en raíz también participa. Omitir su carpeta vacía
        # atribuía todo el proyecto a static/ y ocultaba los tests del backend.
        carpetas.append(partes)
    if not carpetas:
        return "."
    comun = os.path.commonprefix(carpetas)
    return "/".join(comun) if comun else "."


def _verificar_escritorio(archivos, raiz, comando, tr, paso):
    from services.tools.escritorio import ejecutar_ui
    from utils.workspace import resolver_seguro

    # Reutilizar solo una prueba de esta ejecución y de la versión actual.
    # Un wait suelto, otra ventana o una captura anterior no son evidencia.
    versiones = []
    for nombre in archivos:
        ruta, _ = resolver_seguro(nombre, permitir_raices=True)
        try:
            stat = os.stat(ruta)
        except (OSError, TypeError):
            continue
        versiones.append((nombre, stat.st_mtime_ns, stat.st_size))
    firma = hashlib.sha256(repr((raiz, comando, sorted(versiones))).encode()).hexdigest()
    ultimo = {}
    for evento in reversed(tr.eventos):
        if evento.get("tipo") == "escritorio_verificado":
            ultimo = evento
            break
        if (evento.get("tipo") == "tool_fin" and evento.get("ok")
                and evento.get("nombre") in ("instalar", "ejecutar", "ui_escritorio")):
            # Una dependencia o un nuevo intento explícito puede cambiar el resultado.
            break
    if ultimo.get("firma") == firma:
        if not ultimo["ok"]:
            return [ultimo["detalle"]]
        if all(os.path.isfile(resolver_seguro(nombre, permitir_raices=True)[0] or "")
               for nombre in ultimo["capturas"]):
            return []

    parametros = {"comando": comando, "cwd": raiz}
    tr.tool_inicio("ui_escritorio", parametros, paso)
    inicio = time.monotonic()
    from services.tools.result import ResultadoHerramienta
    try:
        checkpoint.antes_tool("ui_escritorio", parametros)
    except ValueError as exc:
        resultado = ResultadoHerramienta(False, str(exc), "por_revisar")
    else:
        resultado = ejecutar_ui(parametros, verificacion=True)
        checkpoint.despues_tool(resultado)
    tr.tool_fin("ui_escritorio", resultado.ok, str(resultado), time.monotonic() - inicio, paso)
    capturas = list(resultado.artefactos)
    ok = resultado.ok and bool(capturas)
    if ok:
        detalle = "UI de escritorio abierta y receptiva. Captura: " + capturas[0]
        for captura in capturas:
            tr.archivo("captura", captura, paso=paso)
    elif resultado.estado == "denegado":
        detalle = "Verificación de escritorio sin permiso para abrir y capturar la aplicación."
    elif resultado.estado == "por_revisar":
        detalle = "Verificación de escritorio pendiente de reconciliar. " + str(resultado)
    else:
        detalle = f"Falló la prueba de escritorio ({comando}):\n{resultado}"
    tr.verificacion(ok, detalle, paso)
    tr.evento("escritorio_verificado", firma=firma, ok=ok, detalle=detalle,
              capturas=capturas, paso=paso)
    return [] if ok else [detalle]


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
    """URL de un servidor registrado en esta ejecución; no sondear otros proyectos."""
    try:
        from services.tools import ejecutar as _ej
        for p in _ej.listar_procesos():
            if p.get("puerto"):
                return f"http://127.0.0.1:{int(p['puerto'])}"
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
        return ["UI pendiente de verificar: inicia el servidor del proyecto y usa ui_web."]
    try:
        from services.tools import navegador as nav
        if es_servidor:
            datos = nav.ejecutar_ui(url=url, acciones=None, analizar=False,
                                    capturas=False, timeout=90)
        else:
            datos = nav.ejecutar_ui(htmls[0], acciones=None, analizar=False,
                                    capturas=False, timeout=90)
    except Exception as e:
        tr.aviso(f"Playwright no disponible: {e}", paso)
        return ["No se pudo comprobar la UI con Playwright: " + str(e)[:200]]
    if not datos or datos.get("error"):
        return ["UI sin verificar: " + str((datos or {}).get("error") or "sin resultado")[:200]]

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


def _pruebas_tras_edicion(archivos, tr, paso, debe_detenerse):
    """Feedback ejecutable temprano, sin arrancar servidores ni instalar nada."""
    if _cumple(debe_detenerse):
        return 'Verificación interrumpida; checkpoint conservado.'
    from services.tools import entorno, pruebas
    raiz = _raiz_proyecto(archivos)
    datos = entorno.detectar(raiz or '.', detallado=True)
    if not datos.get('ok') or not (datos.get('receta') or {}).get('probar'):
        return None
    salida = pruebas._h_probar({'cwd': raiz or '.'}) or ''
    ok = salida.startswith('OK')
    tr.verificacion(ok, 'Pruebas tras editar: ' + salida.split('\n', 1)[0][:250], paso)
    checkpoint.actualizar(verificacion_modulo={'ok': ok, 'detalle': salida[:4000]})
    return '' if ok else salida[:4000] or 'No hubo resultado de las pruebas.'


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
    if receta.get("runtime") == "rustc":
        salida = pruebas.probar_rust_independiente(datos)
        ok = salida.startswith("OK")
        tr.verificacion(ok, salida[:300], paso)
        return [] if ok else [salida]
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
            tr.aviso("UI web: ejecución pendiente de Playwright", paso)
        return problemas

    if ui == "desktop":
        comandos = receta.get("ejecutar") or []
        if not comandos:
            detalle = "Falló la prueba de escritorio: falta un comando de inicio en la receta."
            tr.verificacion(False, detalle, paso)
            return [detalle]
        problemas = _verificar_escritorio(archivos, raiz or ".", comandos[0], tr, paso)
        ultimo_flujo = next((e for e in reversed(tr.eventos)
                             if e.get("tipo") == "flujo_escritorio"), None)
        if not problemas and ultimo_flujo and not ultimo_flujo["ok"]:
            problemas.append("Falló la prueba de escritorio del flujo solicitado:\n"
                             + ultimo_flujo["detalle"])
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


_FAMILIAS_WEB = frozenset((".html", ".htm", ".js", ".mjs", ".cjs", ".css"))
_FAMILIAS_SHELL = frozenset((".ps1", ".bat", ".cmd", ".sh"))


def _familia_archivo(nombre):
    ext = os.path.splitext(str(nombre or ""))[1].lower()
    if ext in _FAMILIAS_WEB:
        return "web"
    if ext == ".py":
        return "python"
    if ext in _FAMILIAS_SHELL:
        return "shell"
    if ext == ".pdsprj":
        return "proteus"
    return ext or "otro"


def _lista_proyecto_actual(tocados, previos):
    """No mezcla HTML/código de otra sesión en una tarea que no es web."""
    tocados = list(tocados or [])
    previos = list(previos or [])
    if not tocados or not previos:
        return _lista_proyecto(tocados, previos)
    familias = {_familia_archivo(a) for a in tocados}
    if familias <= {"shell", "proteus", "otro"}:
        return _lista_proyecto(tocados, [])
    relevantes = [a for a in previos if _familia_archivo(a) in familias]
    return _lista_proyecto(tocados, relevantes)


def _revision_visual_humana(archivos: list, tr, paso, revisar_visual_cb):
    """Captura final del proyecto y pide al usuario APROBAR o RECHAZAR.

    Devuelve (aprobado, motivo, ruta_png). Si no hay callback/navegador/captura
    se considera aprobado (no bloquea la entrega)."""
    if not revisar_visual_cb or not VISUAL_APROBACION_ACTIVA:
        return True, "", ""
    try:
        from services.tools import verificador_visual as vv
        htmls = [str(a) for a in (archivos or [])
                 if str(a).lower().endswith((".html", ".htm"))]
        if not htmls:
            from utils.workspace import resolver_seguro
            for evento in reversed(getattr(tr, "eventos", [])):
                if evento.get("tipo") == "archivo" and evento.get("accion") == "captura":
                    png, _ = resolver_seguro(evento.get("nombre"))
                    if png and vv.imagen_valida(png):
                        aprobado, motivo = revisar_visual_cb(
                            png, "Captura de la app de escritorio obtenida en esta ejecución.")
                        return bool(aprobado), (motivo or ""), png
            return True, "", ""
        if not vv.navegador_disponible():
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
    if _fallo_prueba_escritorio(problemas):
        return (
            "PRUEBA REAL DE ESCRITORIO PENDIENTE. Usa la salida para corregir "
            "la causa y vuelve a abrir la aplicación tú mismo con ui_escritorio. "
            "Comprueba un flujo principal con clic o teclado y assert_title o "
            "assert_text cuando sea posible, toma una captura y cierra la app. "
            "Si falta una dependencia, instálala en el entorno del proyecto. "
            "La verificación forma parte de esta ejecución.\n" + lista)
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


def _fallo_prueba_escritorio(problemas):
    return any(p.startswith("Falló la prueba de escritorio") for p in problemas)


def _cierre_con_problemas(archivos: list, problemas: list,
                          ultima_respuesta: str) -> str:
    """Cierre HONESTO: se agotaron las rondas de corrección y aún hay
    errores. Nunca se entrega un 'Listo' falso."""
    nombres = ", ".join(str(a) for a in archivos[:8])
    base = f'Trabajo guardado en {nombres}.' if nombres else 'No se confirmaron cambios de archivos.'
    def resumen(problema):
        # El diagnóstico completo permanece en la traza para la reparación.
        texto = str(problema)
        if "#< CLIXML" in texto:
            texto = texto.split("#< CLIXML", 1)[0].rstrip()
        if texto.startswith("Los tests fallaron"):
            comando = re.search(r"(?m)^comando: (.+)", texto)
            orden = comando[1].strip() if comando else "las pruebas"
            if "could not find `Cargo.toml`" in texto:
                return "Falta Cargo.toml en la carpeta del proyecto."
            if "is not recognized" in texto or "no se reconoce" in texto:
                return f"No encontré el ejecutable para {orden}."
            causa = next((linea.strip() for linea in texto.splitlines()
                          if re.match(r"(?i)^\s*(error\b|failed\s|fail:|assertionerror|thread .+ panicked)", linea)), "")
            return f"No se pudo completar {orden}." + (" " + causa[:220] if causa else "")
        return texto[:320]

    detalle = "\n".join(f"- {resumen(p)}" for p in problemas[:4])
    return base + " AVISO IMPORTANTE. Quedó pendiente verificar lo siguiente.\n" + detalle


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
            and not getattr(ultima_respuesta, 'tool_calls', None)
            and not any(eco in bajo for eco in _ECOS_SISTEMA)
            and not _anuncia_continuacion(limpia))
    if util:
        return limpia
    if not archivos:
        return ("No logré completar la tarea: me quedé sin avances que "
                "mostrar. ¿La reformulas o la dividimos en pasos más pequeños?")
    nombres = ", ".join(str(a) for a in archivos[:8])
    return (f"Archivos guardados: {nombres}. "
            "Puedes abrirlos desde las tarjetas del chat.")


def _recuperar_tarea_documento(objetivo, emitir=None, debe_detenerse=None):
    """Si el bucle se corta en una tarea de PDF, la termina Python."""
    try:
        from services.tareas_documentos import (
            detectar_tarea_documento_imagen, detectar_tarea_investigacion_pdf,
            ejecutar_documento_imagenes, ejecutar_investigacion_pdf)
        run = actual()
        config = run.config if run else {}
        imagenes = list(config.get("_adjuntos_imagenes") or [])
        detalle = str(objetivo or "")
        if "Petición actual:\n" in detalle:
            detalle = detalle.split("Petición actual:\n", 1)[1]
        tarea = detectar_tarea_investigacion_pdf(
            detalle, permitir_sin_investigacion=True)
        if not tarea and imagenes:
            tarea = detectar_tarea_documento_imagen(detalle)
        if not tarea:
            return ""
        if tarea.get("tipo") == "documento_imagen":
            return ejecutar_documento_imagenes(
                tarea, imagenes,
                descripcion=config.get("_adjuntos_descripcion", ""),
                traza_cb=emitir, debe_detenerse=debe_detenerse)
        return ejecutar_investigacion_pdf(
            tarea, traza_cb=emitir, debe_detenerse=debe_detenerse,
            imagenes=imagenes)
    except Exception as exc:
        print(f"[DOC] No se pudo recuperar la tarea: "
              f"{type(exc).__name__}: {exc}")
        return ""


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

# Quejas/fallos: si el usuario dice que algo NO funciona, es una corrección
# del proyecto existente aunque no use un verbo de edición explícito.



def _palabras_significativas(texto: str) -> set:
    return {w for w in re.findall(r"[a-záéíóúñ]{4,}", (texto or "").lower())
            if w not in _STOP_SEGUIMIENTO}


def _es_seguimiento_de(objetivo, sesion):
    from services.intent import detectar
    return detectar(objetivo, sesion=sesion).seguimiento


def _inyeccion_archivos_proyecto(archivos, max_por_archivo=3000, max_total=8000, objetivo=""):
    from services.context_budget import contexto_archivos
    header = 'ARCHIVOS DEL PROYECTO (fuente actual):\n'
    query = objetivo.split('\n\nPetición actual:\n', 1)[-1]
    return header + contexto_archivos(archivos, _leer_texto_ws, query, max(0, max_total - len(header)), max_por_archivo)


def _refrescar_fuentes(scratch, archivos, objetivo):
    from services.context_budget import mensajes_archivos
    def fuente(message):
        text = str(message.get('content', ''))
        return message.get('role') == 'system' and (text.startswith('ARCHIVOS DEL PROYECTO') or
            bool(re.match(r'^--- .+\(contenido ACTUAL, líneas numeradas\)', text)))
    current = [message for message in scratch if fuente(message)]
    updated = mensajes_archivos(_inyeccion_archivos_proyecto(archivos, objetivo=objetivo))
    if current == updated:
        return scratch
    return [message for message in scratch if not fuente(message)] + updated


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


@sesion_archivos
def ejecutar_tarea(mensajes: list, generar, *, emitir=None, max_pasos: int = MAX_PASOS,
                   debe_detenerse=None, pedir_permiso=None, plan: Plan = None,
                   objetivo: str = "", generar_alterno=None,
                   presupuesto=None, es_api: bool = False,
                   revisar_visual_cb=None, es_codigo=None,
                   gestor_contexto=None) -> dict:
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
    from services.context_manager import GestorContexto
    if isinstance(gestor_contexto, GestorContexto):
        gestor_contexto.traza = tr
    guard = LoopGuard(ajustes_bucle())
    destinos_por_contenido = {}
    errores_edicion = set()
    rechazos_sin_avance = 0
    evidencias_plan = EvidenciasPlan()
    avances_plan_vistos = set()
    vigilancia = None
    aborto_bucle = False
    pausa_permiso = False
    from services import edicion_estatica
    solo_edicion = edicion_estatica.sin_terminal(objetivo)
    paso_actual = 0

    firma_estado = None
    paso_estado = -1
    ultimo_paso_cierre = False

    def contexto_generacion(msgs):
        nonlocal firma_estado, paso_estado
        restriccion = guard.restringida(paso_actual)
        if restriccion in (*_TOOLS_ESCRITURA, "ejecutar", "probar", "actualizar_plan"):
            restriccion = ""
        alerta = ""
        preferida = ""
        if guard.decision:
            decision = guard.decision
            faltantes = [nombre for item in p.items if not item["hecho"]
                         for nombre in _archivos_en_paso(item["texto"])
                         if not any(Path(ruta).name == Path(nombre).name
                                    for ruta in (vigilancia.existentes() if vigilancia else ()))]
            siguiente = ("Usa crear para completar " + ", ".join(dict.fromkeys(faltantes)) + "."
                         if faltantes else "Avanza con crear o editar, o ejecuta una prueba nueva.")
            alerta = f"{decision.motivo} con {decision.herramienta}. Siguiente acción: {siguiente}"
            if restriccion:
                alerta += f" {restriccion} está temporalmente restringida."
            pendiente = next((it for it in p.items if not it["hecho"]), None)
            if (decision.nivel == 2 and guard.restringida(paso_actual)
                    and ajustes_bucle()["tool_choice_escritura"] and pendiente
                    and pendiente["tipo"] == "creacion"):
                preferida = "crear" if faltantes else "editar"
        if ultimo_paso_cierre:
            alerta += " Se acerca el límite de pasos. Completa lo esencial y reporta lo verificado."
        archivos = vigilancia.resumen() if vigilancia else ()
        firma = (p.to_dict(), archivos, alerta)
        programado = paso_actual % ajustes_bucle()["pasos_estado"] == 0
        cambio = firma != firma_estado
        incluir = cambio or programado or paso_actual == paso_estado
        if incluir:
            estado = asistente_local.estado_transitorio(
                paso_actual, max_pasos, objetivo, p, archivos, alerta)
            if paso_actual != paso_estado:
                tr.contexto(estado, paso_actual)
            firma_estado, paso_estado = firma, paso_actual
            # Conservar la instrucción más reciente (p. ej., diagnóstico de prueba)
            # y no intercalar mensajes en una secuencia tool_calls/tool.
            pos = len(msgs)
            while pos and msgs[pos - 1].get("role") == "system":
                pos -= 1
            return [*msgs[:pos], {"role": "system", "content": estado}, *msgs[pos:]], (restriccion, preferida)
        return msgs, (restriccion, preferida)

    presupuesto = presupuesto if isinstance(presupuesto, dict) \
        else _presupuesto_inicial()

    def registrar_generacion(resultado, origen):
        uso = getattr(resultado, "usage", {})
        if gestor_contexto is not None and uso:
            if isinstance(gestor_contexto, GestorContexto):
                gestor_contexto.registrar_usage(uso, origen=origen, paso=paso_actual)
            else:
                gestor_contexto.registrar_usage(uso)

    from services.generation import ArgumentosInvalidos, formato_herramientas
    errores_argumentos = 0
    correccion_argumentos = []

    def generar_medido(msgs, origen="verificacion"):
        t_gen = time.monotonic()
        msgs, restriccion = contexto_generacion(msgs) if origen == "bucle" else (msgs, ("", ""))
        modo = "normal"
        if origen == "bucle" and es_api and errores_argumentos:
            modo = "completo" if errores_argumentos == 1 else "bloques"
        if origen == "bucle" and correccion_argumentos:
            # La reparación es transitoria. No inyectar el mismo aviso en cada turno
            # ni obligar al modelo a repetir la herramienta que acaba de fallar.
            msgs = [*msgs, *correccion_argumentos]
            correccion_argumentos.clear()
            restriccion = (restriccion[0], "")
        token = _restriccion.set(restriccion)
        formato = formato_herramientas.set(modo)
        try:
            resultado = generar(msgs)
            registrar_generacion(resultado, origen)
            return resultado
        finally:
            formato_herramientas.reset(formato)
            _restriccion.reset(token)
            _registrar_generacion(presupuesto, time.monotonic() - t_gen)

    def alterno_medido(msgs):
        fn = generar_alterno if generar_alterno is not None else generar
        t_gen = time.monotonic()
        token = _restriccion.set(("", ""))
        try:
            resultado = fn(msgs)
            registrar_generacion(resultado, "verificacion")
            return resultado
        finally:
            _restriccion.reset(token)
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
    recovery = checkpoint.contexto_recuperacion()
    if recovery:
        scratch.append({"role": "system", "content": recovery})

    peticion_actual = str(objetivo or "").split("Petición actual:\n", 1)[-1]
    from services.politica_pruebas import archivo_pruebas, solicitaron_pruebas
    permite_tests = solicitaron_pruebas(peticion_actual)
    destinos = (edicion_estatica.destinos_explicitos(peticion_actual, _archivos_en_paso(peticion_actual))
                if solo_edicion else set())
    es_construccion = (bool(es_codigo) if es_codigo is not None
                       else _es_tarea_construccion(peticion_actual))

    # Modo API: reconocer el entorno ANTES de escribir. La receta evita que el
    # modelo invente comandos o entregue sin compilar/probar. No se inyecta en
    # un saludo o chat: eso hacía que mencionara archivos del workspace.
    if not solo_edicion and es_api and es_construccion and _es_tarea_construccion(peticion_actual):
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

    # Follow-up sobre el proyecto existente: se inyecta el contenido ACTUAL de
    # sus archivos para que el modelo edite sin ir a ciegas (menos pasos, menos
    # errores) y no se le exige plan nuevo (es una modificación, no una obra).
    es_seguimiento = False
    try:
        sesion_previa = cache_proyecto.cargar_sesion() or {}
    except Exception:
        sesion_previa = {}
    plan_pendiente = bool(sesion_previa.get("objetivo") and any(not it.get("hecho") for it in p.items))
    if _es_seguimiento_de(objetivo, {**sesion_previa, "plan_pendiente": plan_pendiente}):
        es_seguimiento = True

    # Si el usuario RETOMÓ una sesión del historial (combobox), el siguiente
    # turno SIEMPRE continúa esa sesión, aunque el texto no parezca follow-up.
    try:
        if cache_proyecto.consumir_marcador_continuacion():
            es_seguimiento = True
            es_construccion = es_codigo is not False
    except Exception:
        pass

    # Un follow-up que modifica un proyecto existente ES trabajo de
    # construcción: activa las guardas de cierre/rescate aunque el mensaje del
    # usuario ("continúa", "ya faltó tal cosa") no traiga señal explícita.
    if es_seguimiento:
        es_construccion = es_codigo is not False
    elif es_construccion:
        # Proyecto NUEVO: se crea una sesión nueva en el historial (se guarda
        # automáticamente al terminar el turno) y el plan anterior NO se hereda.
        try:
            if actual() is None:
                cache_proyecto.nueva_sesion(objetivo, canal="tecnico")
        except Exception:
            pass
        if not plan_proporcionado:
            p = Plan()

    # Pintar el plan SOLO después de decidir si es continuación o proyecto
    # nuevo (un plan viejo completo no debe aparecer en una obra nueva).
    if p.items:
        for item in p.items:
            if (item["hecho"] and (es_seguimiento or plan_proporcionado)
                    and requiere_revision_pdf(item) and not revision_pdf_vigente(item)):
                p.marcar(item["texto"], False)
            for name in _archivos_en_paso(item.get('texto', '')):
                if item.get('hecho') and not _archivo_del_plan(name, sesion_previa.get('archivos')):
                    p.marcar(item['texto'], False)
                    tr.aviso(f'Plan reconciliado: {name} no existe; sigue pendiente.', 0)
        cache_proyecto.guardar_plan(p)
        tr.plan(p.items, 0)
        pendientes_plan = sum(1 for it in p.items if not it["hecho"])
        if pendientes_plan:
            tr.contexto(f"Continuando plan guardado: "
                        f"{pendientes_plan} pendiente(s)", 0)

    # Memoria del proyecto (cache/). En un proyecto NUEVO distinto al de la
    # sesión anterior, la memoria completa CONFUNDE al modelo pequeño (cree
    # que debe seguir con el proyecto viejo): se sustituye por una aclaración
    # corta de "no toques los archivos anteriores".
    resumen_cache = cache_proyecto.resumen_para_prompt(
        incluir_sin_sesion=bool(es_seguimiento or (
            es_construccion and _es_tarea_construccion(peticion_actual))))
    if es_construccion and not es_seguimiento and sesion_previa.get("archivos"):
        previos = ", ".join(str(a) for a in sesion_previa["archivos"][:6])
        scratch.append({"role": "system", "content": (
            "ATENCIÓN: en esta carpeta existe OTRO proyecto anterior ("
            + previos + "). La petición actual es un proyecto NUEVO e "
            "independiente: crea archivos NUEVOS con nombres propios del "
            "nuevo proyecto. NO "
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
        if _archivos_prev:
            inyeccion = _inyeccion_archivos_proyecto(_archivos_prev, objetivo=objetivo)
            from services.context_budget import mensajes_archivos
            scratch.extend(mensajes_archivos(inyeccion))
            tr.contexto("Archivos del proyecto inyectados (edición directa)", 0)
    ultima_respuesta = ""
    archivos_tocados = []
    carpeta_activa = ""
    contenidos_guardados = []
    ultima_firma_escritura = None
    escrituras_identicas = 0
    ultima_firma_lectura = None
    ultimo_archivo_leido = None
    lecturas_repetidas = 0
    pasos_solo_lectura = 0
    fallo_generacion = False
    rechazos_visuales = 0
    esperando_cambio_visual = False
    esperas_cambio_visual = 0
    ultima_firma_error = None
    archivos_rotos = {}
    modulos_guardados = set()
    fallos_verif = {}
    fallos_pruebas = {}
    reintentos_llamada = 0
    continuaciones_truncado = 0
    salidas_falsas = 0
    narraciones = 0
    analisis_respuestas = 0
    reintentos_compactacion = 0
    correcciones_consistencia = 0
    pidio_plan = bool(p.items)
    enfocar_modulos = False
    intentos_modulo = {}
    borradores_modulo = {}
    ultimo_paso_con_progreso = 0
    evidencias_vistas = set()
    lecturas_sin_novedad = 0
    enfocar_siguiente = False
    convergido = False
    servidor_codigo_tocado = False
    servidor_reiniciado = False
    limite_pasos = max_pasos
    problemas = []
    archivos_reanudados = []
    if not solo_edicion and es_api and es_seguimiento and sesion_previa.get("archivos") and (
            sesion_previa.get("agotado") or checkpoint.cargar().get("pendientes")):
        from services.tools.entorno import detectar as detectar_entorno
        candidatos = _lista_proyecto([], sesion_previa["archivos"])
        entorno_previo = detectar_entorno(_raiz_proyecto(candidatos), detallado=True)
        if entorno_previo.get("ui") == "desktop":
            archivos_reanudados = candidatos
            comandos = entorno_previo.get("receta", {}).get("ejecutar") or []
            if comandos and not _cumple(debe_detenerse):
                problemas = _verificar_escritorio(
                    candidatos, _raiz_proyecto(candidatos), comandos[0], tr, 0)
                if problemas:
                    scratch.append({"role": "system",
                                    "content": _mensaje_correccion_calidad(problemas)})
                else:
                    scratch.append({"role": "system", "content": (
                        "El lanzador existente abrió una ventana receptiva. "
                        "Completa el flujo funcional pendiente y captura su resultado.")})

    def _reintentar_compacto(paso, parcial=""):
        """Compacta y pide una sintesis final sin exponer limites al usuario."""
        nonlocal reintentos_compactacion
        if (gestor_contexto is None or reintentos_compactacion >= 2
                or _cumple(debe_detenerse)):
            return None
        reintentos_compactacion += 1
        if str(parcial or "").strip():
            scratch.append({"role": "assistant", "content": str(parcial)})
        try:
            compactado = gestor_contexto.preparar(
                scratch, tools=None, objetivo=objetivo, forzar=True)
            scratch[:] = compactado
        except Exception as exc:
            tr.pensamiento(f"No se pudo compactar el contexto: {exc}", paso)
            return None
        instruccion = (
            "Retoma la tarea desde el siguiente pendiente confirmado. Usa las herramientas y "
            "la evidencia conservada para continuar." if es_construccion else
            "Usa el resumen y la evidencia disponible para entregar una respuesta concisa.")
        temporal = [*scratch, {"role": "system", "content": instruccion}]
        try:
            nuevo = generar_medido(temporal, origen="compactacion")
            if isinstance(nuevo, ResultadoGeneracion) and nuevo.incompleto:
                return None
            return nuevo
        except Exception as exc:
            tr.pensamiento(f"El reintento compactado no termino: {exc}", paso)
            return None

    while paso_actual < limite_pasos:
        if _cumple(debe_detenerse):
            break
        paso_actual += 1
        paso = paso_actual
        turno_enfocado, enfocar_siguiente = enfocar_siguiente, False
        tr.iteracion(paso, f"Paso {paso} de {limite_pasos}", paso)
        # El presupuesto de continuaciones es POR PASO (cada generación puede
        # cortarse; agotarlo en el paso 1 condenaba a todos los demás).
        continuaciones_truncado = 0

        if paso > 1:
            project_files = _lista_proyecto(archivos_tocados, sesion_previa.get("archivos"))
            if project_files:
                scratch = _refrescar_fuentes(scratch, project_files, objetivo)
        ultimo_paso_cierre = paso >= max(1, (max_pasos * 4 + 4) // 5)

        # Reintentos acotados e interrumpibles. Los 4xx permanentes no se repiten.
        texto = None
        ultimo_error_gen = None
        interrumpido = False
        modulo = ""
        if ((enfocar_modulos or (p.items and not es_seguimiento and not plan_proporcionado))
                and es_construccion and not es_api and not solo_edicion and not carpeta_activa
                and archivos_tocados and sum(intentos_modulo.values()) < 8):
            from services.tools import modulos_web
            from utils.workspace import ruta_base
            pendientes_web = modulos_web.pendientes(ruta_base(), archivos_tocados, peticion_actual)
            orden = sorted(pendientes_web, key=lambda n: (n not in borradores_modulo, Path(n).suffix == ".rs"))
            modulo = next((n for n in orden if intentos_modulo.get(n, 0) < 2
                           and (permite_tests or not archivo_pruebas(n))), "")
            if modulo:
                intentos_modulo[modulo] = intentos_modulo.get(modulo, 0) + 1
                tr.aviso(f"Falta {modulo}. Generando solo ese archivo.", paso)
        for intento_gen in range(1, 4):
            if _cumple(debe_detenerse):
                interrumpido = True
                break
            try:
                if modulo:
                    texto = alterno_medido(modulos_web.solicitud(
                        modulo, pendientes_web[modulo], peticion_actual,
                        borradores_modulo.get(modulo), intentos_modulo[modulo] > 1))
                else:
                    texto = generar_medido(scratch, origen="bucle")
                if texto is None:
                    texto = ""
                ultimo_error_gen = None
                break
            except Exception as e:
                ultimo_error_gen = e
                from services.api_client import ErrorContexto
                if isinstance(e, ErrorContexto) and gestor_contexto is not None:
                    try:
                        compactado = gestor_contexto.preparar(
                            scratch, tools=None, objetivo=objetivo, forzar=True)
                        scratch[:] = compactado
                        tr.aviso("Contexto de entrada compactado; reintentando la llamada.", paso)
                    except Exception as exc_ctx:
                        tr.aviso(f"No se pudo compactar el contexto: {exc_ctx}", paso)
                transitorio = getattr(e, "reintentable", _es_error_de_conexion(e))
                if not transitorio or intento_gen == 3:
                    break
                tr.evento("fase", texto=f"reconectando ({intento_gen}/3)", paso=paso)
                limite = time.monotonic() + 2 ** (intento_gen - 1)
                while time.monotonic() < limite and not _cumple(debe_detenerse):
                    time.sleep(min(0.05, max(0, limite - time.monotonic())))
        if isinstance(texto, ResultadoGeneracion) and texto.incompleto:
            interrumpido = texto.estado == "cancelado"
            if es_construccion and not es_api and not interrumpido:
                proposed = _proponer_tras_accion_cortada(texto, objetivo, generar_medido,
                    alterno_medido, tr, paso, presupuesto, debe_detenerse)
                if proposed:
                    if proposed not in archivos_tocados:
                        archivos_tocados.append(proposed)
                    ultimo_paso_con_progreso = paso
                    scratch.append({'role': 'system', 'content': (
                        f'El modelo propuso {proposed} directamente y se validó su sintaxis. '
                        'La acción parcial NO se ejecutó. Comprueba ahora contratos, pruebas y funcionamiento real; '
                        'el archivo actualizado es la fuente actual. No afirmes éxito solo por sintaxis.')})
                    checkpoint.actualizar(archivos=archivos_tocados, estado='generando')
                    continue
            ultimo_error_gen = RuntimeError(texto.error or f"Generación {texto.estado}; trabajo conservado")
            if not interrumpido:
                detalle = str(texto.error or "").lower()
                compactable = (texto.estado in ("truncado", "vacio")
                               or any(t in detalle for t in (
                                   "token", "límite", "limite", "contexto",
                                   "context")))
                compacto = (_reintentar_compacto(paso, str(texto))
                            if compactable else None)
                if compacto is not None:
                    texto = compacto
                    ultimo_error_gen = None
                    fallo_generacion = False
                else:
                    print(f"[GEN] No se pudo cerrar la respuesta: {ultimo_error_gen}")
                    tr.aviso("Conservé el contexto para continuar.", paso)
                    fallo_generacion = True
                    ultima_respuesta = str(texto)
                    break
            else:
                ultima_respuesta = str(texto)
                break
        if texto is None and not interrumpido:
            compacto = _reintentar_compacto(paso)
            if compacto is not None:
                texto = compacto
                ultimo_error_gen = None
                fallo_generacion = False
            else:
                print(f"[GEN] Se agotaron los reintentos: {ultimo_error_gen}")
                tr.pensamiento("Se conservó el contexto de la sesión.", paso)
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
        while (not getattr(texto, "tool_calls", None) and _hay_llamada_incompleta(texto) and continuaciones_truncado < 4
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

        nativas = texto.tool_calls if isinstance(texto, ResultadoGeneracion) else []
        try:
            llamadas = texto.llamadas() if nativas else protocolo.extraer_llamadas(texto)
        except ValueError as exc:
            errores_argumentos += 1
            tr.pensamiento(str(exc), paso)
            if errores_argumentos >= 3:
                ultima_respuesta = "No pude validar la operación solicitada. Descarté las instrucciones dañadas."
                fallo_generacion = True
                break
            accion = ("Emite una sola llamada válida y breve. Usa rutas relativas con /, sin barras inversas. Escapa comillas y saltos de línea."
                      if errores_argumentos == 1 else
                      "Usa una sola herramienta en formato [TOOL: nombre | parametro: valor] según el catálogo.")
            if isinstance(exc, ArgumentosInvalidos) and errores_argumentos == 1:
                correccion_argumentos.append({"role":"assistant","content":
                    "Datos de mi operación rechazada, sin ejecutar: " + exc.evidencia()})
            correccion_argumentos.append({"role": "system", "content": str(exc) + ". No se ejecutó nada. " + accion})
            continue
        if modulo:
            bloques = []
            if len(llamadas) == 1 and llamadas[0]["nombre"] == "crear":
                datos_modulo = llamadas[0]["params"]
                destino = datos_modulo.get("nombre")
                if isinstance(destino, str) and destino in pendientes_web:
                    bloques = [(Path(destino).suffix[1:], str(datos_modulo.get("contenido") or ""))]
            elif not llamadas and "[TOOL" not in texto.upper():
                bloques = _bloques_codigo(texto, incluir_incompletos=False)
                if not bloques and "```" not in texto and not getattr(texto, "incompleto", False):
                    bloques = [("", texto.strip())]
            llamadas = []
            propuestas = modulos_web.asignar(modulo, pendientes_web, bloques, peticion_actual)
            for destino, codigo in propuestas.items():
                if (not codigo.strip() or len(codigo) > _MAX_CHARS_CANDIDATO
                        or re.match(r"\s*(?:<!doctype|<html\b)", codigo, re.I)
                        or _cumple(debe_detenerse)):
                    continue
                anterior = _leer_texto_ws(destino) if _archivo_del_plan(destino, []) else None
                if anterior is not None and not (
                        destino.endswith(".rs") and modulos_web.saludo_rust(anterior, peticion_actual)):
                    continue
                if destino.endswith(".rs") and (anterior is not None or destino != modulo or destino in borradores_modulo):
                    error = modulos_web.validar_rust(codigo)
                    if error:
                        borradores_modulo[destino] = (codigo, error)
                        tr.aviso(f"Conservé el borrador de {destino} para corregirlo. {error[:220]}", paso)
                        continue
                if destino != modulo:
                    tr.aviso(f"Recuperé código para {destino}. Aún falta {modulo}.", paso)
                if anterior is None:
                    accion = "crear"
                    parametros = {"nombre": destino, "contenido": codigo, "sobrescribir": False}
                else:
                    accion = "editar"
                    parametros = {"nombre": destino, "anterior": anterior, "nuevo": codigo}
                llamadas.append({"nombre": accion, "params": parametros, "crudo": str(texto)})
            if not llamadas:
                if not borradores_modulo:
                    tr.aviso(f"No encontré una implementación completa para {modulo}.", paso)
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
                    "Indica el nombre real del archivo, el rango de líneas "
                    "actual y el código de sustitución en nuevo. Cierra con "
                    "[/TOOL]. No pongas cercas Markdown dentro de la llamada.")})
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
            if not solo_edicion and es_construccion and not archivos_tocados and not errores_edicion:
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
            if (not solo_edicion and es_construccion and not es_api and not archivos_tocados
                    and ultimo_archivo_leido and salidas_falsas):
                proposed = _proponer_modulo_verificado(ultimo_archivo_leido,
                    'El agente leyó este módulo pero intenta finalizar sin aplicar la modificación solicitada.',
                    objetivo, generar_medido, alterno_medido, tr, paso, presupuesto, debe_detenerse)
                if proposed:
                    archivos_tocados.append(proposed)
                    ultimo_paso_con_progreso = paso
                    scratch.append({'role': 'system', 'content': (
                        f'Se aplicó una propuesta del modelo para {proposed} con sintaxis válida. '
                        'Comprueba ahora los contratos y las pruebas reales; la funcionalidad sigue pendiente.')})
                    checkpoint.actualizar(archivos=archivos_tocados, estado='generando')
                    continue
            verificables = archivos_tocados or archivos_reanudados
            if (es_construccion and not verificables and salidas_falsas < 2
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
                scratch = [m for m in scratch if not (m.get("role") == "system" and m.get("content") == empuje)]
                scratch.append({"role": "system", "content": empuje})
                continue
            if solo_edicion and es_construccion and verificables:
                break
            # PUERTA DE CALIDAD: SIEMPRE corre (aunque se haya pedido parada:
            # los arreglos mecánicos no gastan generación y pueden convertir
            # un proyecto roto en funcional). Las rondas de corrección del
            # modelo solo se piden si no se está deteniendo.
            problemas = []
            if es_construccion and es_codigo is True and not verificables:
                problemas.append('La modificación solicitada no tiene cambios de archivos confirmados en esta ejecución.')
                texto = _cierre_con_problemas([], problemas, texto)
            if es_construccion and verificables:
                deteniendo = _cumple(debe_detenerse)
                problemas = _puerta_de_calidad(
                    verificables, tr, paso,
                    None if deteniendo else generar_medido, debe_detenerse,
                    None if deteniendo else alterno_medido, presupuesto,
                    objetivo=objetivo, es_api=es_api)
                problemas += _problema_servidor_sin_reinicio(
                    es_api, servidor_codigo_tocado, servidor_reiniciado)
            visuales_pendientes = [
                it for it in p.items if (es_seguimiento or plan_proporcionado or pidio_plan)
                and requiere_revision_pdf(it) and (not it["hecho"] or not revision_pdf_vigente(it))]
            for item in visuales_pendientes:
                if item["hecho"]:
                    p.marcar(item["texto"], False)
            if (visuales_pendientes and correcciones_consistencia < _MAX_CORRECCIONES_CALIDAD
                    and not _cumple(debe_detenerse)):
                correcciones_consistencia += 1
                instruccion = ("Completa la revisión pendiente con capturar_pagina sobre la ruta "
                               "del PDF final. Usa sus imágenes y corrige las hojas con defectos. "
                               "Marca el paso con actualizar_plan tipo verificacion. Si la herramienta "
                               "indica que falta visión, informa ese impedimento concreto.")
                tr.aviso(instruccion, paso)
                scratch.append({"role": "system", "content": instruccion})
                continue
            if es_construccion and any(it["tipo"] for it in p.items):
                problemas.extend(f"Paso {it['id']} pendiente de evidencia: {it['texto']}"
                                 for it in p.items if not it["hecho"])
            if visuales_pendientes and not (es_construccion and verificables):
                problemas.extend(f"Falta la evidencia visual de «{it['texto']}»." for it in visuales_pendientes)
                texto = _cierre_con_problemas(archivos_tocados, problemas, texto)
            # Sanear SIEMPRE el texto final si trae protocolo crudo o está
            # vacío (aunque no haya archivos: nunca mostrar [TOOL al usuario).
            if "[TOOL" in texto.upper() or not texto.strip():
                texto = _respuesta_cierre(archivos_tocados, texto)
            if es_construccion and verificables:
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
                    if _fallo_prueba_escritorio(problemas):
                        limite_pasos = max(limite_pasos, max_pasos + 8)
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
            checkpoint.actualizar(estado="pendiente" if problemas else "terminado", pendientes=problemas)
            tr.fin(texto, paso)
            cache_proyecto.guardar_sesion({
                "objetivo": objetivo,
                "archivos": _lista_proyecto(archivos_tocados, sesion_previa.get("archivos")),
                "plan": p.to_dict(),
                "resumen": protocolo.limpiar_bloques(texto)[:400],
                "agotado": bool(problemas),
            })
            return {"respuesta": protocolo.limpiar_bloques(texto), "pasos": paso,
                    "plan": p, "eventos": tr.eventos, "agotado": bool(problemas),
                    "archivos": archivos_tocados}

        resultados = []
        escritura_ok_paso = False
        extras_rescate = []
        reensamblados_paso = []
        # El modelo parte a veces un editar en dos llamadas complementarias:
        # Python las fusiona (menos errores, menos pasos).
        from copy import deepcopy
        for llamada in llamadas:
            llamada["_argumentos_originales"] = deepcopy(llamada.get("params") or {})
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
        estados_antes = {it["id"]: it["estado"] for it in p.items}
        # Lecturas NUEVAS (archivo/rango distinto) en este paso: reconocer el
        # terreno es progreso real (el modelo necesita leer varios archivos
        # para diagnosticar). Sin esto, 3 pasos de diagnóstico mataban la tarea.
        lecturas_nuevas_paso = 0
        lecturas_paso = 0
        verificaciones_nuevas_paso = 0
        lecturas_efectivas_paso = 0
        entrega_leida = False
        entrega_guardada = (not es_api and es_construccion and not p.items
                            and _entrega_unica(objetivo, archivos_tocados))
        if vigilancia is None and llamadas:
            vigilancia = Vigilancia()
        acciones_guard = []
        repeticion_bloqueada = False
        for ll in llamadas:
            ll['_result_start'] = len(resultados)
            if _cumple(debe_detenerse):
                break
            _completar_llamada_con_fences(ll, fences, fences_usados,
                                           objetivo, tr, paso)
            auto = autocorrector.autocorregir(ll, auto=es_api)
            if not auto.get("ok"):
                tr.tool_fin(ll.get("nombre", "?"), False, auto.get("error", ""),
                            0.0, paso)
                resultados.append(f"[{ll.get('nombre', '?')}] ERROR: {auto.get('error')}")
                continue

            nombre = auto["nombre"]
            params = auto["params"]
            if solo_edicion and nombre not in edicion_estatica.HERRAMIENTAS:
                motivo = "La petición limita las herramientas a edición de archivos."
                resultados.append(f"[{nombre}] {motivo}")
                tr.tool_fin(nombre, False, motivo, 0.0, paso)
                continue
            if carpeta_activa and nombre in (
                    _TOOLS_CON_RUTA + _TOOLS_CON_SUBCARPETA
                    + _TOOLS_CON_PROYECTO + ("instalar",)):
                params = _aplicar_carpeta_activa(
                    nombre, params, carpeta_activa)
            if (not permite_tests and nombre in ("crear", "agregar", "mkdir")
                    and archivo_pruebas(params.get("nombre") or "")):
                motivo = "La verificación es automática. Continúa con el programa sin crear archivos de prueba."
                resultados.append(f"[{nombre}] {motivo}")
                tr.tool_fin(nombre, False, motivo, 0.0, paso)
                continue
            if destinos and nombre in ("crear", "editar", "agregar", "mkdir"):
                destino = edicion_estatica.normalizar(str(params.get("nombre") or ""))
                if destino not in destinos:
                    motivo = "Limita las escrituras a los archivos solicitados por el usuario."
                    resultados.append(f"[{nombre}] {motivo}")
                    tr.tool_fin(nombre, False, motivo, 0.0, paso)
                    continue
            # El handler de crear puede necesitar el objetivo real para
            # reparar/sugerir nombres de archivo con contexto.
            if nombre in ("crear", "agregar", "editar"):
                params["_objetivo"] = objetivo
            if nombre in ("crear", "editar") and (modulo or ll.get("id") or ll.get("nombre") in
                                                    ("escribir_archivo", "editar_archivo")):
                params["_literal"] = True
            if vigilancia is not None:
                vigilancia.registrar_llamada(nombre, params)
            escritura_shell = False
            if nombre == "ejecutar":
                from services.tools.ejecutar import escritura_directa
                escritura_shell = escritura_directa(params.get("comando"))
                if guard.bloquear_escritura:
                    params["_bloquear_escritura"] = True
            intento_guard = Accion(nombre, dict(ll.get("params") or {}),
                                   escritura_shell=escritura_shell)
            acciones_guard.append(intento_guard)
            if (guard.restringida(paso) == nombre
                    and nombre not in (*_TOOLS_ESCRITURA, "ejecutar", "probar", "actualizar_plan")):
                motivo = f"{nombre} está restringida temporalmente por falta de avance."
                resultados.append(f"[{nombre}] ERROR: {motivo}")
                tr.tool_inicio(nombre, params, paso, argumentos=ll.get("_argumentos_originales", ll.get("params")),
                               id_llamada=ll.get("id"))
                tr.tool_fin(nombre, False, motivo, 0.0, paso)
                continue

            # Cortacircuitos de LECTURAS REPETIDAS: si el modelo repite la
            # MISMA lectura (mismo archivo y mismo rango) ya no es progreso:
            # se le prohíbe releer y se le exige aplicar lo que ya recibió.
            es_lectura = nombre in _TOOLS_LECTURA
            if es_lectura:
                lecturas_paso += 1
                if turno_enfocado:
                    motivo = "Lectura aplazada: usa la evidencia existente para resolver el paso pendiente."
                    tr.tool_fin(nombre, False, motivo, 0.0, paso)
                    resultados.append(f"[{nombre}] {motivo}")
                    continue
                firma_lectura = (
                    nombre,
                    str(params.get("nombre") or params.get("archivo")
                        or params.get("subcarpeta") or ""),
                    str(params.get("lineas") or ""))
                if firma_lectura == ultima_firma_lectura:
                    lecturas_repetidas += 1
                    if nombre == "listar" and es_construccion:
                        motivo = "Carpeta ya listada sin cambios. Usa el listado anterior para crear o verificar los archivos solicitados."
                        tr.tool_fin(nombre, False, motivo, 0.0, paso)
                        resultados.append(f"[{nombre}] {motivo}")
                        continue
                else:
                    lecturas_repetidas = 0
                    ultima_firma_lectura = firma_lectura
                    lecturas_nuevas_paso += 1
            else:
                lecturas_repetidas = 0
                ultima_firma_lectura = None

            # Cada archivo requiere evidencia, aunque ya existan otros módulos.
            item_marcado = p.buscar(str(params.get("texto", ""))) if nombre == "plan_marcar" else None
            if (nombre == "plan_marcar" and (es_construccion or item_marcado and requiere_revision_pdf(item_marcado))
                    and str(params.get('hecho', True)).lower() not in ('false', 'no', '0')):
                texto_item = str(params.get("texto", ""))
                item = item_marcado
                if item and (item["tipo"] or requiere_revision_pdf(item)):
                    tipo_item = "verificacion" if requiere_revision_pdf(item) else item["tipo"]
                    evidencia, problema = evidencias_plan.buscar(
                        tipo_item, item, _archivos_en_paso(item["texto"]))
                    if not evidencia:
                        resultados.append(f"[plan_marcar] ERROR: {problema}")
                        tr.tool_inicio(nombre, params, paso, argumentos=ll.get("_argumentos_originales", ll.get("params")),
                               id_llamada=ll.get("id"))
                        tr.tool_fin(nombre, False, problema, 0.0, paso)
                        continue
                    p.transicion(item["id"], "hecho", tipo_item, evidencia)
                matches = [it['texto'] for it in p.items
                           if texto_item and texto_item.casefold() in it['texto'].casefold()]
                if len(matches) == 1:
                    texto_item = matches[0]
                if not (item and item["tipo"]) and any(k in texto_item.casefold() for k in (
                        "crear", "archivo", "guardar", "escribir", "codigo",
                        "código", ".html", ".js", ".py", ".css", ".json")):
                    permitir = False
                    nombres = _archivos_en_paso(texto_item)
                    if nombres:
                        proyecto = _lista_proyecto(archivos_tocados, sesion_previa.get('archivos'))
                        permitir = all(_archivo_del_plan(a, proyecto) for a in nombres)
                    elif es_seguimiento and sesion_previa.get("archivos"):
                        # Continuación: el proyecto ya existe; el paso puede
                        # referirse a trabajo previo sin nombrar un archivo.
                        permitir = True
                    if not permitir:
                        tr.tool_inicio(nombre, params, paso, argumentos=ll.get("_argumentos_originales", ll.get("params")),
                               id_llamada=ll.get("id"))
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

            tr.tool_inicio(nombre, params, paso, argumentos=ll.get("_argumentos_originales", ll.get("params")),
                               id_llamada=ll.get("id"))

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
                    if entrega_guardada and nombre == "ejecutar":
                        pausa_permiso = True
                        break
                    continue

            # Contenido anterior (para diff) antes de ejecutar escrituras.
            nombre_archivo = (params.get("nombre") or params.get("destino")
                              or params.get("origen"))
            antes = (_leer_texto_ws(nombre_archivo)
                     if nombre in ("crear", "editar", "agregar") else "")
            if nombre in ("crear","editar") and nombre_archivo:
                if antes and str(nombre_archivo).endswith(".rs"):
                    from services.tools.modulos_web import saludo_rust
                    propuesta = str(params.get("contenido") or params.get("nuevo") or "")
                    if saludo_rust(propuesta, peticion_actual) and not saludo_rust(antes, peticion_actual):
                        motivo = "El ejemplo de saludo sustituiría la implementación. Conservé el código anterior."
                        resultados.append(f"[{nombre}] ERROR: {motivo}")
                        tr.tool_fin(nombre, False, motivo, 0.0, paso)
                        continue
                firma_edicion = (nombre_archivo, str(params.get("lineas")), str(params.get("anterior")),
                                 None if params.get("lineas") else str(params.get("nuevo")), hash(antes or ""))
                if nombre == "editar" and firma_edicion in errores_edicion:
                    motivo = f"Edición ya rechazada. El documento actual tiene {len((antes or '').splitlines())} líneas. Lee el tramo y usa anterior/nuevo exactos."
                    repeticion_bloqueada = True
                    resultados.append("[editar] ERROR: "+motivo)
                    tr.tool_fin(nombre,False,motivo,0.0,paso)
                    continue
                if nombre == "crear":
                    contenido_actual = str(params.get("contenido") or "").strip()
                    huella = hashlib.sha256(contenido_actual.encode()).digest()
                    previo, revision = destinos_por_contenido.get(huella, (None,None))
                    if (previo and len(contenido_actual)>100 and
                            (previo==nombre_archivo or (nombre_archivo not in objetivo and
                             not re.search(r"\b(copia|duplica|copias|duplicate)\b",objetivo,re.I))) and
                            hashlib.sha256(_leer_texto_ws(previo).encode()).digest()==revision):
                        motivo = f"Ya se guardó {previo}. No repitas la escritura ni inventes otro nombre. Verifica y finaliza."
                        enfocar_modulos = True
                        repeticion_bloqueada = True
                        resultados.append("[crear] "+motivo)
                        tr.tool_fin(nombre,False,motivo,0.0,paso)
                        continue

            tool = registro.obtener(nombre)
            t0 = time.monotonic()
            if nombre == "actualizar_plan":
                def aplicar_transicion():
                    identificador, estado, tipo = (params.get(k) for k in ("id", "estado", "tipo"))
                    item = p.por_id(identificador)
                    evidencia = None
                    if estado == "hecho" and item is not None:
                        if requiere_revision_pdf(item) and tipo != "verificacion":
                            return {"ok": False, "codigo": "sin_evidencia",
                                    "mensaje": "Este paso requiere capturar el PDF final y tipo verificacion."}
                        evidencia, problema = evidencias_plan.buscar(
                            tipo, item, _archivos_en_paso(item["texto"]))
                        if not evidencia:
                            return {"ok": False, "codigo": "sin_evidencia", "mensaje": problema}
                        if params.get("nota"):
                            evidencia = {**evidencia, "nota": params["nota"]}
                    ok_plan, mensaje = p.transicion(identificador, estado, tipo, evidencia)
                    return {"ok": ok_plan, "mensaje": mensaje}
                params["_aplicar_plan"] = aplicar_transicion
            try:
                res = tool.ejecutar(params) if tool else "ERROR: tool inexistente"
            except Exception as e:
                res = f"ERROR: {e}"
            res_str = str(res)
            if gestor_contexto is not None:
                res_str = gestor_contexto.limitar_salida(nombre, params, res_str)
            metadatos = getattr(res, "datos", {})
            revision_documental = metadatos.get("verificacion") == "visual_archivo"
            ok = res.ok if hasattr(res, "ok") else _tool_resultado_ok(nombre, res_str)
            tr.tool_fin(nombre, ok, res_str, time.monotonic() - t0, paso)
            if entrega_guardada and nombre == "ejecutar" and metadatos.get("permiso_denegado"):
                pausa_permiso = True
                break
            if (nombre_archivo and nombre == "editar" and not ok and (not params.get("lineas") or
                    any(x in res_str.lower() for x in ("rango", "tipo inválido", "inicio-fin")))):
                errores_edicion.add(firma_edicion)
            if nombre_archivo and nombre == "crear" and ok and contenido_actual:
                escrito = _leer_texto_ws(nombre_archivo)
                if escrito:
                    destinos_por_contenido[huella] = (nombre_archivo, hashlib.sha256(escrito.encode()).digest())
            acciones_guard[-1] = Accion(nombre, intento_guard.argumentos, res_str[:1000],
                                        not ok, escritura_shell)
            if revision_documental:
                for captura in metadatos["capturas"]:
                    tr.archivo("captura", captura["png"], paso=paso)
            if ok and vigilancia is not None:
                vigilancia.registrar(metadatos.get("ruta"), externa=nombre in ("leer", "abrir"))
            if nombre == "ui_escritorio":
                for captura in getattr(res, "artefactos", ()):
                    tr.archivo("captura", captura, paso=paso)
                if params.get("acciones"):
                    tr.evento("flujo_escritorio", ok=ok, detalle=res_str[-1800:], paso=paso)
            if ok and nombre == 'leer':
                ultimo_archivo_leido = params.get('nombre')
                if (entrega_guardada and metadatos.get("truncado") is False
                        and ultimo_archivo_leido == archivos_tocados[0]):
                    entrega_leida = True
            if ok and nombre == "descargar":
                for recurso in res.artefactos:
                    if recurso not in archivos_tocados:
                        archivos_tocados.append(recurso)
                        cache_proyecto.registrar_archivo_sesion(recurso)
                        escritura_ok_paso = True
            if ok and nombre in ('leer', 'listar', 'buscar', 'simbolos', 'localizar', 'buscar_archivos', 'entorno'):
                signature = ('lectura', nombre, hashlib.sha256(res_str.encode('utf-8')).hexdigest())
                if signature not in evidencias_vistas:
                    evidencias_vistas.add(signature)
                    lecturas_efectivas_paso += 1
                    lecturas_sin_novedad = 0
                else:
                    lecturas_sin_novedad += 1
            elif ok and nombre in ('crear', 'editar', 'agregar', 'ejecutar', 'probar', 'ui_web', 'descargar', 'instalar'):
                lecturas_sin_novedad = 0
            if ok and nombre in ('ejecutar', 'probar', 'ui_web', 'ui_escritorio', 'capturar_pagina', 'entorno', 'instalar'):
                signature = (nombre, repr(sorted(params.items())))
                if signature not in evidencias_vistas:
                    evidencias_vistas.add(signature)
                    verificaciones_nuevas_paso += 1
            if (ok and nombre == "ejecutar" and params.get("puerto")
                    and res_str.startswith("OK en segundo plano")
                    and re.search(r"^puerto \d+: escuchando$", res_str, re.MULTILINE)):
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
                        ruta_dir, _base = resolver_seguro(rel_dir, permitir_raices=True)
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
                tocado_previamente = rel_real in archivos_tocados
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
                    if not solo_edicion and QUALITY_GATE_ACTIVO and not _cumple(debe_detenerse):
                        try:
                            from services import quality_gate as _quality_gate
                            from utils.workspace import ruta_base as _ruta_base
                            cal_ok, cal_problemas, cal_reparaciones = (
                                _quality_gate.verificar_tras_escritura(
                                    _ruta_base(), [rel_real], tr, paso))
                            for rep in cal_reparaciones:
                                resultados.append(
                                    f"[calidad] Python reparó {rep['archivo']}: "
                                    f"{rep['descripcion']}. Revisa el archivo y "
                                    f"continúa.")
                            if not cal_ok:
                                escritura_ok_paso = False
                                for problema in cal_problemas[:4]:
                                    resultados.append(f"[calidad] {problema}")
                        except Exception as exc:
                            tr.aviso(f"[calidad] Gate no disponible: {exc}", paso)
                elif ok and nombre in ("mover", "renombrar", "mkdir") and rel_real:
                    tr.archivo(nombre, rel_real, 0, 0, paso)
                if ok and nombre in ("crear", "editar", "agregar") and rel_real:
                    if solo_edicion:
                        ver = edicion_estatica.revisar(rel_real, _leer_texto_ws(rel_real))
                        if ver:
                            tr.verificacion(*ver, paso)
                            ruta_guardada = edicion_estatica.normalizar(rel_real)
                            if not ver[0]:
                                modulos_guardados.discard(ruta_guardada)
                            elif nombre == "crear":
                                modulos_guardados.add(ruta_guardada)
                    else:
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
                                if not tocado_previamente and rel_real in archivos_tocados:
                                    archivos_tocados.remove(rel_real)
                                res_str = (f'ERROR: edición revertida en {rel_real}: {ver[1][:300]}. '
                                           'Se restauró la versión anterior; el cambio solicitado NO está aplicado.')
                                checkpoint.actualizar(ultima_operacion={
                                    **(checkpoint.cargar().get('ultima_operacion') or {}),
                                    'ok': False, 'estado': 'error', 'revertido': True, 'resultado': res_str})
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
                        elif not solo_edicion and _es_error_truncado(ver[1]):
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
                            # La detección no modifica la lógica: el modelo recibe el error.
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
                    if not solo_edicion and not es_api and fallos_verif.get(rel_real, 0) >= 2 and not _cumple(debe_detenerse):
                        proposed = _proponer_modulo_verificado(rel_real,
                            'Dos ediciones fallaron la validación. Diagnóstico real: ' + str(ver[1]),
                            objetivo, generar_medido, alterno_medido, tr, paso, presupuesto, debe_detenerse)
                        if proposed:
                            escritura_ok_paso = True
                            if rel_real not in archivos_tocados:
                                archivos_tocados.append(rel_real)
                            archivos_rotos.pop(rel_real, None)
                            fallos_verif.pop(rel_real, None)
                            ultima_firma_error = None
                            res_str = (f'REPARACIÓN ASISTIDA: {rel_real} contiene una propuesta independiente '
                                       'del modelo, aplicada tras comprobar sintaxis. Falta comprobar funcionamiento y contratos.')
                            resultados.append('[sistema] ' + res_str)
                    if (not solo_edicion and not es_api and es_seguimiento and es_construccion
                            and ver and ver[0] and not _cumple(debe_detenerse)):
                        error_pruebas = _pruebas_tras_edicion(
                            _lista_proyecto(archivos_tocados, sesion_previa.get('archivos')),
                            tr, paso, debe_detenerse)
                        if error_pruebas:
                            escritura_ok_paso = False
                            fallos_pruebas[rel_real] = fallos_pruebas.get(rel_real, 0) + 1
                            resultados.append('[sistema] La edición está aplicada, pero las pruebas fallaron:\n' + error_pruebas)
                            if fallos_pruebas[rel_real] >= 2:
                                proposed = _proponer_modulo_verificado(rel_real,
                                    'Las pruebas siguen fallando tras dos ediciones. Diagnóstico ejecutable:\n' + error_pruebas,
                                    objetivo, generar_medido, alterno_medido, tr, paso, presupuesto, debe_detenerse)
                                if proposed:
                                    restantes = _pruebas_tras_edicion(
                                        _lista_proyecto(archivos_tocados, sesion_previa.get('archivos')),
                                        tr, paso, debe_detenerse)
                                    escritura_ok_paso = restantes == ''
                                    resultados.append('[sistema] Propuesta del modelo aplicada; ' + (
                                        'pruebas del proyecto aprobadas. Faltan las demás verificaciones del objetivo.'
                                        if restantes == '' else 'verificación pendiente: ' + str(restantes)))
                        elif error_pruebas == '':
                            fallos_pruebas.pop(rel_real, None)
                if not ok and nombre in ("crear", "editar", "agregar"):
                    # contenido largo atrapado en params malformados → rescate
                    for v in params.values():
                        if isinstance(v, str) and (len(v) >= _MIN_CHARS_RESCATE
                                                   or v.count("\n") >= _MIN_LINEAS_RESCATE):
                            extras_rescate.append(("", v.strip()))
                            break

            if es_api and ok:
                if nombre in ("crear", "editar", "agregar"):
                    cambio_servidor = (rel_real,) if rel_real and _leer_texto_ws(rel_real) != antes else ()
                elif nombre in ("mover", "renombrar", "eliminar"):
                    cambio_servidor = (nombre_archivo, params.get("origen"))
                else:
                    cambio_servidor = ()
                if (any(_archivo_de_servidor(a) for a in cambio_servidor)
                        and _es_proyecto_servidor(_lista_proyecto(
                            archivos_tocados, sesion_previa.get('archivos')))):
                    servidor_codigo_tocado = True
                    servidor_reiniciado = False

            # El plan vive en el bucle (checklist visible + persistido en cache).
            if nombre == "plan":
                items = params.get("items") or params.get("pasos") or ""
                if p.items and archivos_tocados:
                    enfocar_modulos = True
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
                for item in p.items:
                    if item["hecho"] and requiere_revision_pdf(item) and not revision_pdf_vigente(item):
                        p.marcar(item["texto"], False)
                pidio_plan = True
                cache_proyecto.guardar_plan(p)
                try:
                    cache_proyecto.actualizar_plan_sesion(p)
                except Exception:
                    pass
                tr.plan(p.items, paso)
            elif nombre == "actualizar_plan" and ok:
                cache_proyecto.guardar_plan(p)
                cache_proyecto.actualizar_plan_sesion(p)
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

            if revision_documental or (ok and not res_str.startswith("ERROR")):
                ruta_cambiada = _extraer_rel_de_resultado(res_str) if nombre in _TOOLS_ESCRITURA else None
                evidencias_plan.registrar(nombre, params, metadatos, res_str, ruta_cambiada, paso)
            resultados.append(f"[{nombre}] {res_str}")
            if (gestor_contexto is not None and ok
                    and nombre in ("plan_marcar", "investigar", "leer_web",
                                   "probar")):
                try:
                    gestor_contexto.resumir_fase(
                        objetivo, f"{nombre}: {res_str[:300]}")
                except Exception:
                    pass

        checkpoint.actualizar(plan=p.to_dict(), archivos=archivos_tocados, paso=paso)
        if pausa_permiso:
            # No volver a pedir el mismo permiso desde la puerta de calidad.
            problemas = ["Verificación pendiente porque no se autorizó ejecutar el comando."]
            ultima_respuesta = (f"Guardé {archivos_tocados[0]}. " + problemas[0]
                                + " Puedes retomar la tarea cuando quieras.")
            break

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
        if (not solo_edicion and es_construccion and not escritura_ok_paso and not errores_edicion
                and not any(a.nombre in ("crear","editar","agregar","aplicar_patch") for a in acciones_guard)):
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
                res = crear_archivo_ws(nombre_sugerido, codigo, sobrescribir=False, objetivo=objetivo)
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

        if (not es_api and es_construccion and not p.items and escritura_ok_paso
                and _entrega_unica(objetivo, archivos_tocados)
                and any(a.nombre == "crear" for a in acciones_guard)):
            # No repetir la orden de creación al final de cada turno local.
            # La herramienta de edición queda disponible para reparar errores.
            scratch.append({"role": "system", "content":
                "ENTREGA ÚNICA GUARDADA: verifica el archivo existente y responde. "
                "Si hay un error usa editar, no vuelvas a crear el archivo."})

        # Guardia de plan: construcción NUEVA sin plan → se le pide. En
        # follow-ups (edición de proyecto existente) no se exige plan nuevo.
        # Evitar que un modelo pequeño vuelva a planificar después de entregar
        # el único archivo solicitado. La verificación final sigue siendo obligatoria.
        if (not solo_edicion and not pidio_plan and not p.items and es_construccion and not es_seguimiento
                and not _entrega_unica(objetivo, archivos_tocados)):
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

        # Convergencia por falta de progreso. El plan histórico completo no
        # determina si la petición actual está terminada.
        pendientes_despues = sum(1 for it in p.items if not it["hecho"])
        hubo_progreso = (escritura_ok_paso or bool(rescatados)
                         or pendientes_despues < pendientes_antes
                         or verificaciones_nuevas_paso > 0
                         or lecturas_efectivas_paso > 0)
        if hubo_progreso:
            ultimo_paso_con_progreso = paso
            errores_argumentos = 0
        sin_progreso = paso - ultimo_paso_con_progreso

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
                inicio = call.get('_result_start', len(resultados))
                fin = (llamadas[index + 1].get('_result_start', len(resultados))
                       if index + 1 < len(llamadas) else len(resultados))
                # Incluir validación, rollback y permisos, no solo el OK del
                # handler previo a comprobar el código que acaba de escribir.
                content = '\n'.join(resultados[inicio:fin]) or 'No ejecutada; revisa los avisos de validación.'
                scratch.append({"role": "tool", "tool_call_id": call["id"], "content": content})
        else:
            scratch.append({"role": "assistant", "content": texto_scratch})
            scratch.append({"role": "tool", "content": "\n".join(resultados) or "(sin resultados)"})

        if entrega_leida and not escritura_ok_paso:
            scratch.append({"role": "system", "content": _LECTURA_COMPLETA})
        avance_disco = vigilancia.avanzar() if vigilancia is not None else False
        avanzados = {(it["id"], it["estado"]) for it in p.items
                     if estados_antes.get(it["id"]) in ("pendiente", "en_progreso")
                     and it["estado"] in ("hecho", "en_progreso")
                     and it["estado"] != estados_antes[it["id"]]}
        avance_plan = bool(avanzados - avances_plan_vistos)
        avances_plan_vistos.update(avanzados)
        if avance_disco:
            rechazos_sin_avance = 0
        elif repeticion_bloqueada:
            rechazos_sin_avance += 1
            if rechazos_sin_avance >= 2:
                tr.evento("loop_guard", nivel=3, paso=paso, herramienta="escritura",
                          motivo="Escritura repetida sin cambios en disco")
                ultima_respuesta = ("Conservé la última versión guardada. La edición propuesta no se pudo validar."
                                    if errores_edicion else _respuesta_cierre(archivos_tocados, ""))
                aborto_bucle = bool(errores_edicion)
                break
            scratch.append({"role":"system", "content":
                "No repitas esa escritura. Lee el archivo y usa una sustitución exacta. Si ya se guardó, verifica y finaliza."})
        avance_guard = avance_disco or (avance_plan and not rechazos_sin_avance)
        decision = guard.observar(paso, acciones_guard, avance_guard, es_construccion)
        if decision:
            tr.evento("loop_guard", nivel=decision.nivel, paso=paso,
                      herramienta=decision.herramienta, motivo=decision.motivo)
            tr.aviso(f"Guard nivel {decision.nivel}: {decision.motivo} ({decision.herramienta}).", paso)
            if decision.nivel == 3:
                aborto_bucle = True
                tr.aviso(f"Detuve el bucle: {decision.motivo}", paso)
                archivos = vigilancia.existentes() if vigilancia is not None else []
                pendientes = [it["texto"] for it in p.items if not it["hecho"]]
                problemas = pendientes or ["Verificar el resultado y completar la petición."]
                ultima_respuesta = (
                    f"AVISO IMPORTANTE: Detuve el bucle en el paso {paso}. {decision.motivo} con {decision.herramienta}. "
                    f"Archivos encontrados: {', '.join(archivos) or 'ninguno'}. "
                    f"Pendientes: {'; '.join(problemas)}. "
                    "Continúa con el primer pendiente y comprueba su resultado.")
                break
        # El guard decide el estancamiento mientras la construcción sigue actuando.
        if es_construccion and acciones_guard and paso < limite_pasos and (
                es_api or avance_guard or not ultimo_archivo_leido or archivos_tocados):
            sin_progreso = 0
        verificables = archivos_tocados or archivos_reanudados
        if (es_construccion and max(lecturas_sin_novedad, lecturas_repetidas) >= 2 and paso < limite_pasos
                and not turno_enfocado and pasos_solo_lectura < 50):
            _enfocar_progreso(scratch, p, _lista_proyecto(archivos_tocados, sesion_previa.get("archivos")))
            tr.aviso('Lecturas repetidas sin nueva evidencia; se solicita una acción verificable.', paso)
            lecturas_sin_novedad = 0
            enfocar_siguiente = True
            continue

        # Narró su intención pero solo leyó: se le exige actuar en el siguiente
        # paso (en vez de dejarlo leyendo indefinidamente).
        if prueba_lectura_actua and paso < limite_pasos:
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
        if pasos_solo_lectura >= 50 and not (es_construccion and verificables):
            ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                 ultima_respuesta)
            break

        if solo_edicion and es_construccion:
            # Con una lista cerrada y módulos completos el siguiente turno suele
            # reescribir lo entregado. Las ediciones parciales sí necesitan más pasos.
            if (destinos and destinos <= modulos_guardados and not p.items
                    and not es_api and escritura_ok_paso):
                break
            continue

        # Un plan heredado completo no demuestra que la petición actual haya
        # terminado. Dar oportunidad de continuar, verificar y responder.
        if (verificables or (turno_enfocado and sesion_previa.get("archivos"))) and (
                sin_progreso >= 2 or pasos_solo_lectura >= 50 or paso == limite_pasos):
            # Si el modelo acaba de anunciar que sigue trabajando, NO se
            # converge: se le exige actuar (máximo 2 veces por turno).
            if narra and narraciones < 2 and paso < limite_pasos and not _cumple(debe_detenerse):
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
                    verificables, tr, paso,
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
                    if _fallo_prueba_escritorio(problemas):
                        limite_pasos = max(limite_pasos, max_pasos + 8)
                        pasos_solo_lectura = 0
                    elif turno_enfocado:
                        _enfocar_progreso(scratch, p, _lista_proyecto(archivos_tocados, sesion_previa.get("archivos")))
                        enfocar_siguiente = True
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
            convergido = not bool(problemas) if es_construccion else True
            break
        if sin_progreso >= 3:
            if not es_construccion:
                if analisis_respuestas < 2 and paso < limite_pasos:
                    analisis_respuestas += 1
                    ultimo_paso_con_progreso = paso
                    scratch.append({"role": "assistant", "content": ultima_respuesta})
                    scratch.append({"role": "system", "content": (
                        "Ya reuniste evidencia suficiente con las herramientas. "
                        "RESPONDE AHORA al usuario en texto, explicando lo que "
                        "encontraste y lo que no pudiste verificar. No llames "
                        "más herramientas en este turno.")})
                    tr.aviso("Análisis listo; pidiendo la explicación final", paso)
                    continue
            if es_construccion and not es_api and not archivos_tocados and ultimo_archivo_leido:
                proposed = _proponer_modulo_verificado(ultimo_archivo_leido,
                    'El agente repite lecturas o planes sin modificar código. Implementa la petición sobre este módulo leído.',
                    objetivo, generar_medido, alterno_medido, tr, paso, presupuesto, debe_detenerse)
                if proposed:
                    archivos_tocados.append(proposed)
                    ultimo_paso_con_progreso = paso
                    scratch.append({'role': 'system', 'content': (
                        f'Se aplicó una propuesta independiente para {proposed}; sintaxis válida. '
                        'Verifica funcionamiento y continúa los módulos pendientes del objetivo.')})
                    checkpoint.actualizar(archivos=archivos_tocados, estado='generando')
                    continue
            # No hay progreso ni propuesta válida: conservar el pendiente.
            ultima_respuesta = _respuesta_cierre(archivos_tocados, ultima_respuesta)
            break

    # Puerta de calidad también al salir por timeout/agotamiento/estancamiento:
    # las correcciones mecánicas (ensamblar, canvas, referencias) no gastan
    # generación y pueden convertir un proyecto roto en uno funcional.
    if aborto_bucle or pausa_permiso:
        convergido = False
    elif solo_edicion and es_construccion:
        convergido = False
        problemas = ["Sin ejecución por petición del usuario. Queda pendiente comprobar el funcionamiento."]
        if not archivos_tocados:
            problemas.append("No se confirmaron cambios en archivos.")
        for archivo in archivos_tocados:
            revision = edicion_estatica.revisar(archivo, _leer_texto_ws(archivo))
            if revision and not revision[0]:
                problemas.append(f"{archivo}: {revision[1]}")
        problemas.extend(f"Paso pendiente: {item['texto']}" for item in p.items if not item["hecho"])
        ultima_respuesta = ("Guardé " + ", ".join(archivos_tocados) + ". " if archivos_tocados else "") + " ".join(problemas)
    elif fallo_generacion:
        recuperada = _recuperar_tarea_documento(objetivo, emitir, debe_detenerse)
        if recuperada:
            ultima_respuesta = recuperada
            convergido = True
        else:
            limpia = protocolo.limpiar_bloques(ultima_respuesta or "").strip()
            tecnico = any(t in limpia.lower() for t in (
                "límite de tokens", "limite de tokens", "reanudar",
                "trabajo quedó pendiente", "generación pendiente"))
            if problemas:
                nombres = ", ".join(str(a) for a in archivos_tocados[:8])
                base = f"Archivos guardados: {nombres}. " if nombres else ""
                ultima_respuesta = (base + "La tarea sigue pendiente; "
                                    "conservé el contexto y los pendientes para continuar.")
            elif archivos_tocados:
                ultima_respuesta = _respuesta_cierre(archivos_tocados, limpia)
            elif limpia and not tecnico:
                ultima_respuesta = limpia
            else:
                ultima_respuesta = ("Conservé el contexto y la evidencia de esta "
                                    "sesión para continuar cuando quieras.")
    elif es_construccion and not (archivos_tocados or archivos_reanudados):
        problemas = [
            'La modificación solicitada no tiene cambios de archivos confirmados en esta ejecución.'
        ]
        ultima_respuesta = _cierre_con_problemas([], problemas, ultima_respuesta)
    elif es_construccion and not convergido:
        problemas = _puerta_de_calidad(
            archivos_tocados or archivos_reanudados, tr, paso_actual,
            None if _cumple(debe_detenerse) else generar_medido,
            debe_detenerse,
            None if _cumple(debe_detenerse) else alterno_medido, presupuesto,
            objetivo=objetivo, es_api=es_api)
        problemas += _problema_servidor_sin_reinicio(
            es_api, servidor_codigo_tocado, servidor_reiniciado)
        if any(it["tipo"] for it in p.items):
            problemas.extend(f"Paso {it['id']} pendiente de evidencia: {it['texto']}"
                             for it in p.items if not it["hecho"])
        if problemas:
            ultima_respuesta = _cierre_con_problemas(
                archivos_tocados, problemas, ultima_respuesta)
        else:
            ultima_respuesta = _respuesta_cierre(archivos_tocados,
                                                 ultima_respuesta)
            convergido = True

    for item in p.items:
        if ((es_seguimiento or plan_proporcionado or pidio_plan)
                and requiere_revision_pdf(item) and (not item["hecho"] or not revision_pdf_vigente(item))):
            p.marcar(item["texto"], False)
            problema = f"Paso {item['id']} pendiente de evidencia visual: {item['texto']}"
            if problema not in problemas:
                problemas.append(problema)
            convergido = False
            ultima_respuesta = _cierre_con_problemas(archivos_tocados or archivos_reanudados,
                                                     problemas, ultima_respuesta)

    # Aprobación final también si el bucle salió por agotamiento/timeout.
    if (not solo_edicion and not aborto_bucle and not pausa_permiso and es_construccion and archivos_tocados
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
        "archivos": _lista_proyecto(archivos_tocados, sesion_previa.get("archivos")),
        "plan": p.to_dict(),
        "resumen": protocolo.limpiar_bloques(ultima_respuesta)[:400],
        "agotado": not convergido,
    })
    checkpoint.actualizar(estado="interrumpido" if _cumple(debe_detenerse) else "terminado" if convergido else "pendiente",
                          plan=p.to_dict(), archivos=_lista_proyecto(archivos_tocados, sesion_previa.get("archivos")),
                          pendientes=problemas, paso=paso_actual, respuesta_parcial=str(ultima_respuesta))
    tr.fin(ultima_respuesta, paso_actual)
    return {"respuesta": protocolo.limpiar_bloques(ultima_respuesta),
            "pasos": paso_actual, "plan": p, "eventos": tr.eventos,
            "agotado": not convergido, "archivos": archivos_tocados,
            "motivo_cierre": "permiso" if pausa_permiso else "bucle" if aborto_bucle else ""}

