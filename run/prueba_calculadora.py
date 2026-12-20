"""Verificación del HTML del recorrido con navegador aislado y sin red."""
from pathlib import Path
import os
import re
import sys
from playwright.sync_api import sync_playwright


def probar(html):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else None,
                                     chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True, accept_downloads=False, service_workers="block",
                                    viewport={"width": 460, "height": 760})
            page.set_default_timeout(4000)
            page.route("**/*", lambda route: route.abort())
            page.set_content(html)
            for teclas, esperado in [("4+7", "11"), ("2^8", "256"), ("9/0", "error")]:
                page.keyboard.press("Escape")
                for tecla in teclas:
                    page.keyboard.press(tecla)
                page.keyboard.press("Enter")
                page.wait_for_timeout(180)
                texto = page.locator("body").inner_text() + "\n" + "\n".join(page.locator("input").evaluate_all(
                    "xs => xs.map(x => x.value)"))
                patron = r"error|inválid|indefinid|cero|no definida" if esperado == "error" else rf"(?<!\d){esperado}(?!\d)"
                if not re.search(patron, texto, re.I):
                    return f"Al pulsar {teclas} y Enter debe aparecer {esperado}. Escape debe reiniciar."
            return ""
        finally:
            browser.close()


if __name__ == "__main__":
    if not Path(sys.argv[1]).is_file():
        sys.exit("No se generó la interfaz web.")
    problema = probar(Path(sys.argv[1]).read_text(encoding="utf8"))
    if problema:
        print(problema)
        sys.exit(1)
