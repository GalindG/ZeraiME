"""Controles autónomos. El modelo elige material y color, el cliente incrusta CSS local."""
import re
from services.chat_rapido import normalizar

PALETAS = {
    "ambar": ("#ffb46b", "#ff7850"),
    "oceano": ("#87e8ff", "#568bff"),
    "menta": ("#89f7cd", "#18c0a1"),
    "lavanda": ("#d5bdff", "#a78aff"),
    "coral": ("#ffada8", "#fb708e"),
    "perla": ("#f7f9ff", "#aab6ca"),
    "miel": ("#ffe9a5", "#f5b942"),
    "lima": ("#e3fc9b", "#a1cd4d"),
    "jade": ("#93f1ae", "#36c673"),
    "turquesa": ("#84fff1", "#16c8ce"),
    "glaciar": ("#e4fcff", "#8bcaf5"),
    "cobalto": ("#b4caff", "#7397ff"),
    "iris": ("#bfbaff", "#9189ff"),
    "orquidea": ("#f0baff", "#ce7af9"),
    "fucsia": ("#ffb5ea", "#ff67c5"),
    "cereza": ("#ffadbc", "#ff6579"),
    "cobre": ("#ffc196", "#df9065"),
    "arena": ("#f6e8d3", "#c9af8b"),
}
RADIOS = {"capsula": "999px", "suave": "16px", "recto": "6px", "cuadrado": "0px"}
MATERIALES = ("vidrio", "mate", "contorno", "neon", "metal", "porcelana")


def referencia(pedido=""):
    s = normalizar(pedido)
    texto = ("Banco local: añade <style>/*z-kit*/</style> al head. ZeraiME inserta el CSS. "
             "Usa z-panel para tarjetas, z-btn para botones (+ z-main, z-alt o z-danger), "
             "z-input para campos, z-select para select, z-switch para checkbox, z-range para range, "
             "z-check para checkbox o radio, z-badge para etiquetas, z-progress para progress. "
             "Elige con <!-- z-kit: oceano suave vidrio -->. Paletas: " + ", ".join(PALETAS)
             + ". Forma: " + ", ".join(RADIOS) + ". Material: " + ", ".join(MATERIALES)
             + ". Porcelana es claro. Respeta las preferencias del usuario.")
    if re.search(r"\b(combo\w*|selector\w*|desplegable\w*|formulario\w*|ajustes|opciones|filtro\w*)\b", s):
        texto += (' Ejemplo: <label class="z-field">Color<select class="z-select">'
                  '<option>Azul</option><option>Verde</option></select></label>. '
                  'Para un combo editable usa input.z-input con list y datalist. '
                  'Usa label con cada campo, details.z-details con summary para acordeones.')
    return texto


def tema(pedido, html="", colores=()):
    m = re.search(r"(?:<!--|/\*)\s*z-kit:\s*([\w\s]+?)\s*(?:-->|\*/)", html, re.I)
    seleccion = normalizar(m[1] if m else "").split()
    palabras = re.sub(r"\b(?:sin|no|excepto) (?:en )?\w+\b", "", normalizar(pedido)).split()
    alias = dict(azul="oceano", verde="menta", violeta="lavanda", morado="lavanda",
                 naranja="ambar", rosa="coral", redondo="capsula", redondos="capsula",
                 glassy="vidrio", cristal="vidrio", blanco="perla", aero="vidrio",
                 verdes="menta", azules="oceano", naranjas="ambar", rojo="cereza", dorado="miel",
                 cian="turquesa", amarillo="miel", claro="porcelana", clara="porcelana",
                 metalico="metal", metalica="metal", cuadrados="cuadrado", rectos="recto",
                 capsulas="capsula", pastel="lavanda", magenta="fucsia", esmeralda="jade")
    def elegir(opciones, defecto):
        for grupo in (palabras, seleccion):
            for palabra in grupo:
                if palabra in opciones:
                    return palabra
            for palabra in grupo:
                if alias.get(palabra) in opciones:
                    return alias[palabra]
        return defecto
    paleta = elegir(PALETAS, "ambar")
    a, b = PALETAS[paleta]
    if colores and not any(alias.get(p,p) in PALETAS for p in palabras):
        rgb = [bytes.fromhex(c[1:]) for c in colores if re.fullmatch(r"#[a-fA-F0-9]{6}", c)]
        if rgb:
            vivo = max(rgb, key=lambda c: max(c) + max(c)-min(c))
            def aclarar(p):
                return "#" + "".join(f"{round(x+(255-x)*p):02x}" for x in vivo)
            a, b = aclarar(.55), aclarar(.33)
    return a, b, RADIOS[elegir(RADIOS,"suave")], elegir(MATERIALES,"vidrio")



def variables(valores):
    a, b, radio, estilo = valores
    fondo, brillo = {
        "mate": ("#292a32", "none"),
        "contorno": ("transparent", "none"),
        "vidrio": ("linear-gradient(155deg,#ffffff20,#ffffff06 45%,#ffffff0c)",
                   "inset 0 1px 1px #fff4,inset 0 -2px 4px #0003,0 4px 10px #0002"),
        "neon": ("#100f19", "0 0 12px color-mix(in srgb,var(--ac2) 20%,transparent),inset 0 0 0 1px var(--ac2)"),
        "metal": ("linear-gradient(#525862,#272d36 49%,#20242c 50%,#393c46)", "inset 0 1px #fffa,0 2px 3px #0005"),
        "porcelana": ("linear-gradient(#fff,#eef1f7)", "inset 0 1px #fff,0 2px 6px #25345118"),
    }[estilo]
    claro = estilo == "porcelana"
    panel = {"vidrio":"#131722ba","porcelana":"#f6f8ffef","neon":"#10101c",
             "metal":"linear-gradient(120deg,#323845,#141820)"}.get(estilo,"#19191e")
    tinta = "color-mix(in srgb,var(--ac2) 38%,#141821)" if claro else "var(--ac)"
    return (f"--ac:{a};--ac2:{b};--radio:{radio};--boton:{fondo};--brillo:{brillo};"
            f"--panel:{panel};--tinta:{tinta};--texto:{'#192135' if claro else '#fafaff'};"
            f"--campo:{'#fff' if claro else '#0c101ae6'};--borde:{'#182c4e40' if claro else '#ffffff36'};"
            f"--esquema:{'light' if claro else 'dark'};--blur:{'blur(18px)' if estilo=='vidrio' else 'none'};")


def css(valores):
    return ":root{" + variables(valores) + "}" + """
.z-panel{color:var(--texto);background:var(--panel);border:1px solid var(--borde);border-radius:26px;
box-shadow:inset 0 1px #fff3,0 20px 70px #0005;backdrop-filter:var(--blur);padding:clamp(14px,4vw,24px)}
.z-btn,.z-input,.z-select,.z-details{box-sizing:border-box;min-height:44px;min-width:0;border:1px solid var(--borde);
border-radius:var(--radio);box-shadow:var(--brillo);background:var(--boton);color:var(--texto);
font:500 1rem system-ui;transition:background-color .12s,transform .12s}
.z-btn,.z-input,.z-select,.z-check,.z-switch,.z-range,.z-progress{color-scheme:var(--esquema);accent-color:var(--ac2)}
.z-input,.z-select{max-width:100%;padding:0 14px;background:var(--campo)}
.z-input::placeholder{color:var(--texto);opacity:.68}
textarea.z-input{padding:14px;border-radius:min(20px,var(--radio));line-height:1.6;resize:vertical}
.z-select{cursor:pointer;appearance:none;padding-right:36px;
background:linear-gradient(45deg,transparent 50%,var(--tinta) 50%) right 19px center/6px 6px no-repeat,
linear-gradient(135deg,var(--tinta) 50%,transparent 50%) right 13px center/6px 6px no-repeat,var(--campo)}
.z-select option{background:var(--campo);color:var(--texto)}
.z-field{display:grid;gap:7px;min-width:0;font:500 .875rem system-ui}
.z-btn,.z-switch,.z-range,.z-check,.z-details summary{cursor:pointer;touch-action:manipulation;user-select:none}
.z-btn.z-main{background:linear-gradient(150deg,var(--ac),var(--ac2));color:#101016;font-weight:750}
.z-btn.z-alt,.z-badge{background:color-mix(in srgb,var(--ac2) 14%,var(--campo));color:var(--tinta)}
.z-btn.z-danger{color:#ffc2bc;background:#55282d}
.z-badge{display:inline-flex;align-items:center;border-radius:999px;padding:5px 10px;font:600 .78rem system-ui}
.z-details{padding:12px 16px;border-radius:min(var(--radio),16px)}
.z-details summary::marker{color:var(--tinta)}
.z-switch{appearance:none;width:44px;height:26px;flex:none;border-radius:99px;background:#707685;
display:inline-grid;align-items:center;vertical-align:middle;margin:0;padding:3px;box-sizing:border-box}
.z-switch:before{content:'';width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 4px #0004}
.z-switch:checked{background:var(--ac2)}
.z-switch:checked:before{transform:translateX(18px);background:#141823}
.z-check{width:19px;height:19px;vertical-align:middle;margin:0}
.z-range,.z-progress{min-width:0;max-width:100%;width:100%;margin:0;vertical-align:middle}
.z-range{height:28px}.z-progress{height:12px}
.z-btn:hover:not(:disabled),.z-select:hover:not(:disabled){border-color:var(--tinta);filter:brightness(1.07)}
.z-btn:active,.z-btn.activa{transform:translateY(2px);filter:brightness(.88)}
:is(.z-btn,.z-input,.z-select,.z-switch,.z-range,.z-check,.z-details summary):focus-visible{outline:3px solid var(--tinta);outline-offset:2px}
:is(.z-btn,.z-input,.z-select,.z-switch,.z-range,.z-check):disabled{opacity:.55;cursor:default}
@media(prefers-reduced-motion:reduce){.z-btn{transition:none;transform:none!important}}
@media(forced-colors:active){.z-switch,.z-select{appearance:auto}.z-switch:before{display:none}}
"""


def insertar(html, pedido, colores=()):
    if not html or "/*z-kit*/" not in html and not re.search(
            r"\bz-(?:btn|panel|input|select|switch|range|progress|field|badge|details|check)\b", html):
        return html
    estilo = css(tema(pedido, html, colores))
    if "/*z-kit*/" in html:
        return html.replace("/*z-kit*/", estilo, 1).replace("/*z-kit*/", "")
    if "--esquema:" in html:
        return html
    bloque = "<style>"+estilo+"</style>"
    if re.search(r"</head\s*>",html,re.I):
        return re.sub(r"</head\s*>",bloque+"</head>",html,count=1,flags=re.I)
    return re.sub(r"^(\s*(?:<!doctype html>)?)",r"\1"+bloque,html,count=1,flags=re.I)


def vidrio_nativo(html, pedido):
    """Tema CSS para controles nativos si el modelo omitió las clases del banco."""
    if ("--esquema:" in html or not re.search(r"\b(vidrio|glassy|aero|cristal)\b",normalizar(pedido))
            or not re.search(r"\b(?:css del banco|banco (?:local|visual))\b",normalizar(pedido))):
        return html
    estilo = ":root{"+variables(tema(pedido,html))+"}"+"""
body{background:radial-gradient(ellipse at 20% 0%,color-mix(in srgb,var(--ac2) 48%,#0b0a19),transparent 65%),
radial-gradient(ellipse at 92% 95%,color-mix(in srgb,var(--ac) 30%,#0b0a19),transparent 54%),#090917!important;
color:var(--texto)!important;min-height:100svh;font-family:system-ui!important}
body>:is(main,section,div):only-of-type{background:var(--panel)!important;border:1px solid var(--borde);
border-radius:24px!important;box-shadow:inset 0 1px 1px #fff4,0 24px 64px #0006!important;backdrop-filter:var(--blur)}
button,input:not([type=checkbox],[type=radio]),select,textarea{box-sizing:border-box;max-width:100%;
background:var(--campo)!important;color:var(--texto)!important;border:1px solid var(--borde)!important;
border-radius:var(--radio)!important;min-height:40px}
button{background:linear-gradient(155deg,var(--ac),var(--ac2))!important;color:#121020!important;
box-shadow:var(--brillo);cursor:pointer}
button:hover{filter:brightness(1.12)}
:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
"""
    return re.sub(r"</head\s*>",lambda m:"<style>"+estilo+"</style>"+m[0],html,count=1,flags=re.I)
