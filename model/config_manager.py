import json
from pathlib import Path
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
    "ruta_archivos": str(Path.home() / "ZeraiME" / "Proyectos" / "Mi proyecto"),
    "modo_conversacion": "Híbrido",
    "mensaje_exito": "Listo, completado.",
    "mensaje_bateria": "Conecta la computadora porfavor!",
    "mensaje_recordatorio": "Recordatorio del sistema.",
    "sexo_ia": "Femenino",
    "sexo_usuario": "Masculino",
    "vocabulario_extra": [],
    "vocabulario_extra_activo": True,
    "voz_tts": "",
    "voz_activada": True,
    "voz_velocidad": 1.0,
    "voz_tono": 0.0,
    "voz_dinamismo": 0.0,
    "escucha_continua_activa": True,
    "palabra_activacion": "",
    "sensibilidad_wake": "media",
    "sonido_confirmacion": True,
    "microfono_dispositivo": None,
    "microfono_nombre": "",
    "modo_api_chat": False,
    "modo_api_codigo": False,
    "api_para_clima": False,
    "api_para_reacciones": False,
    "api_para_investigacion": False,
    "tools_activas": True,
    "roleplay_activo": False,
    "sessions": {
        "compress_after_days": 30,
        "compress_inactive_only": True,
        "compress_tool_results": True,
    },
}

def _sanitizar_nombre(nombre: str) -> str:
    limpio = "".join(c for c in nombre.strip() if c.isalnum() or c in (" ", "_", "-")).strip()
    limpio = limpio.replace(" ", "_")
    return limpio or "perfil"


def _ruta_perfil(nombre: str) -> str:
    return os.path.join(PERFILES_DIR, f"{_sanitizar_nombre(nombre)}.json")


def _migrar_config_vieja_si_hace_falta():
    os.makedirs(PERFILES_DIR, exist_ok=True)

def listar_perfiles() -> list:
    _migrar_config_vieja_si_hace_falta()
    if not os.path.isdir(PERFILES_DIR):
        return []
    return sorted(
        os.path.splitext(archivo)[0]
        for archivo in os.listdir(PERFILES_DIR)
        if archivo.endswith(".json")
    )


def obtener_perfil_activo() -> str:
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
    from services.run_context import actual
    if perfil is None and actual():
        return actual().config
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
    if perfil is None:
        perfil = nueva_configuracion.get("_perfil") or obtener_perfil_activo()

    os.makedirs(PERFILES_DIR, exist_ok=True)
    a_guardar = {clave: valor for clave, valor in nueva_configuracion.items() if not clave.startswith("_")}
    import tempfile
    temporal = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=PERFILES_DIR,
                                         delete=False) as archivo:
            temporal = archivo.name
            json.dump(a_guardar, archivo, indent=4, ensure_ascii=False)
        os.replace(temporal, _ruta_perfil(perfil))
    finally:
        if temporal and os.path.exists(temporal):
            os.unlink(temporal)


def nombre_perfil_unico(base: str) -> str:
    nombre = _sanitizar_nombre(base)
    existentes = set(listar_perfiles())
    if nombre not in existentes:
        return nombre
    for i in range(2, 1000):
        candidato = f"{nombre}_{i}"
        if candidato not in existentes:
            return candidato
    raise ValueError("No se pudo generar un nombre de perfil \u00fanico")


def renombrar_perfil(nombre: str, nuevo_nombre: str) -> str:
    actual = _sanitizar_nombre(nombre)
    nuevo = _sanitizar_nombre(nuevo_nombre)
    if not nuevo_nombre.strip():
        raise ValueError("El nombre del perfil no puede estar vac\u00edo")
    if actual == nuevo:
        return nuevo
    origen = _ruta_perfil(actual)
    destino = _ruta_perfil(nuevo)
    if not os.path.exists(origen):
        raise FileNotFoundError(f"No existe el perfil {actual}")
    if os.path.exists(destino):
        raise FileExistsError(f"Ya existe un perfil llamado {nuevo}")
    era_activo = obtener_perfil_activo() == actual
    os.rename(origen, destino)
    if era_activo:
        establecer_perfil_activo(nuevo)
    return nuevo


def crear_perfil(nombre: str, basado_en: dict = None) -> dict:
    config = (basado_en or DEFAULT_CONFIG).copy()
    config.pop("_perfil", None)
    guardar_configuracion(config, nombre)
    return config


CLAVES_HEREDABLES_PERFIL = (
    "nombre_usuario", "sexo_usuario",
    "voz_tts", "voz_velocidad", "voz_tono", "voz_dinamismo",
    "microfono_dispositivo", "microfono_nombre",
    "escucha_continua_activa", "sensibilidad_wake", "palabra_activacion",
    "sonido_confirmacion",
)


def crear_perfil_heredando(nombre: str, config_origen: dict) -> dict:
    """Crea un perfil nuevo conservando los datos del usuario (no los de la persona).

    Hereda identidad, voz y micrófono del perfil origen; la personalidad,
    el nombre de la IA y el tono quedan en los valores por defecto porque
    representan una persona nueva.
    """
    config = crear_perfil(nombre)
    for clave in CLAVES_HEREDABLES_PERFIL:
        if clave in (config_origen or {}):
            config[clave] = config_origen[clave]
    guardar_configuracion(config, nombre)
    return config


def eliminar_perfil(nombre: str) -> None:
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


def cargar_configuracion_disco(perfil: str = None) -> dict:
    if perfil is None:
        perfil = obtener_perfil_activo()
    return cargar_configuracion(perfil)


def agregar_programa(config: dict, nombre: str, ruta: str) -> dict:
    clave = nombre.strip().lower()
    perfil = config.get("_perfil") or obtener_perfil_activo()
    try:
        programas = dict(cargar_configuracion(perfil).get("programas") or {})
    except Exception:
        programas = dict(config.get("programas") or {})
    programas[clave] = ruta.strip()
    config["programas"] = programas
    guardar_configuracion(config)
    return config


def eliminar_programa(config: dict, nombre: str) -> dict:
    config.get("programas", {}).pop(nombre.strip().lower(), None)
    guardar_configuracion(config)
    return config
