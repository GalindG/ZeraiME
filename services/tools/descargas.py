"""Descarga recursos HTTP al proyecto y publica el archivo al completarse."""
import hashlib
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlsplit

import requests

from services.confirmaciones import autorizar
from services.run_context import comprobar
from services.tools.result import ResultadoHerramienta
from utils.workspace import resolver_seguro


def _h_descargar(params):
    url = params["url"].strip()
    origen = urlsplit(url)
    if origen.scheme not in ("http", "https") or not origen.hostname or origen.username is not None:
        return ResultadoHerramienta(False, "ERROR: indica una URL HTTP o HTTPS sin credenciales incrustadas.", "invalido")

    ruta, base = resolver_seguro(params["destino"])
    if not ruta:
        from services.tools.archivos_util import resolver_salida
        try:
            ruta = resolver_salida(params["destino"])
        except PermissionError as exc:
            return ResultadoHerramienta(False, f"ERROR: {exc}", "invalido")
        base = ruta.parent
    if not ruta or ruta == base:
        return ResultadoHerramienta(False, "ERROR: el destino debe ser un archivo.", "invalido")
    base = Path(base).resolve()
    destino = Path(ruta).resolve()
    if not destino.is_relative_to(base):
        return ResultadoHerramienta(False, "ERROR: el destino apunta fuera del proyecto.", "invalido")
    reemplazar = params.get("reemplazar", False)
    if destino.is_dir() or (destino.exists() and not reemplazar):
        return ResultadoHerramienta(False, "ERROR: el destino ya existe. Elige otro o indica reemplazar.", "invalido")

    esperado = (params.get("sha256") or "").strip().lower()
    if esperado and not re.fullmatch(r"[0-9a-f]{64}", esperado):
        return ResultadoHerramienta(False, "ERROR: SHA-256 debe tener 64 dígitos hexadecimales.", "invalido")
    timeout = max(1, min(params.get("timeout") or 180, 900))
    if not autorizar("descargar", {"url": url, "destino": str(destino), "reemplazar": reemplazar,
                                   "sha256": esperado, "timeout": timeout}):
        return ResultadoHerramienta(False, "ERROR: el usuario no autorizó la descarga.")

    vence = time.monotonic() + timeout
    huella = hashlib.sha256()
    bytes_guardados = 0
    temporal = None
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with requests.get(url, stream=True, timeout=(min(10, timeout), min(30, timeout))) as respuesta:
            respuesta.raise_for_status()
            with tempfile.NamedTemporaryFile(dir=destino.parent, prefix=".descarga-", delete=False) as archivo:
                temporal = Path(archivo.name)
                for bloque in respuesta.iter_content(chunk_size=64 * 1024):
                    comprobar()
                    if time.monotonic() >= vence:
                        return ResultadoHerramienta(False, "TIMEOUT: se agotó el tiempo de descarga.", "timeout")
                    archivo.write(bloque)
                    huella.update(bloque)
                    bytes_guardados += len(bloque)
        comprobar()
        if time.monotonic() >= vence:
            return ResultadoHerramienta(False, "TIMEOUT: se agotó el tiempo de descarga.", "timeout")
        if esperado and huella.hexdigest() != esperado:
            return ResultadoHerramienta(False, "ERROR: el archivo recibido no coincide con el SHA-256 esperado.")
        if reemplazar:
            os.replace(temporal, destino)
        elif os.name == "nt":
            os.rename(temporal, destino)
        else:
            os.link(temporal, destino)
    except requests.HTTPError as exc:
        return ResultadoHerramienta(False, f"ERROR: el servidor de descarga respondió HTTP {exc.response.status_code}.")
    except requests.Timeout:
        return ResultadoHerramienta(False, "TIMEOUT: el servidor de descarga tardó demasiado.", "timeout")
    except requests.RequestException as exc:
        return ResultadoHerramienta(False, f"ERROR: la descarga se interrumpió ({type(exc).__name__}).")
    except FileExistsError:
        return ResultadoHerramienta(False, "ERROR: otro proceso creó el destino durante la descarga.")
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)

    relativo = destino.relative_to(base).as_posix()
    return ResultadoHerramienta(True, f"Descargado {relativo} ({bytes_guardados} bytes). SHA-256: {huella.hexdigest()}",
                                artefactos=(relativo,))
