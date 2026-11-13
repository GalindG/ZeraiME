const fs = require("fs");
const path = require("path");

function emitir(datos) {
  process.stdout.write(JSON.stringify(datos));
}

(async () => {
  const archivo = process.argv[2];
  if (!archivo) {
    emitir({ ok: false, problemas: ["Falta el archivo HTML"] });
    return;
  }
  let JSDOM, VirtualConsole;
  try {
    ({ JSDOM, VirtualConsole } = require("jsdom"));
  } catch (e) {
    emitir({ ok: false, problemas: ["jsdom no está disponible en la imagen"] });
    return;
  }
  const errores = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errores.push(String(e && e.message || e)));
  vc.on("error", (...args) => errores.push(args.map(String).join(" ")));
  let dom;
  try {
    dom = new JSDOM(fs.readFileSync(archivo, "utf8"), {
      runScripts: "dangerously",
      resources: "usable",
      pretendToBeVisual: true,
      url: "file://" + path.resolve(archivo).replace(/\\/g, "/"),
      virtualConsole: vc,
    });
  } catch (e) {
    emitir({ ok: false, problemas: ["No se pudo cargar el HTML: " + e.message] });
    return;
  }
  const win = dom.window;
  win.alert = () => {};
  win.confirm = () => true;
  win.prompt = () => "";
  win.addEventListener("error", (e) => errores.push(String(e.message || e)));
  await new Promise((r) => setTimeout(r, 350));
  const doc = win.document;
  const selector = [
    "button", "a", "input", "select", "textarea", "[onclick]",
    "[role='button']", ".cell", ".tile", ".square", "[id^='cell']",
    "[id^='btn']", "[class*='cell']", "[class*='casilla']",
  ].join(",");
  const vistos = new Set();
  const candidatos = [];
  for (const el of doc.querySelectorAll(selector)) {
    if (vistos.has(el)) continue;
    vistos.add(el);
    candidatos.push(el);
    if (candidatos.length >= 24) break;
  }
  const problemas = errores.map((e) => "Error de JavaScript: " + e.slice(0, 300));
  const pasos = [];
  let cambios = 0;
  let primeraCeldaRespondio = null;
  const esCelda = (el) => {
    const txt = ((el.className || "") + " " + (el.id || "")).toLowerCase();
    return /cell|tile|square|casilla|board/.test(txt);
  };
  for (const el of candidatos) {
    const antes = (el.textContent || "") + "|" + (el.className || "") +
      "|" + (el.getAttribute("aria-pressed") || "");
    try {
      el.dispatchEvent(new win.MouseEvent("click", {
        bubbles: true, cancelable: true, view: win,
      }));
    } catch (e) {
      problemas.push("El clic lanzó una excepción: " + String(e.message || e));
    }
    await new Promise((r) => setTimeout(r, 25));
    const despues = (el.textContent || "") + "|" + (el.className || "") +
      "|" + (el.getAttribute("aria-pressed") || "");
    const cambio = antes !== despues;
    if (cambio) cambios += 1;
    if (esCelda(el) && primeraCeldaRespondio === null) primeraCeldaRespondio = cambio;
    pasos.push({
      elemento: (el.id || el.tagName || "?").toString().slice(0, 60),
      cambio,
    });
  }
  // Una celda ocupada o una partida terminada no responde: es correcto.
  // Lo que delata un juego roto es que la PRIMERA celda no responda.
  if (candidatos.some(esCelda) && (cambios === 0 || primeraCeldaRespondio === false)) {
    problemas.push(
      "La primera celda del tablero no respondió al clic; el juego no es " +
      "interactivo o el listener no está enlazado.");
  }
  const unicos = [...new Set(problemas)];
  emitir({ ok: unicos.length === 0, problemas: unicos.slice(0, 20), pasos });
})().catch((e) => emitir({ ok: false, problemas: [String(e && e.stack || e)] }));
