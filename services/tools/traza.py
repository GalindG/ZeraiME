"""Bus de eventos de la traza del agente (para la UI) + log JSONL persistente.

No toca Tkinter: solo acumula y reenvía eventos por un callback (la UI los
pinta con after()). El log se guarda en %APPDATA%/ZeraiME/trazas/.
"""

import json
import re
from copy import deepcopy
from datetime import datetime, timezone
import os
import threading
import time
import uuid

from services.run_context import actual
from services.tools.loop_guard import firma

_LOCK_ARCHIVO = threading.Lock()


def resumir_parametros(params, limite=150):
    """Muestra pares completos y una cuenta de los omitidos."""
    elegidos = []
    omitidos = 0
    longitud = 0
    for clave, valor in (params or {}).items():
        if str(clave).startswith("_"):
            continue
        par = f"{clave}={valor!r}"
        if longitud + len(par) + 2 > limite:
            omitidos += 1
            continue
        elegidos.append(par)
        longitud += len(par) + 2
    if omitidos:
        elegidos.append(f"… ({omitidos} parámetros omitidos)")
    return ", ".join(elegidos)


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
        self._llamadas = {}
        run = actual()
        self.session_id = run.session_id if run else uuid.uuid4().hex
        self.run_id = run.run_id if run else self.session_id
        if guardar_log:
            try:
                os.makedirs(_carpeta_trazas(), exist_ok=True)
                sid = re.sub(r"[^a-zA-Z0-9_.-]", "_", self.session_id)[:80] or self.run_id
                self._ruta = os.path.join(_carpeta_trazas(), sid + ".jsonl")
            except OSError:
                self._ruta = None

    def _entrada(self, tipo, datos):
        ts = datos.get("ts", time.time())
        return {"tipo": tipo, "ts": ts, "timestamp": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                "session_id": self.session_id, "run_id": self.run_id,
                "paso": None, "origen": "bucle", **datos}

    def _escribir(self, ev):
        if not self._ruta:
            return
        try:
            with _LOCK_ARCHIVO, open(self._ruta, "a", encoding="utf-8") as flujo:
                flujo.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
        except OSError as exc:
            print(f"[TRAZA] No se pudo guardar el evento: {exc}")

    def evento_contexto(self, tipo, datos):
        self._escribir(self._entrada(tipo, datos))

    def evento(self, tipo: str, **datos) -> dict:
        ev = self._entrada(tipo, datos)
        with self._lock:
            self.eventos.append(ev)
            self._escribir(ev)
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

    def tool_inicio(self, nombre: str, params: dict, paso=None, *, argumentos=None, id_llamada=None):
        efectivos = {k: v for k, v in (params or {}).items() if not str(k).startswith("_")}
        originales = deepcopy(efectivos if argumentos is None else argumentos)
        datos = {"herramienta": nombre, "argumentos": originales,
                 "hash_accion": firma(nombre, originales),
                 "id_llamada": id_llamada or uuid.uuid4().hex}
        self._llamadas[paso, nombre] = datos
        return self.evento("tool_inicio", nombre=nombre, params=deepcopy(efectivos), paso=paso, **datos)

    def tool_fin(self, nombre: str, ok: bool, resultado: str = "", segundos=0.0, paso=None):
        texto = str(resultado or "")
        datos = self._llamadas.pop((paso, nombre), {})
        datos.update(resultado=texto[:3000], segundos=round(segundos, 2), paso=paso)
        if len(texto) > 3000:
            datos["resultado_completo"] = texto
        datos.setdefault("herramienta", nombre)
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
        return self.evento("plan", items=deepcopy(items or []), paso=paso)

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
