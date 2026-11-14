"""Aplicación de parches unified diff dentro del workspace."""
from __future__ import annotations

import re

_HUNK = re.compile(
    r"^@@\s+-(?P<old_start>\d+)(?:,(?P<old_count>\d+))?\s+"
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))?\s+@@[^\n]*\n",
    re.MULTILINE)


def _lineas_parche(cuerpo):
    viejas, nuevas = [], []
    for linea in cuerpo.splitlines(keepends=True):
        if linea.startswith("\\ No newline"):
            continue
        if linea.startswith("-"):
            viejas.append(linea[1:])
        elif linea.startswith("+"):
            nuevas.append(linea[1:])
        elif linea.startswith(" "):
            viejas.append(linea[1:])
            nuevas.append(linea[1:])
        elif linea in ("\n", "\r\n"):
            viejas.append(linea)
            nuevas.append(linea)
    return viejas, nuevas


def aplicar_patch(texto, parche):
    """Aplica hunks unified diff; lanza ValueError si no coinciden."""
    original = str(texto or "")
    lineas = original.splitlines(keepends=True)
    cambios = 0
    offset = 0
    posiciones = list(_HUNK.finditer(parche))
    if not posiciones:
        raise ValueError("el parche no contiene hunks @@ -a,b +c,d @@")
    for i, match in enumerate(posiciones):
        fin = posiciones[i + 1].start() if i + 1 < len(posiciones) else len(parche)
        cuerpo = parche[match.end():fin]
        viejas, nuevas = _lineas_parche(cuerpo)
        inicio = int(match.group("old_start")) - 1 + offset
        if inicio < 0 or inicio > len(lineas):
            raise ValueError("el parche apunta fuera del archivo")
        reales = lineas[inicio:inicio + len(viejas)]
        if [str(x).rstrip("\r\n") for x in reales] != [
                str(x).rstrip("\r\n") for x in viejas]:
            raise ValueError(
                "el parche no coincide con el contenido actual; "
                "usa leer y genera un diff contra la versión actual")
        lineas[inicio:inicio + len(viejas)] = nuevas
        offset += len(nuevas) - len(viejas)
        cambios += 1
    return "".join(lineas), cambios


def _h_patch(p):
    from utils.workspace import crear_archivo_ws, leer_archivo_ws
    nombre = str(p.get("nombre") or p.get("archivo") or "").strip()
    parche = str(p.get("patch") or p.get("parche") or "")
    if not nombre:
        return "ERROR: falta 'nombre'."
    if not parche.strip():
        return "ERROR: falta 'patch' con el unified diff."
    actual = leer_archivo_ws(nombre)
    if not actual.get("ok"):
        return f"ERROR: no pude leer {nombre}: {actual.get('error')}"
    try:
        nuevo, cambios = aplicar_patch(actual.get("texto", ""), parche)
    except ValueError as exc:
        return f"ERROR: {exc}"
    resultado = crear_archivo_ws(nombre, nuevo, sobrescribir=True)
    if not resultado.get("ok"):
        return f"ERROR al guardar {nombre}: {resultado.get('error')}"
    return f"OK {resultado.get('rel') or nombre} ({cambios} hunk(s) aplicados)"
