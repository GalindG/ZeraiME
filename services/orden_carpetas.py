"""Vista previa y diario de movimientos reversibles dentro de una carpeta."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path, PureWindowsPath
import threading
import uuid

from services.run_context import comprobar
from utils.atomic_store import escribir_json


_lock = threading.RLock()
_MAX_ARCHIVOS = 2000


@contextmanager
def _lock_cross_proceso(diarios):
    """Bloqueo entre procesos (además del threading) para el diario WAL."""
    ruta = Path(diarios) / ".lock"
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        fh = open(ruta, "a+")
    except OSError:
        yield
        return
    try:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        except OSError:
            pass
        yield
    finally:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


def _identidad(path):
    st = path.stat()
    return {"tamano": st.st_size, "mtime_ns": st.st_mtime_ns, "ino": st.st_ino, "dev": st.st_dev}


def _ruta(base, rel):
    if not isinstance(rel, str):
        raise ValueError("Ruta inválida.")
    ruta = PureWindowsPath(rel)
    if ruta.drive or ruta.root or not ruta.parts:
        raise ValueError(f"Ruta fuera de la carpeta: {rel}")
    destino = base
    for parte in ruta.parts:
        if parte in (".", "..") or parte[-1:] in (" ", ".") or any(c in parte for c in ':*?"<>|'):
            raise ValueError(f"Componente de ruta inválido: {parte}")
        destino = destino / parte
        if destino.is_symlink() or (hasattr(destino, "is_junction") and destino.is_junction()):
            raise ValueError(f"Enlace excluido: {rel}")
    return destino


def inventario(carpeta, recursivo=False):
    base = Path(carpeta).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Selecciona una carpeta.")
    resultado = {}
    for actual, carpetas, archivos in os.walk(base, followlinks=False):
        comprobar()
        carpetas[:] = sorted(d for d in carpetas if recursivo and
            not (Path(actual) / d).is_symlink() and not (Path(actual) / d).is_junction())
        for nombre in sorted(archivos):
            path = Path(actual) / nombre
            if path.is_symlink() or not path.is_file():
                continue
            resultado[path.relative_to(base).as_posix()] = _identidad(path)
            if len(resultado) > _MAX_ARCHIVOS:
                raise ValueError("Hay más de 2000 archivos. Elige una carpeta menor o excluye subcarpetas.")
    return base, resultado


def previsualizar(base, foto, reglas):
    if not isinstance(reglas, list) or not reglas or len(reglas) > 30:
        raise ValueError("Se necesitan entre 1 y 30 reglas de organización.")
    normalizadas = []
    for regla in reglas:
        if not isinstance(regla, dict) or set(regla) - {"extensiones", "contiene", "destino"}:
            raise ValueError("Regla de organización inválida.")
        extensiones = regla.get("extensiones", [])
        contiene = regla.get("contiene", "")
        carpeta = regla.get("destino")
        if (not isinstance(extensiones, list) or any(not isinstance(x, str) for x in extensiones)
                or not isinstance(contiene, str) or not isinstance(carpeta, str) or not carpeta.strip()):
            raise ValueError("La regla necesita un destino de carpeta y filtros válidos.")
        normalizadas.append(({x.lower().lstrip(".") for x in extensiones}, contiene.casefold(), carpeta))

    cambios, conflictos = [], []
    reservados = {rel.casefold() for rel in foto}
    for rel, estado in foto.items():
        source = Path(rel)
        extension = source.suffix.lower().lstrip(".")
        for extensiones, contiene, destino in normalizadas:
            if (extensiones and extension not in extensiones) or contiene not in source.name.casefold():
                continue
            destino = destino.replace("{tipo}", extension or "sin-extension").replace(
                "{año}", str(datetime.fromtimestamp(estado["mtime_ns"] / 1e9).year))
            target = _ruta(base, str(PureWindowsPath(destino) / source.name))
            to_rel = target.relative_to(base).as_posix()
            if to_rel.casefold() == rel.casefold():
                break
            if target.exists() or to_rel.casefold() in reservados:
                conflictos.append(f"{rel} → {to_rel}: destino ocupado")
            else:
                cambios.append({"origen": rel, "destino": to_rel, "identidad": estado, "estado": "pendiente"})
                reservados.add(to_rel.casefold())
            break
    return cambios, conflictos


def _coincide(path, identidad):
    try:
        return path.is_file() and not path.is_symlink() and _identidad(path) == identidad
    except OSError:
        return False


def _mover(origen, destino):
    if destino.exists():
        raise FileExistsError(f"Destino ocupado: {destino.name}")
    if os.name == "nt":
        origen.rename(destino)
    else:
        os.link(origen, destino)
        origen.unlink()


def aplicar(base, foto, movimientos, diarios):
    ruta = Path(diarios) / (uuid.uuid4().hex + ".json")
    datos = {"version": 1, "carpeta": str(base), "antes": foto,
             "movimientos": movimientos, "estado": "aplicando", "pendiente": None,
             "carpetas_creadas": []}
    with _lock, _lock_cross_proceso(diarios):
        escribir_json(ruta, datos)
        try:
            for i, item in enumerate(movimientos):
                comprobar()
                origen = _ruta(base, item["origen"])
                destino = _ruta(base, item["destino"])
                if not _coincide(origen, item["identidad"]) or destino.exists():
                    raise ValueError(f"Cambió el origen o destino de {item['origen']}.")
                carpetas = []
                padre = destino.parent
                while padre != base and not padre.exists():
                    carpetas.append(padre)
                    padre = padre.parent
                for carpeta in reversed(carpetas):
                    carpeta.mkdir()
                    datos["carpetas_creadas"].append({
                        "ruta": carpeta.relative_to(base).as_posix(), "ino": carpeta.stat().st_ino})
                    escribir_json(ruta, datos)
                datos["pendiente"] = {"indice": i, "deshacer": False}
                escribir_json(ruta, datos)
                _mover(origen, destino)
                item["estado"] = "movido"
                datos["pendiente"] = None
                escribir_json(ruta, datos)
            datos["estado"] = "aplicado"
        except (OSError, ValueError, RuntimeError) as exc:
            datos["estado"] = "interrumpido"
            datos["error"] = str(exc)
        escribir_json(ruta, datos)
    return ruta, datos


def _conciliar(datos, base):
    pendiente = datos.get("pendiente")
    if not pendiente:
        return
    item = datos["movimientos"][pendiente["indice"]]
    origen, destino = (_ruta(base, item[k]) for k in ("origen", "destino"))
    firma = item["identidad"]
    if _coincide(destino, firma) and not origen.exists():
        item["estado"] = "movido"
    elif _coincide(origen, firma) and not destino.exists():
        item["estado"] = "revertido" if pendiente["deshacer"] else "pendiente"
    else:
        item["estado"] = "conflicto"
    datos["pendiente"] = None


def resolver_diario(ruta, deshacer):
    ruta = Path(ruta)
    with _lock, _lock_cross_proceso(ruta.parent):
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        base = Path(datos["carpeta"]).resolve(strict=True)
        if datos["estado"] in ("conservado", "revertido"):
            return datos
        _conciliar(datos, base)
        errores = [m["origen"] for m in datos["movimientos"] if m["estado"] == "conflicto"]
        if deshacer:
            for i in reversed(range(len(datos["movimientos"]))):
                item = datos["movimientos"][i]
                if item["estado"] != "movido":
                    continue
                try:
                    origen, destino = (_ruta(base, item[k]) for k in ("origen", "destino"))
                    if not _coincide(destino, item["identidad"]) or origen.exists():
                        errores.append(item["origen"])
                        continue
                    datos["pendiente"] = {"indice": i, "deshacer": True}
                    escribir_json(ruta, datos)
                    _mover(destino, origen)
                    item["estado"] = "revertido"
                    datos["pendiente"] = None
                    escribir_json(ruta, datos)
                except (OSError, ValueError):
                    errores.append(item["origen"])
                    _conciliar(datos, base)
            for carpeta in reversed(datos["carpetas_creadas"]):
                try:
                    path = _ruta(base, carpeta["ruta"])
                    if path.stat().st_ino == carpeta["ino"]:
                        path.rmdir()
                except (OSError, ValueError):
                    pass
        datos["conflictos"] = errores
        datos["estado"] = "conflicto" if errores else "revertido" if deshacer else "conservado"
        escribir_json(ruta, datos)
        return datos


def recuperables(diarios):
    for ruta in Path(diarios).glob("*.json"):
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            if datos["estado"] not in ("conservado", "revertido"):
                yield ruta, datos
        except (OSError, ValueError, KeyError):
            continue
