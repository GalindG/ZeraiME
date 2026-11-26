"""Rutas de lenguaje natural para buscar, instalar y listar MCP."""
from __future__ import annotations

import json
import re
import unicodedata

from services.mcp import catalog, config, discovery, installer, manager


def _norm(texto):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "").lower())
                if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


def detectar(texto):
    bajo = _norm(texto)
    if re.search(r"\b(?:mcp|servidores? mcp)\b", bajo) and re.search(
            r"\b(?:instalad[oa]s?|descargad[oa]s?|lista|listar|muestra| cuales|qué)\b",
            bajo):
        return "listar"
    if re.search(r"\b(?:descarga|descargar|instala|instalar|busca|buscar|"
                 r"consigue|consigueme|anade|añade|agrega)\b", bajo) and "mcp" in bajo:
        return "buscar"
    if config.leer_pendiente() and (
            re.match(r"^\s*(?:si|sí|dale|instala)\s*$", bajo)
            or re.match(r"^\s*(?:si|sí|instala\s+)?(?:el\s+|la\s+)?([123])\s*$", bajo)):
        return "elegir"
    return ""


def _consultar_termino(texto):
    bajo = str(texto or "").strip()
    fin = (r"(?=\s+(?:y|e|para|que|dime|indica|muestra|busca|"
           r"donde|d[o?]nde|cu[a?]l|versi[o?]n)\b|[,.;!?]|$)")
    m = re.search(
        r"\bmcp\b\s+(?:de|del|para|sobre)\s+(.+?)" + fin,
        bajo, re.IGNORECASE)
    if not m:
        m = re.search(
            r"\b(?:de|del|para|sobre)\s+(.+?)\s+\bmcp\b",
            bajo, re.IGNORECASE)
    termino = m.group(1).strip(" .,;:!?\"'") if m else ""
    termino = re.sub(r"\s+", " ", termino).strip()
    return termino[:60]

def _confirmar(permiso_cb, accion, detalles):
    if permiso_cb:
        try:
            return bool(permiso_cb(accion, detalles))
        except Exception:
            return False
    from services.confirmaciones import autorizar
    return bool(autorizar(accion, detalles, obligatoria=True))


def buscar(texto, permiso_cb=None):
    termino = _consultar_termino(texto)
    if not termino:
        return {"manejado": True,
                "texto": "Dime de qué programa quieres el MCP, por ejemplo: "
                         "«descarga un MCP de Godot»."}
    candidatos = discovery.buscar(termino, config.ajustes().get("max_candidates", 3))
    config.guardar_pendiente({"termino": termino, "candidatos": candidatos})
    return {"manejado": True, "texto": discovery.formatear_candidatos(candidatos),
            "candidatos": candidatos}


def _instalar_candidato(candidato, permiso_cb=None):
    resultado = installer.instalar(
        candidato, lambda detalles: _confirmar(
            permiso_cb, "instalar_mcp", detalles))
    faltan = resultado.get("requiere_runtime") or []
    if faltan:
        for runtime in faltan:
            if config.ajustes().get("confirm_runtime_install", True):
                if not _confirmar(permiso_cb, "instalar_runtime",
                                  {"runtime": runtime, "motivo": "MCP"}):
                    return {"ok": False, "texto": f"Instalación cancelada: falta {runtime}."}
            instalado = installer.instalar_runtime(runtime, lambda _d: True)
            if not instalado.get("ok"):
                return {"ok": False,
                        "texto": f"No pude instalar {runtime}: "
                                 f"{instalado.get('error') or instalado.get('salida', '')[-500:]}"}
        resultado = installer.instalar(
            candidato, lambda detalles: _confirmar(
                permiso_cb, "instalar_mcp", detalles))
    if not resultado.get("ok"):
        if resultado.get("cancelado"):
            return {"ok": False, "texto": "Instalación cancelada."}
        return {"ok": False, "texto": "No pude instalar el MCP: "
                                      + str(resultado.get("error") or "error desconocido")}
    entry = resultado["entry"]
    validacion = manager.validar(entry["id"])
    if not validacion.get("ok"):
        catalog.eliminar(entry["id"])
        return {"ok": False,
                "texto": "El MCP se instaló pero no respondió al handshake: "
                         + str(validacion.get("error") or "sin detalle")}
    manager.registrar_tools(entry)
    tools = ", ".join(validacion.get("entry", {}).get("tools") or []) or "sin tools"
    return {"ok": True,
            "texto": f"Instalé {entry['titulo']} v{entry.get('version')} en una "
                     f"carpeta aislada. Tools: {tools}. "
                     "Ya puedes usarlo desde el chat."}


def instalar_por_indice(indice, permiso_cb=None):
    pendiente = config.leer_pendiente()
    candidatos = pendiente.get("candidatos") or []
    if not candidatos:
        return {"ok": False, "texto": "No hay candidatos MCP pendientes."}
    try:
        indice = max(1, min(int(indice), len(candidatos)))
    except Exception:
        indice = 1
    return _instalar_candidato(candidatos[indice - 1], permiso_cb)


def actualizar(server_id, permiso_cb=None):
    entry = catalog.obtener(server_id)
    if not entry:
        return {"ok": False, "texto": "Ese MCP no está instalado."}
    termino = entry.get("server_name") or entry.get("titulo") or server_id
    candidatos = discovery.buscar(termino, 3)
    if not candidatos:
        return {"ok": False, "texto": "No encontré una versión nueva de ese MCP."}
    candidato = candidatos[0]
    candidato = dict(candidato)
    candidato["id"] = entry["id"]
    candidato["titulo"] = entry.get("titulo") or candidato.get("titulo")
    resultado = _instalar_candidato(candidato, permiso_cb)
    return resultado


def procesar(texto, permiso_cb=None):
    tipo = detectar(texto)
    bajo = _norm(texto)
    if tipo in ("buscar", "elegir") and not config.api_activa():
        return {"manejado": True,
                "texto": "MCP está disponible por ahora solo con API. "
                         "Activa el perfil API para buscar o instalar servidores."}
    if tipo == "listar":
        return {"manejado": True, "texto": catalog.formatear_lista()}
    if tipo == "elegir":
        m = re.search(r"([123])", bajo)
        return {"manejado": True,
                **instalar_por_indice(int(m.group(1)) if m else 1, permiso_cb)}
    if tipo == "buscar":
        return buscar(texto, permiso_cb)
    return {"manejado": False}


def instalar_candidato(candidato, permiso_cb=None):
    return _instalar_candidato(candidato, permiso_cb)
