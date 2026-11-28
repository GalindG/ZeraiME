"""Utilidades de archivos con permisos: conversión, lotes, hashes y comprimidos."""
import hashlib
import os
import shutil
import zipfile
from pathlib import Path

from utils.workspace import ruta_base


def _expandir(ruta):
    return Path(os.path.expandvars(os.path.expanduser(str(ruta or ""))))


def resolver_entrada(ruta):
    p = _expandir(ruta)
    if not p.is_absolute():
        p = Path(ruta_base()) / p
    p = p.resolve()
    try:
        dentro = p.is_relative_to(Path(ruta_base()).resolve())
    except ValueError:
        dentro = False
    from services.pdf_sesion import es_archivo_de_trabajo
    if not dentro and not es_archivo_de_trabajo(p):
        from services.confirmaciones import autorizar
        if not autorizar("leer_externo", {"ruta": str(p)}):
            raise PermissionError("El usuario no autorizó leer fuera del proyecto.")
    if not p.exists():
        raise FileNotFoundError(f"No existe: {p}")
    return p


def resolver_salida(ruta):
    p = _expandir(ruta)
    if not p.is_absolute():
        p = Path(ruta_base()) / p
    p = p.resolve()
    try:
        dentro = p.is_relative_to(Path(ruta_base()).resolve())
    except ValueError:
        dentro = False
    from services.pdf_sesion import es_archivo_de_trabajo
    if not dentro and not es_archivo_de_trabajo(p):
        from services.confirmaciones import autorizar
        if not autorizar("escribir_externo", {"ruta": str(p)}):
            raise PermissionError("El usuario no autorizó escribir fuera del proyecto.")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def destino_unico(destino):
    destino = Path(destino)
    if not destino.exists():
        return destino
    i = 2
    while i < 1000:
        candidato = destino.with_name(f"{destino.stem}_{i}{destino.suffix}")
        if not candidato.exists():
            return candidato
        i += 1
    raise FileExistsError(f"No pude elegir un nombre libre para {destino}")


def hash_archivo(ruta, algoritmo="sha256"):
    h = hashlib.new(algoritmo)
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def duplicados(carpeta, tamano_minimo=1):
    base = resolver_entrada(carpeta)
    grupos = {}
    for ruta in base.rglob("*"):
        if not ruta.is_file() or ruta.stat().st_size < tamano_minimo:
            continue
        try:
            huella = hash_archivo(ruta, "sha1")
        except OSError:
            continue
        grupos.setdefault(huella, []).append(ruta)
    return [lista for lista in grupos.values() if len(lista) > 1]


def renombrar_lote(carpeta, buscar="", reemplazar="", prefijo="", sufijo="", desde=1):
    base = resolver_entrada(carpeta)
    archivos = sorted(p for p in base.iterdir() if p.is_file())
    cambios = []
    for i, ruta in enumerate(archivos, start=desde):
        nombre = ruta.stem
        if buscar:
            nombre = nombre.replace(buscar, reemplazar)
        nuevo = f"{prefijo}{nombre}{sufijo}{ruta.suffix}"
        destino = base / nuevo
        if destino == ruta:
            continue
        destino = destino_unico(destino)
        ruta.rename(destino)
        cambios.append((ruta.name, destino.name))
    return cambios


def comprimir_zip(origenes, destino):
    destino = resolver_salida(destino)
    if destino.suffix.lower() != ".zip":
        destino = destino.with_suffix(".zip")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for origen in origenes:
            p = resolver_entrada(origen)
            if p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        z.write(f, p.name / f.relative_to(p))
            else:
                z.write(p, p.name)
    return destino


def descomprimir(archivo, carpeta_destino):
    origen = resolver_entrada(archivo)
    destino = resolver_salida(carpeta_destino)
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(origen) as z:
        z.extractall(destino)
    return destino


def uso_disco(carpeta):
    base = resolver_entrada(carpeta)
    total = 0
    archivos = 0
    for ruta in base.rglob("*"):
        if ruta.is_file():
            try:
                total += ruta.stat().st_size
                archivos += 1
            except OSError:
                pass
    return {"carpeta": str(base), "archivos": archivos, "bytes": total,
            "mb": round(total / 1e6, 2)}


def limpiar_temporales(carpeta):
    base = resolver_entrada(carpeta)
    borrados = []
    for ruta in base.iterdir():
        if ruta.is_file() and ruta.suffix.lower() in (".tmp", ".temp", ".log", ".bak"):
            try:
                ruta.unlink()
                borrados.append(ruta.name)
            except OSError:
                pass
    return borrados


def copiar_arbol(origen, destino):
    src = resolver_entrada(origen)
    dst = resolver_salida(destino)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return dst


def _h_duplicados(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        grupos = duplicados(p.get("carpeta") or p.get("ruta") or ".",
                            int(p.get("minimo") or 1))
        if not grupos:
            return "No encontré duplicados."
        lineas = [f"Duplicados: {len(grupos)} grupos"]
        for grupo in grupos[:30]:
            lineas.append(" | ".join(str(g) for g in grupo))
        return "\n".join(lineas)
    except Exception as exc:
        return f"ERROR duplicados: {exc}"


def _h_renombrar_lote(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        cambios = renombrar_lote(
            p.get("carpeta") or p.get("ruta") or ".",
            p.get("buscar") or "", p.get("reemplazar") or "",
            p.get("prefijo") or "", p.get("sufijo") or "",
            int(p.get("desde") or 1))
        return f"OK renombrados: {len(cambios)}" + (
            "\n" + "\n".join(f"{a} -> {b}" for a, b in cambios[:30]) if cambios else "")
    except Exception as exc:
        return f"ERROR renombrar: {exc}"


def _h_zip(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        origenes = p.get("origenes") or p.get("archivos") or []
        if isinstance(origenes, str):
            origenes = [x.strip() for x in origenes.split(";") if x.strip()]
        destino = comprimir_zip(origenes, p.get("destino") or p.get("salida") or "salida.zip")
        return f"OK ZIP: {destino}"
    except Exception as exc:
        return f"ERROR ZIP: {exc}"


def _h_unzip(p):
    from services.tools.avanzado import exigir
    try:
        exigir()
        destino = descomprimir(p.get("archivo") or p.get("origen"),
                               p.get("destino") or p.get("carpeta") or ".")
        return f"OK extraído en: {destino}"
    except Exception as exc:
        return f"ERROR descomprimir: {exc}"


def _h_hash(p):
    try:
        ruta = resolver_entrada(p.get("archivo") or p.get("ruta") or p.get("nombre"))
        return f"{hash_archivo(ruta, p.get('algoritmo') or 'sha256')}  {ruta}"
    except Exception as exc:
        return f"ERROR hash: {exc}"


def _h_uso_disco(p):
    try:
        datos = uso_disco(p.get("carpeta") or p.get("ruta") or ".")
        return (f"{datos['carpeta']}: {datos['archivos']} archivos, "
                f"{datos['mb']} MB")
    except Exception as exc:
        return f"ERROR uso de disco: {exc}"
