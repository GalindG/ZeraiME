"""Acceso acotado a una carpeta de trabajo (estilo asistente tipo opencode).

Todas las operaciones quedan confinadas a la carpeta configurada en
``ruta_archivos`` (o ``~/ZeraiME/Proyectos/Mi proyecto`` si no hay una válida). Nunca se permiten
rutas absolutas, ``..``, unidades ni rutas UNC: cualquier intento de salir de
la carpeta se rechaza. No se ejecuta código ni se abren procesos.

No toca Tkinter: solo sistema de archivos y strings.
"""

import os
from hashlib import sha256

from utils.atomic_store import escribir_texto
from utils.project_paths import relativa, resolver
import re
import shutil

from model.config_manager import cargar_configuracion

MAX_TAMANO_LECTURA = 4_000_000     # bytes máximos de archivo a leer
MAX_CARACTERES_LECTURA = 2_000_000 # caracteres máximos devueltos
MAX_ITEMS_LISTADO = 1000

EXTENSIONES_TEXTO = (
    ".txt", ".md", ".markdown", ".py", ".js", ".mjs", ".cjs", ".ts",
    ".tsx", ".jsx", ".json", ".html", ".htm", ".css", ".scss", ".xml",
    ".yml", ".yaml", ".csv", ".log", ".ini", ".cfg", ".toml", ".sql",
    ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs", ".rb",
    ".php", ".sh", ".bat", ".ps1", ".kt", ".swift", ".lua", ".r",
)

EXTENSIONES_DOCUMENTO = (".pdf", ".docx")


def ruta_base() -> str:
    """Carpeta de trabajo absoluta (configurada o ``~/ZeraiME/Proyectos/Mi proyecto``)."""
    from services.run_context import actual
    if actual():
        return actual().workspace
    try:
        cfg = cargar_configuracion()
        ruta = (cfg.get("ruta_archivos") or "").strip()
    except Exception:
        ruta = ""
    from services.destino_proyecto import carpeta_trabajo
    return str(carpeta_trabajo(ruta))


def _esta_dentro(base: str, candidato: str) -> bool:
    try:
        base_n = os.path.normcase(os.path.abspath(base))
        cand_n = os.path.normcase(os.path.abspath(candidato))
        return os.path.commonpath([base_n, cand_n]) == base_n
    except Exception:
        return False


def resolver_seguro(nombre: str, *, permitir_raices=False):
    """Devuelve una ruta canónica dentro del workspace o las raíces admitidas."""
    base = ruta_base()
    ruta = resolver(nombre, base, todas=permitir_raices)
    return (str(ruta) if ruta is not None else None), base


def _es_texto(ruta: str) -> bool:
    return os.path.splitext(ruta)[1].lower() in EXTENSIONES_TEXTO


def _es_documento(ruta: str) -> bool:
    return os.path.splitext(ruta)[1].lower() in EXTENSIONES_DOCUMENTO


def listar_ws(subcarpeta: str = "", max_items: int = MAX_ITEMS_LISTADO) -> dict:
    """Lista el contenido de la carpeta de trabajo (o una subcarpeta)."""
    if subcarpeta:
        ruta, _base = resolver_seguro(subcarpeta, permitir_raices=True)
        if ruta is None:
            return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    else:
        ruta = ruta_base()

    if not os.path.isdir(ruta):
        return {"ok": False, "error": f"No existe la carpeta: {ruta}"}

    items = []
    try:
        nombres = sorted(os.listdir(ruta), key=lambda s: s.lower())
    except OSError as e:
        return {"ok": False, "error": f"No pude listar la carpeta: {e}"}

    for nombre in nombres:
        if nombre.startswith("."):
            continue
        completo = os.path.join(ruta, nombre)
        try:
            if resolver(completo, ruta_base(), todas=True) is None:
                continue
            es_dir = os.path.isdir(completo)
            tamano = 0 if es_dir else os.path.getsize(completo)
        except OSError:
            continue
        items.append({"nombre": nombre, "es_dir": es_dir, "tamano": tamano})
        if len(items) >= max_items:
            break

    return {
        "ok": True,
        "ruta": ruta,
        "items": items,
        "total": len(items),
    }


def leer_archivo_ws(nombre: str, max_caracteres: int = MAX_CARACTERES_LECTURA) -> dict:
    """Lee un archivo de la carpeta de trabajo y devuelve su texto."""
    ruta, _base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not os.path.exists(ruta):
        return {"ok": False, "error": f"No encontré el archivo: {nombre}"}
    if os.path.isdir(ruta):
        return {"ok": False, "error": f"'{nombre}' es una carpeta, no un archivo."}

    try:
        tamano = os.path.getsize(ruta)
    except OSError as e:
        return {"ok": False, "error": f"No pude acceder al archivo: {e}"}

    if tamano > MAX_TAMANO_LECTURA:
        return {
            "ok": False,
            "error": (f"El archivo es demasiado grande ({tamano} bytes). "
                      f"Máximo {MAX_TAMANO_LECTURA}."),
        }

    try:
        if _es_documento(ruta):
            from utils.file_reader import extraer_texto_archivo
            texto = extraer_texto_archivo(ruta)
        else:
            # Cualquier archivo (sin importar extensión, o sin ella) se intenta
            # leer como texto. Solo se rechaza si es claramente BINARIO (NUL).
            with open(ruta, "rb") as f:
                crudo = f.read()
            if b"\x00" in crudo[:8192]:
                return {
                    "ok": False,
                    "error": ("El archivo parece binario y no se puede leer "
                              "como texto."),
                }
            texto = crudo.decode("utf-8", errors="replace")
    except Exception as e:
        return {"ok": False, "error": f"No pude leer el archivo: {e}"}

    truncado = False
    if max_caracteres and len(texto) > max_caracteres:
        texto = texto[:max_caracteres].rsplit(" ", 1)[0] + "\n[...archivo truncado...]"
        truncado = True

    return {
        "ok": True,
        "ruta": ruta,
        "nombre": os.path.basename(ruta),
        "texto": texto,
        "truncado": truncado,
        "tamano": tamano,
    }


def _revisar_html(ruta, texto, previo=None, objetivo=""):
    if not ruta.lower().endswith((".html", ".htm")):
        return texto
    from services.documento_web import aplicar, con_cabecera, diseno_propio, validar, ESTILO, MARCA, normalizar
    from services.run_context import actual
    from services.banco_visual import insertar
    contexto = actual()
    objetivo = objetivo or (contexto.config.get("_objetivo_actual", "") if contexto else "")
    if previo is None and os.path.isfile(ruta):
        with open(ruta, encoding="utf8") as f:
            previo = f.read()
    validar(texto,previo or "",bool(ESTILO.search(normalizar(objetivo))))
    if diseno_propio(objetivo):
        return texto
    if previo and not MARCA.search(texto) and "--esquema:" not in texto:
        banco = MARCA.search(previo)
        if banco:
            texto = con_cabecera(texto)
            return re.sub(r"</head\s*>", lambda m: banco[0] + m[0],
                          texto.replace("/*z-kit*/", ""), count=1, flags=re.I)
    if objetivo and previo is None:
        return aplicar(texto, objetivo)
    if "/*z-kit*/" in texto:
        return insertar(texto,objetivo)
    return texto


def crear_archivo_ws(nombre: str, contenido: str, sobrescribir: bool = False, *, objetivo="") -> dict:
    """Crea (o guarda) un archivo dentro de la carpeta de trabajo.

    Si el archivo ya existe y ``sobrescribir`` es False, no lo toca y avisa.
    """
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not ruta.strip() or os.path.isdir(ruta):
        return {"ok": False, "error": "Nombre de archivo inválido."}

    existe = os.path.exists(ruta)
    if existe and not sobrescribir:
        return {
            "ok": False,
            "existe": True,
            "ruta": ruta,
            "error": f"El archivo ya existe: {relativa(ruta, base)}",
        }

    texto = contenido if contenido is not None else ""
    try:
        texto = _revisar_html(ruta,texto,objetivo=objetivo)
        crudo = texto.encode("utf-8")
        escribir_texto(ruta, texto)
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"No pude guardar el archivo: {e}"}
    bytes_escritos = len(crudo)

    print(f"[WORKSPACE] Guardado {relativa(ruta, base)} "
          f"({bytes_escritos} bytes)")
    return {
        "ok": True,
        "ruta": ruta,
        "rel": relativa(ruta, base),
        "sobrescrito": bool(existe),
        "bytes": bytes_escritos,
        "lineas": len(texto.splitlines()),
        "sha256": sha256(crudo).hexdigest()[:12],
    }


def crear_carpeta_ws(nombre: str) -> dict:
    """Crea una carpeta (y sus padres) dentro de la carpeta de trabajo."""
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not ruta.strip():
        return {"ok": False, "error": "Nombre de carpeta inválido."}
    if os.path.isdir(ruta):
        return {"ok": False, "existe": True,
                "error": f"La carpeta ya existe: {nombre}"}
    try:
        os.makedirs(ruta, exist_ok=False)
    except OSError as e:
        return {"ok": False, "error": f"No pude crear la carpeta: {e}"}
    print(f"[WORKSPACE] Carpeta creada {relativa(ruta, base)}")
    return {"ok": True, "ruta": ruta, "rel": relativa(ruta, base)}


def modificar_archivo_ws(nombre: str, buscar: str = None,
                         reemplazo: str = None, agregar: str = None) -> dict:
    """Modifica un archivo de texto: reemplaza texto o agrega al final."""
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not os.path.isfile(ruta):
        return {"ok": False, "error": f"No encontré el archivo: {nombre}"}
    if re.search(r"\.(pdf|docx|png|jpe?g|gif|zip|exe|bin)$", ruta, re.IGNORECASE):
        return {"ok": False, "error": "Solo puedo modificar archivos de texto."}

    try:
        with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
            original = f.read()
    except OSError as e:
        return {"ok": False, "error": f"No pude leer el archivo: {e}"}

    nuevo = original
    conteo = 0
    if buscar is not None and buscar != "":
        conteo = original.count(buscar)
        if conteo == 0:
            return {"ok": False, "error": f"No encontré «{buscar}» en {nombre}."}
        nuevo = original.replace(buscar, reemplazo if reemplazo is not None else "")
    elif agregar is not None:
        sep = "" if (not original or original.endswith("\n")) else "\n"
        nuevo = f"{original}{sep}{agregar}"

    if nuevo == original:
        return {"ok": False, "error": "El contenido no cambió."}

    try:
        escribir_texto(ruta, nuevo)
    except OSError as e:
        return {"ok": False, "error": f"No pude escribir el archivo: {e}"}

    print(f"[WORKSPACE] Modificado {relativa(ruta, base)} "
          f"({'reemplazos=' + str(conteo) if buscar else 'append'})")
    return {
        "ok": True, "ruta": ruta, "rel": relativa(ruta, base),
        "reemplazos": conteo, "bytes": len(nuevo.encode("utf-8")),
    }


def editar_archivo_ws(nombre: str, anterior: str, nuevo: str,
                      unico: bool = True) -> dict:
    """Reemplazo EXACTO estilo opencode: error si no existe o es ambiguo."""
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not os.path.isfile(ruta):
        return {"ok": False, "error": f"No encontré el archivo: {nombre}"}
    if re.search(r"\.(pdf|docx|png|jpe?g|gif|zip|exe|bin)$", ruta, re.IGNORECASE):
        return {"ok": False, "error": "Solo puedo editar archivos de texto."}
    if anterior is None or anterior == "":
        return {"ok": False, "error": "Falta el texto 'anterior' a reemplazar."}
    try:
        with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
            original = f.read()
    except OSError as e:
        return {"ok": False, "error": f"No pude leer el archivo: {e}"}

    conteo = original.count(anterior)
    if conteo == 0:
        return {"ok": False, "error": f"No encontré «{anterior}» en {nombre}."}
    if unico and conteo > 1:
        return {"ok": False,
                "error": (f"«{anterior}» aparece {conteo} veces en {nombre}; "
                          f"da más contexto para que sea único.")}
    try:
        actualizado = original.replace(anterior, nuevo)
        actualizado = _revisar_html(ruta,actualizado,original)
        escribir_texto(ruta, actualizado)
    except (OSError,ValueError) as e:
        return {"ok": False, "error": f"No pude escribir el archivo: {e}"}
    print(f"[WORKSPACE] Editado {relativa(ruta, base)} "
          f"({conteo} reemplazo(s) exacto(s))")
    return {"ok": True, "ruta": ruta, "rel": relativa(ruta, base),
            "reemplazos": conteo,
            "lineas": len(actualizado.splitlines()),
            "lineas_anadidas": max(0, len(actualizado.splitlines()) - len(original.splitlines())),
            "lineas_quitadas": max(0, len(original.splitlines()) - len(actualizado.splitlines())),
            "bytes": len(actualizado.encode("utf-8")),
            "sha256": sha256(actualizado.encode("utf-8")).hexdigest()[:12]}


def renombrar_ws(origen: str, destino: str) -> dict:
    """Renombra/mueve un archivo dentro de la carpeta de trabajo."""
    from services.run_context import comprobar
    comprobar()
    ruta_o, base = resolver_seguro(origen)
    ruta_d, _ = resolver_seguro(destino)
    if ruta_o is None or ruta_d is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not os.path.isfile(ruta_o):
        return {"ok": False, "error": f"No encontré el archivo: {origen}"}
    if os.path.exists(ruta_d):
        return {"ok": False, "existe": True,
                "error": f"Ya existe algo llamado: {destino}"}
    try:
        carpeta_d = os.path.dirname(ruta_d)
        if carpeta_d:
            os.makedirs(carpeta_d, exist_ok=True)
        os.rename(ruta_o, ruta_d)
    except OSError as e:
        return {"ok": False, "error": f"No pude renombrar: {e}"}
    print(f"[WORKSPACE] Renombrado {os.path.relpath(ruta_o, base)} -> "
          f"{os.path.relpath(ruta_d, base)}")
    return {"ok": True, "ruta": ruta_d, "rel": os.path.relpath(ruta_d, base)}


def eliminar_archivo_ws(nombre: str, recursivo: bool = False) -> dict:
    """Elimina un archivo o, con ``recursivo``, una carpeta del workspace."""
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if os.path.isdir(ruta):
        if os.path.normcase(os.path.abspath(ruta)) == os.path.normcase(os.path.abspath(base)):
            return {"ok": False, "error": "No borro la raíz del workspace."}
        if not recursivo:
            return {"ok": False,
                    "error": ("Es una carpeta. Repite con recursivo: true "
                              "si de verdad quieres borrarla completa.")}
        try:
            shutil.rmtree(ruta)
        except OSError as e:
            return {"ok": False, "error": f"No pude eliminar la carpeta: {e}"}
        print(f"[WORKSPACE] Eliminada carpeta {os.path.relpath(ruta, base)}")
        return {"ok": True, "rel": os.path.relpath(ruta, base),
                "carpeta": True}
    if not os.path.isfile(ruta):
        return {"ok": False, "error": f"No encontrǸ el archivo: {nombre}"}
    try:
        os.remove(ruta)
    except OSError as e:
        return {"ok": False, "error": f"No pude eliminar el archivo: {e}"}
    print(f"[WORKSPACE] Eliminado {os.path.relpath(ruta, base)}")
    return {"ok": True, "rel": os.path.relpath(ruta, base)}


MAX_RESULTADOS_BUSQUEDA = 80
MAX_PROFUNDIDAD_BUSQUEDA = 6


def localizar_glob_ws(patron: str, subcarpeta: str = "",
                      max_resultados: int = MAX_RESULTADOS_BUSQUEDA) -> dict:
    """Busca archivos por patrón glob dentro del sandbox (sin ocultos)."""
    if subcarpeta:
        base, _ = resolver_seguro(subcarpeta)
        if base is None:
            return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    else:
        base = ruta_base()
    if not os.path.isdir(base):
        return {"ok": False, "error": f"No existe la carpeta: {base}"}

    import fnmatch
    patron = (patron or "**/*").strip() or "**/*"
    resultados = []
    raiz = base.rstrip(os.sep)
    for actual, dirs, archivos in os.walk(raiz):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        prof = actual[len(raiz):].count(os.sep)
        if prof >= MAX_PROFUNDIDAD_BUSQUEDA:
            dirs[:] = []
        for nombre in archivos:
            if nombre.startswith("."):
                continue
            completo = os.path.join(actual, nombre)
            rel = os.path.relpath(completo, raiz)
            rel_posix = rel.replace(os.sep, "/")
            if (fnmatch.fnmatch(rel_posix, patron)
                    or fnmatch.fnmatch(nombre, patron)):
                resultados.append(rel_posix)
                if len(resultados) >= max_resultados:
                    break
        if len(resultados) >= max_resultados:
            break
    return {"ok": True, "patron": patron, "resultados": resultados,
            "total": len(resultados)}


def buscar_regex_ws(patron: str, subcarpeta: str = "",
                    extensiones: str = "",
                    max_resultados: int = MAX_RESULTADOS_BUSQUEDA,
                    max_chars_linea: int = 200) -> dict:
    """Busca un patrón regex en el texto de los archivos del sandbox."""
    try:
        rx = re.compile(patron)
    except re.error as e:
        return {"ok": False, "error": f"Regex inválida: {e}"}

    if subcarpeta:
        base, _ = resolver_seguro(subcarpeta)
        if base is None:
            return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    else:
        base = ruta_base()
    if not os.path.isdir(base):
        return {"ok": False, "error": f"No existe la carpeta: {base}"}

    exts = tuple(
        e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
        for e in (extensiones or "").split(",") if e.strip()
    )
    resultados = []
    raiz = base.rstrip(os.sep)
    for actual, dirs, archivos in os.walk(raiz):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        prof = actual[len(raiz):].count(os.sep)
        if prof >= MAX_PROFUNDIDAD_BUSQUEDA:
            dirs[:] = []
        for nombre in archivos:
            if nombre.startswith("."):
                continue
            ext = os.path.splitext(nombre)[1].lower()
            if exts and ext not in exts:
                continue
            if not _es_texto(os.path.join(actual, nombre)):
                continue
            ruta = os.path.join(actual, nombre)
            try:
                if os.path.getsize(ruta) > MAX_TAMANO_LECTURA:
                    continue
                with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
                    for i, linea in enumerate(f, start=1):
                        if rx.search(linea):
                            rel = os.path.relpath(ruta, raiz).replace(os.sep, "/")
                            resultados.append(
                                f"{rel}:{i}: {linea.strip()[:max_chars_linea]}")
                            if len(resultados) >= max_resultados:
                                raise StopIteration
            except StopIteration:
                break
            except OSError:
                continue
        if len(resultados) >= max_resultados:
            break
    return {"ok": True, "patron": patron, "resultados": resultados,
            "total": len(resultados)}


def crear_pdf_ws(nombre: str, titulo: str = "", cuerpo: str = "") -> dict:
    """Crea un PDF de texto simple (título + cuerpo paginado) con PyMuPDF."""
    from services.run_context import comprobar
    comprobar()
    ruta, base = resolver_seguro(nombre, permitir_raices=True)
    if ruta is None:
        return {"ok": False, "error": "Ruta fuera de la carpeta de trabajo."}
    if not ruta.lower().endswith(".pdf"):
        ruta += ".pdf"
    existe = os.path.exists(ruta)

    try:
        import fitz
    except Exception as e:
        return {"ok": False, "error": f"PyMuPDF no disponible: {e}"}

    texto = f"{titulo}\n\n{cuerpo}" if titulo else (cuerpo or "")
    ancho, alto = 595, 842  # A4 en puntos
    margen = 50
    por_pagina = 52

    lineas = _envolver_lineas(texto, 92)
    if not lineas:
        lineas = [""]

    doc = fitz.open()
    try:
        for i in range(0, len(lineas), por_pagina):
            page = doc.new_page(width=ancho, height=alto)
            y = margen
            for linea in lineas[i:i + por_pagina]:
                if linea:
                    page.insert_text((margen, y), linea, fontsize=11,
                                     fontname="helv")
                y += 15
        carpeta = os.path.dirname(ruta)
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
        doc.save(ruta)
    except Exception as e:
        return {"ok": False, "error": f"No pude crear el PDF: {e}"}
    finally:
        doc.close()

    try:
        bytes_escritos = os.path.getsize(ruta)
    except OSError:
        bytes_escritos = 0
    print(f"[WORKSPACE] PDF guardado {relativa(ruta, base)} "
          f"({bytes_escritos} bytes)")
    return {
        "ok": True, "ruta": ruta, "rel": relativa(ruta, base),
        "sobrescrito": existe, "bytes": bytes_escritos,
    }


def _envolver_lineas(texto: str, ancho_chars: int) -> list:
    lineas = []
    for parrafo in (texto or "").split("\n"):
        if not parrafo.strip():
            lineas.append("")
            continue
        actual = ""
        for palabra in parrafo.split(" "):
            if not actual:
                actual = palabra
            elif len(actual) + 1 + len(palabra) <= ancho_chars:
                actual += " " + palabra
            else:
                lineas.append(actual)
                actual = palabra
        if actual:
            lineas.append(actual)
    return lineas


# ------------------------------------------------------------------ detección

_CLAVES_GUARDAR = (
    "guárdalo", "guardalo", "guárdala", "guardala", "guárdame", "guardame",
    "sálvalo", "salvalo", "sálvame", "salvame", "escríbelo", "escribelo",
    "escríbeme", "escribeme", "crea el archivo", "crea un archivo",
    "crea archivo", "crea un documento", "crea el documento",
    "guarda el archivo", "guarda esto", "guarda el código", "guarda el codigo",
    "guardar como", "guárdalo como", "guardalo como", "exporta el archivo",
    "exporta el código", "exporta el codigo",
)

_CLAVES_LISTAR_VERBO = (
    "lista", "listar", "listado", "muestra", "muéstrame", "muestrame",
    "qué hay", "que hay", "contenido", "cuáles", "cuales", "cuántos",
    "cuantos", "ver los", "ver mis", "enumera", "dime qué", "dime que",
    "qué archivo", "que archivo", "qué documento", "que documento",
    "hay en", "tengo en", "tienes en", "archivos hay", "archivos tengo",
    "qué tienes", "que tienes", "qué tengo", "que tengo",
)

_CLAVES_LEER_VERBO = (
    "lee", "leer", "ábreme", "abreme", "abre el", "qué dice", "que dice",
    "contenido de", "revisa", "analiza", "resume", "muéstrame el archivo",
    "muestrame el archivo", "qué contiene", "que contiene", "abre el archivo",
    "abre el documento", "lee el documento", "carga el archivo",
)

_CLAVES_ACCION_ARCHIVO = (
    "resume", "resumen", "resúmelo", "resumelo", "explica", "explícame",
    "explicame", "analiza", "corrige", "arregla", "revisa", "comenta",
    "dime", "cómo", "como ", "optimiza", "mejora", "traduce", "busca",
    "encuentra", "cuántas", "cuantas", "cuántos", "cuantos", "qué tiene",
    "que tiene", "hazme",
)


_NOMBRES_GENERICOS = {
    "la carpeta", "una carpeta", "mi carpeta", "tu carpeta", "esta carpeta",
    "la carpeta de trabajo", "el archivo", "un archivo", "mi archivo",
    "el documento", "un documento", "el archivo de trabajo", "ahi", "ahí",
    "archivo", "carpeta", "documento",
}


def _limpiar_nombre(nombre: str) -> str:
    n = (nombre or "").strip().strip("\"'`")
    n = re.sub(r"(?:^|\s)(por favor|porfa|porfavor)\s*$", "", n, flags=re.IGNORECASE)
    n = n.strip(" .,;:!?¿¡")
    if n.lower() in _NOMBRES_GENERICOS:
        return ""
    return n


def _parece_nombre_archivo(nombre: str) -> bool:
    """True si el texto parece un nombre de archivo plausible."""
    n = (nombre or "").strip()
    if not n:
        return False
    if re.search(r"\.\w{1,8}$", n) or "/" in n or "\\" in n:
        return True
    ruta, _ = resolver_seguro(n)
    return bool(ruta) and os.path.isfile(ruta)


def _recortar_cola_nombre(n: str) -> str:
    """Quita coletillas tipo 'en mi carpeta', 'porfa' que no son el nombre."""
    n = re.sub(
        r"\s+(?:en|de)\s+(?:(?:mi|la|tu|una|esta|el)\s+)?"
        r"carpeta(?:\s+de\s+trabajo)?\s*$",
        "", n, flags=re.IGNORECASE,
    ).strip()
    return n


def _extraer_nombre(texto: str):
    # 1) marcadores ESPECÍFICOS (nunca el "en" suelto aquí).
    m = re.search(
        r"(?:como|llamad[oa]|con nombre|de nombre|nombre)\s+"
        r"[\"']?(.+?)[\"']?\s*$",
        texto, re.IGNORECASE,
    )
    if m:
        cand = _limpiar_nombre(_recortar_cola_nombre(m.group(1)))
        if cand:
            return cand
    # 2) "en <x>": SOLO si <x> parece un archivo real.
    m2 = re.search(r"\ben\s+[\"']?(.+?)[\"']?\s*$", texto, re.IGNORECASE)
    if m2:
        cand = _limpiar_nombre(_recortar_cola_nombre(m2.group(1)))
        if cand and _parece_nombre_archivo(cand):
            return cand
    # 3) token final con extensión (archivo.txt, main.py...)
    m3 = re.search(r"([\w\-./ ]+\.\w{1,8})\s*$", texto)
    if m3:
        return _limpiar_nombre(m3.group(1))
    return None


_PALABRAS_STOP_SLUG = {
    "hazme", "haz", "crea", "crear", "creame", "dame", "quiero",
    "un", "una", "unos", "unas", "el", "la", "los", "las", "de", "del",
    "en", "con", "para", "que", "por", "favor", "porfa", "porfavor",
    "juego", "tipo", "completo", "completa", "archivo", "documento",
    "guarda", "guardalo", "guárdalo", "siguiente", "puedas", "puedes",
    # verbos de petición/edición: ensucian los nombres sugeridos
    "agrega", "agregar", "agregale", "agrégale", "anade", "añade",
    "quita", "quitar", "cambia", "cambiar", "pon", "poner", "ponle",
    "modifica", "modificar", "actualiza", "actualizar", "edita", "editar",
    "mejora", "mejorar", "corrige", "corregir", "arregla", "arreglar",
    "genera", "generar", "escribe", "escribir", "hacer", "hiciste",
    "hizo", "hace", "necesito", "quieres", "sube", "baja",
    "acelera", "detiene", "reanuda", "cada", "lineas", "líneas",
}

# Señales de que el resultado se ejecuta en un navegador (mejor .html que .js).
_SEÑALES_WEB = (
    "html", "navegador", "página", "pagina", "web", "juego", "game",
    "tetris", "canvas", "three.js", "threejs", "webgl", "arcade", "3d",
    "snake", "pong", "animación", "animacion",
)


def sugerir_nombre_archivo(texto: str) -> str:
    """Sugiere un nombre de archivo según el lenguaje y el tema pedido."""
    low = (texto or "").lower()
    ext = _inferir_extension(texto) or ".txt"
    if ext in (".js", ".txt") and any(k in low for k in _SEÑALES_WEB):
        ext = ".html"
    palabras = [
        w for w in re.findall(r"[a-záéíóúñ0-9]+", low)
        if len(w) > 2 and w not in _PALABRAS_STOP_SLUG
    ][:3]
    base = "_".join(palabras) if palabras else "archivo"
    return f"{base}{ext}"


_CLAVES_CODIGO_BUILD = (
    "código", "codigo", "programa", "script", "app", "aplicación",
    "aplicacion", "html", "javascript", "python", "java", "función",
    "funcion", "clase", "página", "pagina", "web", "backend", "frontend",
    "algoritmo", "bot", "juego", "videojuego", "api", "componente",
    "css", "json", "sql", "c++", "c#",
)


def detectar_peticion_build_save(texto: str):
    """Generar código Y guardarlo: frase de guardado + petición de código.

    Devuelve {"sugerencia": ...} o None. No aplica a prosa (cuento, resumen).
    """
    low = (texto or "").lower()
    if not any(k in low for k in _CLAVES_GUARDAR):
        return None
    if not any(k in low for k in _CLAVES_CODIGO_BUILD):
        return None
    return {"sugerencia": sugerir_nombre_archivo(texto)}


def detectar_peticion_guardado(texto: str):
    """Devuelve {"nombre": ...} si el usuario pide guardar/crear un archivo."""
    t = (texto or "").strip()
    low = t.lower()
    if not any(k in low for k in _CLAVES_GUARDAR):
        return None
    nombre = _extraer_nombre(t)
    if not nombre:
        return None
    return {"nombre": nombre}


def _extraer_subcarpeta(texto: str) -> str:
    m = re.search(
        r"(?:carpeta|directorio)\s+[\"']?([\w\-./ ]+?)[\"']?\s*(?:que|con|$)",
        texto, re.IGNORECASE,
    )
    if m:
        cand = _limpiar_nombre(m.group(1))
        if cand.lower() not in ("la", "mi", "esta", "una", "de trabajo", ""):
            return cand
    return ""


def detectar_peticion_listar(texto: str):
    """Devuelve {"tipo": "listar", "subcarpeta": ...} si pide listar archivos."""
    low = (texto or "").lower()
    if ("archivo" not in low and "carpeta" not in low
            and "directorio" not in low):
        return None
    if not any(v in low for v in _CLAVES_LISTAR_VERBO):
        return None
    return {"tipo": "listar", "subcarpeta": _extraer_subcarpeta(texto)}


def _extraer_nombre_leer(texto: str):
    # 1) primer token con extensión (main.py, informe.pdf...)
    m = re.search(r"([\w\-./]+\.[A-Za-z0-9]{1,8})", texto or "")
    if m:
        cand = _limpiar_nombre(m.group(1))
        if cand:
            return cand
    # 2) tras el verbo, hasta un conector (y/para/que/por/comas...)
    patron = (
        r"(?:lee(?:me)?|leer|ábreme|abreme|abre|qu[eé]\s+dice|contenido\s+de|"
        r"revisa|analiza|resume|mu[eé]strame|qu[eé]\s+contiene|carga)"
        r"\s+(?:el\s+|la\s+|un\s+|una\s+)?"
        r"(?:archivo\s+|documento\s+|carpeta\s+)?"
        r"[\"']?(.+?)[\"']?"
        r"(?=\s+(?:y|para|que|donde|por|con)\b|[.,]\s|$)"
    )
    m = re.search(patron, texto, re.IGNORECASE)
    if m:
        return _limpiar_nombre(m.group(1))
    return ""


def detectar_peticion_leer(texto: str):
    """Devuelve {"tipo": "leer", ...} si pide leer un archivo concreto."""
    low = (texto or "").lower()
    if not any(v in low for v in _CLAVES_LEER_VERBO):
        return None
    nombre = _extraer_nombre_leer(texto)
    if not nombre:
        return None
    # Si no trae extensión ni menciona archivo/documento, puede ser un verbo
    # genérico ("abre youtube"): se marca como dudoso para validarlo luego.
    tiene_ext = bool(re.search(r"\.\w{1,8}$", nombre))
    menciona = ("archivo" in low or "documento" in low or "carpeta" in low)
    return {
        "tipo": "leer",
        "nombre": nombre,
        "tiene_extension": tiene_ext,
        "menciona_archivo": menciona,
        "pide_accion": any(k in low for k in _CLAVES_ACCION_ARCHIVO),
    }


def detectar_peticion_workspace(texto: str):
    """Detector combinado para leer/listar (el guardado va por la UI)."""
    return detectar_peticion_listar(texto) or detectar_peticion_leer(texto)


def formatear_listado(res: dict, max_inline: int = 40) -> str:
    if not res.get("ok"):
        return f"No pude listar la carpeta: {res.get('error', '')}"
    items = res.get("items", [])
    if not items:
        return f"La carpeta está vacía: {res.get('ruta')}"
    lineas = [f"Contenido de {res.get('ruta')}:"]
    for it in items[:max_inline]:
        if it["es_dir"]:
            lineas.append(f"📁 {it['nombre']}/")
        else:
            kb = max(1, it["tamano"] // 1024)
            lineas.append(f"📄 {it['nombre']} ({kb} KB)")
    if len(items) > max_inline:
        lineas.append(f"… y {len(items) - max_inline} más.")
    return "\n".join(lineas)


_MAPA_EXTENSIONES = (
    ("script de python", ".py"), ("codigo python", ".py"),
    ("html", ".html"), ("javascript", ".js"), ("java", ".java"),
    ("markdown", ".md"), ("pdf", ".pdf"), ("csv", ".csv"),
    ("json", ".json"), ("archivo de texto", ".txt"), ("texto plano", ".txt"),
    ("shell", ".sh"), ("bash", ".sh"), ("css", ".css"), ("xml", ".xml"),
    ("sql", ".sql"), ("python", ".py"),
)


def _inferir_extension(texto: str) -> str:
    low = (texto or "").lower()
    m = re.search(r"\.(pdf|md|txt|py|java|js|html|css|json|csv|sh|xml|yml|yaml|sql)\b", low)
    if m:
        return "." + m.group(1)
    for clave, ext in _MAPA_EXTENSIONES:
        if clave in low:
            return ext
    return ""


def detectar_peticion_crear_carpeta(texto: str):
    low = (texto or "").lower()
    if "carpeta" not in low and "directorio" not in low:
        return None
    if not re.search(r"\b(crea|crear|haz|hazme|genera|nueva|nuevo)\b", low):
        return None
    m = re.search(
        r"(?:carpeta|directorio)\s+"
        r"(?:llamad[oa]\s+|con nombre\s+|de nombre\s+|nueva\s+|nuevo\s+)?"
        r"[\"']?([\w\-./ ]+?)[\"']?\s*(?:dentro de|en)\s+[\"']?([\w\-./ ]+?)[\"']?\s*$",
        texto, re.IGNORECASE)
    if m:
        nombre = _limpiar_nombre(m.group(1))
        dentro = _limpiar_nombre(m.group(2))
        if nombre and dentro:
            return {"nombre": f"{dentro}/{nombre}"}
    m2 = re.search(
        r"(?:carpeta|directorio)\s+"
        r"(?:llamad[oa]\s+|con nombre\s+|de nombre\s+|nueva\s+|nuevo\s+)?"
        r"[\"']?([\w\-./ ]+?)[\"']?\s*$",
        texto, re.IGNORECASE)
    if m2:
        nombre = _limpiar_nombre(m2.group(1))
        if nombre:
            return {"nombre": nombre}
    return None


def detectar_peticion_renombrar(texto: str):
    m = re.search(
        r"(?:renombra|renombrar|cambia el nombre de|cambiar el nombre de|"
        r"mueve|mover)\s+[\"']?(.+?)[\"']?\s+"
        r"(?:a|por|como|hacia)\s+[\"']?(.+?)[\"']?\s*$",
        texto, re.IGNORECASE)
    if not m:
        return None
    origen = _limpiar_nombre(m.group(1))
    destino = _limpiar_nombre(m.group(2))
    if not origen or not destino:
        return None
    return {"origen": origen, "destino": destino}


def detectar_peticion_eliminar(texto: str):
    low = (texto or "").lower()
    if not re.search(r"\b(borra|borrar|elimina|eliminar|quita|remueve)\b", low):
        return None
    if "carpeta" in low or "directorio" in low:
        return None
    m = re.search(
        r"(?:borra|borrar|elimina|eliminar|quita|remueve)\s+"
        r"(?:el\s+|la\s+|un\s+|una\s+)?(?:archivo\s+|documento\s+)?"
        r"[\"']?([\w\-./ ]+?)[\"']?\s*$",
        texto, re.IGNORECASE)
    if not m:
        return None
    nombre = _limpiar_nombre(m.group(1))
    if not nombre:
        return None
    return {"nombre": nombre}


def detectar_peticion_modificar(texto: str):
    # reemplazar X por Y en archivo
    m = re.search(
        r"(?:cambia|cambiar|reemplaza|reemplazar|sustituye|sustituir)\s+"
        r"[\"']?(.+?)[\"']?\s+(?:por|con)\s+[\"']?(.+?)[\"']?\s+en\s+"
        r"[\"']?([\w\-./]+\.[\w]{1,8})[\"']?\s*$",
        texto, re.IGNORECASE)
    if m:
        return {
            "tipo": "reemplazar",
            "buscar": m.group(1).strip(),
            "reemplazo": m.group(2).strip(),
            "archivo": _limpiar_nombre(m.group(3)),
        }
    # agregar ... al final de archivo
    m2 = re.search(
        r"(?:agrega|agregar|añade|anade|añadir|pon|añádele|añadele|"
        r"agrégale|agregale)\b\s*(.+?)\s*al final de\s+"
        r"[\"']?([\w\-./]+\.[\w]{1,8})[\"']?\s*$",
        texto, re.IGNORECASE)
    if m2:
        contenido = m2.group(1).strip().strip(":\"' ").strip()
        return {"tipo": "agregar", "contenido": contenido,
                "archivo": _limpiar_nombre(m2.group(2))}
    # agrega "contenido" a archivo
    m3 = re.search(
        r"(?:agrega|añade|anade|pon|añádele|agrégale|agregale)\s+"
        r"[\"']?(.+?)[\"']?\s+a\s+[\"']?([\w\-./]+\.[\w]{1,8})[\"']?\s*$",
        texto, re.IGNORECASE)
    if m3:
        return {"tipo": "agregar", "contenido": m3.group(1).strip(),
                "archivo": _limpiar_nombre(m3.group(2))}
    # agrega al final de archivo: contenido
    if re.search(r"\b(agrega|añade|anade|pon|añádele|agrégale|agregale)\b",
                 texto, re.IGNORECASE):
        m4 = re.search(
            r"al final de\s+[\"']?([\w\-./]+\.[\w]{1,8})[\"']?\s*:?\s*(.+)$",
            texto, re.IGNORECASE | re.DOTALL)
        if m4:
            return {"tipo": "agregar",
                    "contenido": m4.group(2).strip().strip("\"'"),
                    "archivo": _limpiar_nombre(m4.group(1))}
    return None


def detectar_peticion_crear_archivo(texto: str):
    low = (texto or "").lower()
    if not re.search(r"\b(crea|crear|haz|hazme|genera|escribe|cr[eé]ame)\b", low):
        return None
    if "carpeta" in low or "directorio" in low:
        return None
    ext = _inferir_extension(texto)
    menciona = ("archivo" in low or "documento" in low)
    if not ext and not menciona:
        return None

    nombre = ""
    m = re.search(
        r"(?:llamad[oa]|con nombre|de nombre|como)\s+"
        r"[\"']?([\w\-./]+\.[\w]{1,8})[\"']?",
        texto, re.IGNORECASE)
    if m:
        nombre = _limpiar_nombre(m.group(1))
    else:
        m2 = re.search(r"([\w\-./]+\.[\w]{1,8})", texto)
        if m2:
            nombre = _limpiar_nombre(m2.group(1))
        else:
            m3 = re.search(
                r"(?:archivo|documento)\s+(?:llamad[oa]\s+|con nombre\s+)?"
                r"[\"']?([\w\-./ ]+?)[\"']?(?=\s+(?:que|con|:|$))",
                texto, re.IGNORECASE)
            if m3:
                nombre = _limpiar_nombre(m3.group(1))
    if nombre and ext and not nombre.lower().endswith(ext):
        nombre += ext

    contenido = ""
    mc = re.search(
        r"(?:que diga|que contenga|con el (?:contenido|texto)|"
        r"con lo siguiente|con:)\s*:?\s*(.+)$",
        texto, re.IGNORECASE | re.DOTALL)
    if mc:
        contenido = mc.group(1).strip().strip("\"'")
    else:
        mq = re.search(r"[\"'“”«»](.+?)[\"'“”«»]", texto)
        if mq:
            contenido = mq.group(1).strip()

    return {"nombre": nombre, "extension": ext, "contenido": contenido}


def formatear_contenido(res: dict, max_mostrar: int = 20000) -> str:
    if not res.get("ok"):
        return res.get("error", "No pude leer el archivo.")
    texto = res.get("texto", "")
    if len(texto) > max_mostrar:
        texto = texto[:max_mostrar].rsplit(" ", 1)[0] + "\n[...truncado...]"
    cabecera = f"Contenido de {res.get('nombre')}:"
    if res.get("truncado"):
        cabecera += " (archivo grande, mostrado parcialmente)"
    return f"{cabecera}\n```\n{texto}\n```"
