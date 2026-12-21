const fs = require("fs");
let acorn;
try { acorn = require("acorn"); } catch (e) {
  console.log(JSON.stringify({ ok: true, problemas: [], skip: true }));
  process.exit(0);
}
const archivo = process.argv[2];
let code = fs.readFileSync(archivo, "utf8");
if (/\.html?$/i.test(archivo)) {
  code = [...code.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)]
    .filter(m => !/\btype\s*=/i.test(m[1]) || /\btype\s*=\s*["']?(?:module|(?:text|application)\/javascript)\b/i.test(m[1]))
    .map((m) => m[2]).join("\n");
}
let ast;
try {
  ast = acorn.parse(code, { ecmaVersion: "latest", sourceType: "module" });
} catch (e) {
  console.log(JSON.stringify({ ok: false, problemas: ["JS parse: " + e.message] }));
  process.exit(0);
}
const funcs = [];
const bound = new Set();
const strVars = new Map();
const indexed = new Set();
const HANDLER = /handle|click|mover|jugar|colocar|tocar|presionar|on[A-Z]/;
function walk(n) {
  if (!n || typeof n !== "object") return;
  if (n.type === "FunctionDeclaration" && n.id) funcs.push(n.id.name);
  if (n.type === "VariableDeclarator" && n.id && n.id.name && n.init &&
      (n.init.type === "FunctionExpression" || n.init.type === "ArrowFunctionExpression"))
    funcs.push(n.id.name);
  if (n.type === "VariableDeclarator" && n.id && n.id.name && n.init &&
      n.init.type === "CallExpression") {
    const c = n.init.callee;
    if (c && c.type === "MemberExpression" && c.object &&
        /(^|\.)id$/.test(c.object.name || "") === false &&
        c.property && /charAt|slice|substr|replace|match/.test(c.property.name || "") &&
        /id/.test(code.slice(c.start || 0, (c.end || 0) + 4))) {
      strVars.set(n.id.name, true);
    }
    if (c && c.type === "MemberExpression" && c.property &&
        /charAt|slice|substr/.test(c.property.name || "") &&
        c.object && c.object.type === "MemberExpression" &&
        c.object.property && c.object.property.name === "id") {
      strVars.set(n.id.name, true);
    }
  }
  if (n.type === "CallExpression" && n.callee && n.callee.type === "MemberExpression" &&
      n.callee.property && n.callee.property.name === "addEventListener") {
    const a = n.arguments[1];
    if (a && a.type === "Identifier") bound.add(a.name);
    if (a && a.type === "MemberExpression" && a.property) bound.add(a.property.name);
  }
  if (n.type === "MemberExpression" && n.computed && n.property &&
      n.property.type === "Identifier") indexed.add(n.property.name);
  for (const k in n) {
    if (k === "type" || k === "start" || k === "end") continue;
    const v = n[k];
    if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === "object") walk(v);
  }
}
walk(ast);
const problemas = [];
for (const f of funcs) {
  if (HANDLER.test(f) && !bound.has(f)) {
    problemas.push(`AST: la función ${f}() parece un manejador de eventos pero no se pasa a addEventListener.`);
  }
}
for (const [v] of strVars) {
  if (indexed.has(v)) {
    problemas.push(`AST: ${v} se deriva de texto (id.charAt/slice) y se usa como índice de array; conviértelo a número y revisa la base (0/1).`);
  }
}
console.log(JSON.stringify({ ok: problemas.length === 0, problemas }));
