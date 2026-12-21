"""Prueba positiva y negativa de la imagen real con proyectos temporales sin red."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import quality_gate as gate


def comprobar(archivos, esperados, correcto=True):
    with TemporaryDirectory(prefix="ZeraiME-offline-") as td:
        root = Path(td)
        for rel, texto in archivos.items():
            p = root / rel
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text(texto, encoding="utf8", newline="\n")
        informe = gate._ejecutar_contenedor(root, [], "complete", 180)
        if not informe:
            raise RuntimeError("Docker no devolvió resultados.")
        print(json.dumps(informe, ensure_ascii=False), flush=True)
        pasos = [p["nombre"] for p in informe["pasos"] if p.get("ok") == correcto]
        if informe["ok"] != correcto or any(
            not any(s in paso for paso in pasos) for s in esperados
        ):
            raise RuntimeError("Verificación incompleta: " + str(esperados))
        if any((root / k).read_text(encoding="utf8") != v for k, v in archivos.items()):
            raise RuntimeError("Cambió el proyecto original")


if __name__ == "__main__":
    if not gate.imagen_fresca():
        raise SystemExit("Construye primero la imagen.")
    caso = json.dumps({"entrada": "7\n", "salida": "14\n"})
    comprobar(
        {
            "Cargo.toml": '[package]\nname="muestra"\nversion="0.1.0"\nedition="2021"\n',
            "src/lib.rs": "pub fn doble(n:i64)->i64{n*2}\n#[test] fn test_doble(){assert_eq!(doble(3),6);}\n",
            "go.mod": "module example.org/muestra\n\ngo 1.21\n",
            "factor.go": "package muestra\nfunc Doble(n int) int {return n*2}\n",
            "factor_test.go": 'package muestra\nimport "testing"\nfunc TestDoble(t *testing.T){if Doble(3)!=6{t.Fatal("doble")}}\n',
            "salida.test.js": 'const test = require("node:test");\ntest("valor",()=>require("node:assert").equal(2+2,4));\n',
        },
        ["cargo test", "go test", "go vet", "Node tests"],
    )
    comprobar(
        {
            "seis.cpp": "#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<2*n;}",
            "siete.lua": "print(io.read('*n')*2)",
            "ocho.php": "<?php echo intval(fgets(STDIN))*2;",
            "nueve.rb": "puts gets.to_i*2",
            "diez.sh": "#!/bin/bash\nread -r n\necho $((2*n))\n",
            "once.ts": "const n: number = 7; console.log(n * 2);\n",
            **{
                "tests/" + n + ".io.json": caso
                for n in ("seis", "siete", "ocho", "nueve", "diez", "once")
            },
        },
        [
            "TypeScript",
            "ShellCheck",
            *[
                "Entrada/salida " + n
                for n in ("seis", "siete", "ocho", "nueve", "diez", "once")
            ],
        ],
    )
    comprobar(
        {
            "funciones.py": 'def doble(x:int)->int:\n    """\n    >>> doble(3)\n    6\n    """\n    return x*2\n',
            "test_aislamiento.py": "import os, pathlib, socket\n\ndef test_entorno():\n    assert os.getuid() != 0\n    assert os.statvfs('/workspace').f_flag & os.ST_RDONLY\n    assert {name for _,name in socket.if_nameindex()} == {'lo'}\n    assert not pathlib.Path('/var/run/docker.sock').exists()\n",
            "uno.rs": 'fn main(){let mut s=String::new(); std::io::stdin().read_line(&mut s).unwrap();println!("{}",s.trim().parse::<i32>().unwrap()*2);}\n#[test] fn suma(){assert_eq!(1+1,2)}',
            "dos.c": '#include <stdio.h>\nint main(void){int n;if(scanf("%d",&n)==1)printf("%d\\n",n*2);return 0;}',
            "tres.go": 'package main\nimport "fmt"\nfunc main(){var n int;fmt.Scan(&n);fmt.Println(n*2)}',
            "cuatro.js": 'console.log(Number(require("node:fs").readFileSync(0,"utf8"))*2);\n',
            "Cinco.java": "class Cinco { public static void main(String[] a){System.out.println(new java.util.Scanner(System.in).nextInt()*2);} }",
            **{
                "tests/" + n + ".io.json": caso
                for n in ("uno", "dos", "tres", "cuatro", "Cinco")
            },
            "pagina.html": '<!doctype html><html lang="es"><head><title>Sumar</title></head><body><button id="btn" type="button">Más</button><output id="total">0</output><script>document.getElementById("btn").onclick=()=>{document.getElementById("total").textContent="1";};</script></body></html>',
        },
        [
            "Hypothesis",
            "doctest",
            "pytest",
            "Rust tests",
            "Cppcheck",
            "Navegador real",
            *["Entrada/salida " + n for n in ("uno", "dos", "tres", "cuatro", "Cinco")],
        ],
    )
    comprobar(
        {
            "fallo.py": "def razon(x: int) -> float:\n    return 2 / x\n",
            "roto.js": "console.log(13);\n",
            "tests/roto.io.json": caso,
        },
        ["Hypothesis", "Entrada/salida roto"],
        False,
    )
