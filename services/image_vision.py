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

def imagen_data_url(ruta_imagen: str, tamano_maximo: int = 1536) -> str:
    return ("data:image/jpeg;base64,"
            + _codificar_imagen_base64(ruta_imagen, tamano_maximo))


def contenido_multimodal(texto: str, imagenes, max_imagenes: int = 4):
    partes = [{"type": "text", "text": str(texto or "")}]
    for ruta in list(imagenes or [])[:max_imagenes]:
        try:
            partes.append({
                "type": "image_url",
                "image_url": {"url": imagen_data_url(ruta)},
            })
        except Exception as exc:
            print(f"[VISION-API] no se pudo adjuntar {ruta}: "
                  f"{type(exc).__name__}")
    return partes if len(partes) > 1 else str(texto or "")


def modelo_visual():
    from model.runtime_settings import obtener_ajustes
    return obtener_ajustes().get("modelo_vision") or MODELO_VISION


def paleta_fondo():
    """Lee el fondo local cuando está disponible. Solo devuelve colores RGB."""
    from model.runtime_settings import obtener_ajustes
    if not obtener_ajustes().get("vision_local"):
        return []
    from pathlib import Path
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as clave:
                ruta = Path(winreg.QueryValueEx(clave, "WallPaper")[0])
        else:
            import subprocess
            from urllib.parse import urlparse, unquote
            uri = subprocess.check_output(
                ["gsettings", "get", "org.gnome.desktop.background", "picture-uri"],
                timeout=2, text=True, stderr=subprocess.DEVNULL).strip().strip("'")
            parsed = urlparse(uri)
            if parsed.scheme != "file" or parsed.netloc:
                return []
            ruta = Path(unquote(parsed.path))
        if str(ruta).startswith(("//", "\\\\")) or not ruta.is_file():
            return []
        with Image.open(ruta) as imagen:
            imagen.thumbnail((128, 128))
            colores = imagen.convert("RGB").quantize(8).convert("RGB").getcolors()
            return ["#%02x%02x%02x" % rgb for _, rgb in sorted(colores, reverse=True)[:6]]
    except (OSError, ValueError, Image.DecompressionBombError, TimeoutError):
        return []
    except Exception:
        return []


def guardar_resumen(ruta, texto):
    if not texto or not texto.strip():
        return texto
    from pathlib import Path
    import tempfile
    from services.run_context import actual
    from utils.atomic_store import escribir_json
    import hashlib
    try:
        origen = Path(ruta)
        huella = hashlib.sha256(origen.read_bytes()).hexdigest()
        carpeta = Path(tempfile.gettempdir()) / "ZeraiME" / "vision"
        carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        sesion = actual().session_id if actual() else ""
        clave = hashlib.sha256((sesion + huella).encode()).hexdigest()
        escribir_json(carpeta / (clave + ".json"), dict(sesion=sesion, sha256=huella,
                      imagen=origen.name, resumen=texto, fecha=time.time()))
    except OSError:
        pass
    return texto


def _forzar_descarga_modelo_vision():
    try:
        requests.post(
            _endpoint("generate"),
            json={"model": modelo_visual(), "keep_alive": 0},
            timeout=5,
        )
    except Exception:
        pass


def _modelo_vision_existe() -> bool:
    try:
        respuesta = requests.get(_endpoint("tags"), timeout=5)
        respuesta.raise_for_status()
        modelos = respuesta.json().get("models", [])
    except Exception:
        return False

    nombre_base = modelo_visual().split(":")[0]
    return any(m.get("name", "").split(":")[0] == nombre_base for m in modelos)


def _descargar_modelo_vision(callback_progreso=None) -> None:
    payload = {"model": modelo_visual(), "stream": True}
    ultimo_porcentaje_impreso = -1

    with requests.post(_endpoint("pull"), json=payload, stream=True,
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
                print(f"[VISION] Descargando '{modelo_visual()}': {estado}"
                      f"{f' ({porcentaje}%)' if porcentaje is not None else ''}")

            if callback_progreso:
                try:
                    callback_progreso(porcentaje, estado)
                except Exception:
                    pass


def _asegurar_modelo_vision_descargado(callback_progreso=None) -> None:
    if _modelo_vision_existe():
        return

    print(f"[SISTEMA] El modelo de vision '{modelo_visual()}' no esta descargado. "
          f"Descargando (puede tardar varios minutos la primera vez)...")
    if callback_progreso:
        try:
            callback_progreso(None, f"Descargando modelo de vision '{modelo_visual()}'...")
        except Exception:
            pass

    _descargar_modelo_vision(callback_progreso=callback_progreso)
    print(f"[SISTEMA] Modelo de vision '{modelo_visual()}' listo.")

OLLAMA_PS_URL = "http://localhost:11434/api/ps"
TIMEOUT_ESPERA_VRAM_SEGUNDOS = 15.0
INTERVALO_POLL_VRAM_SEGUNDOS = 0.5


def _modelos_cargados_ajenos_a_vision() -> list:
    respuesta_ps = requests.get(_endpoint("ps"), timeout=5)
    respuesta_ps.raise_for_status()
    cargados = respuesta_ps.json().get("models", [])
    from model.constantes import MODELO_CHAT, MODELO_CODIGO
    managed = {MODELO_CHAT.split(':')[0], MODELO_CODIGO.split(':')[0]}
    return [m['name'] for m in cargados if m.get('name', '').split(':')[0] in managed]


def _liberar_modelos_texto():
    try:
        respuesta = requests.get(_endpoint("tags"), timeout=5)
        respuesta.raise_for_status()

        ajenos = _modelos_cargados_ajenos_a_vision()
        if not ajenos:
            return

        from services.run_context import comprobar
        for nombre in ajenos:
            comprobar()
            requests.post(_endpoint('generate'), json={"model": nombre, "keep_alive": 0}, timeout=2)

        inicio = time.monotonic()
        while time.monotonic() - inicio < TIMEOUT_ESPERA_VRAM_SEGUNDOS:
            comprobar()
            time.sleep(min(0.1, INTERVALO_POLL_VRAM_SEGUNDOS))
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
    from langchain_ollama import ChatOllama
    from langchain_core.messages import HumanMessage
    from services.ai_agent import _generacion_lock
    from services.local_model import ClienteLocal
    from services.run_context import comprobar
    from model.runtime_settings import obtener_ajustes
    from model.constantes import MODELO_CHAT
    start = time.monotonic()
    while not _generacion_lock.acquire(timeout=0.05):
        comprobar()
        if time.monotonic() - start > TIMEOUT_SEGUNDOS:
            raise TimeoutError('Tiempo de espera del modelo visual agotado')
    stream = None
    try:
        comprobar()
        _liberar_modelos_texto()
        comprobar()
        imagen_b64 = _codificar_imagen_base64(ruta_imagen, tamano_maximo)
        settings = obtener_ajustes()
        kwargs = dict(model=modelo_visual(), base_url=settings.get("url_vision") or settings['ollama_url'],
            num_ctx=1024, num_predict=300, keep_alive=0, temperature=0,
            num_gpu=0 if settings['solo_cpu'] else None,
            client_kwargs={'timeout': TIMEOUT_SEGUNDOS})
        local = ClienteLocal(ChatOllama(**kwargs), ChatOllama, kwargs, MODELO_CHAT)
        stream = local.stream([HumanMessage(content=[{'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + imagen_b64}}])])
        parts = []
        for chunk in stream:
            comprobar()
            if time.monotonic() - start > TIMEOUT_SEGUNDOS:
                raise TimeoutError('El análisis visual superó el tiempo límite')
            content = getattr(chunk, 'content', '')
            if content:
                parts.append(content)
        texto = ''.join(parts).strip()
        if not texto:
            raise ValueError('El modelo visual no devolvió descripción')
        return texto
    finally:
        if stream is not None:
            stream.close()
        _generacion_lock.release()



def _perfil_vision_en_uso():
    from model.config_manager import cargar_configuracion
    from model.provider_config import perfil_vision_api
    config = cargar_configuracion()
    modo = config.get("_interaccion")
    roles = ("codigo",) if modo in ("simple", "constructor") else (
        ("chat",) if modo == "chat" else ("chat", "codigo"))
    for rol in roles:
        if config.get("modo_api_" + rol) and (perfil := perfil_vision_api(rol)):
            return perfil
    return None


def _api_vision_activa():
    return _perfil_vision_en_uso() is not None



def _descripcion_via_api(ruta_imagen, prompt=PROMPT_DESCRIPCION, tamano_maximo=TAMANO_MAXIMO_IMAGEN, max_tokens=400,
                         perfil=None):
    from services.api_client import ClienteAPIOnline
    from services.continuation import completar_generacion
    cfg = perfil if perfil is not None else _perfil_vision_en_uso()
    if not cfg:
        return ''
    image = _codificar_imagen_base64(ruta_imagen, tamano_maximo)
    client = ClienteAPIOnline(cfg.get('api_key', ''), cfg['base_url'], cfg.get('modelo_vision') or cfg['modelo_chat'],
        max_tokens=max_tokens, timeout=cfg.get('timeout', 90), parametros=cfg.get('parametros'), token_param=cfg.get('token_param', 'max_tokens'))
    try:
        from services.run_context import cancelado
        mensajes = [{'role': 'user', 'content': [{'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + image}}]}]
        parametros = {}
        def generar(historial):
            return client.stream(historial, None, debe_detenerse=cancelado, parametros_peticion=parametros)

        resultado = completar_generacion(generar, mensajes, cancelado,
            al_reintentar=lambda parcial: parametros.update(client.ajustes_continuacion(parcial)),
            parcial_como_asistente=False)
        if resultado.incompleto:
            raise ValueError(resultado.error or 'El análisis visual quedó interrumpido.')
        return resultado.content
    except Exception as exc:
        if perfil is not None:
            raise
        print('[VISION-API] análisis no disponible:', type(exc).__name__)
        return '' 


def preparar_vision(rol, api):
    """Resuelve la capacidad antes de enviar datos o de cargar un modelo local."""
    from model.provider_config import perfil_vision_api
    from model.runtime_settings import obtener_ajustes
    if api:
        perfil = perfil_vision_api(rol)
        if perfil:
            return perfil
        raise ValueError("El modelo API seleccionado requiere un perfil con imágenes habilitadas en Configuración API.")
    if not obtener_ajustes()["vision_local"]:
        raise ValueError("La visión local está desactivada en Recursos del agente.")
    if not _modelo_vision_existe():
        raise ValueError("El modelo de visión local configurado no está instalado.")
    return None


def analizar_imagen_elegida(ruta, pregunta, perfil):
    prompt = pregunta.strip() or "Describe en español lo que se ve en la imagen."
    if perfil is not None:
        texto = _descripcion_via_api(ruta, prompt=prompt, tamano_maximo=1536,
                                     max_tokens=min(800, perfil.get("max_tokens", 800)), perfil=perfil)
    else:
        texto = analizar_imagen(ruta, prompt=prompt, tamano_maximo=TAMANO_MAXIMO_IMAGEN)
    if not texto.strip():
        raise ValueError("El modelo de visión no devolvió una respuesta.")
    return guardar_resumen(ruta, texto)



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
            return guardar_resumen(ruta_imagen, texto)
        # En Modo API no bloquear la verificación con 400s de Ollama local.
        return ""
    try:
        from model.runtime_settings import obtener_ajustes
        if not obtener_ajustes()['vision_local'] or not _modelo_vision_existe():
            return ''
        return guardar_resumen(ruta_imagen, analizar_imagen(
            ruta_imagen, prompt=pregunta, tamano_maximo=tamano_maximo))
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
            from model.runtime_settings import obtener_ajustes
            if not obtener_ajustes()['vision_local'] or not _modelo_vision_existe():
                return '**[Análisis visual no disponible: configura un proveedor con visión o activa un modelo local ya descargado en Recursos del agente.]**' 
        except Exception as e:
            return (
                f"**[No se pudo analizar la imagen: el modelo de vision '{modelo_visual()}' no "
                f"estaba descargado y la descarga automatica fallo (revisa tu conexion a "
                f"internet). Tambien puedes correr 'ollama pull {modelo_visual()}' manualmente. "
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

def _endpoint(name):
    from model.runtime_settings import obtener_ajustes
    cfg = obtener_ajustes()
    return (cfg.get("url_vision") or cfg['ollama_url']).rstrip("/") + '/api/' + name
