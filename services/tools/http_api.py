"""Conector HTTP/API genérica con permisos y respuesta acotada."""
import json

import requests


def _h_http(p):
    from services.tools.avanzado import exigir
    from services.confirmaciones import autorizar
    try:
        exigir()
    except Exception as exc:
        return f"ERROR: {exc}"
    url = (p.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        return "ERROR: usa una URL http/https."
    metodo = (p.get("metodo") or p.get("method") or "GET").upper()
    cabeceras = p.get("cabeceras") or p.get("headers") or {}
    if isinstance(cabeceras, str):
        try:
            cabeceras = json.loads(cabeceras)
        except ValueError:
            return "ERROR: cabeceras debe ser JSON."
    cuerpo = p.get("cuerpo") or p.get("body")
    if isinstance(cuerpo, str):
        try:
            cuerpo = json.loads(cuerpo)
        except ValueError:
            pass
    if not autorizar("http_request", {"url": url, "metodo": metodo}, obligatoria=False):
        return "CANCELADO: el usuario no autorizó la petición HTTP."
    try:
        respuesta = requests.request(metodo, url, headers=cabeceras, json=cuerpo,
                                     timeout=min(60, int(p.get("timeout") or 30)))
        texto = respuesta.text[:12000]
        return f"HTTP {respuesta.status_code}\n{texto}"
    except Exception as exc:
        return f"ERROR HTTP: {exc}"
