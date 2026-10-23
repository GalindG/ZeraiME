"""Cliente mínimo compatible con APIs tipo OpenAI (DeepSeek, OpenAI, Groq, etc.).

No agrega dependencias: usa ``requests``. Devuelve un objeto con atributo
``.content`` para ser intercambiable con los clientes de LangChain en
``services/ai_agent.py``. Además expone ``stream()`` (SSE) para pintar la
respuesta por fragmentos mientras se genera.
"""

import json as _json
import threading

import requests


class ErrorAPI(Exception):
    """Error de red o de la API remota."""


class RespuestaAPI:
    __slots__ = ("content",)

    def __init__(self, content: str):
        self.content = content


def convertir_mensajes(mensajes) -> list:
    """Convierte mensajes LangChain (System/Human/AI) al formato de la API."""
    salida = []
    for mensaje in (mensajes or []):
        contenido = getattr(mensaje, "content", "") or ""
        tipo = type(mensaje).__name__
        if "System" in tipo:
            rol = "system"
        elif tipo.startswith("AI"):
            rol = "assistant"
        else:
            rol = "user"
        salida.append({"role": rol, "content": contenido})
    if not salida:
        salida = [{"role": "user", "content": ""}]
    return salida


class ClienteAPIOnline:
    def __init__(self, api_key: str, base_url: str, modelo: str,
                 temperature: float = 0.7, max_tokens=None, stop=None,
                 timeout: float = 180.0):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "").strip().rstrip("/")
        self.modelo = modelo
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.stop = [s for s in (stop or []) if s][:4]
        self.timeout = timeout
        self._sesion = requests.Session()
        self._lock = threading.Lock()

    def _url(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def _cabeceras(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _cuerpo(self, mensajes, en_stream: bool = False) -> dict:
        cuerpo = {
            "model": self.modelo,
            "messages": convertir_mensajes(mensajes),
            "temperature": self.temperature,
            "stream": bool(en_stream),
        }
        if self.max_tokens:
            try:
                cuerpo["max_tokens"] = int(self.max_tokens)
            except (TypeError, ValueError):
                pass
        if self.stop:
            cuerpo["stop"] = self.stop
        return cuerpo

    def _error_http(self, respuesta) -> ErrorAPI:
        detalle = ""
        try:
            detalle = (respuesta.json().get("error") or {}).get("message", "")
        except Exception:
            try:
                detalle = (respuesta.text or "")[:200]
            except Exception:
                detalle = ""
        return ErrorAPI(
            f"La API respondió {respuesta.status_code}: {detalle}")

    def invoke(self, mensajes) -> RespuestaAPI:
        try:
            with self._lock:
                respuesta = self._sesion.post(
                    self._url(),
                    headers=self._cabeceras(),
                    json=self._cuerpo(mensajes, en_stream=False),
                    timeout=self.timeout,
                )
        except requests.RequestException as e:
            raise ErrorAPI(f"No se pudo conectar con la API: {e}") from e

        if respuesta.status_code >= 400:
            raise self._error_http(respuesta)

        try:
            datos = respuesta.json()
            contenido = datos["choices"][0]["message"]["content"] or ""
        except Exception as e:
            raise ErrorAPI(f"Respuesta de API inesperada: {e}") from e

        return RespuestaAPI(str(contenido))

    def stream(self, mensajes, on_token, debe_detenerse=None,
               on_reasoning=None) -> str:
        """Generación en streaming (SSE).

        Llama a ``on_token(fragmento)`` por cada trozo de texto mientras
        llega y devuelve el texto completo acumulado. Los errores de red o
        de la API lanzan ``ErrorAPI`` igual que en ``invoke``. Con
        ``debe_detenerse()`` activo corta el stream y devuelve lo acumulado.

        ``on_reasoning(fragmento)`` recibe la cadena de razonamiento del
        modelo (``delta.reasoning_content``, p. ej. DeepSeek) para mostrarla
        en vivo; no forma parte de la respuesta devuelta.
        """
        def _parar() -> bool:
            try:
                return bool(debe_detenerse()) if debe_detenerse else False
            except Exception:
                return False
        try:
            respuesta = self._sesion.post(
                self._url(),
                headers=self._cabeceras(),
                json=self._cuerpo(mensajes, en_stream=True),
                timeout=self.timeout,
                stream=True,
            )
        except requests.RequestException as e:
            raise ErrorAPI(f"No se pudo conectar con la API: {e}") from e

        try:
            if respuesta.status_code >= 400:
                raise self._error_http(respuesta)

            acumulado = []
            finish_reason = None
            for linea in respuesta.iter_lines(decode_unicode=True):
                if _parar():
                    print("[API-STREAM] Cortado por debe_detenerse/watchdog.")
                    break
                if not linea:
                    continue
                if isinstance(linea, bytes):
                    try:
                        linea = linea.decode("utf-8", "ignore")
                    except Exception:
                        continue
                linea = linea.strip()
                if not linea.startswith("data:"):
                    continue
                datos = linea[5:].strip()
                if datos == "[DONE]":
                    break
                try:
                    trozo = _json.loads(datos)
                    choice = ((trozo.get("choices") or [{}])[0])
                    if choice.get("finish_reason"):
                        finish_reason = choice["finish_reason"]
                    delta_obj = choice.get("delta") or {}
                    razon = delta_obj.get("reasoning_content") or ""
                    delta = delta_obj.get("content") or ""
                except Exception:
                    continue
                if razon and on_reasoning is not None:
                    try:
                        on_reasoning(razon)
                    except Exception:
                        pass
                if delta:
                    acumulado.append(delta)
                    try:
                        on_token(delta)
                    except Exception:
                        pass
            total = sum(len(x) for x in acumulado)
            print(f"[API-STREAM] finish_reason={finish_reason} "
                  f"chars={total}")
            return "".join(acumulado)
        finally:
            try:
                respuesta.close()
            except Exception:
                pass
