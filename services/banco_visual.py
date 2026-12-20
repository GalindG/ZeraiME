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
}
RADIOS = {"capsula": "999px", "suave": "16px", "recto": "6px"}
MATERIALES = ("vidrio", "mate", "contorno")


def referencia():
    return ("Biblioteca visual local: inserta <style>/*z-kit*/</style> en head. "
            "Aplica class=z-panel a tarjetas, z-btn a botones, z-btn z-main al primario, "
            "z-btn z-alt a secundarios, z-btn z-danger a borrar, z-input a campos. "
            "Puedes añadir estilos propios. Escribe un comentario HTML de selección, por ejemplo "
            "<!-- z-kit: oceano suave vidrio -->. Opciones: " + ", ".join(PALETAS)
            + " / " + ", ".join(RADIOS) + " / " + ", ".join(MATERIALES) + ".")


def tema(pedido, html="", colores=()):
    m = re.search(r"<!--\s*z-kit:\s*([\w\s]+?)\s*-->", html, re.I)
    seleccion = normalizar(m[1] if m else "").split()
    palabras = normalizar(pedido).split()
    alias = dict(azul="oceano", verde="menta", violeta="lavanda", morado="lavanda",
                 naranja="ambar", rosa="coral", redondo="capsula", redondos="capsula",
                 glassy="vidrio", cristal="vidrio", blanco="perla")
    def elegir(opciones, defecto):
        for palabra in palabras + seleccion:
            valor = alias.get(palabra, palabra)
            if valor in opciones:
                return valor
        return defecto
    paleta = elegir(PALETAS, "ambar")
    a, b = PALETAS[paleta]
    if colores:
        rgb = [bytes.fromhex(c[1:]) for c in colores if re.fullmatch(r"#[a-fA-F0-9]{6}", c)]
        if rgb:
            vivo = max(rgb, key=lambda c: max(c) + max(c)-min(c))
            def aclarar(p):
                return "#" + "".join(f"{round(x+(255-x)*p):02x}" for x in vivo)
            a, b = aclarar(.55), aclarar(.33)
    return a, b, RADIOS[elegir(RADIOS,"suave")], elegir(MATERIALES,"vidrio")


def css(valores):
    a,b,r,acabado = valores
    fondo = {"mate": "#292a32", "contorno": "transparent",
             "vidrio": "linear-gradient(155deg,#ffffff20,#ffffff06 45%,#ffffff0c)"}[acabado]
    brillo = "inset 0 1px 1px #fff4,inset 0 -2px 4px #0003,0 4px 10px #0002" if acabado == "vidrio" else "none"
    return f":root{{--ac:{a};--ac2:{b};--radio:{r};--boton:{fondo};--brillo:{brillo}}}" + """
.z-panel{color:#faf8f7;background:#19191ee8;border:1px solid #ffffff30;border-radius:28px;
box-shadow:inset 0 1px #fff3,0 20px 70px #0006;backdrop-filter:blur(18px);padding:clamp(14px,4vw,24px)}
.z-btn,.z-input{box-sizing:border-box;min-height:44px;min-width:0;border:1px solid #fff3;
border-radius:var(--radio);box-shadow:var(--brillo);background:var(--boton);color:#fafaff;
font:500 1rem system-ui;transition:background-color .12s,transform .12s}
.z-input{background:#09090c;padding:0 14px}
.z-btn{cursor:pointer;touch-action:manipulation;user-select:none}
.z-btn.z-main{background:linear-gradient(150deg,var(--ac),var(--ac2));color:#101016;font-weight:750}
.z-btn.z-alt{background-color:color-mix(in srgb,var(--ac2) 14%,#17161b);color:var(--ac)}
.z-btn.z-danger{color:#ffc2bc;background-color:#55282d}
.z-btn:hover{filter:brightness(1.2);border-color:var(--ac)}
.z-btn:active,.z-btn.activa{transform:translateY(2px);filter:brightness(.88)}
.z-btn:focus-visible,.z-input:focus-visible{outline:3px solid var(--ac);outline-offset:2px}
.z-btn:disabled{opacity:.55;cursor:default}
@media(prefers-reduced-motion:reduce){.z-btn{transition:none;transform:none!important}}
"""


def insertar(html, pedido, colores=()):
    valores = tema(pedido, html, colores)
    if "/*z-kit*/" not in html and re.search(r"\bz-(?:btn|panel|input)\b", html):
        html = re.sub(r"</head>", "<style>/*z-kit*/</style></head>", html, count=1, flags=re.I)
    html = html.replace("/*z-kit*/", css(valores))
    return html
