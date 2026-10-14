"""Plan / checklist viva del agente (estilo todowrite), pintada en la traza."""

import re


class Plan:
    def __init__(self):
        self.items: list = []   # [{"texto": str, "hecho": bool}]

    def crear(self, items) -> list:
        if isinstance(items, str):
            items = [t for t in re.split(r"[\n;]+", items) if t.strip()]
        limpio = []
        for it in (items or []):
            if isinstance(it, dict):
                texto = str(it.get("texto", "")).strip()
                hecho = bool(it.get("hecho", False))
            else:
                texto = str(it).strip()
                # El modelo a veces re-propone el plan con marcas "[x]":
                # se respetan para no obligarle a re-marcar todo.
                hecho = bool(re.match(r"^[\-\*]?\s*\[[xX]\]", texto))
                texto = texto.lstrip("-*[]xX ").strip()
            if texto:
                limpio.append({"texto": texto, "hecho": hecho})
        self.items = limpio
        return self.items

    def marcar(self, objetivo, hecho: bool = True) -> bool:
        if isinstance(objetivo, int):
            if 0 <= objetivo < len(self.items):
                self.items[objetivo]["hecho"] = hecho
                return True
            return False
        clave = str(objetivo).strip().lower()
        if not clave:
            return False
        # 1) coincidencia exacta
        for it in self.items:
            if it["texto"].lower() == clave:
                it["hecho"] = hecho
                return True
        # 2) subcadena, pero PRIORITARIO en items pendientes: así
        #    "iniciar juego" no le pega a "reiniciar juego" ya marcado.
        for it in self.items:
            if not it["hecho"] and clave in it["texto"].lower():
                it["hecho"] = hecho
                return True
        # 3) cualquier subcadena
        for it in self.items:
            if clave in it["texto"].lower():
                it["hecho"] = hecho
                return True
        return False

    def texto(self) -> str:
        return "\n".join(
            f"[{'x' if it['hecho'] else ' '}] {it['texto']}" for it in self.items)

    def to_dict(self) -> dict:
        return {"items": list(self.items),
                "pendientes": sum(1 for it in self.items if not it["hecho"])}

    @classmethod
    def from_dict(cls, datos: dict):
        p = cls()
        if isinstance(datos, dict):
            p.crear(datos.get("items") or [])
        return p
