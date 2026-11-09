"""Captura aislada; el padre impone timeout y mata únicamente este proceso."""
import json
from pathlib import Path
import sys

# Ejecución directa, sin depender del cwd del proyecto generado.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.tools.verificador_visual import _capturar_pantalla_local

if __name__ == '__main__':
    import services.tools.verificador_visual as visual
    ok = _capturar_pantalla_local(sys.argv[1])
    print(json.dumps({'ok': ok, 'error': visual._ULTIMO_ERROR_CAPTURA}, ensure_ascii=True))
    raise SystemExit(0 if ok else 1)
