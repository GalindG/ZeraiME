"""Compatibilidad: permite ejecutar ZeraiME\\run\\_tests.py."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run_tests import main


if __name__ == "__main__":
    raise SystemExit(main())
