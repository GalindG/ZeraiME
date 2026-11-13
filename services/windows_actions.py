"""Acciones de escritorio con argumentos validados y confirmación explícita."""
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import threading
import time

from services.confirmaciones import autorizar, politica_activa
from services.run_context import comprobar
from utils.paths_utils import get_appdata_dir


ESQUEMA = (
    '{"accion": "...", "parametros": {...}}. Acciones: '
    'buscar (nombre, extension, contenido, desde AAAA-MM-DD, subcarpetas booleano); '
    'abrir (programa); preparar (programas, lista de nombres); '
    'diagnosticar (tema ram, disco, procesos, puertos, red o git); '
    'volumen (nivel 0-100, dispositivo opcional); red (adaptador, habilitar booleano); '
    'buscar_web (consulta); recordatorio (descripcion, fecha ISO 8601 local); '
    'cmd (comando literal). Usa la carpeta seleccionada para buscar, git y CMD. '
    'No incluyas explicaciones, scripts adicionales ni un segundo objeto.'
)
TEMAS = ("ram", "disco", "procesos", "puertos", "red", "git")
SALIDA_PREDETERMINADA = "Salida predeterminada"
_BLOQUEO_VOLUMEN = threading.Lock()
_CANTIDAD = r"\d+(?:[.,]\d+)?"
_PETICION_VOLUMEN = re.compile(
    rf"(sube|baja|pon|deja|ajusta|fija)\s+(?:el\s+)?volumen"
    rf"(?:\s+(?:(a|al|en)\s+)?({_CANTIDAD})\s*(?:%|puntos?)?)?[.!]?",
    re.IGNORECASE,
)


def interpretar_volumen(texto, *, solo_cantidad=False):
    """Interpreta una orden completa. Las cantidades sueltas requieren elegir Volumen."""
    texto = texto.strip()
    if solo_cantidad:
        cantidad = re.fullmatch(rf"([+-]?)({_CANTIDAD})\s*%?", texto)
        if cantidad:
            signo, numero = cantidad.groups()
            valor = float(numero.replace(",", "."))
            if valor <= 100:
                return {"delta": -valor if signo == "-" else valor} if signo else {"nivel": valor}
    orden = _PETICION_VOLUMEN.fullmatch(texto)
    if orden:
        verbo, destino, numero = orden.groups()
        if numero:
            valor = float(numero.replace(",", "."))
            if valor <= 100:
                if not destino and verbo.lower() in ("sube", "baja"):
                    return {"delta": valor if verbo.lower() == "sube" else -valor}
                return {"nivel": valor}
    if solo_cantidad or orden:
        raise ValueError("Escribe un nivel de 0 a 100 o un cambio como +10 o -10.")
    return None


def dispositivos_salida():
    import comtypes
    from pycaw.constants import DEVICE_STATE, EDataFlow
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        devices = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
        nombres = {}
        for device in devices:
            nombre = device.FriendlyName or "Salida de audio"
            if nombre in nombres:
                nombre = f"{nombre} ({len(nombres) + 1})"
            nombres[nombre] = device.id
        del devices
        return {SALIDA_PREDETERMINADA: None, **nombres}
    finally:
        comtypes.CoUninitialize()


def programas_instalados(config):
    programas = {}
    for nombre, ruta in (config.get("programas") or {}).items():
        if isinstance(ruta, str):
            path = Path(ruta)
            if path.is_file() and path.suffix.lower() in (".exe", ".lnk"):
                programas[nombre.casefold()] = (nombre, str(path.resolve()))
    for variable in ("APPDATA", "ProgramData"):
        inicio = Path(os.getenv(variable, "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if inicio.is_dir():
            for i, path in enumerate(inicio.rglob("*.lnk")):
                if i >= 500:
                    break
                programas.setdefault(path.stem.casefold(), (path.stem, str(path.resolve())))
    return programas


def validar_volumen(parametros):
    magnitudes = {"nivel", "delta"} & parametros.keys()
    if len(magnitudes) != 1 or set(parametros) - {"nivel", "delta", "dispositivo"}:
        raise ValueError("Indica un nivel o un cambio de volumen.")
    campo = magnitudes.pop()
    valor = parametros[campo]
    minimo = 0 if campo == "nivel" else -100
    if not isinstance(valor, (int, float)) or isinstance(valor, bool) or not minimo <= valor <= 100:
        raise ValueError("El valor de volumen está fuera del intervalo permitido.")
    dispositivo = parametros.get("dispositivo") or SALIDA_PREDETERMINADA
    if not isinstance(dispositivo, str):
        raise ValueError("Indica un dispositivo de salida válido.")
    identificador = None
    if dispositivo != SALIDA_PREDETERMINADA:
        dispositivos = dispositivos_salida()
        if dispositivo not in dispositivos:
            raise ValueError("El dispositivo de salida indicado no está disponible.")
        identificador = dispositivos[dispositivo]
    return {campo: valor, "dispositivo": dispositivo, "id": identificador}


def validar(propuesta, carpeta, config):
    if not isinstance(propuesta, dict) or set(propuesta) != {"accion", "parametros"}:
        raise ValueError("La propuesta debe contener acción y parámetros.")
    accion = propuesta["accion"]
    p = propuesta["parametros"]
    if not isinstance(accion, str) or not isinstance(p, dict):
        raise ValueError("Acción inválida.")
    if accion == "volumen":
        return accion, validar_volumen(p)
    base = str(Path(carpeta).resolve(strict=True))
    if not Path(base).is_dir():
        raise ValueError("Elige una carpeta de trabajo.")
    if accion == "buscar":
        if set(p) - {"nombre", "extension", "contenido", "desde", "subcarpetas"}:
            raise ValueError("Parámetros desconocidos de búsqueda.")
        texto = {}
        for campo in ("nombre", "extension", "contenido", "desde"):
            valor = p.get(campo, "")
            if not isinstance(valor, str) or len(valor) > 200:
                raise ValueError(f"Filtro inválido: {campo}")
            texto[campo] = valor.strip()
        if texto["desde"]:
            date.fromisoformat(texto["desde"])
        if not any(texto.values()):
            raise ValueError("Indica al menos un filtro de búsqueda.")
        sub = p.get("subcarpetas", True)
        if not isinstance(sub, bool):
            raise ValueError("subcarpetas debe ser booleano.")
        return accion, {**texto, "carpeta": base, "subcarpetas": sub}
    if accion in ("abrir", "preparar"):
        catalogo = programas_instalados(config)
        nombres = [p.get("programa")] if accion == "abrir" else p.get("programas")
        if not isinstance(nombres, list) or not 1 <= len(nombres) <= 8:
            raise ValueError("Elige hasta ocho programas instalados.")
        apps = []
        for nombre in nombres:
            if not isinstance(nombre, str) or nombre.casefold() not in catalogo:
                raise ValueError(f"No encontré un programa instalado llamado {nombre!r}.")
            apps.append(catalogo[nombre.casefold()])
        return accion, {"programas": apps, "carpeta": base if accion == "preparar" else ""}
    if accion == "abrir_carpeta":
        return accion, {"carpeta": base}
    if accion == "diagnosticar" and p.get("tema") in TEMAS:
        return accion, {"tema": p["tema"], "carpeta": base}
    if accion == "red":
        nombre, habilitar = p.get("adaptador"), p.get("habilitar")
        if isinstance(nombre, str) and re.fullmatch(r"[\w .()-]{1,80}", nombre) and isinstance(habilitar, bool):
            return accion, {"adaptador": nombre, "habilitar": habilitar}
    if accion == "cmd":
        comando = p.get("comando")
        if isinstance(comando, str) and comando.strip() and len(comando) <= 3000 and "\x00" not in comando:
            return accion, {"comando": comando.strip(), "carpeta": base}
    if accion == "buscar_web":
        consulta = p.get("consulta")
        if isinstance(consulta, str) and 1 <= len(consulta.strip()) <= 500:
            return accion, {"consulta": consulta.strip()}
    if accion == "recordatorio":
        descripcion, fecha = p.get("descripcion"), p.get("fecha")
        if isinstance(descripcion, str) and descripcion.strip() and isinstance(fecha, str):
            momento = datetime.fromisoformat(fecha)
            if momento.timestamp() <= time.time():
                raise ValueError("La fecha del recordatorio debe estar en el futuro.")
            return accion, {"descripcion": descripcion.strip()[:300], "fecha": momento.isoformat()}
    raise ValueError("La acción o sus parámetros no son válidos.")


def _buscar(p):
    base = Path(p["carpeta"])
    limite = time.monotonic() + 20
    resultados, total = [], 0
    for actual, carpetas, archivos in os.walk(base, followlinks=False):
        comprobar()
        carpetas[:] = [d for d in carpetas if p["subcarpetas"]
                       and not (Path(actual) / d).is_symlink() and not (Path(actual) / d).is_junction()]
        for archivo in archivos:
            comprobar()
            total += 1
            if total > 25000 or time.monotonic() >= limite or len(resultados) >= 100:
                return {"archivos": resultados, "explorados": total, "limitada": True}
            ruta = Path(actual) / archivo
            if ruta.is_symlink() or p["nombre"].casefold() not in archivo.casefold():
                continue
            if p["extension"] and ruta.suffix.lower().lstrip(".") != p["extension"].lower().lstrip("."):
                continue
            try:
                st = ruta.stat()
                if p["desde"] and date.fromtimestamp(st.st_mtime) < date.fromisoformat(p["desde"]):
                    continue
                if p["contenido"]:
                    if st.st_size > 512 * 1024:
                        continue
                    with ruta.open(encoding="utf-8-sig", errors="replace") as stream:
                        if p["contenido"].casefold() not in stream.read(512 * 1024).casefold():
                            continue
            except OSError:
                continue
            resultados.append(str(ruta))
    return {"archivos": resultados, "explorados": total, "limitada": False}


def _estado_red():
    return Path(get_appdata_dir()) / "estado_red.json"


def red_para_restaurar():
    try:
        datos = json.loads(_estado_red().read_text(encoding="utf-8-sig"))
        return {"accion": "red", "parametros": {
            "adaptador": datos["adaptador"], "habilitar": datos["habilitar"]}}
    except (OSError, ValueError, KeyError):
        return None


def _cambiar_red(p):
    from services.tools.ejecutar import ejecutar_sync
    ruta = str(_estado_red()).replace("'", "''")
    nombre = p["adaptador"].replace("'", "''")
    habilitar = p["habilitar"]
    accion = "Enable-NetAdapter" if habilitar else "Disable-NetAdapter"
    condicion = "$true" if habilitar else "$false"
    copia = "" if habilitar else (
        "if ($a.Status -ne 'Disabled') { "
        "@{adaptador=$a.Name;habilitar=$true} | ConvertTo-Json | "
        f"Set-Content -Encoding UTF8 -LiteralPath '{ruta}'; }}\n")
    comando = (
        f"$a = Get-NetAdapter -Name '{nombre}' -ErrorAction Stop\n"
        + copia
        + f"$a | {accion} -Confirm:$false -ErrorAction Stop\n"
        + "$actual = Get-NetAdapter -Name $a.Name -ErrorAction Stop\n"
        + f"if (($actual.Status -ne 'Disabled') -ne {condicion}) {{ throw 'El adaptador no cambió de estado' }}\n"
        + "$actual | Select-Object Name, Status | ConvertTo-Json\n")
    resultado = ejecutar_sync(comando, ".", timeout=30)
    if not resultado.get("ok") and re.search(
            r"access (?:is )?denied|acceso denegado|0x80070005|requires elevation",
            str(resultado), re.IGNORECASE):
        resultado["error"] = ("Windows requiere permisos de administrador para este adaptador. "
                              "Abre ZeraiME como administrador y confirma el diálogo de Windows.")
    return resultado


def ejecutar(accion, p):
    """Ejecuta solo un plan validado por la UI o el catálogo local."""
    if not politica_activa():
        raise PermissionError("Hace falta una confirmación del usuario.")
    if accion in ("cmd", "red") or (accion == "diagnosticar" and p["tema"] == "git"):
        from services.tools.ejecutar import comando_denegado, ejecutar_sync
        if accion == "red":
            resultado = _cambiar_red(p)
        else:
            cmd = p["comando"] if accion == "cmd" else "git status --short --branch"
            if comando_denegado(cmd, "."):
                raise ValueError("El comando está bloqueado por la política del ejecutor.")
            resultado = ejecutar_sync(cmd, ".", timeout=60,
                                      interprete="cmd" if accion == "cmd" else "powershell")
        return resultado
    if not autorizar(accion, p, obligatoria=True):
        raise PermissionError("El usuario canceló la acción.")
    if accion == "buscar":
        return _buscar(p)
    if accion == "buscar_web":
        from services.tools.catalogo import _h_buscar_web
        return _h_buscar_web(p)
    if accion == "recordatorio":
        from model.task_manager import agregar_tarea
        agregar_tarea(p["descripcion"], datetime.fromisoformat(p["fecha"]).timestamp())
        return {"recordatorio": p["descripcion"], "fecha": p["fecha"]}
    if accion in ("abrir", "preparar", "abrir_carpeta"):
        abiertos = []
        for nombre, ruta in p.get("programas", []):
            comprobar()
            os.startfile(ruta)
            abiertos.append(nombre)
        if p.get("carpeta"):
            comprobar()
            os.startfile(p["carpeta"])
            abiertos.append(p["carpeta"])
        return {"solicitudes_enviadas": abiertos}
    if accion == "volumen":
        from utils.system_tools import _obtener_volumen_actual, _set_volumen_absoluto
        dispositivo = p.get("id")
        with _BLOQUEO_VOLUMEN:
            comprobar()
            nivel = p.get("nivel")
            if nivel is None:
                actual = _obtener_volumen_actual(dispositivo)
                if actual is None:
                    raise RuntimeError("Windows no pudo leer el volumen actual.")
                nivel = max(0, min(100, actual * 100 + p["delta"]))
            comprobar()
            if not _set_volumen_absoluto(nivel / 100, dispositivo):
                raise RuntimeError("Windows no pudo cambiar el volumen del dispositivo seleccionado.")
            resultado = _obtener_volumen_actual(dispositivo)
        return {"volumen": resultado, "dispositivo": p["dispositivo"]}
    if accion == "diagnosticar":
        import psutil
        tema = p["tema"]
        if tema == "ram":
            return psutil.virtual_memory()._asdict()
        if tema == "disco":
            return psutil.disk_usage(p["carpeta"])._asdict()
        if tema == "procesos":
            return [proc.info for proc in psutil.process_iter(["pid", "name", "status"])][:100]
        if tema == "puertos":
            return [{"pid": c.pid, "local": list(c.laddr)} for c in psutil.net_connections(kind="inet")
                    if c.status == psutil.CONN_LISTEN][:100]
        if tema == "red":
            return {nombre: datos._asdict() for nombre, datos in psutil.net_if_stats().items()}
    raise ValueError("Acción sin ejecutor.")
