import json
from unittest import TestCase

from services.generation import ResultadoGeneracion
from services.local_actions import adaptar, esquema
from services.tools.catalogo import registrar_catalogo
from services.tools.protocolo import extraer_llamadas


class LocalActionTests(TestCase):
    def setUp(self):
        registrar_catalogo()

    def test_code_survives_json_to_existing_text_protocol(self):
        code = 'def ejemplo():\n    return "á | texto: [x]"\n'
        value = ResultadoGeneracion(json.dumps({'herramienta': 'crear',
            'argumentos': {'nombre': 'modulo.py', 'contenido': code}, 'respuesta': ''}), finish_reason='stop')
        result = adaptar(value)
        calls = result.llamadas()
        self.assertEqual(calls[0]['nombre'], 'crear')
        self.assertEqual(calls[0]['params']['contenido'].strip(), code.strip())
        self.assertEqual(calls[0]['params']['nombre'], 'modulo.py')

    def test_code_can_contain_literal_tool_protocol_without_being_reparsed(self):
        code = 'example = "[/TOOL]"\nnuevo = "anterior: untouched"\n'
        result = adaptar(ResultadoGeneracion(json.dumps({'herramienta': 'crear',
            'argumentos': {'nombre': 'protocol.py', 'contenido': code}, 'respuesta': ''})))
        self.assertEqual(result.llamadas()[0]['params']['contenido'], code)

    def test_partial_json_never_becomes_an_executable_call(self):
        result = adaptar(ResultadoGeneracion('{"herramienta":"crear"', finish_reason='length'))
        self.assertTrue(result.incompleto)
        self.assertEqual(extraer_llamadas(result), [])

    def test_invalid_names_and_parameters_are_not_guessed(self):
        for tool, params in [('edtiar', {}), ('leer', {'inventado': 'x'})]:
            result = adaptar(ResultadoGeneracion(json.dumps({'herramienta': tool, 'argumentos': params, 'respuesta': ''})))
            self.assertEqual(result.estado, 'invalido')

    def test_final_response_remains_normal_text(self):
        result = adaptar(ResultadoGeneracion(json.dumps({'herramienta': 'responder', 'argumentos': {}, 'respuesta': 'Pruebas pendientes.'})))
        self.assertEqual(result, 'Pruebas pendientes.')

    def test_schema_is_derived_from_the_same_registry(self):
        from services.tools.registro import todos
        self.assertEqual({v['properties']['herramienta']['const'] for v in esquema()['oneOf']}, {t.nombre for t in todos()} | {'responder'})

    def test_decoding_schema_requires_the_actual_tool_arguments(self):
        from jsonschema import Draft7Validator, ValidationError
        validator = Draft7Validator(esquema())
        with self.assertRaises(ValidationError):
            validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py'}, 'respuesta': ''})
        validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py', 'nuevo': 'print(1)', 'lineas': '1-1'}, 'respuesta': ''})
