"""Operaciones sobre documentos web. Nunca genera contenido temático."""

import re
from html.parser import HTMLParser

from services.banco_visual import css, tema
from services.chat_rapido import normalizar
from services.run_context import comprobar
from utils.atomic_store import escribir_texto

ARCHIVO = re.compile(r"(?<![\w./\\:-])([\w-]+\.html?)\b", re.IGNORECASE)
ESTILO = re.compile(
    r"\b(diseno|estilo|redisena|apariencia|colores|tema visual|embellece|bonit[oa]|aero|glassy|maqueta)\b"
)
BORRAR = r"(?:borra(?:lo|la)?|elimina(?:lo|la)?|quita(?:lo|la)?)"
PROPIO = re.compile(
    r"\b(sin (?:css|banco|estilos?|componentes visuales)|no uses (?:el )?banco|conserva (?:mi|el) (?:css|estilo|diseno)|usa mi (?:css|diseno|plantilla))\b"
)
MARCA = re.compile(r'<style id="zeraime-visual">.*?</style>\s*', re.IGNORECASE | re.DOTALL)


class Contenido(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.textos = []
        self.oculto = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self.oculto = True

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.oculto = False

    def handle_data(self, data):
        if not self.oculto and data.strip():
            self.textos.append(" ".join(data.split()))


def volcado(texto):
    return bool(
        re.match(
            r'^\s*(?:```(?:json)?\s*)?[\[{]\s*\{?\s*"(?:herramienta|tool|argumentos|tool_calls|function|name)"\s*:',
            texto,
            re.IGNORECASE,
        )
    )


def validar(html, original="", preservar=False):
    if volcado(html) or re.search(r"(?im)^\s*```(?:html|css|javascript)?\s*$", html):
        raise ValueError(
            "El resultado contiene instrucciones de herramienta o cercas de código."
        )
    if re.search(
        r"<!--[^>]*(?:contenido .{0,70}aqu[ií]|resto .{0,40}(?:igual|omitido)|placeholder)[^>]*-->",
        html,
        re.IGNORECASE,
    ):
        raise ValueError("El documento contiene un marcador en lugar del contenido.")
    if re.search(r"<html\b", original or html, re.IGNORECASE) and not all(
        re.search(tag, html, re.IGNORECASE) for tag in (r"<html\b", r"</html\s*>")
    ):
        raise ValueError(
            "Documento incompleto. Conserva la cabecera y el cuerpo del archivo."
        )
    for tag in ("head", "body", "style", "script"):
        if len(re.findall(rf"<{tag}\b", html, re.IGNORECASE)) != len(
            re.findall(rf"</{tag}\s*>", html, re.IGNORECASE)
        ):
            raise ValueError(f"Etiqueta {tag} incompleta.")
    if original:
        antes = Contenido(original).textos
        despues = Contenido(html).textos
        if (preservar and antes != despues) or (
            sum(map(len, antes)) > 180
            and sum(map(len, despues)) < sum(map(len, antes)) * 0.35
        ):
            raise ValueError(
                "La propuesta perdería contenido. Edita solo estilos o el fragmento solicitado."
            )


def diseno_propio(pedido):
    s = normalizar(pedido)
    return bool(PROPIO.search(s) or re.search(
        r"\b(?:sin diseno|html puro|sin formato|tal cual|literalmente|"
        r"(?:mi|mis|este|esta|el siguiente|la siguiente) (?:propio |propia )?(?:diseno|plantilla|css|estilos?)|"
        r"(?:diseno|plantilla|estilos?|css) (?:adjunt[oa]s?|proporcionad[oa]s?|original|que te (?:di|pase))|"
        r"(?:no (?:cambies|modifiques|toques)|respeta|manten) (?:el |los |mi )?(?:diseno|estilos?|css))\b", s)
        or re.search(r"<(?:style|html)\b|(?:^|\n)\s*```(?:css|html)\b", pedido or "", re.I))


def con_cabecera(html):
    if not re.search(r"<head\b", html, re.IGNORECASE):
        # HTML permite omitir head y body. Conservar el orden de sus metadatos.
        if re.search(r"<body\b", html, re.I):
            html = re.sub(r"<body\b", "<head></head>\\g<0>", html, count=1, flags=re.I)
        elif re.search(r"<html\b|<!doctype\s+html\b", html, re.I):
            html = re.sub(r"(<html\b[^>]*>|<!doctype\s+html\s*>(?!\s*<html\b))",
                          r"\1<head></head>", html, count=1, flags=re.I)
    return html


def aplicar(html, pedido, forzar=False, root=None, colores=()):
    if PROPIO.search(normalizar(pedido)) or (not forzar and diseno_propio(pedido)):
        return html
    html = con_cabecera(html)
    if not re.search(r"</head\s*>", html, re.IGNORECASE):
        return html
    if not forzar and ('id="zeraime-visual"' in html or "--esquema:" in html):
        return html
    html = MARCA.sub("", html)
    valores = tema(pedido, html, colores)
    # Mantener la geometría generada. Una cuadrícula o una hoja enlazada
    # no implica que el usuario haya aportado un diseño.
    compuesto = re.search(r"<link\b[^>]*stylesheet|@media|display\s*:\s*grid", html, re.I)
    estilo = css(valores)
    if compuesto and not forzar:
        estilo += """
body{color-scheme:var(--esquema);font-family:system-ui,sans-serif;color:var(--texto);
background:radial-gradient(ellipse at 12% 0%,color-mix(in srgb,var(--ac2) 28%,transparent),transparent 60%),var(--campo)}
:where(main,article,.container,.wrapper){color:var(--texto);background:var(--panel);backdrop-filter:var(--blur);border-radius:var(--radio);box-shadow:var(--brillo)}
body :where(button,input:not([type=checkbox],[type=radio],[type=range],[type=color]),select,textarea){color:var(--texto);background:var(--campo);border:1px solid var(--borde);border-radius:var(--radio);box-shadow:var(--brillo)}
body button:where(:not(.z-btn)){background:var(--boton);cursor:pointer}
:focus-visible{outline:2px solid var(--ac);outline-offset:3px}
"""
    else:
        estilo += """
:where(body){font-family:system-ui,sans-serif}
body{margin:0;color:var(--texto);background:radial-gradient(ellipse at 10% 0%,color-mix(in srgb,var(--ac2) 38%,transparent),transparent 58%),radial-gradient(ellipse at 95% 80%,color-mix(in srgb,var(--ac) 18%,transparent),transparent 50%),var(--campo);background-attachment:fixed;min-height:100svh;color-scheme:var(--esquema)}
body>:is(main,article,.container,.wrapper){box-sizing:border-box;margin:clamp(12px,5vw,64px) auto;width:min(94%,1050px);max-width:1050px;background:var(--panel);color:var(--texto);border:1px solid var(--borde);border-radius:30px;box-shadow:0 32px 90px #0004,inset 0 1px 1px #fff4;backdrop-filter:var(--blur);padding:clamp(18px,5vw,64px)}
body h1{font:750 clamp(2rem,5.6vw,4.3rem)/1.06 system-ui;letter-spacing:-.045em;text-wrap:balance;margin:.25em 0 .8em;color:var(--texto)}
body :is(section,.section,article) h2,body h2{color:var(--tinta);font:650 clamp(1.3rem,3vw,1.8rem)/1.2 system-ui;margin:.2em 0 .65em}
body :is(section,.section,article) :is(p,li),body p{color:inherit;line-height:1.7;font-size:clamp(1rem,1.65vw,1.12rem);overflow-wrap:anywhere}
body :is(main,article,.container)>section{padding:clamp(16px,3vw,30px);background:var(--boton);border:1px solid var(--borde);box-shadow:var(--brillo);border-radius:var(--radio);margin:16px 0}
body :is(img,svg,video){max-width:100%}
body button{cursor:pointer;background:var(--boton);color:var(--texto);border:1px solid var(--borde);border-radius:var(--radio);padding:.7em 1em;box-shadow:var(--brillo)}
body :is(input:not([type=checkbox],[type=radio]),select,textarea){max-width:100%;box-sizing:border-box;background:var(--campo);color:var(--texto);border:1px solid var(--borde);border-radius:var(--radio);padding:.65em}
body a{color:var(--tinta)}
body :focus-visible{outline:2px solid var(--ac);outline-offset:3px}
"""
    if root is not None:
        for recurso in re.findall(
            r"""<img\b[^>]*\bsrc=["']([\w.-]+)["']""", html, re.IGNORECASE
        ):
            if not (root / recurso).is_file():
                estilo += f'\nimg[src="{recurso}"]{{display:none!important}}'
    html = html.replace("/*z-kit*/", "")
    return re.sub(
        r"</head\s*>",
        lambda m: '<style id="zeraime-visual">' + estilo + "</style>\n" + m[0],
        html,
        count=1,
        flags=re.IGNORECASE,
    )


def peticion_web(s):
    return (
        re.search(
            r"\b(html|pagina web|presentacion web|sitio web|web interactiva)\b", s
        )
        and re.search(
            r"\b(hazme|haz|crea|creame|genera|generame|disena|construye|prepara|desarrolla)\b",
            s,
        )
        and not re.search(
            r"\b(rust|servidor|backend|python|react|angular|varios archivos|archivos separados|multipagina|carpeta|api|pptx|pdf|como hago|no crees|solo explica)\b",
            s,
        )
    )


def resolver(texto, root, permiso, traza):
    """Solo actúa en el proyecto activo y sobre nombres explícitos o una página inequívoca."""
    from services.tools import cache_proyecto

    s = normalizar(texto)
    if re.search(
        r"[/\\][\w.-]+\.html?\b|\b(?:explica|como puedo|como hago|sin modificar el archivo|no modifiques el archivo|no cambies el archivo)\b",
        texto,
        re.IGNORECASE,
    ):
        return None
    nombres = list(dict.fromkeys(ARCHIVO.findall(texto)))
    borrar = None
    if not re.search(r"\b(?:no|sin|nunca) (?:lo |la )?(?:borr|elimin|quit)", s):
        for n in nombres:
            patron = re.escape(normalizar(n))
            if re.search(
                rf"\b{BORRAR} (?:el |la |ese |archivo ){{0,3}}{patron}\b|\b{patron} (?:pero |y )?{BORRAR}\b",
                s,
            ):
                borrar = n
    otros = [n for n in nombres if n != borrar]
    estilo = ESTILO.search(s) and re.search(
        r"\b(dale|ponle|cambia|cambiale|aplica|aplicale|mejora|mejoralo|redisena|embellece|hazlo|edita|modifica|agregale)\b",
        s,
    )
    if not estilo and not borrar:
        return None
    if estilo and re.search(
        r"\b(funcionalidad|funciones|logica|javascript|traduce|animacion|anade|agrega|corrige el texto|cambia el texto|agregale (?:una|un) (?:boton|seccion))\b",
        s,
    ):
        return None
    if (
        estilo
        and not nombres
        and re.search(r"\b(hazlo|dale|ponle|mejoralo|cambiale|redisena)\b", s)
    ):
        candidatos = [
            p.name for p in root.glob("*.html") if p.is_file() and not p.is_symlink()
        ]
        if len(candidatos) == 1:
            otros = candidatos
        elif len(candidatos) > 1:
            return "Hay varias páginas. Indica el nombre del archivo que quieres rediseñar."
    salida = []
    if estilo and len(otros) == 1:
        ruta = root / otros[0]
        if (
            ruta.is_symlink()
            or not ruta.is_file()
            or ruta.resolve().parent != root.resolve()
        ):
            return None
        if not permiso or not permiso("editar archivo", {"ruta": str(ruta)}):
            return "No se modificó el documento."
        try:
            original = ruta.read_bytes()
            html = original.decode("utf8")
            nuevo = aplicar(html, texto, True, root)
            validar(nuevo, html, True)
            comprobar()
            if ruta.is_symlink() or ruta.read_bytes() != original:
                return "El documento cambió durante la revisión. Conservé la versión más reciente."
            if nuevo != html:
                escribir_texto(ruta, nuevo)
            cache_proyecto.registrar_archivo_sesion(ruta.name)
            if traza:
                traza({"tipo": "archivo", "nombre": ruta.name, "ruta": str(ruta)})
            salida.append(
                f"Actualicé el diseño de {ruta.name} y comprobé que conserva el texto."
                if nuevo != html
                else f"El diseño de {ruta.name} no cambió."
            )
        except (ValueError, OSError) as exc:
            return f"No pude aplicar el diseño. {exc}"
    if borrar and (salida or not otros):
        ruta = root / borrar
        if (
            ruta.is_symlink()
            or not ruta.is_file()
            or ruta.resolve().parent != root.resolve()
        ):
            salida.append(f"No encontré un archivo regular llamado {borrar}.")
        elif permiso and permiso(
            "eliminar", {"nombre": borrar, "ruta": str(ruta), "destino": "Papelera"}
        ):
            from PySide6.QtCore import QFile

            comprobar()
            resultado = QFile.moveToTrash(str(ruta))
            ok = resultado[0] if isinstance(resultado, tuple) else resultado
            salida.append(
                f"Envié {borrar} a la papelera."
                if ok
                else f"No pude enviar {borrar} a la papelera."
            )
        else:
            salida.append(f"Conservé {borrar}.")
    return " ".join(salida) or None


def informativo(s):
    return bool(
        re.search(
            r"\b(presentacion|infografia|articulo|guia|explica|sobre|informativa|biografia|documentacion)\b",
            s,
        )
        and not re.search(
            r"\b(app|juego|aplicacion|interactiv\w*|javascript|js|botones?|menu|formulario|contacto|buscador|quiz|navegacion|diapositivas|simulador|calculadora|editor|animacion|filtros?)\b",
            s,
        )
    )


def validar_entrega(html, informacion):
    if not re.search(r"<html\b", html, re.IGNORECASE):
        raise ValueError("Falta el documento HTML completo.")
    validar(html)
    if informacion and re.search(
        r"<(?:button|input|textarea|form|script)\b", html, re.IGNORECASE
    ):
        raise ValueError(
            "Retira las acciones e interacciones no solicitadas y conserva el contenido."
        )
