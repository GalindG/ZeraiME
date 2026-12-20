"""Acciones JSON guiadas para modelos pequeños; adaptación al protocolo textual."""
import json
import uuid

from services.generation import ResultadoGeneracion


ACCIONES_DE_PROGRESO = frozenset({'crear', 'editar', 'agregar', 'mover', 'mkdir', 'eliminar',
    'abrir', 'actualizar_plan', 'ejecutar', 'ejecutar_python', 'instalar', 'descargar', 'probar', 'verificar', 'ui_web', 'ui_escritorio'})

# Superficie de acción mínima para modelos pequeños: menos ramas en la gramática
# GBNF = compilación más rápida y menos confusión. El bucle amplía con
# ACCIONES_DE_PROGRESO cuando necesita forzar progreso.
ACCIONES_NUCLEO = frozenset({'crear', 'editar', 'agregar', 'leer', 'listar', 'mkdir',
    'plan', 'plan_marcar', 'actualizar_plan', 'probar', 'ejecutar', 'abrir', 'entorno', 'documento_crear'})


def esquema(permitidas=None):
    from services.tools.registro import todos
    def compact(value):
        if isinstance(value, dict):
            # El compilador GBNF de algunas versiones no acepta escapes regex
            # de JSON Schema (p. ej. \d). El registro valida los rangos después.
            return {key: compact(item) for key, item in value.items() if key not in ('description', 'pattern')}
        if isinstance(value, list):
            return [compact(item) for item in value]
        return value
    variants = []
    for tool in todos():
        if permitidas is not None and tool.nombre not in permitidas:
            continue
        params = compact(tool.esquema_json()['function']['parameters'])
        if tool.nombre == 'leer':
            # En la gramática local basta un par de enteros. Los modelos pequeños
            # copiaban literalmente la notación de rango del catálogo.
            params['properties'].pop('lineas', None)
        params['additionalProperties'] = False
        alternatives = params.pop('anyOf', None)
        if alternatives:
            # El modelo pequeño usa la primera variante declarada. Para editar,
            # los rangos evitan copiar todo el texto anterior y agotar la salida.
            # El protocolo público/nativo sigue aceptando ambas variantes.
            selected = alternatives[0].get('required', [])
            params['required'] = list(dict.fromkeys(params.get('required', []) + selected))
            for branch in alternatives[1:]:
                for name in set(branch.get('required', [])) - set(selected):
                    params['properties'].pop(name, None)
        # llama.cpp también usa el orden de required al compilar la gramática.
        required = set(params.get('required', []))
        params['required'] = [name for name in params['properties'] if name in required]
        for name in params.get('required', []):
            if params['properties'][name].get('type') == 'string':
                params['properties'][name]['minLength'] = 1
        variants.append({'type': 'object', 'properties': {
            'herramienta': {'const': tool.nombre}, 'argumentos': params,
            'respuesta': {'const': ''}}, 'required': ['herramienta', 'argumentos', 'respuesta'],
            'additionalProperties': False})
    variants.append({'type': 'object', 'properties': {'herramienta': {'const': 'responder'},
        'argumentos': {'type': 'object', 'properties': {}, 'additionalProperties': False},
        'respuesta': {'type': 'string', 'minLength': 1}},
        'required': ['herramienta', 'argumentos', 'respuesta'], 'additionalProperties': False})
    return {'oneOf': variants}


def _extraer_json(texto):
    """Recupera el primer objeto JSON aunque el modelo añada texto o cercas."""
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.lower().startswith("json"):
            texto = texto[4:]
    inicio = texto.find("{")
    fin = texto.rfind("}")
    if inicio < 0 or fin <= inicio:
        return None
    try:
        return json.loads(texto[inicio:fin + 1])
    except Exception:
        return None


def adaptar(result):
    """Solo un sobre completo puede transformarse en una llamada ejecutable."""
    if result.incompleto:
        return result
    try:
        try:
            value = json.loads(str(result))
        except Exception:
            value = _extraer_json(str(result))
            if value is None:
                raise ValueError('sin objeto JSON')
        name, params = value['herramienta'], value['argumentos']
        if not isinstance(params, dict) or name not in {v['properties']['herramienta']['const'] for v in esquema()['oneOf']}:
            raise ValueError('Herramienta o argumentos inválidos')
        if name == 'responder':
            content = str(value.get('respuesta') or '')
            calls = []
        else:
            from services.tools.registro import obtener
            tool = obtener(name)
            unknown = set(params) - set(tool.params)
            if unknown:
                raise ValueError('Parámetros desconocidos: ' + ', '.join(sorted(unknown)))
            # No volver a parsear código como protocolo: puede contener [/TOOL],
            # nombres de parámetros o comandos entre comillas como literales.
            content = str(result)
            calls = [{'id': 'local_' + uuid.uuid4().hex[:12], 'type': 'function',
                      'function': {'name': name, 'arguments': json.dumps(params, ensure_ascii=False)}}]
        return ResultadoGeneracion(content, tool_calls=calls,
            finish_reason=result.finish_reason, usage=result.usage)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return ResultadoGeneracion(str(result), estado='invalido', error='Acción JSON inválida: ' + str(exc))
