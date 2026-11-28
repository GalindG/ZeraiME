"""Mantiene una sola instancia de escritorio por carpeta de datos en Windows."""

from contextlib import contextmanager
from errno import EACCES
import os
from pathlib import Path
import sys
import time

from utils.paths_utils import get_appdata_dir


ARG_REINICIO = "--esperar-instancia-anterior"


@contextmanager
def instancia_unica():
    if os.name != "nt":
        yield True
        return

    import msvcrt

    # Un reinicio solicitado espera el cierre de la instancia que lo lanzó.
    limite = time.monotonic() + (10 if ARG_REINICIO in sys.argv else 0)
    with (Path(get_appdata_dir()) / "instancia.lock").open("a+b") as archivo:
        while True:
            archivo.seek(0)
            try:
                msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                if exc.errno != EACCES:
                    raise
                restante = limite - time.monotonic()
                if restante <= 0:
                    yield False
                    return
                time.sleep(min(restante, 0.1))
            else:
                break
        # Windows libera el bloqueo al cerrar el archivo o terminar el proceso.
        yield True
