import base64
import io
import json
import time
import requests
from PIL import Image

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
OLLAMA_PULL_URL = "http://localhost:11434/api/pull"

MODELO_VISION = "aha2025/llama-joycaption-beta-one-hf-llava:Q4_K_M"

KEEP_ALIVE_VISION = 0

TIMEOUT_SEGUNDOS = 400.0

TIMEOUT_DESCARGA_SEGUNDOS = (10, 1800)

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
    with Image.open(ruta_imagen) as img:
        img.thumbnail((TAMANO_MAXIMO_IMAGEN, TAMANO_MAXIMO_IMAGEN))
        buffer = io.BytesIO()
        img.convert("RGB").save(buffer, format="JPEG", quality=CALIDAD_JPEG)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

def _forzar_descarga_modelo_vision():
    try:
        requests.post(
            OLLAMA_URL,
            json={"model": MODELO_VISION, "keep_alive": 0},
            timeout=5,
        )
    except Exception:
        pass


def _modelo_vision_existe() -> bool:
    try:
        respuesta = requests.get(OLLAMA_TAGS_URL, timeout=5)
        respuesta.raise_for_status()
        modelos = respuesta.json().get("models", [])
    except Exception:
        return True

    nombre_base = MODELO_VISION.split(":")[0]
    return any(m.get("name", "").split(":")[0] == nombre_base for m in modelos)


def _descargar_modelo_vision(callback_progreso=None) -> None:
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

OLLAMA_PS_URL = "http://localhost:11434/api/ps"
TIMEOUT_ESPERA_VRAM_SEGUNDOS = 15.0
INTERVALO_POLL_VRAM_SEGUNDOS = 0.5


def _modelos_cargados_ajenos_a_vision() -> list:
    respuesta_ps = requests.get(OLLAMA_PS_URL, timeout=5)
    respuesta_ps.raise_for_status()
    cargados = respuesta_ps.json().get("models", [])
    nombre_base_vision = MODELO_VISION.split(":")[0]
    return [
        m.get("name", "") for m in cargados
        if m.get("name", "") and m.get("name", "").split(":")[0] != nombre_base_vision
    ]


def _liberar_modelos_texto():
    try:
        respuesta = requests.get(OLLAMA_TAGS_URL, timeout=5)
        respuesta.raise_for_status()

        ajenos = _modelos_cargados_ajenos_a_vision()
        if not ajenos:
            return

        for nombre in ajenos:
            requests.post(OLLAMA_URL, json={"model": nombre, "keep_alive": 0}, timeout=5)

        inicio = time.monotonic()
        while time.monotonic() - inicio < TIMEOUT_ESPERA_VRAM_SEGUNDOS:
            time.sleep(INTERVALO_POLL_VRAM_SEGUNDOS)
            try:
                if not _modelos_cargados_ajenos_a_vision():
                    return
            except Exception:
                return
        print(f"[VISION] Aviso: tras {TIMEOUT_ESPERA_VRAM_SEGUNDOS}s los modelos de texto "
              f"seguian sin liberarse por completo; se intentara cargar vision de todos modos.")
    except Exception:
        pass

def analizar_imagen(ruta_imagen: str) -> str:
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
    try:
        respuesta.raise_for_status()
    except requests.exceptions.HTTPError as e:
        detalle_servidor = ""
        try:
            detalle_servidor = respuesta.text[:800]
        except Exception:
            pass
        raise RuntimeError(
            f"{e} | Respuesta cruda de Ollama: {detalle_servidor}"
        ) from e
    datos = respuesta.json()

    texto = (datos.get("response") or "").strip()
    print(f"\n[DEBUG VISION RAW]: {texto}\n")
    if not texto:
        raise ValueError("El modelo de vision no devolvio ninguna descripcion.")
    return texto


def generar_descripcion_visual(ruta_imagen: str, callback_progreso=None) -> str:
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