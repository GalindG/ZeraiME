"""Dos lecturas de un mensaje inmutable: gestos del avatar y texto pronunciable."""
import re
import unicodedata

# Los componentes de secuencias ZWJ, banderas, tonos y keycaps no son palabras.
try:
    import regex
    _EMOJI = regex.compile(
        r"[0-9#*]\ufe0f?\u20e3|\p{Regional_Indicator}{1,2}|"
        r"(?:\p{Extended_Pictographic}|\p{Emoji_Modifier})[\ufe0e\ufe0f]?"
        r"(?:\p{Emoji_Modifier}|\u200d\p{Extended_Pictographic}[\ufe0e\ufe0f]?|[\U000e0020-\U000e007f])*")
except ImportError:
    _EMOJI = re.compile(r"[0-9#*]\ufe0f?\u20e3|[\U0001f000-\U0001faff\u2600-\u27bf"
                        r"\u2300-\u23ff\u2b50\u2b55\U000e0020-\U000e007f]")
_RESTOS = re.compile(r"[\ufe0e\ufe0f\u200d\u20e3]")
_ACOTACION = re.compile(r"(?<![\\*])(\*{1,3})(?!\*)([^*]+?)\1(?!\*)")
_CODIGO = re.compile(r"\x60\x60\x60.*?(?:\x60\x60\x60|\Z)|\x60[^\x60\n]+\x60|https?://\S+", re.S)


def _es_acotacion(m):
    # No tratar los signos de multiplicación ni las listas como acciones.
    if m[1] == "*" and m[2][0].isspace() and m[2][-1].isspace():
        if "\n" in m[2] or m[2].strip().isnumeric():
            return False
    return not (m.start() and m.end()<len(m.string) and
                m.string[m.start()-1].isdigit() and m.string[m.end()].isdigit())


def para_voz(texto):
    limpio = _RESTOS.sub("", _EMOJI.sub(" ", texto or ""))
    limpio = _ACOTACION.sub(lambda m: " " if _es_acotacion(m) else m[0], limpio)
    limpio = re.sub(r"\s+([,.;:!?…])", r"\1", limpio)
    limpio = re.sub(r"([¡¿])\s+", r"\1", limpio)
    limpio = " ".join(limpio.split())
    return limpio if any(c.isalnum() for c in limpio) else ""


# Nombre preferido para avatares personalizados, alternativa del paquete incluido.
_GRUPOS = (
    ("puchero", "molesta", "🥺😗😙😣😖😫😩😤", r"(?:hace |hago |haciendo |pone |poniendo )?(?:un |unos )?(?:pucheros?|pucheritos?|pucherit[oa]s?|berrinche|rabieta|morritos?|mueca de disgusto)|infla (?:las |sus )?mejillas|frunce los labios"),
    ("enojada", "molesta", "😠😡🤬👿💢😾🙄😒😑😐😬", r"(?:se |me |estoy |esta )?(?:enoj(?:a|o|ada|ado|adisima)|enfad(?:a|o|ada|ado)|molest(?:a|o|ada|ando)|irrit(?:a|ada|ado)|indign(?:a|ada|ado)|frustrad[ao]|furios[ao]|grune|refunfuna|bufa|fastidiad[ao]|harta|celosa)|frunce el ceno|pone los ojos en blanco|que (?:rabia|coraje|fastidio)"),
    ("triste", "error", "😥😢😭😿😞😔☹🙁💔😟😓", r"llor(?:a|o|ando)|solloza|lagrimea|triste|apenad[ao]|desanimad[ao]|decepcionad[ao]|baja la mirada|lo siento"),
    ("risa", "exito", "🤣😂😆😹🤭😜😝", r"(?:se |me )?ri(?:e|o|endo)|(?:suelta |da )?(?:una )?(?:risita|carcajada|risa)|(?:ja|je|ji){2,}|xd"),
    ("sonrisa", "exito", "😀😃😄😁😊☺🙂😉😌😍🥰🤗😇😋🤩😏😸😺😻😎🤓🥳❤🩷💕💖💚💜🧡💙✨🎉🙌👏👍✅", r"sonri(?:e|o|endo|sa|sita|ente|e ampliamente)|sonreir|sonroj(?:a|ada)|ruboriza|guina (?:un |el )?ojo|feliz|alegre|content[ao]|encantad[ao]|emocionad[ao]|celebra|aplaude|que alegria|me alegra"),
    ("saludar", "saludar", "👋🤚🖐🙋🫡", r"saluda|dice adios|agita (?:la |su )?mano|hasta luego|hasta pronto|nos vemos|adios"),
    ("sorpresa", "pensando", "😮😯😲😳🤯😱😨😰🫢", r"sorprendid[ao]|asombrad[ao]|boquiabiert[ao]|abre mucho los ojos|se asusta"),
    ("pensando", "pensando", "🤔🧐💭🤨😕🫤💡", r"piensa|pensando|pensativ[ao]|reflexiona|medita|dudando|se pregunta|confundid[ao]|se rasca la cabeza"),
    ("buscar", "buscar", "🔎🔍👀", r"buscando|investigando|observa|mira alrededor"),
    ("codigo", "codigo", "💻⌨", r"programando|escribiendo codigo|teclea"),
    ("ordenar", "ordenar", "🗂📂📁", r"organizando|ordena los archivos"),
    ("volumen", "volumen", "🔊🔉🔈🎧", r"escucha atentamente|sube el volumen"),
)
_SIMBOLOS = {c: (nombre, alternativa) for nombre, alternativa, emojis, _ in _GRUPOS
             for c in emojis if c != "\u200d"}
_PATRONES = [(re.compile(r"\b(?:"+patron+r")\b"), nombre, alternativa)
             for nombre, alternativa, _, patron in _GRUPOS]


def detectar(texto, disponibles=None):
    original = _CODIGO.sub(" ", str(texto or ""))[:3000]
    def elegir(nombre, alternativa):
        if disponibles is not None and nombre in disponibles:
            return nombre
        return alternativa

    def palabras(fragmento):
        normal = "".join(c for c in unicodedata.normalize("NFKD",fragmento.casefold())
                         if not unicodedata.combining(c))
        candidatos = []
        for patron, nombre, alternativa in _PATRONES:
            for m in patron.finditer(normal):
                if re.search(r"\b(?:no|nunca|sin|tampoco)(?:\s+\w+){0,3}\s*$", normal[:m.start()]):
                    continue
                candidatos.append((m.start(), elegir(nombre, alternativa)))
        return max(candidatos, key=lambda item:item[0])[1] if candidatos else None

    for m in _ACOTACION.finditer(original):
        if _es_acotacion(m) and (accion := palabras(m[2])):
            return accion
    for emoji in reversed(original):
        if emoji in _SIMBOLOS:
            return elegir(*_SIMBOLOS[emoji])
    return palabras(original)
