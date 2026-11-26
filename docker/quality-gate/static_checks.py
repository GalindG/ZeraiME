"""Chequeos cruzados HTML/JS para el quality gate."""
import argparse
import json
import os
import re
from pathlib import Path

MAX_ARCHIVOS = 120
EXT = {".html", ".htm", ".js", ".mjs", ".cjs", ".css"}
INTERACTIVO = re.compile(
    r'(class|id)\s*=\s*["\'][^"\']*(cell|tile|square|board|btn|button|'
    r'casilla|tecla|key|pad)[^"\']*["\']', re.IGNORECASE)
FUNCION = re.compile(
    r"(?:function\s+([A-Za-z_$][\w$]*)\s*\(|(?:const|let|var)\s+"
    r"([A-Za-z_$][\w$]*)\s*=\s*(?:function|\([^)]*\)\s*=>))")
HANDLER = re.compile(r"(handle|on[a-z]|click|mover|jugar|colocar|tocar|presionar)",
                     re.IGNORECASE)
ENLACE = re.compile(
    r"(?:addEventListener\s*\(\s*[\"'](?:click|pointerdown|mousedown|touchstart)[\"']"
    r"|onclick\s*=|onclick\s*=\s*[\"'])")


def _leer(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _linea(texto, pos):
    return texto.count("\n", 0, pos) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/workspace")
    ap.add_argument("--files", nargs="*", default=[])
    ns = ap.parse_args()
    root = Path(ns.root).resolve()
    htmls, scripts, estilos = {}, {}, {}
    candidatos = []
    if ns.files:
        for raw in ns.files:
            p = Path(raw)
            if not p.is_absolute():
                p = root / p
            try:
                p = p.resolve()
                p.relative_to(root)
            except (OSError, ValueError):
                continue
            if p.is_file() and p.suffix.lower() in EXT:
                candidatos.append(p)
    else:
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in {
                ".git", ".venv", "node_modules", "cache", "__pycache__",
                "dist", "build", ".idea",
            }]
            for name in files:
                p = Path(base) / name
                if p.suffix.lower() in EXT:
                    candidatos.append(p)
    for p in candidatos[:MAX_ARCHIVOS]:
        texto = _leer(p)
        if not texto:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        if p.suffix.lower() in (".html", ".htm"):
            htmls[rel] = texto
        elif p.suffix.lower() in (".js", ".mjs", ".cjs"):
            scripts[rel] = texto
        else:
            estilos[rel] = texto

    problemas = []
    if not htmls and not scripts:
        print(json.dumps({"ok": True, "problemas": []}, ensure_ascii=False))
        return 0

    todo_html = "\n".join(htmls.values())
    ids = {}
    for m in re.finditer(r"<\s*(\w+)[^>]*\bid\s*=\s*[\"']([^\"']+)[\"']",
                         todo_html, re.IGNORECASE):
        ids.setdefault(m.group(2), m.group(1).lower())

    for nombre, texto in htmls.items():
        for m in re.finditer(r"<script[^>]+src\s*=\s*[\"']([^\"']+)[\"']",
                             texto, re.IGNORECASE):
            src = m.group(1)
            if src.startswith(("http://", "https://", "//", "data:")):
                continue
            rel = src.lstrip("/") if src.startswith("/") else os.path.join(
                os.path.dirname(nombre), src)
            if not (root / rel).exists() and not (root / src.lstrip("/")).exists():
                problemas.append(
                    f"{nombre}:{_linea(texto, m.start())}: carga {src!r} "
                    f"pero el archivo no existe.")

    for nombre, texto in scripts.items():
        for m in re.finditer(r"getElementById\(\s*[\"']([^\"']+)[\"']\s*\)", texto):
            ref = m.group(1)
            if ref not in ids:
                problemas.append(
                    f"{nombre}:{_linea(texto, m.start())}: usa "
                    f"getElementById({ref!r}) pero ningún HTML tiene ese id.")

    bloques = {}
    for nombre, texto in list(htmls.items()) + list(scripts.items()):
        for m in re.finditer(r"<script[^>]*>(.*?)</script>", texto,
                             re.IGNORECASE | re.DOTALL):
            bloques[nombre] = bloques.get(nombre, "") + m.group(1) + "\n"
        if nombre in scripts:
            bloques[nombre] = bloques.get(nombre, "") + texto + "\n"

    for nombre, texto in bloques.items():
        definidas = {}
        for m in FUNCION.finditer(texto):
            funcion = m.group(1) or m.group(2)
            if funcion and HANDLER.search(funcion):
                definidas[funcion] = m.start()
        if not definidas:
            continue
        referencias = set(re.findall(
            r"(?:addEventListener\s*\([^,]+,\s*|onclick\s*=\s*[\"']?|"
            r"\b)([A-Za-z_$][\w$]*)", texto))
        enlazadas = set(re.findall(
            r"addEventListener\s*\(\s*[\"'][^\"']+[\"']\s*,\s*([A-Za-z_$][\w$]*)",
            texto))
        enlazadas |= set(re.findall(r"onclick\s*=\s*[\"']([A-Za-z_$][\w$]*)", texto))
        candidatos = bool(re.search(
            r"class\s*=\s*[\"'][^\"']*(cell|tile|square|casilla)|"
            r"id\s*=\s*[\"']cell|<button", todo_html, re.IGNORECASE))
        if not candidatos:
            continue
        for funcion, pos in definidas.items():
            if funcion not in enlazadas and funcion not in referencias:
                problemas.append(
                    f"{nombre}:{_linea(texto, pos)}: la función {funcion}() "
                    f"parece manejar clics pero no está enlazada con "
                    f"addEventListener/onclick; los clics no harán nada.")
            elif funcion not in enlazadas and funcion in referencias:
                if not ENLACE.search(texto) and "addEventListener" not in texto:
                    problemas.append(
                        f"{nombre}:{_linea(texto, pos)}: {funcion}() solo se "
                        f"menciona pero no se enlaza a ningún evento.")

    for nombre, texto in list(bloques.items()):
        for m in re.finditer(
                r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
                r"([A-Za-z_$][\w$]*)\.id\s*\.charAt\s*\(", texto):
            variable, elemento = m.group(1), m.group(2)
            if re.search(rf"\w+\s*\[\s*{re.escape(variable)}\s*\]", texto):
                problemas.append(
                    f"{nombre}:{_linea(texto, m.start())}: {variable} se obtiene "
                    f"como texto desde {elemento}.id y luego se usa como índice "
                    f"de array; usa Number(...) o parseInt(...) y revisa si los "
                    f"id empiezan en 1 (resta 1).")
        if re.search(r'id\s*=\s*["\']cell1["\']', todo_html, re.IGNORECASE):
            if re.search(r"\[\s*[A-Za-z_$][\w$]*\s*\]", texto):
                if not re.search(r"parseInt|Number\s*\(|-\s*1", texto):
                    problemas.append(
                        f"{nombre}: hay celdas con id cell1..cellN (base 1), "
                        f"pero el índice del array no se convierte ni se resta 1; "
                        f"la victoria/empate puede fallar aunque el clic responda.")

    vistos, unicos = set(), []
    for p in problemas:
        clave = p[:140]
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(p)
    print(json.dumps({"ok": not unicos, "problemas": unicos[:30]},
                     ensure_ascii=False))
    return 0 if not unicos else 2


if __name__ == "__main__":
    raise SystemExit(main())
