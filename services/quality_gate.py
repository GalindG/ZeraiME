"""Quality Gate externo (Docker) para el código generado."""
from pathlib import Path
from services import quality_image
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

from services import docker_control

IMAGEN = "zeraime-quality:latest"
MARCA = "__ZERAI_QUALITY__"
FIN = "__ZERAI_END__"
_CACHE = {"imagen": 0.0, "ok": False, "fresca": None, "sha": ""}


def _raiz(workspace=None):
    if workspace:
        return Path(workspace).resolve()
    try:
        from utils.workspace import ruta_base
        return Path(ruta_base()).resolve()
    except Exception:
        return Path.cwd().resolve()


def _relativos(root, archivos):
    salida = []
    for a in archivos or []:
        try:
            p = Path(a)
            if not p.is_absolute():
                p = root / p
            salida.append(str(p.resolve().relative_to(root)).replace("\\", "/"))
        except Exception:
            continue
    return salida


def imagen_instalada(timeout=6):
    ahora = time.monotonic()
    if ahora - _CACHE["imagen"] < 8:
        return _CACHE["ok"]
    r = docker_control.ejecutar_docker(
        ["image", "inspect", IMAGEN, "--format", "{{.Id}}"], timeout=timeout)
    _CACHE["imagen"] = ahora
    _CACHE["ok"] = bool(r and r.returncode == 0)
    return _CACHE["ok"]


def _sha_fuente():
    if _CACHE.get("sha"):
        return _CACHE["sha"]
    _CACHE["sha"] = quality_image.source_hash()
    return _CACHE["sha"]


def imagen_fresca(timeout=6):
    if not imagen_instalada(timeout):
        return False
    r = docker_control.ejecutar_docker(
        ["image", "inspect", IMAGEN, "--format",
         '{{ index .Config.Labels "zeraime.source_sha" }}'],
        timeout=timeout)
    actual = (getattr(r, "stdout", "") or "").strip() if r else ""
    _CACHE["fresca"] = bool(r and r.returncode == 0 and actual == _sha_fuente())
    return _CACHE["fresca"]


def estado():
    return {
        "docker": docker_control.docker_disponible(),
        "imagen": imagen_instalada(),
        "imagen_fresca": imagen_fresca(),
        "imagen_nombre": IMAGEN,
    }


def _parsear(salida):
    if MARCA not in salida:
        return None
    crudo = salida.split(MARCA, 1)[1]
    if FIN in crudo:
        crudo = crudo.split(FIN, 1)[0]
    inicio = crudo.find("{")
    if inicio < 0:
        return None
    try:
        return json.loads(crudo[inicio:])
    except Exception:
        return None


def _fallback_host(root, files, mode):
    problemas, pasos = [], []
    archivos = files or []
    if not archivos:
        archivos = [str(p.relative_to(root)).replace("\\", "/")
                    for p in root.rglob("*") if p.is_file()
                    and p.suffix.lower() in (".py", ".js", ".html", ".css")]
    for rel in archivos[:80]:
        p = root / rel
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext == ".py":
            r = subprocess.run(
                [sys.executable, "-I", "-S", "-c",
                 "import sys; p=sys.argv[1]; compile(open(p,'rb').read(), p, 'exec')", str(p)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = r.returncode == 0
            pasos.append({"nombre": f"Python {rel}", "ok": ok,
                          "detalle": (r.stderr or "")[:500]})
            if not ok:
                problemas.append(f"{rel}: {(r.stderr or '')[:300]}")
        elif ext in (".js", ".mjs", ".cjs") and shutil.which("node"):
            r = subprocess.run(
                ["node", "--check", str(p)], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=30,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ok = r.returncode == 0
            pasos.append({"nombre": f"JS {rel}", "ok": ok,
                          "detalle": (r.stderr or "")[:500]})
            if not ok:
                problemas.append(f"{rel}: {(r.stderr or '')[:300]}")
    estatico = Path(__file__).resolve().parents[1] / "docker" / "quality-gate" / "static_checks.py"
    if estatico.is_file():
        comando = [sys.executable, str(estatico), "--root", str(root)]
        if files:
            comando += ["--files", *files]
        r = subprocess.run(
            comando,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            datos = json.loads((r.stdout or "{}").strip().splitlines()[-1])
        except Exception:
            datos = {}
        pasos.append({"nombre": "Consistencia HTML/JS",
                      "ok": bool(datos.get("ok", r.returncode == 0)),
                      "detalle": (r.stdout or "")[:800]})
        problemas.extend(datos.get("problemas") or [])
    return {
        "ok": not problemas, "modo": mode, "fallback": True,
        "problemas": problemas[:30], "pasos": pasos, "capturas": [],
    }


def _ejecutar_contenedor(root, files, mode, timeout=90):
    if not (docker_control.docker_disponible() and imagen_instalada()):
        return None
    nombre = "zeraime-" + uuid.uuid4().hex
    args = [
        "run", "--rm", "--name", nombre, "--pull=never", "--network", "none",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256",
        "--cpus=2", "--memory=2g", "--read-only", "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=768m",
        "--shm-size=128m","--ulimit","fsize=134217728:134217728",
        "-v", f"{root}:/workspace:ro", "-w", "/workspace",
        IMAGEN, "--root", "/workspace", "--mode", mode,
    ]
    # Los directorios privados (0700) en Linux conservan el UID del anfitrión.
    # Si se lanza como root, conservar el usuario sin privilegios de la imagen.
    if sys.platform.startswith("linux") and os.getuid() != 0:
        args[1:1] = ["--user", f"{os.getuid()}:{os.getgid()}"]
    if files:
        args += ["--files", *["/workspace/" + f for f in files]]
    r = docker_control.ejecutar_docker(args, timeout=timeout)
    if not r:
        docker_control.ejecutar_docker(["rm","-f",nombre],timeout=10)
        return None
    datos = _parsear((r.stdout or "") + "\n" + (r.stderr or ""))
    if not isinstance(datos,dict) or not isinstance(datos.get("pasos"),list):
        return None
    datos["docker"] = True
    if r.returncode and datos.get("ok"):
        datos["ok"]=False
        datos.setdefault("problemas",[]).append(f"El contenedor terminó con código {r.returncode}.")
    return datos


def _avisar(tr, texto, paso=None):
    if tr is None:
        return
    try:
        tr.aviso(texto, paso)
    except Exception:
        pass


def _verificar(tr, datos, paso=None):
    if tr is None:
        return
    try:
        tr.verificacion(
            bool(datos.get("ok")),
            f"Quality gate ({datos.get('modo', '?')}): "
            f"{len(datos.get('problemas') or [])} problema(s)",
            paso,
        )
    except Exception:
        pass
    for p in (datos.get("problemas") or [])[:6]:
        _avisar(tr, f"[calidad] {p}", paso)


def gate(workspace, archivos=None, mode="fast", tr=None, paso=None,
         timeout=None):
    root = _raiz(workspace)
    files = _relativos(root, archivos)
    from services.run_context import actual
    run = actual()
    cfg = run.config if run else {}
    modo = cfg.get("modo_motor")
    api = modo == "API" or (not modo and cfg.get("modo_api_codigo"))
    disponible = not api and docker_control.docker_disponible()
    if not disponible and modo in ("Local","Híbrido") and shutil.which("docker") and os.name=="nt":
        disponible = docker_control.asegurar_docker()
    docker_listo = disponible and imagen_fresca()
    if disponible and not docker_listo and modo in ("Local", "Híbrido"):
        _avisar(tr, "[calidad] Comprobando imagen de ZeraiME en GHCR…", paso)
        if quality_image.pull(IMAGEN, _sha_fuente(), lambda: instalar_imagen(lambda msg: _avisar(tr, msg, paso))):
            _CACHE["imagen"] = 0.0
            docker_listo = imagen_fresca()
    if disponible and not docker_listo:
        _avisar(tr, "[calidad] Imagen no disponible. Se usarán verificaciones del equipo.", paso)
    datos = None
    if docker_listo:
        datos = _ejecutar_contenedor(
            root, files, mode, timeout or (180 if mode == "complete" else 75))
        if datos is None and mode=="complete":
            datos = {"ok":False,"modo":mode,"docker":True,"pasos":[],
                     "problemas":["Docker no devolvió el informe completo. Se omitió ejecutar el proyecto en el equipo."]}
    if datos is None:
        if docker_listo:
            _avisar(tr, "[calidad] Falló el contenedor. Comprobación parcial en el equipo.", paso)
        datos = _fallback_host(root, files, mode)
        if not docker_listo:
            _avisar(tr, "[calidad] Gate local aplicado.", paso)
    _verificar(tr, datos, paso)
    return datos


def verificar_tras_escritura(workspace, archivos, tr=None, paso=None):
    from services import quality_rules
    root = _raiz(workspace)
    datos = gate(root, archivos, mode="fast", tr=tr, paso=paso)
    reparaciones = []
    if not datos.get("ok"):
        reparaciones = quality_rules.reparar(root, datos.get("problemas") or [])
        if reparaciones:
            for rep in reparaciones:
                _avisar(tr, f"[calidad] Python reparó {rep['archivo']}: "
                            f"{rep['descripcion']}", paso)
            datos = gate(root, archivos, mode="fast", tr=tr, paso=paso)
    return bool(datos.get("ok")), datos.get("problemas") or [], reparaciones


def gate_completo(workspace, archivos=None, tr=None, paso=None):
    return gate(workspace, archivos, mode="complete", tr=tr, paso=paso)


def instalar_imagen(progreso=None):
    raiz = Path(__file__).resolve().parents[1]
    dockerfile = raiz / "docker" / "quality-gate"
    if progreso:
        try:
            progreso("Construyendo imagen zeraime-quality…")
        except Exception:
            pass
    r = docker_control.ejecutar_docker(
        ["build", "-t", IMAGEN,
         "--label", f"zeraime.source_sha={_sha_fuente()}",
         str(dockerfile)], timeout=1800)
    ok = bool(r and r.returncode == 0)
    _CACHE["imagen"] = 0.0
    _CACHE["fresca"] = ok
    if progreso:
        try:
            progreso("Imagen lista" if ok else "No se pudo construir la imagen")
        except Exception:
            pass
    return ok
