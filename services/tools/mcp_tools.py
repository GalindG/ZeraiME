"""Tools de gestión MCP expuestas al modelo."""
from __future__ import annotations

import shutil

from services.mcp import assistant, catalog, config, manager


def _h_buscar(p):
    consulta = str(p.get("consulta") or p.get("nombre") or "").strip()
    if not consulta:
        return "ERROR: falta 'consulta'."
    return assistant.buscar(consulta).get("texto", "Sin resultados.")


def _h_instalar(p):
    indice = p.get("indice") or p.get("numero") or 1
    from services.confirmaciones import autorizar

    def confirmar(accion, detalles):
        return autorizar(accion, detalles, obligatoria=True)

    resultado = assistant.instalar_por_indice(indice, confirmar)
    return resultado.get("texto") or ("Instalado." if resultado.get("ok")
                                      else "No se pudo instalar.")


def _h_listar(p):
    return catalog.formatear_lista()


def _h_estado(p):
    sid = p.get("id") or p.get("nombre") or ""
    if not sid:
        return catalog.formatear_lista()
    datos = manager.estado(sid)
    entry = datos.get("entry") or {}
    return (f"{entry.get('titulo', sid)}: {datos.get('estado')} "
            f"(tools: {', '.join(entry.get('tools') or []) or 'ninguna'})")


def _h_desinstalar(p):
    sid = str(p.get("id") or p.get("nombre") or "").strip()
    if not sid:
        return "ERROR: falta 'id'."
    entry = catalog.obtener(sid)
    if not entry:
        return f"ERROR: no está instalado {sid}."
    from services.confirmaciones import autorizar
    if not autorizar("desinstalar_mcp", {
            "id": entry["id"], "titulo": entry.get("titulo")}, obligatoria=True):
        return "Desinstalación cancelada."
    manager.detener(entry["id"])
    manager.desregistrar(entry["id"])
    catalog.eliminar(entry["id"])
    try:
        carpeta = config.directorio_servidor(entry["id"])
        if carpeta.is_dir():
            shutil.rmtree(carpeta, ignore_errors=True)
    except OSError:
        pass
    return f"OK {entry.get('titulo', entry['id'])} desinstalado."


def _h_actualizar(p):
    sid = str(p.get("id") or p.get("nombre") or "").strip()
    if not sid:
        return "ERROR: falta 'id'."
    from services.confirmaciones import autorizar

    def confirmar(accion, detalles):
        return autorizar(accion, detalles, obligatoria=True)

    resultado = assistant.actualizar(sid, confirmar)
    return resultado.get("texto") or ("Actualizado." if resultado.get("ok")
                                      else "No se pudo actualizar.")
