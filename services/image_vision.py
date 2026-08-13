"""
image_vision.py

Modulo de vision REAL para Zerai, usando un modelo VLM (vision-language
model) servido localmente por Ollama (ej. moondream, qwen2.5vl, llava).

A diferencia de la version anterior (que solo media color/brillo por zonas
con Pillow y trataba de adivinar el contenido a partir de eso), este modulo
le manda la imagen de verdad a un modelo con capacidades de vision y usa
la descripcion que ESE modelo genera.

Se mantiene el mismo patron de dos etapas que ya usa el resto de Zerai
(clima, busqueda web): un dato "verificado" (aqui, la descripcion real de
la imagen) se le pasa a Gemma como contexto para que reaccione con su
personalidad, en vez de dejar que Gemma alucine que es lo que hay en la foto.

Requisitos:
    1. Ollama corriendo localmente (igual que el resto de Zerai).
    2. Nada mas -- si el modelo de vision (MODELO_VISION) todavia no esta
       descargado, este modulo lo descarga solo la primera vez que se usa
       (igual que Zerai ya hace con el modelo de voz o con Piston/Docker).
       Esa primera descarga SI necesita internet; despues de eso, todo
       vuelve a ser 100% local.

Uso basico (igual que antes, no cambia la interfaz):
    from controller.image_vision import generar_descripcion_visual

    descripcion = generar_descripcion_visual("C:/fotos/foto.jpg")
    mensaje_final = f"{instruccion_del_usuario}\n\n{descripcion}"
    respuesta = invocar_ia(mensaje_final)

Si la interfaz quiere mostrar progreso de la descarga (ej. con
DialogoCarga, igual que voice_model_downloader.py), se le puede pasar un
callback_progreso(porcentaje, mensaje):

    descripcion = generar_descripcion_visual(ruta, callback_progreso=dialogo.actualizar_progreso)
"""

import base64
import io
import json
import requests
from PIL import Image

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
OLLAMA_PULL_URL = "http://localhost:11434/api/pull"

MODELO_VISION = "aha2025/llama-joycaption-beta-one-hf-llava:Q4_K_M"

KEEP_ALIVE_VISION = 0

TIMEOUT_SEGUNDOS = 400.0

# La descarga del modelo de vision puede pesar varios GB -- necesita un
# timeout mucho mas generoso que una consulta normal. Es (timeout de
# conexion, timeout de lectura): 10s para conectar, 30 min tope para que
# termine de bajar sin cortarse a medias si la conexion es lenta.
TIMEOUT_DESCARGA_SEGUNDOS = (10, 1800)

# Prompt neutral: le pedimos una descripcion objetiva, sin darle ninguna
# heuristica rara que lo empuje a fijarse en algo en particular. Que
# describa lo que realmente hay, nada mas.
PROMPT_DESCRIPCION = (
    "Write a straightforward caption for this image. Begin with the "
    "subject and medium. Include the composition, style, colors, and "
    "content. Be direct and honest about what is depicted, including "
    "nudity or anatomy, without hedging or omitting details. Keep it to "
    "2-3 sentences."
)
TAMANO_MAXIMO_IMAGEN = 768
CALIDAD_JPEG = 90


def _codificar_imagen_base64(ruta_imagen: str) -> str:
    """Abre la imagen, la reduce (solo si excede TAMANO_MAXIMO_IMAGEN -- si
    ya es mas chica se deja intacta) y la devuelve codificada en base64
    lista para mandar a Ollama. Esto reduce el trabajo del encoder visual
    en imagenes grandes (fotos de camara/celular sin redimensionar), que
    es donde mas se nota la lentitud en hardware limitado."""
    with Image.open(ruta_imagen) as img:
        img.thumbnail((TAMANO_MAXIMO_IMAGEN, TAMANO_MAXIMO_IMAGEN))
        buffer = io.BytesIO()
        img.convert("RGB").save(buffer, format="JPEG", quality=CALIDAD_JPEG)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

def _forzar_descarga_modelo_vision():
    """Respaldo defensivo: manda un keep_alive=0 sin prompt (mismo patron
    que liberar_vram() en ia_manager.py) para forzar la descarga del modelo
    de vision de la RAM/VRAM. El keep_alive=0 que ya va DENTRO del payload
    de analizar_imagen() deberia bastar por si solo, pero esto es un
    segundo intento por si esa llamada nunca llego a completarse del todo
    (ej. por timeout del lado del cliente) -- asi la RAM queda libre pase
    lo que pase, sin depender de un solo request."""
    try:
        requests.post(
            OLLAMA_URL,
            json={"model": MODELO_VISION, "keep_alive": 0},
            timeout=5,
        )
    except Exception:
        pass


def _modelo_vision_existe() -> bool:
    """Consulta a Ollama que modelos tiene descargados localmente (mismo
    endpoint que usa `ollama list`) y revisa si MODELO_VISION ya esta ahi.
    Ollama lista los modelos con su tag (ej. 'moondream:latest'), asi que
    comparamos solo por el nombre base para no fallar si MODELO_VISION no
    trae tag explicito.

    Si no se puede ni preguntar (Ollama caido, etc.) devolvemos True para
    no disparar una descarga a ciegas -- el error real y mas claro va a
    salir de todos modos en el intento de analizar_imagen() de abajo."""
    try:
        respuesta = requests.get(OLLAMA_TAGS_URL, timeout=5)
        respuesta.raise_for_status()
        modelos = respuesta.json().get("models", [])
    except Exception:
        return True

    nombre_base = MODELO_VISION.split(":")[0]
    return any(m.get("name", "").split(":")[0] == nombre_base for m in modelos)


def _descargar_modelo_vision(callback_progreso=None) -> None:
    """Descarga MODELO_VISION via `ollama pull` (streaming), reportando
    avance por consola y, opcionalmente, a callback_progreso(porcentaje,
    mensaje) -- mismo patron que descargar_modelo_voz() en
    voice_model_downloader.py, para poder engancharlo a un DialogoCarga.

    Lanza excepcion si la descarga falla (sin internet, Ollama caido,
    nombre de modelo invalido, etc.); quien llame decide que hacer."""
    payload = {"model": MODELO_VISION, "stream": True}
    ultimo_porcentaje_impreso = -1

    with requests.post(OLLAMA_PULL_URL, json=payload, stream=True,
                       timeout=TIMEOUT_DESCARGA_SEGUNDOS) as respuesta:
        respuesta.raise_for_status()
        for linea in respuesta.iter_lines():
            if not linea:
                continue
            try:
                datos = json.loads(linea)
            except json.JSONDecodeError:
                continue

            if "error" in datos:
                raise RuntimeError(datos["error"])

            estado = datos.get("status", "")
            completado = datos.get("completed")
            total = datos.get("total")
            porcentaje = round((completado / total) * 100) if completado and total else None

            if porcentaje != ultimo_porcentaje_impreso:
                ultimo_porcentaje_impreso = porcentaje
                print(f"[VISION] Descargando '{MODELO_VISION}': {estado}"
                      f"{f' ({porcentaje}%)' if porcentaje is not None else ''}")

            if callback_progreso:
                try:
                    callback_progreso(porcentaje, estado)
                except Exception:
                    pass


def _asegurar_modelo_vision_descargado(callback_progreso=None) -> None:
    """Se fija si MODELO_VISION ya esta en disco; si no, lo descarga antes
    de seguir. No hace nada si ya esta -- en el uso normal del dia a dia
    esto es solo una consulta rapida a /api/tags, no descarga nada."""
    if _modelo_vision_existe():
        return

    print(f"[SISTEMA] El modelo de vision '{MODELO_VISION}' no esta descargado. "
          f"Descargando (puede tardar varios minutos la primera vez)...")
    if callback_progreso:
        try:
            callback_progreso(None, f"Descargando modelo de vision '{MODELO_VISION}'...")
        except Exception:
            pass

    _descargar_modelo_vision(callback_progreso=callback_progreso)
    print(f"[SISTEMA] Modelo de vision '{MODELO_VISION}' listo.")

def _liberar_modelos_texto():
    """Antes de analizar una imagen, nos aseguramos de que no haya otro
    modelo (Gemma, Qwen) ocupando RAM al mismo tiempo que el de vision."""
    try:
        respuesta = requests.get(OLLAMA_TAGS_URL, timeout=5)
        respuesta.raise_for_status()
        # /api/ps te dice que esta CARGADO ahora mismo, no todo lo instalado
        respuesta_ps = requests.get("http://localhost:11434/api/ps", timeout=5)
        cargados = respuesta_ps.json().get("models", [])
        for m in cargados:
            nombre = m.get("name", "")
            if nombre and nombre.split(":")[0] != MODELO_VISION.split(":")[0]:
                requests.post(OLLAMA_URL, json={"model": nombre, "keep_alive": 0}, timeout=5)
    except Exception:
        pass

def analizar_imagen(ruta_imagen: str) -> str:
    """
    Manda la imagen al modelo de vision de Ollama (via /api/generate, mismo
    endpoint que ya usas en liberar_vram()) y devuelve la descripcion
    generada por el modelo, tal cual.

    Lanza excepcion si Ollama no responde, el modelo no esta descargado, o
    el archivo no se puede leer -- generar_descripcion_visual() las atrapa
    y arma un mensaje de error legible.
    """
    _liberar_modelos_texto()
    imagen_b64 = _codificar_imagen_base64(ruta_imagen)

    payload = {
        "model": MODELO_VISION,
        "prompt": PROMPT_DESCRIPCION,
        "images": [imagen_b64],
        "stream": False,
        "keep_alive": KEEP_ALIVE_VISION,
        "options": {
            "num_ctx": 512,
            "num_predict": 150,
        },
    }

    respuesta = requests.post(OLLAMA_URL, json=payload, timeout=TIMEOUT_SEGUNDOS)
    respuesta.raise_for_status()
    datos = respuesta.json()

    texto = (datos.get("response") or "").strip()
    print(f"\n[DEBUG VISION RAW]: {texto}\n")
    if not texto:
        raise ValueError("El modelo de vision no devolvio ninguna descripcion.")
    return texto


def generar_descripcion_visual(ruta_imagen: str, callback_progreso=None) -> str:
    """
    Funcion principal a usar desde la interfaz. Devuelve el texto entre
    asteriscos que se le pasa a la IA conversacional como su "percepcion"
    de la imagen -- ahora basada en una lectura REAL del contenido.

    Si MODELO_VISION todavia no esta descargado, lo descarga solo antes de
    analizar (ver _asegurar_modelo_vision_descargado). callback_progreso es
    opcional y solo se usa mientras dura esa descarga.
    """
    try:
        _asegurar_modelo_vision_descargado(callback_progreso)
    except Exception as e:
        return (
            f"**[No se pudo analizar la imagen: el modelo de vision '{MODELO_VISION}' no "
            f"estaba descargado y la descarga automatica fallo (revisa tu conexion a "
            f"internet). Tambien puedes correr 'ollama pull {MODELO_VISION}' manualmente. "
            f"(Detalle: {e})]**"
        )

    try:
        descripcion = analizar_imagen(ruta_imagen)
    except requests.exceptions.ConnectionError:
        return (
            "**[No se pudo analizar la imagen: Ollama no esta corriendo o no "
            "responde en localhost:11434.]**"
        )
    except Exception as e:
        return f"**[No se pudo analizar la imagen: {e}]**"
    finally:
        # Pase lo que pase (exito, error, timeout), nos aseguramos de que
        # el modelo de vision no se quede residente en memoria.
        _forzar_descarga_modelo_vision()

    return (
        "**[LECTURA VISUAL REAL - el usuario compartio una imagen. Esta es la "
        "descripcion objetiva de lo que contiene, generada por un modelo con "
        "capacidades de vision de verdad (no una heuristica de color). Usala "
        "junto con lo que el usuario te diga sobre la imagen para reaccionar "
        "con naturalidad y en base a tu personalidad, sin inventar detalles "
        f"que esta descripcion no respalde. Descripcion: {descripcion}]**"
    )


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python image_vision.py <ruta_de_imagen>")
    else:
        print(generar_descripcion_visual(sys.argv[1]))