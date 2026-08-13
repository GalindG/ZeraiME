import json
import os
import re
import threading
from utils.paths_utils import get_appdata_dir

MEMORIA_PATH = os.path.join(get_appdata_dir(), "memoria.json")
_memoria_lock = threading.Lock()

_CLAVE_ORDEN_USO = "_orden_uso"

CLAVES_PRIORITARIAS = {"confesiones", "secretos", "relacion"}

MAX_ITEMS_LISTA_PRIORITARIA = 12
MAX_ITEMS_LISTA_GENERAL = 6
MAX_CLAVES_MEMORIA = 30

# Patrones estáticos para datos específicos
PATRONES_ESTATICOS = {
    "trabajo": r"(?:trabajo|estoy trabajando) (?:en|como|de) ([a-záéíóúñ0-9 ]{3,40})",
    "edad": r"tengo (\d{1,2}) (?:años|añitos)",
    "cumpleanos": r"mi cumplea[ñn]os es(?: el)? ([a-záéíóúñ0-9 ]{3,25})",
    "ciudad": r"(?:vivo|resido) en ([a-záéíóúñ 0-9]{3,30})",
    "carrera": r"(?:estudio|estudié|estudie la carrera de|soy egresado de) ([a-záéíóúñ0-9 ]{3,40})",
    "deporte": r"(?:juego|practico|entreno) ([a-záéíóúñ0-9 ]{3,30})"
}

# === NUEVA ARQUITECTURA: Patrones Dinámicos de Extracción Abierta ===
# Atrapa: "mi pokemon favorito es lilligant" -> (pokemon, lilligant)
PATRON_FAV_DIRECTO = r"mi ([a-záéíóúñ]{3,20}) favorit[oa] es (?:el |la |los |las |un |una )?([a-záéíóúñ0-9 ]{2,40})"
# Atrapa: "lilligant es mi pokemon favorito" -> (lilligant, pokemon)
PATRON_FAV_INVERSO = r"([a-záéíóúñ0-9 ]{2,40}) es mi ([a-záéíóúñ]{3,20}) favorit[oa]"

_TIPOS_MASCOTA = (
    "perro", "gato", "tortuga", "conejo", "hamster", "hámster", "pez",
    "pájaro", "ave", "canario", "iguana", "loro", "periquito", "cobayo",
    "cobaya", "erizo", "araña", "serpiente"
)
PATRON_MASCOTA = r"(?:tengo\s+(?:un|una)\s+|mi\s+)(?:mascota\s+)?(" + "|".join(_TIPOS_MASCOTA) + r").*?(?:se\s+llama|llamad[oa])\s+([a-záéíóúñ]{2,20})"
PATRON_GUSTO = r"me gusta(?:n)? ([a-záéíóúñ 0-9]{3,40})"

PATRON_CONFESION = r"(?:tengo que confesarte|te tengo que confesar|voy a confesarte|te confieso)\s+(?:que\s+)?(.{3,150})"
PATRON_SECRETO = r"(?:esto es un secreto|es un secreto|guárdame el secreto|guardame el secreto|no le digas a nadie)[,:]?\s*(?:pero\s+)?(.{3,150})"
PATRON_RELACION = r"(?:nuestra relaci[oó]n|lo nuestro|lo que tenemos tu y yo|lo que tenemos)\s+(?:es|va|significa)\s+(.{3,120})"

def cargar_memoria() -> dict:
    with _memoria_lock:
        if not os.path.exists(MEMORIA_PATH):
            return {}
        with open(MEMORIA_PATH, "r", encoding="utf-8") as archivo:
            try:
                return json.load(archivo)
            except json.JSONDecodeError:
                return {}

def guardar_memoria(memoria: dict) -> None:
    with _memoria_lock:
        os.makedirs(os.path.dirname(MEMORIA_PATH), exist_ok=True)
        with open(MEMORIA_PATH, "w", encoding="utf-8") as archivo:
            json.dump(memoria, archivo, indent=4, ensure_ascii=False)

def _marcar_uso(memoria: dict, clave: str) -> None:
    orden = memoria.setdefault(_CLAVE_ORDEN_USO, [])
    if clave in orden:
        orden.remove(clave)
    orden.append(clave)

def _limitar_lista(lista: list, tope: int) -> bool:
    if len(lista) <= tope:
        return False
    del lista[0: len(lista) - tope]
    return True

def _agregar_a_lista_con_tope(memoria: dict, clave: str, valor: str, tope: int) -> bool:
    lista = memoria.get(clave)
    if not isinstance(lista, list):
        lista = [] if lista is None else [str(lista)]
        memoria[clave] = lista

    hubo_cambio = False
    if valor not in lista:
        lista.append(valor)
        hubo_cambio = True

    if _limitar_lista(lista, tope):
        hubo_cambio = True

    if hubo_cambio:
        _marcar_uso(memoria, clave)

    return hubo_cambio

def _podar_memoria_si_excede(memoria: dict) -> bool:
    claves_reales = [k for k in memoria.keys() if k != _CLAVE_ORDEN_USO]
    if len(claves_reales) <= MAX_CLAVES_MEMORIA:
        return False

    orden = list(memoria.get(_CLAVE_ORDEN_USO, []))
    candidatas = [k for k in orden if k in memoria and k not in CLAVES_PRIORITARIAS]

    no_registradas = [k for k in claves_reales if k not in orden and k not in CLAVES_PRIORITARIAS]
    candidatas = no_registradas + candidatas

    hubo_cambios = False
    while len([k for k in memoria.keys() if k != _CLAVE_ORDEN_USO]) > MAX_CLAVES_MEMORIA and candidatas:
        clave_a_borrar = candidatas.pop(0)
        memoria.pop(clave_a_borrar, None)
        if clave_a_borrar in memoria.get(_CLAVE_ORDEN_USO, []):
            memoria[_CLAVE_ORDEN_USO].remove(clave_a_borrar)
        hubo_cambios = True

    return hubo_cambios

def agregar_nota(clave: str, valor: str) -> dict:
    memoria = cargar_memoria()
    clave_limpia = clave.strip().lower()
    valor_limpio = valor.strip()

    if clave_limpia in memoria and isinstance(memoria[clave_limpia], list):
        if valor_limpio not in memoria[clave_limpia]:
            memoria[clave_limpia].append(valor_limpio)
    else:
        memoria[clave_limpia] = valor_limpio

    _marcar_uso(memoria, clave_limpia)
    _podar_memoria_si_excede(memoria)
    guardar_memoria(memoria)
    return memoria

def eliminar_nota(clave: str) -> dict:
    memoria = cargar_memoria()
    clave_limpia = clave.strip().lower()
    memoria.pop(clave_limpia, None)
    if clave_limpia in memoria.get(_CLAVE_ORDEN_USO, []):
        memoria[_CLAVE_ORDEN_USO].remove(clave_limpia)
    guardar_memoria(memoria)
    return memoria

def extraer_y_guardar(mensaje: str) -> dict:
    texto = mensaje.lower()
    memoria = cargar_memoria()
    hubo_cambios = False

    # 1. Filtro de Preguntas
    es_pregunta = bool(re.search(r'\b(dime|cu[aá]l|qu[eé] |que |c[oó]mo|recuerdas|sabes)\b|\?|¿', texto))

    # 2. Filtro de Muletillas
    palabras_basura = r'\b(mi amor|amor|mi vida|vida|coraz[oó]n|cari[ñn]o|querida|zerai)\b'
    texto_limpio = re.sub(palabras_basura, '', texto).strip()
    texto_limpio = re.sub(r'\s{2,}', ' ', texto_limpio)

    if not es_pregunta:
        # A) Patrones Estáticos
        for clave, patron in PATRONES_ESTATICOS.items():
            coincidencia = re.search(patron, texto_limpio)
            if coincidencia:
                valor = coincidencia.group(1).strip()
                if valor and memoria.get(clave) != valor:
                    memoria[clave] = valor
                    _marcar_uso(memoria, clave)
                    hubo_cambios = True

        # B) Patrones Dinámicos (El "Favorito Universal")
        for match in re.finditer(PATRON_FAV_DIRECTO, texto_limpio):
            categoria, valor = match.groups()
            clave = f"favorito_{categoria.strip()}"
            if memoria.get(clave) != valor.strip():
                memoria[clave] = valor.strip()
                _marcar_uso(memoria, clave)
                hubo_cambios = True

        for match in re.finditer(PATRON_FAV_INVERSO, texto_limpio):
            valor, categoria = match.groups()
            clave = f"favorito_{categoria.strip()}"
            if memoria.get(clave) != valor.strip():
                memoria[clave] = valor.strip()
                _marcar_uso(memoria, clave)
                hubo_cambios = True

        # C) Mascotas y Gustos generales
        coincidencia_mascota = re.search(PATRON_MASCOTA, texto_limpio)
        if coincidencia_mascota:
            tipo, nombre_mascota = coincidencia_mascota.groups()
            clave = f"mascota_{tipo}"
            if memoria.get(clave) != nombre_mascota:
                memoria[clave] = nombre_mascota
                _marcar_uso(memoria, clave)
                hubo_cambios = True

        coincidencia_gusto = re.search(PATRON_GUSTO, texto_limpio)
        if coincidencia_gusto:
            gusto = coincidencia_gusto.group(1).strip()
            if gusto and _agregar_a_lista_con_tope(memoria, "gustos", gusto, MAX_ITEMS_LISTA_GENERAL):
                hubo_cambios = True

    # Confesiones, secretos y relación SÍ se evalúan siempre (incluso con preguntas)
    coincidencia_confesion = re.search(PATRON_CONFESION, texto_limpio)
    if coincidencia_confesion:
        confesion = re.split(r'[.\n]', coincidencia_confesion.group(1).strip())[0].strip()
        if confesion and _agregar_a_lista_con_tope(memoria, "confesiones", confesion, MAX_ITEMS_LISTA_PRIORITARIA):
            hubo_cambios = True

    coincidencia_secreto = re.search(PATRON_SECRETO, texto_limpio)
    if coincidencia_secreto:
        secreto = re.split(r'[.\n]', coincidencia_secreto.group(1).strip())[0].strip()
        if secreto and _agregar_a_lista_con_tope(memoria, "secretos", secreto, MAX_ITEMS_LISTA_PRIORITARIA):
            hubo_cambios = True

    coincidencia_relacion = re.search(PATRON_RELACION, texto_limpio)
    if coincidencia_relacion:
        relacion = re.split(r'[.\n]', coincidencia_relacion.group(1).strip())[0].strip()
        if relacion and _agregar_a_lista_con_tope(memoria, "relacion", relacion, MAX_ITEMS_LISTA_PRIORITARIA):
            hubo_cambios = True

    if _podar_memoria_si_excede(memoria):
        hubo_cambios = True

    if hubo_cambios:
        guardar_memoria(memoria)

    return memoria

def formatear_memoria_para_prompt(memoria: dict, nombre_usuario: str = "Usuario") -> str:
    if not memoria:
        return ""

    lineas = [
        f"--- ARCHIVO DE MEMORIA DEL USUARIO ({nombre_usuario}) ---",
        "ATENCIÓN IA: Los siguientes datos le pertenecen EXCLUSIVAMENTE a la persona con la que estás hablando. NO son tus datos. Tú eres la IA.",
        "---------------------------------"
    ]

    plantillas_estaticas = {
        "trabajo": "- El usuario trabaja de: {}",
        "edad": "- El usuario tiene: {} años",
        "cumpleanos": "- El cumpleaños del usuario es: {}",
        "ciudad": "- El usuario vive en: {}",
        "carrera": "- El usuario estudia la carrera de: {}",
        "deporte": "- El usuario practica este deporte: {}",
        "gustos": "- Al usuario le gusta: {}",
        "confesiones": "- El usuario te confesó que: {}",
        "secretos": "- El usuario te confió el secreto de que: {}",
        "relacion": "- El usuario siente que su relación contigo es: {}"
    }

    claves_en_orden = list(CLAVES_PRIORITARIAS) + [
        k for k in memoria.keys() if k not in CLAVES_PRIORITARIAS and k != "_orden_uso"
    ]

    for clave in claves_en_orden:
        valor = memoria.get(clave)
        if not valor:
            continue

        texto_valor = ", ".join(valor) if isinstance(valor, list) else str(valor)

        # Mapeo de Categorías Dinámicas (El "Favorito")
        if clave.startswith("favorito_"):
            categoria = clave.split("_", 1)[1]
            lineas.append(f"- Su {categoria} favorit@ es: {texto_valor}")
            continue

        # Mapeo de Mascotas
        if clave.startswith("mascota_"):
            tipo_animal = clave.split("_", 1)[1]
            lineas.append(f"- Mascota ({tipo_animal}) de {nombre_usuario}: Se llama {texto_valor}")
            continue

        # Respaldo para memorias viejas (por si ya tenías guardado 'color_favorito')
        if clave.endswith("_favorita") or clave.endswith("_favorito"):
            categoria = clave.rsplit("_", 1)[0]
            lineas.append(f"- Su {categoria} favorit@ es: {texto_valor}")
            continue

        # Mapeo estático y fallback
        if clave in plantillas_estaticas:
            lineas.append(plantillas_estaticas[clave].format(texto_valor))
        else:
            clave_limpia = clave.replace("_", " ").capitalize()
            lineas.append(f"- Dato sobre {nombre_usuario} ({clave_limpia}): {texto_valor}")

    lineas.append("---------------------------------")

    return "\n".join(lineas)