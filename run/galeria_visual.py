"""Genera una galería autocontenida sin servicios ni dependencias externas."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.banco_visual import PALETAS, RADIOS, MATERIALES, css, tema


def galeria():
    from services.banco_visual import variables
    nombres = {"ambar":"Ámbar","oceano":"Océano","capsula":"Cápsula","neon":"Neón"}
    def opciones(valores):
        return "".join(f'<option value="{k}">{nombres.get(k,k.title())}</option>' for k in valores)
    muestras = "".join(
        f'<button title="{nombres.get(k,k.title())}" aria-label="{nombres.get(k,k.title())}" '
        f'data-p="{k}" style="background:linear-gradient(135deg,{a},{b})"></button>'
        for k,(a,b) in PALETAS.items())
    import json
    # Mantener la demo y las entregas HTML en la misma versión del banco.
    estilos = {m:variables(tema(m)) for m in MATERIALES}
    return """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZeraiME · Banco visual</title><style>""" + css(tema("azul")) + """
*{box-sizing:border-box}body{background:#0d101a;color:#f4f6ff;margin:0;font:16px system-ui;min-height:100svh;
background-image:radial-gradient(ellipse at 80% 10%,color-mix(in srgb,var(--ac2) 21%,transparent),transparent 55%)}
main{width:min(1100px,92%);margin:auto;padding:5vh 0}small{letter-spacing:.17em;font-weight:640;color:var(--ac)}
h1{font-size:clamp(30px,4vw,50px);letter-spacing:-.045em;margin:10px 0 28px}h2{letter-spacing:-.035em;margin:0;font-size:24px}
article{display:grid;grid-template-columns:1fr 1.5fr;gap:24px}section,aside{min-width:0}
aside{display:grid;gap:18px;align-content:start;background:#11141e;border:1px solid #ffffff25;padding:22px;border-radius:24px}
#swatches{display:grid;grid-template-columns:repeat(6,1fr);gap:12px}
#swatches button{width:100%;aspect-ratio:1;border-radius:50%;border:1px solid #fff4;cursor:pointer}
#swatches [aria-pressed=true]{outline:2px solid white;outline-offset:3px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}
section{display:grid;gap:22px;align-content:start}section .z-btn{padding:0 16px}
label{font-size:14px}section label:not(.z-field){display:flex;align-items:center;gap:9px}
#sample{font:400 20px system-ui;height:120px}code{color:var(--ac)}.z-details p{font-size:14px}
#note{font-size:14px;min-height:20px}hr{border:0;border-top:1px solid var(--borde);width:100%;margin:0}
@media(max-width:790px){article{grid-template-columns:1fr}#swatches{grid-template-columns:repeat(9,1fr);gap:8px}}
@media(max-width:440px){.pair{grid-template-columns:1fr}#swatches{grid-template-columns:repeat(6,1fr)}}
</style></head><body><main><small>ZERAIME &nbsp; / &nbsp; ESTUDIO VISUAL</small>
<h1>Diseña tu interfaz</h1><article><aside>
<div class="row"><h2>Paleta</h2><code id="hex"></code></div><div id="swatches">""" + muestras + """</div>
<label class="z-field">Color<select class="z-select" id="palette">""" + opciones(PALETAS) + """</select></label>
<div class="pair"><label class="z-field">Material<select class="z-select" id="finish">""" + opciones(MATERIALES) + """</select></label>
<label class="z-field">Forma<select class="z-select" id="shape">""" + opciones(RADIOS) + """</select></label></div>
<output id="choice"></output></aside>
<section class="z-panel"><div class="row"><h2>Vista previa</h2><span class="z-badge">En vivo</span></div>
<div class="pair"><label class="z-field">Tipografía<select class="z-select" id="font"><option>Segoe UI</option><option>Georgia</option><option>Consolas</option></select></label>
<label class="z-field">Tamaño<input id="size" class="z-range" type="range" min="14" max="32" value="20"></label></div>
<textarea id="sample" aria-label="Muestra de texto" class="z-input">Un lugar para tus ideas.</textarea>
<div class="row"><label><input id="bold" class="z-switch" type="checkbox" role="switch">Negrita</label>
<label><input id="italic" class="z-check" type="checkbox">Cursiva</label>
<label><input class="z-check" type="radio" name="align" value="left" checked>Izquierda</label>
<label><input class="z-check" type="radio" name="align" value="center">Centro</label></div>
<progress class="z-progress" aria-label="Tamaño de fuente" id="meter" max="32" value="20"></progress>
<details class="z-details"><summary>Cómo usar este diseño</summary><p>Pide a ZeraiME el color, material y forma que ves bajo la paleta. Puedes copiar la selección con el botón de abajo.</p></details>
<div class="row"><button class="z-btn z-danger" id="reset">Restablecer</button>
<button class="z-btn z-alt" id="random">Combinar</button><button class="z-btn z-main" id="copy">Copiar estilo</button></div>
<output id="note" aria-live="polite"></output></section></article></main>
<script>const colors=""" + json.dumps(PALETAS) + ", radii=" + json.dumps(RADIOS) + ", surfaces=" + json.dumps(estilos) + """;
const $=id=>document.getElementById(id),p=$('palette'),m=$('finish'),r=$('shape'),t=$('sample');
function apply(){
 const [a,b]=colors[p.value],style=document.documentElement.style;
 style.cssText=surfaces[m.value];style.setProperty('--ac',a);style.setProperty('--ac2',b);style.setProperty('--radio',radii[r.value]);
 $('hex').textContent=a.toUpperCase();$('choice').textContent=[p,m,r].map(s=>s.selectedOptions[0].text).join(' · ');
 document.querySelectorAll('[data-p]').forEach(el=>el.setAttribute('aria-pressed',el.dataset.p===p.value));
 t.style.fontFamily=$('font').value;t.style.fontSize=$('size').value+'px';$('meter').value=$('size').value;
 t.style.fontWeight=$('bold').checked?'700':'400';t.style.fontStyle=$('italic').checked?'italic':'normal';
 t.style.textAlign=document.querySelector('[name=align]:checked').value;$('note').textContent='';
}
document.querySelectorAll('[data-p]').forEach(el=>el.onclick=()=>{p.value=el.dataset.p;apply()});
document.addEventListener('input',apply);
$('reset').onclick=()=>{p.value='oceano';m.value='vidrio';r.value='suave';$('font').selectedIndex=0;$('size').value=20;
$('bold').checked=$('italic').checked=false;document.querySelector('[name=align]').checked=true;apply()};
$('random').onclick=()=>{for(const s of [p,m,r])s.selectedIndex=Math.floor(Math.random()*s.length);apply()};
$('copy').onclick=async()=>{const msg='Usa el banco visual de ZeraiME con este estilo: '+$('choice').textContent;
try{await navigator.clipboard.writeText(msg);$('note').textContent='Estilo copiado'}catch{$('note').textContent=msg}};
$('reset').click()</script></body></html>"""


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv)>1 else "galeria.html")
    destino.write_text(galeria(), encoding="utf8")
