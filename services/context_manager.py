"""Presupuesto, compactación y truncado del contexto para modelos API.

La capa es deliberadamente independiente de la UI y de los modelos locales.
Solo se activa cuando el llamador construye un ``GestorContexto`` para una
ejecución API. Las tools siguen devolviendo su texto normal; esta capa decide
qué parte entra en el historial del modelo y qué parte queda en disco.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
import re
import time
from pathlib import Path

from services.context_budget import estimar_tokens


DEFAULTS = {
    "ventana": 1_000_000,
    "reserva_salida": 65_536,
    "umbral_compactacion": 0.78,
    "limite_salida_tool": 8_000,
    "tokens_salida_protegidos": 40_000,
    "max_resumen": 2_000,
    "turnos_resumen_incremental": 6,
    "mensajes_recientes": 10,
    "tokens_imagen": 1_024,
    "max_cache_mb": 128,
}

# Las confirmaciones pendientes nunca se podan ni se resumen hasta resolverse.
TOOLS_CONFIRMACION = frozenset({
    "eliminar", "instalar", "descargar", "finalizar_proceso",
    "ui_escritorio", "organizar_archivos", "archivos_renombrar",
    "office_editar",
})

TOOLS_COLA = frozenset({
    "ejecutar", "probar", "ui_web", "capturar_pagina", "ui_escritorio",
    "office_editar", "diagnosticar",
})

LIMITES_POR_TOOL = {
    "leer": 7_000,
    "documento_leer": 7_000,
    "buscar": 5_000,
    "localizar": 4_000,
    "simbolos": 4_000,
    "buscar_archivos": 5_000,
    "ejecutar": 8_000,
    "probar": 8_000,
    "verificar": 5_000,
    "ejecutar_python": 5_000,
    "investigar": 7_000,
    "buscar_web": 5_000,
    "leer_web": 5_000,
    "http_request": 5_000,
    "sql_ejecutar": 3_000,
    "excel": 6_000,
    "procesos": 3_000,
    "diagnosticar": 4_000,
    "capturar_pantalla": 3_000,
    "capturar_pagina": 4_000,
}


@dataclass
class PoliticaContexto:
    ventana: int = DEFAULTS["ventana"]
    reserva_salida: int = DEFAULTS["reserva_salida"]
    umbral_compactacion: float = DEFAULTS["umbral_compactacion"]
    limite_salida_tool: int = DEFAULTS["limite_salida_tool"]
    tokens_salida_protegidos: int = DEFAULTS["tokens_salida_protegidos"]
    max_resumen: int = DEFAULTS["max_resumen"]
    turnos_resumen_incremental: int = DEFAULTS["turnos_resumen_incremental"]
    mensajes_recientes: int = DEFAULTS["mensajes_recientes"]
    tokens_imagen: int = DEFAULTS["tokens_imagen"]
    max_cache_mb: int = DEFAULTS["max_cache_mb"]

    @classmethod
    def desde_perfil(cls, perfil=None):
        perfil = dict(perfil or {})
        cfg = dict(perfil.get("contexto") or {})
        ventana = int(perfil.get("context_window") or cfg.get("ventana")
                      or DEFAULTS["ventana"])
        salida = int(perfil.get("max_tokens") or DEFAULTS["reserva_salida"])
        # Reservar como máximo la salida solicitada; nunca reservar la ventana.
        reserva = int(cfg.get("reserva_salida") or min(salida, ventana // 4))
        valores = {
            "ventana": max(2048, ventana),
            "reserva_salida": max(256, min(reserva, ventana // 2)),
            "umbral_compactacion": float(cfg.get(
                "umbral_compactacion", DEFAULTS["umbral_compactacion"])),
            "limite_salida_tool": int(cfg.get(
                "limite_salida_tool", DEFAULTS["limite_salida_tool"])),
            "tokens_salida_protegidos": int(cfg.get(
                "tokens_salida_protegidos", DEFAULTS["tokens_salida_protegidos"])),
            "max_resumen": int(cfg.get("max_resumen", DEFAULTS["max_resumen"])),
            "turnos_resumen_incremental": int(cfg.get(
                "turnos_resumen_incremental",
                DEFAULTS["turnos_resumen_incremental"])),
            "mensajes_recientes": int(cfg.get(
                "mensajes_recientes", DEFAULTS["mensajes_recientes"])),
            "tokens_imagen": int(cfg.get("tokens_imagen",
                                         DEFAULTS["tokens_imagen"])),
            "max_cache_mb": int(cfg.get("max_cache_mb",
                                        DEFAULTS["max_cache_mb"])),
        }
        valores["umbral_compactacion"] = min(
            0.95, max(0.5, valores["umbral_compactacion"]))
        return cls(**valores)


def _texto_mensaje(mensaje):
    contenido = mensaje.get("content", "") if isinstance(mensaje, dict) else mensaje
    if isinstance(contenido, list):
        partes = []
        for parte in contenido:
            if isinstance(parte, dict):
                if parte.get("type") in ("image_url", "input_image"):
                    partes.append("[imagen]")
                else:
                    partes.append(str(parte.get("text") or ""))
            else:
                partes.append(str(parte))
        return "\n".join(partes)
    return str(contenido or "")


def _hash(texto):
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


def _recortar_texto(texto, max_tokens, *, cola=False, cabecera=""):
    texto = str(texto or "")
    if estimar_tokens(texto) <= max_tokens:
        return texto
    # 3.2 caracteres/token es conservador para español y código.
    max_chars = max(400, int(max_tokens * 3.2))
    if cola:
        cabeza = max_chars // 4
        cola_chars = max_chars - cabeza
        return (cabecera + "\n" + texto[:cabeza]
                + "\n[...salida truncada...]\n"
                + texto[-cola_chars:])
    return cabecera + "\n" + texto[:max_chars] + "\n[...salida truncada...]"


class GestorContexto:
    """Estado de contexto de una sesión API."""

    def __init__(self, politica=None, *, workspace=None, session_id=None,
                 resumir_cb=None, emitir=None):
        self.politica = politica or PoliticaContexto()
        self.workspace = workspace or self._workspace()
        self.session_id = session_id or self._session_id()
        self.resumir_cb = resumir_cb
        self.emitir = emitir
        self._resumen = ""
        self._firma_resumen = ""
        self._turnos = 0
        self._factor = 1.0
        self._ultimo_estimado = 0
        self._cache_root = Path(self.workspace) / "cache"
        self._estado_path = (self._cache_root / "context"
                             / self._sid_seguro() / "estado.json")
        self._eventos_path = self._estado_path.with_name("eventos.jsonl")
        self._cargar_estado()

    @staticmethod
    def _workspace():
        try:
            from utils.workspace import ruta_base
            return ruta_base()
        except Exception:
            return os.getcwd()

    @staticmethod
    def _session_id():
        try:
            from services.run_context import actual
            run = actual()
            return run.session_id if run else "default"
        except Exception:
            return "default"

    def _sid_seguro(self):
        limpio = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(self.session_id or "default"))
        return limpio[:80] or "default"

    def _cargar_estado(self):
        try:
            datos = json.loads(self._estado_path.read_text(encoding="utf-8"))
        except Exception:
            datos = {}
        if isinstance(datos, dict):
            self._resumen = str(datos.get("resumen") or "")
            self._firma_resumen = str(datos.get("firma") or "")
            self._turnos = int(datos.get("turnos") or 0)
            self._factor = float(datos.get("factor") or 1.0)

    def _guardar_estado(self):
        try:
            self._estado_path.parent.mkdir(parents=True, exist_ok=True)
            self._estado_path.write_text(json.dumps({
                "resumen": self._resumen,
                "firma": self._firma_resumen,
                "turnos": self._turnos,
                "factor": self._factor,
                "actualizado": time.time(),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def evento(self, tipo, **datos):
        entrada = {"tipo": tipo, "ts": time.time(), **datos}
        try:
            self._eventos_path.parent.mkdir(parents=True, exist_ok=True)
            with self._eventos_path.open("a", encoding="utf-8") as flujo:
                flujo.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        except OSError:
            pass
        try:
            from services.sessions import hooks
            hooks.evento(self.session_id, "contexto_" + str(tipo), **datos)
        except Exception:
            pass
        if self.emitir:
            try:
                self.emitir({"tipo": "contexto", "texto": self._texto_evento(tipo, datos)})
            except Exception:
                pass
        print("[CTX] " + self._texto_evento(tipo, datos))

    @staticmethod
    def _texto_evento(tipo, datos):
        piezas = [tipo]
        for clave in ("tokens", "antes", "despues", "tool", "cache", "motivo"):
            if datos.get(clave) is not None:
                piezas.append(f"{clave}={datos[clave]}")
        return " ".join(str(p) for p in piezas)

    def reset(self):
        self._resumen = ""
        self._firma_resumen = ""
        self._turnos = 0
        self._guardar_estado()

    def _t(self, value):
        return max(1, int(estimar_tokens(value) * self._factor))

    def registrar_usage(self, usage):
        """Registra tokens reales y calibra el estimador para el siguiente turno."""
        usage = dict(usage or {})
        if not usage:
            return
        real = int(usage.get("prompt_tokens") or 0)
        if real > 0 and self._ultimo_estimado > 0:
            ratio = real / max(1, self._ultimo_estimado)
            nuevo = 0.8 * self._factor + 0.2 * ratio
            self._factor = min(1.5, max(0.5, nuevo))
            self._guardar_estado()
        self.evento("usage",
                    tokens=real,
                    antes=usage.get("prompt_cache_hit_tokens"),
                    despues=usage.get("prompt_cache_miss_tokens"),
                    motivo=f"completion={usage.get('completion_tokens', 0)} "
                           f"factor={self._factor:.2f}")
        try:
            from services.sessions import hooks
            hooks.usage(self.session_id, usage, self._ultimo_estimado)
        except Exception:
            pass

    def medir(self, mensajes, tools=None):
        system = sum(self._t(m) for m in mensajes
                     if isinstance(m, dict) and m.get("role") == "system")
        tool_results = sum(self._t(m) for m in mensajes
                           if isinstance(m, dict) and m.get("role") == "tool")
        resto = sum(self._t(m) for m in mensajes
                    if not isinstance(m, dict) or m.get("role") not in ("system", "tool"))
        tools_tokens = self._t(tools or [])
        return {
            "fija": system + tools_tokens,
            "tools": tools_tokens,
            "memoria": system,
            "tools_salida": tool_results,
            "reciente": resto,
            "total": system + tool_results + resto + tools_tokens,
        }

    def limite_entrada(self, tools=None):
        return max(512, int(self.politica.ventana
                            * self.politica.umbral_compactacion)
                   - self.politica.reserva_salida
                   - self._t(tools or []) - 256)

    def _grupos_recientes(self, mensajes, n):
        """Corta por grupos para no separar assistant.tool_calls de sus tools."""
        if n <= 0 or not mensajes:
            return len(mensajes)
        grupos = []
        for i, mensaje in enumerate(mensajes):
            if (isinstance(mensaje, dict) and mensaje.get("role") == "tool"
                    and grupos and mensajes[grupos[-1][0]].get("tool_calls")):
                grupos[-1].append(i)
            else:
                grupos.append([i])
        conservados = 0
        inicio = len(mensajes)
        for grupo in reversed(grupos):
            if conservados >= n:
                break
            inicio = grupo[0]
            conservados += len(grupo)
        return inicio

    def _resumen_emergencia(self, mensajes, objetivo=""):
        lineas = []
        if objetivo:
            lineas.append("Objetivo: " + str(objetivo)[:500])
        for mensaje in mensajes[-40:]:
            rol = mensaje.get("role", "?") if isinstance(mensaje, dict) else "?"
            texto = _texto_mensaje(mensaje).strip()
            if not texto:
                continue
            texto = re.sub(r"\s+", " ", texto)
            if rol == "tool":
                lineas.append("- Resultado de herramienta: " + texto[:180])
            elif rol == "assistant":
                lineas.append("- Decisión/respuesta: " + texto[:220])
            elif rol == "user":
                lineas.append("- Petición: " + texto[:220])
        return ("## Objetivo\n" + (str(objetivo)[:500] or "Continuar la tarea") +
                "\n\n## Hechos confirmados\n" + "\n".join(lineas[-30:]) +
                "\n\n## Decisiones\nConservar las acciones ya ejecutadas.\n"
                "\n## Archivos y rutas\nVer cache/plan.json y cache/notas.json.\n"
                "\n## Errores y soluciones\nNinguno resumido todavía.\n"
                "\n## Pendientes\nContinuar la tarea actual.\n"
                "\n## Fuentes\nVer cache/web/ y cache/notas.json.\n")[:self.politica.max_resumen * 4]

    def _resumir(self, mensajes, objetivo=""):
        firma = _hash("\n".join(_texto_mensaje(m) for m in mensajes))[:24]
        if self._resumen and firma == self._firma_resumen:
            return self._resumen
        contenido = "\n\n".join(
            f"[{m.get('role', '?')}] {_texto_mensaje(m)}"
            for m in mensajes if isinstance(m, dict))
        contenido = _recortar_texto(
            contenido, max(2000, self.politica.max_resumen * 8),
            cabecera="Historial antiguo a resumir:")
        resumen = ""
        if self.resumir_cb:
            prompt = (
                "Resume el siguiente historial para continuar la tarea sin "
                "perder información. Formato fijo:\n"
                "## Objetivo\n## Hechos confirmados\n## Decisiones\n"
                "## Archivos y rutas con estado\n## Errores y soluciones\n"
                "## Pendientes\n## Fuentes (URLs)\n"
                "Conserva cifras, nombres, fechas, rutas y URLs exactas. "
                "No inventes. Máximo " + str(self.politica.max_resumen) + " tokens.\n\n"
                "Objetivo actual: " + str(objetivo or "") + "\n\n" + contenido
            )
            try:
                resumen = str(self.resumir_cb(prompt) or "").strip()
            except Exception as exc:
                self.evento("resumen_fallo", motivo=type(exc).__name__)
                resumen = ""
        if not resumen:
            resumen = self._resumen_emergencia(mensajes, objetivo)
        if estimar_tokens(resumen) > self.politica.max_resumen:
            resumen = _recortar_texto(resumen, self.politica.max_resumen)
        self._resumen = resumen
        self._firma_resumen = firma
        self._guardar_estado()
        self.evento("resumen", tokens=estimar_tokens(resumen))
        try:
            from services.sessions import hooks
            hooks.resumen(self.session_id, resumen, motivo="incremental",
                          tokens=estimar_tokens(resumen))
        except Exception:
            pass
        return resumen

    def resumir_fase(self, objetivo, hecho):
        """Resumen de cierre de fase disparado por el código, sin otra llamada API."""
        hecho = str(hecho or "").strip()
        if not hecho:
            return
        if not self._resumen:
            self._resumen = ("## Objetivo\n" + str(objetivo or "")[:500]
                             + "\n\n## Hechos confirmados\n")
        elif "## Fases completadas" not in self._resumen:
            self._resumen += "\n\n## Fases completadas\n"
        self._resumen += "- " + hecho[:500] + "\n"
        if estimar_tokens(self._resumen) > self.politica.max_resumen:
            self._resumen = _recortar_texto(
                self._resumen, self.politica.max_resumen)
        self._guardar_estado()
        self.evento("resumen_fase", tokens=estimar_tokens(hecho))
        try:
            from services.sessions import hooks
            hooks.resumen(self.session_id, self._resumen, motivo="fase",
                          tokens=estimar_tokens(self._resumen), fase=hecho[:200])
        except Exception:
            pass

    def podar_salidas(self, mensajes, protegidos=None):
        """Sustituye resultados de tools antiguos; conserva llamada y argumentos."""
        protegidos = set(protegidos or ())
        mensajes = [dict(m) for m in mensajes]
        indices = []
        for i, mensaje in enumerate(mensajes):
            if mensaje.get("role") == "tool":
                indices.append(i)
        # Proteger los resultados más recientes y las confirmaciones pendientes.
        usados = 0
        conservar = set()
        for i in reversed(indices):
            contenido = _texto_mensaje(mensajes[i])
            nombre = self._nombre_tool(mensajes, i)
            if nombre in protegidos or contenido in protegidos:
                conservar.add(i)
                continue
            costo = estimar_tokens(contenido)
            if usados + costo <= self.politica.tokens_salida_protegidos:
                conservar.add(i)
                usados += costo
            else:
                cache_id = self._cachear_salida(nombre, {}, contenido)
                mensajes[i]["content"] = (
                    f"[salida omitida: {nombre}; {len(contenido)} caracteres; "
                    f"usa leer_cache(id='{cache_id}', offset, limit) para releerla]"
                )
                if i in conservar:
                    conservar.discard(i)
                self.evento("poda", tool=nombre, cache=cache_id,
                            tokens=costo)
        return mensajes

    @staticmethod
    def _nombre_tool(mensajes, indice):
        for j in range(indice - 1, -1, -1):
            if mensajes[j].get("role") == "assistant":
                calls = mensajes[j].get("tool_calls") or []
                for call in calls:
                    if call.get("id") == mensajes[indice].get("tool_call_id"):
                        return (call.get("function") or {}).get("name") or "tool"
                break
        return "tool"

    def preparar(self, mensajes, tools=None, objetivo="", forzar=False):
        mensajes = [dict(m) for m in (mensajes or [])]
        if not mensajes:
            return mensajes
        self._turnos += 1
        before = sum(self._t(m) for m in mensajes) + self._t(tools or [])
        self._ultimo_estimado = before
        limite = self.limite_entrada(tools)
        incremental = (not forzar
                       and self._turnos % max(1, self.politica.turnos_resumen_incremental) == 0
                       and before > limite * 0.45
                       and len(mensajes) > self.politica.mensajes_recientes + 4)
        if before <= limite and not forzar and not incremental:
            if before > limite * 0.6:
                self.evento("presupuesto", tokens=before, antes=before,
                            despues=before)
            return mensajes

        mensajes = self.podar_salidas(mensajes)
        recientes_n = max(2, self.politica.mensajes_recientes)
        inicio = self._grupos_recientes(mensajes, recientes_n)
        antiguos = mensajes[:inicio]
        recientes = mensajes[inicio:]
        # Conservar system fijos y el objetivo vigente.
        fijos = [m for m in antiguos if m.get("role") == "system"][:2]
        if not fijos:
            fijos = [m for m in mensajes if m.get("role") == "system"][:2]
        # Plan, notas, objetivo original y recuperación no se pierden nunca.
        marcas_memoria = ("PLAN GUARDADO", "NOTAS DEL PROYECTO",
                          "MEMORIA DEL PROYECTO", "Objetivo original del proyecto",
                          "RECUPERACIÓN", "RESUMEN ACUMULADO")
        for mensaje in antiguos:
            if mensaje.get("role") != "system":
                continue
            contenido = str(mensaje.get("content", ""))
            if (any(marca in contenido for marca in marcas_memoria)
                    and mensaje not in fijos
                    and not contenido.startswith("RESUMEN ACUMULADO")):
                fijos.append(mensaje)
        resto_antiguo = [m for m in antiguos if m not in fijos]
        resumen = self._resumir(resto_antiguo, objetivo) if resto_antiguo else self._resumen
        resultado = list(fijos)
        if resumen:
            resultado.append({
                "role": "system",
                "content": ("RESUMEN ACUMULADO (no repitas trabajo ya hecho):\n"
                            + resumen),
            })
        resultado.extend(recientes)
        # Si aún no cabe, recortar el resumen y descartar grupos antiguos.
        while (sum(self._t(m) for m in resultado)
               + self._t(tools or []) > limite and len(resultado) > 3):
            if resumen:
                resumen = _recortar_texto(resumen, max(400, self.politica.max_resumen // 2))
                for m in resultado:
                    if str(m.get("content", "")).startswith("RESUMEN ACUMULADO"):
                        m["content"] = ("RESUMEN ACUMULADO (no repitas trabajo ya hecho):\n"
                                         + resumen)
                        break
            else:
                resultado.pop(2)
        despues = sum(estimar_tokens(m) for m in resultado) + estimar_tokens(tools or [])
        self.evento("compactacion", antes=before, despues=despues,
                    tokens=estimar_tokens(resumen))
        self._guardar_estado()
        if despues > limite:
            raise ValueError(
                "El contexto fijo (system + tools + resumen) excede el presupuesto. "
                "Reduce el adjunto o aumenta context_window en el perfil API.")
        return resultado

    def _cachear_salida(self, nombre, params, texto):
        carpeta = self._cache_root / "tool_outputs"
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            cache_id = _hash(str(nombre) + "\n" + str(texto))[:20]
            ruta = carpeta / f"{cache_id}.txt"
            if not ruta.exists():
                ruta.write_text(str(texto), encoding="utf-8")
            indice = carpeta / "index.json"
            try:
                datos = json.loads(indice.read_text(encoding="utf-8"))
            except Exception:
                datos = {}
            datos[cache_id] = {
                "tool": nombre,
                "params": {k: str(v)[:200] for k, v in (params or {}).items()
                           if not str(k).startswith("_")},
                "chars": len(str(texto)),
                "tokens": estimar_tokens(texto),
                "ts": time.time(),
            }
            indice.write_text(json.dumps(datos, ensure_ascii=False, indent=2),
                              encoding="utf-8")
            self._podar_cache(carpeta)
            return cache_id
        except OSError:
            return "sin-cache"

    def _podar_cache(self, carpeta):
        limite = self.politica.max_cache_mb * 1024 * 1024
        try:
            archivos = sorted(
                (p for p in carpeta.glob("*.txt") if p.is_file()),
                key=lambda p: p.stat().st_mtime)
            total = sum(p.stat().st_size for p in archivos)
            for ruta in archivos:
                if total <= limite:
                    break
                total -= ruta.stat().st_size
                ruta.unlink(missing_ok=True)
        except OSError:
            pass

    def limitar_salida(self, nombre, params, texto):
        """Centraliza el truncado de cualquier salida de tool antes del historial."""
        texto = str(texto or "")
        limite = min(LIMITES_POR_TOOL.get(nombre,
                                           self.politica.limite_salida_tool),
                     self.politica.limite_salida_tool)
        if estimar_tokens(texto) <= limite:
            return texto
        cache_id = self._cachear_salida(nombre, params, texto)
        cabecera = (f"[salida truncada de {nombre}: {len(texto)} caracteres; "
                    f"usa leer_cache(id='{cache_id}', offset, limit) para el resto]")
        cola = nombre in TOOLS_COLA or "\nSTDERR:" in texto or "\nFAILED" in texto
        recortado = _recortar_texto(texto, limite, cola=cola, cabecera=cabecera)
        self.evento("truncado", tool=nombre, cache=cache_id,
                    tokens=estimar_tokens(texto))
        return recortado

    def leer_cache(self, cache_id, offset=1, limit=200):
        cache_id = str(cache_id or "").strip()
        if not cache_id:
            return "ERROR: falta el id de caché."
        try:
            offset = max(1, int(offset or 1))
            limit = max(1, min(int(limit or 200), 2000))
        except (TypeError, ValueError):
            return "ERROR: offset/limit deben ser números enteros."
        candidatos = [
            self._cache_root / "tool_outputs" / f"{cache_id}.txt",
            self._cache_root / "web" / f"{cache_id}.txt",
        ]
        ruta = next((p for p in candidatos if p.is_file()), None)
        if ruta is None:
            # Aceptar la URL o el id corto buscando en el índice web.
            indice = self._cache_root / "web" / "index.json"
            try:
                datos = json.loads(indice.read_text(encoding="utf-8"))
            except Exception:
                datos = {}
            for clave, meta in datos.items():
                if cache_id in (clave, str(meta.get("url") or "")):
                    ruta = self._cache_root / "web" / f"{clave}.txt"
                    break
        if ruta is None or not ruta.is_file():
            return f"ERROR: no existe la caché {cache_id}."
        try:
            lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            return f"ERROR: no pude leer la caché: {exc}"
        total = len(lineas)
        inicio = min(offset - 1, total)
        fin = min(inicio + limit, total)
        cuerpo = "\n".join(lineas[inicio:fin])
        return (f"[cache {cache_id}; líneas {inicio + 1}-{fin} de {total}]\n"
                + cuerpo)


def perfil_contexto(config=None):
    if config is None:
        from services.run_context import actual
        run = actual()
        config = run.config if run else {}
    return dict((config or {}).get("_perfil_contexto") or {})


def gestor_para(config=None, **kwargs):
    from services.run_context import actual
    run = actual()
    perfil = ((config or {}).get("_perfil_contexto")
              if isinstance(config, dict) else None) or {}
    return GestorContexto(PoliticaContexto.desde_perfil(perfil), **kwargs)
