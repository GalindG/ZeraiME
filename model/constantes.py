# model/constantes.py
#
# Constantes compartidas que NO deben arrastrar imports pesados (nada de
# langchain, requests, etc.), porque ollama_launcher.py las necesita muy
# temprano en el arranque, antes de cargar el resto de la app.
#
# Los modelos ahora se leen desde un JSON en AppData del usuario:
#   %APPDATA%\ZeraiME\config_modelos.json
#
# Esto permite cambiar de modelo sin tocar código ni recompilar el .exe.
# Si el archivo no existe (primera ejecución), se crea con los valores
# por defecto definidos abajo. Si el archivo está corrupto o falta una
# clave, se usa el default correspondiente sin tronar el arranque.

import os
import json
from pathlib import Path

# --- Valores por defecto (fallback si no hay config o está incompleta) ---
_DEFAULT_MODELO_CHAT = "hf.co/QuantFactory/Gemma-2-2B-ArliAI-RPMax-v1.1-GGUF:Q4_K_M"
_DEFAULT_MODELO_CODIGO = "qwen2.5-coder:3b"

# --- Ubicación del archivo de configuración ---
_APPDATA = os.environ.get("APPDATA")  # Windows: C:\Users\<user>\AppData\Roaming
if _APPDATA:
    _CONFIG_DIR = Path(_APPDATA) / "ZeraiME"
else:
    # Fallback si no corre en Windows o la variable no existe (ej. dev en Linux)
    _CONFIG_DIR = Path.home() / ".zeraime"

_CONFIG_PATH = _CONFIG_DIR / "config_modelos.json"


def _cargar_config_modelos():
    """
    Lee config_modelos.json de AppData. Si no existe, lo crea con los
    valores por defecto. Si existe pero está corrupto o le faltan claves,
    rellena con default sin lanzar excepción (el arranque no debe fallar
    por esto).
    """
    datos = {
        "MODELO_CHAT": _DEFAULT_MODELO_CHAT,
        "MODELO_CODIGO": _DEFAULT_MODELO_CODIGO,
    }

    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                contenido = json.load(f)
            # Solo sobreescribe si la clave existe y no está vacía
            for clave in ("MODELO_CHAT", "MODELO_CODIGO"):
                valor = contenido.get(clave)
                if isinstance(valor, str) and valor.strip():
                    datos[clave] = valor.strip()
        else:
            # Primera ejecución: crea el archivo con los defaults
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(datos, f, indent=4, ensure_ascii=False)

    except (OSError, json.JSONDecodeError):
        # Si algo falla leyendo/creando el archivo (permisos, disco, JSON
        # corrupto), seguimos con los defaults en memoria. No debe tronar
        # el arranque de ollama_launcher.py.
        pass

    return datos


_config = _cargar_config_modelos()

MODELO_CHAT = _config["MODELO_CHAT"]
MODELO_CODIGO = _config["MODELO_CODIGO"]