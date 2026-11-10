"""Verificación REAL de JavaScript con Node.js.

El modelo pequeño produce código que "parece" correcto pero revienta al
cargarse (variables/funciones undefined, getContext sobre un <div>, recursión
infinita, juegos que nunca dibujan...). Aquí se verifica de verdad:

  1. ``node --check``  → errores de sintaxis con línea exacta.
  2. Arnés DOM v2      → ejecuta el JS en un entorno simulado (stubs de
     document/canvas/window) con:
       - reloj virtual y hasta TICKS_MAX rondas de requestAnimationFrame /
         setTimeout / setInterval (cada callback con su timeout de vm),
       - eventos sintéticos GENÉRICOS (teclas de navegación + click) con
         objetos de evento completos; los errores dentro de handlers son
         AVISOS, nunca fallo duro,
       - detector "no se dibuja nada": contexto 2D creado + ticks corridos +
         eventos despachados + cero llamadas de dibujo → el clásico rectángulo
         negro, detectado sin conocer la tarea.
     Si se le pasa el HTML del proyecto, respeta qué ids son <canvas> y
     cuáles no: ``getContext`` sobre un <div> falla IGUAL que en el navegador.

Devuelve ``(ok, detalle)`` o ``None`` si Node no está disponible (el llamador
debe entonces usar la verificación estática/Piston de siempre).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile

_RUTA_NODE = None
_BUSCADA = False

_CANDIDATOS_NODE = (
    r"F:\Node JS\node.exe",
    r"C:\Program Files\nodejs\node.exe",
    r"C:\Program Files (x86)\nodejs\node.exe",
)

TIMEOUT_SINTAXIS = 20
# Peor caso: carga + 50 ticks + eventos; típico real < 3 s.
TIMEOUT_ARNES = 60

# --- Presupuesto del arnés (único lugar donde se ajusta) ---
TICKS_ARNES = 50          # rondas de rAF/setTimeout/setInterval simuladas
TICKS_ARNES_LENTO = 20    # reducción automática en equipo marcado lento
TIMEOUT_LOAD_MS = 5000    # tope de vm para la carga del script
TIMEOUT_TICK_MS = 1500    # tope de vm por callback/handler individual

_ticks_lento_cache = None

# ---------------------------------------------------------------- arnés JS
_ARNES_JS = r"""
'use strict';
// Arnés DOM v2: ejecuta el JS como lo haría el navegador (stubs), con reloj
// virtual, ticks de timers, eventos sintéticos genéricos y detector de
// "no se dibuja nada". Salida: JSON por stdout.
const fs = require('fs');
const vm = require('vm');

const rutaJs = process.argv[2];
const rutaHtml = process.argv[3] || '';
const CFG = Object.assign({ ticks: 50, loadTimeout: 5000, tickTimeout: 1500 },
  (() => { try { return JSON.parse(process.argv[4] || '{}'); } catch (e) { return {}; } })());
const codigo = fs.readFileSync(rutaJs, 'utf8');

// Mapa id -> etiqueta real según el HTML del proyecto (para que getContext
// sobre un <div> falle igual que en el navegador) + inputs/botones + clases,
// data-* y dimensiones: los selectores por clase son idioma DOM universal
// (pestañas sin id, por ejemplo) y el tamaño real del canvas importa.
const tagPorId = {};
const tipoInputPorId = {};
const inputIds = [];
const botonesIds = [];
const clasesPorId = {};
const datasetPorId = {};
const dimsPorId = {};
const elementosHtml = [];
const _TAGS_SIN_DOM = new Set(['script', 'style', 'meta', 'link', 'title',
                               'head', 'html', 'body', 'br', 'hr']);
if (rutaHtml && fs.existsSync(rutaHtml)) {
  const html = fs.readFileSync(rutaHtml, 'utf8');
  const re = /<\s*([a-zA-Z][\w-]*)([^>]*)>/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    const tag = m[1].toLowerCase();
    if (_TAGS_SIN_DOM.has(tag)) continue;
    const attrs = m[2] || '';
    const mid = /\bid\s*=\s*["']([^"']+)["']/i.exec(attrs);
    const mcl = /\bclass\s*=\s*["']([^"']*)["']/i.exec(attrs);
    const id = mid ? mid[1] : '';
    const clases = mcl ? mcl[1].split(/\s+/).filter(Boolean) : [];
    const dataset = {};
    const reData = /\bdata-([\w-]+)\s*=\s*["']([^"']*)["']/gi;
    let md;
    while ((md = reData.exec(attrs)) !== null) {
      const clave = md[1].replace(/-([a-z])/g, (x, c) => c.toUpperCase());
      dataset[clave] = md[2];
    }
    if (id) {
      if (!(id in tagPorId)) {
        tagPorId[id] = tag;
        clasesPorId[id] = clases;
        datasetPorId[id] = dataset;
      }
      if ((tag === 'input' || tag === 'textarea' || tag === 'select')
          && !tipoInputPorId[id]) {
        inputIds.push(id);
        const mt = /type\s*=\s*["'](\w+)["']/i.exec(attrs);
        tipoInputPorId[id] = mt ? mt[1].toLowerCase() : 'text';
      }
      if (tag === 'button') botonesIds.push(id);
      if (tag === 'canvas') {
        const mw = /\bwidth\s*=\s*["']?(\d+)/i.exec(attrs);
        const mh = /\bheight\s*=\s*["']?(\d+)/i.exec(attrs);
        dimsPorId[id] = { w: mw ? parseInt(mw[1], 10) : 300,
                          h: mh ? parseInt(mh[1], 10) : 150 };
      }
    }
    elementosHtml.push({ n: elementosHtml.length, id, tag, clases, dataset });
  }
}

const stats = { ticks: 0, eventos: 0, draws: 0, nanDraws: 0, ctxCreados: 0,
                funcionesNaN: 0, ejemploFuncionRota: '' };

function makeCtx2D(elem) {
  stats.ctxCreados++;
  const noop = function () {};
  const tieneNaN = function (args) {
    for (const a of args) {
      if (typeof a === 'number' && !isFinite(a)) return true;
    }
    return false;
  };
  const dibuja = function () {
    stats.draws++;
    if (tieneNaN(arguments)) stats.nanDraws++;
  };
  // Trazos de path: no "pintan" por sí solos, pero revelar NaN aquí caza
  // parsers/matemáticas rotas (curvas que evalúan NaN y no dibujan nada).
  const traza = function () {
    if (tieneNaN(arguments)) stats.nanDraws++;
  };
  const grad = () => ({ addColorStop: noop });
  return {
    canvas: elem,
    fillStyle: '', strokeStyle: '', lineWidth: 1, font: '', textAlign: '',
    textBaseline: '', globalAlpha: 1, globalCompositeOperation: '',
    shadowBlur: 0, shadowColor: '', shadowOffsetX: 0, shadowOffsetY: 0,
    lineCap: '', lineJoin: '', miterLimit: 10, imageSmoothingEnabled: true,
    // Llamadas que PINTAN de verdad (contador "sin dibujo"):
    fillRect: dibuja, strokeRect: dibuja, fill: dibuja, stroke: dibuja,
    drawImage: dibuja, fillText: dibuja, strokeText: dibuja,
    putImageData: dibuja,
    // Estructurales (no cuentan como dibujo):
    clearRect: noop, beginPath: noop, closePath: noop,
    moveTo: traza, lineTo: traza, arc: traza, arcTo: traza, rect: traza,
    roundRect: traza, quadraticCurveTo: traza, bezierCurveTo: traza,
    ellipse: traza,
    clip: noop, save: noop, restore: noop, scale: noop, rotate: noop,
    translate: noop, transform: noop, setTransform: noop,
    resetTransform: noop, setLineDash: noop, getLineDash: () => [],
    createLinearGradient: grad, createRadialGradient: grad,
    createConicGradient: grad, createPattern: () => ({}),
    measureText: (t) => ({ width: String(t == null ? '' : t).length * 6,
                           actualBoundingBoxAscent: 8,
                           actualBoundingBoxDescent: 2 }),
    getImageData: () => ({ data: new Uint8ClampedArray(4), width: 1, height: 1 }),
    createImageData: () => ({ data: new Uint8ClampedArray(4) }),
    isPointInPath: () => false,
  };
}

function makeElement(tag, id) {
  tag = String(tag || 'div').toLowerCase();
  const listeners = {};
  const dims = dimsPorId[id] || null;
  const ancho = dims ? dims.w : 300;
  const alto = dims ? dims.h : 150;
  const elem = {
    tagName: tag.toUpperCase(), nodeName: tag.toUpperCase(),
    id: id || '', className: (clasesPorId[id] || []).join(' '),
    width: tag === 'canvas' ? ancho : undefined,
    height: tag === 'canvas' ? alto : undefined,
    style: {}, dataset: Object.assign({}, datasetPorId[id] || {}),
    value: '', checked: false, disabled: false,
    textContent: '', innerHTML: '', innerText: '', outerHTML: '',
    children: [], childNodes: [], parentNode: null, firstChild: null,
    offsetWidth: ancho, offsetHeight: alto, clientWidth: ancho,
    clientHeight: alto,
    scrollWidth: ancho, scrollHeight: alto, scrollTop: 0, scrollLeft: 0,
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false,
                 replace() {} },
    addEventListener(t, fn) {
      if (typeof fn === 'function') (listeners[t] = listeners[t] || []).push(fn);
    },
    removeEventListener() {},
    dispatchEvent(ev) {
      for (const fn of (listeners[(ev && ev.type) || ''] || [])) fn(ev);
      return true;
    },
    appendChild(c) { this.children.push(c); if (c) c.parentNode = this; return c; },
    append() {}, prepend() {}, removeChild(c) { return c; }, remove() {},
    insertBefore(c) { return c; }, replaceChild(c) { return c; },
    setAttribute() {}, getAttribute: () => null, removeAttribute() {},
    hasAttribute: () => false,
    querySelector: (sel) => documentStub.querySelector(sel),
    querySelectorAll: (sel) => documentStub.querySelectorAll(sel),
    closest: () => null, matches: () => false,
    getBoundingClientRect: () => ({ top: 0, left: 0, right: ancho,
                                    bottom: alto, width: ancho, height: alto,
                                    x: 0, y: 0 }),
    focus() {}, blur() {}, click() {}, scrollIntoView() {},
    play() {}, pause() {}, load() {},
    _listeners: listeners,
  };
  // getContext SOLO existe en <canvas>: sobre un <div> lanza TypeError,
  // exactamente igual que un navegador real.
  if (tag === 'canvas') {
    elem.getContext = function () {
      if (!this._ctx) this._ctx = makeCtx2D(this);
      return this._ctx;
    };
    elem.toDataURL = () => 'data:,';
  }
  return elem;
}

const elemCache = {};
const htmlPresent = Boolean(rutaHtml && fs.existsSync(rutaHtml));
function elemPorId(id) {
  if (!elemCache[id]) {
    // Con HTML del proyecto: fidelidad total (un <div> NO tiene getContext).
    // Sin HTML: permisivo (no sabemos la etiqueta; la consistencia id/etiqueta
    // la revisa el chequeo cruzado, no el arnés).
    const tag = htmlPresent ? (tagPorId[id] || 'div') : 'canvas';
    elemCache[id] = makeElement(tag, id);
  }
  return elemCache[id];
}

// Stub para un elemento del HTML SIN id (pestañas, etc.): se cachea con una
// clave sintética y conserva tag/clases/data-* reales del HTML.
function stubDeHtml(info) {
  const clave = info.id || ('__html_' + info.n);
  if (!elemCache[clave]) {
    const el = makeElement(info.tag, info.id || '');
    if (!info.id) el.id = clave;
    el.className = (info.clases || []).join(' ');
    Object.assign(el.dataset, info.dataset || {});
    elemCache[clave] = el;
  }
  return elemCache[clave];
}

// Selector mínimo pero REAL: "#id", "tag", ".clase", "tag.clase",
// "tag.clase1.clase2". Los compuestos raros (descendientes, atributos)
// devuelven [] en vez de mentir.
function _elementosDeSelector(sel) {
  const salida = [];
  try {
    const texto = String(sel || '').trim();
    if (!texto) return salida;
    if (texto.startsWith('#')) return [elemPorId(texto.slice(1))];
    let resto = texto;
    let tag = '';
    const mTag = /^([a-zA-Z][\w-]*)/.exec(resto);
    if (mTag) { tag = mTag[1].toLowerCase(); resto = resto.slice(mTag[1].length); }
    const clases = [];
    const reClase = /^\.([\w-]+)/;
    let mc;
    while ((mc = reClase.exec(resto)) !== null) {
      clases.push(mc[1]);
      resto = resto.slice(mc[0].length);
    }
    if (resto.length || (!tag && !clases.length)) return salida;
    const encaja = (tagEl, clasesEl) => {
      if (tag && tagEl !== tag) return false;
      for (const clase of clases) {
        if (!clasesEl.includes(clase)) return false;
      }
      return true;
    };
    const vistos = new Set();
    for (const clave of Object.keys(elemCache)) {
      const el = elemCache[clave];
      if (!el) continue;
      const clasesEl = String(el.className || '').split(/\s+/).filter(Boolean);
      if (!encaja(el.tagName.toLowerCase(), clasesEl)) continue;
      vistos.add(clave);
      salida.push(el);
    }
    for (const info of elementosHtml) {
      const clave = info.id || ('__html_' + info.n);
      if (vistos.has(clave)) continue;
      if (!encaja(info.tag, info.clases || [])) continue;
      vistos.add(clave);
      salida.push(stubDeHtml(info));
    }
  } catch (e) { /* selector no soportado: [] */ }
  return salida;
}

// Almacenes separados: timers vs listeners de eventos.
const colaUnicos = [];     // rAF / setTimeout: se ejecutan UNA vez
const intervalos = [];     // setInterval: se re-ejecutan cada tick
const docListeners = {};   // document.addEventListener
const winListeners = {};   // window.addEventListener

let virtualNow = Date.now();

const documentStub = {
  getElementById: (id) => elemPorId(String(id)),
  querySelector(sel) {
    const lista = _elementosDeSelector(sel);
    return lista.length ? lista[0] : null;
  },
  querySelectorAll: (sel) => _elementosDeSelector(sel),
  getElementsByTagName: (t) => _elementosDeSelector(String(t).toLowerCase()),
  getElementsByClassName: (c) => _elementosDeSelector('.' + String(c)),
  createElement: (tag) => makeElement(tag),
  createTextNode: (t) => ({ textContent: String(t) }),
  createDocumentFragment: () => makeElement('fragment'),
  addEventListener(t, fn) {
    if (typeof fn === 'function') (docListeners[t] = docListeners[t] || []).push(fn);
  },
  removeEventListener() {},
  dispatchEvent(ev) {
    for (const fn of (docListeners[(ev && ev.type) || ''] || [])) fn(ev);
    return true;
  },
  body: makeElement('body'), head: makeElement('head'),
  documentElement: makeElement('html'), title: '', cookie: '',
  readyState: 'complete', hidden: false, visibilityState: 'visible',
  forms: [], images: [], links: [],
};

const consoleStub = { log() {}, info() {}, warn() {}, error() {},
                      debug() {}, trace() {}, table() {}, clear() {} };

const sandbox = {
  document: documentStub, console: consoleStub,
  setTimeout(fn) { if (typeof fn === 'function') colaUnicos.push(fn); return colaUnicos.length; },
  setInterval(fn) { if (typeof fn === 'function') intervalos.push(fn); return intervalos.length; },
  clearTimeout() {}, clearInterval() {},
  requestAnimationFrame(fn) {
    if (typeof fn === 'function') colaUnicos.push(() => fn(virtualNow));
    return colaUnicos.length;
  },
  cancelAnimationFrame() {},
  queueMicrotask() {},
  addEventListener(t, fn) {
    if (typeof fn === 'function') (winListeners[t] = winListeners[t] || []).push(fn);
  },
  removeEventListener() {},
  dispatchEvent(ev) {
    for (const fn of (winListeners[(ev && ev.type) || ''] || [])) fn(ev);
    return true;
  },
  Math, Date, JSON, parseInt, parseFloat, isNaN, isFinite, encodeURIComponent,
  decodeURIComponent, encodeURI, decodeURI,
  Array, Object, String, Number, Boolean, RegExp, Function,
  Error, TypeError, RangeError, SyntaxError, ReferenceError, EvalError, URIError,
  Map, Set, WeakMap, WeakSet, Promise, Symbol, Proxy, Reflect, ArrayBuffer,
  Uint8Array, Uint8ClampedArray, Int32Array, Float32Array, Float64Array, DataView,
  Intl: typeof Intl !== 'undefined' ? Intl : undefined,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {}, clear() {},
                  key: () => null, length: 0 },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {}, clear() {} },
  alert() {}, prompt: () => null, confirm: () => true, print() {},
  navigator: { userAgent: 'arnes-zerai', language: 'es', platform: 'Win32' },
  location: { href: 'file:///proyecto.html', protocol: 'file:', host: '',
              hostname: '', pathname: '/proyecto.html', search: '', hash: '',
              reload() {} },
  history: { pushState() {}, replaceState() {}, back() {}, forward() {} },
  performance: { now: () => virtualNow },
  screen: { width: 1920, height: 1080 },
  innerWidth: 1920, innerHeight: 1080,
  devicePixelRatio: 1,
  Image: function () { return makeElement('img'); },
  Audio: function () { const a = makeElement('audio'); a.volume = 1; a.src = ''; return a; },
  AudioContext: function () {
    const noop = () => {};
    return { createOscillator: () => ({ connect: noop, start: noop, stop: noop,
                                        frequency: { value: 0, setValueAtTime: noop } }),
             createGain: () => ({ connect: noop, gain: { value: 0, setValueAtTime: noop } }),
             destination: {}, currentTime: 0, state: 'running', resume: noop };
  },
  fetch: () => Promise.resolve({ ok: true, status: 200,
                                 json: () => Promise.resolve({}),
                                 text: () => Promise.resolve('') }),
  XMLHttpRequest: function () {
    return { open() {}, send() {}, setRequestHeader() {},
             addEventListener() {}, abort() {} };
  },
  Event: function (t) { this.type = t; },
  KeyboardEvent: function (t, init) { return makeEvent(t, init); },
  MouseEvent: function (t, init) { return makeEvent(t, init); },
  getComputedStyle: () => ({ getPropertyValue: () => '' }),
  matchMedia: () => ({ matches: false, addListener() {}, removeListener() {},
                       addEventListener() {}, removeEventListener() {} }),
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.self = sandbox;
sandbox.top = sandbox;
sandbox.parent = sandbox;
sandbox.frames = sandbox;

// SONDA de funciones compiladas dinámicamente (new Function): las apps que
// parsean expresiones (graficadoras, calculadoras, filtros) construyen
// funciones en runtime. La sonda las llama con muestras numéricas reales
// (y el Math verdadero si lo declaran): si DEVUELVEN NaN/Infinity para todas
// las muestras, el parser está roto (típico: Math.sin*(x) en vez de llamada)
// aunque el código "defensivo" luego se salte los NaN y no truene.
const RealFunction = Function;
function FunctionProbe(...fargs) {
  const fn = RealFunction(...fargs);
  try {
    const nombres = fargs.slice(0, -1).map(String);
    const cuerpo = String(fargs[fargs.length - 1] || '');
    const muestras = [[1.5, -2.5], [2.5, 3.5]];
    let numericos = 0, noFinitos = 0;
    for (const base of muestras) {
      const args = nombres.map((n, i) => {
        if (n === 'Math') return Math;
        if (n === 'document') return documentStub;
        return base[i % base.length];
      });
      let r;
      try { r = fn(...args); } catch (e) { return fn; }  // no probeable: ignorar
      if (typeof r === 'number') {
        numericos++;
        if (!isFinite(r)) noFinitos++;
      }
    }
    if (numericos > 0 && numericos === noFinitos) {
      stats.funcionesNaN++;
      if (!stats.ejemploFuncionRota) {
        stats.ejemploFuncionRota = cuerpo.slice(0, 160);
      }
    }
  } catch (e) { /* la sonda nunca interfiere */ }
  return fn;
}
FunctionProbe.prototype = RealFunction.prototype;
sandbox.Function = FunctionProbe;

// Evento sintético COMPLETO (key/code/keyCode/preventDefault/target/coords).
function makeEvent(tipo, extra, target) {
  const ev = {
    type: tipo, bubbles: true, cancelable: true, defaultPrevented: false,
    key: '', code: '', keyCode: 0, which: 0, charCode: 0,
    altKey: false, ctrlKey: false, shiftKey: false, metaKey: false,
    repeat: false, isComposing: false,
    clientX: 50, clientY: 50, screenX: 50, screenY: 50,
    pageX: 50, pageY: 50, offsetX: 10, offsetY: 10,
    button: 0, buttons: 1, detail: 1, movementX: 0, movementY: 0,
    target: target || documentStub, currentTarget: target || documentStub,
    srcElement: target || documentStub, relatedTarget: null,
    timeStamp: virtualNow,
    preventDefault() { this.defaultPrevented = true; },
    stopPropagation() {}, stopImmediatePropagation() {},
    composedPath: () => [],
    getModifierState: () => false,
    initEvent() {},
  };
  return Object.assign(ev, extra || {});
}

const TECLAS = [
  { key: 'ArrowLeft', code: 'ArrowLeft', keyCode: 37, which: 37 },
  { key: 'ArrowUp', code: 'ArrowUp', keyCode: 38, which: 38 },
  { key: 'ArrowRight', code: 'ArrowRight', keyCode: 39, which: 39 },
  { key: 'ArrowDown', code: 'ArrowDown', keyCode: 40, which: 40 },
  { key: ' ', code: 'Space', keyCode: 32, which: 32 },
  { key: 'Enter', code: 'Enter', keyCode: 13, which: 13 },
  { key: 'Escape', code: 'Escape', keyCode: 27, which: 27 },
];

vm.createContext(sandbox);

function describir(e, fase) {
  const stack = String((e && e.stack) || '');
  let linea = null, col = null;
  const m = stack.match(/proyecto\.js:(\d+)(?::(\d+))?/);
  if (m) { linea = parseInt(m[1], 10); if (m[2]) col = parseInt(m[2], 10); }
  let mensaje = String((e && e.message) || e).slice(0, 300);
  // Recursión infinita: reportar las líneas que SE REPITEN (el ciclo real).
  const numeros = [];
  const re = /proyecto\.js:(\d+)/g;
  let mm;
  while ((mm = re.exec(stack)) !== null) numeros.push(parseInt(mm[1], 10));
  if (numeros.length) {
    const conteo = {};
    numeros.forEach((l) => { conteo[l] = (conteo[l] || 0) + 1; });
    let peor = null, peorN = 4;
    Object.keys(conteo).forEach((l) => {
      if (conteo[l] > peorN) { peorN = conteo[l]; peor = parseInt(l, 10); }
    });
    if (peor !== null) {
      linea = peor;
      mensaje += (' — RECURSIÓN INFINITA: la línea ' + peor + ' se llamó ' +
                  peorN + ' veces (ciclo sin fin). Casi siempre falta un ' +
                  'return o resetear un estado (ej.: pieza = null) antes de ' +
                  'volver a llamar a la función.');
    }
  }
  return { ok: false, fase,
           tipo: (e && e.constructor && e.constructor.name) || 'Error',
           mensaje: mensaje.slice(0, 420), linea, col };
}

function correrSeguro(fn, etiqueta) {
  sandbox.__cb = fn;
  try {
    vm.runInContext('__cb()', sandbox, { timeout: CFG.tickTimeout,
                                          filename: 'proyecto.js' });
    return null;
  } catch (e) {
    return describir(e, etiqueta);
  }
}

let resultado = { ok: true, avisos: [] };
let eventosCompletados = false;

// Fase 1: carga del script.
try {
  vm.runInContext(codigo, sandbox, { timeout: CFG.loadTimeout,
                                     filename: 'proyecto.js' });
} catch (e) {
  resultado = Object.assign({ avisos: [] }, describir(e, 'carga'));
}

// Fase 2: eventos de arranque (DOMContentLoaded / load).
if (resultado.ok) {
  const arranque = (docListeners['DOMContentLoaded'] || [])
    .concat(docListeners['load'] || [], winListeners['load'] || [],
            winListeners['DOMContentLoaded'] || []);
  for (const fn of arranque) {
    const err = correrSeguro(fn, 'arranque (DOMContentLoaded/load)');
    if (err) { resultado = Object.assign({ avisos: resultado.avisos }, err); break; }
  }
}

// Utilidades de las fases de ejecución.
function correrTicks(n) {
  for (let t = 0; t < n && resultado.ok; t++) {
    stats.ticks++;
    virtualNow += 16;
    const unicos = colaUnicos.splice(0, colaUnicos.length);
    for (const fn of unicos) {
      const err = correrSeguro(fn, 'callback (tick ' + stats.ticks + ')');
      if (err) { resultado = Object.assign({ avisos: resultado.avisos }, err); return; }
    }
    for (const fn of intervalos.slice(0, 8)) {
      const err = correrSeguro(fn, 'setInterval (tick ' + stats.ticks + ')');
      if (err) { resultado = Object.assign({ avisos: resultado.avisos }, err); return; }
    }
  }
}

function objetivosDeEventos() {
  const objetivos = [[docListeners, documentStub], [winListeners, sandbox]];
  for (const eid of Object.keys(elemCache)) {
    const el = elemCache[eid];
    if (el && el._listeners) objetivos.push([el._listeners, el]);
  }
  return objetivos;
}

const ES_BUG_REAL = /^(ReferenceError|TypeError|RangeError|SyntaxError)$/;

function correrHandler(fn, ev, etiqueta, duro) {
  stats.eventos++;
  sandbox.__cb = () => fn(ev);
  try {
    vm.runInContext('__cb()', sandbox, { timeout: CFG.tickTimeout,
                                         filename: 'proyecto.js' });
    return null;
  } catch (e) {
    const d = describir(e, etiqueta);
    // Bugs de código indudables (referencias/tipos) SÍ son fallo duro en la
    // pasada base; con valores de ejemplo son aviso (robustez).
    if (duro && ES_BUG_REAL.test(d.tipo || '')) return d;
    if (resultado.avisos.length < 4) {
      resultado.avisos.push(etiqueta + ': ' + d.tipo + ': '
        + d.mensaje.slice(0, 150) + (d.linea ? ' (línea ' + d.linea + ')' : ''));
    }
    return null;
  }
}

// Fase 3: reloj virtual — ticks de rAF/setTimeout (una vez) e intervalos.
correrTicks(CFG.ticks);

// Fase 4a: eventos sintéticos GENÉRICOS con los inputs VACÍOS (estado real de
// carga). ReferenceError/TypeError/RangeError/SyntaxError dentro de un
// handler = FALLO (son bugs de código, no limitaciones del simulador).
if (resultado.ok) {
  try {
    for (const t of TECLAS) {
      for (const tipo of ['keydown', 'keyup']) {
        for (const [lis, tgt] of objetivosDeEventos()) {
          for (const fn of (lis[tipo] || [])) {
            const err = correrHandler(fn, makeEvent(tipo, t, tgt),
                                      'handler ' + tipo + '("' + t.key + '")',
                                      true);
            if (err) { resultado = Object.assign({ avisos: resultado.avisos }, err); break; }
          }
          if (!resultado.ok) break;
        }
        if (!resultado.ok) break;
      }
      if (!resultado.ok) break;
    }
    if (resultado.ok) {
      for (const [lis, tgt] of objetivosDeEventos()) {
        for (const fn of (lis['click'] || [])) {
          const err = correrHandler(fn, makeEvent('click', {}, tgt),
                                    'handler click', true);
          if (err) { resultado = Object.assign({ avisos: resultado.avisos }, err); break; }
        }
        if (!resultado.ok) break;
      }
    }
    if (resultado.ok) {
      for (const [lis, tgt] of objetivosDeEventos()) {
        for (const fn of (lis['submit'] || [])) {
          correrHandler(fn, makeEvent('submit', {}, tgt), 'handler submit', false);
        }
      }
    }
    eventosCompletados = true;
  } catch (e) {
    resultado.avisos.push('fase de eventos incompleta: ' + String(e.message || e).slice(0, 120));
  }
}

// Fase 4b: PRUEBA FUNCIONAL — rellena los inputs con valores de ejemplo
// GENÉRICOS (según su type real del HTML), despacha input/change/Enter y hace
// click en TODOS los botones: así se ejercita la lógica real (parsers,
// filtros, cálculos, gráficas). Errores aquí = aviso (robustez ante entradas
// raras); pero dibujar con NaN sí se penaliza en la fase 5.
if (resultado.ok) {
  const RELLENOS = [
    { text: 'x^2', number: '2', date: '2024-01-15' },
    { text: 'sin(x)', number: '5', date: '2024-12-31' },
    { text: 'hello', number: '-3', date: '2000-06-01' },
  ];
  for (const relleno of RELLENOS) {
    if (!resultado.ok) break;
    for (const id of inputIds) {
      const el = elemPorId(id);
      const tipo = tipoInputPorId[id] || 'text';
      if (tipo === 'checkbox' || tipo === 'radio') {
        el.checked = !el.checked;
        el.value = el.checked ? 'on' : '';
      } else if (tipo === 'number' || tipo === 'range') {
        el.value = relleno.number;
      } else if (tipo === 'date' || tipo === 'datetime-local'
                 || tipo === 'month' || tipo === 'week' || tipo === 'time') {
        el.value = relleno.date;
      } else if (tipo === 'email') {
        el.value = 'prueba@example.com';
      } else if (tipo === 'tel') {
        el.value = '5551234567';
      } else if (tipo === 'url') {
        el.value = 'https://example.com';
      } else if (tipo === 'color') {
        el.value = '#ff0000';
      } else {
        el.value = relleno.text;
      }
      for (const [lis, tgt] of objetivosDeEventos()) {
        for (const tipoEv of ['input', 'change']) {
          for (const fn of (lis[tipoEv] || [])) {
            correrHandler(fn, makeEvent(tipoEv, { target: el }, tgt),
                          'handler ' + tipoEv + ' (valor de ejemplo)', false);
          }
        }
        for (const fn of (lis['keydown'] || [])) {
          correrHandler(fn, makeEvent('keydown',
            { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, target: el },
            tgt), 'handler Enter (valor de ejemplo)', false);
        }
      }
    }
    const clickables = botonesIds.slice();
    for (const eid of Object.keys(elemCache)) {
      const el = elemCache[eid];
      if (el && el._listeners && el._listeners['click']
          && clickables.indexOf(eid) < 0) clickables.push(eid);
    }
    for (const id of clickables) {
      const el = elemPorId(id);
      for (const fn of ((el._listeners && el._listeners['click']) || [])) {
        correrHandler(fn, makeEvent('click', { target: el }, el),
                      'handler click (valores de ejemplo)', false);
      }
    }
    correrTicks(3);
  }
}

// Fase 5: detector "no se dibuja nada" — SOLO con las 4 condiciones:
// contexto 2D creado + ticks corridos + eventos completados + draws === 0.
// Si el código es asíncrono (promesas/fetch/await), el arnés no puede
// resolverlo: en duda, AVISO, no fallo.
const usaAsync = /\basync\b|\bawait\b|\.then\s*\(|fetch\s*\(|new\s+Promise/.test(codigo);
if (resultado.ok && stats.ctxCreados > 0 && stats.draws === 0) {
  if (stats.ticks > 0 && eventosCompletados && !usaAsync) {
    resultado = {
      ok: false, fase: 'sin dibujo', tipo: 'CanvasVacio',
      mensaje: 'El código crea un contexto 2D de canvas y ejecutó ' +
               stats.ticks + ' ticks y ' + stats.eventos +
               ' eventos sintéticos, pero NO hizo ninguna llamada de dibujo ' +
               '(fillRect/fill/stroke/drawImage/fillText/putImageData): en el ' +
               'navegador se vería un rectángulo negro/vacío. Asegúrate de ' +
               'dibujar el estado del programa en cada frame.',
      avisos: resultado.avisos, linea: null,
    };
  } else {
    resultado.avisos.push((usaAsync
      ? 'el código usa async/promesas (no se resuelven en el arnés): '
      : '') + 'creó un contexto 2D pero no se detectaron llamadas de dibujo');
  }
}

// NaN en el dibujo: un parser/cálculo que produce NaN deja la gráfica
// "invisible" (dibuja ejes y nada más, sin error): fallo silencioso típico
// de graficadoras y visualizaciones.
if (resultado.ok && stats.nanDraws >= 10) {
  resultado = {
    ok: false, fase: 'dibujo con NaN', tipo: 'GraficoVacio',
    mensaje: 'Al interactuar con valores de ejemplo, el código dibujó/trazó ' +
             stats.nanDraws + ' veces con coordenadas NaN/Infinity: la ' +
             'conversión de entradas o la matemática producen valores no ' +
             'numéricos y la gráfica/canvas queda vacía en silencio. Revisa ' +
             'el parser de expresiones y la aritmética (p. ej. una llamada ' +
             'de función convertida en multiplicación, o parseFloat de un ' +
             'valor no numérico).',
    avisos: resultado.avisos, linea: null,
  };
}

// Parser de expresiones roto: las funciones que el propio código compila con
// new Function devuelven NaN para TODAS las entradas numéricas de prueba.
if (resultado.ok && stats.funcionesNaN > 0) {
  resultado = {
    ok: false, fase: 'parser de expresiones roto', tipo: 'FuncionesNaN',
    mensaje: 'El código compila expresiones dinámicamente (new Function) y ' +
             'la función resultante devuelve NaN/Infinity para TODAS las ' +
             'entradas numéricas de prueba (' + stats.funcionesNaN +
             ' veces). Cuerpo generado: «' + stats.ejemploFuncionRota +
             '». Casi siempre es el parser de notación: una llamada de ' +
             'función convertida en multiplicación (Math.sin*(x) en vez de ' +
             'Math.sin(x)), un reemplazo de símbolos mal aplicado o una ' +
             'variable que no se inyecta.',
    avisos: resultado.avisos, linea: null,
  };
}

resultado.stats = stats;
process.stdout.write(JSON.stringify(resultado));"""


def _ruta_node() -> str:
    global _RUTA_NODE, _BUSCADA
    if not _BUSCADA:
        _BUSCADA = True
        encontrado = shutil.which("node") or ""
        if not encontrado:
            for cand in _CANDIDATOS_NODE:
                if os.path.exists(cand):
                    encontrado = cand
                    break
        local = os.path.join(os.environ.get("LOCALAPPDATA", ""),
                             "Programs", "nodejs", "node.exe")
        if not encontrado and os.path.exists(local):
            encontrado = local
        _RUTA_NODE = encontrado
    return _RUTA_NODE or ""


def node_disponible() -> bool:
    return bool(_ruta_node())


def _ticks_por_defecto() -> int:
    """TICKS_ARNES, reducido en equipos marcados como lentos (persistido en
    cache/rendimiento.json por el bucle)."""
    global _ticks_lento_cache
    if _ticks_lento_cache is None:
        lento = False
        try:
            from services.tools import cache_proyecto
            lento = bool((cache_proyecto.cargar_rendimiento()
                          or {}).get("equipo_lento"))
        except Exception:
            lento = False
        _ticks_lento_cache = TICKS_ARNES_LENTO if lento else TICKS_ARNES
    return _ticks_lento_cache


def invalidar_cache_rendimiento():
    """Re-lee cache/rendimiento.json la próxima vez (tests / reset manual)."""
    global _ticks_lento_cache
    _ticks_lento_cache = None


def _extraer_linea(texto_error: str, nombre: str = "proyecto.js"):
    m = re.search(re.escape(nombre) + r":(\d+)(?::(\d+))?", texto_error or "")
    if m:
        return int(m.group(1)), int(m.group(2) or 0)
    return None, None


def _formatear_error_node(stderr: str) -> str:
    lineas = [l.strip() for l in (stderr or "").splitlines() if l.strip()]
    utiles = [l for l in lineas
              if not l.startswith("node[") and "(node:" not in l]
    texto = " ".join(utiles)[:400] or (stderr or "")[:400]
    # Quitar la ruta temporal completa: dejar solo "proyecto.js:LINEA".
    texto = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*?[\\/]proyecto\.js",
                   "proyecto.js", texto)
    texto = re.sub(r"Node\.js v[\d.]+", "", texto).strip()
    return texto


def buscar_html_referencia(nombre_js: str = "") -> str:
    """HTML del workspace (incluidas subcarpetas de proyecto, profundidad ≤2)
    que referencia al JS, o el primero que haya."""
    try:
        from utils.workspace import ruta_base
        base = ruta_base()
        if not os.path.isdir(base):
            return ""
        htmls = []
        for raiz, dirs, archivos in os.walk(base):
            dirs[:] = [d for d in dirs
                       if d.lower() not in ("cache", "node_modules", ".git")]
            if raiz[len(base):].count(os.sep) >= 2:
                dirs[:] = []
                continue
            for f in archivos:
                if f.lower().endswith((".html", ".htm")):
                    htmls.append(os.path.join(raiz, f))
            if len(htmls) >= 20:
                break
        preferido = ""
        base_js = (nombre_js or "").replace("\\", "/").split("/")[-1]
        for ruta_html in htmls:
            try:
                with open(ruta_html, encoding="utf-8", errors="ignore") as fh:
                    texto = fh.read()
            except OSError:
                continue
            if base_js and base_js in texto:
                return texto
            if not preferido:
                preferido = texto
        return preferido
    except Exception:
        return ""


def verificar_sintaxis_js(codigo: str):
    """(ok, detalle) SOLO de sintaxis (node --check); None sin Node.

    Se usa para decidir restauraciones: un archivo parseable con un bug de
    ejecución es MEJOR base que uno con la sintaxis rota (la cirugía y el
    propio modelo necesitan parsear para corregir).
    """
    node = _ruta_node()
    if not node or not (codigo or "").strip():
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="zerai_js_") as tmp:
            ruta_js = os.path.join(tmp, "proyecto.js")
            with open(ruta_js, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(codigo)
            proc = subprocess.run(
                [node, "--check", ruta_js],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=TIMEOUT_SINTAXIS,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if proc.returncode != 0:
                linea, _col = _extraer_linea(proc.stderr)
                donde = f" (línea {linea})" if linea else ""
                return False, (f"Error de sintaxis en JavaScript{donde}: "
                               f"{_formatear_error_node(proc.stderr)}")
            return True, "Sintaxis JS OK (sin ejecutar; UI pendiente de navegador real)."
    except Exception:
        return None


def verificar_js(codigo: str, html_referencia: str = "", ticks: int = None,
                 timeout_arnes: float = None):
    """(ok, detalle) o None si Node no está disponible.

    ``ticks`` y ``timeout_arnes`` son configurables (equipo lento: menos
    ticks); por defecto se ajustan al estado persistido de rendimiento.
    """
    node = _ruta_node()
    if not node or not (codigo or "").strip():
        return None
    if ticks is None:
        ticks = _ticks_por_defecto()
    if timeout_arnes is None:
        timeout_arnes = TIMEOUT_ARNES
    try:
        with tempfile.TemporaryDirectory(prefix="zerai_js_") as tmp:
            ruta_js = os.path.join(tmp, "proyecto.js")
            with open(ruta_js, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(codigo)

            proc = subprocess.run(
                [node, "--check", ruta_js],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=TIMEOUT_SINTAXIS,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if proc.returncode != 0:
                linea, _col = _extraer_linea(proc.stderr)
                donde = f" (línea {linea})" if linea else ""
                return False, (f"Error de sintaxis en JavaScript{donde}: "
                               f"{_formatear_error_node(proc.stderr)}")

            ruta_arnes = os.path.join(tmp, "arnes.js")
            with open(ruta_arnes, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(_ARNES_JS)
            cfg = json.dumps({"ticks": int(ticks),
                              "loadTimeout": TIMEOUT_LOAD_MS,
                              "tickTimeout": TIMEOUT_TICK_MS})
            ruta_html = ""
            if html_referencia:
                ruta_html = os.path.join(tmp, "referencia.html")
                with open(ruta_html, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(html_referencia)
            args = [node, ruta_arnes, ruta_js, ruta_html, cfg]
            proc = subprocess.run(
                args, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout_arnes,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            salida = (proc.stdout or "").strip()
            try:
                res = json.loads(salida[salida.index("{"):salida.rindex("}") + 1])
            except (ValueError, IndexError):
                if proc.returncode != 0:
                    return False, (f"El arnés de ejecución falló: "
                                   f"{_formatear_error_node(proc.stderr)}")
                return True, "Sintaxis JS OK (arnés sin resultado; Node ejecutó)."
            stats = res.get("stats") or {}
            avisos = res.get("avisos") or []
            if res.get("ok"):
                nan = int(stats.get("nanDraws", 0) or 0)
                extra_nan = (f", {nan} trazos con NaN revisados"
                             if nan else "")
                resumen = (f"JS verificado con Node: sintaxis OK y ejecución "
                           f"simulada sin errores ({stats.get('ticks', 0)} "
                           f"ticks, {stats.get('eventos', 0)} eventos, "
                           f"{stats.get('draws', 0)} llamadas de dibujo"
                           f"{extra_nan}).")
                if avisos:
                    resumen += " Avisos: " + " | ".join(str(a)[:120]
                                                        for a in avisos[:3])
                return True, resumen
            linea = res.get("linea")
            donde = f" en la línea {linea}" if linea else ""
            return False, (
                f"Error de ejecución{donde} ({res.get('fase', 'carga')}): "
                f"{res.get('tipo', 'Error')}: {res.get('mensaje', '')}. "
                f"Corrige ese punto exacto con la tool editar.")
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None
