import os
import json
from pathlib import Path

_DEFAULT_MODELO_CHAT = "hf.co/QuantFactory/Gemma-2-2B-ArliAI-RPMax-v1.1-GGUF:Q4_K_M"
_DEFAULT_MODELO_CODIGO = "qwen2.5-coder:3b"

_APPDATA = os.environ.get("APPDATA")  
if _APPDATA:
    _CONFIG_DIR = Path(_APPDATA) / "ZeraiME"
else:
    _CONFIG_DIR = Path.home() / ".zeraime"

_CONFIG_PATH = _CONFIG_DIR / "config_modelos.json"


def _cargar_config_modelos():
    datos = {
        "MODELO_CHAT": _DEFAULT_MODELO_CHAT,
        "MODELO_CODIGO": _DEFAULT_MODELO_CODIGO,
    }

    try:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)

        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                contenido = json.load(f)
            for clave in ("MODELO_CHAT", "MODELO_CODIGO"):
                valor = contenido.get(clave)
                if isinstance(valor, str) and valor.strip():
                    datos[clave] = valor.strip()
        else:
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(datos, f, indent=4, ensure_ascii=False)

    except (OSError, json.JSONDecodeError):
        pass

    return datos


_config = _cargar_config_modelos()

MODELO_CHAT = _config["MODELO_CHAT"]
MODELO_CODIGO = _config["MODELO_CODIGO"]