"""Notas de una búsqueda nativa opcional antes de redactar un informe."""

from urllib.parse import urlsplit

from model.provider_config import api_disponible, obtener_config_api
from services.api_client import ClienteAPIOnline, ErrorAPI

_HERRAMIENTA = "deepseek_web_search"


def _cliente_busqueda():
    for rol in ("chat", "codigo"):
        try:
            perfil = obtener_config_api(rol)
            base_url = perfil.get("base_url", "")
            endpoint = urlsplit(base_url)
            modelo = perfil.get(f"modelo_{rol}")
            if (endpoint.scheme != "https" or endpoint.hostname != "api.deepseek.com"
                    or modelo != "deepseek-flash" or not api_disponible(perfil)):
                continue
            return ClienteAPIOnline(
                api_key=perfil["api_key"], base_url=base_url, modelo=modelo,
                temperature=None, max_tokens=perfil["max_tokens"],
                timeout=perfil["timeout"], tools=[{"type": _HERRAMIENTA}],
                parametros={"thinking": {"type": "enabled"}}, rol=rol,
            )
        except (KeyError, OSError, TypeError, ValueError):
            continue
    return None


def _referencias(respuesta):
    referencias = {}
    for anotacion in respuesta.annotations:
        if not isinstance(anotacion, dict) or anotacion.get("type") != "url_citation":
            continue
        cita = anotacion.get("url_citation")
        if not isinstance(cita, dict):
            continue
        url = cita.get("url")
        if not isinstance(url, str):
            continue
        try:
            enlace = urlsplit(url)
        except ValueError:
            continue
        if enlace.scheme not in ("http", "https") or not enlace.hostname:
            continue
        titulo = str(cita.get("title") or url).strip()
        citas = referencias.setdefault(url, (titulo, []))[1]
        inicio, fin = cita.get("start_index"), cita.get("end_index")
        if type(inicio) is int and type(fin) is int and 0 <= inicio < fin <= len(respuesta):
            fragmento = respuesta[inicio:fin].strip()
            if fragmento and fragmento not in citas:
                citas.append(fragmento)
    return referencias


def investigar_previo(tema, aviso=None):
    """Devuelve una nota con citas observadas, o una cadena vacía si no hay búsqueda."""
    cliente = _cliente_busqueda()
    if cliente is None or not tema.strip():
        return ""
    if aviso:
        aviso("Consultando la búsqueda profunda de DeepSeek…")
    try:
        respuesta = cliente.invoke([
            {"role": "system", "content": (
                "Usa la búsqueda web profunda para preparar notas breves de investigación. "
                "Prioriza fuentes primarias y conserva las citas web que respaldan cada hallazgo. "
                "Si hay cifras o fechas discrepantes, verifica el registro directo del dato "
                "y distingue periodo, unidad, alcance, versión y plataforma según corresponda. "
                "Pon primero el dato mejor respaldado de cada hecho y señala brevemente "
                "las diferencias de alcance. Entrega notas en texto en el idioma de la consulta."
            )},
            {"role": "user", "content": tema},
        ])
    except ErrorAPI:
        if aviso:
            aviso("La búsqueda previa no está disponible. Continúo con la investigación habitual.")
        return ""
    busqueda_completa = any(
        isinstance(llamada, dict) and llamada.get("type") == _HERRAMIENTA
        and llamada.get("status") == "completed"
        for paso in respuesta.server_tool_calls
        if isinstance(paso, dict) and isinstance(paso.get("calls"), list)
        for llamada in (paso.get("calls") or [])
    )
    if respuesta.incompleto or not busqueda_completa or not respuesta.strip():
        return ""
    referencias = _referencias(respuesta)
    if not referencias:
        return ""
    lineas = [respuesta.strip(), "", "Publicaciones citadas y fragmentos que respaldan:"]
    for url, (titulo, citas) in referencias.items():
        lineas.append(f"- {titulo}\nURL: {url}")
        lineas.extend(f"  Fragmento: {fragmento}" for fragmento in citas)
    if aviso:
        aviso(f"Búsqueda previa completada con {len(referencias)} publicaciones citadas.")
    return "\n".join(lineas)
