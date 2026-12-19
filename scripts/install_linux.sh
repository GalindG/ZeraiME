#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${PYTHON:-python3.12}
VENV=${ZERAI_VENV:-"$ROOT/.venv"}
if [ ! -x "$VENV/bin/python" ]; then
    "$PYTHON" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install -r "$ROOT/requirements.txt"
if [ -z "${APPDIR:-}" ]; then
    DEST=${XDG_DATA_HOME:-"$HOME/.local/share"}/applications
    mkdir -p "$DEST"
    "$VENV/bin/python" - "$ROOT" "$DEST" <<'PY'
from pathlib import Path
import sys
root, dest = map(Path, sys.argv[1:])
def quote(path):
    return '"' + str(path).replace('%', '%%').replace('"', '\\"') + '"'
entry = f"""[Desktop Entry]
Type=Application
Name=ZeraiME
Exec={quote(sys.executable)} {quote(root / 'main_qt.py')}
Path={root}
Icon={root / 'docs/identidad/zeraime-morado.png'}
Terminal=false
Categories=Development;
"""
(dest / 'zeraime.desktop').write_text(entry, encoding='utf-8')
PY
fi
printf '%s\n' "ZeraiME instalado en $VENV"
