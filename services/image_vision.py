import base64
import io
import json
import os
import time
import requests
from PIL import Image

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
OLLAMA_PULL_URL = "http://localhost:11434/api/pull"

MODELO_VISION = "aha2025/llama-joycaption-beta-one-hf-llava:Q4_K_M"

KEEP_ALIVE_VISION = 0

TIMEOUT_SEGUNDOS = 90.0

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

# Análisis de una imagen de REFERENCIA para usarla como guía de arte al construir.
PROMPT_ARTE = (
    "Eres un director de arte. Analiza esta imagen de referencia y describe, "
    "en español y de forma CONCRETA y reutilizable para implementarla en "
    "código:\n"
    "- Estilo (p. ej. anime cel-shaded, cyberpunk neón, low-poly, pintado).\n"
    "- Paleta: 3-6 colores con su HEX aproximado.\n"
    "- Composición y encuadre (qué hay, dónde, proporciones/silueta).\n"
    "- Formas y contornos (redondeados, angulosos, nivel de detalle).\n"
    "- Iluminación y sombreado (dirección, dureza, sombras, brillos).\n"
    "- Atmósfera/post-proceso (fog, bloom, partículas, tinte).\n"
    "Sé específico: quiero poder reproducir ESTE look. No inventes detalles "
    "que no se vean."
)


def _codificar_imagen_base64(ruta_imagen: str,
                             tamano_maximo: int = TAMANO_MAXIMO_IMAGEN) -> str:
    with Image.open(ruta_imagen) as img:
        img.thumbnail((tamano_maximo, tamano_maximo))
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

def analizar_imagen(ruta_imagen: str,
                    prompt: str = PROMPT_DESCRIPCION,
                    tamano_maximo: int = TAMANO_MAXIMO_IMAGEN) -> str:
    _liberar_modelos_texto()
    imagen_b64 = _codificar_imagen_base64(ruta_imagen, tamano_maximo)

    payload = {
        "model": MODELO_VISION,
        "prompt": prompt,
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


def _api_vision_activa() -> bool:
    """True si ALGÚN modo API (chat o código) está activo con key: se prefiere
    enviar la imagen REAL a la API (visión OpenAI-compatible) antes que el
    modelo local de visión."""
    try:
        from model.config_manager import cargar_configuracion
        from model.constantes import obtener_config_api, api_key_configurada
        config = cargar_configuracion()
        if not (config.get("modo_api_chat", False)
                or config.get("modo_api_codigo", False)):
            return False
        api = obtener_config_api()
        return bool(api_key_configurada(api.get("api_key", "")))
    except Exception:
        return False


def _descripcion_via_api(ruta_imagen: str,
                         prompt: str = PROMPT_DESCRIPCION,
                         tamano_maximo: int = TAMANO_MAXIMO_IMAGEN,
                         max_tokens: int = 400) -> str:
    """Envía la imagen real (base64) a la API configurada con formato de
    visión OpenAI-compatible. Devuelve "" si la API no acepta imágenes
    (p. ej. DeepSeek es solo texto) o falla → el llamador usa el modelo local.
    """
    try:
        from model.config_manager import cargar_configuracion
        from model.constantes import obtener_config_api
        config = cargar_configuracion()
        api = obtener_config_api()
        base = (api.get("base_url") or "").rstrip("/")
        clave = api.get("api_key") or ""
        modelo = (api.get("modelo_chat") if config.get("modo_api_chat")
                  else api.get("modelo_codigo")) or api.get("modelo_chat") or ""
        if not base or not clave or not modelo:
            return ""
        imagen_b64 = _codificar_imagen_base64(ruta_imagen, tamano_maximo)
        ext = os.path.splitext(ruta_imagen)[1].lower().lstrip(".")
        mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif",
                "webp": "webp", "bmp": "bmp"}.get(ext, "png")
        payload = {
            "model": modelo,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {
                        "url": f"data:image/{mime};base64,{imagen_b64}"}},
                ],
            }],
            "max_tokens": max_tokens,
            "stream": False,
        }
        resp = requests.post(
            base + "/chat/completions",
            headers={"Authorization": f"Bearer {clave}",
                     "Content-Type": "application/json"},
            json=payload, timeout=90)
        if resp.status_code >= 400:
            print(f"[VISION-API] Rechazada ({resp.status_code}): "
                  f"{resp.text[:200]} → se usará el modelo de visión local")
            return ""
        datos = resp.json()
        texto = str(((datos.get("choices") or [{}])[0]
                     .get("message", {}).get("content") or "")).strip()
        if texto:
            print(f"[VISION-API] Descripción obtenida vía API "
                  f"({len(texto)} chars)")
        return texto
    except Exception as e:
        print(f"[VISION-API] Falló ({e}); se usará el modelo local")
        return ""


def analizar_con_pregunta(ruta_imagen: str, pregunta: str,
                          callback_progreso=None,
                          tamano_maximo: int = TAMANO_MAXIMO_IMAGEN) -> str:
    """Analiza una imagen respondiendo una PREGUNTA concreta (capturas de
    verificación). API primero si algún modo API está activo (visión real);
    modelo local de visión como respaldo. Devuelve "" si no hay visión."""
    pregunta = (pregunta or "").strip() or PROMPT_DESCRIPCION
    if _api_vision_activa():
        if callback_progreso:
            callback_progreso(None, "Analizando captura con la API...")
        texto = _descripcion_via_api(ruta_imagen, prompt=pregunta,
                                     tamano_maximo=tamano_maximo,
                                     max_tokens=800)
        if texto:
            return texto
        # En Modo API no bloquear la verificación con 400s de Ollama local.
        return ""
    try:
        _asegurar_modelo_vision_descargado(callback_progreso)
        return analizar_imagen(ruta_imagen, prompt=pregunta,
                               tamano_maximo=tamano_maximo)
    except Exception as e:
        print(f"[VISION] análisis local no disponible: {e}")
        return ""


def generar_descripcion_visual(ruta_imagen: str, callback_progreso=None,
                               prompt: str = None) -> str:
    descripcion = ""

    # 1) Modo API activo: la imagen REAL viaja a la API (si soporta visión).
    if _api_vision_activa():
        if callback_progreso:
            callback_progreso(None, "Analizando imagen con la API...")
        descripcion = _descripcion_via_api(ruta_imagen,
                                           prompt=prompt or PROMPT_DESCRIPCION)

    # 2) Fallback local (Ollama joycaption) — también cuando la API es solo
    #    texto (DeepSeek) o rechaza la imagen.
    if not descripcion:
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
            descripcion = analizar_imagen(ruta_imagen,
                                          prompt=prompt or PROMPT_DESCRIPCION)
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