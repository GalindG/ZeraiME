import re
import difflib
import subprocess
import sys

try:
    import spacy
    _nlp_es = spacy.load("es_core_news_md")
except Exception as e:
    _nlp_es = None
    print(f"[AVISO] spaCy no disponible, se usa el corrector de respaldo (menos preciso): {e}")



_IRREG_MASC_A_FEM = {
    "hombre": "mujer", "marido": "esposa", "rey": "reina", "actor": "actriz",
    "gallo": "gallina", "yerno": "nuera", "toro": "vaca", "padre": "madre",
    "papá": "mamá", "caballo": "yegua", "varón": "mujer",
    "jefe": "jefa", "presidente": "presidenta", "cliente": "clienta",
    "dependiente": "dependienta", "sirviente": "sirvienta",
    "monje": "monja", "conde": "condesa", "duque": "duquesa",
    "príncipe": "princesa", "sacerdote": "sacerdotisa",
    "profeta": "profetisa", "poeta": "poetisa",
    "emperador": "emperatriz", "macho": "hembra",
    "padrastro": "madrastra", "compadre": "comadre",
    "barón": "baronesa", "héroe": "heroína", "tigre": "tigresa",
    "zar": "zarina", "abad": "abadesa", "sultán": "sultana",
}
_MASCULINOS_TERMINADOS_EN_A = {
    "clima", "problema", "sistema", "tema", "planeta", "idioma", "mapa",
    "día", "poema", "drama", "síntoma", "programa", "cometa", "dogma",
    "fantasma", "panorama", "esquema", "aroma", "teorema", "enigma",
    "diagrama", "telegrama", "trauma", "carisma", "cromosoma",
    "diploma", "estigma", "idiota",  
    "axioma", "emblema", "fonema", "lexema", "melodrama", "monograma",
    "organigrama", "pentagrama", "epigrama", "anagrama", "holograma",
}
_IRREG_FEM_A_MASC = {v: k for k, v in _IRREG_MASC_A_FEM.items()}
_IRREG_FEM_A_MASC["esposa"] = "esposo"

_ADJETIVOS_OR_INVARIABLES = {
    "mayor", "menor", "mejor", "peor",
    "superior", "inferior", "anterior", "posterior",
    "exterior", "interior", "ulterior", "citerior",
}

_ADJETIVOS_ES_INVARIABLES = {
    "cortés", "descortés",
}

_ADJETIVOS_ON_INVARIABLES = {
    "marrón",
}

_PATRON_ION_INVARIABLE = re.compile(r"(ci[oó]n|si[oó]n|xi[oó]n)(es)?$", re.IGNORECASE)

_SUFIJOS_INVARIABLES_CORTOS = ("ente", "ante", "az", "iz", "e")

_PATRON_BIENVENIDA = re.compile(r"\bbienvenid[oa]s?\b", re.IGNORECASE)


def _cargar_o_descargar_spacy():
    try:
        import spacy
        return spacy.load("es_core_news_md")
    except OSError:
        print("[SPACY] Modelo 'es_core_news_md' no encontrado, descargando (una sola vez)...")
        try:
            subprocess.run(
                [sys.executable, "-m", "spacy", "download", "es_core_news_md"],
                check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            import spacy
            return spacy.load("es_core_news_md")
        except Exception as e:
            print(f"[AVISO] No se pudo descargar el modelo de spaCy: {e}")
            return None
    except Exception as e:
        print(f"[AVISO] spaCy no disponible, se usa el corrector de respaldo (menos preciso): {e}")
        return None

_nlp_es = _cargar_o_descargar_spacy()

def _corregir_bienvenida(texto: str, sexo_usuario: str) -> str:
    if not texto or not sexo_usuario:
        return texto

    def _reemplazar(m):
        original = m.group(0)
        plural = original.lower().endswith("s")
        base = "bienvenido" if sexo_usuario.lower() == "masculino" else "bienvenida"
        if plural:
            base += "s"
        return _respetar_mayusculas(original, base)

    return _PATRON_BIENVENIDA.sub(_reemplazar, texto)

def _es_invariable(lw: str) -> bool:
    if lw.endswith("ista") and len(lw) - 4 >= 3:
        return True
    return lw.endswith(_SUFIJOS_INVARIABLES_CORTOS)


def inflect_gender(word: str, target_gender: str) -> str | None:
    if target_gender not in ("masculino", "femenino"):
        return None
    lw = word.lower()

    if lw in _MASCULINOS_TERMINADOS_EN_A:
        return word

    if lw in _ADJETIVOS_OR_INVARIABLES or lw in _ADJETIVOS_ES_INVARIABLES or lw in _ADJETIVOS_ON_INVARIABLES:
        return word

    if _PATRON_ION_INVARIABLE.search(lw):
        return word

    if _es_invariable(lw) and lw not in _IRREG_MASC_A_FEM and lw not in _IRREG_FEM_A_MASC:
        return word

    if lw.endswith("os") or lw.endswith("as"):
        singular = lw[:-1]
        nuevo_singular = inflect_gender(singular, target_gender)
        if nuevo_singular and nuevo_singular != singular:
            return _pluralizar(nuevo_singular)
        if target_gender == "femenino" and lw.endswith("os"):
            return lw[:-2] + "as"
        if target_gender == "masculino" and lw.endswith("as"):
            return lw[:-2] + "os"
        return word

    if target_gender == "femenino":
        if lw in _IRREG_MASC_A_FEM:
            return _IRREG_MASC_A_FEM[lw]
        if lw in _IRREG_FEM_A_MASC:
            return word  
        if lw.endswith("o"):
            return lw[:-1] + "a"
        if lw.endswith("ón"):
            return lw[:-2] + "ona"
        if lw.endswith(("or", "és", "án", "ín")):
            return lw + "a"
        return word

    if lw in _IRREG_FEM_A_MASC:
        return _IRREG_FEM_A_MASC[lw]
    if lw in _IRREG_MASC_A_FEM:
        return word  
    if lw.endswith("ora"):
        return lw[:-3] + "or"
    if lw.endswith("ona"):
        return lw[:-3] + "ón"
    if lw.endswith("a"):
        return lw[:-1] + "o"
    return word


def _respetar_mayusculas(original: str, nueva: str) -> str:
    if original.isupper():
        return nueva.upper()
    if original.istitle():
        return nueva.capitalize()
    return nueva


def _pluralizar(palabra: str) -> str:
    if palabra.lower().endswith("z"):
        return palabra[:-1] + "ces"
    if palabra.lower().endswith(("a", "e", "o")):
        return palabra + "s"
    return palabra + "es"


def _singularizar(palabra: str) -> str:
    if palabra.lower().endswith("ces"):
        return palabra[:-3] + "z"
    if palabra.lower().endswith("es") and not palabra.lower().endswith(("as", "os")):
        return palabra[:-2]
    if palabra.lower().endswith("s"):
        return palabra[:-1]
    return palabra



_A_YO = {
    "tienes": "tengo", "tiene": "tengo", "quieres": "quiero", "quiere": "quiero",
    "haces": "hago", "hace": "hago", "puedes": "puedo", "puede": "puedo",
    "dices": "digo", "dice": "digo", "sabes": "sé", "sabe": "sé",
    "vas": "voy", "va": "voy", "ves": "veo", "ve": "veo",
    "piensas": "pienso", "piensa": "pienso", "esperas": "espero", "espera": "espero",
}
_A_TU = {v: k for k, v in _A_YO.items() if k not in ("veo",)}
_A_TU.update({
    "tengo": "tienes", "quiero": "quieres", "hago": "haces", "puedo": "puedes",
    "digo": "dices", "sé": "sabes", "voy": "vas", "veo": "ves",
    "pienso": "piensas", "espero": "esperas",
})


def _conjugar_persona(token, objetivo: str) -> str | None:
    forma = token.text.lower()
    tabla = _A_YO if objetivo == "yo" else _A_TU
    if forma in tabla:
        return tabla[forma]
    if objetivo == "yo" and forma.endswith(("as", "es")):
        return forma[:-2] + "o"
    return None



def _detectar_referente(token, sexo_ia: str, sexo_usuario: str):
    cop = next((h for h in token.children if h.dep_ == "cop"), None)
    verbo = cop if cop is not None else token.head
    saltos = 0
    while verbo.pos_ not in ("VERB", "AUX") and verbo.head is not verbo and saltos < 6:
        verbo = verbo.head
        saltos += 1

    persona = verbo.morph.get("Person")
    if persona == ["1"]:
        return "IA", sexo_ia
    if persona == ["2"]:
        return "Usuario", sexo_usuario

    cabeza = token.head if token.head.pos_ == "NOUN" else token
    poss = next((h for h in cabeza.children if h.dep_ == "det" and h.lemma_ in ("mi", "tu")), None)
    if poss:
        return ("Usuario", sexo_usuario) if poss.lemma_ == "mi" else ("IA", sexo_ia)

    return None, None


def _forzar_participio_masc_sing(forma: str) -> str | None:
    fl = forma.lower()
    if fl.endswith("ados") or fl.endswith("idos"):
        return fl[:-1]
    if fl.endswith("adas") or fl.endswith("idas"):
        return fl[:-2] + "o"
    return None


def corregir_gramatica(texto: str, sexo_ia: str, sexo_usuario: str) -> str:
    if _nlp_es is None or not texto:
        return texto

    doc = _nlp_es(texto)
    reemplazos = []

    for token in doc:
        nueva = None

        if "Part" in token.morph.get("VerbForm", []):
            tiene_aux_haber = any(h.dep_ == "aux" and h.lemma_ == "haber" for h in token.children)
            if tiene_aux_haber:
                nueva = _forzar_participio_masc_sing(token.text)

        if nueva is None and token.pos_ == "VERB" and token.morph.get("Person"):
            sujeto = next((h for h in token.children if h.dep_ in ("nsubj", "nsubj:pass")), None)
            if sujeto is not None:
                lem = sujeto.lemma_.lower()
                if lem == "yo" and token.morph.get("Person") == ["2"]:
                    nueva = _conjugar_persona(token, "yo")
                elif lem in ("tú", "tu") and token.morph.get("Person") == ["1"]:
                    nueva = _conjugar_persona(token, "tú")

        if nueva is None and token.dep_ == "det" and token.head.pos_ == "NOUN":
            det_plural = "Plur" in token.morph.get("Number", [])
            sust_plural = "Plur" in token.head.morph.get("Number", [])
            if det_plural != sust_plural:
                nueva_sust = _pluralizar(token.head.text) if det_plural else _singularizar(token.head.text)
                if nueva_sust != token.head.text:
                    n = _respetar_mayusculas(token.head.text, nueva_sust)
                    reemplazos.append((token.head.idx, token.head.idx + len(token.head.text), n))

        es_atributo_de_copula = token.dep_ in ("acomp", "attr", "obj", "xcomp") and token.head.lemma_ in ("ser", "estar")
        es_adjetivo_relevante = (
                token.pos_ == "ADJ"
                or ("Part" in token.morph.get("VerbForm", []) and token.dep_ in ("acomp", "attr"))
                or (token.pos_ == "NOUN" and es_atributo_de_copula)
        )
        base_para_numero = token.text  
        if es_adjetivo_relevante:
            referente, sexo_obj = _detectar_referente(token, sexo_ia, sexo_usuario)
            if referente and sexo_obj:
                nueva_genero = inflect_gender(token.text, sexo_obj)
                if nueva_genero and nueva_genero.lower() != token.text.lower():
                    nueva = nueva_genero
                    base_para_numero = nueva_genero

        if es_atributo_de_copula or (token.pos_ == "ADJ" and token.dep_ in ("acomp", "attr", "xcomp", "ccomp")):
            verbo = token.head
            if verbo.lemma_ in ("ser", "estar"):
                verbo_plural = "Plur" in verbo.morph.get("Number", [])
                adj_plural = "Plur" in token.morph.get("Number", [])
                if verbo_plural != adj_plural:
                    nueva = _pluralizar(base_para_numero) if verbo_plural else _singularizar(base_para_numero)

        if nueva and nueva != token.text:
            nueva = _respetar_mayusculas(token.text, nueva)
            reemplazos.append((token.idx, token.idx + len(token.text), nueva))

    resultado = texto
    for inicio, fin, nuevo in sorted(reemplazos, key=lambda r: -r[0]):
        resultado = resultado[:inicio] + nuevo + resultado[fin:]
    return resultado



TRIGGERS_IA = {"soy", "estoy", "fui", "quedé", "siento", "yo", "me", "seré", "sería"}
TRIGGERS_USUARIO = {"eres", "estás", "estas", "fuiste", "quedas", "sientes", "veo", "noto", "tú", "tu", "te"}
_SUFIJOS_AMBIGUOS = {"a", "o", "as", "os"}
_ARTICULOS_GENERO = {"un": "masculino", "una": "femenino", "el": "masculino", "la": "femenino"}


def _resolver_barras_ambiguas(texto: str, sexo_ia: str, sexo_usuario: str, nombre_usuario: str = ""):
    if not texto or "/" not in texto:
        return texto, []
    if "http://" in texto or "https://" in texto or "www." in texto.lower():
        return texto, []

    tokens = re.split(r'(\W+)', texto)
    n = len(tokens)
    resueltas = []

    def _sujeto_cercano(idx: int, ventana_palabras: int = 4) -> str:
        vistas = 0
        for j in range(idx - 1, -1, -1):
            w = tokens[j].strip().lower()
            if not w or not w.isalpha():
                continue
            if w in TRIGGERS_IA:
                return "IA"
            if w in TRIGGERS_USUARIO:
                return "Usuario"
            vistas += 1
            if vistas >= ventana_palabras:
                break
        return "Usuario"

    i = 0
    while i < n:
        token = tokens[i]
        es_patron_barra = (
                token.isalpha() and len(token) >= 3
                and i + 2 < n and tokens[i + 1] == "/"
                and tokens[i + 2].isalpha()
        )
        if es_patron_barra:
            base, sufijo = token, tokens[i + 2]
            base_l, sufijo_l = base.lower(), sufijo.lower()

            if nombre_usuario and base_l == nombre_usuario.lower():
                tokens[i + 1] = tokens[i + 2] = ""
                i += 3
                continue

            candidato_fem = inflect_gender(base, "femenino")
            candidato_masc = inflect_gender(base, "masculino")
            es_par_genero = sufijo_l in (candidato_fem.lower() if candidato_fem else "", candidato_masc.lower() if candidato_masc else "")
            es_sufijo_genero = sufijo_l in _SUFIJOS_AMBIGUOS

            if es_sufijo_genero or es_par_genero:
                sujeto = _sujeto_cercano(i)
                genero_objetivo = (sexo_ia if sujeto == "IA" else sexo_usuario) or ""
                nueva = inflect_gender(base, genero_objetivo.lower())
                if nueva is None:
                    tokens[i + 1] = tokens[i + 2] = ""
                    i += 3
                    continue
                palabra_final = _respetar_mayusculas(base, nueva)
                tokens[i] = palabra_final
                resueltas.append(palabra_final)
                tokens[i + 1] = tokens[i + 2] = ""
                i += 3
                continue

            elif (nombre_usuario and base[:1].isupper() and sufijo[:1].isupper() and len(sufijo) >= 3
                  and difflib.SequenceMatcher(None, base_l, sufijo_l).ratio() >= 0.6):
                tokens[i] = nombre_usuario
                tokens[i + 1] = tokens[i + 2] = ""
                i += 3
                continue
        i += 1

    return "".join(tokens), resueltas


def _concordancia_articulo_adjetivo(texto: str):
    if not texto:
        return texto, []
    tokens = re.split(r'(\W+)', texto)
    n = len(tokens)
    resueltas = []

    for i, token in enumerate(tokens):
        genero_articulo = _ARTICULOS_GENERO.get(token.lower())
        if not genero_articulo:
            continue
        j = i + 1
        while j < n and not tokens[j].strip():
            j += 1
        if j >= n or not tokens[j].isalpha():
            continue
        candidato = tokens[j]

        k = j + 1
        while k < n and not tokens[k].strip():
            k += 1
        if not (k < n and tokens[k].isalpha()):
            continue

        nueva = inflect_gender(candidato, genero_articulo)
        if nueva and nueva.lower() != candidato.lower():
            palabra_final = _respetar_mayusculas(candidato, nueva)
            tokens[j] = palabra_final
            resueltas.append(palabra_final)

    return "".join(tokens), resueltas



FRASES_RARAS_BASE = {
    r"\bqu[eé]\s+bueno\s+tiene\b": "qué tiene de bueno",
    r"\bqu[eé]\s+malo\s+tiene\b": "qué tiene de malo",
    r"\blo\s+bueno\s+tiene\b": "lo bueno que tiene",
    r"\blo\s+malo\s+tiene\b": "lo malo que tiene",
    r"\bme\s+mueres\b": "me muero",
    r"¿?[cC]ómo\s+ha\s+estado\??": "¿Cómo has estado?",
    r"¿?[qQ]ué\s+tal\s+ha\s+estado\??": "¿Qué tal has estado?",
    r"\besperar\s+para\s+m[ií]\b": "esperarme",
    r"\bbueno\s+idea\b": "buena idea",
    r"\bmalo\s+idea\b": "mala idea",
    r"\bpara\s+usted\b": "para ti",
    r"!\.": "!",
    r"\?\.": "?",
    r"\bAI\b": "IA",
}

EXCEPCIONES = [
    r"qué bueno", r"que bueno", r"lo bueno", r"algo bueno", r"nada bueno", r"muy bueno",
    r"qué malo", r"que malo", r"lo malo", r"algo malo", r"nada malo", r"muy malo",
    r"listo, completado", r"está listo", r"esta listo", r"todo listo",
    r"por seguro", r"es seguro", r"de seguro",
    r"\btan\s+solo\b",
]

_RECIPROCIDAD_AMOROSA = (
    (r'\b(?:s[ií],?\s+)?me\s+amas\b(?!\s*\?)', 'te amo'),
    (r'\b(?:s[ií],?\s+)?me\s+quieres\b(?!\s*\?)', 'te quiero'),
)


def _corregir_reciprocidad(texto: str) -> str:
    for patron, correcto in _RECIPROCIDAD_AMOROSA:
        texto = re.sub(patron, correcto, texto, flags=re.IGNORECASE)
    return texto



def corregir_genero(texto: str, sexo_ia: str, sexo_usuario: str,
                    nombre_usuario: str = "", nombre_ia: str = "",
                    tono: str = "", mensaje_usuario: str = "") -> str:
    if not sexo_ia or not sexo_usuario or not texto:
        return texto

    texto = corregir_gramatica(texto, sexo_ia, sexo_usuario)

    texto, protegidas = _resolver_barras_ambiguas(texto, sexo_ia, sexo_usuario, nombre_usuario)

    texto, protegidas_art = _concordancia_articulo_adjetivo(texto)
    protegidas += protegidas_art

    for raro, correcto in FRASES_RARAS_BASE.items():
        texto = re.sub(raro, correcto, texto, flags=re.IGNORECASE)

    texto = _corregir_bienvenida(texto, sexo_usuario)
    texto = _corregir_reciprocidad(texto)
    return texto


if _nlp_es is not None:
    from spacy.matcher import Matcher
    _matcher_ejemplo = Matcher(_nlp_es.vocab)
    _matcher_ejemplo.add("ESCUDO_AMOR", [[
        {"LEMMA": {"IN": ["sentir", "disculpar"]}},
        {"OP": "*"},
        {"LEMMA": "poder", "MORPH": {"IS_SUPERSET": ["Polarity=Neg"]}, "OP": "?"},
        {"OP": "*"},
        {"LEMMA": {"IN": ["decir", "amor", "amar"]}},
    ]])
