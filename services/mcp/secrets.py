"""Secretos MCP: DPAPI de Windows cuando está disponible."""
from __future__ import annotations

import base64

PREFIJO = "dpapi:"


def _win32crypt():
    try:
        import win32crypt
        return win32crypt
    except Exception:
        return None


def proteger(texto):
    texto = str(texto or "")
    if not texto:
        return ""
    if texto.startswith(PREFIJO):
        return texto
    crypt = _win32crypt()
    if crypt is None:
        return texto
    try:
        blob = crypt.CryptProtectData(texto.encode("utf-8"), "ZeraiME MCP")
        return PREFIJO + base64.b64encode(blob).decode("ascii")
    except Exception:
        return texto


def desproteger(texto):
    texto = str(texto or "")
    if not texto.startswith(PREFIJO):
        return texto
    crypt = _win32crypt()
    if crypt is None:
        return ""
    try:
        blob = base64.b64decode(texto[len(PREFIJO):])
        return crypt.CryptUnprotectData(blob, None, None, None, 0)[1].decode("utf-8")
    except Exception:
        return ""


def proteger_env(env):
    return {str(k): proteger(v) for k, v in (env or {}).items()}


def desproteger_env(env):
    return {str(k): desproteger(v) for k, v in (env or {}).items()}


def enmascarar(valor):
    valor = str(valor or "")
    if len(valor) <= 6:
        return "******"
    return valor[:3] + "…" + valor[-3:]
