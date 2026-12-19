"""Decisiones por tarea. Los pasos normales y la verificación siguen en local."""
import re


class RutaHibrida:
    def __init__(self, config, objetivo):
        self.activa = config.get("modo_motor") == "Híbrido"
        self.restantes = max(0, min(20, int((config.get("agente") or {}).get("consultas_api", 3))))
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
