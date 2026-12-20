"""Pruebas externas. Ejecutar únicamente sobre código revisado, en un entorno aislado."""
from pathlib import Path
import sys


def check(case):
    if case == "tramos":
        from tramos import compactar
        for xs, wanted in [([], []), ([7], [(7, 7)]), ([5, 1, 4, 1, 3], [(1, 1), (3, 5)]),
                           ([0, -2, 1, -1, 4, -1], [(-2, 1), (4, 4)])]:
            original = xs[:]
            assert compactar(xs) == wanted and xs == original
    elif case == "lotes":
        from lotes import dividir, version
        assert version() == 7
        assert dividir([1, 2, 3], 2) == [[1, 2], [3]]
        assert dividir([], 3) == []
        assert dividir([1, 2], 2) == [[1, 2]]
        assert dividir([1], 9) == [[1]]
        for size in (-1, 0):
            raises(dividir, [1], size)
    elif case == "saldo":
        from saldo import saldos
        assert saldos([]) == {}
        assert saldos([(" A ", 1), ("a", -1), ("   ", 9), (" X", -4)]) == {"x": -4}
        assert saldos([("Straße", 2), ("STRASSE", 5), ("b", 0)]) == {"strasse": 7}
    elif case == "etiquetas":
        from etiquetas import unicos, SEPARADOR
        assert SEPARADOR == "|" and unicos([]) == []
        xs = ["Z", "c", "z", "Straße", "STRASSE", "C", "a"]
        original = xs[:]
        assert unicos(xs) == ["Z", "c", "Straße", "a"] and xs == original
    elif case == "reloj":
        from reloj import minutos
        assert [minutos(t) for t in ("00:00", "23:59", "09:03")] == [0, 1439, 543]
        for bad in (None, 1, "", "2:04", "24:00", "09:60", "12:12\n", "１２:１２", "-1:10", "01:1 "):
            raises(minutos, bad)
    elif case == "paquete":
        import informe
        import medidas
        assert abs(medidas.celsius(32)) < 1e-8 and abs(medidas.celsius(212)-100) < 1e-8
        assert [informe.mostrar(f) for f in (-40, 98.6, 212)] == ["-40.0 °C", "37.0 °C", "100.0 °C"]
        calls = []
        sys.setprofile(lambda frame, event, arg: calls.append(frame.f_code) if event == "call" else None)
        try:
            informe.mostrar(65)
        finally:
            sys.setprofile(None)
        assert medidas.celsius.__code__ in calls
    else:
        raise ValueError(case)


def raises(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("Faltó ValueError")


if __name__ == "__main__":
    if not sys.flags.isolated or not __debug__:
        raise SystemExit("Usa python -I -B run/arena_checks.py CASO CARPETA revisando primero el código.")
    sys.path.append(str(Path(sys.argv[2]).resolve(strict=True)))
    check(sys.argv[1])
    print("OK")
