"""Reemplazo atómico con archivo temporal único y respaldo de formatos anteriores."""
import json
import os
from pathlib import Path
import shutil
import tempfile


def escribir_texto(path, text, backup=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = path.with_name(path.name + '.pre-v2')
    if backup and path.exists() and not previous.exists():
        shutil.copy2(path, previous)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=path.parent, delete=False) as stream:
            temporary = stream.name
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def escribir_json(path, data, backup=False):
    escribir_texto(path, json.dumps(data, ensure_ascii=False, indent=2), backup)
