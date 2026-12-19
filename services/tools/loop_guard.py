"""Decisiones del guard de progreso. Las observaciones ya llegan medidas."""

import hashlib
import json
import re
from collections import Counter, deque
from dataclasses import dataclass
from difflib import SequenceMatcher

_HASH = re.compile(r"\b[0-9a-f]{12,64}\b", re.I)
_NUMERO = re.compile(r"\d+")
_ESPACIOS = re.compile(r"\s+")


def normalizar(texto):
    return _ESPACIOS.sub(" ", _NUMERO.sub("#", _HASH.sub("#", str(texto or "")))).strip()


def firma(nombre, argumentos):
    datos = json.dumps(argumentos, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(f"{nombre}:{normalizar(datos)}".encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Accion:
    nombre: str
    argumentos: dict
    resultado: str = ""
    error: bool = False
    escritura_shell: bool = False

    @property
    def firma(self):
        return firma(self.nombre, self.argumentos)


@dataclass(frozen=True)
class Decision:
    nivel: int
    paso: int
    motivo: str
    herramienta: str


class LoopGuard:
    def __init__(self, ajustes):
        self.ajustes = ajustes
        self.ventana = deque(maxlen=ajustes["ventana"])
        self.decision = None
        self.ultimo_progreso = 0
        self.bloquear_escritura = False

    def restringida(self, paso):
        decision = self.decision
        if (decision is None or decision.nivel != 2
                or paso > decision.paso + self.ajustes["pasos_restriccion"]):
            return ""
        return decision.herramienta

    def observar(self, paso, acciones, progreso=False, construccion=False):
        # Reintentar la misma creación no justifica consumir todo el presupuesto.
        lote = tuple(json.dumps(a.argumentos, sort_keys=True, default=str) for a in acciones if a.nombre == "crear")
        if not progreso and lote and all(a.nombre == "crear" for a in acciones):
            if lote == getattr(self, "_creacion", None):
                self._repetidas += 1
                if self._repetidas >= 3:
                    self.decision = Decision(3, paso, "Creación idéntica sin avance", "crear")
                    return self.decision
            else:
                self._repetidas = 0
        else:
            self._repetidas = 0
        self._creacion = lote
        if progreso:
            self.ventana.clear()
            self.ultimo_progreso = paso
            self.decision = None
            return None
        if not acciones:
            return None
        self.ventana.append(tuple(acciones))
        if self.decision:
            anterior = self.decision
            espera = paso - anterior.paso
            if anterior.nivel == 1 and espera >= self.ajustes["pasos_aviso"]:
                nivel = 2
            elif anterior.nivel == 2 and espera >= self.ajustes["pasos_aborto"]:
                nivel = 3
            else:
                return None
            self.decision = Decision(nivel, paso, anterior.motivo, anterior.herramienta)
            return self.decision

        motivo, culpable = self._patron()
        if not motivo and construccion and paso - self.ultimo_progreso >= self.ajustes["pasos_sin_avance"]:
            motivo, culpable = "Falta de avance comprobable", acciones[-1].nombre
        if not motivo:
            return None
        if any(a.escritura_shell for grupo in self.ventana for a in grupo):
            culpable = "ejecutar"
        self.bloquear_escritura = True
        self.decision = Decision(1, paso, motivo, culpable)
        return self.decision

    def _patron(self):
        pasos = list(self.ventana)
        acciones = [a for grupo in pasos for a in grupo]
        n = self.ajustes["repeticiones"]
        secuencia = [tuple(a.firma for a in grupo) for grupo in pasos]
        for periodo in (1, 2, 3):
            ultimas = secuencia[-n * periodo:]
            if len(ultimas) == n * periodo and ultimas == ultimas[-periodo:] * n:
                return f"Ciclo de período {periodo}", acciones[-1].nombre
        errores = Counter((a.nombre, normalizar(a.resultado)) for a in acciones if a.error)
        for (nombre, _), cantidad in errores.items():
            if cantidad >= n:
                return f"Mismo error {cantidad} veces", nombre
        # Una llamada paralela repetida solo suma una vez por paso.
        repetidas = Counter(sig for grupo in secuencia for sig in set(grupo))
        if repetidas:
            clave, cantidad = repetidas.most_common(1)[0]
            if cantidad >= n:
                nombre = next(a.nombre for a in acciones if a.firma == clave)
                return f"Acción repetida {cantidad} veces", nombre
        if len(pasos) >= n:
            candidatas = [grupo[-1] for grupo in pasos[-n:]]
            if len({a.nombre for a in candidatas}) == 1:
                textos = [normalizar(json.dumps(a.argumentos, sort_keys=True, default=str))[:2048]
                          for a in candidatas]
                if all(SequenceMatcher(None, a, b).ratio() > self.ajustes["similitud"]
                       for a, b in zip(textos, textos[1:])):
                    return "Variaciones de la misma acción", candidatas[-1].nombre
        return "", ""
