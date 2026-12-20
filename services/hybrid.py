"""Decisiones por tarea. Los pasos normales y la verificación siguen en local."""
import re

from model.runtime_settings import limite_peticiones


class RutaHibrida:
    def __init__(self, config, objetivo):
        self.objetivo = objetivo or ""
        self.activa = config.get("modo_motor") == "Híbrido"
        self.restantes = limite_peticiones(config, True)
        self.compleja = bool(re.search(
            r"arquitectura|migraci[oó]n|refactor|concurren|multiplataforma|multiarchivo|"
            r"base de datos|backend|frontend", objetivo or "", re.I))
        self.paso = 0
        self.ultima = -4

    def delegar(self, atascado):
        self.paso += 1
        if not self.activa or not self.restantes or self.paso - self.ultima < 3:
            return False
        if not (atascado or (self.compleja and self.paso == 1)):
            return False
        self.restantes -= 1
        self.ultima = self.paso
        return True

    def consultar(self, mensajes, prompt, atascado, restringida, salida,
                  cliente, instrucciones, generar, avisar):
        """Reutilizar el mismo catálogo y volver al modelo local ante un fallo."""
        from model.constantes import MODELO_CODIGO
        from services.api_client import ErrorAPI
        from services.context_budget import preparar_contexto
        from services.local_actions import ACCIONES_NUCLEO, ACCIONES_DE_PROGRESO
        import requests
        try:
            remoto = cliente(MODELO_CODIGO, 0.2, max_tokens=min(4096, salida),
                             rol_explicito="codigo")
            permitidas = (ACCIONES_DE_PROGRESO if atascado else ACCIONES_NUCLEO) - {restringida}
            guia = instrucciones(es_api=False, guiado=False, solo=permitidas)
            contexto = [dict(m, content=guia) if m.get("role") == "system" and m.get("content") == prompt
                        else m for m in mensajes]
            contexto = preparar_contexto(contexto, min(16384, remoto.context_window),
                                         remoto.max_tokens, objetivo=self.objetivo)
            if avisar:
                motivo = "desbloquear" if atascado else "planificar"
                avisar({"tipo": "aviso", "texto": f"Híbrido · API para {motivo}"})
            resultado = generar(remoto, contexto)
            if not getattr(resultado, "incompleto", False):
                return resultado
        except (ErrorAPI, ValueError, requests.RequestException):
            self.restantes = 0
        if avisar:
            avisar({"tipo": "aviso", "texto": "Sin respuesta API utilizable. Continúo en local."})
        return None
