"""Componente de cálculo reutilizable, sin evaluar texto como JavaScript."""
from services.banco_visual import css, tema

VISTA = r"""
<style>
*{box-sizing:border-box}body{margin:0;background:#100f15;color:white;font-family:system-ui;
background-image:radial-gradient(ellipse at 25% 0%,color-mix(in srgb,var(--ac2) 23%,transparent),transparent 56%),
radial-gradient(ellipse at 85% 90%,color-mix(in srgb,var(--ac) 12%,transparent),transparent 50%)}
.z-stage{min-height:100svh;display:grid;place-items:center;padding:12px}
.z-calc{width:min(100%,390px);min-width:0;background:linear-gradient(135deg,#ffffff0c,transparent 55%),#151419dc}
.z-calc header{display:flex;align-items:center;gap:9px;margin:0 2px 18px;font-size:14px;font-weight:550}
.z-calc header:before{content:'';width:8px;height:8px;background:var(--ac);border-radius:50%;box-shadow:0 0 14px var(--ac)}
.z-calc header span{margin-left:auto;color:var(--ac);font:600 11px system-ui;letter-spacing:2px}
.z-screen{text-align:right;background:#050507a8;box-shadow:inset 0 3px 9px #0004;
padding:14px 16px;border-radius:18px;border:1px solid #fff2;margin-bottom:16px}
.z-screen small{display:block;height:20px;color:#ccc8d0;overflow:hidden;white-space:nowrap}
#z-out{display:block;font:450 clamp(26px,8vw,40px) system-ui;overflow:auto;font-variant-numeric:tabular-nums}
.z-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:clamp(6px,1.5vw,10px)}
.z-grid button{height:clamp(44px,7.2svh,62px);font-size:18px}
.z-grid button:nth-child(-n+4){font-size:15px}
</style>
<main class="z-stage"><section class="z-panel z-calc" aria-label="Calculadora científica">
<header>Calculadora científica <span>RAD</span></header>
<div class="z-screen"><small id="z-history"></small><output id="z-out" aria-live="polite">0</output></div>
<div class="z-grid"></div></section></main>
<script>
(()=>{
const grid=document.querySelector('.z-grid'),out=document.querySelector('#z-out'),hist=document.querySelector('#z-history');
const keys=['sin','cos','tan','√','C','⌫','^','÷','7','8','9','×','4','5','6','−','1','2','3','+','π','0','.','='];
const btn=new Map(), ops={'+':(a,b)=>a+b,'−':(a,b)=>a-b,'×':(a,b)=>a*b,'÷':(a,b)=>b===0?NaN:a/b,'^':Math.pow};
const unary={sin:Math.sin,cos:Math.cos,tan:Math.tan,'√':Math.sqrt};
let x='0',a=null,op='',next=true,done=false;
const fmt=n=>Number.isFinite(n)?String(+n.toPrecision(12)):'Error';
function clear(){x='0';a=null;op='';next=true;done=false;hist.textContent=''}
function solve(){
 if(!op)return;
 const b=Number(x);
 hist.textContent=a+' '+op+' '+x+' =';
 x=fmt(ops[op](a,b));op='';a=null;next=true;done=true;
}
function press(k){
 if(x==='Error')clear();
 if(k==='C')clear();
 else if(k==='⌫'){if(!next)x=x.slice(0,-1)||'0';else clear()}
 else if(k==='=')solve();
 else if(k in unary){
   hist.textContent=k+'('+x+')';x=fmt(unary[k](Number(x)));next=true;done=true;
 }else if(k in ops){
   if(op&&(!next||done))solve();
   if(x!=='Error'){a=Number(x);op=k;next=true;done=false;hist.textContent=x+' '+k}
 }else if(k==='π'){x=fmt(Math.PI);next=true;done=true}
 else{
   if(next){x='0';if(!op)hist.textContent='';next=false;done=false}
   if(k==='.'&&x.includes('.'))return;
   if(x.length<15)x=(x==='0'&&k!=='.'?'':x)+k;
 }
 out.textContent=x;
}
for(const k of keys){
 const b=document.createElement('button');b.type='button';b.textContent=k;
 b.className='z-btn '+(k==='='?'z-main':k==='C'?'z-danger':k in ops||k in unary?'z-alt':'');
 b.setAttribute('aria-label',({'⌫':'Borrar cifra','C':'Limpiar','√':'Raíz cuadrada','^':'Potencia','=':'Resultado'})[k]||k);
 b.onclick=()=>press(k);grid.append(b);btn.set(k,b);
}
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return;
 const k=({'/':'÷','*':'×','-':'−',',':'.',Enter:'=',Backspace:'⌫',Escape:'C',Delete:'C'})[e.key]||e.key;
 if(!btn.has(k))return;
 e.preventDefault();press(k);const b=btn.get(k);b.classList.add('activa');setTimeout(()=>b.classList.remove('activa'),110);
});
})();
</script>
"""


def montar(pedido, propuesta, colores):
    estilo = css(tema(pedido, propuesta, colores))
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Calculadora científica</title><style>' + estilo + '</style></head><body>'
            + VISTA + '</body></html>\n')
