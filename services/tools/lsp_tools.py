"""Tools LSP para diagnósticos y navegación de código."""
from __future__ import annotations


def _h_diagnosticos(p):
    from services.lsp import manager
    ruta = p.get("archivo") or p.get("nombre") or p.get("ruta") or ""
    if not ruta:
        return "ERROR: falta 'archivo'."
    resultado = manager.diagnosticar(ruta)
    if not resultado.get("ok"):
        return "ERROR LSP: " + str(resultado.get("error"))
    return resultado.get("texto") or "LSP sin diagnósticos."


def _h_definicion(p):
    from services.lsp import manager
    try:
        res = manager.definicion(p.get("archivo") or p.get("nombre") or "",
                                 p.get("linea") or 1, p.get("columna") or 1)
    except Exception as exc:
        return f"ERROR LSP: {exc}"
    if not res.get("ok"):
        return "ERROR LSP: " + res.get("error", "")
    return _formatear_ubicaciones(res.get("resultado"))


def _h_referencias(p):
    from services.lsp import manager
    try:
        res = manager.referencias(p.get("archivo") or p.get("nombre") or "",
                                  p.get("linea") or 1, p.get("columna") or 1)
    except Exception as exc:
        return f"ERROR LSP: {exc}"
    if not res.get("ok"):
        return "ERROR LSP: " + res.get("error", "")
    return _formatear_ubicaciones(res.get("resultado"))


def _formatear_ubicaciones(resultado):
    if not resultado:
        return "Sin resultados LSP."
    if isinstance(resultado, dict):
        resultado = [resultado]
    lineas = []
    for item in resultado[:40]:
        if not isinstance(item, dict):
            lineas.append(str(item))
            continue
        uri = item.get("uri") or item.get("targetUri") or ""
        rango = item.get("range") or item.get("targetSelectionRange") or {}
        inicio = rango.get("start") or {}
        lineas.append(f"- {uri}:{int(inicio.get('line', 0)) + 1}:"
                      f"{int(inicio.get('character', 0)) + 1}")
    return "\n".join(lineas) or "Sin resultados LSP."
