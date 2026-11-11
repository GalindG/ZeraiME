"""Bloques Markdown para el chat y el cuadro rápido."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Bloque:
    texto: str
    lenguaje: str | None = None
    completo: bool = True


_APERTURA = re.compile(r"^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)")


def bloques_markdown(texto: str) -> list[Bloque]:
    """Reconoce cercas por línea y conserva el contenido exacto de cada bloque."""
    salida = []
    partes = []
    cerca = None
    lenguaje = None
    for linea in texto.splitlines(keepends=True):
        if cerca:
            cierre = re.fullmatch(
                r" {0,3}" + re.escape(cerca[0]) + r"{%d,}[ \t]*" % len(cerca),
                linea.rstrip("\r\n"),
            )
            if cierre:
                salida.append(Bloque("".join(partes), lenguaje))
                partes.clear()
                cerca = None
                lenguaje = None
            else:
                partes.append(linea)
            continue
        apertura = _APERTURA.match(linea)
        if not apertura:
            partes.append(linea)
            continue
        if partes:
            salida.append(Bloque("".join(partes)))
            partes.clear()
        cerca, etiqueta = apertura.groups()
        lenguaje = etiqueta.strip().split(maxsplit=1)[0] if etiqueta.strip() else ""
    if cerca:
        salida.append(Bloque("".join(partes), lenguaje, False))
    elif partes:
        salida.append(Bloque("".join(partes)))
    return salida
