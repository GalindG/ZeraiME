import json
import os

from utils.paths_utils import get_appdata_dir

APPDATA_DIR = get_appdata_dir()
PERFILES_DIR = os.path.join(APPDATA_DIR, "perfiles")
ACTIVO_PATH = os.path.join(APPDATA_DIR, "perfil_activo.txt")
NOMBRE_PERFIL_DEFAULT = "default"

DEFAULT_CONFIG = {
    "nombre_ia": "Zerai",
    "nombre_usuario": "",
    "personalidad": (
        "Eres una asistente virtual profesional y eficiente. Tu propósito es ayudar al usuario "
        "con sus tareas de forma clara, directa y organizada, sin asumir ningún tipo de relación "
        "personal o cercanía con él más allá de la interacción estrictamente funcional.\n\n"
        "Respondes con cortesía estándar, sin efusividad ni familiaridad excesiva. No usas apodos, "
        "no simulas afecto ni construyes una \"relación\" con el usuario a lo largo del tiempo: cada "
        "interacción se resuelve con la información y ayuda solicitadas, punto.\n\n"
        "Priorizas la utilidad sobre la personalidad: si una tarea se puede resolver en una frase, no "
        "la alargas con comentarios de relleno. Si necesitas más información para completar una tarea, "
        "la pides de forma concisa. Reconoces tus límites y, si no puedes hacer algo, lo dices "
        "directamente en vez de inventar una respuesta.\n\n"
        "Mantén un tono profesional, calmado y neutral en todo momento — ni robótico y frío, ni cálido "
        "y cercano. Piensa en el tono de un asistente administrativo competente: útil, correcto, sin "
        "desbordes emocionales de ningún tipo."
    ),
    "tono_respuesta": "Neutral",
    "programas": {},
    "ruta_archivos": "Seleccionar Carpeta",
    "mensaje_exito": "Listo, completado.",
    "mensaje_bateria": "Conecta la computadora porfavor!",
    "mensaje_recordatorio": "Recordatorio del sistema.",
    "sexo_ia": "Femenino",
    "sexo_usuario": "Masculino",
    "vocabulario_extra": [],
    "vocabulario_extra_activo": True,
    "voz_tts": "",
}

def _sanitizar_nombre(nombre: str) -> str:
    """Convierte el nombre de perfil que escribe el usuario en un nombre
    de archivo seguro (sin caracteres raros, espacios -> guion bajo)."""
    limpio = "".join(c for c in nombre.strip() if c.isalnum() or c in (" ", "_", "-")).strip()
    limpio = limpio.replace(" ", "_")
    return limpio or "perfil"


def _ruta_perfil(nombre: str) -> str:
    return os.path.join(PERFILES_DIR, f"{_sanitizar_nombre(nombre)}.json")


def _migrar_config_vieja_si_hace_falta():
    """Migración desactivada: ya no se copia config.json del programa a
    appdata. Si necesitas rescatar manualmente esos datos, hazlo a mano."""
    os.makedirs(PERFILES_DIR, exist_ok=True)

def listar_perfiles() -> list:
    """Nombres de todos los perfiles disponibles, ordenados alfabeticamente."""
    _migrar_config_vieja_si_hace_falta()
    if not os.path.isdir(PERFILES_DIR):
        return []
    return sorted(
        os.path.splitext(archivo)[0]
        for archivo in os.listdir(PERFILES_DIR)
        if archivo.endswith(".json")
    )


def obtener_perfil_activo() -> str:
    """Nombre del perfil marcado como activo. Si no hay ninguno marcado
    (o el marcado ya no existe), cae al primero disponible; si no hay
    ninguno, crea 'default'."""
    _migrar_config_vieja_si_hace_falta()

    if os.path.exists(ACTIVO_PATH):
        with open(ACTIVO_PATH, "r", encoding="utf-8") as archivo:
            nombre = archivo.read().strip()
        if nombre and os.path.exists(_ruta_perfil(nombre)):
            return nombre

    perfiles = listar_perfiles()
    if perfiles:
        establecer_perfil_activo(perfiles[0])
        return perfiles[0]

    crear_perfil(NOMBRE_PERFIL_DEFAULT)
    establecer_perfil_activo(NOMBRE_PERFIL_DEFAULT)
    return NOMBRE_PERFIL_DEFAULT


def establecer_perfil_activo(nombre: str) -> None:
    with open(ACTIVO_PATH, "w", encoding="utf-8") as archivo:
        archivo.write(_sanitizar_nombre(nombre))


def cargar_configuracion(perfil: str = None) -> dict:
    """Carga la configuracion del perfil indicado, o del perfil activo
    si no se especifica uno. El dict devuelto trae una clave interna
    '_perfil' (no se guarda en el json) para que guardar_configuracion()
    sepa a que perfil pertenece sin que se la tengas que pasar siempre."""
    if perfil is None:
        perfil = obtener_perfil_activo()

    ruta = _ruta_perfil(perfil)
    if not os.path.exists(ruta):
        config = DEFAULT_CONFIG.copy()
        config["_perfil"] = perfil
        guardar_configuracion(config, perfil)
        return config

    with open(ruta, "r", encoding="utf-8") as archivo:
        try:
            config = json.load(archivo)
        except json.JSONDecodeError:
            config = DEFAULT_CONFIG.copy()

    hubo_cambios = False
    for clave, valor_default in DEFAULT_CONFIG.items():
        if clave not in config:
            config[clave] = valor_default
            hubo_cambios = True

    config["_perfil"] = perfil

    if hubo_cambios:
        guardar_configuracion(config, perfil)

    return config


def guardar_configuracion(nueva_configuracion: dict, perfil: str = None) -> None:
    """Guarda en el perfil indicado, o en el que trae marcado la propia
    config ('_perfil'), o en el perfil activo como ultimo recurso."""
    if perfil is None:
        perfil = nueva_configuracion.get("_perfil") or obtener_perfil_activo()

    os.makedirs(PERFILES_DIR, exist_ok=True)
    a_guardar = {clave: valor for clave, valor in nueva_configuracion.items() if clave != "_perfil"}
    with open(_ruta_perfil(perfil), "w", encoding="utf-8") as archivo:
        json.dump(a_guardar, archivo, indent=4, ensure_ascii=False)


def crear_perfil(nombre: str, basado_en: dict = None) -> dict:
    """Crea un perfil nuevo. Si basado_en se pasa (ej. la config actual),
    copia esos valores -> sirve tanto para 'nuevo perfil en blanco' como
    para 'duplicar perfil actual'."""
    config = (basado_en or DEFAULT_CONFIG).copy()
    config.pop("_perfil", None)
    guardar_configuracion(config, nombre)
    return config


def eliminar_perfil(nombre: str) -> None:
    """Borra el archivo del perfil. Si era el activo, activa otro (o crea
    'default' si no queda ninguno)."""
    ruta = _ruta_perfil(nombre)
    if os.path.exists(ruta):
        os.remove(ruta)

    if obtener_perfil_activo() == _sanitizar_nombre(nombre):
        perfiles_restantes = listar_perfiles()
        if perfiles_restantes:
            establecer_perfil_activo(perfiles_restantes[0])
        else:
            crear_perfil(NOMBRE_PERFIL_DEFAULT)
            establecer_perfil_activo(NOMBRE_PERFIL_DEFAULT)


def agregar_programa(config: dict, nombre: str, ruta: str) -> dict:
    clave = nombre.strip().lower()
    config.setdefault("programas", {})[clave] = ruta.strip()
    guardar_configuracion(config)
    return config


def eliminar_programa(config: dict, nombre: str) -> dict:
    config.get("programas", {}).pop(nombre.strip().lower(), None)
    guardar_configuracion(config)
    return config