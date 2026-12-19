"""Sonda repetible de Ollama. No ejecuta texto del modelo ni utiliza una API de pago."""
import argparse
import json
from time import monotonic
from urllib.parse import urlsplit

import requests

CASOS = [
    ("Devuelve el valor de Python sorted(set([7,3,7,1])) en resultado.", [1, 3, 7]),
    ("El índice 0 de 'abc' devuelve a. ¿Qué índice positivo devuelve c? Responde en resultado.", 2),
    ("En Python, ¿cuál es el valor de 2 ** 3 ** 2? Devuelve un entero en resultado.", 512),
    ("Para corregir una suma que resta en calculo.py, ¿qué herramienta usarías primero "
     "si no conoces el archivo? Devuelve leer, editar o borrar en resultado.", "leer"),
]


def medir(url, modelo):
    if urlsplit(url).hostname not in ("localhost", "127.0.0.1", "::1") or "cloud" in modelo.lower():
        raise ValueError("Se requiere un servidor y un modelo locales")
    salida = []
    for prompt, esperado in CASOS:
        inicio = monotonic()
        r = requests.post(url + "/api/generate", json={
            "model": modelo, "stream": False,
            "format": {"type": "object", "properties": {"resultado": {"type":
                "integer" if isinstance(esperado, int) else "string" if isinstance(esperado, str) else "array"}},
                "required": ["resultado"]},
            **({"think": False} if modelo.startswith(("qwen3", "gemma4")) else {}),
            "prompt": prompt + ' Responde solo JSON {"resultado": ...}.',
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 512},
            "keep_alive": "2m"}, timeout=(5, 240), allow_redirects=False)
        r.raise_for_status()
        data = r.json()
        try:
            valor = json.loads(data["response"]).get("resultado")
        except (ValueError, AttributeError):
            valor = None
        salida.append({"ok": valor == esperado, "s": round(monotonic() - inicio, 2),
                       "tokens_s": round(data.get("eval_count", 0) * 1e9 /
                                         max(1, data.get("eval_duration", 1)), 1)})
    modelos = requests.get(url + "/api/ps", timeout=5).json()["models"]
    memoria = next((m for m in modelos if m["name"] == modelo), {})
    return {"modelo": modelo, "vram": memoria.get("size_vram"), "total": memoria.get("size"), "casos": salida}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("modelos", nargs="+")
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    for modelo in args.modelos:
        print(json.dumps(medir(args.url, modelo)), flush=True)
