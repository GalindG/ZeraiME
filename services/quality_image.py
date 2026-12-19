"""Identidad de la imagen y descarga bajo demanda, una vez por proceso."""
from pathlib import Path
import hashlib
import threading

from services import docker_control

REGISTRY = "ghcr.io/galindg/zeraime-quality"
_lock = threading.Lock()
_attempted = set()


def source_hash():
    root = Path(__file__).resolve().parents[1] / "docker" / "quality-gate"
    digest = hashlib.sha256()
    for path in sorted(root.iterdir(), key=lambda p: p.name):
        if path.name == "Dockerfile" or path.suffix in {".js", ".py", ".json"}:
            digest.update(path.name.encode() + b"\0")
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def pull(image, sha, build):
    remote = f"{REGISTRY}:src-{sha}"
    with _lock:
        if remote in _attempted:
            return False
        _attempted.add(remote)
        for args in (["pull", remote], ["tag", remote, image]):
            r = docker_control.ejecutar_docker(args, timeout=900)
            if not r or r.returncode:
                return build()
        return True
