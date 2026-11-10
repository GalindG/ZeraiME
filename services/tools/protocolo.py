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

import json
import re

_PATRON_BLOQUE = re.compile(
    # el '>' del cierre es opcional: el modelo pequeño a veces escribe "[/TOOL"
    # a secas; si no se acepta, el cuerpo se traga el bloque siguiente.
    r"\[\s*TOOL\s*\]\s*(?P<cuerpo>.*?)\s*\[\s*/\s*TOOL\s*\]?",
    re.IGNORECASE | re.DOTALL,
)
_PATRON_UNA_LINEA = re.compile(
    r"\[\s*TOOL\s*[:=]\s*(?P<cuerpo>[^\]]+?)\]",
    re.IGNORECASE | re.DOTALL,
)
# Formato HÍBRIDO (muy común en el modelo pequeño): apertura de una línea
# "[TOOL: crear | archivo: x | contenido:" seguida del código en crudo y
# cierre "[/TOOL]". La cabecera NO lleva "]" propio (si lo lleva, es una
# llamada de una línea normal y este patrón la ignora).
_PATRON_HIBRIDO = re.compile(
    r"\[\s*TOOL\s*[:=]\s*(?P<cabecera>[^\n\]]+)\n(?P<contenido>.*?)"
    r"\[\s*/\s*TOOL\s*\]?",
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

# Únicas claves que pueden CORTAR una captura de contenido en curso: los
# pares de edición (anterior→nuevo). Todo lo demás dentro del contenido
# (content:, texto:, value:, nombre:...) es código, no un parámetro nuevo.
_FAMILIA_EDICION = frozenset((
    "nuevo", "new", "reemplazo", "reemplazo_texto",
    "anterior", "old", "original",
))

# Claves cuyo valor puede ser contenido largo (se captura en crudo, sin
# pelar comillas ni recortar puntos).
_CLAVES_CONTENIDO = frozenset((
    "contenido", "content", "texto", "text", "cuerpo", "body",
    "codigo", "code", "nuevo", "new", "anterior", "old",
    "valor", "value", "items", "pasos",
    # JSON de acciones de UI / entorno: puede llevar |, comas y saltos.
    "acciones", "entorno",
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
    value = (valor or '').strip()
    if len(value) >= 2 and value[0] in ('"', "'", '`') and value[-1] == value[0]:
        return value[1:-1]
    return value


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
            # restos de cierre malformado pegados al valor ("...</html>\n[/TOOL")
            valor = re.sub(r"\n?\[\s*/\s*TOOL\s*\]?\s*$", "", valor)
            if clave_actual:
                params[clave_actual] = valor
        clave_actual = None
        buffer = []
        es_contenido = False

    for linea in (cuerpo or "").splitlines():
        m = _PATRON_CLAVE.match(linea)
        # Contenido en CRUDO: líneas de código como `content: "?";` (CSS) o
        # `texto: ...` / `nombre: ...` (JS) parecen parámetros pero NO lo son.
        # Solo una clave DISTINTA de la familia de edición (p. ej. `nuevo:`
        # tras `anterior:`) cambia de parámetro de verdad; cualquier otra
        # clave (igual, alias de contenido o de nombre) sigue siendo código.
        if es_contenido and m:
            clave_norm = _normalizar_clave(m.group(1))
            if not (clave_norm != clave_actual
                    and clave_norm in _FAMILIA_EDICION):
                buffer.append(linea)
                continue
        inicia_param = False
        if m:
            clave_norm = _normalizar_clave(m.group(1))
            if not nombre and clave_norm in _CLAVES_NOMBRE:
                _flush()
                nombre = m.group(2).strip().strip("\"'`")
                continue
            if not nombre:
                # Manía del modelo: usa el NOMBRE DE LA TOOL como clave
                # («crear: index.html» en vez de «nombre: crear»). Si la clave
                # resuelve a una tool conocida, ese es el nombre y el valor es
                # su primer parámetro (archivo).
                try:
                    from services.tools import autocorrector as _ac
                    canon, ratio, motivo = _ac.resolver_tool(clave_norm)
                except Exception:
                    canon, ratio, motivo = "", 0.0, ""
                if canon and motivo in ("exacto", "alias"):
                    nombre = canon
                    valor_tool = m.group(2).strip().strip("\"'`")
                    if valor_tool:
                        params["nombre"] = valor_tool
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


def _split_partes(cuerpo: str) -> list:
    """Parte por '|' SOLO fuera de comillas y de estructuras JSON/código.

    Así un `acciones` con JSON (que puede llevar '|' en un texto) no se corta.
    """
    partes, actual = [], []
    profundidad = 0
    comilla = None
    escape = False
    for ch in cuerpo or "":
        if comilla:
            actual.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == comilla:
                comilla = None
            continue
        if ch in ("'", '"'):
            comilla = ch
            actual.append(ch)
        elif ch in "[{(":
            profundidad += 1
            actual.append(ch)
        elif ch in "]})":
            profundidad = max(0, profundidad - 1)
            actual.append(ch)
        elif ch == "|" and profundidad == 0:
            partes.append("".join(actual))
            actual = []
        else:
            actual.append(ch)
    partes.append("".join(actual))
    return partes


def _iter_llamadas_una_linea(texto: str):
    """Encuentra [TOOL: ...] con corchetes/llaves/comillas anidados.

    El patrón regex anterior cortaba en el PRIMER ']' (el cierre del JSON de
    'acciones'), dejando el JSON inválido. Este scanner cuenta la profundidad
    real y respeta las comillas.
    """
    buscador = re.compile(r"\[\s*TOOL\s*[:=]", re.IGNORECASE)
    pos = 0
    while pos < len(texto):
        m = buscador.search(texto, pos)
        if not m:
            return
        inicio = m.start()
        i = m.end()
        profundidad = 1
        comilla = None
        escape = False
        fin = -1
        while i < len(texto):
            ch = texto[i]
            if ch == "\n":
                break
            if comilla:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == comilla:
                    comilla = None
            else:
                if ch in ("'", '"'):
                    comilla = ch
                elif ch == "[":
                    profundidad += 1
                elif ch == "]":
                    profundidad -= 1
                    if profundidad == 0:
                        fin = i
                        break
            i += 1
        if fin != -1:
            yield inicio, fin + 1, texto[m.end():fin]
        pos = max(m.end(), i + 1)


def parsear_acciones(valor):
    """Convierte 'acciones' a lista aunque el modelo la mande como texto.

    Tolera el caso de un JSON al que le falta el ']' final (modelos pequeños).
    Devuelve (lista|None, error).
    """
    if valor is None:
        return None, ""
    if isinstance(valor, (list, dict)):
        return valor, ""
    if not isinstance(valor, str):
        return None, "acciones debe ser una lista JSON"
    s = valor.strip()
    if not s:
        return None, ""
    intentos = [s]
    if s.startswith("[") and not s.endswith("]"):
        intentos.append(s + "]")
    if s.startswith("{") and not s.endswith("}"):
        intentos.append(s + "}")
    # Quitar texto pegado después del último cierre evidente.
    if "]" in s:
        intentos.append(s[:s.rfind("]") + 1])
    if "}" in s:
        intentos.append(s[:s.rfind("}") + 1])
    for intento in intentos:
        try:
            datos = json.loads(intento)
            if isinstance(datos, dict):
                datos = [datos]
            if isinstance(datos, list):
                return datos, ""
        except Exception:
            continue
    return None, "acciones debe ser una lista JSON válida"


def _parsear_una_linea(cuerpo: str):
    """Parsea el formato corto [TOOL: nombre | clave: valor | ...]."""
    nombre = ""
    params = {}
    for parte in _split_partes(cuerpo):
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
    # Formatos híbridos dejan restos del cierre pegados al último valor.
    for k, v in list(params.items()):
        if isinstance(v, str):
            params[k] = re.sub(r"\n?\[\s*/\s*TOOL\s*\]?\s*$", "", v)
    if isinstance(nombre, str):
        nombre = re.sub(r"\n?\[\s*/\s*TOOL\s*\]?\s*$", "", nombre)
    return nombre, params


def _parsear_hibrido(m):
    """Parsea '[TOOL: crear | archivo: x | contenido:\\n<código>\\n[/TOOL]'."""
    cabecera = m.group("cabecera") or ""
    contenido = (m.group("contenido") or "").strip("\n")
    partes = [p.strip() for p in cabecera.split("|") if p.strip()]
    clave_contenido = None
    if partes:
        mm = re.match(r"^([^:=]+)[:=]\s*$", partes[-1])
        if mm:
            clave_norm = _normalizar_clave(mm.group(1))
            if clave_norm in _CLAVES_CONTENIDO:
                clave_contenido = clave_norm
                partes = partes[:-1]
    nombre, params = _parsear_una_linea(" | ".join(partes))
    if contenido:
        params[clave_contenido or "contenido"] = contenido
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
    """Devuelve [{"nombre", "params", "crudo"}] de todas las llamadas.

    Tres formatos, con prioridad por span (nunca se solapan):
      1. bloque   [TOOL]\\nnombre: ...\\n[/TOOL]
      2. híbrido  [TOOL: crear | archivo: x | contenido:\\n<código>\\n[/TOOL]
      3. línea    [TOOL: crear | archivo: x | contenido: hola]
    """
    if not texto:
        return []
    candidatos = []
    for m in _PATRON_BLOQUE.finditer(texto):
        nombre, params = _parsear_bloque(m.group("cuerpo"))
        if nombre:
            nombre, params = _normalizar_nombre_fusionado(nombre, params)
            candidatos.append((m.start(), m.end(), 0, nombre, params,
                               m.group(0)))
    for m in _PATRON_HIBRIDO.finditer(texto):
        nombre, params = _parsear_hibrido(m)
        if nombre:
            nombre, params = _normalizar_nombre_fusionado(nombre, params)
            candidatos.append((m.start(), m.end(), 1, nombre, params,
                               m.group(0)))
    for ini, fin, cuerpo in _iter_llamadas_una_linea(texto):
        nombre, params = _parsear_una_linea(cuerpo)
        if nombre:
            nombre, params = _normalizar_nombre_fusionado(nombre, params)
            candidatos.append((ini, fin, 2, nombre, params, texto[ini:fin]))
    # Prioridad: posición de inicio; a igual inicio gana el formato más
    # específico (menor prioridad numérica). Se descartan solapamientos.
    candidatos.sort(key=lambda c: (c[0], c[2]))
    llamadas = []
    ocupados = []
    for ini, fin, _prio, nombre, params, crudo in candidatos:
        if any(ini < o_fin and o_ini < fin for o_ini, o_fin in ocupados):
            continue
        ocupados.append((ini, fin))
        llamadas.append({"nombre": nombre, "params": params, "crudo": crudo})
    return llamadas


_PATRON_LINEA_NUMERADA = re.compile(r"^\s{0,6}\d{1,5}\|\s?")


def quitar_numeros_de_linea(texto: str) -> str:
    """Quita los prefijos 'NNN| ' cuando el modelo COPIA código numerado.

    La inyección de archivos del proyecto y el feedback quirúrgico muestran
    el código con números de línea (necesarios para editar por líneas); el
    modelo pequeño los copia tal cual al contenido. Si la mayoría de las
    líneas no vacías llevan el prefijo, se pelan todas.
    """
    if not texto or "|" not in texto:
        return texto
    lineas = texto.splitlines()
    no_vacias = [l for l in lineas if l.strip()]
    if not no_vacias:
        return texto
    coinciden = sum(1 for l in no_vacias if _PATRON_LINEA_NUMERADA.match(l))
    if coinciden / len(no_vacias) >= 0.6:
        peladas = "\n".join(_PATRON_LINEA_NUMERADA.sub("", l, count=1)
                            for l in lineas)
        return peladas
    return texto


def limpiar_bloques(texto: str) -> str:
    """Quita las llamadas a tools del texto (para que nunca se vean crudas).

    También elimina un bloque/corte [TOOL...] quedado a medias al final
    (típico cuando el stream se corta mid-bloque) y marcadores huérfanos
    ([TOOL] o [/TOOL] sueltos que el modelo deja como eco).
    """
    if not texto:
        return texto
    texto = _PATRON_BLOQUE.sub("", texto)
    texto = _PATRON_HIBRIDO.sub("", texto)
    texto = _PATRON_UNA_LINEA.sub("", texto)
    texto = _PATRON_BLOQUE_ABIERTO.sub("", texto)
    texto = _PATRON_LINEA_ABIERTA.sub("", texto)
    texto = re.sub(r"\[\s*/?\s*TOOL\s*\]?", "", texto, flags=re.IGNORECASE)
    return texto
