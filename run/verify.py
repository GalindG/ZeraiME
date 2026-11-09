"""Regresión compacta: python run/verify.py [tests.test_api_mode ...]."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    started = time.monotonic()
    output, details = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        loader = unittest.defaultTestLoader
        suite = (loader.loadTestsFromNames(sys.argv[1:]) if len(sys.argv) > 1
                 else loader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT)))
        result = unittest.TextTestRunner(stream=details, verbosity=0).run(suite)
    report = {
        "tests": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        "failures": len(result.failures), "errors": len(result.errors),
        "skipped": len(result.skipped), "seconds": round(time.monotonic() - started, 2),
    }
    print(json.dumps(report))
    for test, reason in result.skipped:
        print("SKIP", test.id(), reason)
    for test, trace in result.failures + result.errors:
        print(test.id(), trace)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
