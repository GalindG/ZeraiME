"""Continuidad acotada por metadatos, sin ejecutar resultados parciales."""
from services.generation import ResultadoGeneracion, normalizar_resultado


def unir_sin_repetir(previous, continuation):
    if continuation.startswith(previous) and previous:
        return continuation
    for n in range(min(len(previous), len(continuation), 8000), 0, -1):
        if previous[-n:] == continuation[:n]:
            return previous + continuation[n:]
    return previous + continuation


def completar_generacion(generar, mensajes, debe_detenerse=None, intentos=3):
    history, text, usage = list(mensajes), "", {}
    result = ResultadoGeneracion()
    for _ in range(intentos):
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
            return ResultadoGeneracion(unir_sin_repetir(text, result),
                finish_reason=result.finish_reason, usage=usage,
                tool_calls=result.tool_calls, reasoning_content=result.reasoning_content)
        if result.tool_calls:
            # Una llamada parcial se regenera entera; sus argumentos nunca se ejecutan.
            history.append({"role": "system", "content":
                "La llamada quedó cortada y NO fue ejecutada. Reemite la llamada completa, con argumentos pequeños y válidos."})
        else:
            text = unir_sin_repetir(text, result)
            history.append({"role": "assistant", "content": str(result)})
            history.append({"role": "user", "content":
                "La salida se interrumpió. Continúa exactamente desde el último carácter; no repitas texto ni reinicies archivos. Si aún no respondiste, emite ahora la acción o respuesta concreta."})
    return ResultadoGeneracion(text or str(result), finish_reason=result.finish_reason, usage=usage,
        tool_calls=result.tool_calls, reasoning_content=result.reasoning_content,
        estado=result.estado, error=result.error or "Se agotaron los intentos de continuación")
