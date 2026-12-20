import json
from unittest import TestCase

from services.generation import ResultadoGeneracion
from services.local_actions import adaptar, esquema
from services.tools.catalogo import registrar_catalogo
from services.tools.protocolo import extraer_llamadas


class LocalActionTests(TestCase):
    def test_lectura_guiada_solo_ofrece_rangos_numericos(self):
        lectura = esquema({"leer"})["oneOf"][0]["properties"]["argumentos"]
        self.assertNotIn("lineas", lectura["properties"])
        for campo in ("desde_linea", "hasta_linea"):
            self.assertEqual(lectura["properties"][campo]["type"], "integer")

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
        edit = next(v['properties']['argumentos'] for v in esquema()['oneOf'] if v['properties']['herramienta']['const'] == 'editar')
        self.assertEqual(edit['required'], ['nombre', 'lineas', 'nuevo'])
        with self.assertRaises(ValidationError):
            validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py'}, 'respuesta': ''})
        with self.assertRaises(ValidationError):
            validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py', 'nuevo': 'print(1)'}, 'respuesta': ''})
        validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py', 'nuevo': 'print(1)', 'lineas': '1-1'}, 'respuesta': ''})
        with self.assertRaises(ValidationError):
            validator.validate({'herramienta': 'editar', 'argumentos': {'nombre': 'a.py', 'nuevo': 'print(1)', 'anterior': 'print(0)'}, 'respuesta': ''})

    def test_repeated_reads_can_be_restricted_to_progress_or_an_honest_final_response(self):
        from services.local_actions import ACCIONES_DE_PROGRESO
        names = {v['properties']['herramienta']['const'] for v in esquema(ACCIONES_DE_PROGRESO)['oneOf']}
        self.assertNotIn('leer', names)
        self.assertIn('editar', names)
        self.assertIn('probar', names)
        self.assertIn('responder', names)

    def test_guided_creation_requires_code_and_runtime_rejects_missing_content(self):
        from jsonschema import Draft7Validator, ValidationError
        from services.tools.registro import obtener
        validator = Draft7Validator(esquema())
        for args in ({'nombre': 'modulo.py'}, {'nombre': 'modulo.py', 'contenido': ''}):
            with self.assertRaises(ValidationError):
                validator.validate({'herramienta': 'crear', 'argumentos': args, 'respuesta': ''})
        validator.validate({'herramienta': 'crear', 'argumentos': {
            'nombre': 'modulo.py', 'contenido': 'def triple(x):\n    return x * 3\n'}, 'respuesta': ''})
        result = obtener('crear').ejecutar({'nombre': 'modulo.py'})
        self.assertFalse(result.ok)
        self.assertEqual(result.estado, 'invalido')

    def test_explicit_empty_files_remain_supported_by_the_public_tool(self):
        import tempfile
        from pathlib import Path
        from services.run_context import RunContext, usar
        from services.tools.registro import obtener
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('empty-file', td, {})):
            result = obtener('crear').ejecutar({'nombre': '__init__.py', 'contenido': ''})
            self.assertTrue(result.ok, str(result))
            self.assertEqual((Path(td) / '__init__.py').read_bytes(), b'')
