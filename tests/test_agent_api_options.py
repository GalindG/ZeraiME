import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from services.api_client import ClienteAPIOnline
from services.run_context import RunContext, usar
from services.tools.evidencia_plan import EvidenciasPlan
from services.tools.progreso import Vigilancia


class APIAgenteTests(TestCase):
    def test_reintento_de_parametro_expresamente_incompatible(self):
        cliente = ClienteAPIOnline("", "https://api.invalid/v1", "modelo",
                                   parametros={"presence_penalty": 0.2})
        rechazo = Mock(status_code=400)
        rechazo.json.return_value = {"error": {"message": "Unsupported presence_penalty"}}
        aceptado = Mock(status_code=200)
        aceptado.json.return_value = {"choices": [{"message": {"content": "respuesta"}}]}
        with patch.object(cliente._sesion, "post", side_effect=[rechazo, aceptado]) as post:
            self.assertEqual(str(cliente.invoke([{"role": "user", "content": "hola"}])), "respuesta")
        self.assertIn("presence_penalty", post.call_args_list[0].kwargs["json"])
        self.assertNotIn("presence_penalty", post.call_args_list[1].kwargs["json"])
        rechazo.close.assert_called_once()

    def test_cambio_de_version_y_nuevo_modulo(self):
        with tempfile.TemporaryDirectory() as carpeta, usar(RunContext("progreso", carpeta)):
            raiz = Path(carpeta)
            archivo = raiz / "index.html"
            archivo.write_text("<h1>v99</h1>", encoding="utf-8")
            vigilancia = Vigilancia()
            vigilancia.registrar_llamada("leer", {"nombre": "index.html"})
            archivo.write_text("<h1>v100</h1>", encoding="utf-8")
            self.assertFalse(vigilancia.avanzar())
            vigilancia.registrar_llamada("crear", {"nombre": "app.js"})
            (raiz / "app.js").write_text("console.log('Notas');", encoding="utf-8")
            self.assertTrue(vigilancia.avanzar())
            self.assertEqual({p[0] for p in vigilancia.resumen()}, {"app.js", "index.html"})

    def test_documento_estructurado_creado_y_registrado(self):
        from services.tools.catalogo import registrar_catalogo
        from services.tools.registro import obtener

        with tempfile.TemporaryDirectory() as carpeta, usar(RunContext(
                "documento", carpeta, '{"modo_api_codigo":true,"modo_api_chat":true}')):
            registrar_catalogo()
            ruta = Path(carpeta) / "informe.pdf"
            params = {"tipo": "pdf", "ruta": str(ruta), "titulo": "Informe",
                      "contenido": '[{"titulo":"Notas","texto":"Una nota observada"}]'}
            resultado = obtener("documento_crear").ejecutar(params)
            self.assertTrue(resultado.ok, str(resultado))
            self.assertTrue(ruta.read_bytes().startswith(b"%PDF"))
            evidencia = EvidenciasPlan()
            evidencia.registrar("documento_crear", params, resultado.datos, str(resultado), None, 1)
            self.assertTrue(evidencia.buscar("creacion", {"texto": "informe.pdf"}, ["informe.pdf"])[0])
