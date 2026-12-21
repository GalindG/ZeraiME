"""Pruebas declarativas de HTML local. El plan nunca contiene código ejecutable."""

import json
import os
import re
from collections import deque

from services.run_context import comprobar

ORIGEN = "https://prueba.invalid/"
CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data:; form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'"
)


def validar(plan):
    if not isinstance(plan, list) or not 1 <= len(plan) <= 10:
        raise ValueError("Se requieren de 1 a 10 casos")
    for caso in plan:
        if not isinstance(caso, list) or not 1 <= len(caso) <= 30:
            raise ValueError("Caso demasiado largo o vacío")
        for paso in caso:
            if (
                not isinstance(paso, list)
                or not paso
                or not all(isinstance(x, str) and len(x) <= 160 for x in paso)
            ):
                raise ValueError("Paso inválido")
            n = {
                "fill": 3,
                "click": 2,
                "reload": 1,
                "text": 3,
                "count": 3,
                "value": 3,
                "select": 3,
            }.get(paso[0])
            if len(paso) != n or (
                n > 1 and not re.fullmatch(r"[\w#.* >:+()\[\]='-]+", paso[1])
            ):
                raise ValueError("Acción o selector inválido")
        if caso[-1][0] not in ("text", "value", "count"):
            raise ValueError("Falta una comprobación final")
    return plan


def pagina(ctx, html):
    ctx.route(
        "**/*",
        lambda r: (
            r.fulfill(
                body=html,
                content_type="text/html; charset=utf-8",
                headers={"Content-Security-Policy": CSP},
            )
            if r.request.url == ORIGEN
            else r.abort()
        ),
    )
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    page = ctx.new_page()
    page.on("popup", lambda p: p.close())
    return page


def evaluar(browser, html, plan, captura=None):
    from playwright.sync_api import Error

    validar(plan)
    fallos = []
    for numero, caso in enumerate(plan, 1):
        comprobar()
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        try:
            page = pagina(ctx, html)
            page.set_default_timeout(1700)
            errores = []
            page.on(
                "pageerror", lambda e, errores=errores: errores.append(str(e)[:150])
            )
            paso = ["inicio"]
            try:
                page.goto(ORIGEN)
                for paso in caso:
                    comprobar()
                    op = paso[0]
                    if op == "reload":
                        page.reload()
                    else:
                        el = page.locator("css=" + paso[1])
                        if op == "click":
                            el.first.click()
                        elif op == "fill":
                            el.first.fill(paso[2])
                        elif op == "select":
                            el.first.select_option(paso[2])
                        else:
                            valor = (
                                str(el.count())
                                if op == "count"
                                else el.first.input_value()
                                if op == "value"
                                else el.first.inner_text().strip()
                            )
                            if valor != paso[2]:
                                raise AssertionError(
                                    f"esperado {paso[2]!r}, observado {valor[:80]!r}"
                                )
                    if errores:
                        raise AssertionError(errores[0])
            except (Error, AssertionError) as exc:
                fallos.append(f"Caso {numero}, {paso}: {str(exc)[:190]}")
            if captura and numero == 1:
                page.screenshot(path=str(captura))
        finally:
            ctx.close()
    return fallos


def revisar(root, html, pedido, generar, remoto, traza, visible=False):
    from playwright.sync_api import sync_playwright

    from services.entrega_directa import acciones_vacias, bloque

    pruebas = root / "tests"
    path = pruebas / "interacciones.json"
    if (
        pruebas.is_symlink()
        or path.is_symlink()
        or not path.resolve().is_relative_to(root.resolve())
    ):
        raise ValueError("Ruta no admitida")
    if path.exists() and (not path.is_file() or path.stat().st_size > 32000):
        raise ValueError("No hay plan válido")
    plan = validar(json.loads(path.read_text(encoding="utf8"))) if path.exists() else []
    pruebas.mkdir(exist_ok=True)
    historial = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge" if os.name == "nt" else None,
            chromium_sandbox=True,
            headless=not visible,
            slow_mo=90 if visible else 0,
        )
        try:

            def probar(fuente):
                botones = explorar(browser, fuente)
                problemas = {
                    f"Botón {nombre}": f"{estado} {detalle}"
                    for nombre, estado, detalle in botones
                    if estado in ("error", "sin cambio observable", "sin probar")
                }
                if plan:
                    for fallo in evaluar(browser, fuente, plan):
                        clave = fallo.split(",")[0]
                        problemas[clave] = (
                            fallo
                            + " secuencia: "
                            + str(plan[int(clave.split()[1]) - 1])[:300]
                        )
                activos = {n for n, e, _ in botones if e == "efecto"}
                historial.append({"botones": botones, "fallos": problemas})
                if traza:
                    traza(
                        {
                            "tipo": "aviso",
                            "texto": f"Revisión web · {len(botones)} controles · {len(problemas)} incidencias",
                        }
                    )
                return problemas, activos

            errores, activos = probar(html)
            vistos = {html}
            intento = estancado = 0
            while errores and estancado < 3:
                objetivo = list(errores)[estancado % len(errores)]
                intento += 1
                estancado += 1
                comprobar()
                script = list(
                    re.finditer(
                        r"<script\s*>(.*?)</script\s*>", html, re.IGNORECASE | re.DOTALL
                    )
                )
                if len(script) != 1:
                    break
                m = script[0]
                if traza:
                    traza(
                        {
                            "tipo": "aviso",
                            "texto": f"Reparando JavaScript · intento {intento}",
                        }
                    )
                orden = (
                    "Corrige el JavaScript. Responde únicamente con un bloque javascript completo, sin HTML. "
                    "Mantén los IDs del documento y todas las funciones. No alteres las pruebas. "
                    "No uses eval, red ni librerías. Soluciona las causas, sin fijar valores de prueba. "
                    "Revisa validación de tipos, mutaciones y estado inicial. " + pedido
                )
                if estancado > 1:
                    orden += " Cambia de estrategia y simplifica el estado. Prioriza el primer fallo."
                cuerpo = re.sub(
                    r"<style\b[^>]*>.*?</style>",
                    "",
                    html[: m.start()],
                    flags=re.IGNORECASE | re.DOTALL,
                )
                orden += (
                    " Si se comprueba texto exacto, evita prefijos y etiquetas dentro de ese elemento. Prioridad: "
                    + objetivo
                    + ". Conserva las acciones que ya funcionan."
                )
                if re.search(r"\benteros?\b", pedido, re.IGNORECASE) and re.search(
                    r"parseInt|Math\.(floor|round|trunc)", m[1]
                ):
                    orden += (
                        " No trunques entradas antes de validar. parseInt acepta decimales y descarta "
                        "la fracción. Usa Number sobre el valor íntegro y rechaza vacíos y "
                        "!Number.isSafeInteger(valor) antes de modificar el estado."
                    )
                info = (
                    "\n".join(f"{k}: {v}" for k, v in errores.items())[:1400]
                    + "\n"
                    + cuerpo[-2000:]
                    + "\n"
                    + m[1]
                )
                nuevo = bloque(generar(orden, info, remoto), "js")
                if (
                    not nuevo
                    or "</script" in nuevo.lower()
                    or re.search(r"\b(?:eval|Function)\s*\(", nuevo)
                ):
                    continue
                candidato = html[: m.start(1)] + nuevo + html[m.end(1) :]
                if candidato in vistos or acciones_vacias(candidato):
                    continue
                vistos.add(candidato)
                fallos, nuevos = probar(candidato)
                if (
                    fallos.keys() < errores.keys()
                    and activos <= nuevos
                    and all(
                        k[6:] in nuevos
                        for k in errores.keys() - fallos.keys()
                        if k.startswith("Botón ") and k != "Botón inicio"
                    )
                ):
                    html, errores, activos = candidato, fallos, nuevos
                    estancado = 0
        finally:
            browser.close()
    for n in range(100):
        informe = pruebas / f"resultado-web-{n}.json"
        if not informe.exists() and not informe.is_symlink():
            with informe.open("x", encoding="utf8") as f:
                json.dump(
                    {
                        "casos": len(plan),
                        "intentos": historial,
                        "fallos_finales": errores,
                    },
                    f,
                    indent=2,
                    ensure_ascii=False,
                )
            break
    return html, (
        f"Probé {len(activos)} botones con efecto y {len(plan)} casos en {len(historial)} ejecuciones. "
        + (
            "Incidencias: " + ", ".join(errores)
            if errores
            else "Sin fallos detectados."
        )
    )


ETIQUETAS = """els=>els.map((b,i)=>[b.id,b.getAttribute('aria-label')||
                    b.innerText||b.value||b.title||b.id||('botón '+i)])"""
BOTONES = (
    "button, input[type=button], input[type=submit], input[type=reset], [role=button]"
)
ESTADO = """() => JSON.stringify([document.body.innerHTML, location.href,
 Array.from(document.querySelectorAll('input,textarea,select'),e=>[e.value,e.checked]),
 Object.entries(localStorage),Object.entries(sessionStorage)])"""


def explorar(browser, html):
    """Prueba cada control en una página limpia y reproduce rutas a botones nuevos."""
    from playwright.sync_api import Error

    cola = deque([[]])
    inactivos = {}
    activacion = None
    cantidad_inicial = 0
    vistos = set()
    resultados = []
    while cola and len(resultados) < 40:
        comprobar()
        camino = cola.popleft()
        # Un botón de borrado puede tener efecto solo tras añadir contenido.
        if len(camino) == 1 and activacion and camino != activacion:
            camino = activacion + camino
        ctx = browser.new_context(service_workers="block", accept_downloads=False)
        try:
            page = pagina(ctx, html)
            page.set_default_timeout(1300)
            errores, eventos = [], []
            page.on(
                "pageerror", lambda e, errores=errores: errores.append(str(e)[:180])
            )
            page.on(
                "dialog",
                lambda d, eventos=eventos: (eventos.append("diálogo"), d.dismiss()),
            )
            page.on(
                "filechooser",
                lambda _, eventos=eventos: eventos.append("selector de archivo"),
            )
            page.on("download", lambda _, eventos=eventos: eventos.append("descarga"))
            page.on("popup", lambda _, eventos=eventos: eventos.append("ventana"))
            page.goto(ORIGEN)
            if errores:
                resultados.append(["inicio", "error", errores[0]])
                break
            for indice, nombre in camino:
                for campo in page.locator(
                    "input:visible:not([readonly]):enabled, textarea:visible:enabled"
                ).all()[:16]:
                    tipo = campo.get_attribute("type") or "text"
                    if (
                        tipo in ("text", "search", "email", "number", "url", "tel")
                        and not campo.input_value()
                    ):
                        valor = {
                            "number": campo.get_attribute("min") or "12",
                            "email": "a@example.org",
                            "url": "https://example.org",
                            "tel": "123456",
                        }.get(tipo, "Prueba")
                        campo.fill(valor)
                el = page.locator(BOTONES).nth(indice)
                if len(camino) > 1 and (indice, nombre) == camino[-1]:
                    # La acción anterior puede haber reordenado los controles.
                    entradas = page.locator(BOTONES).evaluate_all(ETIQUETAS)
                    if (
                        indice >= len(entradas)
                        or entradas[indice][1].strip()[:75] != nombre
                    ):
                        indice = next(
                            (
                                i
                                for i, (_, n) in enumerate(entradas)
                                if n.strip()[:75] == nombre
                            ),
                            indice,
                        )
                        el = page.locator(BOTONES).nth(indice)
                antes = page.evaluate(ESTADO)
                eventos.clear()
                el.click()
                page.wait_for_timeout(240)
                if errores:
                    resultados.append([nombre, "error", errores[0]])
                    break
                efecto = eventos or antes != page.evaluate(ESTADO)
            else:
                if camino:
                    resultados.append(
                        [
                            nombre,
                            "efecto" if efecto else "sin cambio observable",
                            ",".join(eventos),
                        ]
                    )
                botones = page.locator(BOTONES)
                etiquetas = botones.evaluate_all(ETIQUETAS)
                if len(etiquetas) > 80:
                    resultados.append(
                        ["recorrido", "sin probar", "más de 80 controles"]
                    )
                if len(camino) == 1 and efecto and len(etiquetas) > cantidad_inicial:
                    activacion = camino
                if not camino:
                    cantidad_inicial = len(etiquetas)
                for i, (id_, nombre) in enumerate(etiquetas[:80]):
                    el = botones.nth(i)
                    if not el.is_visible():
                        continue
                    nombre = nombre.strip()[:75]
                    clave = (
                        id_,
                        nombre,
                        sum(e == [id_, nombre] for e in etiquetas[:i]),
                    )
                    if clave in vistos:
                        continue
                    if el.is_disabled():
                        inactivos[clave] = nombre
                        continue
                    inactivos.pop(clave, None)
                    vistos.add(clave)
                    if len(camino) < 4:
                        cola.append(camino + [(i, nombre)])
                    else:
                        resultados.append([nombre, "sin probar", "profundidad máxima"])
        except Error as exc:
            resultados.append(
                [camino[-1][1] if camino else "inicio", "sin probar", str(exc)[:140]]
            )
        finally:
            ctx.close()
    if cola:
        resultados.append(
            [
                "recorrido",
                "sin probar",
                f"{len(cola)} pendientes por límite de exploración",
            ]
        )
    resultados.extend([n, "deshabilitado", ""] for n in inactivos.values())
    return resultados
