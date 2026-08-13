import os
import re
import json
import time
import pickle
import requests
from datetime import datetime, timedelta
import concurrent.futures
from utils.paths_utils import get_appdata_dir


RUTA_CACHE_INDICE = os.path.join(get_appdata_dir(), "indice_archivos.pkl")
EXTENSIONES_FOTO = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "heic", "tiff", "raw", "cr2", "nef"}
EXTENSIONES_DOCUMENTO = {"pdf", "docx", "doc", "txt", "xlsx", "xls", "pptx", "ppt", "csv", "rtf", "md"}
EXTENSIONES_VIDEO = {"mp4", "mov", "avi", "mkv", "wmv", "flv", "webm"}
EXTENSIONES_AUDIO = {"mp3", "wav", "flac", "aac", "ogg", "m4a"}
EXTENSIONES_COMPRIMIDO = {"zip", "rar", "7z", "tar", "gz"}

_FRASES_MINIMO = (
    r'mayor(?:es)?\s+(?:a|que)', r'm[aá]s\s+de', r'superior(?:es)?\s+a',
    r'arriba\s+de', r'por\s+encima\s+de', r'al\s+menos', r'cuando\s+menos',
    r'desde',
)
_FRASES_MAXIMO = (
    r'menor(?:es)?\s+(?:a|que)', r'menos\s+de', r'inferior(?:es)?\s+a',
    r'abajo\s+de', r'por\s+debajo\s+de', r'como\s+m[aá]ximo', r'a\s+lo\s+m[aá]s',
    r'no\s+(?:\w+\s+){0,2}m[aá]s\s+de', r'hasta',
)

# NUEVO -- frases de APROXIMACIÓN ("pesen COMO medio giga", "aproximadamente
# 200MB", "alrededor de 1GB"): no piden mínimo ni máximo estricto, piden
# algo CERCA de ese valor. Se resuelven como un rango ±20%.
# IMPORTANTE: "como máximo" ya está cubierto arriba en _FRASES_MAXIMO, así
# que en interpretar_consulta_tamano() el chequeo de MAX/MIN va SIEMPRE
# antes que el de APROX -- si no, "como máximo 5GB" se leería mal como
# "aproximadamente 5GB" en vez de como un techo estricto.
_FRASES_APROX = (
    r'\bcomo\b', r'aproximadamente', r'alrededor\s+de', r'cerca\s+de',
    r'm[aá]s\s+o\s+menos',
)
_TOLERANCIA_APROX = 0.20

# NUEVO -- fracciones en palabras ("medio giga", "cuarto de giga", "tres
# cuartos de giga"). Antes solo se reconocían dígitos (5, 5.5). Un modelo
# de 3B falla justo esta conversión implícita ("medio" -> 0.5 -> 512MB)
# sin mostrar el cálculo -- se resuelve aquí con tabla fija, sin riesgo
# de alucinación.
_FRACCIONES_TEXTO = {
    "medio": 0.5, "media": 0.5,
    "cuarto": 0.25, "un cuarto": 0.25,
    "tres cuartos": 0.75,
}
_PATRON_CANTIDAD = (
    r'(\d+(?:[.,]\d+)?|un\s+cuarto|tres\s+cuartos|medio|media|cuarto)'
)

_UNIDAD_TAMANO = r'\s*' + _PATRON_CANTIDAD + r'\s*(?:de\s+)?(gb|mb|giga(?:byte)?s?|mega(?:byte)?s?)\b'

# Caso "N unidad o más / o menos" (el calificador va DESPUÉS del número):
# "5GB o más", "medio giga o menos".
_PATRON_TAMANO_SUFIJO = re.compile(
    _UNIDAD_TAMANO + r'\s+o\s+(m[aá]s|menos)',
    re.IGNORECASE,
    )

# Caso "prefijo + N unidad" (el calificador va ANTES del número), que
# cubre la mayoría de las frases naturales.
_PATRON_TAMANO_PREFIJO_MIN = re.compile(
    r'(?:' + '|'.join(_FRASES_MINIMO) + r')' + _UNIDAD_TAMANO,
    re.IGNORECASE,
    )
_PATRON_TAMANO_PREFIJO_MAX = re.compile(
    r'(?:' + '|'.join(_FRASES_MAXIMO) + r')' + _UNIDAD_TAMANO,
    re.IGNORECASE,
    )
_PATRON_TAMANO_PREFIJO_APROX = re.compile(
    r'(?:' + '|'.join(_FRASES_APROX) + r')' + _UNIDAD_TAMANO,
    re.IGNORECASE,
    )

MODELO_CHAT_DEFAULT = "hf.co/QuantFactory/Gemma-2-2B-ArliAI-RPMax-v1.1-GGUF:Q4_K_M"
MODELO_CODIGO_DEFAULT = "qwen2.5-coder:3b"

_CARPETAS_EXCLUIDAS = {
    "$recycle.bin", "system volume information", "winsxs",
    "windows.old", "$windows.~bt", "$windows.~ws",
}

FILE_ATTRIBUTE_REPARSE_POINT = 0x400

def calcular_estructura_carpetas(indice: list[dict], raiz: str) -> tuple[dict, dict, dict]:
    """A partir del índice plano ya escaneado (sin tocar el disco de
    nuevo), reconstruye en memoria:
      - pesos: {carpeta: {"tamano_bytes", "num_archivos"}} TOTAL acumulado
        (recursivo) de esa carpeta y todo lo que contiene.
      - archivos_directos: {carpeta: [archivos que están DIRECTAMENTE ahí]}
      - subcarpetas: {carpeta: {subcarpetas directas que sí tienen algún
        archivo dentro, en cualquier nivel}}
    Nota: carpetas totalmente vacías no aparecen -- el índice es de
    archivos, no de carpetas; es la misma limitación de cualquier índice
    construido así, sin un recorrido de directorios aparte.
    """
    raiz_norm = os.path.normpath(raiz)
    pesos, archivos_directos, subcarpetas = {}, {}, {}

    for a in indice:
        carpeta = os.path.normpath(os.path.dirname(a["ruta"]))
        archivos_directos.setdefault(carpeta, []).append(a)

        actual, hijo = carpeta, None
        while True:
            entry = pesos.setdefault(actual, {"tamano_bytes": 0, "num_archivos": 0})
            entry["tamano_bytes"] += a["tamano_bytes"]
            entry["num_archivos"] += 1
            if hijo is not None:
                subcarpetas.setdefault(actual, set()).add(hijo)
            if actual == raiz_norm:
                break
            padre = os.path.dirname(actual)
            if padre == actual:
                break
            hijo, actual = actual, padre

    return pesos, archivos_directos, subcarpetas


def formatear_tamano(tamano_bytes: int) -> str:
    if tamano_bytes >= 1024 ** 3:
        return f"{tamano_bytes / 1024**3:.2f} GB"
    if tamano_bytes >= 1024 ** 2:
        return f"{tamano_bytes / 1024**2:.1f} MB"
    return f"{tamano_bytes / 1024:.0f} KB"

def _es_reparse_point(entrada: os.DirEntry) -> bool:
    """Detecta junctions/symlinks de Windows (ej. las carpetas de
    compatibilidad dentro del perfil de usuario que apuntan de vuelta a
    otra carpeta). Sin este filtro, cada una se vuelve a escanear como si
    fuera una carpeta normal -- causa más probable de la lentitud."""
    try:
        st = entrada.stat(follow_symlinks=False)
        return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True

def _archivos_directos(carpeta: str) -> list:
    """Solo los archivos DENTRO de 'carpeta', sin bajar a subcarpetas."""
    resultado = []
    try:
        with os.scandir(carpeta) as it:
            for entrada in it:
                try:
                    if entrada.is_file(follow_symlinks=False):
                        st = entrada.stat(follow_symlinks=False)
                        resultado.append({
                            "ruta": entrada.path, "nombre": entrada.name,
                            "extension": os.path.splitext(entrada.name)[1].lower().lstrip("."),
                            "tamano_bytes": st.st_size, "modificado": st.st_mtime,
                        })
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass
    return resultado

def _escanear_carpeta(carpeta: str) -> list:
    """Escaneo recursivo de UNA carpeta raíz. Separado de reindexar() para
    poder correr varias instancias en paralelo, una por hilo."""
    resultado = _archivos_directos(carpeta)
    try:
        with os.scandir(carpeta) as it:
            for entrada in it:
                try:
                    if (entrada.is_dir(follow_symlinks=False)
                            and entrada.name.lower() not in _CARPETAS_EXCLUIDAS
                            and not _es_reparse_point(entrada)):
                        resultado.extend(_escanear_carpeta(entrada.path))
                except (PermissionError, OSError):
                    continue
    except (PermissionError, OSError):
        pass
    return resultado

class FileIndexer:
    """Índice plano de archivos bajo una o varias rutas raíz. El escaneo
    real (lento) solo ocurre en reindexar(); todo lo demás son filtros en
    memoria (instantáneo)."""

    def __init__(self):
        self.archivos: list[dict] = []
        self.rutas_indexadas: list[str] = []
        self.ultimo_escaneo: float = 0.0

    def reindexar(self, rutas: list[str]) -> dict:
        t0 = time.time()
        max_hilos = min(32, (os.cpu_count() or 4) * 4)

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_hilos) as pool:
            tareas = []
            for raiz in rutas:
                if not os.path.isdir(raiz):
                    continue
                tareas.append(pool.submit(_archivos_directos, raiz))
                try:
                    with os.scandir(raiz) as it:
                        for entrada in it:
                            try:
                                if (entrada.is_dir(follow_symlinks=False)
                                        and entrada.name.lower() not in _CARPETAS_EXCLUIDAS
                                        and not _es_reparse_point(entrada)):
                                    tareas.append(pool.submit(_escanear_carpeta, entrada.path))
                            except OSError:
                                continue
                except (PermissionError, OSError):
                    continue

            resultado = []
            for futuro in concurrent.futures.as_completed(tareas):
                resultado.extend(futuro.result())

        self.archivos = resultado
        self.rutas_indexadas = rutas
        self.ultimo_escaneo = time.time()
        self._guardar_cache()
        return {"total_archivos": len(resultado), "segundos": round(time.time() - t0, 2)}

    def _guardar_cache(self):
        try:
            os.makedirs(os.path.dirname(RUTA_CACHE_INDICE), exist_ok=True)
            with open(RUTA_CACHE_INDICE, "wb") as f:
                pickle.dump({
                    "archivos": self.archivos,
                    "rutas": self.rutas_indexadas,
                    "timestamp": self.ultimo_escaneo,
                }, f)
        except Exception as e:
            print(f"[ERROR INDICE] No se pudo guardar caché: {e}")

    def cargar_cache(self) -> bool:
        """Carga el índice guardado en disco (instantáneo) en vez de
        reescanear. Devuelve False si no había caché."""
        if not os.path.exists(RUTA_CACHE_INDICE):
            return False
        try:
            with open(RUTA_CACHE_INDICE, "rb") as f:
                datos = pickle.load(f)
            self.archivos = datos.get("archivos", [])
            self.rutas_indexadas = datos.get("rutas", [])
            self.ultimo_escaneo = datos.get("timestamp", 0.0)
            return bool(self.archivos)
        except Exception as e:
            print(f"[ERROR INDICE] No se pudo leer caché: {e}")
            return False


# ==========================================================
# FILTROS (todo en memoria)
# ==========================================================

def buscar_por_nombre(indice: list[dict], texto: str) -> list[dict]:
    def _normalizar(s: str) -> str:
        return re.sub(r'[\s_\-]+', ' ', s.lower()).strip()
    texto_normalizado = _normalizar(texto)
    return [a for a in indice if texto_normalizado in _normalizar(a["nombre"])]

def buscar_por_extension(indice: list[dict], extensiones: list[str]) -> list[dict]:
    extensiones = {e.lower().lstrip(".") for e in extensiones}
    return [a for a in indice if a["extension"] in extensiones]

def buscar_fotos(indice: list[dict], fecha_desde: float = None, fecha_hasta: float = None) -> list[dict]:
    resultado = [a for a in indice if a["extension"] in EXTENSIONES_FOTO]
    return _filtrar_por_fecha(resultado, fecha_desde, fecha_hasta)

def buscar_por_tamano(indice: list[dict], min_mb: float = None, max_mb: float = None) -> list[dict]:
    resultado = indice
    if min_mb is not None:
        resultado = [a for a in resultado if a["tamano_bytes"] / (1024 * 1024) >= min_mb]
    if max_mb is not None:
        resultado = [a for a in resultado if a["tamano_bytes"] / (1024 * 1024) <= max_mb]
    return resultado

def buscar_por_fecha(indice: list[dict], fecha_desde: float = None, fecha_hasta: float = None) -> list[dict]:
    return _filtrar_por_fecha(indice, fecha_desde, fecha_hasta)

def _filtrar_por_fecha(indice: list[dict], fecha_desde: float, fecha_hasta: float) -> list[dict]:
    resultado = indice
    if fecha_desde is not None:
        resultado = [a for a in resultado if a["modificado"] >= fecha_desde]
    if fecha_hasta is not None:
        resultado = [a for a in resultado if a["modificado"] <= fecha_hasta]
    return resultado


# ==========================================================
# NUEVO: DETECCIÓN DE IDIOMA DEL NOMBRE (100% local, sin LLM)
# ==========================================================
# Llamar al LLM una vez POR ARCHIVO para adivinar el idioma de su nombre
# sería inviable en hardware de bajos recursos (miles de archivos = miles
# de invocaciones a Ollama). En su lugar: una heurística de palabras
# frecuentes + tildes/ñ, que corre en memoria y es prácticamente gratis
# incluso sobre índices grandes.

_PALABRAS_ES = frozenset({
    # Conectores / stopwords muy frecuentes
    "de", "la", "el", "los", "las", "un", "una", "unos", "unas", "en", "y",
    "con", "para", "del", "al", "mi", "tu", "su", "sus", "por", "sin",
    "sobre", "entre", "hasta", "desde", "pero", "como", "cuando", "donde",
    "porque", "quien", "cual", "todo", "toda", "todos", "todas", "mas",
    "menos", "muy", "ya", "aun", "aqui", "alli", "ese", "esa", "esos",
    "esas", "este", "esta", "estos", "estas", "nuevo", "nueva", "viejo",
    "vieja", "grande", "pequeno", "bueno", "buena", "primero", "segundo",
    "tercero", "ultimo", "ultima", "final", "borrador", "version", "copia",
    "copias", "respaldo",
    # Vocabulario típico de nombres de archivo
    "foto", "fotos", "imagen", "imagenes", "documento", "documentos",
    "factura", "facturas", "presupuesto", "contrato", "contratos",
    "informe", "informes", "resumen", "reunion", "reuniones", "proyecto",
    "proyectos", "tarea", "tareas", "trabajo", "escuela", "universidad",
    "curso", "cursos", "examen", "examenes", "presentacion",
    "presentaciones", "cumpleanos", "vacaciones", "viaje", "viajes",
    "playa", "familia", "boda", "bodas", "casa", "oficina", "cliente",
    "clientes", "ventas", "compra", "compras", "pago", "pagos", "recibo",
    "recibos", "contabilidad", "finanzas", "personal", "carpeta",
    "archivo", "archivos", "capitulo", "libro", "curriculum",
    "certificado", "diploma", "receta", "recetas", "lista", "listas",
    "agenda", "calendario", "semana", "mes", "ano", "dia", "video",
    "videos", "musica", "cancion", "canciones", "notas", "nota", "carta",
    "cartas", "plan", "planes", "acuerdo", "minuta", "captura", "pantalla",
    # Meses y días
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "setiembre", "octubre", "noviembre",
    "diciembre", "lunes", "martes", "miercoles", "jueves", "viernes",
    "sabado", "domingo",
})

_PALABRAS_EN = frozenset({
    # Conectores / stopwords muy frecuentes
    "the", "and", "of", "in", "on", "at", "for", "with", "from", "to",
    "is", "are", "was", "were", "be", "been", "this", "that", "these",
    "those", "my", "your", "his", "her", "its", "our", "their", "new",
    "old", "big", "small", "good", "bad", "first", "second", "third",
    "last", "final", "draft", "version", "copy", "backup",
    # Vocabulario típico de nombres de archivo
    "photo", "photos", "image", "images", "picture", "pictures",
    "document", "documents", "invoice", "invoices", "budget", "contract",
    "contracts", "report", "reports", "summary", "meeting", "meetings",
    "project", "projects", "task", "tasks", "work", "school",
    "university", "course", "courses", "exam", "exams", "presentation",
    "presentations", "birthday", "vacation", "trip", "beach", "family",
    "wedding", "house", "office", "client", "clients", "sales",
    "purchase", "purchases", "payment", "payments", "receipt", "receipts",
    "accounting", "finance", "personal", "folder", "file", "files",
    "chapter", "book", "resume", "certificate", "diploma", "recipe",
    "recipes", "list", "lists", "schedule", "calendar", "week", "month",
    "year", "day", "video", "videos", "music", "song", "songs", "notes",
    "note", "letter", "letters", "plan", "plans", "agreement", "minutes",
    "agenda", "screenshot", "screenshots",
    # Meses y días
    "january", "february", "march", "april", "june", "july", "august",
    "september", "october", "november", "december", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday",
})

_PATRON_TOKEN_NOMBRE = re.compile(r"[a-záéíóúñA-ZÁÉÍÓÚÑ']+")

def _normalizar_para_idioma(nombre_archivo: str) -> list[str]:
    base = os.path.splitext(nombre_archivo)[0]
    base = re.sub(r'[_\-.]+', ' ', base)
    # Separa camelCase ("MiInforme" -> "Mi Informe") para no perder
    # palabras pegadas sin espacios/guiones.
    base = re.sub(r'(?<=[a-záéíóúñ])(?=[A-ZÁÉÍÓÚÑ])', ' ', base)
    return [t.lower() for t in _PATRON_TOKEN_NOMBRE.findall(base) if len(t) > 1]

def detectar_idioma_nombre(nombre_archivo: str) -> str:
    """Heurística ligera y 100% local para adivinar si el NOMBRE de un
    archivo está en español o en inglés, sin usar el LLM. Se basa en
    listas de palabras frecuentes + presencia de tildes/ñ/¿/¡ como señal
    fuerte de español. Devuelve 'es', 'en' o '' si no se puede determinar
    con confianza (nombres como fechas, códigos, IMG_1234, etc. -- en ese
    caso NO se arriesga una etiqueta, se excluye del filtro de idioma)."""
    tokens = _normalizar_para_idioma(nombre_archivo)
    if not tokens:
        return ""

    if re.search(r'[áéíóúñ¿¡]', " ".join(tokens)):
        return "es"

    puntos_es = sum(1 for t in tokens if t in _PALABRAS_ES)
    puntos_en = sum(1 for t in tokens if t in _PALABRAS_EN)

    if puntos_es == 0 and puntos_en == 0:
        return ""
    if puntos_es > puntos_en:
        return "es"
    if puntos_en > puntos_es:
        return "en"
    return ""  # empate real: no se arriesga una etiqueta

def buscar_por_idioma(indice: list[dict], idioma: str) -> list[dict]:
    idioma = (idioma or "").lower().strip()
    if idioma not in ("es", "en"):
        return indice
    return [a for a in indice if detectar_idioma_nombre(a["nombre"]) == idioma]

def _detectar_idioma_solicitado(texto: str) -> str | None:
    """Detecta si la CONSULTA del usuario pide un idioma concreto (ej.
    'que estén en español', 'con nombre en inglés')."""
    if re.search(r'espa[ñn]ol|castellano', texto):
        return "es"
    if re.search(r'ingl[eé]s|\benglish\b', texto):
        return "en"
    return None

_PATRON_CAPTURA_PANTALLA = re.compile(
    r'\bcaptura(?:s)?\s+de\s+pantalla\b|\bscreenshots?\b|\bpantallazo(?:s)?\b',
    re.IGNORECASE,
)

def _es_consulta_captura_pantalla(texto: str) -> bool:
    return bool(_PATRON_CAPTURA_PANTALLA.search(texto))

def buscar_capturas_pantalla(indice: list[dict]) -> list[dict]:
    """Las capturas de pantalla no tienen extensión propia (son png/jpg
    normales, indistinguibles de una foto por extensión) -- se identifican
    por patrón de nombre según la convención del SO que las genera
    (Windows: 'Screenshot (N)'/'Captura de pantalla (N)'; macOS:
    'Screenshot 2024-01-15 at...'; Android: 'Screenshot_20240115...')."""
    patron = re.compile(r'screenshot|captura\s*de\s*pantalla|pantallazo', re.IGNORECASE)
    return [a for a in indice if patron.search(a["nombre"]) and a["extension"] in EXTENSIONES_FOTO]

EXTENSIONES_EJECUTABLE = {"exe", "msi", "bat", "cmd", "com", "apk", "app"}

_STOPWORDS_BUSQUEDA = frozenset({
    "encuentra", "encuéntrame", "encuentrame", "busca", "buscame", "búscame",
    "quiero", "necesito", "dame", "muestrame", "muéstrame", "los", "las",
    "el", "la", "un", "una", "de", "del", "que", "en", "por", "para",
    "con", "mis", "mi", "archivo", "archivos", "carpeta", "carpetas",
})

# ==========================================================
# NUEVO: PARSER DIRECTO DE TIPO DE ARCHIVO (sin pasar por el LLM)
# ==========================================================

def _detectar_extensiones(texto: str):
    """Reconoce categorías comunes ('fotos', 'documentos', 'videos',
    'música', 'comprimidos', 'ejecutables') o una extensión suelta
    mencionada explícitamente (ej. 'pdf', 'png', 'exe'). Devuelve
    (lista_extensiones, etiqueta) o None si no encontró nada."""
    if re.search(r'\bfotos?\b|\bim[aá]genes?\b', texto):
        return sorted(EXTENSIONES_FOTO), "fotos"
    if re.search(r'\bv[ií]deos?\b', texto):
        return sorted(EXTENSIONES_VIDEO), "videos"
    if re.search(r'\bm[uú]sica\b|\baudio\b|\bcanciones?\b', texto):
        return sorted(EXTENSIONES_AUDIO), "audio"
    if re.search(r'\bdocumentos?\b', texto):
        return sorted(EXTENSIONES_DOCUMENTO), "documentos"
    if re.search(r'\bcomprimidos?\b', texto):
        return sorted(EXTENSIONES_COMPRIMIDO), "comprimidos"
    if re.search(r'\bejecutables?\b|\binstaladores?\b', texto):
        return sorted(EXTENSIONES_EJECUTABLE), "ejecutables"
    m = re.search(r'\b(pdf|docx?|xlsx?|pptx?|txt|csv|png|jpe?g|gif|webp|mp4|mp3|zip|rar|7z|exe|msi|bat|cmd|apk)\b', texto)
    if m:
        ext = m.group(1)
        return [ext], ext
    return None


# ==========================================================
# NUEVO: PARSER DIRECTO DE FECHAS RELATIVAS (sin pasar por el LLM)
# ==========================================================
# Misma lógica que interpretar_consulta_tamano(): un modelo de 3B falla
# aritmética/calendario arbitrario ("¿qué fecha era hace 45 días?"), así
# que las frases de fecha más comunes en español se resuelven aquí con
# datetime puro, exacto y sin tocar el LLM.

_MESES_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

def _ultimo_dia_del_mes(anio: int, mes: int) -> datetime:
    if mes == 12:
        return datetime(anio, 12, 31)
    return datetime(anio, mes + 1, 1) - timedelta(days=1)

# NUEVO -- números escritos en palabras ("dos años", "un mes"). Las frases
# de fecha relativa casi nunca vienen con dígito ("hace 2 años" es raro en
# habla natural; "hace dos años" es lo común), y antes el regex solo
# aceptaba \d+, así que "dos" nunca calzaba con nada.
_NUMEROS_TEXTO_FECHA = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "veinte": 20, "treinta": 30, "sesenta": 60, "noventa": 90,
}
_PATRON_NUMERO_FECHA = r'(\d+|' + '|'.join(_NUMEROS_TEXTO_FECHA.keys()) + r')'

def _numero_fecha_a_int(numero_str: str) -> int:
    numero_str = numero_str.lower()
    return int(numero_str) if numero_str.isdigit() else _NUMEROS_TEXTO_FECHA.get(numero_str, 1)

def _delta_por_unidad(cantidad: int, unidad: str) -> timedelta:
    if unidad.startswith("d"):
        return timedelta(days=cantidad)
    if unidad.startswith("sem"):
        return timedelta(weeks=cantidad)
    if unidad.startswith("mes"):
        return timedelta(days=cantidad * 30)
    return timedelta(days=cantidad * 365)  # años

def interpretar_consulta_fecha(consulta: str) -> dict | None:
    """Resuelve frases de fecha relativa/explícita comunes en español
    ('este año', 'el mes pasado', 'últimos 30 días', 'en marzo', 'hoy',
    'ayer'...) con aritmética exacta de calendario, en vez de pedirle al
    LLM que calcule fechas. Devuelve {"fecha_desde", "fecha_hasta"}
    (strings 'YYYY-MM-DD', cualquiera puede ser None) o None si el texto
    no menciona ninguna fecha reconocible."""
    texto = consulta.lower()
    hoy = datetime.now()

    if re.search(r'\bhoy\b', texto):
        return {"fecha_desde": hoy.strftime("%Y-%m-%d"), "fecha_hasta": hoy.strftime("%Y-%m-%d")}

    if re.search(r'\bayer\b', texto):
        ayer = hoy - timedelta(days=1)
        return {"fecha_desde": ayer.strftime("%Y-%m-%d"), "fecha_hasta": ayer.strftime("%Y-%m-%d")}

    m = re.search(r'[uú]ltim[oa]s?\s+(\d+)\s+(d[ií]as?|semanas?|mes(?:es)?)', texto)
    if m:
        cantidad = int(m.group(1))
        unidad = m.group(2)
        if unidad.startswith("d"):
            delta = timedelta(days=cantidad)
        elif unidad.startswith("sem"):
            delta = timedelta(weeks=cantidad)
        else:
            delta = timedelta(days=cantidad * 30)  # aproximación de mes, suficiente para filtrar
        desde = hoy - delta
        return {"fecha_desde": desde.strftime("%Y-%m-%d"), "fecha_hasta": hoy.strftime("%Y-%m-%d")}

    if re.search(r'esta\s+semana', texto):
        inicio_semana = hoy - timedelta(days=hoy.weekday())
        return {"fecha_desde": inicio_semana.strftime("%Y-%m-%d"), "fecha_hasta": hoy.strftime("%Y-%m-%d")}

    if re.search(r'semana\s+pasada', texto):
        inicio_esta = hoy - timedelta(days=hoy.weekday())
        inicio_pasada = inicio_esta - timedelta(days=7)
        fin_pasada = inicio_esta - timedelta(days=1)
        return {"fecha_desde": inicio_pasada.strftime("%Y-%m-%d"), "fecha_hasta": fin_pasada.strftime("%Y-%m-%d")}

    if re.search(r'este\s+mes', texto):
        inicio_mes = hoy.replace(day=1)
        return {"fecha_desde": inicio_mes.strftime("%Y-%m-%d"), "fecha_hasta": hoy.strftime("%Y-%m-%d")}

    if re.search(r'mes\s+pasado', texto):
        primer_dia_actual = hoy.replace(day=1)
        ultimo_dia_pasado = primer_dia_actual - timedelta(days=1)
        primer_dia_pasado = ultimo_dia_pasado.replace(day=1)
        return {"fecha_desde": primer_dia_pasado.strftime("%Y-%m-%d"), "fecha_hasta": ultimo_dia_pasado.strftime("%Y-%m-%d")}

    if re.search(r'este\s+a[ñn]o', texto):
        inicio_anio = hoy.replace(month=1, day=1)
        return {"fecha_desde": inicio_anio.strftime("%Y-%m-%d"), "fecha_hasta": hoy.strftime("%Y-%m-%d")}

    if re.search(r'a[ñn]o\s+pasado', texto):
        anio_pasado = hoy.year - 1
        return {"fecha_desde": f"{anio_pasado}-01-01", "fecha_hasta": f"{anio_pasado}-12-31"}

    m = re.search(r'\b(' + '|'.join(_MESES_ES.keys()) + r')\b(?:\s+(?:del?)\s+(\d{4}))?', texto)
    if m:
        mes_nombre, anio_str = m.groups()
        mes_num = _MESES_ES[mes_nombre]
        anio = int(anio_str) if anio_str else hoy.year
        primer_dia = datetime(anio, mes_num, 1)
        ultimo_dia = _ultimo_dia_del_mes(anio, mes_num)
        return {"fecha_desde": primer_dia.strftime("%Y-%m-%d"), "fecha_hasta": ultimo_dia.strftime("%Y-%m-%d")}

    m = re.search(r'\b(?:a[ñn]o|del)\s+(\d{4})\b', texto)
    if m:
        anio = int(m.group(1))
        return {"fecha_desde": f"{anio}-01-01", "fecha_hasta": f"{anio}-12-31"}

    return None


# ==========================================================
# PARSER DIRECTO DE TAMAÑOS (sin pasar por el LLM)
# ==========================================================

# Frases de MÍNIMO ("quiero archivos de ESTE tamaño para arriba") y de
# MÁXIMO ("quiero archivos de ESTE tamaño para abajo"), por separado --
# antes se intentaba adivinar la dirección a partir de una sola palabra
# clave dentro de un patrón combinado, lo que dejaba fuera frases comunes
# como "o más", "al menos", "arriba de", "no más de", "como máximo".
_FRASES_MINIMO = (
    r'mayor(?:es)?\s+(?:a|que)', r'm[aá]s\s+de', r'superior(?:es)?\s+a',
    r'arriba\s+de', r'por\s+encima\s+de', r'al\s+menos', r'cuando\s+menos',
    r'desde',
)
_FRASES_MAXIMO = (
    r'menor(?:es)?\s+(?:a|que)', r'menos\s+de', r'inferior(?:es)?\s+a',
    r'abajo\s+de', r'por\s+debajo\s+de', r'como\s+m[aá]ximo', r'a\s+lo\s+m[aá]s',
    # Negación de "más de": en la práctica casi nunca es "no más de" con
    # las dos palabras pegadas -- suele llevar un verbo en medio ("no
    # PESEN más de", "no SEAN más de"). Se permiten hasta 2 palabras
    # cualesquiera entre "no" y "más de" para cubrir eso.
    r'no\s+(?:\w+\s+){0,2}m[aá]s\s+de', r'hasta',
)

_UNIDAD_TAMANO = r'\s*(\d+(?:[.,]\d+)?)\s*(gb|mb|giga(?:byte)?s?|mega(?:byte)?s?)\b'

# Caso "N unidad o más / o menos" (el calificador va DESPUÉS del número):
# "5GB o más", "500MB o menos".
_PATRON_TAMANO_SUFIJO = re.compile(
    _UNIDAD_TAMANO + r'\s+o\s+(m[aá]s|menos)',
    re.IGNORECASE,
    )

# Caso "prefijo + N unidad" (el calificador va ANTES del número), que
# cubre la mayoría de las frases naturales.
_PATRON_TAMANO_PREFIJO_MIN = re.compile(
    r'(?:' + '|'.join(_FRASES_MINIMO) + r')' + _UNIDAD_TAMANO,
    re.IGNORECASE,
    )
_PATRON_TAMANO_PREFIJO_MAX = re.compile(
    r'(?:' + '|'.join(_FRASES_MAXIMO) + r')' + _UNIDAD_TAMANO,
    re.IGNORECASE,
    )

_UNIDADES_GB = ("gb", "giga")

_PATRON_TOP_PESADOS = re.compile(
    r'(m[aá]s\s+pesad|m[aá]s\s+grande|mayor\s+tama[ñn]o|m[aá]s\s+espacio|'
    r'que\s+m[aá]s\s+(?:ocupan|pesan)|m[aá]s\s+voluminos)',
    re.IGNORECASE,
)
_PATRON_TOP_N = re.compile(r'\b(\d{1,4})\b\s+(?:archivos?|fotos?|documentos?)?\s*(?=.*(?:m[aá]s\s+pesad|m[aá]s\s+grande))', re.IGNORECASE)
_TOP_PESADOS_LIMITE_DEFAULT = 25


def _numero_a_mb(numero_str: str, unidad: str) -> float:
    clave = re.sub(r'\s+', ' ', numero_str.strip().lower())
    numero = _FRACCIONES_TEXTO.get(clave)
    if numero is None:
        numero = float(clave.replace(",", "."))
    es_gb = unidad.lower().startswith(_UNIDADES_GB)
    return numero * 1024 if es_gb else numero

def interpretar_consulta_top_pesados(consulta: str) -> dict | None:
    """Detecta pedidos de 'los archivos más pesados/grandes' -- esto es
    un ORDEN, no un filtro con umbral, así que no necesita (ni debe)
    pasar por el LLM. Devuelve None si no aplica."""
    texto = consulta.lower()
    if not _PATRON_TOP_PESADOS.search(texto):
        return None
    limite = _TOP_PESADOS_LIMITE_DEFAULT
    m = _PATRON_TOP_N.search(texto)
    if m:
        limite = max(1, int(m.group(1)))
    return {"tipo": "top_pesados", "limite": limite}


def interpretar_consulta_tamano(consulta: str) -> dict | None:
    """Resuelve patrones de tamaño ('más de N GB/MB', 'N GB o más', 'al
    menos N MB', 'no más de N GB', fracciones en palabras como 'medio
    giga', y aproximaciones como 'pesen como medio giga') con regex +
    aritmética exacta en Python, en vez de pedirle al LLM que haga esta
    conversión a mano. Un modelo de 3B cuantizado falla justo este tipo
    de aritmética/conversión implícita -- confirmado en producción con
    fallos consistentes en consultas tan simples como "medio giga".
    Devuelve None si el texto no calza con ningún patrón conocido, para
    que el llamador haga fallback (palabras clave, y luego LLM).
    """
    texto = consulta.lower()

    m = _PATRON_TAMANO_SUFIJO.search(texto)
    if m:
        numero_str, unidad, calificador = m.groups()
        valor_mb = _numero_a_mb(numero_str, unidad)
        es_minimo = not calificador.lower().startswith("menos")
        return {
            "min_mb": valor_mb if es_minimo else None,
            "max_mb": None if es_minimo else valor_mb,
        }

    # IMPORTANTE: se revisa MÁXIMO antes que MÍNIMO -- "no más de 500MB"
    # contiene "más de" como substring (ver nota original). Ninguna frase
    # de _FRASES_MAXIMO aparece dentro de una frase de mínimo sin
    # negación, así que este orden no genera falsos positivos al revés.
    m = _PATRON_TAMANO_PREFIJO_MAX.search(texto)
    if m:
        numero_str, unidad = m.groups()
        return {"min_mb": None, "max_mb": _numero_a_mb(numero_str, unidad)}

    m = _PATRON_TAMANO_PREFIJO_MIN.search(texto)
    if m:
        numero_str, unidad = m.groups()
        return {"min_mb": _numero_a_mb(numero_str, unidad), "max_mb": None}

    # NUEVO: aproximaciones ("pesen COMO medio giga", "aproximadamente
    # 200MB"). Se revisa AL FINAL: "como máximo" ya fue capturado arriba
    # por _PATRON_TAMANO_PREFIJO_MAX, así que si llegamos aquí es porque
    # el "como" suelto no formaba parte de esa frase.
    m = _PATRON_TAMANO_PREFIJO_APROX.search(texto)
    if m:
        numero_str, unidad = m.groups()
        valor_mb = _numero_a_mb(numero_str, unidad)
        return {
            "min_mb": round(valor_mb * (1 - _TOLERANCIA_APROX), 2),
            "max_mb": round(valor_mb * (1 + _TOLERANCIA_APROX), 2),
        }

    return None


# ==========================================================
# NUEVO: TEXTO ENTRE COMILLAS / "que contenga X" en el nombre
# ==========================================================

_PATRON_TEXTO_COMILLADO = re.compile(r'["\']([^"\']{2,60})["\']')
_PATRON_TEXTO_NOMBRE = re.compile(
    r'(?:que\s+contengan?|que\s+tengan\s+(?:en\s+el\s+nombre|por\s+nombre)|'
    r'con\s+(?:el\s+)?nombre|llamados?|nombrados?|se\s+llamen?)\s+'
    r'["\']?([a-záéíóúñ0-9][a-záéíóúñ0-9 _-]{1,40}?)["\']?(?:\s|$|[.,!?])',
    re.IGNORECASE,
)

def _detectar_texto_nombre(consulta: str) -> str | None:
    m = _PATRON_TEXTO_COMILLADO.search(consulta)
    if m:
        return m.group(1).strip()
    m = _PATRON_TEXTO_NOMBRE.search(consulta.lower())
    if m:
        return m.group(1).strip()
    return None


# ==========================================================
# INTERPRETACIÓN DE CONSULTAS EN LENGUAJE NATURAL (vía LLM)
# ==========================================================
# Este bloque queda como ÚLTIMO RECURSO -- ver interpretar_consulta_combinada()
# más abajo, que es la función que de verdad se usa desde la UI y resuelve
# la enorme mayoría de los casos (incluyendo consultas con varios criterios
# a la vez) sin tocar el LLM.

_PROMPT_INTERPRETAR = (
    "Convierte la petición del usuario en un filtro de búsqueda de archivos. "
    "Responde ÚNICAMENTE con un objeto JSON, sin explicaciones ni markdown. "
    "Puedes rellenar VARIOS campos a la vez si la petición combina varios "
    "criterios (ej. fotos + fecha + idioma):\n"
    "{{\n"
    '  "texto": "texto a buscar en el nombre, o null",\n'
    '  "extensiones": ["jpg","pdf"] o null (extensiones de archivo pedidas),\n'
    '  "min_mb": numero o null (SIEMPRE en MB; multiplica GB x 1024 para convertir),\n'
    '  "max_mb": numero o null (SIEMPRE en MB),\n'
    '  "fecha_desde": "YYYY-MM-DD" o null,\n'
    '  "fecha_hasta": "YYYY-MM-DD" o null,\n'
    '  "idioma": "es" | "en" | null (SOLO si el usuario pide explícitamente '
    'que el NOMBRE del archivo esté en español o en inglés)\n'
    "}}\n\n"
    "Si el usuario NO menciona un número de tamaño explícito, min_mb y max_mb deben ser null. "
    "Nunca inventes un número que no esté en la petición del usuario. "
    "Si un campo no aplica a la petición, déjalo en null; no lo omitas.\n\n"
    "Fecha de hoy: {hoy}\n"
    'Petición del usuario: "{consulta}"'
)

def interpretar_consulta_ia(consulta: str, modelo: str = MODELO_CHAT_DEFAULT) -> dict:
    """Le pide al modelo elegido (chat o código, para que pruebes cuál
    entiende mejor este tipo de instrucción) que convierta la consulta en
    un filtro estructurado. Devuelve {} si algo falla.

    NOTA: esta función (vía LLM) es el ÚLTIMO RECURSO. interpretar_consulta()
    prueba primero varios parsers determinísticos (tamaño, fecha, tipo de
    archivo, idioma, top-pesados, texto entre comillas) que no fallan
    aritmética/calendario ni necesitan tocar el modelo -- mucho más rápido
    y fiable en hardware de bajos recursos. Solo se llega aquí si ninguno
    de ellos reconoció nada en la consulta.
    """
    prompt = _PROMPT_INTERPRETAR.format(consulta=consulta, hoy=datetime.now().strftime("%Y-%m-%d"))
    try:
        resp = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": modelo, "prompt": prompt, "stream": False,
                "format": "json", "keep_alive": "5m",
                "options": {"num_predict": 200, "temperature": 0.0},
            },
            timeout=60,
        )
        if resp.status_code != 200:
            return {}
        data = resp.json().get("response", "").strip()
        match = re.search(r'\{.*\}', data, re.DOTALL)
        return json.loads(match.group(0)) if match else {}
    except Exception as e:
        print(f"[ERROR INTERPRETAR CONSULTA] {type(e).__name__}: {e}")
        return {}


def interpretar_consulta_combinada(consulta: str, modelo: str = MODELO_CODIGO_DEFAULT) -> dict:
    """Punto de entrada real usado por la UI. Acumula TODOS los criterios
    deterministas que reconozca (tipo de archivo, capturas de pantalla,
    tamaño, fecha, idioma, texto en el nombre, orden) y los devuelve juntos
    en un filtro que ejecutar_filtro() aplica como AND.

    Si NADA determinista calza, antes de tocar el LLM se intenta un match
    por palabras clave contra el nombre real de archivo (determinista,
    cero alucinación). El LLM queda como ÚLTIMO recurso real, solo si ni
    los parsers ni las palabras clave dieron nada -- en producción, dejarlo
    como primer fallback resultó en fallos consistentes (inventaba fechas
    de "hoy" sin que el usuario las pidiera, texto que no calzaba con
    nombres reales de archivo, etc.)."""
    texto = consulta.lower()
    filtro: dict = {
        "extensiones": None, "texto": None, "min_mb": None, "max_mb": None,
        "fecha_desde": None, "fecha_hasta": None, "idioma": None,
        "orden": None, "limite": None, "captura_pantalla": False,
        "palabras_clave": None,
    }
    criterios_encontrados: list[str] = []

    if _es_consulta_captura_pantalla(texto):
        filtro["captura_pantalla"] = True
        criterios_encontrados.append("capturas de pantalla")
    else:
        resultado_ext = _detectar_extensiones(texto)
        if resultado_ext:
            filtro["extensiones"], etiqueta = resultado_ext
            criterios_encontrados.append(etiqueta)

    filtro_tamano = interpretar_consulta_tamano(consulta)
    if filtro_tamano:
        filtro["min_mb"] = filtro_tamano["min_mb"]
        filtro["max_mb"] = filtro_tamano["max_mb"]
        criterios_encontrados.append("tamaño")

    filtro_top = interpretar_consulta_top_pesados(consulta)
    if filtro_top:
        filtro["orden"] = "tamano_desc"
        filtro["limite"] = filtro_top["limite"]
        criterios_encontrados.append("más pesados")

    filtro_fecha = interpretar_consulta_fecha(consulta)
    if filtro_fecha:
        filtro["fecha_desde"] = filtro_fecha["fecha_desde"]
        filtro["fecha_hasta"] = filtro_fecha["fecha_hasta"]
        criterios_encontrados.append("fecha")

    idioma = _detectar_idioma_solicitado(texto)
    if idioma:
        filtro["idioma"] = idioma
        criterios_encontrados.append(f"idioma:{idioma}")

    texto_nombre = _detectar_texto_nombre(consulta)
    if texto_nombre:
        filtro["texto"] = texto_nombre
        criterios_encontrados.append("nombre")

    if criterios_encontrados:
        filtro["tipo"] = " + ".join(criterios_encontrados)
        print(f"[BUSCADOR] Consulta resuelta sin LLM ({filtro['tipo']}): {filtro}")
        return filtro

    # Nada determinístico reconoció esta consulta -- antes del LLM, se
    # intenta un match por palabras clave contra el nombre del archivo.
    palabras = [
        w for w in re.findall(r"[a-záéíóúñ0-9]+", texto)
        if w not in _STOPWORDS_BUSQUEDA and len(w) > 2
    ]
    if palabras:
        filtro["palabras_clave"] = palabras
        filtro["tipo"] = "palabras_clave"
        print(f"[BUSCADOR] Consulta resuelta por palabras clave (sin LLM): {palabras}")
        return filtro

    # Último recurso real: LLM. Solo llega aquí si la consulta quedó vacía
    # tras quitar conectores (ej. algo genuinamente ambiguo).
    print("[BUSCADOR] Ningún patrón determinístico calzó, recurriendo al LLM...")
    filtro_llm = interpretar_consulta_ia(consulta, modelo=modelo)
    if filtro_llm:
        # Guarda de seguridad: interpretar_consulta_fecha() YA revisó esta
        # consulta arriba y no encontró ninguna fecha explícita/relativa.
        # Si el LLM devuelve fecha de todos modos, es una alucinación
        # (confirmado en producción: inventaba "hoy" sin que se pidiera) --
        # se descarta y se confía en el parser determinista.
        if filtro_llm.get("fecha_desde") or filtro_llm.get("fecha_hasta"):
            print(f"[BUSCADOR] Descartando fecha alucinada por el LLM: "
                  f"{filtro_llm.get('fecha_desde')} - {filtro_llm.get('fecha_hasta')}")
            filtro_llm["fecha_desde"] = None
            filtro_llm["fecha_hasta"] = None
        filtro_llm.setdefault("tipo", "llm")
    return filtro_llm


def interpretar_consulta(consulta: str, modelo: str = MODELO_CHAT_DEFAULT) -> dict:
    """Punto de entrada recomendado para la UI (nombre mantenido por
    compatibilidad con el resto de la app). Delega en
    interpretar_consulta_combinada(), que ahora soporta cualquier
    combinación de criterios (tipo de archivo, tamaño, fecha, idioma,
    texto en el nombre, orden) resueltos sin LLM cuando es posible."""
    return interpretar_consulta_combinada(consulta, modelo=modelo)


def _fecha_a_timestamp(fecha_str: str, fin_de_dia: bool = False):
    if not fecha_str:
        return None
    try:
        dt = datetime.strptime(fecha_str, "%Y-%m-%d")
        if fin_de_dia:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt.timestamp()
    except ValueError:
        return None


def _a_float_seguro(valor) -> float | None:
    """Sanea min_mb/max_mb antes de filtrar. El LLM a veces devuelve estos
    campos como string ("5000" en vez de 5000), lo que antes tumbaba el
    hilo de búsqueda con un TypeError silencioso (comparar float con str).
    Con esto, un valor no convertible se descarta como None en vez de
    reventar toda la búsqueda."""
    if valor is None:
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        print(f"[ADVERTENCIA BUSCADOR] Valor de tamaño no numérico ignorado: {valor!r}")
        return None


def ejecutar_filtro(indice: list[dict], filtro: dict) -> list[dict]:
    """Aplica el filtro devuelto por interpretar_consulta() sobre el
    índice. A diferencia de la versión anterior (un switch sobre un único
    campo "tipo" que aplicaba UN solo criterio y se detenía ahí), esta
    versión aplica como AND cada campo que venga presente en el filtro:
    extensión, texto en el nombre, tamaño, fecha e idioma pueden estar
    todos activos a la vez en la misma búsqueda. El orden (más pesados)
    se aplica al final, sobre el resultado ya filtrado.

    Retrocompatible: un filtro con un solo campo (lo que devolvía la
    versión anterior de interpretar_consulta_ia) se comporta exactamente
    igual que antes."""
    if not filtro:
        return []

    resultado = indice

    extensiones = filtro.get("extensiones")
    if not extensiones and filtro.get("tipo") == "fotos":
        # Compatibilidad con filtros antiguos donde el LLM devolvía
        # tipo="fotos" sin rellenar la lista de extensiones.
        extensiones = sorted(EXTENSIONES_FOTO)
    if extensiones:
        resultado = buscar_por_extension(resultado, extensiones)

    texto = (filtro.get("texto") or "").strip()
    if texto:
        resultado = buscar_por_nombre(resultado, texto)

    min_mb = _a_float_seguro(filtro.get("min_mb"))
    max_mb = _a_float_seguro(filtro.get("max_mb"))
    if min_mb is not None or max_mb is not None:
        resultado = buscar_por_tamano(resultado, min_mb, max_mb)

    if filtro.get("captura_pantalla"):
        resultado = buscar_capturas_pantalla(resultado)

    palabras_clave = filtro.get("palabras_clave")
    if palabras_clave:
        for palabra in palabras_clave:
            resultado = buscar_por_nombre(resultado, palabra)

    fecha_desde = _fecha_a_timestamp(filtro.get("fecha_desde"))
    fecha_hasta = _fecha_a_timestamp(filtro.get("fecha_hasta"), fin_de_dia=True)
    if fecha_desde is not None or fecha_hasta is not None:
        resultado = _filtrar_por_fecha(resultado, fecha_desde, fecha_hasta)

    idioma = filtro.get("idioma")
    if idioma:
        resultado = buscar_por_idioma(resultado, idioma)

    if filtro.get("orden") == "tamano_desc" or filtro.get("tipo") == "top_pesados":
        limite = filtro.get("limite") or _TOP_PESADOS_LIMITE_DEFAULT
        resultado = sorted(resultado, key=lambda a: a["tamano_bytes"], reverse=True)[:limite]

    return resultado


def formatear_resultado_legible(archivo: dict) -> str:
    """Fila lista para pintar en la UI: nombre, tamaño y fecha legibles."""
    tam = archivo["tamano_bytes"]
    if tam >= 1024 ** 3:
        tam_str = f"{tam / 1024**3:.2f} GB"
    elif tam >= 1024 ** 2:
        tam_str = f"{tam / 1024**2:.1f} MB"
    else:
        tam_str = f"{tam / 1024:.0f} KB"
    fecha_str = datetime.fromtimestamp(archivo["modificado"]).strftime("%Y-%m-%d %H:%M")
    return f"{archivo['nombre']} — {tam_str} — {fecha_str}"