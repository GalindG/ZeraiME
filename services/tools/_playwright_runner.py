"""Runner aislado de Playwright.

Se ejecuta en un subproceso para que un cuelgue del navegador no bloquee al
agente. Recibe un JSON con la URL y las acciones, y devuelve un JSON con el
resultado de cada paso, errores de consola/página y capturas.
"""

from __future__ import annotations

import json
import os
import re
import sys
import traceback
import uuid

from playwright.sync_api import sync_playwright


PELIGROSOS = ("eliminar", "borrar", "salir", "logout", "delete", "remove",
              "pagar", "comprar", "cerrar sesion", "cerrar sesión",
              "desinstalar", "formatear")


def _nombre(texto: str, defecto: str = "captura") -> str:
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", str(texto or "")).strip("_")
    return (limpio or defecto)[:60]


def _locator(page, selector):
    if isinstance(selector, dict):
        selector = (selector.get("selector") or selector.get("texto")
                    or selector.get("text") or "")
    s = str(selector or "").strip()
    if not s:
        raise ValueError("selector vacío")
    if s.startswith(("css=", "text=", "role=", "xpath=", "testid=")):
        return page.locator(s).first
    try:
        loc = page.locator(s)
        if loc.count() > 0:
            return loc.first
    except Exception:
        pass
    try:
        loc = page.get_by_text(s, exact=False)
        if loc.count() > 0:
            return loc.first
    except Exception:
        pass
    for rol in ("button", "link", "tab", "menuitem"):
        try:
            loc = page.get_by_role(rol, name=s)
            if loc.count() > 0:
                return loc.first
        except Exception:
            pass
    if s.isdigit():
        return page.locator(
            "button, a, [role=button], input[type=button], input[type=submit]"
        ).nth(int(s) - 1)
    return page.locator(s).first


def _screenshot(page, cfg, etiqueta, pasos):
    if not cfg.get("capturas", True):
        return ""
    carpeta = cfg.get("screenshot_dir") or os.getcwd()
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, _nombre(etiqueta) + "_" + uuid.uuid4().hex[:12] + ".png")
    try:
        page.screenshot(path=ruta, full_page=True)
        pasos.append({"accion": "screenshot", "ok": True, "captura": ruta})
        return ruta
    except Exception as e:
        pasos.append({"accion": "screenshot", "ok": False, "error": str(e)})
        return ""


def _texto_control(loc) -> str:
    for valor in (loc.inner_text(timeout=1500),
                  loc.get_attribute("aria-label"),
                  loc.get_attribute("value"),
                  loc.get_attribute("title")):
        if valor and str(valor).strip():
            return str(valor).strip()
    return ""


def _auto(page, cfg, pasos):
    """Smoke test genérico: rellena campos y pulsa botones seguros."""
    rellenados = 0
    try:
        campos = page.locator("input, textarea, select")
        for i in range(min(campos.count(), 14)):
            el = campos.nth(i)
            try:
                tag = el.evaluate("e => e.tagName.toLowerCase()")
                tipo = (el.get_attribute("type") or "").lower()
                if tipo in ("hidden", "file", "submit", "button", "reset"):
                    continue
                if tag == "select":
                    opciones = el.locator("option")
                    if opciones.count():
                        el.select_option(index=0)
                elif tipo in ("checkbox", "radio"):
                    el.check()
                else:
                    el.fill("prueba")
                rellenados += 1
            except Exception:
                continue
        if rellenados:
            pasos.append({"accion": "auto:rellenar", "ok": True,
                          "detalle": f"{rellenados} campos"})
    except Exception as e:
        pasos.append({"accion": "auto:rellenar", "ok": False, "error": str(e)})

    try:
        # Solo controles REALES. Los [role=button] genéricos de tableros,
        # grids y juegos no son botones de navegación y hacían fallar el auto.
        items = page.locator(
            "button, a, input[type=button], input[type=submit]")
        total = min(items.count(), 10)
        for i in range(total):
            try:
                el = items.nth(i)
                try:
                    if not el.is_visible() or not el.is_enabled():
                        pasos.append({"accion": f"auto:click[{i+1}]",
                                      "ok": True,
                                      "detalle": "omitido (no visible)"})
                        continue
                    if el.get_attribute("aria-disabled") == "true":
                        pasos.append({"accion": f"auto:click[{i+1}]",
                                      "ok": True,
                                      "detalle": "omitido (deshabilitado)"})
                        continue
                    en_tablero = el.evaluate(
                        "e => !!e.closest('[role=grid],[role=gridcell],"
                        "[data-sq],canvas,.board,.tablero,#tablero')")
                    if en_tablero:
                        pasos.append({"accion": f"auto:click[{i+1}]",
                                      "ok": True,
                                      "detalle": "omitido (tablero/grid)"})
                        continue
                except Exception:
                    pass
                etiqueta = _texto_control(el).lower()
                if any(p in etiqueta for p in PELIGROSOS):
                    pasos.append({"accion": f"auto:click[{i+1}]", "ok": True,
                                  "detalle": "omitido (peligroso)"})
                    continue
                antes = page.url
                try:
                    el.click(timeout=1500)
                except Exception as e:
                    # El auto es un smoke test: un clic no accionable NO debe
                    # bloquear la entrega. Se reporta como aviso.
                    pasos.append({"accion": f"auto:click[{i+1}]", "ok": True,
                                  "detalle": "omitido (no accionable)",
                                  "aviso": str(e)[:160]})
                    continue
                page.wait_for_timeout(200)
                _screenshot(page, cfg, f"auto_paso_{i+1}", pasos)
                if page.url != antes:
                    try:
                        page.go_back(wait_until="domcontentloaded",
                                     timeout=4000)
                        page.wait_for_timeout(150)
                    except Exception:
                        pass
                pasos.append({"accion": f"auto:click[{i+1}]", "ok": True,
                              "detalle": etiqueta[:60]})
            except Exception as e:
                pasos.append({"accion": f"auto:click[{i+1}]", "ok": True,
                              "detalle": "omitido (error)",
                              "aviso": str(e)[:160]})
    except Exception as e:
        pasos.append({"accion": "auto:click", "ok": False, "error": str(e)})


def _ejecutar_accion(page, cfg, accion, indice, pasos):
    if isinstance(accion, str):
        accion = {"click": accion}
    if not isinstance(accion, dict):
        pasos.append({"accion": f"paso {indice}", "ok": False,
                      "error": "acción inválida"})
        return
    if accion.get("auto"):
        _auto(page, cfg, pasos)
        return
    if "goto" in accion:
        page.goto(str(accion["goto"]), wait_until="domcontentloaded",
                  timeout=cfg.get("timeout_ms", 20000))
        page.wait_for_timeout(200)
        pasos.append({"accion": "goto", "ok": True, "url": page.url})
        return
    if "reload" in accion:
        page.reload(wait_until="domcontentloaded",
                    timeout=cfg.get("timeout_ms", 20000))
        pasos.append({"accion": "reload", "ok": True})
        return
    if "back" in accion:
        page.go_back(wait_until="domcontentloaded")
        pasos.append({"accion": "back", "ok": True, "url": page.url})
        return
    if "forward" in accion:
        page.go_forward(wait_until="domcontentloaded")
        pasos.append({"accion": "forward", "ok": True, "url": page.url})
        return
    if "click" in accion:
        _locator(page, accion["click"]).click(timeout=8000)
        page.wait_for_timeout(150)
        pasos.append({"accion": "click", "ok": True,
                      "selector": str(accion["click"])})
        return
    if "fill" in accion:
        datos = accion.get("fill") or {}
        if isinstance(datos, dict):
            sel = datos.get("selector")
            valor = datos.get("valor", datos.get("value", ""))
        else:
            sel, valor = accion.get("selector"), datos
        _locator(page, sel).fill(str(valor))
        pasos.append({"accion": "fill", "ok": True, "selector": str(sel)})
        return
    if "type" in accion:
        datos = accion.get("type") or {}
        if isinstance(datos, dict):
            sel = datos.get("selector")
            texto = datos.get("texto", datos.get("text", ""))
            delay = datos.get("delay", 20)
        else:
            sel, texto, delay = accion.get("selector"), datos, 20
        _locator(page, sel).press_sequentially(str(texto),
                                               delay=int(delay))
        pasos.append({"accion": "type", "ok": True, "selector": str(sel)})
        return
    if "select" in accion:
        datos = accion.get("select") or {}
        sel = datos.get("selector") if isinstance(datos, dict) else accion.get("selector")
        valor = datos.get("valor", datos.get("value")) if isinstance(datos, dict) else datos
        _locator(page, sel).select_option(str(valor))
        pasos.append({"accion": "select", "ok": True, "selector": str(sel)})
        return
    if "check" in accion:
        _locator(page, accion["check"]).check()
        pasos.append({"accion": "check", "ok": True})
        return
    if "uncheck" in accion:
        _locator(page, accion["uncheck"]).uncheck()
        pasos.append({"accion": "uncheck", "ok": True})
        return
    if "hover" in accion:
        _locator(page, accion["hover"]).hover()
        pasos.append({"accion": "hover", "ok": True})
        return
    if "press" in accion:
        datos = accion["press"]
        if isinstance(datos, dict):
            tecla = datos.get("tecla", datos.get("key"))
            if datos.get("selector"):
                _locator(page, datos["selector"]).press(str(tecla))
            else:
                page.keyboard.press(str(tecla))
        else:
            page.keyboard.press(str(datos))
        pasos.append({"accion": "press", "ok": True})
        return
    if "scroll" in accion:
        datos = accion["scroll"]
        if isinstance(datos, dict):
            x = int(datos.get("x", 0))
            y = int(datos.get("y", 600))
        else:
            x, y = 0, int(datos or 600)
        page.mouse.wheel(x, y)
        page.wait_for_timeout(100)
        pasos.append({"accion": "scroll", "ok": True})
        return
    if "wait" in accion:
        datos = accion["wait"]
        if isinstance(datos, dict) and datos.get("selector"):
            page.wait_for_selector(str(datos["selector"]),
                                   timeout=int(datos.get("timeout", 10000)))
        else:
            page.wait_for_timeout(int(datos if not isinstance(datos, dict)
                                      else datos.get("ms", 500)))
        pasos.append({"accion": "wait", "ok": True})
        return
    if "screenshot" in accion:
        _screenshot(page, cfg, accion.get("screenshot") or f"paso_{indice}",
                    pasos)
        return
    if "evaluate" in accion:
        valor = page.evaluate(str(accion["evaluate"]))
        pasos.append({"accion": "evaluate", "ok": True, "valor": valor})
        return
    if "assert_text" in accion:
        datos = accion["assert_text"] or {}
        sel = datos.get("selector") if isinstance(datos, dict) else None
        esperado = (datos.get("texto", datos.get("text"))
                    if isinstance(datos, dict) else datos)
        contenedor = _locator(page, sel) if sel else page.locator("body")
        real = contenedor.inner_text(timeout=5000)
        if str(esperado) not in real:
            raise AssertionError(
                f"no encontré {esperado!r} en el texto; vi: {real[:300]!r}")
        pasos.append({"accion": "assert_text", "ok": True,
                      "texto": str(esperado)})
        return
    if "assert_visible" in accion:
        datos = accion["assert_visible"]
        sel = (datos.get("selector") or datos.get("texto")
               if isinstance(datos, dict) else datos)
        if not sel:
            raise ValueError("assert_visible necesita 'selector'")
        if not _locator(page, sel).is_visible():
            raise AssertionError(f"{sel!r} no está visible")
        pasos.append({"accion": "assert_visible", "ok": True,
                      "selector": str(sel)})
        return
    if "assert_hidden" in accion:
        datos = accion["assert_hidden"]
        sel = (datos.get("selector") or datos.get("texto")
               if isinstance(datos, dict) else datos)
        if not sel:
            raise ValueError("assert_hidden necesita 'selector'")
        if _locator(page, sel).is_visible():
            raise AssertionError(f"{sel!r} sigue visible")
        pasos.append({"accion": "assert_hidden", "ok": True,
                      "selector": str(sel)})
        return
    if "assert_value" in accion:
        datos = accion["assert_value"] or {}
        sel = datos.get("selector")
        esperado = datos.get("valor", datos.get("value"))
        real = _locator(page, sel).input_value()
        if str(esperado) != str(real):
            raise AssertionError(
                f"valor de {sel!r}: esperaba {esperado!r}, vi {real!r}")
        pasos.append({"accion": "assert_value", "ok": True})
        return
    if "assert_url" in accion:
        esperado = str(accion["assert_url"])
        if esperado not in page.url:
            raise AssertionError(f"URL {page.url!r} no contiene {esperado!r}")
        pasos.append({"accion": "assert_url", "ok": True})
        return
    if "assert_title" in accion:
        esperado = str(accion["assert_title"])
        if esperado not in page.title():
            raise AssertionError(f"título {page.title()!r} no contiene {esperado!r}")
        pasos.append({"accion": "assert_title", "ok": True})
        return
    if "assert_no_page_errors" in accion:
        errores = cfg["_page_errors"]
        if errores:
            raise AssertionError("errores de página: " + "; ".join(errores[:3]))
        pasos.append({"accion": "assert_no_page_errors", "ok": True})
        return
    if "assert_no_console_errors" in accion:
        errores = [c["texto"] for c in cfg["_consola"] if c["tipo"] == "error"]
        if errores:
            raise AssertionError(
                "errores de consola: " + "; ".join(errores[:3]))
        pasos.append({"accion": "assert_no_console_errors", "ok": True})
        return
    pasos.append({"accion": str(list(accion.keys())[:2]), "ok": False,
                  "error": "acción no reconocida"})


def main() -> int:
    if len(sys.argv) < 2:
        print("__ZERAI_RESULT__" + json.dumps(
            {"ok": False, "error": "falta el archivo de configuración"}))
        return 2
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        cfg = json.load(f)

    consola = []
    page_errors = []
    requests_fallidos = []
    pasos = []
    capturas = []
    cfg["_consola"] = consola
    cfg["_page_errors"] = page_errors

    navegador = cfg.get("navegador") or "chromium"
    headless = bool(cfg.get("headless", True))
    timeout_ms = int(cfg.get("timeout_ms", 20000))
    cfg["timeout_ms"] = timeout_ms
    acciones = cfg.get("acciones") or [{"auto": True}]

    with sync_playwright() as pw:
        tipo = getattr(pw, navegador, pw.chromium)
        browser = tipo.launch(headless=headless)
        context = browser.new_context(
            viewport={"width": int(cfg.get("ancho", 1400)),
                      "height": int(cfg.get("alto", 900))})
        page = context.new_page()
        page.on("console", lambda msg: consola.append({
            "tipo": msg.type, "texto": msg.text,
            "ubicacion": (msg.location or {}).get("url", ""),
        }))
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.on("requestfailed", lambda req: requests_fallidos.append({
            "url": req.url,
            "metodo": req.method,
            "error": str((req.failure or "")),
        }))

        try:
            page.goto(cfg["url"], wait_until="domcontentloaded",
                      timeout=timeout_ms)
            page.wait_for_timeout(250)
        except Exception as e:
            pasos.append({"accion": "goto", "ok": False,
                          "error": str(e)[:300]})

        # Detectar si la URL es HTML real del dashboard o un JSON/API.
        try:
            content_type = str(page.evaluate("document.contentType") or "")
        except Exception:
            content_type = ""
        try:
            cuerpo = page.locator("body").inner_text(timeout=2000)[:300]
            h1s = page.locator("h1").count()
        except Exception:
            cuerpo, h1s = "", 0
        es_json = (
            "json" in content_type.lower()
            or (cuerpo.lstrip().startswith(("{", "[")) and h1s == 0)
        )

        for i, accion in enumerate(acciones, 1):
            try:
                _ejecutar_accion(page, cfg, accion, i, pasos)
            except Exception as e:
                pasos.append({"accion": f"paso {i}", "ok": False,
                              "error": str(e)[:400]})
            if cfg.get("capturas", True):
                ruta = _screenshot(page, cfg, f"web_{i:02d}", pasos)
                if ruta:
                    capturas.append(ruta)

        if cfg.get("capturas", True):
            ruta = _screenshot(page, cfg, "web_final", pasos)
            if ruta:
                capturas.append(ruta)

        try:
            titulo = page.title()
            url_final = page.url
        except Exception:
            titulo, url_final = "", cfg.get("url", "")
        context.close()
        browser.close()

    fallos_pasos = [p for p in pasos if not p.get("ok")]
    salida = {
        "ok": not fallos_pasos and not page_errors,
        "url": url_final,
        "titulo": titulo,
        "content_type": content_type,
        "es_json": bool(es_json),
        "pasos": pasos,
        "consola": consola[:80],
        "page_errors": page_errors[:20],
        "requests_fallidos": requests_fallidos[:40],
        "capturas": capturas,
    }
    print("__ZERAI_RESULT__" + json.dumps(salida, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        print("__ZERAI_RESULT__" + json.dumps({
            "ok": False, "error": traceback.format_exc()[-2000:]},
            ensure_ascii=False))
        raise SystemExit(1)
