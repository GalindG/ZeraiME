"""Reparaciones deterministas para fallos web comunes."""
from pathlib import Path
import os
import re

INTERACTIVO = re.compile(
    r'class\s*=\s*["\'][^"\']*(cell|tile|square|casilla|board)[^"\']*["\']',
    re.IGNORECASE)
IDS_CELDA = re.compile(r'id\s*=\s*["\']cell(\d+)["\']', re.IGNORECASE)
FUNCION = re.compile(
    r"function\s+([A-Za-z_$][\w$]*)\s*\(|(?:const|let|var)\s+"
    r"([A-Za-z_$][\w$]*)\s*=\s*(?:function|\([^)]*\)\s*=>)")
HANDLER = re.compile(
    r"(handle|on[a-z]|click|mover|jugar|colocar|tocar|presionar)", re.IGNORECASE)


def _leer(p):
    return p.read_text(encoding="utf-8", errors="replace")


def _escribir(p, texto):
    tmp = p.with_suffix(p.suffix + ".zerai-tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, p)


def _htmls(root):
    return [p for p in root.rglob("*") if p.is_file()
            and p.suffix.lower() in (".html", ".htm")
            and "node_modules" not in p.parts]


def _selector_celdas(html):
    clases = re.findall(
        r'class\s*=\s*["\']([^"\']*(?:cell|tile|square|casilla)[^"\']*)["\']',
        html, re.IGNORECASE)
    if clases:
        clase = re.split(r"\s+", clases[0].strip())[0]
        if clase:
            return "." + clase
    if IDS_CELDA.search(html):
        return "[id^='cell']"
    return ".cell"


def _enlazar_handler(root, problemas):
    reparaciones = []
    for html_path in _htmls(root):
        html = _leer(html_path)
        if not INTERACTIVO.search(html):
            continue
        scripts = "\n".join(
            re.findall(r"<script[^>]*>(.*?)</script>", html,
                       re.IGNORECASE | re.DOTALL))
        para_js = [p for p in root.rglob("*.js") if p.is_file()
                   and "node_modules" not in p.parts]
        for p in para_js:
            scripts += "\n" + _leer(p)
        definidas = []
        for m in FUNCION.finditer(scripts):
            nombre = m.group(1) or m.group(2)
            if nombre and HANDLER.search(nombre):
                definidas.append(nombre)
        if len(definidas) != 1:
            continue
        nombre = definidas[0]
        if (re.search(rf"addEventListener\s*\([^,]+,\s*{re.escape(nombre)}\b", scripts)
                or re.search(rf"onclick\s*=\s*[\"']\s*{re.escape(nombre)}\s*\(", scripts)):
            continue
        selector = _selector_celdas(html)
        bloque = (
            "\n<script>\n"
            "document.querySelectorAll(" + repr(selector) + ").forEach("
            "function (el) { el.addEventListener('click', " + nombre + "); });\n"
            "</script>\n"
        )
        if "</body>" in html.lower():
            pos = html.lower().rfind("</body>")
            nuevo = html[:pos] + bloque + html[pos:]
        else:
            nuevo = html + bloque
        _escribir(html_path, nuevo)
        reparaciones.append({
            "archivo": str(html_path.relative_to(root)).replace("\\", "/"),
            "descripcion": f"enlazar {nombre}() al clic de {selector}",
        })
    return reparaciones


def _corregir_indice_texto(root):
    reparaciones = []
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".html", ".htm", ".js"):
            continue
        texto = _leer(p)
        nuevo = texto
        for m in re.finditer(
                r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
                r"([A-Za-z_$][\w$]*)\.id\s*\.charAt\s*\([^;]+?\);", texto):
            variable, elemento = m.group(1), m.group(2)
            if not re.search(rf"\w+\s*\[\s*{re.escape(variable)}\s*\]", texto):
                continue
            reemplazo = (
                f"const {variable} = Number({elemento}.id.replace(/[^0-9]/g, '')) - 1;")
            nuevo = nuevo.replace(m.group(0), reemplazo, 1)
        for m in re.finditer(
                r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
                r"parseInt\s*\(\s*([A-Za-z_$][\w$]*)\.id[^)]*\)\s*;", texto):
            variable, elemento = m.group(1), m.group(2)
            if not re.search(rf"\w+\s*\[\s*{re.escape(variable)}\s*\]", texto):
                continue
            if re.search(r"-\s*1", m.group(0)):
                continue
            reemplazo = (
                f"const {variable} = parseInt({elemento}.id.replace(/[^0-9]/g, '')) - 1;")
            nuevo = nuevo.replace(m.group(0), reemplazo, 1)
        if nuevo != texto:
            _escribir(p, nuevo)
            reparaciones.append({
                "archivo": str(p.relative_to(root)).replace("\\", "/"),
                "descripcion": "convertir índice de texto a número 0-based",
            })
    return reparaciones


def _higiene_html(root):
    reparaciones = []
    for p in _htmls(root):
        texto = _leer(p)
        nuevo = texto
        if re.search(r"<html\b", nuevo, re.IGNORECASE) and not re.search(
                r"<html[^>]*\blang\s*=", nuevo, re.IGNORECASE):
            nuevo = re.sub(r"<html\b", '<html lang="es"', nuevo, count=1,
                           flags=re.IGNORECASE)
        if re.search(r"<head>", nuevo, re.IGNORECASE) and not re.search(
                r"<meta[^>]+charset", nuevo, re.IGNORECASE):
            nuevo = re.sub(r"<head>", '<head>\n<meta charset="utf-8">', nuevo,
                           count=1, flags=re.IGNORECASE)
        nuevo = re.sub(r"<button\b(?![^>]*\btype\s*=)", '<button type="button"',
                       nuevo, flags=re.IGNORECASE)
        if nuevo != texto:
            _escribir(p, nuevo)
            reparaciones.append({
                "archivo": str(p.relative_to(root)).replace("\\", "/"),
                "descripcion": "higiene HTML (lang/charset)",
            })
    return reparaciones


def reparar(root, problemas=None):
    root = Path(root).resolve()
    reparaciones = []
    reparaciones += _enlazar_handler(root, problemas or [])
    reparaciones += _corregir_indice_texto(root)
    reparaciones += _higiene_html(root)
    return reparaciones
