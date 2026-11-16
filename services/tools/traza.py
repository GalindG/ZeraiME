"""Bus de eventos de la traza del agente (para la UI) + log JSONL persistente.

No toca Tkinter: solo acumula y reenvía eventos por un callback (la UI los
pinta con after()). El log se guarda en %APPDATA%/ZeraiME/trazas/.
"""

import json
import os
import threading
import time
import uuid


def _carpeta_trazas() -> str:
    base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ZeraiME")
    return os.path.join(base, "trazas")


class Traza:
    def __init__(self, emitir=None, guardar_log: bool = True):
        self._emitir = emitir
        self._guardar_log = guardar_log
        self.eventos: list = []
        self._lock = threading.Lock()
        self._ruta = None
        if guardar_log:
            try:
                os.makedirs(_carpeta_trazas(), exist_ok=True)
                self._ruta = os.path.join(
                    _carpeta_trazas(),
                    time.strftime("%Y-%m-%d_%H%M%S") + "_" + uuid.uuid4().hex[:10] + ".jsonl")
            except OSError:
                self._ruta = None

    def evento(self, tipo: str, **datos) -> dict:
        ev = {"tipo": tipo, "ts": time.time()}
        ev.update(datos)
        with self._lock:
            self.eventos.append(ev)
        if self._ruta:
            try:
                with open(self._ruta, "a", encoding="utf-8") as f:
                    f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            except OSError:
                pass
        if tipo in ('plan', 'archivo', 'verificacion', 'fase'):
            from services.session_checkpoint import actualizar
            if tipo == 'plan':
                actualizar(plan={'items': datos.get('items') or []})
            elif tipo == 'verificacion':
                actualizar(ultima_verificacion={'ok': datos.get('ok'), 'detalle': datos.get('detalle')})
        if self._emitir:
            try:
                self._emitir(ev)
            except Exception:
                pass
        try:
            from services.sessions import hooks
            hooks.evento_actual(tipo, **datos)
        except Exception:
            pass
        return ev

    # Atajos semánticos para que el bucle no repita strings.
    def pensamiento(self, texto: str, paso=None):
        return self.evento("pensamiento", texto=texto or "", paso=paso)

    def tool_inicio(self, nombre: str, params: dict, paso=None):
        return self.evento("tool_inicio", nombre=nombre, params=params or {}, paso=paso)

    def tool_fin(self, nombre: str, ok: bool, resultado: str = "", segundos=0.0,
                 paso=None):
        texto = str(resultado or "")
        datos = {
            "resultado": texto[:3000],
            "segundos": round(segundos, 2),
            "paso": paso,
        }
        if len(texto) > 3000:
            datos["resultado_completo"] = texto
        return self.evento("tool_fin", nombre=nombre, ok=bool(ok), **datos)

    def diff(self, archivo: str, lineas: list, paso=None):
        return self.evento("diff", archivo=archivo, lineas=lineas or [], paso=paso)

    def archivo(self, accion: str, nombre: str, agregadas: int = 0,
                eliminadas: int = 0, paso=None):
        """Un archivo del workspace fue creado/editado (la UI pinta tarjeta)."""
        return self.evento("archivo", accion=accion, nombre=nombre or "",
                           agregadas=int(agregadas), eliminadas=int(eliminadas),
                           paso=paso)

    def plan(self, items: list, paso=None):
        return self.evento("plan", items=items or [], paso=paso)

    def verificacion(self, ok: bool, detalle: str = "", paso=None):
        return self.evento("verificacion", ok=bool(ok), detalle=detalle or "",
                           paso=paso)

    def iteracion(self, numero: int, detalle: str = "", paso=None):
        return self.evento("iteracion", numero=numero, detalle=detalle or "",
                           paso=paso)

    def contexto(self, texto: str = "", paso=None):
        return self.evento("contexto", texto=texto or "", paso=paso)

    def aviso(self, texto: str = "", paso=None):
        return self.evento("aviso", texto=texto or "", paso=paso)

    def fin(self, respuesta: str = "", pasos: int = 0):
        return self.evento("fin", respuesta=(respuesta or "")[:3000], pasos=pasos)
