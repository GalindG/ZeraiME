"""Protocolo de texto para invocar tools (idéntico en local y API).

Formatos aceptados:
    [TOOL: leer | archivo: notas.txt | lineas: 1-40]

    [TOOL]
    nombre: crear
    archivo: index.html
    contenido:
    <!DOCTYPE html>
    <html>...</html>
    [/TOOL]

El formato de bloque SOSTIENE contenido multilínea: las claves de contenido
(contenido/nuevo/anterior/codigo/texto/valor/items) capturan TODO en crudo
hasta la siguiente clave reconocida del tool o el cierre [/TOOL]. Las claves
reconocidas se resuelven contra el registro (params + alias del tool) para que
una línea de código como ``texto = "hola"`` no corte el contenido.

Tolerante a ':' o '=', comillas y mayúsculas. Nunca lanza excepciones.
"""

import re

_PATRON_BLOQUE = re.compile(
    r"\[\s*TOOL\s*\]\s*(?P<cuerpo>.*?)\s*\[\s*/\s*TOOL\s*\]",
    re.IGNORECASE | re.DOTALL,
)
_PATRON_UNA_LINEA = re.compile(
    r"\[\s*TOOL\s*[:=]\s*(?P<cuerpo>[^\]]+?)\]",
    re.IGNORECASE | re.DOTALL,
)
# Bloque/corte sin cerrar al final del texto (streaming): también se limpia.
_PATRON_BLOQUE_ABIERTO = re.compile(
    r"\[\s*TOOL\s*\](?:(?!\[\s*/\s*TOOL\s*\]).)*$",
    re.IGNORECASE | re.DOTALL,
)
_PATRON_LINEA_ABIERTA = re.compile(
    r"\[\s*TOOL\s*[:=][^\]\[]*$",
    re.IGNORECASE,
)

_CLAVES_NOMBRE = ("nombre", "name", "tool", "herramienta")

# Claves cuyo valor puede ser contenido largo (se captura en crudo, sin
# pelar comillas ni recortar puntos).
_CLAVES_CONTENIDO = frozenset((
    "contenido", "content", "texto", "text", "cuerpo", "body",
    "codigo", "code", "nuevo", "new", "anterior", "old",
    "valor", "value", "items", "pasos",
))

# Red estática de claves conocidas (por si el registro aún no está cargado).
_CLAVES_ESTATICAS = frozenset((
    "nombre", "name", "archivo", "file", "fichero", "ruta", "path",
    "filename", "contenido", "content", "texto", "text", "cuerpo", "body",
    "codigo", "code", "source", "anterior", "old", "original", "nuevo",
    "new", "reemplazo", "reemplazo_texto", "origen", "destino", "dest",
    "target", "patron", "pattern", "subcarpeta", "extensiones", "lineas",
    "consulta", "query", "search", "url", "clave", "valor", "value",
    "descripcion", "description", "timestamp", "lenguaje", "language",
    "sobrescribir", "overwrite", "items", "pasos", "comando", "cmd",
))

_PATRON_CLAVE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]{0,30})\s*[:=]\s*(.*)$")


def _normalizar_clave(clave: str) -> str:
    return re.sub(r"[\s\-]+", "_", (clave or "").strip().lower())


_MEMO_CLAVES = {}


def _claves_permitidas(nombre_tool: str) -> set:
    """Claves que pueden iniciar un parámetro nuevo para el tool dado.

    Con el registro disponible se limita a params+alias reales del tool
    (así ``texto = "x"`` dentro de un contenido NO corta la captura).
    Sin registro (o tool desconocido) se usa la red estática.
    """
    clave_memo = nombre_tool or ""
    if clave_memo in _MEMO_CLAVES:
        return _MEMO_CLAVES[clave_memo]
    permitidas = set()
    try:
        from services.tools import autocorrector, registro
        tool = None
        if nombre_tool:
            canon, _ratio, _motivo = autocorrector.resolver_tool(nombre_tool)
            if canon:
                tool = registro.obtener(canon)
        if tool is not None:
            params = set((tool.params or {}).keys())
            permitidas |= params
            alias_por_param = {}
            for alias, canon_p in autocorrector._ALIAS_PARAM.items():
                alias_por_param.setdefault(canon_p, set()).add(alias)
            for p in params:
                permitidas |= alias_por_param.get(p, set())
            resultado = permitidas | set(_CLAVES_NOMBRE)
            _MEMO_CLAVES[clave_memo] = resultado
            return resultado
        # tool todavía sin resolver en el registro: alias globales
        permitidas |= set(autocorrector._ALIAS_PARAM.keys())
    except Exception:
        pass
    resultado = permitidas | set(_CLAVES_ESTATICAS) | set(_CLAVES_NOMBRE)
    try:
        from services.tools import registro
        if registro.todos():
            _MEMO_CLAVES[clave_memo] = resultado
    except Exception:
        pass
    return resultado


def _limpiar_valor_corto(valor: str) -> str:
    return (valor or "").strip().strip("\"'`").rstrip(".")


def _parsear_bloque(cuerpo: str):
    """Parsea el cuerpo de un bloque [TOOL]...[/TOOL] con contenido multilínea."""
    nombre = ""
    params = {}
    clave_actual = None
    es_contenido = False
    buffer = []

    def _flush():
        nonlocal clave_actual, buffer, es_contenido
        if clave_actual is not None:
            if es_contenido:
                valor = "\n".join(buffer)
                # quita un único salto inicial (formato "contenido:\n...")
                if valor.startswith("\n"):
                    valor = valor[1:]
                if valor.endswith("\n"):
                    valor = valor[:-1]
            else:
                valor = _limpiar_valor_corto("\n".join(buffer))
            if clave_actual:
                params[clave_actual] = valor
        clave_actual = None
        buffer = []
        es_contenido = False

    for linea in (cuerpo or "").splitlines():
        m = _PATRON_CLAVE.match(linea)
        inicia_param = False
        if m:
            clave_norm = _normalizar_clave(m.group(1))
            if not nombre and clave_norm in _CLAVES_NOMBRE:
                _flush()
                nombre = m.group(2).strip().strip("\"'`")
                continue
            if clave_norm in _claves_permitidas(nombre):
                inicia_param = True

        if not inicia_param and not nombre and not params and clave_actual is None:
            # primera línea suelta del bloque = nombre del tool
            candidato = linea.strip().strip("\"'`")
            if candidato and ":" not in candidato and "=" not in candidato:
                nombre = candidato
                continue

        if inicia_param:
            _flush()
            clave_actual = _normalizar_clave(m.group(1))
            es_contenido = clave_actual in _CLAVES_CONTENIDO
            buffer = [m.group(2)]
        elif clave_actual is not None:
            buffer.append(linea)
        # líneas huérfanas antes de cualquier clave: se ignoran

    _flush()
    return nombre, params


def _parsear_una_linea(cuerpo: str):
    """Parsea el formato corto [TOOL: nombre | clave: valor | ...]."""
    nombre = ""
    params = {}
    for parte in re.split(r"\|", cuerpo or ""):
        parte = parte.strip()
        if not parte:
            continue
        m = re.match(r"\s*([^:=]+?)\s*[:=]\s*(.*)$", parte)
        if m:
            clave = _normalizar_clave(m.group(1).strip().strip("\"'`"))
            valor = m.group(2)
            if clave not in _CLAVES_CONTENIDO:
                valor = _limpiar_valor_corto(valor)
            else:
                valor = valor.strip().strip("\"'`")
        else:
            clave, valor = "nombre", parte.strip().strip("\"'`")
        if clave in _CLAVES_NOMBRE and not nombre:
            nombre = valor
        else:
            params[clave] = valor
    return nombre, params


def _normalizar_nombre_fusionado(nombre: str, params: dict):
    """Repara 'nombre: plan_marcar | texto: X' (sintaxis de una línea fusionada
    dentro del campo nombre): parte el valor y recupera los parámetros."""
    n = (nombre or "").strip()
    if "|" not in n:
        return n, params
    sub_nombre, sub_params = _parsear_una_linea(n)
    if sub_nombre:
        fusionados = dict(sub_params)
        for k, v in (params or {}).items():
            fusionados.setdefault(k, v)
        return sub_nombre.strip(), fusionados
    return n, params


def extraer_llamadas(texto: str) -> list:
    """Devuelve [{"nombre", "params", "crudo"}] de todas las llamadas."""
    if not texto:
        return []
    llamadas = []
    vistos = set()
    for patron, parser in ((_PATRON_BLOQUE, _parsear_bloque),
                           (_PATRON_UNA_LINEA, _parsear_una_linea)):
        for m in patron.finditer(texto):
            crudo = m.group(0)
            if crudo in vistos:
                continue
            nombre, params = parser(m.group("cuerpo"))
            if nombre:
                nombre, params = _normalizar_nombre_fusionado(nombre, params)
                vistos.add(crudo)
                llamadas.append({"nombre": nombre, "params": params, "crudo": crudo})
    return llamadas


def limpiar_bloques(texto: str) -> str:
    """Quita las llamadas a tools del texto (para que nunca se vean crudas).

    También elimina un bloque/corte [TOOL...] quedado a medias al final
    (típico cuando el stream se corta mid-bloque) y marcadores huérfanos
    ([TOOL] o [/TOOL] sueltos que el modelo deja como eco).
    """
    if not texto:
        return texto
    texto = _PATRON_BLOQUE.sub("", texto)
    texto = _PATRON_UNA_LINEA.sub("", texto)
    texto = _PATRON_BLOQUE_ABIERTO.sub("", texto)
    texto = _PATRON_LINEA_ABIERTA.sub("", texto)
    texto = re.sub(r"\[\s*/?\s*TOOL\s*\]", "", texto, flags=re.IGNORECASE)
    return texto
