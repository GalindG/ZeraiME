"""Piezas auditadas para reparar entregas de edición de texto sin ejecutar borradores."""
from pathlib import Path
import re

from services.banco_visual import insertar

BASE = Path(__file__).with_name("componentes")


def contrato_editor(s):
    return ("sin componentes" not in s and
            any(x in s for x in ("bloc de notas", "notepad", "editor de texto")) and
            all(x in s for x in ("txt", "guardar", "abrir", "reemplaz", "fuente", "tamano", "stats")))


def defectos_editor(html):
    requisitos = {
        "editor": r"<textarea\b", "abrir": r"\.text\s*\(|FileReader",
        "guardar": r"\bdownload\b", "atajo": r"ctrlKey",
        "fuente": r"fontFamily", "tamaño": r"fontSize",
        "reemplazo": r"\.replace(?:All)?\(|\.join\(",
        "ajuste": r"\.wrap\s*=|\.whiteSpace\s*=",
        "estadísticas": r"""fetch\s*\(\s*['"]/stats['"]""",
        "actualización": r"""oninput|addEventListener\s*\(\s*['"]input""",
        "documento completo": r"</html>",
    }
    return [k for k, patron in requisitos.items() if not re.search(patron, html, re.I)]


def editor(texto, propuesta="", colores=()):
    html = (BASE/"editor.html").read_text(encoding="utf8")
    # Conserva los ajustes visuales del modelo, nunca inserta su JS defectuoso.
    titulo = re.search(r"<title>([\w .·—–-]{2,75})</title>", propuesta, re.I)
    if titulo:
        html = html.replace("Bloc de notas · Aero azul", titulo[1])
    marca = re.search(r"(?:<!--|/\*)\s*z-kit:\s*([\w ]{1,60})\s*(?:-->|\*/)", propuesta)
    if marca:
        html = html.replace("/*z-kit*/", "/* z-kit: "+marca[1].strip()+" */\n/*z-kit*/")
    return insertar(html, texto, colores)


def puerto_stats(texto):
    host = re.search(r"\b127\.0\.0\.1:(\d{1,5})\b", texto)
    if (host and 1024 <= int(host[1]) <= 65535 and "sin componentes" not in texto.lower()
            and all(x in texto.lower() for x in ("index.html", "post /stats", "words", "chars", "lines", "2 mib"))
            and "get /" in texto.lower()):
        return int(host[1])


def servidor(puerto, incrustar=False):
    fuente = (BASE/"http_texto.rs").read_text(encoding="utf8")
    if not incrustar:
        fuente = fuente.replace('include_bytes!("index.html")', '&std::fs::read("index.html")?')
    return fuente.replace("127.0.0.1:18761", f"127.0.0.1:{puerto}")


def prueba(puerto):
    return (BASE/"prueba_editor.py").read_text(encoding="utf8").replace(
        "127.0.0.1:18761", f"127.0.0.1:{puerto}")


def verificar(destino, fuente, puerto, compilador, visible=False):
    """Solo ejecuta Rust del banco. Prueba una copia temporal del par exacto."""
    import os
    import subprocess
    import sys
    import tempfile
    import time
    import socket
    import shutil

    if fuente != servidor(puerto):
        return ""
    pagina = destino/"index.html"
    if not pagina.is_file() or pagina.is_symlink() or pagina.stat().st_size > 500000:
        return ""
    html = pagina.read_text(encoding="utf8")
    if html != editor("Aero azul", html):
        return ""
    tests = destino/"tests"
    if tests.exists() or tests.is_symlink():
        return ""
    env = os.environ.copy()
    rust = Path(compilador).resolve().parent
    linker = rust.parent/"lib/rustlib/x86_64-pc-windows-gnu/bin"
    if os.name == "nt" and linker.is_dir():
        env["PATH"] = os.pathsep.join([str(rust),str(linker),env["PATH"]])
    with tempfile.TemporaryDirectory(prefix="ZeraiME-editor-") as td:
        base = Path(td)
        (base/"index.html").write_text(html,encoding="utf8")
        (base/"main.rs").write_text(fuente,encoding="utf8")
        (base/"prueba_visual.py").write_text(prueba(puerto),encoding="utf8")
        opts = dict(cwd=td, env=env, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        exe = "BlocAero.exe" if os.name=="nt" else "BlocAero"
        def ejecutar(*args, limite=45):
            return subprocess.run(args, **opts, timeout=limite, capture_output=True,
                                  text=True, encoding="utf8", errors="replace", check=True)
        ejecutar(compilador,"--edition=2021","main.rs","--test","-o",exe)
        ejecutar(str(base/exe))
        ejecutar(compilador,"--edition=2021","main.rs","-o",exe)
        with subprocess.Popen([str(base/exe)], **opts, stdout=subprocess.DEVNULL) as proc:
            try:
                for _ in range(60):
                    if proc.poll() is not None:
                        raise OSError("No se pudo iniciar el servidor local")
                    try:
                        with socket.create_connection(("127.0.0.1",puerto),timeout=.2):
                            break
                    except OSError:
                        time.sleep(.05)
                else:
                    raise OSError("El servidor no respondió")
                resultado = ejecutar(sys.executable,"-X","utf8","-I","prueba_visual.py",
                                     *(["--visible"] if visible else []),limite=90)
            finally:
                proc.terminate()
                proc.wait(timeout=5)
        tests.mkdir()
        for archivo in ("prueba_visual.py","prueba_visual.png"):
            shutil.copyfile(base/archivo,tests/archivo)
        (tests/"resultado.txt").write_text(resultado.stdout,encoding="utf8")
        if not (destino/exe).exists() and not (destino/exe).is_symlink():
            with (destino/exe).open("xb") as out:
                out.write((base/exe).read_bytes())
            if os.name!="nt":
                (destino/exe).chmod(0o755)
        return "Pasaron las pruebas de Rust y la prueba visual del editor."
