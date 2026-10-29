"""Plan / checklist viva del agente (estilo todowrite), pintada en la traza."""

import re


class Plan:
    def __init__(self):
        self.items: list = []   # [{"texto": str, "hecho": bool}]

    def crear(self, items) -> list:
        self.items = self._parsear(items)
        return self.items

    def actualizar(self, items) -> list:
        """Fusiona un plan nuevo con el actual sin borrar pendientes.

        - Conserva los pasos existentes y su estado hecho/pendiente.
        - Añade los pasos nuevos que no estaban.
        - Si un paso existente llega con [x], lo marca hecho.
        """
        nuevos = self._parsear(items)
        if not self.items:
            self.items = nuevos
            return self.items
        existentes = {}
        for it in self.items:
            existentes[self._clave(it["texto"])] = it
        for n in nuevos:
            clave = self._clave(n["texto"])
            if clave in existentes:
                if n.get("hecho"):
                    existentes[clave]["hecho"] = True
            else:
                self.items.append(n)
        return self.items

    def reemplazar(self, items) -> list:
        return self.crear(items)

    def eliminar(self) -> list:
        self.items = []
        return self.items

    @staticmethod
    def _clave(texto: str) -> str:
        return str(texto or "").strip().lower()

    def _parsear(self, items) -> list:
        if isinstance(items, str):
            items = [t for t in re.split(r"[\n;]+", items) if t.strip()]
        limpio = []
        for it in (items or []):
            if isinstance(it, dict):
                texto = str(it.get("texto", "")).strip()
                hecho = bool(it.get("hecho", False))
            else:
                texto = str(it).strip()
                hecho = bool(re.match(r"^[\-\*]?\s*\[[xX]\]", texto))
                texto = re.sub(r"^[\-\*]?\s*\[[ xX]\]\s*", "", texto)
                texto = texto.lstrip("-* ").strip()
            if texto:
                limpio.append({"texto": texto, "hecho": hecho})
        return limpio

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
