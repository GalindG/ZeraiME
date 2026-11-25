"""Plan persistente del agente y sus transiciones comprobadas."""

import json
import re

ESTADOS = ("pendiente", "en_progreso", "hecho", "bloqueado")
TIPOS = ("creacion", "verificacion", "apertura")
MARCAS = {"pendiente": " ", "en_progreso": "~", "hecho": "x", "bloqueado": "!"}


class Plan:
    def __init__(self):
        self.items = []

    def crear(self, items):
        self.items = self._parsear(items)
        return self.items

    def actualizar(self, items):
        existentes = {self._clave(item["texto"]): item for item in self.items}
        siguiente = max((item["id"] for item in self.items), default=0) + 1
        for nuevo in self._parsear(items):
            clave = self._clave(nuevo["texto"])
            if clave in existentes:
                anterior = existentes[clave]
                if nuevo["hecho"] and not anterior["tipo"]:
                    self._poner_estado(anterior, "hecho")
                continue
            nuevo["id"] = siguiente
            siguiente += 1
            self.items.append(nuevo)
            existentes[clave] = nuevo
        return self.items

    def reemplazar(self, items):
        return self.crear(items)

    def eliminar(self):
        self.items = []
        return self.items

    @staticmethod
    def _clave(texto):
        return str(texto or "").strip().casefold()

    def _parsear(self, items):
        if isinstance(items, str):
            cadena = items.strip()
            try:
                datos = json.loads(cadena) if cadena.startswith("[") else None
            except ValueError:
                datos = None
            items = datos if isinstance(datos, list) else re.split(r"[\n;]+", cadena)
        limpio, usados = [], set()
        for it in items or ():
            if isinstance(it, dict):
                texto = str(it.get("descripcion") or it.get("texto") or "").strip()
                estado = it.get("estado")
                tipo = it.get("tipo")
                identificador = it.get("id")
                evidencia = it.get("evidencia")
                hecho = bool(it.get("hecho"))
            else:
                texto = str(it).strip()
                hecho = bool(re.match(r"^[\-\*]?\s*\[[xX]\]", texto))
                texto = re.sub(r"^[\-\*]?\s*\[[ xX]\]\s*", "", texto).lstrip("-* ").strip()
                estado = tipo = identificador = evidencia = None
            if not texto:
                continue
            if type(identificador) is not int or identificador < 1 or identificador in usados:
                identificador = max(usados, default=0) + 1
            usados.add(identificador)
            if estado not in ESTADOS:
                estado = "hecho" if hecho else "pendiente"
            limpio.append({"id": identificador, "texto": texto, "descripcion": texto,
                           "estado": estado, "hecho": estado == "hecho",
                           "tipo": tipo if tipo in TIPOS else None,
                           "evidencia": evidencia if isinstance(evidencia, dict) else None})
        return limpio

    def por_id(self, identificador):
        return next((it for it in self.items if it["id"] == identificador), None)

    def buscar(self, objetivo):
        if isinstance(objetivo, int):
            return self.items[objetivo] if 0 <= objetivo < len(self.items) else None
        clave = self._clave(objetivo)
        if not clave:
            return None
        exacto = next((it for it in self.items if clave == self._clave(it["texto"])), None)
        candidatos = [it for it in self.items if clave in self._clave(it["texto"])]
        return exacto or next((it for it in candidatos if not it["hecho"]), None) or next(iter(candidatos), None)

    @staticmethod
    def _poner_estado(item, estado):
        item["estado"] = estado
        item["hecho"] = estado == "hecho"
        if not item["hecho"]:
            item["evidencia"] = None

    def marcar(self, objetivo, hecho=True):
        item = self.buscar(objetivo)
        if item is None or (hecho and item["tipo"] and not item["evidencia"]):
            return False
        self._poner_estado(item, "hecho" if hecho else "pendiente")
        return True

    def transicion(self, identificador, estado, tipo, evidencia=None):
        item = self.por_id(identificador)
        if not item:
            return False, f"No existe el paso {identificador}."
        if estado not in ESTADOS or tipo not in TIPOS:
            return False, "Indica un estado y un tipo del catálogo."
        if estado == "hecho" and not evidencia:
            return False, "Falta evidencia observada para marcar el paso como hecho."
        self._poner_estado(item, estado)
        item["tipo"] = tipo
        item["evidencia"] = evidencia if estado == "hecho" else None
        return True, f"Paso {identificador}: {estado}."

    def texto(self):
        return "\n".join(f"[{MARCAS[it['estado']]}] {it['id']}. {it['texto']}" for it in self.items)

    def to_dict(self):
        return {"items": [dict(item) for item in self.items],
                "pendientes": sum(1 for item in self.items if not item["hecho"])}

    @classmethod
    def from_dict(cls, datos):
        plan = cls()
        plan.crear(datos.get("items") or [] if isinstance(datos, dict) else datos or [])
        return plan
