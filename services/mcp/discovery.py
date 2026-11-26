"""Descubre servidores MCP en el registro oficial y catálogos públicos."""
from __future__ import annotations

import json
import re
from urllib.parse import quote

import requests

from services.mcp import config

REGISTRY = "https://registry.modelcontextprotocol.io/v0.1/servers"
HEADERS = {"User-Agent": "ZeraiME/1.0 MCP discovery"}


def _slug(texto):
    return config.slug(texto)


def _candidato_desde_registro(server):
    if not isinstance(server, dict) or not server.get("name"):
        return None
    nombre = str(server["name"])
    paquetes = server.get("packages") or []
    remotos = server.get("remotes") or []
    paquete = paquetes[0] if paquetes and isinstance(paquetes[0], dict) else {}
    remoto = remotos[0] if remotos and isinstance(remotos[0], dict) else {}
    tipo = str(paquete.get("registryType") or "").lower()
    if tipo == "npm":
        kind, runtime = "npm", "node"
    elif tipo == "pypi":
        kind, runtime = "pypi", "python"
    elif tipo == "mcpb":
        kind, runtime = "mcpb", ""
    elif tipo == "oci":
        kind, runtime = "oci", "docker"
    elif remoto:
        kind, runtime = "remote", ""
    else:
        kind, runtime = "manual", ""
    return {
        "id": _slug(server.get("title") or nombre.split("/")[-1]),
        "server_name": nombre,
        "titulo": server.get("title") or nombre.split("/")[-1],
        "descripcion": server.get("description") or "",
        "version": server.get("version") or paquete.get("version") or "?",
        "fuente": "registry.modelcontextprotocol.io",
        "repositorio": (server.get("repository") or {}).get("url", "")
        if isinstance(server.get("repository"), dict) else "",
        "website": server.get("websiteUrl") or "",
        "install_kind": kind,
        "runtime": runtime,
        "identifier": paquete.get("identifier") or "",
        "package": paquete,
        "remote": remoto,
        "env_spec": paquete.get("environmentVariables") or [],
        "oficial": True,
    }


def _candidato_npm(item):
    if not isinstance(item, dict):
        return None
    paquete = item.get("package") or {}
    nombre = paquete.get("name") or item.get("name")
    if not nombre:
        return None
    descripcion = str(paquete.get("description") or "")
    if ("mcp" not in str(nombre).lower()
            and "mcp" not in descripcion.lower()):
        return None
    version = (paquete.get("version") or
               (paquete.get("dist-tags") or {}).get("latest") or "?")
    links = paquete.get("links") or {}
    return {
        "id": _slug(nombre),
        "server_name": str(nombre),
        "titulo": str(nombre).split("/")[-1],
        "descripcion": paquete.get("description") or "",
        "version": version,
        "fuente": "npmjs.com",
        "repositorio": links.get("repository") or "",
        "website": links.get("homepage") or "",
        "install_kind": "npm",
        "runtime": "node",
        "identifier": str(nombre),
        "package": {"registryType": "npm", "identifier": str(nombre),
                    "version": version, "transport": {"type": "stdio"}},
        "remote": {},
        "env_spec": [],
        "oficial": False,
    }


def _candidato_github(item):
    if not isinstance(item, dict):
        return None
    nombre = item.get("full_name") or item.get("name")
    if not nombre:
        return None
    descripcion = str(item.get("description") or "")
    if ("mcp" not in str(nombre).lower()
            and "mcp" not in descripcion.lower()):
        return None
    return {
        "id": _slug(nombre),
        "server_name": str(nombre),
        "titulo": str(nombre).split("/")[-1],
        "descripcion": item.get("description") or "",
        "version": "?",
        "fuente": "github.com",
        "repositorio": item.get("html_url") or "",
        "website": item.get("html_url") or "",
        "install_kind": "manual",
        "runtime": str(item.get("language") or "").lower(),
        "identifier": str(item.get("html_url") or ""),
        "package": {},
        "remote": {},
        "env_spec": [],
        "oficial": False,
    }


def _buscar_registro(consulta, limite=20):
    try:
        resp = requests.get(REGISTRY, params={
            "search": consulta, "version": "latest", "limit": max(1, min(limite, 100)),
        }, headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return []
        datos = resp.json()
        return [_candidato_desde_registro(item.get("server") or {})
                for item in datos.get("servers", [])]
    except Exception:
        return []


def _buscar_npm(consulta):
    try:
        resp = requests.get("https://registry.npmjs.org/-/v1/search", params={
            "text": f"{consulta} mcp", "size": 10,
        }, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return []
        return [_candidato_npm(item) for item in resp.json().get("objects", [])]
    except Exception:
        return []


def _buscar_github(consulta):
    try:
        resp = requests.get("https://api.github.com/search/repositories", params={
            "q": f"{consulta} mcp", "per_page": 10, "sort": "stars",
            "order": "desc",
        }, headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return []
        return [_candidato_github(item) for item in resp.json().get("items", [])]
    except Exception:
        return []


def _puntaje(candidato, consulta):
    texto = " ".join(str(candidato.get(k) or "") for k in
                     ("titulo", "server_name", "descripcion",
                      "repositorio", "website")).lower()
    terminos = [t for t in re.findall(r"[a-z0-9]+", consulta.lower())
                if len(t) > 2]
    if not any(t in texto for t in terminos):
        return -1
    puntos = sum(4 for t in terminos if t in texto)
    if consulta.lower() in texto:
        puntos += 10
    titulo = str(candidato.get("titulo") or "").lower()
    if terminos and all(t in titulo for t in terminos):
        puntos += 12
    if "mcp" in titulo:
        puntos += 8
    dominio = ("eda", "electronic", "schematic", "circuit", "pcb",
               "labcenter", "spice", "simulation", "microcontroller")
    if any(t in texto for t in dominio):
        puntos += 5
    if candidato.get("fuente") == "github.com":
        puntos += 3
    if candidato.get("oficial"):
        puntos += 2
    if candidato.get("install_kind") in ("npm", "pypi", "remote"):
        puntos += 2
    if candidato.get("repositorio"):
        puntos += 1
    return puntos


def buscar(consulta, limite=3):
    termino = str(consulta or "").strip()
    if not termino:
        return []
    # Consultar TODAS las fuentes, no solo hasta completar el limite:
    # npm suele devolver ruido y antes impedia llegar a GitHub.
    candidatos = []
    for buscar_fuente in (_buscar_registro, _buscar_npm, _buscar_github):
        try:
            candidatos.extend(buscar_fuente(termino) or [])
        except Exception:
            continue
    vistos, unicos = set(), []
    for item in candidatos:
        if not item:
            continue
        if _puntaje(item, termino) < 0:
            continue
        clave = (item.get("server_name") or item.get("identifier")
                 or item.get("id") or "").lower()
        if not clave or clave in vistos:
            continue
        vistos.add(clave)
        unicos.append(item)
    unicos.sort(key=lambda c: (-_puntaje(c, termino),
                               c.get("titulo", "").lower()))
    return unicos[:max(1, int(limite or 3))]


def formatear_candidatos(candidatos):
    if not candidatos:
        return ("No encontré servidores MCP para esa búsqueda. "
                "Puedo buscar en GitHub/npm o probar otro nombre.")
    lineas = ["Encontré estos servidores MCP:"]
    for i, item in enumerate(candidatos, 1):
        req = []
        for env in item.get("env_spec") or []:
            if isinstance(env, dict) and env.get("isRequired"):
                req.append(env.get("name", "?"))
        extra = (" | requiere: " + ", ".join(req)) if req else ""
        lineas.append(
            f"{i}. {item.get('titulo')} v{item.get('version')} "
            f"({item.get('fuente')}){extra}\n"
            f"   {item.get('descripcion', '')[:240]}\n"
            f"   tipo={item.get('install_kind')} "
            f"repo={item.get('repositorio') or item.get('website') or 'n/d'}")
    lineas.append("¿Cuál instalo? Responde 1, 2 o 3.")
    return "\n".join(lineas)
