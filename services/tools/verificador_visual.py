"""Verificación VISUAL real: capturas de un navegador de verdad + visión.

El arnés Node simula el DOM, pero NO es un navegador: no aplica CSS real, no
oculta pestañas con display:none, no respeta tamaños ni dpr. Aquí se abre la
página en el navegador instalado (Edge/Chrome, headless vía cmd), se ejecutan
acciones GENÉRICAS del DOM (rellenar campos con valores de ejemplo, clics) y
se toma una CAPTURA REAL por estado; después la analiza un modelo de visión
(API si está activo, local si no). Así el agente "ve" su propia app: si al
clicar la pestaña de la gráfica el lienzo sale vacío, lo detecta y corrige
antes de entregar.

Todo es genérico: selectores CSS, tipos de input y clics son idioma DOM
universal, sin conocimiento de ninguna tarea en particular.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

# --- Presupuesto de verificación visual (ÚNICO lugar donde se ajusta) ------
VISUAL_MAX_ESTADOS = 4         # capturas por pasada (estado 0 + botones)
VISUAL_TIMEOUT_S = 35          # tope del proceso navegador por captura
VISUAL_CIERRE_MS = 1200        # espera de asentado del render antes de capturar
VISUAL_BUDGET_MS = 6000        # reloj virtual (deja correr timers/rAF)
VISUAL_INTENTOS = 2            # reintentos por estado (antes 3: se colgaba)
VISUAL_ANCHO, VISUAL_ALTO = 1400, 900
VISUAL_TAMANO_ANALISIS = 1280  # lado máximo de la miniatura enviada a visión
VISUAL_PUNTAJE_MINIMO = 4      # 1-5; por debajo, se pide mejorar el aspecto

_RUTAS_NAVEGADOR = (
    # Chrome resultó fiable para --screenshot en headless; Edge (startup
    # boost) delegaba al proceso en segundo plano y salía sin capturar.
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)

_PATRON_TAG_CON_TEXTO = re.compile(
    r"<\s*(button|a)\b([^>]*)>([^<]*)", re.IGNORECASE)

# Pregunta estructurada para el análisis de cada captura.
PREGUNTA_VERIFICACION = (
    "Estás viendo una captura de pantalla de una aplicación web. Responde "
    "SOLO con un JSON válido, sin texto adicional:\n"
    '{"renderizado": true/false, "canvas_vacio": true/false/null, '
    '"descripcion": "qué se ve (1-2 frases)", '
    '"zonas_vacias": ["zonas sospechosamente vacías"], '
    '"errores_visibles": ["mensajes de error visibles"], '
    '"puntaje": 1-5, "criticas": ["mejoras concretas de aspecto"]}\n'
    "Reglas: renderizado=false si la página está en blanco, rota o sin "
    "contenido real. canvas_vacio: ten en cuenta el CONTEXTO (qué acción "
    "acaba de hacerse en esta captura): pon true SOLO si esa acción "
    "claramente debía producir contenido dibujado (una gráfica, una forma, "
    "datos) y el área quedó visiblemente vacía; si el canvas está vacío "
    "porque es el estado normal (recién abierto, nada que mostrar todavía) "
    "pon false; si no hay ningún canvas/área de dibujo pon null. Sé "
    "estricto con un lienzo vacío cuando la acción pedía dibujar.\n"
    "ESTÉTICA: 'puntaje' es la calidad visual global de lo que se ve (1 = "
    "feo/básico/plano; 3 = aceptable pero simplón; 5 = pulido, atractivo y "
    "detallado). Juzga composición, color/paleta, iluminación/sombreado, "
    "detalle y acabado. En 'criticas' da 1-4 mejoras CONCRETAS y accionables "
    "(p. ej. 'el personaje es un bloque plano sin sombreado ni cabello por "
    "capas', 'faltan luces y atmósfera', 'la paleta es monótona'). Si no hay "
    "contenido visible, puntaje=1."
)

# Rellenos de ejemplo por tipo de input (genéricos, solo para ejercitar).
_MUESTRAS = {
    "text": "x^2",
    "number": "2",
    "date": "2024-01-15",
    "datetime-local": "2024-01-15T10:30",
    "month": "2024-01",
    "week": "2024-W03",
    "time": "10:30",
    "email": "prueba@example.com",
    "tel": "5551234567",
    "url": "https://example.com",
    "color": "#ff0000",
}

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# --------------------------------------------------------------- navegador

def _ruta_navegador() -> str:
    for ruta in _RUTAS_NAVEGADOR:
        if os.path.exists(ruta):
            return ruta
    return ""


def navegador_disponible() -> bool:
    return bool(_ruta_navegador())


def vision_disponible() -> bool:
    """¿Hay con quién analizar la captura? (API con visión o modelo local)."""
    try:
        from services.image_vision import _api_vision_activa
        if _api_vision_activa():
            return True
    except Exception:
        pass
    try:
        from services.image_vision import _modelo_vision_existe
        return bool(_modelo_vision_existe())
    except Exception:
        return False


def _carpeta_capturas() -> str:
    try:
        from services.tools import cache_proyecto
        base = os.path.join(cache_proyecto.ruta_cache(), "capturas")
    except Exception:
        base = os.path.join(tempfile.gettempdir(), "zeraime_capturas")
    try:
        os.makedirs(base, exist_ok=True)
    except OSError:
        pass
    return base


# ------------------------------------------------------------------ driver

_DRIVER_JS = r"""
<script>
(function () {
  var ACCIONES = __ACCIONES__;
  var RELLENAR = __RELLENAR__;
  var CIERRE_MS = __CIERRE_MS__;
  var MUESTRAS = __MUESTRAS__;

  function muestraSegunTipo(el) {
    var t = String(el.type || "text").toLowerCase();
    if (t === "checkbox" || t === "radio") { el.checked = true; return "on"; }
    if (MUESTRAS[t] !== undefined) return MUESTRAS[t];
    return MUESTRAS.text;
  }
  function disparar(el, tipo) {
    var ev;
    try { ev = new Event(tipo, { bubbles: true }); }
    catch (e) {
      ev = document.createEvent("Event");
      ev.initEvent(tipo, true, false);
    }
    el.dispatchEvent(ev);
  }
  function rellenarCampos() {
    var campos = document.querySelectorAll("input, textarea, select");
    for (var i = 0; i < campos.length; i++) {
      var el = campos[i];
      var t = String(el.type || "").toLowerCase();
      if (el.disabled || t === "hidden" || t === "file" || t === "submit") {
        continue;
      }
      el.value = muestraSegunTipo(el);
      disparar(el, "input");
      disparar(el, "change");
    }
  }
  function clickable(sel) {
    try {
      var el = document.querySelector(sel);
      if (el) { el.click(); return true; }
      var n = parseInt(sel, 10);
      var botones = document.querySelectorAll("button, [role='button'], .tab, a");
      if (!isNaN(n) && botones[n - 1]) { botones[n - 1].click(); return true; }
    } catch (e) {}
    return false;
  }
  function ejecutar() {
    if (RELLENAR) rellenarCampos();
    var pendientes = ACCIONES.slice();
    function paso() {
      if (!pendientes.length) {
        setTimeout(function () { document.title = "ZERAI_LISTO"; }, CIERRE_MS);
        return;
      }
      var accion = pendientes.shift();
      try {
        if (accion.click !== undefined) {
          clickable(String(accion.click));
        } else if (accion.fill && accion.fill.selector) {
          var el = document.querySelector(accion.fill.selector);
          if (el) {
            el.value = String(accion.fill.valor == null ? "" : accion.fill.valor);
            disparar(el, "input");
            disparar(el, "change");
          }
        } else if (accion.wait) {
          setTimeout(paso, Number(accion.wait) || 0);
          return;
        }
      } catch (e) {}
      setTimeout(paso, 120);
    }
    setTimeout(paso, 250);
  }
  function arrancar() { setTimeout(ejecutar, 150); }
  if (document.readyState === "complete") arrancar();
  else window.addEventListener("load", arrancar);
})();
</script>
"""


def _inyectar_driver(html: str, acciones: list, rellenar: bool) -> str:
    # Escapado seguro SOLO de los datos JSON (el driver conserva sus <script>)
    acciones_json = json.dumps(acciones or []).replace("</", "<\\/")
    muestras_json = json.dumps(_MUESTRAS).replace("</", "<\\/")
    driver = (_DRIVER_JS
              .replace("__ACCIONES__", acciones_json)
              .replace("__RELLENAR__", "true" if rellenar else "false")
              .replace("__CIERRE_MS__", str(VISUAL_CIERRE_MS))
              .replace("__MUESTRAS__", muestras_json))
    m = re.search(r"</\s*body\s*>", html, re.IGNORECASE)
    if m:
        return html[:m.start()] + driver + "\n" + html[m.start():]
    return html + "\n" + driver


# -------------------------------------------------------------- utilidades

def _atributo(attrs: str, nombre: str) -> str:
    m = re.search(nombre + r"\s*=\s*[\"']([^\"']*)[\"']", attrs or "",
                  re.IGNORECASE)
    return m.group(1).strip() if m else ""


def botones_del_html(html: str) -> list:
    """Botones/enlaces clicables del HTML (con etiqueta) para el modo auto."""
    botones = []
    for m in _PATRON_TAG_CON_TEXTO.finditer(html or ""):
        attrs = m.group(2) or ""
        texto = re.sub(r"<[^>]+>", " ", m.group(3) or "").strip()
        ident = _atributo(attrs, "id")
        etiqueta = (texto or _atributo(attrs, "aria-label")
                    or _atributo(attrs, "title")
                    or _atributo(attrs, "data-tab") or ident
                    or f"botón {len(botones) + 1}")
        botones.append({
            "indice": len(botones) + 1,
            "id": ident,
            "etiqueta": etiqueta[:60],
        })
    return botones


def _estados_automaticos(html: str, max_estados: int) -> list:
    """Estado 0 (carga) + un estado por botón (rellenando antes)."""
    estados = [{"etiqueta": "carga inicial", "acciones": [],
                "rellenar": False}]
    for boton in botones_del_html(html):
        if len(estados) >= max_estados:
            break
        selector = f"#{boton['id']}" if boton["id"] else str(boton["indice"])
        estados.append({
            "etiqueta": f"click «{boton['etiqueta']}»",
            "acciones": [{"click": selector}],
            "rellenar": True,
        })
    return estados


_CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def _matar_arbol(proc):
    """Mata el navegador Y sus hijos (Edge/Chrome dejan procesos colgados)."""
    if proc is None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=10, creationflags=_CREATE_NO_WINDOW)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _ejecutar_captura(navegador: str, url: str, ruta_png: str,
                      perfil: str) -> bool:
    """Captura con reintentos y MUERTE GARANTIZADA del navegador.

    Antes se usaba ``subprocess.run(capture_output=True, timeout=...)``: si el
    navegador dejaba procesos hijos vivos, el pipe no se cerraba y el agente se
    quedaba COLGADO aquí para siempre. Ahora se usa Popen + ``taskkill /T`` y
    WebGL por software (SwiftShader) para que los juegos 3D se vean.
    """
    opciones = [
        # WebGL por software: sin esto, los canvas Three.js salen NEGROS.
        "--use-gl=angle", "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
        "--no-first-run", "--no-default-browser-check",
        "--disable-background-networking", "--disable-sync",
        "--disable-extensions", "--mute-audio",
        f"--window-size={VISUAL_ANCHO},{VISUAL_ALTO}",
        f"--virtual-time-budget={VISUAL_BUDGET_MS}",
        f"--user-data-dir={perfil}", url,
    ]
    for intento in range(VISUAL_INTENTOS):
        if os.path.exists(ruta_png):
            try:
                os.remove(ruta_png)
            except OSError:
                pass
        modo = "--headless=new" if intento == 0 else "--headless"
        proc = None
        try:
            proc = subprocess.Popen(
                [navegador, modo] + opciones + [f"--screenshot={ruta_png}"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP)
            proc.wait(timeout=VISUAL_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            print("[VISUAL] la captura excedió el tiempo; matando navegador…")
        except Exception as e:
            print(f"[VISUAL] captura falló ({modo}): {e}")
        finally:
            # Si quedó vivo (timeout), matar el árbol completo. Nunca bloquear.
            try:
                if proc is not None and proc.poll() is None:
                    _matar_arbol(proc)
            except Exception:
                pass
        if os.path.exists(ruta_png) and os.path.getsize(ruta_png) > 0:
            return True
        time.sleep(0.3)
    return False


def _parsear_veredicto(texto: str) -> dict:
    if not texto:
        return {}
    m = re.search(r"\{.*\}", texto, re.DOTALL)
    if m:
        try:
            datos = json.loads(m.group(0))
            canvas = datos.get("canvas_vacio", None)
            puntaje = datos.get("puntaje", None)
            try:
                puntaje = int(puntaje) if puntaje is not None else None
            except (TypeError, ValueError):
                puntaje = None
            return {
                "renderizado": bool(datos.get("renderizado", True)),
                "canvas_vacio": None if canvas is None else bool(canvas),
                "descripcion": str(datos.get("descripcion", ""))[:400],
                "zonas_vacias": [str(z)[:120]
                                 for z in (datos.get("zonas_vacias") or [])][:5],
                "errores_visibles": [str(e)[:160]
                                     for e in (datos.get("errores_visibles")
                                               or [])][:5],
                "puntaje": puntaje,
                "criticas": [str(c)[:200]
                             for c in (datos.get("criticas") or [])][:4],
            }
        except (ValueError, TypeError):
            pass
    bajo = (texto or "").lower()
    vacio = any(t in bajo for t in ("página vacía", "en blanco", "blank",
                                    "no se ve nada", "vacío", "vacio"))
    return {"renderizado": not vacio, "canvas_vacio": None,
            "descripcion": texto[:400], "zonas_vacias": [],
            "errores_visibles": [], "puntaje": None, "criticas": []}


# ------------------------------------------------------------------- API

def capturar_pagina(html_rel: str, acciones=None, pregunta: str = "",
                    max_estados: int = None, analizar: bool = True) -> list:
    """Capturas REALES de una página del workspace y su análisis de visión.

    ``acciones``: [{"click": "<selector CSS|índice>"} |
                   {"fill": {"selector": "...", "valor": "..."}} |
                   {"wait": ms}]  (None = modo automático genérico).
    Devuelve [{"estado", "etiqueta", "acciones", "png", "analisis"}].
    """
    from utils.workspace import leer_archivo_ws, resolver_seguro

    navegador = _ruta_navegador()
    if not navegador:
        return []
    ruta_html, _base = resolver_seguro(str(html_rel or ""))
    if not ruta_html or not os.path.exists(ruta_html):
        return []
    lec = leer_archivo_ws(str(html_rel))
    if not lec.get("ok"):
        return []
    html = lec.get("texto", "")

    if acciones is not None:
        estados = [{"etiqueta": "acciones indicadas",
                    "acciones": list(acciones), "rellenar": False}]
    else:
        estados = _estados_automaticos(
            html, max_estados or VISUAL_MAX_ESTADOS)

    carpeta = _carpeta_capturas()
    carpeta_html = os.path.dirname(ruta_html)
    marca = f"{int(time.time())}"
    resultados = []
    for numero, estado in enumerate(estados):
        probe = os.path.join(carpeta_html, f"_zerai_probe_{marca}.html")
        perfil = os.path.join(tempfile.gettempdir(),
                              f"zerai_nav_{marca}_{numero}")
        ruta_png = os.path.join(carpeta, f"captura_{marca}_{numero}.png")
        try:
            with open(probe, "w", encoding="utf-8", newline="") as fh:
                fh.write(_inyectar_driver(html, estado["acciones"],
                                          estado["rellenar"]))
            ok = _ejecutar_captura(navegador, _url_archivo(probe), ruta_png,
                                   perfil)
        finally:
            try:
                os.remove(probe)
            except OSError:
                pass
            shutil.rmtree(perfil, ignore_errors=True)
        if not ok:
            continue
        analisis = {}
        if analizar and vision_disponible():
            analisis = _analizar_captura(ruta_png, estado["etiqueta"],
                                         pregunta)
        resultados.append({
            "estado": numero,
            "etiqueta": estado["etiqueta"],
            "acciones": estado["acciones"],
            "png": ruta_png,
            "analisis": analisis,
        })
    return resultados


def _url_archivo(ruta: str) -> str:
    try:
        from pathlib import Path
        return Path(ruta).as_uri()
    except Exception:
        return "file:///" + str(ruta).replace("\\", "/").replace(" ", "%20")


def _analizar_captura(ruta_png: str, etiqueta: str, pregunta: str) -> dict:
    contexto = ""
    if etiqueta:
        contexto = (f"CONTEXTO IMPORTANTE de esta captura: se acaba de "
                    f"realizar la acción «{etiqueta}».\n\n")
    try:
        from services.image_vision import analizar_con_pregunta
        texto = analizar_con_pregunta(
            ruta_png, contexto + (pregunta or PREGUNTA_VERIFICACION),
            tamano_maximo=VISUAL_TAMANO_ANALISIS)
    except Exception as e:
        print(f"[VISUAL] análisis falló: {e}")
        return {}
    return _parsear_veredicto(texto)


_ULTIMO_ERROR_CAPTURA = ""


def _capturar_pantalla_pil(ruta: str) -> bool:
    """Fallback con Pillow (incluye todos los monitores en Windows)."""
    global _ULTIMO_ERROR_CAPTURA
    try:
        from PIL import ImageGrab
        try:
            imagen = ImageGrab.grab(all_screens=True)
        except Exception:
            imagen = ImageGrab.grab()
        imagen.save(ruta, "PNG")
        return True
    except Exception as e:
        detalle = f"Pillow/ImageGrab: {e}"
        _ULTIMO_ERROR_CAPTURA = (
            (_ULTIMO_ERROR_CAPTURA + " | " + detalle)
            if _ULTIMO_ERROR_CAPTURA else detalle)
        return False


def capturar_pantalla_real(nombre: str = "") -> str:
    """Captura la pantalla completa (apps fuera del navegador). Devuelve la
    ruta del PNG o "" y deja el motivo real en ``_ULTIMO_ERROR_CAPTURA``."""
    global _ULTIMO_ERROR_CAPTURA
    _ULTIMO_ERROR_CAPTURA = ""
    try:
        ruta = os.path.join(
            _carpeta_capturas(),
            (nombre or f"pantalla_{int(time.time())}") + ".png")
    except Exception as e:
        _ULTIMO_ERROR_CAPTURA = f"no pude preparar la carpeta de capturas: {e}"
        return ""
    try:
        import pyautogui
        pyautogui.screenshot(ruta)
        if os.path.exists(ruta) and os.path.getsize(ruta) > 0:
            return ruta
        _ULTIMO_ERROR_CAPTURA = "pyautogui no generó una imagen válida"
    except Exception as e:
        _ULTIMO_ERROR_CAPTURA = f"pyautogui: {e}"
    if _capturar_pantalla_pil(ruta) and \
            os.path.exists(ruta) and os.path.getsize(ruta) > 0:
        return ruta
    if not _ULTIMO_ERROR_CAPTURA:
        _ULTIMO_ERROR_CAPTURA = "no se pudo capturar la pantalla"
    print(f"[VISUAL] captura de pantalla falló: {_ULTIMO_ERROR_CAPTURA}")
    return ""
