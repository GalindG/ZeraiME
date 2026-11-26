"""Control total del equipo para el chat API (Etapa A).

Handlers que REUTILIZAN windows_actions / system_tools / orden_carpetas /
openpyxl. Se registran en catalogo.registrar_catalogo y quedan disponibles
para function-calling nativo. Las acciones destructivas piden confirmación
con services.confirmaciones.autorizar; el resto se auto-aprueba.
"""

import json
import os
import re

from utils.paths_utils import normalizar_ruta, ruta_peligrosa


# ----------------------------------------------------------------- volumen

def _parsear_volumen_texto(texto, actual):
    t = (texto or "").lower().strip()
    if not t:
        return None
    if any(w in t for w in ("maximo", "máximo", "al tope", "al 100", "todo el volumen")):
        return {"nivel": 100}
    if any(w in t for w in ("desmutea", "desmuta", "quita el mute", "activa el sonido",
                            "reactiva el sonido", "quita el silencio")):
        return {"mute": False}
    if any(w in t for w in ("silencia", "silencio", "mute", "sin sonido", "quita el sonido")):
        return {"mute": True}
    if re.search(r"\b(minimo|mínimo|cero)\b", t):
        return {"nivel": 0}
    m = re.search(r"(\d+(?:[.,]\d+)?)", t)
    num = float(m.group(1).replace(",", ".")) if m else None
    sube = any(w in t for w in ("sube", "subir", "aumenta", "aumentar", "mas", "más"))
    baja = any(w in t for w in ("baja", "bajar", "disminuye", "disminuir", "quita", "menos"))
    if num is None and any(w in t for w in ("un poquito", "un poco", "algo", "levemente")):
        return {"delta": 10 if sube or not baja else -10}
    if num is not None:
        if sube:
            return {"delta": num}
        if baja:
            return {"delta": -num}
        return {"nivel": num}
    if sube:
        return {"delta": 10}
    if baja:
        return {"delta": -10}
    return None


def _h_volumen(p):
    from utils import system_tools as st
    dispositivo = p.get("dispositivo")
    id_disp = None
    if dispositivo and dispositivo != "Salida predeterminada":
        from services.windows_actions import dispositivos_salida
        disponibles = dispositivos_salida()
        if dispositivo not in disponibles:
            return f"ERROR: el dispositivo '{dispositivo}' no está disponible."
        id_disp = disponibles[dispositivo]
    actual = st._obtener_volumen_actual(id_disp)
    if p.get("silenciar") is not None:
        objetivo = {"mute": bool(p["silenciar"])}
    elif p.get("nivel") is not None:
        objetivo = {"nivel": float(p["nivel"])}
    elif p.get("delta") is not None:
        objetivo = {"delta": float(p["delta"])}
    else:
        objetivo = _parsear_volumen_texto(p.get("texto") or p.get("orden") or "", actual)
    if objetivo is None:
        if actual is None:
            return "No pude leer el volumen actual."
        return f"Volumen actual: {round(actual * 100)}%."
    if "mute" in objetivo:
        ok = st._set_mute(objetivo["mute"])
        if not ok:
            return "ERROR: no pude cambiar el silencio."
        return "OK sonido silenciado." if objetivo["mute"] else "OK sonido reactivado."
    if "nivel" in objetivo:
        nivel = max(0, min(100, objetivo["nivel"]))
    else:
        if actual is None:
            return "ERROR: no pude leer el volumen actual para aplicar el cambio."
        nivel = max(0, min(100, actual * 100 + objetivo["delta"]))
    if not st._set_volumen_absoluto(nivel / 100, id_disp):
        return "ERROR: Windows no pudo cambiar el volumen."
    antes = f" (antes {round(actual * 100)}%)" if actual is not None else ""
    return f"OK volumen en {round(nivel)}%{antes}."


# ----------------------------------------------------------------- abrir

def _h_abrir_carpeta(p):
    ruta = normalizar_ruta(p.get("ruta") or p.get("carpeta") or "")
    if not ruta:
        return "ERROR: falta 'ruta' de la carpeta."
    if not os.path.isdir(ruta):
        return f"ERROR: no existe la carpeta {ruta}."
    if ruta_peligrosa(ruta):
        from services.confirmaciones import autorizar
        if not autorizar("abrir_carpeta", {"ruta": ruta}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó abrir esa carpeta del sistema."
    os.startfile(ruta)
    return f"OK abrí la carpeta {ruta}."


def _h_abrir_programa(p):
    import difflib
    from model.config_manager import cargar_configuracion
    from services.windows_actions import programas_instalados
    nombre = (p.get("nombre") or p.get("programa") or "").strip()
    if not nombre:
        return "ERROR: falta 'nombre' del programa."
    catalogo = programas_instalados(cargar_configuracion())
    clave = nombre.casefold()
    elegido = None
    if clave in catalogo:
        elegido = catalogo[clave]
    else:
        cercanos = difflib.get_close_matches(clave, list(catalogo.keys()), n=1, cutoff=0.6)
        if cercanos:
            elegido = catalogo[cercanos[0]]
    if elegido is None:
        return (f"ERROR: no encontré un programa instalado llamado '{nombre}'. "
                f"Indica la ruta exacta del .exe o usa 'abrir'.")
    nom, ruta = elegido
    os.startfile(ruta)
    return f"OK abrí {nom}."


def _h_abrir(p):
    from pathlib import Path
    from urllib.parse import urlsplit
    from urllib.request import url2pathname
    import webbrowser

    from services.tools.archivos import TextoArchivo, error
    from utils.workspace import resolver_seguro

    estricto = bool(p.get("ruta_o_url"))
    objetivo = (p.get("ruta_o_url") or p.get("ruta") or p.get("url") or
                p.get("nombre") or p.get("programa") or "").strip()
    if not objetivo:
        return error("ruta_faltante", "Indica la ruta o URL que quieres abrir.")
    partes = urlsplit(objetivo)
    if partes.scheme in ("http", "https") or objetivo.startswith("www."):
        url = objetivo if partes.scheme else "https://" + objetivo
        if not webbrowser.open(url):
            return error("apertura_fallida", f"No se pudo abrir {url}.")
        return TextoArchivo(f"OK abrí {url} en el navegador.", {"ok": True, "url": url})
    archivo_url = partes.scheme == "file"
    if archivo_url and partes.netloc not in ("", "localhost"):
        return error("ruta_no_permitida", "La URL del archivo debe ser local.")
    if objetivo.startswith("ms-settings:") and not estricto:
        os.startfile(objetivo)
        return f"OK abrí {objetivo}."
    ruta_solicitada = url2pathname(partes.path) if archivo_url else objetivo
    ruta, _ = resolver_seguro(ruta_solicitada, permitir_raices=True)
    if ruta and Path(ruta).exists():
        if archivo_url:
            if not webbrowser.open(Path(ruta).as_uri()):
                return error("apertura_fallida", f"No se pudo abrir {ruta}.")
        else:
            os.startfile(ruta)
        return TextoArchivo(f"OK abrí {ruta}.", {"ok": True, "ruta": ruta})
    if estricto or archivo_url:
        return error("ruta_no_permitida", "La ruta no existe o sale de las raíces permitidas.")
    ruta_legacy = normalizar_ruta(objetivo)
    if os.path.exists(ruta_legacy):
        from services.confirmaciones import autorizar
        if not autorizar("abrir", {"ruta": ruta_legacy}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó abrir esa ruta externa."
        os.startfile(ruta_legacy)
        return TextoArchivo(f"OK abrí {ruta_legacy}.", {"ok": True, "ruta": ruta_legacy})
    return _h_abrir_programa({"nombre": objetivo})


def _h_red(p):
    accion = (p.get("accion") or "estado").strip().lower()
    if accion in ("config", "configuracion", "abrir", "wifi", "network"):
        os.startfile("ms-settings:network")
        return "OK abrí la configuración de Red e Internet."
    if accion == "estado":
        import psutil
        stats = psutil.net_if_stats()
        if not stats:
            return "No detecté adaptadores de red."
        lineas = [f"- {nombre}: {'activo' if st.isup else 'inactivo'}"
                  for nombre, st in stats.items()]
        return "Adaptadores de red:\n" + "\n".join(lineas)
    if accion in ("conectar", "habilitar", "desconectar", "deshabilitar", "adaptador"):
        adaptador = p.get("adaptador") or p.get("nombre")
        if not adaptador:
            return "ERROR: falta 'adaptador' (usa accion: estado para verlos)."
        habilitar = accion in ("conectar", "habilitar")
        if p.get("habilitar") is not None:
            habilitar = bool(p["habilitar"])
        from services.confirmaciones import autorizar
        if not autorizar("red", {"adaptador": adaptador, "habilitar": habilitar},
                         obligatoria=True):
            return "CANCELADO: el usuario no autorizó cambiar el adaptador."
        from services.windows_actions import _cambiar_red
        r = _cambiar_red({"adaptador": adaptador, "habilitar": habilitar})
        if r.get("ok"):
            estado = "habilitado" if habilitar else "deshabilitado"
            return f"OK adaptador {adaptador} {estado}."
        return f"ERROR: {r.get('error')}"
    return f"ERROR: acción de red desconocida '{accion}'."


# ----------------------------------------------------------------- diagnosticar

def _h_diagnosticar(p):
    import psutil
    tema = (p.get("tema") or "ram").strip().lower()
    if tema == "ram":
        vm = psutil.virtual_memory()
        return (f"RAM: {vm.used // 2**20} MB de {vm.total // 2**20} MB "
                f"({vm.percent}%), disponible {vm.available // 2**20} MB.")
    if tema == "disco":
        du = psutil.disk_usage(os.path.abspath(os.sep))
        return (f"Disco: {du.used // 2**30} GB de {du.total // 2**30} GB "
                f"({du.percent}%), libre {du.free // 2**30} GB.")
    if tema == "procesos":
        filas = []
        for proc in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                info = proc.info
                mem = (info.get("memory_info").rss // 2**20) if info.get("memory_info") else 0
                filas.append((mem, info.get("pid"), info.get("name")))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        filas.sort(reverse=True)
        return "Top procesos por RAM:\n" + "\n".join(
            f"{pid:>7} | {mem:>6} MB | {nom}" for mem, pid, nom in filas[:25])
    if tema == "puertos":
        conex = [c for c in psutil.net_connections(kind="inet")
                 if c.status == psutil.CONN_LISTEN][:50]
        return "Puertos en escucha:\n" + "\n".join(
            f"PID {c.pid}: {c.laddr.ip}:{c.laddr.port}" for c in conex)
    if tema == "red":
        stats = psutil.net_if_stats()
        return "Red:\n" + "\n".join(
            f"- {n}: {'activo' if s.isup else 'inactivo'}" for n, s in stats.items())
    return f"ERROR: tema desconocido '{tema}' (ram, disco, procesos, puertos, red)."


# ----------------------------------------------------------------- recordatorio

def _h_recordatorio(p):
    from datetime import datetime
    import time
    from model.task_manager import agregar_tarea
    descripcion = (p.get("descripcion") or "").strip()
    if not descripcion:
        return "ERROR: falta 'descripcion'."
    fecha = p.get("fecha")
    if fecha:
        try:
            ts = datetime.fromisoformat(str(fecha)).timestamp()
        except ValueError:
            return "ERROR: 'fecha' debe ser ISO 8601 (AAAA-MM-DDTHH:MM)."
    else:
        ts = time.time() + 3600
    if ts <= time.time():
        return "ERROR: la fecha del recordatorio debe estar en el futuro."
    agregar_tarea(descripcion[:300], ts)
    return f"OK recordatorio creado: {descripcion[:300]}."


# ----------------------------------------------------------------- excel

def _parsear_datos(datos):
    if datos is None:
        return []
    if isinstance(datos, str):
        try:
            datos = json.loads(datos)
        except (ValueError, TypeError):
            return [[linea] for linea in datos.splitlines() if linea.strip()]
    if isinstance(datos, dict):
        datos = datos.get("filas") or datos.get("rows") or []
    if not isinstance(datos, (list, tuple)):
        return []
    filas = []
    for fila in datos:
        if isinstance(fila, (list, tuple)):
            filas.append(list(fila))
        else:
            filas.append([fila])
    return filas


def _h_excel(p):
    import openpyxl
    accion = (p.get("accion") or "leer").strip().lower()
    ruta = normalizar_ruta(p.get("ruta") or p.get("nombre") or "")
    if not ruta:
        return "ERROR: falta 'ruta' del archivo .xlsx."
    if not ruta.lower().endswith((".xlsx", ".xlsm")):
        ruta += ".xlsx"
    hoja = p.get("hoja")
    if accion == "crear":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = (hoja or "Hoja1")[:31]
        for fila in _parsear_datos(p.get("datos")):
            ws.append(fila)
        wb.save(ruta)
        return f"OK creé {ruta} ({ws.max_row} filas)."
    if not os.path.exists(ruta):
        return f"ERROR: no existe {ruta}."
    if accion == "hojas":
        wb = openpyxl.load_workbook(ruta, read_only=True)
        nombres = wb.sheetnames
        wb.close()
        return "Hojas: " + ", ".join(nombres)
    if accion == "leer":
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        ws = wb[hoja] if hoja in wb.sheetnames else wb.active
        titulo = ws.title
        filas = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= 200:
                break
            filas.append(" | ".join("" if c is None else str(c) for c in row))
        wb.close()
        return f"{ruta} [{titulo}]:\n" + "\n".join(filas)
    if accion in ("modificar", "editar"):
        from services.confirmaciones import autorizar
        if not autorizar("excel", {"ruta": ruta, "accion": accion}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó modificar el Excel."
        wb = openpyxl.load_workbook(ruta)
        ws = wb[hoja] if hoja in wb.sheetnames else wb.active
        celda = p.get("celda")
        if celda:
            ws[celda] = p.get("valor")
        else:
            for fila in _parsear_datos(p.get("datos")):
                ws.append(fila)
        wb.save(ruta)
        wb.close()
        return f"OK modifiqué {ruta}."
    return f"ERROR: acción de excel desconocida '{accion}' (crear, leer, modificar, hojas)."


# ----------------------------------------------------------------- organizar

def _h_organizar_archivos(p):
    from services import orden_carpetas
    from services.confirmaciones import autorizar
    from utils.paths_utils import carpeta_datos
    accion = (p.get("accion") or "organizar").strip().lower()
    diarios = carpeta_datos("operaciones_carpetas")
    if accion == "deshacer":
        objetivo = p.get("diario")
        if objetivo:
            ruta = os.path.join(diarios, objetivo)
            if not os.path.exists(ruta):
                return f"ERROR: no existe el diario {objetivo}."
            datos = orden_carpetas.resolver_diario(ruta, deshacer=True)
            return f"OK deshecha la organización ({datos['estado']})."
        pendientes = list(orden_carpetas.recuperables(diarios))
        if not pendientes:
            return "No hay organizaciones pendientes de deshacer."
        ruta, _ = pendientes[-1]
        datos = orden_carpetas.resolver_diario(ruta, deshacer=True)
        return f"OK deshecha la última organización ({datos['estado']})."
    carpeta = normalizar_ruta(p.get("carpeta") or p.get("ruta") or "")
    if not carpeta:
        return "ERROR: falta 'carpeta' a organizar."
    if not os.path.isdir(carpeta):
        return f"ERROR: no existe la carpeta {carpeta}."
    if ruta_peligrosa(carpeta):
        if not autorizar("organizar_archivos", {"carpeta": carpeta}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó organizar esa carpeta del sistema."
    reglas = p.get("reglas")
    if isinstance(reglas, str):
        try:
            reglas = json.loads(reglas)
        except (ValueError, TypeError):
            return "ERROR: 'reglas' debe ser JSON válido."
    if not reglas:
        reglas = [{"extensiones": [], "contiene": "", "destino": "{tipo}"}]
    try:
        base, foto = orden_carpetas.inventario(carpeta, recursivo=bool(p.get("recursivo")))
        cambios, conflictos = orden_carpetas.previsualizar(base, foto, reglas)
    except ValueError as e:
        return f"ERROR: {e}"
    if not cambios:
        extra = f" ({len(conflictos)} conflictos de destino ocupado)" if conflictos else ""
        return f"No hay archivos que mover con esas reglas{extra}."
    if not autorizar("organizar_archivos",
                     {"carpeta": carpeta, "movimientos": len(cambios)}, obligatoria=True):
        return "CANCELADO: el usuario no autorizó la organización."
    ruta_diario, datos = orden_carpetas.aplicar(base, foto, cambios, diarios)
    movidos = sum(1 for m in datos["movimientos"] if m["estado"] == "movido")
    return (f"OK organicé {movidos} archivos en {carpeta}. "
            f"Diario: {os.path.basename(ruta_diario)} (deshacer disponible).")


# ----------------------------------------------------------------- control_sistema

_MS_SETTINGS = {
    "wifi": "ms-settings:network-wifi",
    "red": "ms-settings:network",
    "bluetooth": "ms-settings:bluetooth",
    "bateria": "ms-settings:batterysaver",
    "energia": "ms-settings:powersleep",
    "activacion": "ms-settings:activation",
    "windowsupdate": "ms-settings:windowsupdate",
    "actualizacion": "ms-settings:windowsupdate",
    "pantalla": "ms-settings:display",
    "fondo": "ms-settings:personalization-background",
    "apps": "ms-settings:appsfeatures",
    "aplicaciones": "ms-settings:appsfeatures",
    "modo_avion": "ms-settings:network-airplanemode",
    "sonido": "ms-settings:sound",
    "dispositivos": "ms-settings:devices",
    "fecha": "ms-settings:dateandtime",
    "hora": "ms-settings:dateandtime",
    "idioma": "ms-settings:regionlanguage",
    "privacidad": "ms-settings:privacy",
    "cuentas": "ms-settings:accounts",
    "almacenamiento": "ms-settings:storagesense",
}

_ENERGIA = {
    "apagar": "shutdown /s /t 0",
    "reiniciar": "shutdown /r /t 0",
    "hibernar": "shutdown /h",
    "suspender": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
}


def _h_control_sistema(p):
    accion = (p.get("accion") or "").strip().lower()
    if not accion:
        return ("ERROR: falta 'accion'. Opciones: " + ", ".join(sorted(_MS_SETTINGS))
                + ", taskmgr, captura, info, procesos, brillo, "
                + ", ".join(_ENERGIA) + ", bloquear, vaciar_papelera.")
    if accion in _MS_SETTINGS:
        os.startfile(_MS_SETTINGS[accion])
        return f"OK abrí la configuración de {accion}."
    if accion == "taskmgr":
        os.system("taskmgr")
        return "OK abrí el Administrador de tareas."
    if accion == "info":
        from services.tools.catalogo import _h_info_sistema
        return _h_info_sistema(p)
    if accion == "procesos":
        from services.tools.catalogo import _h_procesos
        return _h_procesos(p)
    if accion == "captura":
        try:
            import time
            import pyautogui
            from utils.paths_utils import get_appdata_dir
            ruta = os.path.join(get_appdata_dir(), f"Captura_{int(time.time())}.png")
            pyautogui.screenshot(ruta)
            return f"OK captura guardada en {ruta}."
        except ImportError:
            return "ERROR: falta pyautogui para capturar la pantalla."
    if accion == "brillo":
        from services.confirmaciones import autorizar
        nivel = p.get("nivel")
        if nivel is None:
            return "ERROR: falta 'nivel' de brillo (0-100)."
        nivel = max(0, min(100, int(nivel)))
        if not autorizar("control_sistema", {"accion": "brillo", "nivel": nivel},
                         obligatoria=True):
            return "CANCELADO: el usuario no autorizó cambiar el brillo."
        from services.tools.ejecutar import ejecutar_sync
        cmd = ("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
               f".WmiSetBrightness(1, {nivel})")
        r = ejecutar_sync(cmd, ".", timeout=20)
        return f"OK brillo ajustado a {nivel}%." if r.get("ok") else f"ERROR: {r.get('error')}"
    if accion in _ENERGIA:
        from services.confirmaciones import autorizar
        if not autorizar("control_sistema", {"accion": accion}, obligatoria=True):
            return f"CANCELADO: el usuario no autorizó {accion} el equipo."
        import subprocess
        subprocess.Popen(_ENERGIA[accion], shell=True)
        return f"OK orden de {accion} enviada al sistema."
    if accion == "bloquear":
        from services.confirmaciones import autorizar
        if not autorizar("control_sistema", {"accion": "bloquear"}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó bloquear la sesión."
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return "OK sesión bloqueada."
    if accion == "vaciar_papelera":
        from services.confirmaciones import autorizar
        if not autorizar("control_sistema", {"accion": "vaciar_papelera"}, obligatoria=True):
            return "CANCELADO: el usuario no autorizó vaciar la papelera."
        os.system("powershell.exe -NoProfile -Command Clear-RecycleBin -Force")
        return "OK papelera de reciclaje vaciada."
    return f"ERROR: acción desconocida '{accion}'."


# ----------------------------------------------------------------- investigar

def _h_investigar(p):
    consulta = (p.get("consulta") or p.get("objetivo") or "").strip()
    if not consulta:
        return "ERROR: falta 'consulta' (qué investigar)."
    try:
        from services.investigacion import investigar
        return investigar(consulta, profundidad=p.get("profundidad") or "completa")
    except ImportError:
        from services.tools.catalogo import _h_buscar_web
        return _h_buscar_web({"consulta": consulta})


# ----------------------------------------------------------------- buscar archivo

def _h_buscar_archivo(p):
    from services import file_index_sqlite as fis
    consulta = (p.get("consulta") or p.get("nombre") or "").strip()
    if not consulta:
        return "ERROR: falta 'consulta' (nombre del archivo a buscar)."
    raiz = p.get("carpeta") or p.get("ruta") or ""
    try:
        limite = int(p.get("limite") or 20)
    except (TypeError, ValueError):
        limite = 20
    datos = fis.buscar(consulta, limite=limite, raiz=raiz or None,
                       refrescar=bool(p.get("refrescar")))
    return fis.formatear_reporte(consulta, datos)