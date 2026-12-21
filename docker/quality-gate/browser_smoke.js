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
  let chromium;
  try {
    ({ chromium } = require("playwright"));
  } catch (e) {
    emitir({ ok: false, problemas: ["Playwright no está disponible"] });
    return;
  }
  const problemas = [];
  const capturas = [];
  const navegador = await chromium.launch({
    executablePath: "/usr/bin/chromium",
    headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  const pagina = await navegador.newPage({ viewport: { width: 1280, height: 900 } });
  pagina.on("console", (m) => {
    if (m.type() === "error") problemas.push("Consola: " + m.text().slice(0, 300));
  });
  pagina.on("pageerror", (e) => problemas.push("JS: " + String(e.message).slice(0, 300)));
  pagina.on("dialog", (d) => d.dismiss().catch(() => {}));
  try {
    await pagina.goto("file://" + path.resolve(archivo).replace(/\\/g, "/"),
      { waitUntil: "load", timeout: 30000 });
    await pagina.waitForTimeout(400);
    const carpeta = "/tmp/calidad";
    fs.mkdirSync(carpeta, { recursive: true });
    const nombre = path.basename(archivo).replace(/\.[^.]+$/, "");
    const captura = path.join(carpeta, `${nombre}_${Date.now()}.png`);
    await pagina.screenshot({ path: captura, fullPage: true });
    capturas.push({ nombre: path.basename(captura), bytes: fs.statSync(captura).size });
    const selector = [
      "button", "a", "input", "select", "textarea", "[onclick]",
      "[role='button']", ".cell", ".tile", ".square", "[id^='cell']",
      "[id^='btn']", "[class*='cell']", "[class*='casilla']",
    ].join(",");
    const elementos = await pagina.locator(selector).all();
    let cambios = 0;
    for (const el of elementos.slice(0, 24)) {
      const textoAntes = await el.evaluate((n) =>
        (n.textContent || "") + "|" + (n.className || "") + "|" +
        (n.getAttribute("aria-pressed") || "")).catch(() => "");
      try {
        await el.click({ timeout: 2500, force: true });
      } catch (e) {
        problemas.push("No se pudo hacer clic: " + String(e.message).slice(0, 200));
      }
      await pagina.waitForTimeout(40);
      const textoDespues = await el.evaluate((n) =>
        (n.textContent || "") + "|" + (n.className || "") + "|" +
        (n.getAttribute("aria-pressed") || "")).catch(() => "");
      if (textoAntes !== textoDespues) cambios += 1;
    }
    const celdas = await pagina.locator(".cell, [id^='cell'], .casilla").count();
    if (celdas > 0 && cambios === 0) {
      problemas.push(
        "El navegador real no observó cambios tras hacer clic en las celdas; " +
        "el juego no responde.");
    }
  } catch (e) {
    problemas.push("Error de navegador: " + String(e.message || e).slice(0, 400));
  } finally {
    try { await navegador.close(); } catch (e) {}
  }
  const unicos = [...new Set(problemas)];
  emitir({ ok: unicos.length === 0, problemas: unicos.slice(0, 20), capturas });
})().catch((e) => emitir({ ok: false, problemas: [String(e && e.stack || e)] }));
