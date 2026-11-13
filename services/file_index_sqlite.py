import os
import pickle
import re
import sqlite3
import time
from datetime import datetime

from utils.paths_utils import get_appdata_dir, normalizar_ruta

RUTA_DB = os.path.join(get_appdata_dir(), "indice_archivos.db")
RUTA_PICKLE = os.path.join(get_appdata_dir(), "indice_archivos.pkl")
TTL_SEGUNDOS = 6 * 60 * 60
MAX_ARCHIVOS_RAIZ = 120000
TIEMPO_FALLBACK = 12.0
MAX_VISITAS_FALLBACK = 60000

CARPETAS_EXCLUIDAS = {
    "$recycle.bin", "system volume information", "winsxs", "windows.old",
    "$windows.~bt", "$windows.~ws", "node_modules", ".git", "__pycache__",
    ".venv", "venv", ".idea", ".vscode", "appdata", "windows", "program files",
    "program files (x86)", "programdata", "$extend", " recovery",
}

_MAPA_ACENTOS = str.maketrans("áéíóúüñ", "aeiouun")

_VERBOS = {
    "busca", "buscame", "búscame", "buscar", "busques", "encuentra",
    "encuentrame", "encuéntrame", "encontrar", "localiza", "localizar",
    "archivo", "archivos", "fichero", "ficheros", "por", "favor", "llamado",
    "llamada", "nombre", "quiero", "necesito", "puedes", "podrias", "podrías",
    "el", "la", "los", "las", "un", "una", "unos", "unas", "mi", "mis", "me",
    "que", "se", "llama", "de", "del", "con", "en", "a", "al", "y", "o",
}

_EXTENSIONES_CONOCIDAS = {
    "exe", "pdf", "docx", "doc", "txt", "xlsx", "xls", "pptx", "ppt", "csv",
    "jpg", "jpeg", "png", "gif", "bmp", "webp", "mp4", "mkv", "avi", "mp3",
    "wav", "zip", "rar", "7z", "py", "js", "html", "css", "json", "md",
    "lnk", "iso", "dll", "bat", "cmd", "ps1", "java", "c", "cpp", "log",
}


def _norm(texto):
    t = (texto or "").lower().translate(_MAPA_ACENTOS)
    t = re.sub(r"[\s_\-.,;:()]+", " ", t)
    return t.strip()


def limpiar_consulta(consulta):
    texto = (consulta or "").strip()
    extension = None
    m = re.search(r"\.([a-z0-9]{1,8})\b", texto, re.IGNORECASE)
    if m:
        extension = m.group(1).lower()
    m2 = re.search(r"extensi[oó]n\s+([a-z0-9]{1,8})", texto, re.IGNORECASE)
    if m2:
        extension = m2.group(1).lower()
    comillas = re.findall(r"[\"']([^\"']+)[\"']", texto)
    if comillas:
        tokens = []
        for c in comillas:
            sin_ext = re.sub(r"\.[a-z0-9]{1,8}\b", " ", c, flags=re.IGNORECASE)
            if _norm(sin_ext):
                tokens.append(_norm(sin_ext))
    else:
        limpio = re.sub(r"\.[a-z0-9]{1,8}\b", " ", texto, flags=re.IGNORECASE)
        palabras = _norm(limpio).split()
        tokens = [p for p in palabras if p and p not in _VERBOS]
        if not tokens:
            tokens = [p for p in palabras if p]
    if extension is None and tokens:
        ultimo = tokens[-1]
        if ultimo in _EXTENSIONES_CONOCIDAS and len(tokens) > 1:
            extension = ultimo
            tokens = tokens[:-1]
    return {"tokens": tokens, "extension": extension,
            "frase": " ".join(tokens)}


def _conectar(db_path=None):
    ruta = db_path or RUTA_DB
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    conn = sqlite3.connect(ruta, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    _esquema(conn)
    return conn


def _esquema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS archivos ("
        "ruta TEXT PRIMARY KEY, nombre TEXT, nombre_norm TEXT, ext TEXT, "
        "tamano INTEGER, mtime REAL, raiz TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS meta ("
        "raiz TEXT PRIMARY KEY, actualizado REAL, total INTEGER)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_nombre ON archivos(nombre_norm)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_ext ON archivos(ext)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_raiz ON archivos(raiz)")
    conn.commit()


def importar_pickle(conn, ruta_pickle=None):
    ruta = ruta_pickle or RUTA_PICKLE
    if not os.path.exists(ruta):
        return 0
    try:
        with open(ruta, "rb") as f:
            datos = pickle.load(f)
    except Exception:
        return 0
    archivos = datos.get("archivos", []) if isinstance(datos, dict) else []
    filas = []
    for a in archivos:
        try:
            nombre = a.get("nombre") or os.path.basename(a["ruta"])
            filas.append((a["ruta"], nombre, _norm(nombre),
                          (a.get("extension") or "").lower().lstrip("."),
                          int(a.get("tamano_bytes") or 0),
                          float(a.get("modificado") or 0.0),
                          _raiz_de(a["ruta"])))
        except (KeyError, TypeError, ValueError):
            continue
    if filas:
        conn.executemany(
            "INSERT OR REPLACE INTO archivos VALUES (?,?,?,?,?,?,?)", filas)
        conn.commit()
    return len(filas)


def _raiz_de(ruta):
    try:
        return os.path.splitdrive(os.path.normpath(ruta))[0] + "\\"
    except Exception:
        return ""


def raices_predeterminadas():
    perfil = os.path.expanduser("~")
    candidatas = [os.path.join(perfil, c) for c in
                  ("Downloads", "Desktop", "Documents", "Pictures", "Music", "Videos")]
    return [c for c in candidatas if os.path.isdir(c)]


def reindexar_raiz(conn, raiz, max_archivos=MAX_ARCHIVOS_RAIZ, tiempo=60.0):
    raiz = os.path.normpath(raiz)
    if not os.path.isdir(raiz):
        return 0
    t0 = time.monotonic()
    filas = []
    pila = [raiz]
    visitados = 0
    while pila:
        if time.monotonic() - t0 > tiempo or visitados >= max_archivos:
            break
        actual = pila.pop()
        try:
            with os.scandir(actual) as it:
                for entrada in it:
                    try:
                        if entrada.is_dir(follow_symlinks=False):
                            if entrada.name.lower() in CARPETAS_EXCLUIDAS:
                                continue
                            st = entrada.stat(follow_symlinks=False)
                            if getattr(st, "st_file_attributes", 0) & 0x400:
                                continue
                            pila.append(entrada.path)
                        elif entrada.is_file(follow_symlinks=False):
                            st = entrada.stat(follow_symlinks=False)
                            nombre = entrada.name
                            filas.append((entrada.path, nombre, _norm(nombre),
                                          os.path.splitext(nombre)[1].lower().lstrip("."),
                                          st.st_size, st.st_mtime, raiz))
                            visitados += 1
                            if visitados >= max_archivos:
                                break
                    except (PermissionError, OSError):
                        continue
        except (PermissionError, OSError):
            continue
    with conn:
        conn.execute("DELETE FROM archivos WHERE raiz = ?", (raiz,))
        conn.executemany(
            "INSERT OR REPLACE INTO archivos VALUES (?,?,?,?,?,?,?)", filas)
        conn.execute(
            "INSERT OR REPLACE INTO meta VALUES (?,?,?)",
            (raiz, time.time(), len(filas)))
    return len(filas)


def asegurar_indice(conn, raices=None, forzar=False, ttl=TTL_SEGUNDOS):
    total = conn.execute("SELECT COUNT(*) FROM archivos").fetchone()[0]
    if total == 0:
        importar_pickle(conn)
    raices = [os.path.normpath(r) for r in (raices or raices_predeterminadas())]
    ahora = time.time()
    for raiz in raices:
        fila = conn.execute(
            "SELECT actualizado FROM meta WHERE raiz = ?", (raiz,)).fetchone()
        if forzar or fila is None or (ahora - fila["actualizado"]) > ttl:
            reindexar_raiz(conn, raiz)


def _buscar_sql(conn, parsed, limite, raiz=None):
    tokens = parsed["tokens"]
    extension = parsed["extension"]
    condiciones = []
    params = []
    for token in tokens:
        condiciones.append("nombre_norm LIKE ?")
        params.append(f"%{token}%")
    if extension:
        condiciones.append("ext = ?")
        params.append(extension)
    if raiz:
        condiciones.append("raiz = ?")
        params.append(os.path.normpath(raiz))
    where = " AND ".join(condiciones) if condiciones else "1=1"
    filas = conn.execute(
        f"SELECT * FROM archivos WHERE {where} LIMIT ?",
        (*params, max(limite * 8, 200))).fetchall()
    frase = parsed["frase"]
    candidatos = []
    for f in filas:
        nombre_norm = f["nombre_norm"]
        if frase and nombre_norm == frase:
            score = 0
        elif frase and nombre_norm.startswith(frase):
            score = 1
        else:
            score = 2
        candidatos.append((score, -f["mtime"], dict(f)))
    candidatos.sort(key=lambda x: (x[0], x[1]))
    return [c[2] for c in candidatos[:limite]], len(candidatos)


def _fallback_walk(parsed, raices, limite):
    tokens = parsed["tokens"]
    extension = parsed["extension"]
    t0 = time.monotonic()
    resultados = []
    visitas = 0
    limitada = False
    pila = list(raices)
    while pila:
        if time.monotonic() - t0 > TIEMPO_FALLBACK or visitas >= MAX_VISITAS_FALLBACK:
            limitada = True
            break
        actual = pila.pop()
        try:
            with os.scandir(actual) as it:
                for entrada in it:
                    try:
                        if entrada.is_dir(follow_symlinks=False):
                            if entrada.name.lower() not in CARPETAS_EXCLUIDAS:
                                pila.append(entrada.path)
                            continue
                        if not entrada.is_file(follow_symlinks=False):
                            continue
                        visitas += 1
                        nombre_norm = _norm(entrada.name)
                        if tokens and not all(t in nombre_norm for t in tokens):
                            continue
                        ext = os.path.splitext(entrada.name)[1].lower().lstrip(".")
                        if extension and ext != extension:
                            continue
                        st = entrada.stat(follow_symlinks=False)
                        resultados.append({
                            "ruta": entrada.path, "nombre": entrada.name,
                            "nombre_norm": nombre_norm, "ext": ext,
                            "tamano": st.st_size, "mtime": st.st_mtime,
                            "raiz": actual})
                        if len(resultados) >= limite:
                            return resultados, limitada
                    except (PermissionError, OSError):
                        continue
        except (PermissionError, OSError):
            continue
    return resultados, limitada


def buscar(consulta, limite=20, raiz=None, db_path=None, refrescar=False):
    limite = max(1, min(int(limite or 20), 100))
    parsed = limpiar_consulta(consulta)
    raiz = normalizar_ruta(raiz) if raiz else None
    if raiz and not os.path.isdir(raiz):
        return {"resultados": [], "total": 0, "limitada": False,
                "raiz": raiz, "fuente": "indice", "error": "carpeta inexistente"}
    conn = _conectar(db_path)
    try:
        raices = [raiz] if raiz else None
        asegurar_indice(conn, raices=raices, forzar=refrescar)
        resultados, total = _buscar_sql(conn, parsed, limite, raiz)
        fuente = "indice"
        limitada = False
        if not resultados:
            objetivos = [raiz] if raiz else raices_predeterminadas()
            resultados, limitada = _fallback_walk(parsed, objetivos, limite)
            total = len(resultados)
            fuente = "walk"
        return {"resultados": resultados, "total": total, "limitada": limitada,
                "raiz": raiz, "fuente": fuente, "parsed": parsed}
    finally:
        conn.close()


def buscar_exacto(nombre, carpeta=None, limite=20, db_path=None, refrescar=False):
    """Búsqueda local estricta: prioriza coincidencia exacta de nombre.

    Más exigente que la búsqueda API (que es holgada): si hay archivos cuyo
    nombre (con o sin extensión) coincide exactamente, devuelve solo esos.
    """
    objetivo = _norm(nombre)
    datos = buscar(nombre, limite=limite, raiz=carpeta, db_path=db_path,
                   refrescar=refrescar)
    resultados = datos.get("resultados", [])
    exactos = [
        r for r in resultados
        if _norm(r["nombre"]) == objetivo
        or _norm(os.path.splitext(r["nombre"])[0]) == objetivo
    ]
    if exactos:
        datos["resultados"] = exactos
        datos["total"] = len(exactos)
        datos["exacto"] = True
    else:
        datos["exacto"] = False
    return datos


def _tam(tam):
    if tam >= 1024 ** 3:
        return f"{tam / 1024 ** 3:.2f} GB"
    if tam >= 1024 ** 2:
        return f"{tam / 1024 ** 2:.1f} MB"
    return f"{tam / 1024:.0f} KB"


def formatear_reporte(consulta, datos):
    if datos.get("error") == "carpeta inexistente":
        return f"ERROR: la carpeta {datos.get('raiz')} no existe."
    resultados = datos.get("resultados", [])
    ambito = f" en {datos['raiz']}" if datos.get("raiz") else " en las carpetas indexadas"
    if not resultados:
        return (f"No encontré archivos que coincidan con «{consulta}»{ambito}. "
                f"Revisa el nombre o la carpeta, o pide refrescar el índice.")
    lineas = []
    for r in resultados:
        fecha = datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M")
        lineas.append(f"- {r['ruta']} ({_tam(r['tamano'])}, {fecha})")
    total = datos.get("total", len(resultados))
    encabezado = f"Encontré {total} archivo(s) para «{consulta}»{ambito}"
    if datos.get("limitada"):
        encabezado += " (búsqueda limitada; puede haber más)"
    if len(resultados) < total:
        encabezado += f"; mostrando {len(resultados)}"
    return encabezado + ":\n" + "\n".join(lineas)