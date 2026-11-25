"""Autocorrección de llamadas a tools: el modelo pequeño escribe mal y se corrige.

Pipeline por nombre de tool:
  normalizar (minúsculas, sin acentos, espacios→_) → exacto → alias ES/EN →
  fuzzy difflib.SequenceMatcher (umbral 0.62, mayor tolerancia en nombres
  cortos, con bonus de prefijo) → devolver canónico + motivo.
Para parámetros: corrección fuzzy de la clave + coerción de tipos.
Si no se puede resolver, se devuelve un error reintentable con ejemplo.
"""

import difflib
import re

from services.tools import registro

UMBRAL = 0.62
UMBRAL_CORTO = 0.55          # nombres canónicos muy cortos (<=4) toleran más
BONUS_PREFIJO = 0.12

_MAPA_ACENTOS = str.maketrans("áéíóúüñ", "aeiouun")

# Sinónimos ES y términos EN que NO están como alias en el registro.
_ALIAS_EXTRA = {
    # EN -> ES
    "read": "leer", "write": "crear", "edit": "editar", "append": "agregar",
    "list": "listar", "ls": "listar", "dir": "listar", "search": "buscar",
    "grep": "buscar", "find": "localizar", "glob": "localizar",
    "create": "crear", "move": "mover", "rename": "renombrar",
    "delete": "eliminar", "remove": "eliminar", "run": "ejecutar",
    "verify": "verificar", "save": "guardar", "plan": "plan",
    # ES sinónimos / typos frecuentes
    "escribir": "crear", "escribe": "crear", "borrar": "eliminar",
    "borra": "eliminar", "quitar": "eliminar", "quita": "eliminar",
    "leer_archivo": "leer", "crear_archivo": "crear",
    "guardar_archivo": "guardar", "nuevo_archivo": "crear",
    "escribir_archivo": "crear", "listar_archivos": "listar",
    "abrir_archivo": "leer", "buscar_texto": "buscar", "rid": "leer",
    "correr": "ejecutar", "ejecuta": "ejecutar",
}


# Sinónimos de nombre de parámetro (el modelo nombra a su manera).
_ALIAS_PARAM = {
    "archivo": "nombre", "file": "nombre", "fichero": "nombre",
    "ruta": "nombre", "path": "nombre", "filename": "nombre",
    "texto": "contenido", "content": "contenido", "body": "contenido",
    "code": "codigo", "cod": "codigo", "source": "codigo",
    "dest": "destino", "target": "destino", "old": "anterior",
    "original": "anterior", "texto_viejo": "anterior", "texto_nuevo": "nuevo", "new": "nuevo", "reemplazo_texto": "nuevo",
    "pattern": "patron", "query": "consulta", "search": "patron",
    "comando": "comando", "cmd": "comando",
}


def normalizar(nombre: str) -> str:
    n = (nombre or "").strip().lower()
    n = n.translate(_MAPA_ACENTOS)
    n = re.sub(r"[\s\-]+", "_", n)
    n = re.sub(r"[^a-z0-9_]", "", n)
    return n.strip("_")


def _todos_los_nombres() -> dict:
    """dict: clave normalizada -> nombre canónico."""
    mapa = {}
    for clave, canon in registro.CANONICO_POR_ALIAS.items():
        mapa[normalizar(clave)] = canon
    for extra, canon in _ALIAS_EXTRA.items():
        mapa.setdefault(normalizar(extra), canon)
    return mapa


def resolver_tool(nombre: str):
    """Devuelve (canonico | None, ratio, motivo)."""
    n = normalizar(nombre)
    if not n:
        return None, 0.0, "vacio"

    mapa = _todos_los_nombres()
    if n in mapa:
        return mapa[n], 1.0, "exacto"
    if n in _ALIAS_EXTRA and registro.obtener(_ALIAS_EXTRA[n]):
        return _ALIAS_EXTRA[n], 0.95, "alias"

    mejor_canon, mejor_ratio = None, 0.0
    for clave_norm, canon in mapa.items():
        r = difflib.SequenceMatcher(None, n, clave_norm).ratio()
        if not r:
            continue
        if n[:3] == clave_norm[:3]:
            r = min(1.0, r + BONUS_PREFIJO)
        if r > mejor_ratio:
            mejor_ratio, mejor_canon = r, canon

    if mejor_canon:
        umbral = UMBRAL_CORTO if len(n) <= 4 else UMBRAL
        if mejor_ratio >= umbral:
            return mejor_canon, mejor_ratio, "fuzzy"
    return None, mejor_ratio, "bajo_umbral"


def resolver_param(clave: str, permitidos: list):
    """Corrige de forma difusa el nombre de un parámetro."""
    n = normalizar(clave)
    if not n:
        return None
    pnorm = {normalizar(p): p for p in (permitidos or [])}
    if n in pnorm:
        return pnorm[n]
    mejor, mejor_r = None, 0.0
    for pn, porig in pnorm.items():
        r = difflib.SequenceMatcher(None, n, pn).ratio()
        if r > mejor_r:
            mejor_r, mejor = r, porig
    if mejor and mejor_r >= UMBRAL:
        return mejor
    return None


def coaccionar(valor: str, tipo: str):
    """Convierte cadenas a bool/int/rango según el tipo declarado."""
    if valor is None:
        return None
    if not isinstance(valor, str):
        return valor
    v = valor.strip().strip("\"'`")
    if tipo == "boolean":
        if v.lower() in ("true", "1", "si", "sí", "yes", "on"):
            return True
        if v.lower() in ("false", "0", "no", "off"):
            return False
        return valor
    if tipo == "integer":
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return valor
    if tipo == "range":
        limpio = v.strip("()[]{} ")
        m = re.match(r"^(\d+)\s*(?:-|,|:|a|al|to|\s)\s*(\d+)$", limpio,
                     re.IGNORECASE)
        if m:
            return (int(m.group(1)), int(m.group(2)))
        if re.match(r"^\d+$", limpio):
            return (int(limpio), int(limpio))
        m2 = re.search(r"(\d+)\D+(\d+)", limpio)
        if m2:
            return (int(m2.group(1)), int(m2.group(2)))
        return valor
    return valor


def autocorregir(llamada: dict, auto: bool = False):
    """Corrige una llamada cruda del protocolo.

    Devuelve dict con:
      ok, nombre (canónico), params (corregidos/coaccionados), error, sugerencia.

    ``auto=True`` (Modo API): aplica la corrección fuzzy directamente en vez de
    devolver un error ambiguo, para no gastar turnos del modelo grande.
    """
    crudo = llamada.get("nombre", "")
    params_in = dict(llamada.get("params") or {})
    canon, ratio, motivo = resolver_tool(crudo)
    if motivo == "fuzzy" and not auto:
        return {"ok": False, "nombre": None, "params": {}, "ratio": ratio, "error": f"Nombre ambiguo «{crudo}». ¿Querías usar «{canon}»? Reenvía el nombre exacto.", "sugerencia": canon}
    if not canon:
        return {
            "ok": False,
            "nombre": None,
            "params": {},
            "ratio": ratio,
            "error": f"No reconozco la tool «{crudo}».",
        }

    tool = registro.obtener(canon)
    esquema = getattr(tool, "params", {}) or {}
    permitidos = list(esquema.keys())
    pnorm = {normalizar(p): p for p in permitidos}
    params = {}
    for clave, valor in params_in.items():
        clave_norm = normalizar(clave)
        # 1) la clave YA es un param real del tool (no la "traduzcas"):
        #    sin esto, plan_marcar(texto) se convertía en contenido y fallaba.
        real = pnorm.get(clave_norm)
        if canon == "listar" and clave_norm in ("ruta", "path"):
            real = "subcarpeta"
        if real is None:
            real = _ALIAS_PARAM.get(clave_norm, clave)
        if permitidos and real not in esquema:
            corr = resolver_param(real, permitidos)
            if corr:
                real = corr
        tipo = (esquema.get(real) or {}).get("tipo", "string")
        params[real] = coaccionar(valor, tipo)

    faltan = [p for p, meta in esquema.items()
              if meta.get("requerido") and (params.get(p) is None or
                  (params[p] == "" and not meta.get("permitir_vacio")))]

    # Recuperación: el modelo a veces mete TEXTO (el "anterior"/código) en el
    # campo del ARCHIVO ('nombre'/'archivo'). Se le explica exactamente en
    # lugar de devolver el genérico "falta anterior".
    if canon in ("editar", "crear", "agregar"):
        _n = params.get("nombre")
        if isinstance(_n, str) and len(_n) > 0 and (
                "\n" in _n or "anterior:" in _n.lower()
                or "nuevo:" in _n.lower()):
            return {
                "ok": False, "nombre": canon, "params": params,
                "ratio": ratio,
                "error": (
                    "Pusiste TEXTO donde va el NOMBRE del ARCHIVO. Para "
                    "editar, 'nombre'/'archivo' es SOLO el nombre del archivo; "
                    "el texto viejo va en 'anterior' y el nuevo en 'nuevo'. "
                    "Formato correcto:\n[TOOL]\nnombre: editar\n"
                    "archivo: index.html\nanterior:\n<texto exacto a "
                    "reemplazar>\nnuevo:\n<texto nuevo>\n[/TOOL]"),
            }

    if faltan:
        claves_contenido = ("contenido", "nuevo", "anterior", "codigo",
                            "texto", "valor")
        if any(p in claves_contenido for p in faltan):
            # El ejemplo de una línea no sirve para texto multilínea: se
            # enseña el formato de bloque, que es el que de verdad funciona.
            ejemplo_bloque = "\n".join(
                f"{p}: ..." for p in esquema.keys())
            return {
                "ok": False,
                "nombre": canon,
                "params": params,
                "ratio": ratio,
                "error": (
                    f"A la tool «{canon}» le falta(n): {', '.join(faltan)}. "
                    f"Para texto de varias líneas usa el formato de bloque:\n"
                    f"[TOOL]\n{ejemplo_bloque}\n[/TOOL]\n"
                    f"Consejo: usa leer antes de editar para citar el texto "
                    f"exacto del archivo."),
            }
        ejemplo = ", ".join(f"{p}: ..." for p in faltan[:3])
        return {
            "ok": False,
            "nombre": canon,
            "params": params,
            "ratio": ratio,
            "error": (f"A la tool «{canon}» le falta(n): {', '.join(faltan)}. "
                      f"Ejemplo: [TOOL: {canon} | {ejemplo}]"),
        }

    return {"ok": True, "nombre": canon, "params": params,
            "ratio": ratio, "motivo": motivo, "error": ""}
