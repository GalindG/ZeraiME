import unittest
from unittest.mock import Mock, patch

from services import pruebas_rust
from services.entrega_directa import buscar_rustc


class PruebasRust(unittest.TestCase):
    def test_descarta_cambio_aislado(self):
        original = "a\nb\nc\nd\ne\nf\n"
        nuevo = "A\nb\nc\nd\ne\nF\n"
        self.assertCountEqual(
            list(pruebas_rust.quitar_cambio_independiente(original, nuevo)),
            [original.replace("a", "A"), original.replace("f", "F")],
        )

    def test_repara_activa_codigo(self):
        from services.chat_rapido import ruta

        self.assertEqual(
            ruta("Repara el programa en Rust y ejecuta las pruebas"), "constructor"
        )

    @patch("services.entrega_directa.actual")
    @patch("services.entrega_directa.buscar_rustc", return_value="rustc")
    @patch("services.pruebas_rust.revisar")
    def test_respeta_edicion_concurrente(self, revisar, buscar, contexto):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from services.entrega_directa import intentar

        with TemporaryDirectory() as td:
            contexto.return_value.workspace = td
            ruta = Path(td) / "ejemplo.rs"
            ruta.write_text("#[test] fn algo(){}", encoding="utf8")

            def cambiar(*args):
                ruta.write_text("externo", encoding="utf8")
                return "nuevo", "ok"

            revisar.side_effect = cambiar
            res = intentar(
                "Repara en un solo archivo ejemplo.rs y pasa las pruebas",
                {"modo_motor": "Local"},
                lambda *_: True,
                Mock(),
                None,
            )
            self.assertIn("cambió", res)
            self.assertEqual(ruta.read_text(encoding="utf8"), "externo")

    @patch(
        "services.entrega_directa.comprobar_rust", side_effect=lambda src, _: (src, "")
    )
    @patch(
        "services.pruebas_rust.ejecutar",
        side_effect=[
            (True, "ok"),
            (False, "salida incorrecta"),
            (True, "ok"),
            (True, "ok"),
        ],
    )
    def test_repara_funcion_conservando_main_y_pruebas(self, ejecutar, compilar):
        inicial = 'fn valor()->u8 {\n    1\n}\nfn main() {\n    println!("{}",valor());\n}\n#[test] fn positivo(){assert!(valor()>0)}\n'
        modelo = Mock(return_value="```rust\nfn valor()->u8 {\n    2\n}\n```")
        final, estado = pruebas_rust.revisar(
            inicial,
            "rustc",
            "pedido",
            modelo,
            False,
            None,
            {"entrada": "", "salida": "2"},
        )
        self.assertEqual(final, inicial.replace("    1", "    2"))
        self.assertIn("salida incorrecta", modelo.call_args.args[1])
        self.assertIn("entrada/salida", estado)
        self.assertEqual(ejecutar.call_count, 4)

    @unittest.skipUnless(buscar_rustc(), "Requiere Rust")
    def test_ejecucion_real(self):
        try:
            import wasmtime  # noqa: F401

            rustc = buscar_rustc()
            for prueba, esperado in [
                ("assert!(true)", True),
                ("assert!(false)", False),
                ("loop {}", False),
            ]:
                with self.subTest(prueba=prueba):
                    ok, _ = pruebas_rust.ejecutar(
                        "#[test] fn verificar(){" + prueba + "}", rustc
                    )
                    self.assertEqual(ok, esperado)
        except (ImportError, FileNotFoundError) as e:
            self.skipTest(str(e))
        except OSError as e:
            if "wasm32-wasip1" not in str(e):
                raise
            self.skipTest(str(e))

    @patch("services.pruebas_rust.ejecutar", return_value=(False, "falló"))
    def test_no_acepta_quitar_pruebas(self, ejecutar):
        fuente = "fn main(){}\n#[test] fn test_a(){assert!(false)}"
        modelo = Mock(return_value="```rust\nfn main(){}\n```")
        final, estado = pruebas_rust.revisar(
            fuente, "rustc", "pedido", modelo, False, None
        )
        self.assertEqual(final, fuente)
        self.assertIn("no pasaron", estado)
        ejecutar.assert_called_once()

    @patch("services.entrega_directa.comprobar_rust")
    @patch(
        "services.pruebas_rust.ejecutar",
        side_effect=[(False, "prueba fallida"), (True, "ok")],
    )
    def test_repite_sobre_la_correccion(self, ejecutar, compilar):
        inicial = "fn f()->u8{0}\n#[test] fn test_a(){assert_eq!(f(),1)}\n"
        corregido = inicial.replace("{0}", "{1}")
        compilar.return_value = (corregido, "")
        modelo = Mock(return_value="```rust\n" + corregido + "```")
        final, estado = pruebas_rust.revisar(
            inicial, "rustc", "pedido", modelo, False, None
        )
        self.assertEqual(final, corregido)
        self.assertIn("prueba fallida", modelo.call_args.args[1])
        self.assertEqual(ejecutar.call_count, 2)
        self.assertIn("Pasaron", estado)

    @unittest.skipUnless(buscar_rustc(), "Requiere Rust")
    def test_claves_doblemente_referenciadas(self):
        from services.entrega_directa import comprobar_rust

        codigo = """use std::collections::HashMap;
fn main(){
    let mut tabla = HashMap::<String,u32>::new();
    tabla.insert("a".to_string(), 1);
    let clave = &"a";
    let _ = tabla.get(clave);
    let _ = tabla[clave];
    let _ = tabla.get("a");
}
"""
        final, error = comprobar_rust(codigo, buscar_rustc())
        self.assertFalse(error, error)
        self.assertIn("tabla.get(*clave)", final)
        self.assertIn("tabla[*clave]", final)
        self.assertIn('tabla.get("a")', final)

    @unittest.skipUnless(buscar_rustc(), "Requiere Rust")
    def test_contrato_stdin_real(self):
        codigo = 'fn main(){let mut s = String::new();std::io::stdin().read_line(&mut s).unwrap();println!("{}",s.trim().to_uppercase());}'
        try:
            caso = {"entrada": "árbol\n", "salida": "ÁRBOL\n"}
            ok, diagnostico = pruebas_rust.ejecutar(codigo, buscar_rustc(), caso)
            self.assertTrue(ok, diagnostico)
            caso["salida"] = "falso"
            self.assertFalse(pruebas_rust.ejecutar(codigo, buscar_rustc(), caso)[0])
        except ImportError:
            self.skipTest("Requiere Wasmtime")
        except OSError as e:
            if "wasm32-wasip1" not in str(e):
                raise
            self.skipTest(str(e))

    def test_no_acepta_ordenes_en_el_contrato(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as td:
            root = Path(td)
            self.assertIsNone(pruebas_rust.contrato(root))
            (root / "tests").mkdir()
            (root / "tests/entrada_salida.json").write_text(
                '{"entrada":"a","salida":"b","cmd":"x"}', encoding="utf8"
            )
            with self.assertRaises(ValueError):
                pruebas_rust.contrato(root)
