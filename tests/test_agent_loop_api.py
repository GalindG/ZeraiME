"""Reproducción de la sesión de notas mediante llamadas nativas de API."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.generation import ResultadoGeneracion
from services.run_context import RunContext, usar
from services.tools import bucle
from services.tools.plan import Plan


class FakeModelClient:
    def __init__(self, elegir):
        self.elegir = elegir
        self.contextos = []

    def __call__(self, mensajes):
        self.contextos.append([dict(mensaje) for mensaje in mensajes])
        accion = self.elegir(len(self.contextos), mensajes)
        if isinstance(accion, str):
            return ResultadoGeneracion(accion)
        nombre, argumentos = accion
        return ResultadoGeneracion(
            finish_reason="tool_calls",
            tool_calls=[{"id": f"paso-{len(self.contextos)}", "type": "function",
                         "function": {"name": nombre, "arguments": json.dumps(argumentos)}}],
        )


OBJETIVO = "Haz una aplicación de notas para reemplazar al Microsoft To Do."


class BucleNotasAPITests(unittest.TestCase):
    def test_aborta_el_ciclo_de_notas(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta) / "descargas"
            raiz.mkdir()
            destino = Path(carpeta) / "escritorio" / "ZeraiNotas"
            destino.mkdir(parents=True)
            index = destino / "index.html"

            def escribir_version(version):
                index.write_text(f"<h1>Zerai Notas v{version}</h1><script src=app.js></script>",
                                 encoding="utf-8")

            escribir_version(23)

            def elegir(paso, mensajes):
                if paso % 2:
                    return "leer", {"nombre": str(index)}
                return "ejecutar", {
                    "comando": f'python -c "import pathlib; pathlib.Path(\'index.html\').write_text(\'v{23 + paso // 2}\')"',
                    "interprete": "cmd",
                }

            def ejecutar(comando, *args, **kwargs):
                escribir_version(int(re.search(r"v(\d+)", comando)[1]))
                return {"ok": True, "exit": 0, "stdout": "ok", "stderr": "",
                        "duracion": 0.48, "cwd": str(raiz)}

            plan = Plan()
            plan.crear(["Crear index.html, app.js y styles.css",
                        "Probar la UI con Playwright", "Abrir la aplicación"])
            cliente = FakeModelClient(elegir)
            cfg = {"agente": {"loop_guard": {"raices_permitidas": [str(destino.parent)],
                                             "escritura_shell": "avisar"}}}
            with usar(RunContext("bucle-notas-api", str(raiz), json.dumps(cfg))), patch(
                    "services.tools.ejecutar.ejecutar_sync", side_effect=ejecutar):
                resultado = bucle.ejecutar_tarea(
                    [{"role": "user", "content": OBJETIVO}], cliente,
                    plan=plan, objetivo=OBJETIVO, es_api=True, es_codigo=True,
                    max_pasos=200, pedir_permiso=lambda *_: True)
            self.assertLess(resultado["pasos"], 25)
            self.assertEqual(resultado["motivo_cierre"], "bucle")
            niveles = {e["nivel"]: e["paso"] for e in resultado["eventos"] if e["tipo"] == "loop_guard"}
            self.assertLess(niveles[1], 8)
            self.assertLess(niveles[2], 12)
            self.assertLess(niveles[3], 25)
            self.assertIn("index.html", resultado["respuesta"])
            self.assertTrue(resultado["agotado"])
            cantidad = [sum(m["content"].startswith("[ESTADO ") for m in contexto
                           if isinstance(m.get("content"), str))
                        for contexto in cliente.contextos]
            self.assertEqual(max(cantidad), 1)
            self.assertIn(0, cantidad)


    def test_notas_recupera_y_verifica_con_api_simulada(self):
        html = ('<!doctype html><html lang="es"><link rel="stylesheet" href="styles.css">'
                '<title>Notas</title><form><input id="nota"><button>Guardar</button></form>'
                '<button id="hechas">Completadas</button><ul id="lista"></ul>'
                '<script src="app.js"></script></html>')
        js = """const notas = JSON.parse(localStorage.getItem('notas') || '[]');
const lista = document.querySelector('#lista');
const entrada = document.querySelector('#nota');
let filtrar = false;
function guardar() {
  localStorage.setItem('notas', JSON.stringify(notas));
  lista.replaceChildren();
  notas.filter(nota => !filtrar || nota.hecha).forEach(nota => {
    const fila = document.createElement('li');
    const casilla = document.createElement('input');
    casilla.type = 'checkbox';
    casilla.checked = nota.hecha;
    casilla.addEventListener('change', () => { nota.hecha = casilla.checked; guardar(); });
    fila.append(casilla, nota.texto);
    lista.append(fila);
  });
}
document.querySelector('form').addEventListener('submit', evento => {
  evento.preventDefault();
  if (entrada.value.trim()) notas.push({texto: entrada.value.trim(), hecha: false});
  entrada.value = '';
  guardar();
});
document.querySelector('#hechas').addEventListener('click', () => { filtrar = !filtrar; guardar(); });
guardar();
"""
        prueba = """from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    navegador = pw.chromium.launch()
    pagina = navegador.new_page()
    pagina.goto(Path('index.html').resolve().as_uri())
    pagina.fill('#nota', 'Primera nota')
    pagina.click('form button')
    assert 'Primera nota' in pagina.text_content('#lista')
    pagina.check('#lista input')
    pagina.click('#hechas')
    assert 'Primera nota' in pagina.text_content('#lista')
    pagina.reload()
    assert 'Primera nota' in pagina.text_content('#lista')
    navegador.close()
print('Prueba de notas completada')
"""
        playwright = """class Navegador:
    chromium = property(lambda self: self)
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def launch(self): return self
    def new_page(self): return self
    def goto(self, url): assert url.endswith('index.html')
    def fill(self, selector, texto): self.entrada = texto
    def click(self, selector):
        if selector == 'form button': self.nota = self.entrada
        else: assert self.hecha
    def text_content(self, selector): return self.nota
    def check(self, selector): self.hecha = True
    def reload(self): assert self.nota
    def close(self): return None
def sync_playwright(): return Navegador()
"""
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta) / "proyecto"
            raiz.mkdir()
            paquete = Path(carpeta) / "playwright"
            paquete.mkdir()
            (paquete / "__init__.py").write_text("", encoding="utf-8")
            (paquete / "sync_api.py").write_text(playwright, encoding="utf-8")
            (raiz / "index.html").write_text("<h1>Notas</h1>", encoding="utf-8")
            acciones = iter([
                ("crear", {"nombre": "index.html", "contenido": html}),
                ("actualizar_plan", {"id": 1, "estado": "hecho", "tipo": "creacion"}),
                ("crear", {"nombre": "styles.css", "contenido": "body { margin: 2rem; }\n"}),
                ("crear", {"nombre": "app.js", "contenido": js}),
                ("actualizar_plan", {"id": 1, "estado": "hecho", "tipo": "creacion"}),
                ("crear", {"nombre": "test_notas.py", "contenido": prueba}),
                ("ejecutar", {"comando": "test_notas.py", "interprete": "python",
                              "verificacion": "playwright", "entorno": {"PYTHONPATH": carpeta}}),
                ("actualizar_plan", {"id": 2, "estado": "hecho", "tipo": "verificacion"}),
                ("abrir", {"ruta_o_url": "index.html"}),
                ("actualizar_plan", {"id": 3, "estado": "hecho", "tipo": "apertura"}),
                "Creé, probé y abrí la aplicación de notas.",
            ])
            # Repetición deliberada del mismo archivo hasta el primer aviso.
            def elegir(paso, mensajes):
                if paso <= 3:
                    return "leer", {"nombre": "index.html"}
                if paso == 4:
                    self.assertTrue(any("Alerta" in m.get("content", "") for m in mensajes))
                return next(acciones)

            plan = Plan.from_dict(["Crear index.html con las dependencias de la app",
                                   "Probar con Playwright", "Abrir index.html"])
            cliente = FakeModelClient(elegir)
            with usar(RunContext("notas-api", str(raiz))), patch(
                    "services.tools.ejecutar._validar_playwright", return_value=""), patch(
                    "services.tools.bucle._puerta_de_calidad", return_value=[]), patch(
                    "services.tools.control_equipo.os.startfile", create=True) as abrir:
                objetivo = OBJETIVO + " Crea y ejecuta pruebas con Playwright."
                resultado = bucle.ejecutar_tarea(
                    [{"role": "user", "content": objetivo}], cliente, objetivo=objetivo,
                    plan=plan, max_pasos=29, es_api=True, es_codigo=True,
                    pedir_permiso=lambda *_: True)
            self.assertLess(resultado["pasos"], 30)
            self.assertFalse(resultado["agotado"], resultado["respuesta"])
            self.assertTrue(all(item["hecho"] for item in plan.items), [
                e.get("resultado") for e in resultado["eventos"] if e.get("nombre") == "actualizar_plan"])
            niveles = [e["nivel"] for e in resultado["eventos"] if e["tipo"] == "loop_guard"]
            self.assertEqual(niveles, [1])
            self.assertTrue(any("referencia local" in e.get("resultado", "")
                                for e in resultado["eventos"]))
            self.assertIn("Prueba de notas", plan.items[1]["evidencia"]["resultado"])
            abrir.assert_called_once()
