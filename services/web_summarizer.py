"""Extracción aislada de páginas web y caché de investigación.

El texto completo nunca se acumula en el historial del agente. Se guarda en
``cache/web`` y al modelo solo le llega un extracto útil con la URL y el id de
caché. Las llamadas de extracción no llevan historial ni herramientas.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import re
import time
from pathlib import Path

from services.context_budget import estimar_tokens
from services.run_context import actual
from utils.atomic_store import escribir_json


def _hash(texto):
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


def _archivo_notas(carpeta, sesion):
    nombre = f"research_notes_{_hash(sesion)[:20]}.json" if sesion else "research_notes.json"
    return Path(carpeta) / nombre


def _leer_notas(ruta):
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _nota_compacta(ruta, datos):
    compacto = {
        "objetivo": datos["objetivo"],
        "fuentes": [f["url"] for f in datos["fuentes"][-20:]],
        "contradicciones": datos["contradicciones"][-20:],
        "pendientes": datos["pendientes"][-20:],
        "cache": f"cache/{ruta.name}",
    }
    return {"valor": json.dumps(compacto, ensure_ascii=False), "ts": ruta.stat().st_mtime}


def nota_de_sesion(carpeta, sesion):
    ruta = _archivo_notas(carpeta, sesion)
    try:
        datos = _leer_notas(ruta)
        return _nota_compacta(ruta, datos) if datos.get("fuentes") else None
    except (OSError, TypeError, KeyError):
        return None


def comenzar_investigacion(objetivo):
    """Oculta las notas anteriores en cuanto la sesión cambia de tema."""
    run = actual()
    if not run:
        return
    from services.session_checkpoint import es_vigente
    from services.tools import cache_proyecto

    ruta = _archivo_notas(Path(run.workspace) / "cache", run.session_id)
    with cache_proyecto._lock:
        if run.cancel_event.is_set() or not es_vigente():
            return
        datos = _leer_notas(ruta)
        if datos.get("fuentes") and datos.get("objetivo") != objetivo:
            try:
                escribir_json(ruta, {"objetivo": objetivo, "fuentes": []})
            except OSError:
                pass


def _limpiar(texto):
    texto = str(texto or "").replace("\x00", " ")
    texto = re.sub(r"\r\n?", "\n", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


@dataclass
class FuenteResumida:
    url: str
    titulo: str
    extracto: str
    cache_id: str
    contradicciones: list
    pendientes: list

    def para_historial(self):
        partes = [f"URL: {self.url}"]
        if self.titulo:
            partes.append(f"TÍTULO: {self.titulo}")
        if self.extracto:
            partes.append("EXTRACTO:\n" + self.extracto)
        if self.contradicciones:
            partes.append("CONTRADICCIONES:\n- "
                          + "\n- ".join(self.contradicciones))
        if self.pendientes:
            partes.append("PENDIENTES:\n- " + "\n- ".join(self.pendientes))
        partes.append(f"[cache web: {self.cache_id}]")
        return "\n".join(partes)


class WebSummarizer:
    def __init__(self, perfil=None, *, workspace=None, objetivo="",
                 emitir=None, extraer_cb=None):
        self.perfil = dict(perfil or {})
        self.workspace = Path(workspace or self._workspace())
        self.objetivo = str(objetivo or "")
        self.emitir = emitir
        self.extraer_cb = extraer_cb
        self.cache_dir = self.workspace / "cache" / "web"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.contexto = dict(self.perfil.get("contexto") or {})
        self.max_palabras = int(self.contexto.get("palabras_extracto_web", 600))
        self.max_tokens_fragmento = int(
            self.contexto.get("tokens_fragmento_web", 60000))

    @staticmethod
    def _workspace():
        try:
            from utils.workspace import ruta_base
            return ruta_base()
        except Exception:
            return os.getcwd()

    def _log(self, tipo, **datos):
        if self.emitir:
            try:
                self.emitir({"tipo": "web", "texto": tipo, **datos})
            except Exception:
                pass
        print("[WEB] " + tipo + " " + " ".join(
            f"{k}={v}" for k, v in datos.items() if v is not None))

    def _cliente(self):
        from services.api_client import ClienteAPIOnline
        perfil = self.perfil
        if not perfil:
            from model.provider_config import obtener_config_api
            perfil = obtener_config_api("codigo")
        if not perfil:
            return None
        from model.provider_config import api_disponible
        if not api_disponible(perfil):
            return None
        return ClienteAPIOnline(
            api_key=perfil.get("api_key", ""),
            base_url=perfil.get("base_url", ""),
            modelo=perfil.get("modelo_codigo") or perfil.get("modelo_chat"),
            temperature=0.0,
            max_tokens=min(1600, int(perfil.get("max_tokens") or 1600)),
            timeout=min(120, int(perfil.get("timeout") or 120)),
            tools=[],
            parametros=dict(perfil.get("parametros") or {}),
            token_param=perfil.get("token_param", "max_tokens"),
            context_window=perfil.get("context_window", 1_000_000),
            rol="codigo",
            tools_mode="no",
        )

    def _indice(self):
        try:
            return json.loads((self.cache_dir / "index.json").read_text(
                encoding="utf-8"))
        except Exception:
            return {}

    def _guardar_indice(self, datos):
        try:
            (self.cache_dir / "index.json").write_text(
                json.dumps(datos, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except OSError:
            pass

    def _registrar_cache(self, url, titulo, texto):
        cache_id = _hash(url)[:20]
        ruta = self.cache_dir / f"{cache_id}.txt"
        if not ruta.exists():
            ruta.write_text(texto, encoding="utf-8")
        indice = self._indice()
        indice[cache_id] = {
            "url": url, "titulo": titulo, "chars": len(texto),
            "tokens": estimar_tokens(texto), "actualizado": time.time(),
        }
        self._guardar_indice(indice)
        return cache_id

    def _extracto_cacheado(self, url, objetivo):
        indice = self._indice()
        clave = _hash(url + "\n" + objetivo)[:20]
        ruta = self.cache_dir / f"{clave}.extracto.txt"
        if ruta.is_file():
            meta = indice.get("extractos", {}).get(clave) or {}
            return ruta.read_text(encoding="utf-8"), meta.get("cache_id", "")
        return "", ""

    def _guardar_extracto(self, url, objetivo, cache_id, extracto,
                          contradicciones, pendientes):
        clave = _hash(url + "\n" + objetivo)[:20]
        ruta = self.cache_dir / f"{clave}.extracto.txt"
        ruta.write_text(extracto, encoding="utf-8")
        indice = self._indice()
        indice.setdefault("extractos", {})[clave] = {
            "url": url, "objetivo": objetivo, "cache_id": cache_id,
            "contradicciones": contradicciones,
            "pendientes": pendientes, "actualizado": time.time(),
        }
        self._guardar_indice(indice)

    @staticmethod
    def _dividir(texto, max_chars):
        texto = _limpiar(texto)
        if len(texto) <= max_chars:
            return [texto]
        partes, actual = [], []
        tam = 0
        for parrafo in re.split(r"\n\s*\n", texto):
            if tam + len(parrafo) + 2 > max_chars and actual:
                partes.append("\n\n".join(actual))
                actual, tam = [], 0
            actual.append(parrafo)
            tam += len(parrafo) + 2
        if actual:
            partes.append("\n\n".join(actual))
        return partes

    def _llamar_extraccion(self, texto, objetivo, max_palabras):
        if self.extraer_cb:
            return str(self.extraer_cb(texto, objetivo, max_palabras) or "").strip()
        cliente = self._cliente()
        if cliente is None:
            return ""
        from langchain_core.messages import HumanMessage, SystemMessage
        prompt = (
            "Lee esta página completa. Extrae SOLO lo útil para el objetivo. "
            "Conserva cifras, nombres, fechas, versiones, comandos y código "
            "exactos. Descarta menús, anuncios, navegación y relleno. "
            "Devuelve exactamente estas secciones:\n"
            "EXTRACTO:\n(texto)\n"
            "CONTRADICCIONES:\n(lista breve o 'ninguna')\n"
            "PENDIENTES:\n(lista breve o 'ninguno')\n"
            "Máximo " + str(max_palabras) + " palabras en EXTRACTO.\n\n"
            "OBJETIVO ACTUAL:\n" + str(objetivo or self.objetivo) + "\n\n"
            "PÁGINA:\n" + texto
        )
        try:
            resultado = cliente.invoke([
                SystemMessage(content=(
                    "Eres un extractor factual. No inventes datos. "
                    "Tu única salida son las secciones pedidas.")),
                HumanMessage(content=prompt),
            ])
            return str(resultado or "").strip()
        except Exception as exc:
            self._log("extraccion_error", error=type(exc).__name__)
            return ""

    @staticmethod
    def _parsear(salida):
        salida = str(salida or "").strip()
        extracto, contradicciones, pendientes = salida, [], []
        m = re.search(r"(?is)\bEXTRACTO\s*:\s*(.*?)(?=\n\s*CONTRADICCIONES\s*:|$)",
                      salida)
        if m:
            extracto = m.group(1).strip()
        m = re.search(r"(?is)\bCONTRADICCIONES\s*:\s*(.*?)(?=\n\s*PENDIENTES\s*:|$)",
                      salida)
        if m:
            contradicciones = _lineas_lista(m.group(1))
        m = re.search(r"(?is)\bPENDIENTES\s*:\s*(.*)$", salida)
        if m:
            pendientes = _lineas_lista(m.group(1))
        return extracto, contradicciones, pendientes

    def extraer(self, url, texto=None, titulo="", objetivo=None, forzar=False):
        url = str(url or "").strip()
        objetivo = str(objetivo or self.objetivo or "").strip()
        if not url:
            return FuenteResumida(url, "", "", "", [], [])
        if not forzar:
            extracto, cache_id = self._extracto_cacheado(url, objetivo)
            if extracto:
                self._log("cache_hit", url=url[:120], cache=cache_id)
                self._anotar(objetivo, url, titulo, extracto, cache_id, [], [])
                return FuenteResumida(url, titulo, extracto, cache_id, [], [])
        if texto is None:
            from services.web_search import _extraer_texto_pagina_con_titulo
            titulo_detectado, texto = _extraer_texto_pagina_con_titulo(url)
            titulo = titulo or titulo_detectado
        texto = _limpiar(texto)
        if not texto:
            self._log("sin_texto", url=url[:120])
            return FuenteResumida(url, titulo, "", "", [], [])
        cache_id = self._registrar_cache(url, titulo, texto)
        max_chars = max(400, self.max_tokens_fragmento * 3)
        partes = self._dividir(texto, max_chars)
        extractos, contradicciones, pendientes = [], [], []
        for indice, parte in enumerate(partes, 1):
            salida = self._llamar_extraccion(parte, objetivo, self.max_palabras)
            if not salida and len(partes) > 1:
                # Reintento más estricto en fragmentos pequeños.
                mitad = max(2000, len(parte) // 2)
                for sub in self._dividir(parte, mitad):
                    salida += "\n" + self._llamar_extraccion(
                        sub, objetivo, max(150, self.max_palabras // 2))
            extracto, contra, pend = self._parsear(salida)
            if estimar_tokens(extracto) > self.max_palabras * 2:
                extracto = _recortar_palabras(extracto, self.max_palabras)
            if extracto:
                extractos.append(extracto)
            contradicciones.extend(contra)
            pendientes.extend(pend)
            self._log("extraido", url=url[:120], parte=indice,
                      tokens=estimar_tokens(extracto))
        extracto_final = "\n\n".join(extractos).strip()
        if not extracto_final:
            self._log("extraccion_vacia", url=url[:120], cache=cache_id)
        self._guardar_extracto(url, objetivo, cache_id, extracto_final,
                               contradicciones, pendientes)
        self._anotar(objetivo, url, titulo, extracto_final, cache_id,
                     contradicciones, pendientes)
        return FuenteResumida(url, titulo, extracto_final, cache_id,
                              contradicciones, pendientes)

    def _anotar(self, objetivo, url, titulo, extracto, cache_id, contradicciones,
                pendientes):
        from services.tools import cache_proyecto
        from services.session_checkpoint import es_vigente

        run = actual()
        sesion = run.session_id if run else ""
        ruta = _archivo_notas(self.workspace / "cache", sesion)
        with cache_proyecto._lock:
            if run and (run.cancel_event.is_set() or not es_vigente()):
                return
            self._guardar_nota(ruta, sesion, objetivo, url, titulo, extracto,
                               cache_id, contradicciones, pendientes)

    def _guardar_nota(self, ruta, sesion, objetivo, url, titulo, extracto, cache_id,
                      contradicciones, pendientes):
        datos = _leer_notas(ruta)
        if datos.get("objetivo") != objetivo:
            datos = {"objetivo": objetivo}
        fuentes = {str(f.get("url")): f for f in datos.get("fuentes", [])
                   if isinstance(f, dict)}
        fuentes[url] = {
            "url": url, "titulo": titulo, "extracto": extracto,
            "cache_id": cache_id, "actualizado": time.time(),
        }
        datos["fuentes"] = list(fuentes.values())[-100:]
        datos["contradicciones"] = _unir_unicos(
            list(datos.get("contradicciones") or []) + list(contradicciones))
        datos["pendientes"] = _unir_unicos(
            list(datos.get("pendientes") or []) + list(pendientes))
        try:
            escribir_json(ruta, datos)
        except OSError:
            pass
        # Compatibilidad para consumidores independientes sin sesión activa.
        if sesion:
            return
        try:
            notas_path = self.workspace / "cache" / "notas.json"
            notas = _leer_notas(notas_path)
            notas["research_notes"] = _nota_compacta(ruta, datos)
            escribir_json(notas_path, notas)
        except Exception:
            pass

    def resumir_fuente(self, fuente, objetivo=None):
        if not isinstance(fuente, dict):
            return str(fuente or "")
        url = fuente.get("url") or ""
        texto = (fuente.get("contenido") or fuente.get("texto")
                 or fuente.get("fragmento") or "")
        resultado = self.extraer(url, texto=texto,
                                 titulo=fuente.get("titulo") or "",
                                 objetivo=objetivo)
        return resultado.para_historial()


def _lineas_lista(texto):
    limpio = []
    for linea in str(texto or "").splitlines():
        item = re.sub(r"^\s*[-*•\d.)]+\s*", "", linea).strip()
        if item and item.lower() not in ("ninguna", "ninguno", "none", "n/a"):
            limpio.append(item[:500])
    return limpio


def _unir_unicos(items):
    vistos, salida = set(), []
    for item in items:
        clave = str(item).strip().lower()
        if clave and clave not in vistos:
            vistos.add(clave)
            salida.append(str(item).strip())
    return salida[-100:]


def _recortar_palabras(texto, max_palabras):
    palabras = str(texto or "").split()
    if len(palabras) <= max_palabras:
        return str(texto or "")
    return " ".join(palabras[:max_palabras]) + "\n[...extracto recortado...]"


def resumir_fuente(fuente, objetivo="", perfil=None, workspace=None):
    return WebSummarizer(perfil=perfil, workspace=workspace,
                         objetivo=objetivo).resumir_fuente(fuente, objetivo)


def leer_web_resumida(url, objetivo="", perfil=None, workspace=None):
    return WebSummarizer(perfil=perfil, workspace=workspace,
                         objetivo=objetivo).extraer(url, objetivo=objetivo)
