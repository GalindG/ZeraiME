"""Almacenamiento documental y resultados asociados a una sesión, no al proyecto."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import itertools
from pathlib import Path
import shutil
import tempfile
import threading
import uuid

from services.run_context import actual
from services.sessions import manager, store
from utils.atomic_store import escribir_texto

_ocupados = set()
_lock = threading.RLock()
_trabajo = ContextVar("pdf_trabajo", default=None)
_aviso = ContextVar("pdf_aviso", default=None)
_profundidad = ContextVar("pdf_interno", default=0)


def raiz():
    return store.raiz(crear=False).parent / "cache_documental"


def carpeta_del_trabajo():
    return _trabajo.get()


def es_archivo_de_trabajo(ruta):
    base = carpeta_del_trabajo()
    return bool(base and Path(ruta).is_relative_to(base))


def _validar_ruta(ruta):
    # Una junction o symlink puede redirigir incluso algunos antecesores.
    for parte in (ruta, *ruta.parents):
        if parte == raiz().parent:
            break
        if parte.is_symlink() or getattr(parte, "is_junction", lambda: False)():
            raise ValueError(f"Enlace de directorio en la caché documental: {parte}")


@contextmanager
def trabajo(identificador=None):
    if carpeta_del_trabajo():
        yield carpeta_del_trabajo()
        return
    run = actual()
    sid = store.sid_seguro(run.session_id if run else "local")
    identificador = store.sid_seguro(identificador or uuid.uuid4().hex)
    if identificador in {".", ".."} or sid in {".", ".."}:
        raise ValueError("Identificador de trabajo inválido.")
    padre = raiz() / sid
    carpeta = padre / identificador
    with _lock:
        _validar_ruta(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        carpeta = carpeta.resolve()
        if carpeta in _ocupados:
            raise ValueError("Este trabajo documental aún está activo.")
        if run:
            manager.actualizar(sid, carpeta_temporal_documentos=str(padre.resolve()))
        _ocupados.add(carpeta)
    token = _trabajo.set(carpeta)
    try:
        yield carpeta
    finally:
        _trabajo.reset(token)
        with _lock:
            _ocupados.discard(carpeta)


def borrar_cache():
    with _lock:
        if _ocupados:
            raise ValueError("Espera a que termine el trabajo documental o detenlo antes de borrar la caché.")
        base = raiz()
        _validar_ruta(base)
        if not base.is_dir():
            return False
        for entrada in base.rglob("*"):
            _validar_ruta(entrada)
        shutil.rmtree(base)
        return True


@contextmanager
def observar(callback):
    token = _aviso.set(callback)
    try:
        yield
    finally:
        _aviso.reset(token)


@contextmanager
def interno():
    token = _profundidad.set(_profundidad.get() + 1)
    try:
        yield
    finally:
        _profundidad.reset(token)


def verificar_pdf(ruta):
    import pymupdf
    with pymupdf.open(ruta) as pdf:
        if not pdf.is_pdf or pdf.needs_pass or not pdf.page_count:
            raise ValueError(f"El archivo no contiene un PDF verificable: {ruta}")
        return pdf.page_count


def publicar_pdf(origen, destino, *, reemplazar=False):
    """Verifica un candidato y publícalo en forma atómica en su destino."""
    import os
    from services.run_context import comprobar

    destino = Path(destino)
    with tempfile.TemporaryDirectory(prefix=".zeraime-pdf-", dir=destino.parent) as temporal:
        candidato = Path(temporal) / destino.name
        shutil.copyfile(origen, candidato)
        verificar_pdf(candidato)
        comprobar()
        if reemplazar:
            candidato.replace(destino)
        elif os.name == "nt":
            candidato.rename(destino)
        else:
            os.link(candidato, destino)
    return destino


def notificar(accion, salidas, errores=(), *, identificador=None):
    run = actual()
    if not run or run.cancel_event.is_set() or _profundidad.get():
        return
    archivos = tuple(dict.fromkeys(str(Path(p).resolve()) for p in salidas))
    fragmentos = [f"PDF · {accion}"]
    for archivo in archivos:
        pag = f" ({verificar_pdf(archivo)} pág.)" if Path(archivo).suffix.lower() == ".pdf" else ""
        if not Path(archivo).is_file():
            raise OSError(f"No se encontró la salida: {archivo}")
        fragmentos.append(archivo + pag)
    fragmentos.extend(f"Error: {str(error)[:300]}" for error in errores if error)
    texto = "\n".join(fragmentos)
    from services.tools.cache_proyecto import agregar_mensaje_sesion
    canal = "tecnico" if run.config.get("_interaccion") in ("constructor", "simple") else "chat"
    meta = {"operacion": identificador or uuid.uuid4().hex, "archivos": archivos}
    if agregar_mensaje_sesion(run.session_id, "sistema", texto, "resultado_pdf", canal, meta=meta):
        callback = _aviso.get()
        if callback:
            callback(run.session_id, texto)


def _salidas(resultado):
    if isinstance(resultado, dict):
        if resultado.get("ok"):
            return resultado.get("salidas") or [resultado["pdf"]], resultado.get("errores") or []
        return [], [resultado.get("error")]
    if isinstance(resultado, list):
        if all(isinstance(r, (str, Path)) for r in resultado):
            return resultado, []
        resultados = [_salidas(r) for r in resultado]
        return tuple(itertools.chain.from_iterable(x for x, _ in resultados)), [
            e for _, errores in resultados for e in errores]
    return [resultado], []


def registrar(accion, aplica=lambda datos: True, *, markdown=False):
    """Agrupa operaciones internas y publica solo el resultado exterior."""
    from inspect import signature

    def decorador(funcion):
        firma = signature(funcion)

        @wraps(funcion)
        def ejecutar(*args, **kwargs):
            if not actual() or _profundidad.get():
                return funcion(*args, **kwargs)
            datos = firma.bind(*args, **kwargs)
            datos.apply_defaults()
            if not aplica(datos.arguments):
                return funcion(*args, **kwargs)
            try:
                with interno():
                    resultado = funcion(*args, **kwargs)
            except Exception as exc:
                notificar(accion, getattr(exc, "salidas_pdf", ()), [str(exc)])
                raise
            salidas, errores = _salidas(resultado)
            if markdown and salidas:
                fuente = Path(salidas[0]).with_suffix(".md")
                if fuente.is_file():
                    salidas = [*salidas, fuente]
            notificar(accion, salidas, errores)
            return resultado
        return ejecutar
    return decorador


def contexto_resultados(sid):
    from services.tools.cache_proyecto import cargar_mensajes_sesion
    return "\n\n".join(m["texto"][:750] for m in cargar_mensajes_sesion(sid)
                       if m.get("tipo") == "resultado_pdf")[-3600:]


def markdown_documento(titulo, autor, secciones, registro=()):
    lineas = [f"# {titulo}", "", str(autor), ""]

    def seccion(datos, nivel):
        if not isinstance(datos, dict):
            lineas.extend([str(datos), ""])
            return
        if datos.get("titulo"):
            lineas.extend(["#" * nivel + " " + str(datos["titulo"]), ""])
        if datos.get("texto"):
            lineas.extend([str(datos["texto"]), ""])
        for v in datos.get("bullets") or []:
            lineas.append(f"- {v}")
        filas = datos.get("tabla") or []
        if filas:
            lineas.extend(["", "| " + " | ".join(map(str, filas[0])) + " |",
                           "| " + " | ".join("---" for _ in filas[0]) + " |"])
            lineas.extend("| " + " | ".join(map(str, fila)) + " |" for fila in filas[1:])
        for imagen in datos.get("imagenes") or []:
            if isinstance(imagen, dict):
                lineas.append(f"- Figura: {Path(imagen.get('ruta') or '').name}")
                lineas.append(imagen.get("explicacion") or imagen.get("leyenda") or "")
        lineas.append("")
        for sub in datos.get("subsecciones") or []:
            seccion(sub, nivel + 1)

    for elemento in (secciones if isinstance(secciones, list) else [secciones]):
        seccion(elemento, 2)
    if registro:
        lineas.extend(["## Registro de producción", ""])
        lineas.extend(f"- {dato}" for dato in registro)
    return "\n".join(lineas).strip() + "\n"


def guardar_markdown(pdf, titulo, autor, secciones, registro=()):
    ruta = Path(pdf).with_suffix(".md")
    escribir_texto(ruta, markdown_documento(titulo, autor, secciones, registro))
    return ruta
