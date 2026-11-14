"""Tools LSP para diagnósticos y navegación de código."""
from __future__ import annotations


def _h_diagnosticos(p):
    from services.lsp import manager
    ruta = p.get("archivo") or p.get("nombre") or p.get("ruta") or ""
    if not ruta:
        return "ERROR: falta 'archivo'."
    try:
        from services.run_context import actual
        run = actual()
        permiso = run.config.get("_permiso_cb") if run else None
    except Exception:
        permiso = None
    resultado = manager.diagnosticar(ruta, permiso_cb=permiso)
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


def _h_instalar(p):
    from services.lsp import installer
    lenguaje = p.get("lenguaje") or p.get("lengua") or "python"
    from services.confirmaciones import autorizar
    res = installer.instalar(
        lenguaje, lambda d: autorizar("instalar_lsp", d, obligatoria=True))
    if not res.get("ok"):
        if res.get("cancelado"):
            return "Instalación de LSP cancelada."
        return "ERROR LSP: " + str(res.get("error"))
    return res.get("mensaje") or "LSP instalado."


def _h_hover(p):
    from services.lsp import manager
    res = manager.hover(p.get("archivo") or p.get("nombre") or "",
                        p.get("linea") or 1, p.get("columna") or 1)
    if not res.get("ok"):
        return "ERROR LSP: " + res.get("error", "")
    contenido = (res.get("resultado") or {}).get("contents") or ""
    if isinstance(contenido, dict):
        contenido = contenido.get("value") or contenido
    return str(contenido) or "Sin información LSP."


def _h_code_actions(p):
    from services.lsp import manager
    res = manager.code_actions(p.get("archivo") or p.get("nombre") or "",
                               p.get("linea") or 1, p.get("columna") or 1)
    if not res.get("ok"):
        return "ERROR LSP: " + res.get("error", "")
    items = res.get("resultado") or []
    return "\n".join(f"- {i.get('title', 'acción')}" for i in items
                      if isinstance(i, dict)) or "Sin code actions."


def _h_formatear(p):
    from services.lsp import manager
    res = manager.formatear_ediciones(p.get("archivo") or p.get("nombre") or "")
    if not res.get("ok"):
        return "ERROR LSP: " + res.get("error", "")
    edits = res.get("resultado") or []
    if not edits:
        return "El archivo ya está formateado."
    return (f"LSP propone {len(edits)} edición(es) de formato. "
            "Aplícalas con editar/aplicar_patch.")
