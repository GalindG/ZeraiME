"""Cliente mínimo compatible con APIs tipo OpenAI (DeepSeek, OpenAI, Groq, etc.).

No agrega dependencias: usa ``requests``. Devuelve un objeto con atributo
``.content`` para ser intercambiable con los clientes de LangChain en
``services/ai_agent.py``.
"""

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
                 timeout: float = 60.0):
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

    def invoke(self, mensajes) -> RespuestaAPI:
        cuerpo = {
            "model": self.modelo,
            "messages": convertir_mensajes(mensajes),
            "temperature": self.temperature,
            "stream": False,
        }
        if self.max_tokens:
            try:
                cuerpo["max_tokens"] = int(self.max_tokens)
            except (TypeError, ValueError):
                pass
        if self.stop:
            cuerpo["stop"] = self.stop

        try:
            with self._lock:
                respuesta = self._sesion.post(
                    self._url(),
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=cuerpo,
                    timeout=self.timeout,
                )
        except requests.RequestException as e:
            raise ErrorAPI(f"No se pudo conectar con la API: {e}") from e

        if respuesta.status_code >= 400:
            detalle = ""
            try:
                detalle = (respuesta.json().get("error") or {}).get("message", "")
            except Exception:
                detalle = (respuesta.text or "")[:200]
            raise ErrorAPI(f"La API respondió {respuesta.status_code}: {detalle}")

        try:
            datos = respuesta.json()
            contenido = datos["choices"][0]["message"]["content"] or ""
        except Exception as e:
            raise ErrorAPI(f"Respuesta de API inesperada: {e}") from e

        return RespuestaAPI(str(contenido))
