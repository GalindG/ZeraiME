"""Genera una galería autocontenida sin servicios ni dependencias externas."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.banco_visual import PALETAS, RADIOS, MATERIALES, css, tema


def galeria():
    estilos, paneles = [], []
    for i, nombre in enumerate(PALETAS):
        valores = tema(nombre)
        estilos.append(css(valores).split("}", 1)[0].replace(":root", "#p"+str(i))+"}")
        paneles.append(f"""<section class="z-panel" id="p{i}">
        <header><i></i>{('Ámbar','Océano','Menta','Lavanda','Coral','Perla')[i]}<code>{valores[0]}</code></header>
        <div><button class="z-btn">7</button><button class="z-btn z-alt">√</button>
        <button class="z-btn z-danger">C</button><button class="z-btn z-main">=</button></div>
        <button class="z-btn z-main wide">Guardar cambios</button></section>""")
    for m in MATERIALES:
        estilos.append(css(tema(m)).split("}",1)[0].replace(":root",f'body[data-material="{m}"] section').replace(
            "--ac:#ffb46b;--ac2:#ff7850;--radio:16px;", "")+"}")
    for r, valor in RADIOS.items():
        estilos.append('body[data-forma="'+r+'"] .z-btn{border-radius:'+valor+'}')
    return """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZeraiME · Banco visual</title><style>""" + css(tema("")) + "".join(estilos) + """
*{box-sizing:border-box}body{background:radial-gradient(ellipse at 15% 0,#492f25,transparent 55%),
radial-gradient(ellipse at 100% 100%,#25253d,transparent 55%),#100f13;color:#fff9f5;
margin:0;min-height:100vh;font:16px system-ui;padding:clamp(20px,5vw,70px)}
main{max-width:1100px;margin:auto}small{letter-spacing:.18em;color:#ffc589;font-weight:600}
h1{font-size:clamp(34px,5vw,54px);letter-spacing:-.05em;margin:12px 0 22px}
nav,header{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:18px;margin:28px 0}
header{font-size:20px;font-weight:600;margin-bottom:26px}header i{width:12px;height:12px;background:var(--ac);
box-shadow:0 0 18px var(--ac);border-radius:50%}code{margin-left:auto;color:var(--ac);font-size:13px}
section div{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}section .z-btn{min-height:52px;font-size:18px}
section .wide{width:100%;margin-top:14px;font-size:15px}label{color:#ddd7d5}select{margin-left:10px}
</style><main><small>ZERAIME &nbsp; / &nbsp; DISEÑO LOCAL</small><h1>Banco de botones</h1>
<nav><label>Material<select class="z-input" onchange="document.body.dataset.material=this.value">
<option value="vidrio">Vidrio</option><option value="contorno">Contorno</option><option value="mate">Mate</option></select></label>
<label>Forma<select class="z-input" onchange="document.body.dataset.forma=this.value">
<option value="suave">Suave</option><option value="capsula">Cápsula</option><option value="recto">Recta</option></select></label>
</nav><article>""" + "".join(paneles) + """</article><output>Prueba un botón para ver su estilo.</output>
<script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{
const nombre=b.closest('section').querySelector('header').childNodes[1].textContent;
document.querySelector('output').textContent=nombre+' · '+b.textContent+' · '+getComputedStyle(b).borderRadius;
});</script></main></html>"""


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv)>1 else "galeria.html")
    destino.write_text(galeria(), encoding="utf8")
