from __future__ import annotations

import sys
import unittest
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "tests"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ResultadoDetallado(unittest.TextTestResult):
    def _nombre(self, test):
        return test.id()

    def addSuccess(self, test):
        super().addSuccess(test)
        print(f"[PASS] {self._nombre(test)}")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        print(f"[FAIL] {self._nombre(test)}")

    def addError(self, test, err):
        super().addError(test, err)
        print(f"[ERROR] {self._nombre(test)}")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        print(f"[SKIP] {self._nombre(test)}")
        print(f"       Motivo: {reason}")


class RunnerDetallado(unittest.TextTestRunner):
    resultclass = ResultadoDetallado


def main() -> int:
    print("=" * 90)
    print("ZERAI — TESTS")
    print("=" * 90)
    print(f"Python : {sys.executable}")
    print(f"Versión: {sys.version.split()[0]}")
    print(f"Proyecto: {ROOT}")
    print(f"Tests  : {TESTS}")
    print("=" * 90)
    print()

    if not TESTS.is_dir():
        print(f"[ERROR] No existe la carpeta de tests: {TESTS}")
        return 2

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS),
        pattern="test_*.py",
        top_level_dir=str(ROOT),
    )

    count = suite.countTestCases()
    print(f"Pruebas encontradas: {count}")
    print("-" * 90)

    runner = RunnerDetallado(
        verbosity=1,
        stream=sys.stdout,
        descriptions=True,
    )
    resultado = runner.run(suite)

    print()
    print("=" * 90)
    print("RESUMEN")
    print("=" * 90)
    print(f"TOTAL:  {resultado.testsRun}")
    print(f"PASS:   {resultado.testsRun - len(resultado.failures) - len(resultado.errors) - len(resultado.skipped)}")
    print(f"FAIL:   {len(resultado.failures)}")
    print(f"ERROR:  {len(resultado.errors)}")
    print(f"SKIP:   {len(resultado.skipped)}")
    print("=" * 90)

    if resultado.failures:
        print("\nFALLOS:")
        for test, _ in resultado.failures:
            print(f"  - {test.id()}")

    if resultado.errors:
        print("\nERRORES:")
        for test, _ in resultado.errors:
            print(f"  - {test.id()}")

    if resultado.skipped:
        print("\nOMITIDOS:")
        for test, reason in resultado.skipped:
            print(f"  - {test.id()}: {reason}")

    print()
    if resultado.wasSuccessful():
        print("RESULTADO: TODO LO EJECUTABLE PASÓ.")
        return 0

    print("RESULTADO: HAY PRUEBAS QUE FALLARON.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
