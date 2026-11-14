"""OAuth 2.1/PKCE para MCP remoto."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets as _secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from services.mcp import secrets

HEADERS = {"User-Agent": "ZeraiME/1.0 MCP OAuth"}


def _b64(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def pkce():
    verifier = _b64(_secrets.token_bytes(48))
    challenge = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def _leer_metadata(url, timeout=12):
    if not url:
        return {}
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code == 200:
            datos = resp.json()
            return datos if isinstance(datos, dict) else {}
    except Exception:
        pass
    return {}


def descubrir(recurso, headers=None):
    """Descubre resource metadata y authorization server metadata."""
    resultado = {"resource": {}, "authorization": {}}
    www = ""
    for k, v in (headers or {}).items():
        if str(k).lower() == "www-authenticate":
            www = str(v)
    url_meta = ""
    if "resource_metadata=" in www:
        url_meta = www.split("resource_metadata=", 1)[1].split(",")[0].strip().strip('"')
    if not url_meta and recurso:
        base = recurso.rstrip("/")
        url_meta = base + "/.well-known/oauth-protected-resource"
    meta = _leer_metadata(url_meta)
    resultado["resource"] = meta
    servidores = meta.get("authorization_servers") or []
    if servidores:
        base = str(servidores[0]).rstrip("/")
        resultado["authorization"] = _leer_metadata(
            base + "/.well-known/oauth-authorization-server")
        if not resultado["authorization"]:
            resultado["authorization"] = _leer_metadata(
                base + "/.well-known/openid-configuration")
    return resultado


class _Callback(BaseHTTPRequestHandler):
    resultado = {}
    listo = threading.Event()

    def do_GET(self):
        datos = parse_qs(urlparse(self.path).query)
        _Callback.resultado = {k: v[0] for k, v in datos.items()}
        _Callback.listo.set()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"<h2>ZeraiME: autorizacion recibida.</h2>"
                         b"<p>Puedes cerrar esta ventana.</p>")

    def log_message(self, *a):
        pass


def _server_callback():
    server = HTTPServer(("127.0.0.1", 0), _Callback)
    puerto = server.server_port
    hilo = threading.Thread(target=server.serve_forever, daemon=True)
    hilo.start()
    return server, puerto


def autorizar(entry, *, timeout=180, abrir_navegador=True):
    """Authorization Code + PKCE con callback local."""
    remoto = entry.get("remote") or {}
    url = remoto.get("url") or entry.get("url") or ""
    meta = descubrir(url, remoto.get("headers") or {})
    recurso = meta.get("resource") or {}
    auth = meta.get("authorization") or {}
    auth_endpoint = auth.get("authorization_endpoint")
    token_endpoint = auth.get("token_endpoint")
    if not auth_endpoint or not token_endpoint:
        raise RuntimeError("El servidor no anuncia endpoints OAuth.")
    server, puerto = _server_callback()
    redirect_uri = f"http://127.0.0.1:{puerto}/callback"
    client_id = str((entry.get("oauth") or {}).get("client_id") or "")
    registration = auth.get("registration_endpoint")
    if not client_id and registration:
        try:
            resp = requests.post(registration, headers=HEADERS, json={
                "client_name": "ZeraiME",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            }, timeout=15)
            resp.raise_for_status()
            client_id = str((resp.json() or {}).get("client_id") or "")
        except Exception:
            client_id = ""
    if not client_id:
        client_id = "zeraime-public"
    verifier, challenge = pkce()
    state = _b64(_secrets.token_bytes(24))
    scopes = " ".join(recurso.get("scopes_supported") or
                      auth.get("scopes_supported") or [])
    params = {
        "response_type": "code", "client_id": client_id,
        "redirect_uri": redirect_uri, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    if scopes:
        params["scope"] = scopes
    url_auth = auth_endpoint + ("&" if "?" in auth_endpoint else "?") + urlencode(params)
    if abrir_navegador:
        webbrowser.open(url_auth)
    if not _Callback.listo.wait(timeout):
        server.shutdown()
        raise TimeoutError("No se recibio la autorizacion OAuth.")
    server.shutdown()
    server.server_close()
    callback = dict(_Callback.resultado)
    if callback.get("state") != state:
        raise RuntimeError("State OAuth no coincide.")
    if callback.get("error"):
        raise RuntimeError(callback.get("error_description") or callback["error"])
    code = callback.get("code")
    if not code:
        raise RuntimeError("OAuth no devolvio code.")
    resp = requests.post(token_endpoint, headers=HEADERS, data={
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": redirect_uri, "client_id": client_id,
        "code_verifier": verifier,
    }, timeout=20)
    if resp.status_code >= 400:
        raise RuntimeError(f"Token OAuth HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def guardar(entry, tokens):
    datos = dict(tokens or {})
    expira = datos.get("expires_in")
    if expira:
        datos["expires_at"] = time.time() + int(expira) - 30
    for clave in ("access_token", "refresh_token", "id_token"):
        if datos.get(clave):
            datos[clave] = secrets.proteger(datos[clave])
    entry["oauth"] = datos
    return entry


def access_token(entry, *, forzar=False):
    datos = dict(entry.get("oauth") or {})
    token = secrets.desproteger(datos.get("access_token") or "")
    expira = float(datos.get("expires_at") or 0)
    if token and not forzar and (not expira or expira > time.time()):
        return token
    refresh = secrets.desproteger(datos.get("refresh_token") or "")
    if refresh:
        remoto = entry.get("remote") or {}
        meta = descubrir(remoto.get("url") or entry.get("url") or "",
                         remoto.get("headers") or {})
        endpoint = (meta.get("authorization") or {}).get("token_endpoint")
        if endpoint:
            try:
                resp = requests.post(endpoint, headers=HEADERS, data={
                    "grant_type": "refresh_token", "refresh_token": refresh,
                    "client_id": (entry.get("oauth") or {}).get("client_id", ""),
                }, timeout=20)
                if resp.status_code == 200:
                    nuevos = resp.json()
                    if not nuevos.get("refresh_token"):
                        nuevos["refresh_token"] = refresh
                    guardar(entry, nuevos)
                    return secrets.desproteger(nuevos.get("access_token") or "")
            except Exception:
                pass
    nuevos = autorizar(entry)
    guardar(entry, nuevos)
    return secrets.desproteger(nuevos.get("access_token") or "")
