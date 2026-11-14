"""Busca aplicaciones instaladas y las registra para abrirlas por alias."""

import os
import re
import shutil
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from model.config_manager import agregar_programa, cargar_configuracion_disco
from utils.paths_utils import normalizar_ruta

EXTENSIONES = {".exe", ".lnk", ".bat", ".cmd", ".com"}
_IGNORAR = {
    "uninstall", "unins", "desinstalar", "desinstalacion", "setup", "installer",
    "update", "updater", "actualizar", "actualizacion", "readme", "leeme",
    "license", "licencia", "changelog", "release notes", "notas de la version",
    "website", "sitio web", "help", "ayuda", "manual", "documentation",
    "documentacion", "crash", "report", "reporter", "helper",
}
_PRIORIDAD_ORIGEN = {
    "configurado": 0,
    "ruta indicada": 0,
    "menú Inicio": 1,
    "registro de Windows": 2,
    "PATH": 3,
    "Program Files": 4,
}


def _normalizar(texto):
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s.casefold())
    return " ".join(s.split())


def _alias(texto):
    return (_normalizar(texto) or "programa")[:64]


def _limpiar_ruta(texto):
    s = str(texto or "").strip().strip("\"'")
    s = s.lstrip("@")
    s = re.sub(r",\s*-?\d+$", "", s).strip().strip("\"'")
    return normalizar_ruta(s)


def _nombre_ignorado(nombre):
    norm = _normalizar(nombre)
    if not norm:
        return True
    return any(norm == item or norm.startswith(item + " ") for item in _IGNORAR)


def _puntaje(consulta, nombre):
    b, n = _normalizar(consulta), _normalizar(nombre)
    if not b or not n:
        return 0.0
    if b == n:
        return 1.0
    if n.endswith(" " + b):
        return 0.94
    if n.startswith(b + " "):
        return 0.91
    if f" {b} " in f" {n} ":
        return 0.86
    if f" {n} " in f" {b} ":
        return 0.82
    bt, nt = set(b.split()), set(n.split())
    cobertura = len(bt & nt) / max(1, len(bt))
    if cobertura:
        return min(0.8, 0.5 + 0.3 * cobertura)
    return 0.55 * SequenceMatcher(None, b, n).ratio()


def _agregar_candidato(lista, vistos, nombre, ruta, origen):
    if not nombre or not ruta:
        return
    ruta = _limpiar_ruta(ruta)
    if not ruta:
        return
    p = Path(ruta)
    if not p.is_file() or p.suffix.casefold() not in EXTENSIONES:
        return
    clave = str(p).casefold()
    if clave in vistos:
        return
    vistos.add(clave)
    sufijo = Path(nombre).suffix.casefold()
    lista.append({
        "nombre": Path(nombre).stem if sufijo in EXTENSIONES else str(nombre),
        "ruta": str(p),
        "origen": origen,
    })


def _candidatos_config(config):
    salida = []
    for nombre, ruta in (config.get("programas") or {}).items():
        if isinstance(ruta, str):
            salida.append((nombre, ruta, "configurado"))
    return salida


def _candidatos_inicio():
    salida = []
    for variable in ("APPDATA", "PROGRAMDATA"):
        base = Path(os.getenv(variable, "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if not base.is_dir():
            continue
        try:
            accesos = list(base.rglob("*.lnk"))[:2500]
        except OSError:
            continue
        for acceso in accesos:
            if not _nombre_ignorado(acceso.stem):
                salida.append((acceso.stem, str(acceso), "menú Inicio"))
    return salida


def _valor_registro(clave, nombre):
    import winreg
    try:
        return winreg.QueryValueEx(clave, nombre)[0]
    except OSError:
        return ""


def _exe_instalado(install_location, display_name):
    if not install_location:
        return ""
    base = Path(_limpiar_ruta(install_location))
    if not base.is_dir():
        return ""
    mejor, puntaje = "", -1.0
    try:
        archivos = list(base.glob("*.exe"))[:200]
    except OSError:
        return ""
    for exe in archivos:
        if _nombre_ignorado(exe.stem):
            continue
        p = _puntaje(display_name, exe.stem)
        if p > puntaje:
            mejor, puntaje = str(exe), p
    return mejor if puntaje >= 0.55 else ""


def _candidatos_registro():
    import winreg
    salida = []
    claves = (
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for hive, ruta in claves:
        try:
            raiz = winreg.OpenKey(hive, ruta)
        except OSError:
            continue
        try:
            total = winreg.QueryInfoKey(raiz)[0]
            for indice in range(min(total, 2000)):
                try:
                    subnombre = winreg.EnumKey(raiz, indice)
                    sub = winreg.OpenKey(raiz, subnombre)
                except OSError:
                    continue
                try:
                    display = str(_valor_registro(sub, "DisplayName") or "").strip()
                    if not display or _nombre_ignorado(display):
                        continue
                    icono = _limpiar_ruta(_valor_registro(sub, "DisplayIcon"))
                    ruta_exe = icono if Path(icono).suffix.casefold() in (".exe", ".com") else ""
                    if not (ruta_exe and Path(ruta_exe).is_file()):
                        ruta_exe = _exe_instalado(
                            _valor_registro(sub, "InstallLocation"), display)
                    if ruta_exe:
                        salida.append((display, ruta_exe, "registro de Windows"))
                finally:
                    sub.Close()
        finally:
            raiz.Close()
    return salida


def _candidatos_path(nombre):
    salida = []
    if not nombre:
        return salida
    for consulta in (nombre, nombre + ".exe"):
        ruta = shutil.which(consulta)
        if ruta:
            salida.append((Path(ruta).stem, ruta, "PATH"))
    for variable in ("WINDIR", "SystemRoot"):
        base = Path(os.getenv(variable, "")) / "System32"
        for sufijo in ("", ".exe"):
            ruta = base / (nombre + sufijo)
            if ruta.is_file():
                salida.append((ruta.stem, str(ruta), "PATH"))
    return salida


def _candidatos_arbol(consulta, limite_segundos=2.5):
    norm = _normalizar(consulta)
    if not norm:
        return []
    raices = [
        os.getenv("ProgramFiles", ""),
        os.getenv("ProgramFiles(x86)", ""),
        str(Path(os.getenv("LOCALAPPDATA", "")) / "Programs"),
    ]
    vistos, salida = set(), []
    limite = time.monotonic() + limite_segundos
    carpetas = 0
    ignorar_dirs = {"windowsapps", "windows defender", "common files", "node_modules",
                    "installer", "installers", "uninstall", "$recycle.bin"}
    for raiz in raices:
        if not raiz or not Path(raiz).is_dir():
            continue
        for actual, dirs, archivos in os.walk(raiz):
            if time.monotonic() >= limite or carpetas >= 2500:
                return salida
            carpetas += 1
            dirs[:] = [d for d in dirs if d.casefold() not in ignorar_dirs
                       and not d.startswith(".")]
            for archivo in archivos:
                if not archivo.casefold().endswith(".exe"):
                    continue
                p = Path(actual) / archivo
                if _nombre_ignorado(p.stem):
                    continue
                n = _normalizar(p.stem)
                if n == norm or _puntaje(consulta, p.stem) >= 0.8:
                    clave = str(p).casefold()
                    if clave not in vistos:
                        vistos.add(clave)
                        salida.append((p.stem, str(p), "Program Files"))
    return salida


def buscar_programas(nombre, limite=20, config=None):
    consulta = str(nombre or "").strip()
    if not consulta:
        return []
    config = config if config is not None else cargar_configuracion_disco()
    crudos = []
    vistos = set()
    ruta_directa = _limpiar_ruta(consulta)
    if Path(ruta_directa).is_file() and Path(ruta_directa).suffix.casefold() in EXTENSIONES:
        _agregar_candidato(crudos, vistos, Path(ruta_directa).stem,
                           ruta_directa, "ruta indicada")
    for nombre_c, ruta, origen in _candidatos_config(config):
        _agregar_candidato(crudos, vistos, nombre_c, ruta, origen)
    for nombre_c, ruta, origen in _candidatos_inicio():
        _agregar_candidato(crudos, vistos, nombre_c, ruta, origen)
    for nombre_c, ruta, origen in _candidatos_registro():
        _agregar_candidato(crudos, vistos, nombre_c, ruta, origen)
    for nombre_c, ruta, origen in _candidatos_path(consulta):
        _agregar_candidato(crudos, vistos, nombre_c, ruta, origen)
    for candidato in crudos:
        candidato["puntaje"] = _puntaje(consulta, candidato["nombre"])
    if not any(c["puntaje"] >= 0.8 for c in crudos):
        for nombre_c, ruta, origen in _candidatos_arbol(consulta):
            _agregar_candidato(crudos, vistos, nombre_c, ruta, origen)
    for candidato in crudos:
        candidato["puntaje"] = _puntaje(consulta, candidato["nombre"])
    mejores = {}
    for candidato in crudos:
        if candidato["puntaje"] < 0.45:
            continue
        clave = _normalizar(candidato["nombre"])
        actual = mejores.get(clave)
        if actual is None:
            mejores[clave] = candidato
            continue
        orden_nuevo = (candidato["puntaje"], -_PRIORIDAD_ORIGEN.get(candidato["origen"], 9))
        orden_actual = (actual["puntaje"], -_PRIORIDAD_ORIGEN.get(actual["origen"], 9))
        if orden_nuevo > orden_actual:
            mejores[clave] = candidato
    salida = sorted(
        mejores.values(),
        key=lambda c: (-c["puntaje"], _PRIORIDAD_ORIGEN.get(c["origen"], 9),
                       len(c["nombre"]), c["ruta"].casefold()),
    )
    return salida[:max(1, int(limite or 20))]


def elegir_programa(candidatos, consulta):
    if not candidatos:
        return None
    exactos = [c for c in candidatos if c["puntaje"] >= 0.999]
    if exactos:
        return exactos[0]
    mejor = candidatos[0]
    if len(candidatos) == 1:
        return mejor if mejor["puntaje"] >= 0.9 else None
    segundo = candidatos[1]
    if mejor["puntaje"] >= 0.9 and mejor["puntaje"] - segundo["puntaje"] >= 0.015:
        return mejor
    return None


def _destino_lnk(ruta):
    if Path(ruta).suffix.casefold() != ".lnk":
        return ""
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        acceso = shell.CreateShortCut(str(ruta))
        if str(acceso.Arguments or "").strip():
            return ""
        destino = _limpiar_ruta(acceso.TargetPath)
        if destino and Path(destino).is_file():
            return destino
    except Exception:
        pass
    return ""


def _formatear_candidatos(consulta, candidatos):
    if not candidatos:
        return (f"No encontré ningún programa instalado que coincida con "
                f"'{consulta}'. Prueba con el nombre exacto o indica la ruta del .exe.")
    lineas = [f"Coincidencias para '{consulta}':"]
    for i, candidato in enumerate(candidatos[:12], 1):
        lineas.append(f"{i}. {candidato['nombre']} — {candidato['ruta']} "
                      f"({candidato['origen']})")
    return "\n".join(lineas)


def _h_buscar_programa(p):
    nombre = (p.get("nombre") or p.get("programa") or p.get("consulta") or "").strip()
    if not nombre:
        return "ERROR: falta 'nombre' del programa."
    limite = p.get("limite") or 12
    candidatos = buscar_programas(nombre, limite=limite)
    return _formatear_candidatos(nombre, candidatos)


def _h_registrar_programa(p):
    nombre = (p.get("nombre") or p.get("programa") or p.get("consulta") or "").strip()
    ruta = (p.get("ruta") or "").strip()
    alias = (p.get("alias") or "").strip()
    elegido = None
    if ruta:
        ruta = _limpiar_ruta(ruta)
        if not ruta or not Path(ruta).is_file():
            return f"ERROR: no existe el ejecutable indicado: {ruta}"
        if Path(ruta).suffix.casefold() not in EXTENSIONES:
            return "ERROR: la ruta debe apuntar a un .exe, .lnk, .bat, .cmd o .com."
        nombre = nombre or Path(ruta).stem
    else:
        if not nombre:
            return "ERROR: falta 'nombre' o 'ruta' del programa."
        candidatos = buscar_programas(nombre, limite=12)
        elegido = elegir_programa(candidatos, nombre)
        if elegido is None:
            fuertes = [c for c in candidatos if c["puntaje"] >= 0.8]
            if not fuertes:
                return _formatear_candidatos(nombre, [])
            return (_formatear_candidatos(nombre, fuertes) +
                    "\nNo lo agregué para no guardar la aplicación equivocada. "
                    "Dime el nombre exacto de la lista o pásame la ruta.")
        ruta = elegido["ruta"]
        nombre = elegido["nombre"]
    destino = _destino_lnk(ruta)
    if destino:
        ruta = destino
    clave = _alias(alias or nombre)
    config = cargar_configuracion_disco()
    anterior = (config.get("programas") or {}).get(clave)
    agregar_programa(config, clave, ruta)
    if anterior and anterior == ruta:
        inicio = f"OK '{clave}' ya estaba registrado"
    elif anterior:
        inicio = f"OK actualicé '{clave}'"
    else:
        inicio = f"OK agregué '{clave}' a programas"
    return (f"{inicio}: {nombre} — {ruta}. "
            f"Ya puedes pedir «abre {clave}».")


def detectar_peticion_programa(mensaje):
    texto = str(mensaje or "").strip()
    if not texto:
        return None
    buscar = (r"(?:busca|buscar|b[uú]scame|encuentra|encontrar|encu[eé]ntrame|"
              r"localiza|localizar)")
    guardar = (r"(?:agrega|agregar|agregues|agr[eé]galo|agr[eé]gala|"
               r"agr[eé]game(?:lo|la)?|a[nñ]ade|a[nñ][aá]delo|a[nñ][aá]dela|"
               r"a[nñ]adas|a[nñ][aá]deme(?:lo|la)?|registra|registrar|registres|"
               r"reg[ií]stralo|reg[ií]strame(?:lo|la)?|guarda|guardar|guardes|"
               r"gu[aá]rdalo|incorpora|incorporar)")
    destino = (r"(?:a|en|dentro\s+de)\s+(?:mis\s+|la\s+lista\s+de\s+|mi\s+lista\s+de\s+)?"
               r"(?:programas|aplicaciones)")
    patrones_registro = (
        rf"{buscar}\s+(?:el\s+|la\s+)?(?:ejecutable|exe|acceso\s+directo|ruta)\s+"
        rf"(?:de|del|de\s+la)\s+(?P<nombre>.+?)\s+(?:y|,|;|para)\s*"
        rf"(?:que\s+)?(?:l[oa]\s+)?{guardar}(?:l[oa])?\s+{destino}",
        rf"{buscar}\s+(?P<nombre>.+?)\s+(?:y|,|;|para)\s*"
        rf"(?:que\s+)?(?:l[oa]\s+)?{guardar}(?:l[oa])?\s+{destino}",
        rf"{guardar}\s+{destino}\s+(?:el\s+|la\s+)?"
        rf"(?:programa|aplicaci[oó]n|ejecutable|app)?\s*(?P<nombre>.+)$",
        rf"{guardar}\s+(?P<nombre>.+?)\s+{destino}",
    )
    for patron in patrones_registro:
        m = re.search(patron, texto, re.IGNORECASE)
        if m:
            nombre = _limpiar_nombre_programa(m.group("nombre"))
            if nombre:
                return {"accion": "registrar", "nombre": nombre}
    patron_busqueda = (
        rf"(?:d[oó]nde\s+est[aá]|{buscar})\s+(?:el\s+|la\s+)?"
        rf"(?:ejecutable|exe|acceso\s+directo|ruta)\s+(?:de|del|de\s+la)\s+"
        rf"(?P<nombre>.+)$"
    )
    m = re.search(patron_busqueda, texto, re.IGNORECASE)
    if m:
        nombre = _limpiar_nombre_programa(m.group("nombre"))
        if nombre:
            return {"accion": "buscar", "nombre": nombre}
    return None


def _limpiar_nombre_programa(nombre):
    s = str(nombre or "").strip(" \t\r\n.,;:¡!¿?\"'")
    s = re.sub(r"^(?:el|la|los|las|un|una|unos|unas)\s+", "", s,
               flags=re.IGNORECASE)
    s = re.sub(r"^(?:programa|aplicaci[oó]n|ejecutable|exe|app|ruta|"
               r"acceso\s+directo)\s+(?:de\s+|del\s+)?", "", s,
               flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:para|por\s+favor|porfa|porfavor)\b.*$", "",
               s, flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:a|en|dentro\s+de)\s+(?:mis\s+|la\s+lista\s+de\s+)?"
               r"(?:programas|aplicaciones)\b.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:y|,|;)\s*(?:l[oa]\s+)?(?:agrega|agregar|a[nñ]ade|registra|"
               r"guarda|incorpora).*$", "", s, flags=re.IGNORECASE)
    return s.strip(" \t\r\n.,;:¡!¿?\"'")
