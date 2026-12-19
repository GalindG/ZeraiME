"""Las propuestas del modelo son datos. Los ejecutores validan su esquema."""
import json

from model.markdown_blocks import bloques_markdown
from services.run_context import comprobar, usar


def proponer_json(run, solicitud, esquema):
    from langchain_core.messages import HumanMessage, SystemMessage
    from model.constantes import MODELO_CODIGO
    from model.provider_config import api_disponible, obtener_config_api
    from services.ai_agent import _generacion_lock, _invocar_con_stream, _obtener_llm

    with usar(run):
        if run.config.get("modo_api_codigo") and not api_disponible(obtener_config_api("codigo")):
            raise ValueError("Configura el perfil API de código para esta acción.")
        api = run.config.get("modo_api_codigo")
        modelo = (run.config.get("agente") or {}).get("modelo_codigo") or MODELO_CODIGO
        llm = _obtener_llm(modelo, 0, max_tokens=900, num_ctx=4096, forzar_local=not api,
                           rol_explicito="codigo" if api else None)
        from services.local_model import ClienteLocal
        if isinstance(llm, ClienteLocal):
            from services.ollama_launcher import preparar_modelo_para_turno
            preparar_modelo_para_turno(modelo, llm.kwargs["base_url"],
                                        debe_detenerse=run.cancel_event.is_set)
            llm = llm.con_formato("json")
        mensajes = [
            SystemMessage(content="Devuelve un único objeto JSON válido, con este esquema. "
                "La propuesta queda pendiente de decisión del usuario.\n" + esquema),
            HumanMessage(content=solicitud),
        ]
        with _generacion_lock:
            comprobar()
            resultado = _invocar_con_stream(llm, mensajes, lambda _: None, run.cancel_event.is_set)
        if resultado.incompleto:
            raise ValueError(resultado.error or "La propuesta no se completó.")
        bloques = [b.texto for b in bloques_markdown(resultado) if b.lenguaje in ("", "json")]
        propuesta = json.loads(bloques[0] if len(bloques) == 1 else resultado)
        if not isinstance(propuesta, dict):
            raise ValueError("La propuesta tiene que ser un objeto JSON.")
        return propuesta
