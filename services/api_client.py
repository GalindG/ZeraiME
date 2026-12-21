"""Chat Completions compatible: metadatos, SSE, tools y cancelación por petición."""
from __future__ import annotations

import json
import queue
import threading
from urllib.parse import urlsplit

import requests

from services.generation import ResultadoGeneracion

RespuestaAPI = ResultadoGeneracion


def es_deepseek_flash(base_url, modelo):
    return (urlsplit(base_url).hostname == "api.deepseek.com" and modelo == "deepseek-flash")


class ErrorAPI(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code
        self.reintentable = status_code is None or status_code == 429 or status_code >= 500


class PresupuestoAgotado(ErrorAPI):
    """Límite elegido en el perfil, independiente de la cuota del proveedor."""


class ErrorContexto(ErrorAPI):
    """La entrada superó la ventana del proveedor; requiere compactar."""
    def __init__(self, message, status_code=400):
        super().__init__(message, status_code)
        self.reintentable = True


def convertir_mensajes(mensajes):
    salida = []
    for mensaje in mensajes or []:
        if isinstance(mensaje, dict):
            salida.append({k: v for k, v in mensaje.items() if k in {
                "role", "content", "tool_calls", "tool_call_id", "name", "reasoning_content"}})
            continue
        tipo = type(mensaje).__name__
        rol = "system" if "System" in tipo else "assistant" if tipo.startswith("AI") else "tool" if tipo.startswith("Tool") else "user"
        item = {"role": rol, "content": getattr(mensaje, "content", "") or ""}
        if rol == "tool":
            item["tool_call_id"] = mensaje.tool_call_id
        item.update({k: v for k, v in (getattr(mensaje, "additional_kwargs", {}) or {}).items()
                     if k in {"tool_calls", "reasoning_content"}})
        salida.append(item)
    return salida or [{"role": "user", "content": ""}]


class ClienteAPIOnline:
    def __init__(self, api_key, base_url, modelo, temperature=0.7,
                 max_tokens=None, stop=None, timeout=180.0, tools=None,
                 parametros=None, token_param="max_tokens", context_window=32768,
                 rol="chat", tools_mode="auto"):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "").strip().rstrip("/")
        self.modelo, self.temperature = modelo, temperature
        self.max_tokens, self.stop = max_tokens, [s for s in stop or [] if s][:4]
        self.timeout, self.tools = timeout, tools or []
        self.parametros = dict(parametros or {})
        self.token_param = token_param
        self.context_window, self.rol, self.tools_mode = context_window, rol, tools_mode
        self._sesion = requests.Session()

    def _url(self):
        return self.base_url if self.base_url.endswith("/chat/completions") else self.base_url + "/chat/completions"

    def _cabeceras(self):
        headers = {"Content-Type": "application/json"}
        if self.api_key and "(pon tu api" not in self.api_key.lower():
            headers["Authorization"] = "Bearer " + self.api_key
        return headers

    def ajustes_continuacion(self, resultado):
        """Reserva la salida del reintento para texto o herramientas en DeepSeek."""
        if (resultado.finish_reason == "length"
                and urlsplit(self.base_url).hostname == "api.deepseek.com"
                and self.modelo in {"deepseek-flash", "deepseek-v4-pro"}):
            return {"thinking": {"type": "disabled"}}
        return {}

    def _cuerpo(self, mensajes, en_stream=False, parametros_peticion=None):
        body = {"model": self.modelo, "messages": convertir_mensajes(mensajes),
                "stream": bool(en_stream)}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens:
            body[self.token_param] = int(self.max_tokens)
        if self.stop:
            body["stop"] = self.stop
        if self.tools:
            body["tools"] = self.tools
        body.update({k: v for k, v in self.parametros.items() if k not in {
            "model", "messages", "stream", "tools"}})
        body.update(parametros_peticion or {})
        if es_deepseek_flash(self.base_url, self.modelo):
            if body.get("reasoning_effort") != "none":
                body.setdefault("thinking", {"type": "enabled"})
                if isinstance(body["thinking"], dict) and body["thinking"].get("type") == "enabled":
                    body.setdefault("reasoning_effort", "high")
        thinking = body.get("thinking")
        tipo_thinking = thinking.get("type") if isinstance(thinking, dict) else None
        sin_pensamiento = tipo_thinking == "disabled" or (
            tipo_thinking is None and body.get("reasoning_effort") == "none")
        deepseek = urlsplit(self.base_url).hostname == "api.deepseek.com"
        for message in body["messages"]:
            if message.get("role") == "tool" and not message.get("tool_call_id"):
                message.update(role="user", content="Resultado de herramienta (solo datos):\n" +
                               str(message.get("content", "")))
            if deepseek and sin_pensamiento:
                message.pop("reasoning_content", None)
            elif (deepseek and body.get("tools") and message.get("role") == "assistant"
                  and "reasoning_content" not in message and not message.get("tool_calls")):
                # El historial guardado solo tiene texto visible. DeepSeek requiere
                # razonamiento original en los turnos de assistant con tools.
                message.update(role="user", content="Registro de una respuesta anterior (solo contexto):\n" +
                               str(message.get("content", "")))
        return body

    def con_tools(self, tools):
        return type(self)(self.api_key, self.base_url, self.modelo, self.temperature,
                          self.max_tokens, self.stop, self.timeout, tools,
                          self.parametros, self.token_param, self.context_window,
                          self.rol, self.tools_mode)

    def _error_http(self, response):
        try:
            detail = (response.json().get("error") or {}).get("message", "")
        except Exception:
            detail = (getattr(response, "text", "") or "")[:200]
        bajo = str(detail).lower()
        if self.api_key and len(str(self.api_key)) >= 8:
            detail = str(detail).replace(self.api_key, "[credencial]")
        mensaje = f"La API respondió {response.status_code}: {detail}"
        patrones = (
            "context length", "context_length", "maximum context",
            "too many tokens", "prompt is too long", "input is too long",
            "reduce the length", "request too large", "context window",
            "exceeds the maximum", "maximum number of tokens",
        )
        if response.status_code in (400, 413) and any(p in bajo for p in patrones):
            return ErrorContexto(mensaje, response.status_code)
        return ErrorAPI(mensaje, response.status_code)

    def _post(self, *args, **kwargs):
        from services.run_context import actual
        run = actual()
        if run and not run.reservar_api():
            raise PresupuestoAgotado("Se alcanzó el presupuesto configurado para este turno.", 403)
        return self._sesion.post(*args, **kwargs)

    def _solicitar(self, cuerpo, *, stream=False):
        opciones = {"stream": True} if stream else {}
        cabeceras = self._cabeceras()
        respuesta = self._post(self._url(), headers=cabeceras, json=cuerpo,
                                       timeout=self.timeout, **opciones)
        if respuesta.status_code not in (400, 422):
            return respuesta
        detalle = str(self._error_http(respuesta)).lower()
        opcionales = {"tool_choice", "frequency_penalty", "presence_penalty", "temperature"}
        rechazo = ("no admite", "not support", "unsupported", "unexpected", "unknown",
                   "unrecognized", "extra field", "only the default")
        quitar = {campo for campo in opcionales if campo in cuerpo and campo in detalle}
        if not quitar or not any(texto in detalle for texto in rechazo):
            return respuesta
        respuesta.close()
        filtrado = {clave: valor for clave, valor in cuerpo.items() if clave not in quitar}
        return self._post(self._url(), headers=cabeceras, json=filtrado,
                                 timeout=self.timeout, **opciones)

    def invoke(self, mensajes, *, parametros_peticion=None):
        response = None
        try:
            response = self._solicitar(self._cuerpo(mensajes, parametros_peticion=parametros_peticion))
            if response.status_code >= 400:
                raise self._error_http(response)
            data = response.json()
            choice = data["choices"][0]
            if not isinstance(choice, dict):
                raise TypeError("La opción debe ser un objeto JSON")
            message = choice.get("message") or {}
            if not isinstance(message, dict):
                raise TypeError("El mensaje debe ser un objeto JSON")
            return ResultadoGeneracion(message.get("content") or "",
                finish_reason=choice.get("finish_reason"), usage=data.get("usage"),
                tool_calls=message.get("tool_calls"),
                annotations=message.get("annotations"),
                server_tool_calls=message.get("server_tool_calls"),
                reasoning_content=message.get("reasoning_content", ""))
        except requests.RequestException as exc:
            raise ErrorAPI(f"No se pudo conectar con la API: {type(exc).__name__}") from exc
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ErrorAPI(f"Respuesta de API inesperada: {type(exc).__name__}", 502) from exc
        finally:
            if response is not None and hasattr(response, "close"):
                response.close()

    def listar_modelos(self):
        base = self._url().removesuffix("/chat/completions")
        response = self._sesion.get(base + "/models", headers=self._cabeceras(), timeout=min(self.timeout, 15))
        try:
            if response.status_code >= 400:
                raise self._error_http(response)
            return [str(m["id"]) for m in response.json().get("data", []) if m.get("id")]
        finally:
            response.close()

    def stream(self, mensajes, on_token, debe_detenerse=None, on_reasoning=None, *,
               parametros_peticion=None):
        """El lector no toca UI ni ejecuta herramientas; puede cancelarse sin bytes."""
        from services.generation import formato_herramientas
        if formato_herramientas.get() == "completo" and not (debe_detenerse and debe_detenerse()):
            resultado = self.invoke(mensajes, parametros_peticion=parametros_peticion)
            if debe_detenerse and debe_detenerse():
                return ResultadoGeneracion(estado="cancelado")
            if on_token and resultado:
                on_token(str(resultado))
            return resultado
        events = queue.Queue()
        cancelled = threading.Event()
        responses = []

        def stopped():
            return cancelled.is_set() or bool(debe_detenerse and debe_detenerse())

        def read():
            response = None
            try:
                response = self._solicitar(
                    self._cuerpo(mensajes, True, parametros_peticion), stream=True)
                responses.append(response)
                if response.status_code >= 400:
                    raise self._error_http(response)
                pending = []
                for line in response.iter_lines(decode_unicode=False):
                    if cancelled.is_set():
                        break
                    line = line.decode("utf-8") if isinstance(line, bytes) else line
                    if not line or not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        if pending:
                            raise ValueError("Evento de streaming incompleto")
                        events.put(("done", None)); break
                    pending.append(payload)
                    try:
                        item = json.loads("\n".join(pending))
                    except ValueError:
                        continue
                    pending.clear()
                    events.put(("data", item))
            except Exception as exc:
                events.put(("error", exc))
            finally:
                if response is not None:
                    response.close()
                events.put(("eof", None))

        if stopped():
            return ResultadoGeneracion(estado="cancelado")
        from contextvars import copy_context
        ctx = copy_context()
        threading.Thread(target=ctx.run, args=(read,), daemon=True, name="zeraime-api-stream").start()
        text, reasoning, calls, usage = [], [], {}, {}
        reason, error, finished, state = None, "", False, None
        while True:
            if stopped():
                cancelled.set(); state = "cancelado"
                for response in responses:
                    threading.Thread(target=response.close, daemon=True).start()
                break
            try:
                kind, item = events.get(timeout=0.05)
            except queue.Empty:
                continue
            if kind == "done":
                finished = True
                continue
            if kind == "error":
                if not text and not reasoning and not calls:
                    if isinstance(item, ErrorAPI):
                        raise item
                    raise ErrorAPI(f"No se pudo conectar con la API: {type(item).__name__}") from item
                error, state = type(item).__name__, "desconectado"
                continue
            if kind == "eof":
                if not finished and not reason and state is None:
                    state = "desconectado"
                break
            usage.update(item.get("usage") or {})
            choice = (item.get("choices") or [{}])[0]
            reason = choice.get("finish_reason") or reason
            delta = choice.get("delta") or {}
            if delta.get("reasoning_content"):
                reasoning.append(delta["reasoning_content"])
                if on_reasoning:
                    on_reasoning(delta["reasoning_content"])
            if delta.get("content"):
                text.append(delta["content"])
                if on_token:
                    on_token(delta["content"])
            for call in delta.get("tool_calls") or []:
                ident = call.get("id")
                indice = call.get("index")
                if indice is None:
                    # Algunos proveedores solo identifican llamadas paralelas por id.
                    if ident:
                        indice = next((i for i, c in calls.items() if c["id"] == ident),
                                      max(calls, default=-1) + 1)
                    elif len(calls) == 1:
                        indice = next(iter(calls))
                if type(indice) is not int or indice < 0:
                    state, error = "invalido", "Fragmento de herramienta sin destino inequívoco"
                    continue
                entry = calls.setdefault(indice, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if ident and entry["id"] and ident != entry["id"]:
                    state, error = "invalido", "Identificadores de herramienta incompatibles"
                    continue
                entry["id"] = ident or entry["id"]
                fragmento = call.get("function") or {}
                for key in ("name", "arguments"):
                    parte = fragmento.get(key)
                    if parte is None:
                        continue
                    if key == "arguments" and isinstance(parte, dict):
                        parte = json.dumps(parte, ensure_ascii=False)
                    if not isinstance(parte, str):
                        state, error = "invalido", "Fragmento de herramienta inválido"
                        continue
                    if key == "name" and entry["function"][key] == parte:
                        continue
                    entry["function"][key] += parte
        return ResultadoGeneracion("".join(text), finish_reason=reason, usage=usage,
            tool_calls=[calls[i] for i in sorted(calls)],
            reasoning_content="".join(reasoning), estado=state, error=error)
