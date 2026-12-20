"""Continuidad acotada por metadatos, sin ejecutar resultados parciales."""
from services.generation import ResultadoGeneracion, normalizar_resultado


def unir_sin_repetir(previous, continuation):
    if continuation.startswith(previous) and previous:
        return continuation
    for n in range(min(len(previous), len(continuation), 8000), 0, -1):
        if previous[-n:] == continuation[:n]:
            return previous + continuation[n:]
    return previous + continuation


def completar_generacion(generar, mensajes, debe_detenerse=None, intentos=3, *,
                         al_reintentar=None, parcial_como_asistente=True):
    base = list(mensajes)
    history, text, usage = base, "", {}
    result = ResultadoGeneracion()
    for intento in range(intentos):
        if debe_detenerse and debe_detenerse():
            return ResultadoGeneracion(text, estado="cancelado", usage=usage)
        result = normalizar_resultado(generar(history))
        if (not str(result).strip() and not result.tool_calls
                and result.estado == 'completo'):
            result.estado = 'vacio'
            result.error = 'El proveedor terminó sin respuesta ni llamadas completas'
        for key, value in result.usage.items():
            if isinstance(value, (int, float)):
                usage[key] = usage.get(key, 0) + value
        if result.estado == "cancelado":
            return ResultadoGeneracion(unir_sin_repetir(text, result), estado="cancelado", usage=usage)
        if result.estado == 'rechazado':
            return ResultadoGeneracion(text or str(result), estado=result.estado,
                finish_reason=result.finish_reason, usage=usage, tool_calls=result.tool_calls,
                reasoning_content=result.reasoning_content, error=result.error)
        if not result.incompleto:
            contenido = str(result) if result.tool_calls else unir_sin_repetir(text, result)
            return ResultadoGeneracion(contenido,
                finish_reason=result.finish_reason, usage=usage,
                tool_calls=result.tool_calls, reasoning_content=result.reasoning_content)
        if result.tool_calls:
            text = ""
            instruccion = ("La llamada anterior quedó cortada y no se ejecutó. "
                           "Emite una sola acción pequeña y completa con argumentos válidos.")
        else:
            text = unir_sin_repetir(text, result)
            instruccion = ("Continúa desde el último carácter del texto parcial sin repetirlo. Si hay un bloque de código abierto, termínalo sin volver a abrirlo. "
                           "Completa solo la siguiente parte." if text.strip() else
                           "El intento anterior terminó sin una salida utilizable. "
                           "Responde directamente a la petición o emite una sola acción pequeña y completa.")
        if intento + 1 < intentos:
            if text.strip() and parcial_como_asistente:
                history = [*base, {"role": "assistant", "content": text},
                           {"role": "user", "content": instruccion}]
            else:
                if text.strip():
                    instruccion += "\n\nFinal del texto parcial:\n" + text[-6000:]
                history = [*base, {"role": "system", "content": instruccion}]
            if al_reintentar:
                al_reintentar(result)
    error = result.error
    if result.estado == "truncado":
        error = ("La generación alcanzó el límite de tokens tras los reintentos"
                 if text.strip() or result.tool_calls else
                 "El modelo agotó el límite de tokens antes de devolver texto o una acción completa")
    elif not error:
        error = ("La transmisión terminó sin confirmar la respuesta" if result.estado == "desconectado"
                 else "La generación quedó incompleta tras los reintentos")
    return ResultadoGeneracion(text or str(result), finish_reason=result.finish_reason, usage=usage,
        tool_calls=result.tool_calls, reasoning_content=result.reasoning_content,
        estado=result.estado, error=error)
