from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from services.entrega_directa import buscar_rustc, comprobar_rust, reparar_rust


class ReparacionRust(TestCase):
    @skipUnless(buscar_rustc(), "Requiere rustc")
    def test_referencia_dentro_de_tupla(self):
        fuente = """fn main() {
    let valor = &String::from("abc");
    match (valor, 1) {
        ("abc", _) => (),
        _ => (),
    }
}"""
        final, error = comprobar_rust(fuente, buscar_rustc())
        self.assertFalse(error, error)
        self.assertIn("valor.as_str()", final)

    @skipUnless(buscar_rustc(), "Requiere rustc")
    def test_tupla_con_patron_incompleto(self):
        fuente = '''fn main() {
    match ("abs", Ok::<i32, ()>(1), 0) {
        ("abs", Ok(x)) => println!("{}", x.abs()),
        _ => (),
    }
}'''
        final, error = comprobar_rust(fuente, buscar_rustc())
        self.assertFalse(error, error)
        self.assertIn('("abs", Ok(x), _)', final)

    @patch("services.entrega_directa.comprobar_rust")
    def test_reparacion_de_linea_tras_estancarse(self, compilar):
        fuente = "fn main() {\n    f();\n}\n"
        error = "error[E0425]: cannot find function\n --> main.rs:2:5"
        final = fuente.replace("f();", 'println!("hola");')
        compilar.side_effect = [(fuente, error), (final, "")]
        generar = Mock(side_effect=[""] * 3 + ['\x60\x60\x60rust\nprintln!("hola");\n\x60\x60\x60'])
        self.assertEqual(reparar_rust(fuente, "rustc", "hola", generar, False, None), (final, ""))
        self.assertEqual(compilar.call_args.args[0], final)

    @patch("services.entrega_directa.comprobar_rust")
    def test_avance_mas_de_tres_intentos(self, compilar):
        compilar.side_effect = [(str(n), "error[E0425]: falta dato\n" * n) for n in range(5,-1,-1)]
        generar = Mock(side_effect=[f"\x60\x60\x60rust\n{n}\n\x60\x60\x60" for n in range(4,-1,-1)])
        self.assertEqual(reparar_rust("5", "rustc", "", generar, False, None), ("0", ""))
        self.assertEqual(generar.call_count, 5)
