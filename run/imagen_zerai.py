"""Construye, exporta o importa la imagen de comprobación sin iniciar ZeraiME."""

import argparse
import gzip
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import quality_gate as gate
from services import quality_image


def docker(*args, **kw):
    subprocess.run(["docker", *args], check=True, **kw)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    acciones = parser.add_mutually_exclusive_group(required=True)
    acciones.add_argument("--construir", action="store_true")
    acciones.add_argument("--exportar", type=Path, metavar="ARCHIVO.tar.gz")
    acciones.add_argument("--importar", type=Path, metavar="ARCHIVO.tar.gz")
    args = parser.parse_args()
    sha = quality_image.source_hash()
    tag = f"zeraime-quality:src-{sha}"
    if args.construir:
        docker(
            "build",
            "--label",
            f"zeraime.source_sha={sha}",
            "-t",
            tag,
            "-t",
            gate.IMAGEN,
            str(Path(__file__).resolve().parents[1] / "docker" / "quality-gate"),
        )
    if args.importar:
        path = args.importar
        if digest(path) != Path(str(path) + ".sha256").read_text().strip():
            raise SystemExit("El archivo no coincide con su suma SHA-256.")
        docker("load", "-i", str(path))
        docker("tag", tag, gate.IMAGEN)
    if not gate.imagen_fresca():
        raise SystemExit("La imagen no corresponde con esta versión de ZeraiME.")
    if args.exportar:
        path = args.exportar
        docker("tag", gate.IMAGEN, tag)
        path.parent.mkdir(parents=True, exist_ok=True)
        parcial = path.with_name(path.name + ".part")
        if path.exists() or Path(str(path) + ".sha256").exists():
            raise SystemExit("Elige un archivo de destino nuevo.")
        with (
            gzip.open(parcial, "xb", compresslevel=1) as gz,
            subprocess.Popen(["docker", "save", tag], stdout=subprocess.PIPE) as proc,
        ):
            shutil.copyfileobj(proc.stdout, gz, 1024 * 1024)
            if proc.wait():
                raise SystemExit("No se pudo exportar la imagen.")
        parcial.rename(path)
        Path(str(path) + ".sha256").write_text(digest(path) + "\n", encoding="ascii")
    print(tag)


if __name__ == "__main__":
    main()
