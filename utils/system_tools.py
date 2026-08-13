import gc
import os
import re
import shutil
import subprocess
import time
import webbrowser
import requests
from langchain.tools import tool
from model.config_manager import cargar_configuracion


_CACHE_UBICACION: dict = {}
_CACHE_UBICACION_TIMESTAMP: float = 0.0
CACHE_UBICACION_SEGUNDOS = 6 * 60 * 60       # 6 horas si hubo éxito
CACHE_UBICACION_FALLO_SEGUNDOS = 5 * 60      # 5 min si falló -- reintenta, pero no en cada mensaje

@tool
def abrir_programa(nombre: str) -> str:
    """Abre un programa por su alias."""
    config = cargar_configuracion()
    programas = config.get("programas", {})
    path = programas.get(nombre.lower())

    if not path:
        return f"No tengo configurado el programa '{nombre}' en mis ajustes."
    if not os.path.exists(path):
        return f"La ruta configurada para '{nombre}' no existe in el disco: {path}"

    try:
        subprocess.Popen([path])
        return f"He ejecutado {nombre} correctamente."
    except Exception as e:
        return f"Error al intentar abrir {nombre}: {str(e)}"

# ==========================================================
# BATERÍA (psutil) — bypass instantáneo, mismo patrón que "hora"
# ==========================================================
def leer_bateria() -> str:
    try:
        import psutil
    except ImportError:
        return "No pude leer la batería porque falta instalar 'psutil' (pip install psutil)."

    try:
        bateria = psutil.sensors_battery()
    except Exception as e:
        return f"No pude leer el estado de la batería: {str(e)}"

    if bateria is None:
        return "Este equipo no reporta batería (probablemente es un equipo de escritorio conectado siempre a la corriente)."

    porcentaje = int(round(bateria.percent))
    conectado = bool(bateria.power_plugged)
    estado_txt = "conectado a la corriente" if conectado else "desconectado de la corriente, funcionando con batería"

    comentario = ""
    if not conectado and porcentaje <= 20:
        comentario = " Es un nivel bajo, sería buena idea conectar el cargador."
    elif conectado and porcentaje >= 100:
        comentario = " Ya está completamente cargada."

    return f"La batería está al {porcentaje}% y está {estado_txt}.{comentario}"

# ==========================================================
# PRIORIDAD DE PROCESO (Windows) — evita que Edge/otros procesos le
# roben CPU a Ollama durante la generación. Sube la prioridad de
# CUALQUIER proceso cuyo nombre contenga "ollama" (server + runner).
# No mueve RAM ni la reserva, solo scheduling de CPU.
# ==========================================================
def elevar_prioridad_ollama(intentos: int = 5, espera_segundos: float = 1.0) -> str:
    """Debe llamarse DESPUÉS de que el modelo ya esté cargado. Reintenta
    porque el proceso 'runner' de Ollama puede tardar en aparecer. Reporta
    por separado 'encontrado' vs 'modificado con éxito' -- antes esta
    función confundía 'no tengo permiso para cambiarle la prioridad' con
    'el proceso no existe', lo cual ocultaba el problema real."""
    try:
        import psutil
    except ImportError:
        return "No pude subir la prioridad de Ollama: falta 'psutil' (pip install psutil)."

    for intento in range(intentos):
        vistos = 0
        modificados = 0
        ultimo_error = ""

        for proceso in psutil.process_iter(['pid', 'name']):
            try:
                nombre = (proceso.info.get('name') or '').lower()
                if 'llama' in nombre:
                    vistos += 1
                    proceso.nice(psutil.HIGH_PRIORITY_CLASS)
                    modificados += 1
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied as e:
                ultimo_error = f"AccessDenied en PID {proceso.pid}"
                continue
            except Exception as e:
                ultimo_error = f"{type(e).__name__}: {e}"
                continue

        if modificados > 0:
            return f"Prioridad alta aplicada a {modificados} proceso(s) de Ollama (intento {intento + 1}/{intentos})."
        if vistos > 0:
            return (f"Encontré {vistos} proceso(s) de Ollama pero NO pude cambiarles la prioridad "
                    f"(sin permisos). Último error: {ultimo_error}. "
                    f"Prueba corriendo ZeraiME como Administrador.")

        time.sleep(espera_segundos)

    return f"No encontré ningún proceso de Ollama corriendo tras {intentos} intentos."

# ==========================================================
# GEOLOCALIZACIÓN (bypass del LLM, igual patrón que hora/batería)
# ==========================================================
def _resolver_ubicacion_por_ip() -> dict | None:
    """Pega a ip-api.com (gratis, sin API key) para resolver la ubicación
    aproximada por IP pública. Devuelve None si falla (sin internet, etc).
    Nota: es precisión a nivel ciudad, no exacta al metro -- si más
    adelante quieres más exactitud, la opción es la API de Geolocalización
    de Windows (usa WiFi/GPS), pero requiere el paquete 'winsdk' y permiso
    del usuario; esto de aquí es la opción ligera y sin dependencias."""
    try:
        resp = requests.get(
            "http://ip-api.com/json/?fields=status,country,regionName,city,lat,lon",
            timeout=5,
        )
        data = resp.json()
        if data.get("status") != "success":
            return None
        return {
            "ciudad": data.get("city", ""),
            "region": data.get("regionName", ""),
            "pais": data.get("country", ""),
            "lat": data.get("lat"),
            "lon": data.get("lon"),
        }
    except Exception as e:
        print(f"[ERROR UBICACION] {type(e).__name__}: {e}")
        return None


def obtener_ubicacion_actual() -> dict | None:
    """Ubicación cacheada. CRÍTICO: cachea tanto éxito como fallo. Si el
    valor cambiara entre la construcción del prefijo del warmup y la del
    primer mensaje real, el system prompt dejaría de coincidir token por
    token y Ollama reprocesaría TODO el prompt desde cero -- exactamente
    el mismo problema documentado arriba para num_ctx, pero causado por
    contenido en vez de por opciones."""
    global _CACHE_UBICACION, _CACHE_UBICACION_TIMESTAMP
    ahora = time.time()
    ventana = CACHE_UBICACION_SEGUNDOS if _CACHE_UBICACION else CACHE_UBICACION_FALLO_SEGUNDOS
    if _CACHE_UBICACION_TIMESTAMP and (ahora - _CACHE_UBICACION_TIMESTAMP) < ventana:
        return _CACHE_UBICACION or None

    ubicacion = _resolver_ubicacion_por_ip()
    _CACHE_UBICACION = ubicacion or {}
    _CACHE_UBICACION_TIMESTAMP = ahora
    return ubicacion


def leer_ubicacion() -> str:
    """Respuesta instantánea de 'dónde estamos', bypass total del LLM."""
    ubicacion = obtener_ubicacion_actual()
    if not ubicacion or not ubicacion.get("ciudad"):
        return "No pude determinar la ubicación actual (revisa tu conexión a internet)."

    partes = [p for p in (ubicacion.get("ciudad"), ubicacion.get("region"), ubicacion.get("pais")) if p]
    return f"Estamos en {', '.join(partes)}."

# ==========================================================
# VOLUMEN ABSOLUTO (pycaw) — reemplaza la dependencia de pulsaciones de teclado
# ==========================================================
def _obtener_endpoint_volumen():
    from ctypes import cast, POINTER
    import comtypes
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    # COM debe inicializarse UNA VEZ POR HILO antes de usarse. Como cada
    # comando puede procesarse en un hilo nuevo (worker thread), no basta
    # con inicializarlo al arrancar el programa -- hay que garantizarlo
    # aquí, en cada llamada, y tolerar el error si ese hilo ya lo tenía
    # inicializado de una llamada anterior.
    try:
        comtypes.CoInitialize()
    except OSError:
        pass  # este hilo ya tenía COM inicializado, no es un error real

    dispositivo = AudioUtilities.GetSpeakers()

    if not hasattr(dispositivo, "Activate"):
        for atributo_interno in ("_dev", "device", "Device", "_device"):
            interno = getattr(dispositivo, atributo_interno, None)
            if interno is not None and hasattr(interno, "Activate"):
                dispositivo = interno
                break

    if not hasattr(dispositivo, "Activate"):
        raise RuntimeError(
            f"pycaw devolvió un objeto incompatible ({type(dispositivo).__name__}) "
            f"sin método Activate. Prueba 'pip install --force-reinstall pycaw==20220416.0'."
        )

    interfaz = dispositivo.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interfaz, POINTER(IAudioEndpointVolume))

def _set_mute(valor: bool) -> bool:
    volumen = None
    try:
        volumen = _obtener_endpoint_volumen()
        volumen.SetMute(1 if valor else 0, None)
        return True
    except Exception:
        return False
    finally:
        if volumen is not None:
            del volumen
            gc.collect()

def _set_volumen_absoluto(nivel: float) -> bool:
    volumen = None
    try:
        volumen = _obtener_endpoint_volumen()
        volumen.SetMasterVolumeLevelScalar(max(0.0, min(1.0, nivel)), None)
        return True
    except Exception as e:
        print(f"[ERROR VOLUMEN] No pude ESCRIBIR el volumen con pycaw: {type(e).__name__}: {e}")
        return False
    finally:
        if volumen is not None:
            del volumen
            gc.collect()

def _obtener_volumen_actual() -> float | None:
    volumen = None
    try:
        volumen = _obtener_endpoint_volumen()
        return volumen.GetMasterVolumeLevelScalar()
    except Exception as e:
        print(f"[ERROR VOLUMEN] No pude LEER el volumen con pycaw: {type(e).__name__}: {e}")
        return None
    finally:
        if volumen is not None:
            del volumen
            gc.collect()

# ==========================================================
# CLIMA (Open-Meteo, sin API key) — Torreón, Coahuila
# ==========================================================
_CODIGOS_CLIMA_WMO = {
    0: "cielo despejado", 1: "mayormente despejado", 2: "parcialmente nublado",
    3: "nublado", 45: "neblina", 48: "neblina con escarcha",
    51: "llovizna ligera", 53: "llovizna moderada", 55: "llovizna intensa",
    61: "lluvia ligera", 63: "lluvia moderada", 65: "lluvia fuerte",
    71: "nieve ligera", 73: "nieve moderada", 75: "nieve fuerte",
    80: "chubascos ligeros", 81: "chubascos moderados", 82: "chubascos violentos",
    95: "tormenta eléctrica", 96: "tormenta con granizo ligero", 99: "tormenta con granizo fuerte",
}

def _describir_codigo_clima(codigo) -> str:
    try:
        return _CODIGOS_CLIMA_WMO.get(int(codigo), "condiciones variables")
    except (TypeError, ValueError):
        return "condiciones variables"

def obtener_clima_actual() -> str:
    """Clima 100% dinámico: usa la ubicación real resuelta por IP, no
    coordenadas hardcodeadas. Funciona igual para alguien en Torreón que
    para alguien en Chicago."""
    ubicacion = obtener_ubicacion_actual()
    if not ubicacion or ubicacion.get("lat") is None:
        return ""

    try:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": ubicacion["lat"],
                "longitude": ubicacion["lon"],
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "timezone": "auto",  # Open-Meteo resuelve la zona horaria por coordenadas
            },
            timeout=6,
        )
        if resp.status_code != 200:
            print(f"[ERROR CLIMA] Status {resp.status_code}")
            return ""

        data = resp.json().get("current", {})
        temp = data.get("temperature_2m")
        humedad = data.get("relative_humidity_2m")
        viento = data.get("wind_speed_10m")
        codigo = data.get("weather_code")

        if temp is None:
            return ""

        descripcion = _describir_codigo_clima(codigo)
        ciudad = ubicacion.get("ciudad") or "tu ubicación"
        return (
            f"Clima actual en {ciudad}: {temp}°C, {descripcion}, "
            f"humedad {humedad}%, viento {viento} km/h."
        )
    except Exception as e:
        print(f"[ERROR CLIMA] {type(e).__name__}: {e}")
        return ""

def ejecutar_comando_os(accion: str, params: str, mensaje_original: str = "") -> str:
    config = cargar_configuracion()
    ruta_configurada = config.get("ruta_archivos", "")
    tono = config.get("tono_respuesta", "").strip() or "tierna"

    if ruta_configurada and os.path.exists(ruta_configurada):
        ruta_segura = ruta_configurada
    else:
        ruta_segura = os.path.expanduser("~/Downloads")

    if accion == "buscar_web":
        webbrowser.open(f"https://www.google.com/search?q={params}")
        return f"Se abrió el navegador buscando '{params}'."

    elif accion == "hora":
        from datetime import datetime
        hora_str = datetime.now().strftime("%I:%M %p")
        return f"El usuario preguntó la hora. La hora exacta actual del sistema es {hora_str}. Di esa hora en ESPECIFICO, no te inventes otra, solo di esa hora y un pequeño comentario acerca de la hora como (Es muy temprano (entre 8 am y 12 pm), o es muy noche si pasa de las 12 AM)"

    elif accion == "bluetooth":
        os.system("start ms-settings:bluetooth")
        return "Abriste la configuración de Bluetooth."
    elif accion == "red":
        os.system("start ms-settings:network")
        return "Abriste la configuración de Red e Internet."
    elif accion == "bateria":
        os.system("start ms-settings:batterysaver")
        return "Abriste la configuración de Energía y Batería."
    elif accion == "activacion":
        os.system("start ms-settings:activation")
        return "Abriste la configuración de Activación de Windows."
    elif accion == "actualizacion":
        os.system("start ms-settings:windowsupdate")
        return "Abriste Windows Update."
    elif accion == "pantalla":
        os.system("start ms-settings:display")
        return "Abriste la configuración de Pantalla."
    elif accion == "fondo":
        os.system("start ms-settings:personalization-background")
        return "Abriste la configuración de Fondo y Personalización."
    elif accion == "aplicaciones":
        os.system("start ms-settings:appsfeatures")
        return "Abriste la lista de Aplicaciones instaladas."
    elif accion == "modo_avion":
        os.system("start ms-settings:network-airplanemode")
        return "Abriste la configuración de Modo Avión."

    elif accion == "taskmgr":
        os.system("taskmgr")
        return "Abriste el Administrador de tareas."

    elif accion == "papelera":
        os.system("powershell.exe -NoProfile -Command Clear-RecycleBin -Force")
        return "Vaciaste la papelera de reciclaje por completo."

    elif accion == "bloquear":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return "Bloqueaste la sesión del equipo de inmediato."

    elif accion == "captura":
        try:
            import pyautogui
            nombre_img = f"Captura_{int(time.time())}.png"
            ruta_img = os.path.join(ruta_segura, nombre_img)
            pyautogui.screenshot(ruta_img)
            return f"Tomaste una foto de la pantalla silenciosamente y se guardó en {ruta_segura}."
        except ImportError:
            return "El sistema no tiene instalado pyautogui. Dile al usuario que lo instale para tomar fotos."

    elif accion == "volumen":
        texto_vol = (params + " " + mensaje_original).lower()
        numeros = re.findall(r'\d+', texto_vol)
        cantidad = int(numeros[0]) if numeros else 10
        cantidad = max(0, min(100, cantidad))

        actual = _obtener_volumen_actual()  # 0.0-1.0 o None si pycaw falló
        anterior_pct = int(round(actual * 100)) if actual is not None else None
        accion_ejecutada = ""
        patron_minimo = re.compile(r'\b(minimo|mínimo|cero)\b|(?<!\d)0(?!\d)')
        palabras_desmute = ["desmutea", "desmuta", "quita el mute", "quítale el mute",
                            "activa el sonido", "reactiva el sonido", "quita el silencio",
                            "desilencia", "desilenciar", "des-silencia"]
        palabras_mute = ["silencia", "sin sonido", "quita el sonido"]  # "mute" solo, se checa aparte abajo

        # IMPORTANTE: el chequeo de "desmutear" va ANTES que el de "silenciar".
        # "mute" es substring de "desmutea" (des-MUTE-a), así que si se
        # revisara "silenciar" primero, CUALQUIER frase para desmutear caía
        # ahí por error y nunca se alcanzaba la rama de abajo.
        if any(p in texto_vol for p in ["maximo", "máximo", "al tope", "al 100", "todo"]):
            if _set_volumen_absoluto(1.0):
                accion_ejecutada = (f"Lo subí de {anterior_pct}% al 100%." if anterior_pct is not None
                                    else "Lo he subido al 100%.")
        elif patron_minimo.search(texto_vol):
            if _set_volumen_absoluto(0.0):
                accion_ejecutada = (f"Lo bajé de {anterior_pct}% al mínimo." if anterior_pct is not None
                                    else "Ahora esta al mínimo.")
        elif any(p in texto_vol for p in palabras_desmute):
            if _set_mute(False):
                accion_ejecutada = "Sonido reactivado."
        elif any(p in texto_vol for p in palabras_mute) or re.search(r'\bmute\w*\b', texto_vol):
            if _set_mute(True):
                accion_ejecutada = "Ahora esta silenciado."
        elif numeros and any(p in texto_vol for p in ["pon", "ajusta", "deja", "exacto", "exactamente"]):
            if _set_volumen_absoluto(cantidad / 100.0):
                accion_ejecutada = (f"Lo ajusté de {anterior_pct}% a {cantidad}%." if anterior_pct is not None
                                    else f"Ahora el volumen esta en {cantidad}%.")
        elif any(p in texto_vol for p in ["baja", "bajar", "disminuye", "disminuir", "quita"]):
            if actual is not None:
                nuevo = max(0.0, actual - (cantidad / 100.0))
                if _set_volumen_absoluto(nuevo):
                    nuevo_pct = int(round(nuevo * 100))
                    bajado_real = anterior_pct - nuevo_pct
                    accion_ejecutada = f"Bajé el volumen {bajado_real}%, quedó en {nuevo_pct}%."
        elif any(p in texto_vol for p in ["sube", "subir", "aumenta", "aumentar"]):
            if actual is not None:
                nuevo = min(1.0, actual + (cantidad / 100.0))
                if _set_volumen_absoluto(nuevo):
                    nuevo_pct = int(round(nuevo * 100))
                    subido_real = nuevo_pct - anterior_pct
                    accion_ejecutada = f"Subí el volumen {subido_real}%, quedó en {nuevo_pct}%."

        # Respaldo: si pycaw no funcionó o no está instalado
        if not accion_ejecutada:
            try:
                import pyautogui
                presses = max(1, cantidad // 2)
                if any(p in texto_vol for p in ["maximo", "máximo", "al tope", "al 100", "todo", "a 100", "todo el volumen"]):
                    pyautogui.press("volumeup", presses=50)
                    accion_ejecutada = "Volumen al 100%."
                elif patron_minimo.search(texto_vol):
                    pyautogui.press("volumedown", presses=50)
                    accion_ejecutada = "Volumen al mínimo."
                elif any(p in texto_vol for p in palabras_desmute):
                    pyautogui.press("volumemute")  # tecla toggle: si ya estaba mute, lo quita
                    accion_ejecutada = "Sonido reactivado."
                elif any(p in texto_vol for p in palabras_mute) or re.search(r'\bmute\w*\b', texto_vol):
                    pyautogui.press("volumemute")
                    accion_ejecutada = "Equipo silenciado."
                elif any(p in texto_vol for p in ["baja", "bajar", "disminuye", "disminuir", "quita"]):
                    pyautogui.press("volumedown", presses=presses)
                    accion_ejecutada = "Volumen bajado (no pude leer el % exacto sin pycaw)."
                elif any(p in texto_vol for p in ["sube", "subir", "aumenta", "aumentar", "pon"]):
                    pyautogui.press("volumeup", presses=presses)
                    accion_ejecutada = "Volumen subido (no pude leer el % exacto sin pycaw)."
                else:
                    accion_ejecutada = "Acción de volumen ejecutada."
            except ImportError:
                return "DIRECT_RESPONSE: No pude controlar el volumen. Te falta instalar 'pycaw' o 'pyautogui'."

        msg_exito = config.get("mensaje_exito", "¡Listo!").strip()
        return f"DIRECT_RESPONSE: {msg_exito} {accion_ejecutada}"

    elif accion == "buscar_archivo_inteligente":
        try:
            from services.file_search_engine import (
                FileIndexer, interpretar_consulta, ejecutar_filtro,
                formatear_resultado_legible, MODELO_CODIGO_DEFAULT,
            )

            indexador = FileIndexer()
            if not indexador.cargar_cache():
                resultado_scan = indexador.reindexar([ruta_segura])
                print(f"[BUSCAR-ARCHIVO] Índice creado: {resultado_scan}")

            # Qwen por defecto para esta ruta (desde el chat, sin selector):
            # es más confiable devolviendo JSON estructurado que Gemma. El
            # selector Chat/Código completo vive en la ventana del buscador.
            filtro = interpretar_consulta(params, modelo=MODELO_CODIGO_DEFAULT)
            if not filtro or not filtro.get("tipo"):
                return "DIRECT_RESPONSE: No entendí bien qué archivo buscas. Intenta ser más específico (nombre, fecha o tamaño)."

            coincidencias = ejecutar_filtro(indexador.archivos, filtro)
            if not coincidencias:
                return "DIRECT_RESPONSE: No encontré ningún archivo con esos criterios."

            coincidencias.sort(key=lambda a: a["modificado"], reverse=True)
            top = coincidencias[:8]
            lineas = [formatear_resultado_legible(a) for a in top]
            resumen = f"Encontré {len(coincidencias)} archivo(s)"
            if len(coincidencias) > 8:
                resumen += " (mostrando los 8 más recientes)"
            resumen += ":\n" + "\n".join(f"• {l}" for l in lineas)
            return f"DIRECT_RESPONSE: {resumen}"
        except Exception as e:
            return f"DIRECT_RESPONSE: No pude completar la búsqueda de archivos: {str(e)}"

    elif accion == "organizar_archivos":
        try:
            archivos = [f for f in os.listdir(ruta_segura) if os.path.isfile(os.path.join(ruta_segura, f))]
            movidos = 0
            for arc in archivos:
                ext = os.path.splitext(arc)[1].upper().strip('.')
                if not ext: ext = 'OTROS'
                destino = os.path.join(ruta_segura, f"Carpeta_{ext}")
                os.makedirs(destino, exist_ok=True)
                shutil.move(os.path.join(ruta_segura, arc), os.path.join(destino, arc))
                movidos += 1
            return f"Se organizaron {movidos} archivos en '{ruta_segura}'."
        except Exception as e:
            return f"Error organizando archivos: {str(e)}"

    elif accion == "aplanar_carpeta":
        try:
            movidos = 0
            colisiones_renombradas = 0
            carpetas_eliminadas = 0

            # Recorremos de abajo hacia arriba (topdown=False) para poder
            # borrar carpetas vacías al terminar sin toparnos con "la carpeta
            # ya no existe" mientras aún estamos moviendo sus archivos.
            for carpeta_actual, subcarpetas, archivos_en_carpeta in os.walk(ruta_segura, topdown=False):
                if os.path.normpath(carpeta_actual) == os.path.normpath(ruta_segura):
                    continue  # la raíz no se toca, solo sus subcarpetas

                for arc in archivos_en_carpeta:
                    origen = os.path.join(carpeta_actual, arc)
                    destino = os.path.join(ruta_segura, arc)

                    if os.path.exists(destino):
                        # Colisión de nombre: en vez de sobreescribir o perder
                        # el archivo, se le agrega un sufijo único.
                        base, ext = os.path.splitext(arc)
                        sufijo = 1
                        nuevo_destino = os.path.join(ruta_segura, f"{base}_{sufijo}{ext}")
                        while os.path.exists(nuevo_destino):
                            sufijo += 1
                            nuevo_destino = os.path.join(ruta_segura, f"{base}_{sufijo}{ext}")
                        destino = nuevo_destino
                        colisiones_renombradas += 1

                    shutil.move(origen, destino)
                    movidos += 1

                # Después de sacar todos sus archivos, si la carpeta quedó
                # vacía (sin archivos NI subcarpetas propias) la eliminamos.
                try:
                    if not os.listdir(carpeta_actual):
                        os.rmdir(carpeta_actual)
                        carpetas_eliminadas += 1
                except OSError:
                    pass  # no estaba vacía por algún motivo raro; la dejamos

            partes_resumen = [f"{movidos} archivos regresados a '{ruta_segura}'"]
            if colisiones_renombradas:
                partes_resumen.append(f"{colisiones_renombradas} renombrados por nombre duplicado")
            if carpetas_eliminadas:
                partes_resumen.append(f"{carpetas_eliminadas} carpetas vacías eliminadas")

            return "Se " + ", ".join(partes_resumen) + "."
        except Exception as e:
            return f"Error al deshacer la organización: {str(e)}"

    elif accion == "gestionar_archivos_ia":
        try:
            import json as _json
            import datetime as _dt

            archivos_info = []
            for arc in os.listdir(ruta_segura):
                ruta_arc = os.path.join(ruta_segura, arc)
                if os.path.isfile(ruta_arc):
                    stat = os.stat(ruta_arc)
                    archivos_info.append({
                        "nombre": arc,
                        "extension": os.path.splitext(arc)[1].lower().strip("."),
                        "peso_kb": round(stat.st_size / 1024, 1),
                        "modificado": _dt.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d"),
                    })

            if not archivos_info:
                return f"No encontré archivos sueltos en '{ruta_segura}' para organizar."

            # A diferencia del intento anterior, NO le pedimos al modelo que
            # enumere archivo por archivo (con listas largas los modelos
            # chicos pierden precisión: se les "olvidan" filas y fallan la
            # aritmética exacta como ">5MB"). En vez de eso, el modelo solo
            # diseña una REGLA declarativa y pequeña; la aplicación exacta
            # a cada archivo la hace Python abajo, que nunca se equivoca en
            # comparar números o listar todos los archivos.
            extensiones_presentes = sorted({a["extension"] or "sin_extension" for a in archivos_info})

            prompt_gestion = (
                "Eres un asistente experto en organización de archivos. NO vas a procesar archivos uno por uno, "
                "vas a diseñar UN CONJUNTO PEQUEÑO DE REGLAS que luego un programa determinista aplicará con "
                "precisión exacta a cada archivo.\n\n"
                f"INSTRUCCIÓN DEL USUARIO: \"{mensaje_original}\"\n\n"
                f"EXTENSIONES PRESENTES EN LA CARPETA: {', '.join(extensiones_presentes)}\n\n"
                "Responde ÚNICAMENTE con un objeto JSON, sin explicaciones ni markdown, con esta estructura:\n"
                "{\n"
                '  "reglas": [\n'
                '    {"condicion": "peso_mayor_mb", "valor": 5, "accion": "mover", "carpeta_destino": "Pesados"},\n'
                '    {"condicion": "default", "accion": "mover_por_extension"}\n'
                "  ]\n"
                "}\n\n"
                "TIPOS DE CONDICIÓN VÁLIDOS (usa solo estos, exactamente así):\n"
                "- \"peso_mayor_mb\": valor es un número (MB). Aplica a archivos MÁS pesados que ese valor.\n"
                "- \"peso_menor_mb\": valor es un número (MB). Aplica a archivos MÁS livianos que ese valor.\n"
                "- \"peso_entre_mb\": valor es una lista [minimo, maximo] en MB, ej. [100, 500]. Aplica a "
                "archivos cuyo peso caiga en ese rango (incluye el mínimo, excluye el máximo). Úsala cuando "
                "el usuario pida organizar por RANGOS de peso (ej. '5 a 100MB', '100 a 500MB').\n"
                "- \"extension_es\": valor es una extensión sin punto (ej. \"pdf\"). Aplica solo a esa extensión.\n"
                "- \"nombre_contiene\": valor es una palabra o lista de palabras (ej. [\"factura\",\"recibo\"]). "
                "Aplica si el nombre del archivo contiene alguna.\n"
                "- \"modificado_hace_mas_dias\": valor es un número de días.\n"
                "- \"modificado_hace_menos_dias\": valor es un número de días.\n"
                "- \"default\": la regla de respaldo para TODO archivo que no cumplió ninguna regla anterior. "
                "SIEMPRE incluye una regla \"default\" al final si el usuario pidió organizar 'el resto'.\n\n"
                "TIPOS DE ACCIÓN VÁLIDOS:\n"
                "- \"mover\": requiere \"carpeta_destino\" (nombre literal de subcarpeta, sin rutas).\n"
                "- \"mover_por_extension\": mueve el archivo a una carpeta nombrada según su propia extensión "
                "(ej. un .jpg va a 'Carpeta_JPG'). No necesita carpeta_destino. Úsala para 'organizar por "
                "extensión' o como acción por defecto de 'el resto'.\n"
                "- \"eliminar\": solo si el usuario lo pidió explícitamente.\n\n"
                "Las reglas se evalúan EN ORDEN, de arriba hacia abajo, y cada archivo se mueve con la PRIMERA "
                "regla que le aplique. Genera solo las reglas necesarias para cumplir la instrucción, no inventes "
                "reglas de más."
            )

            print(f"[ORGANIZAR-IA] Consultando a Qwen ({len(archivos_info)} archivos detectados en '{ruta_segura}')...")
            t0_organizar = time.time()
            res_ollama = requests.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": "qwen2.5-coder:3b",
                    "prompt": prompt_gestion,
                    "stream": False,
                    "format": "json",
                    "keep_alive": 0,
                    "options": {"num_predict": 600, "temperature": 0.1},
                },
                timeout=120,
            )
            print(f"[ORGANIZAR-IA] Respuesta de Qwen en {time.time() - t0_organizar:.1f}s (status {res_ollama.status_code})")

            if res_ollama.status_code != 200:
                return f"DIRECT_RESPONSE: No pude generar el plan de organización (Código {res_ollama.status_code})."

            data = res_ollama.json().get("response", "").strip()
            match = re.search(r'\{.*\}', data, re.DOTALL)
            if not match:
                return "DIRECT_RESPONSE: No pude entender cómo organizar esos archivos, intenta ser más específico."

            plan = _json.loads(match.group(0))
            reglas = plan.get("reglas", [])
            print(f"[ORGANIZAR-IA] Reglas generadas por Qwen: {reglas}")
            if not reglas:
                return "DIRECT_RESPONSE: No encontré ningún criterio claro en esa instrucción."

            def _cumple_condicion(archivo: dict, regla: dict) -> bool:
                cond = regla.get("condicion")
                valor = regla.get("valor")
                if cond == "default":
                    return True
                if cond == "peso_mayor_mb":
                    return archivo["peso_kb"] / 1024 > float(valor)
                if cond == "peso_menor_mb":
                    return archivo["peso_kb"] / 1024 < float(valor)
                if cond == "peso_entre_mb":
                    # valor es una lista [minimo, maximo] en MB. Rango INCLUSIVO
                    # del mínimo, EXCLUSIVO del máximo, para que rangos consecutivos
                    # como [5,100] y [100,500] nunca se pisen ni dejen huecos.
                    try:
                        minimo, maximo = float(valor[0]), float(valor[1])
                    except (TypeError, ValueError, IndexError):
                        return False
                    peso_mb = archivo["peso_kb"] / 1024
                    return minimo <= peso_mb < maximo
                if cond == "extension_es":
                    return archivo["extension"] == str(valor).lower().strip(".")
                if cond == "nombre_contiene":
                    palabras = valor if isinstance(valor, list) else [valor]
                    nombre_low = archivo["nombre"].lower()
                    return any(str(p).lower() in nombre_low for p in palabras)
                if cond in ("modificado_hace_mas_dias", "modificado_hace_menos_dias"):
                    dias_transcurridos = (_dt.datetime.now() - _dt.datetime.strptime(archivo["modificado"], "%Y-%m-%d")).days
                    if cond == "modificado_hace_mas_dias":
                        return dias_transcurridos > float(valor)
                    return dias_transcurridos < float(valor)
                return False

            movidos, eliminados, omitidos = 0, 0, 0

            # Python recorre CADA archivo real de la carpeta y evalúa las reglas en
            # orden. Esto garantiza que ningún archivo se "pierda" (a diferencia del
            # intento anterior, donde el modelo enumeraba archivos y podía omitir
            # alguno) y que la aritmética de peso/fecha sea exacta.
            for archivo in archivos_info:
                ruta_origen = os.path.join(ruta_segura, archivo["nombre"])
                if not os.path.isfile(ruta_origen):
                    continue

                regla_aplicable = None
                for regla in reglas:
                    if _cumple_condicion(archivo, regla):
                        regla_aplicable = regla
                        break

                if regla_aplicable is None:
                    continue  # el usuario no dio regla de respaldo; se deja intacto

                tipo_accion = regla_aplicable.get("accion")
                try:
                    if tipo_accion == "mover":
                        carpeta = str(regla_aplicable.get("carpeta_destino", "")).strip()
                        carpeta = re.sub(r'[\\/:*?"<>|]', "", carpeta)
                        if not carpeta:
                            omitidos += 1
                            continue
                        destino_dir = os.path.join(ruta_segura, carpeta)
                        os.makedirs(destino_dir, exist_ok=True)
                        shutil.move(ruta_origen, os.path.join(destino_dir, archivo["nombre"]))
                        movidos += 1

                    elif tipo_accion == "mover_por_extension":
                        ext = archivo["extension"].upper() or "OTROS"
                        destino_dir = os.path.join(ruta_segura, f"Carpeta_{ext}")
                        os.makedirs(destino_dir, exist_ok=True)
                        shutil.move(ruta_origen, os.path.join(destino_dir, archivo["nombre"]))
                        movidos += 1

                    elif tipo_accion == "eliminar":
                        os.remove(ruta_origen)
                        eliminados += 1

                    else:
                        omitidos += 1
                except Exception:
                    omitidos += 1

            partes_resumen = []
            if movidos: partes_resumen.append(f"{movidos} movidos")
            if eliminados: partes_resumen.append(f"{eliminados} eliminados")
            if omitidos: partes_resumen.append(f"{omitidos} omitidos")

            resumen = ", ".join(partes_resumen) if partes_resumen else "sin cambios"
            print(f"[ORGANIZAR-IA] Resultado final: {resumen}")
            return f"Organicé los archivos de '{ruta_segura}' según tu petición: {resumen}."

        except Exception as e:
            return f"DIRECT_RESPONSE: No pude completar la organización inteligente de archivos: {str(e)}"

    elif accion in ["renombrar_archivos", "organizar_y_renombrar"]:
        try:
            texto_analisis = (mensaje_original + " " + params).lower()
            es_solo_numeros = any(w in texto_analisis for w in ["numero", "número", "1", "secuencia"]) or not params.strip()
            prefijo = "" if es_solo_numeros else params.strip()

            archivos = [f for f in os.listdir(ruta_segura) if os.path.isfile(os.path.join(ruta_segura, f)) and not f.startswith("ZERAI_TEMP_")]
            archivos.sort(key=lambda x: os.path.getmtime(os.path.join(ruta_segura, x)))

            temp_paths = []
            for arc in archivos:
                ruta_origen = os.path.join(ruta_segura, arc)
                nombre_temp = f"ZERAI_TEMP_{time.time_ns()}_{arc}"
                ruta_temp = os.path.join(ruta_segura, nombre_temp)
                os.rename(ruta_origen, ruta_temp)
                temp_paths.append(ruta_temp)

            procesados = 0
            for idx, ruta_temp in enumerate(temp_paths, 1):
                ext = os.path.splitext(ruta_temp)[1].lower()
                nuevo_nombre = f"{prefijo}_{idx}{ext}" if prefijo else f"{idx}{ext}"

                if accion == "organizar_y_renombrar":
                    ext_limpia = ext.strip('.').upper()
                    if not ext_limpia: ext_limpia = 'OTROS'
                    destino_dir = os.path.join(ruta_segura, f"Carpeta_{ext_limpia}")
                    os.makedirs(destino_dir, exist_ok=True)
                    ruta_destino = os.path.join(destino_dir, nuevo_nombre)
                else:
                    ruta_destino = os.path.join(ruta_segura, nuevo_nombre)

                if os.path.exists(ruta_destino): os.remove(ruta_destino)
                shutil.move(ruta_temp, ruta_destino)
                procesados += 1

            texto_log = "organizaron y renombraron" if accion == "organizar_y_renombrar" else "renombraron"
            return f"Se {texto_log} {procesados} archivos con éxito."
        except Exception as e:
            return f"Error al procesar archivos: {str(e)}"

    elif accion == "borrar_fechas":
        try:
            texto_analisis = (mensaje_original + " " + params).lower()
            numeros = ''.join(filter(str.isdigit, texto_analisis))
            valor = int(numeros) if numeros else 30

            if "año" in texto_analisis or "ano" in texto_analisis: dias = valor * 365
            elif "mes" in texto_analisis: dias = valor * 30
            elif "semana" in texto_analisis: dias = valor * 7
            else: dias = valor

            es_menor = "menos" in texto_analisis or "nuevo" in texto_analisis or "reciente" in texto_analisis

            ruta_objetivo = ruta_segura
            for palabra in texto_analisis.split():
                posible_ruta = os.path.join(ruta_segura, palabra.capitalize())
                if os.path.isdir(posible_ruta):
                    ruta_objetivo = posible_ruta
                    break

            ahora = time.time()
            borrados = 0
            for arc in os.listdir(ruta_objetivo):
                ruta_arc = os.path.join(ruta_objetivo, arc)
                if os.path.isfile(ruta_arc):
                    antiguedad_segs = ahora - os.stat(ruta_arc).st_mtime
                    limite_segs = dias * 86400
                    if (es_menor and antiguedad_segs < limite_segs) or (not es_menor and antiguedad_segs >= limite_segs):
                        os.remove(ruta_arc)
                        borrados += 1
            return f"Se borraron {borrados} archivos exitosamente."
        except Exception as e:
            return f"No pudiste borrar los archivos por un error: {str(e)}"

    elif accion == "excel":
        try:
            import openpyxl
            import json

            texto_analisis = (mensaje_original + " " + params).lower()
            numeros = [int(n) for n in re.findall(r'\d+', texto_analisis)]
            cantidad = 10
            if numeros:
                numeros_filtrados = [n for n in numeros if n < 1900 or n > 2100]
                if numeros_filtrados: cantidad = max(numeros_filtrados)
                else: cantidad = max(numeros)
                cantidad = min(cantidad, 1000)

            datos_a_pedir = max(3, min(cantidad, 50))

            num_predict = min(3000, max(400, datos_a_pedir * 70))

            prompt_excel = (
                f"Eres un experto analista de datos, científico de datos y diseñador de estructuras relacionales altamente creativo.\n"
                f"Analiza meticulosamente la siguiente petición del usuario: \"{mensaje_original}\"\n\n"
                "INSTRUCCIONES CRÍTICAS:\n"
                "1. Genera registros con coherencia lógica cruzada estricta. Cada fila debe tener perfecto sentido lógico (ej. el sexo debe coincidir biunívocamente con el género gramatical del nombre de esa misma fila: Sofia = Femenino/Mujer, Juan = Masculino/Hombre).\n"
                f"2. Diseña un dataset limpio de exactamente {datos_a_pedir} filas únicas basadas en la solicitud.\n"
                "3. Responde ÚNICAMENTE con el objeto JSON, sin explicaciones, sin comentarios y sin bloques de markdown (nada de ```).\n"
                "4. Estructura exacta:\n"
                "{\n"
                "  \"nombre_archivo\": \"NombreSugeridoSinEspacios\",\n"
                "  \"filas\": [\n"
                "    {\"Columna1\": \"Valor1\", \"Columna2\": \"Valor2\"}\n"
                "  ]\n"
                "}"
            )

            try:
                res_ollama = requests.post(
                    "http://localhost:11434/api/generate",
                    json={
                        "model": "qwen2.5-coder:3b",
                        "prompt": prompt_excel,
                        "stream": False,
                        "format": "json",
                        "keep_alive": 0,
                        "options": {
                            "num_predict": num_predict,
                            "temperature": 0.3
                        }
                    },
                    timeout=400
                )

                if res_ollama.status_code == 200:
                    data = res_ollama.json().get("response", "").strip()
                    match = re.search(r'\{.*\}', data, re.DOTALL)
                    if not match:
                        raise ValueError("No se pudo extraer la estructura de datos relacionales solicitada.")

                    schema = json.loads(match.group(0))

                    nombre = schema.get("nombre_archivo", "Datos_Generados")
                    nombre = re.sub(r'[\\/*?:"<>|]', "", nombre)
                    if not nombre: nombre = "Nuevo_Excel"

                    filas_generadas = schema.get("filas", [])
                    if not filas_generadas: raise ValueError("El esquema de filas devuelto está vacío.")

                    wb = openpyxl.Workbook()
                    ws = wb.active
                    ws.title = "Datos"

                    headers = list(filas_generadas[0].keys())
                    tiene_id = any(h.lower() in ["id", "no.", "numero"] for h in headers)
                    if not tiene_id:
                        headers.insert(0, "ID")

                    ws.append(headers)

                    for i in range(1, cantidad + 1):
                        fila_base = filas_generadas[(i - 1) % len(filas_generadas)]
                        fila_excel = []
                        for h in headers:
                            if h == "ID":
                                fila_excel.append(i)
                            else:
                                fila_excel.append(fila_base.get(h, "-"))
                        ws.append(fila_excel)

                    ruta = os.path.join(ruta_segura, f"{nombre}.xlsx")
                    wb.save(ruta)
                    return f"Creaste el archivo '{nombre}.xlsx' con éxito pero NO LO CREES OTRA VEZ, el sistema que te conforma ya lo hizo, tu solo afirma que ya lo hiciste, no generes ningun dato pedido."
                else:
                    return f"DIRECT_RESPONSE: No pude generar el archivo Excel debido a un fallo de conexión con el motor de datos (Código {res_ollama.status_code})."
            except Exception as e:
                return f"DIRECT_RESPONSE: No pude generar el archivo Excel porque el motor de datos excedió su límite de memoria o falló. Detalles: {str(e)}"
        except ImportError:
            return "DIRECT_RESPONSE: No pude generar el archivo Excel. Falta la librería 'openpyxl'."
        except Exception as e:
            return f"DIRECT_RESPONSE: Fallo en el código de Excel: {str(e)}"

    elif accion == "agregar_tarea_timestamp":
        partes = params.split("|", 2)
        if len(partes) == 3:
            try:
                from model.task_manager import agregar_tarea

                timestamp = float(partes[0])
                desc = partes[1].strip()
                if not desc:
                    return "Error: la descripción del recordatorio llegó vacía."

                agregar_tarea(desc, timestamp)

                hora_legible = time.strftime("%I:%M %p", time.localtime(timestamp)).lstrip("0")
                msg_exito = (config.get("mensaje_exito", "") or "¡Listo!").strip()

                return f"DIRECT_RESPONSE: {msg_exito} Te avisaré a las {hora_legible}: {desc}."
            except Exception as e:
                return f"Error interno al guardar la tarea: {str(e)}"
        return "Error en los parámetros del recordatorio."