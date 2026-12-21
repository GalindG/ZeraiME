"""Con el servidor en marcha, prueba el editor en una ventana de Edge o Chromium."""
import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

def recorrido(page):
    page.goto("http://127.0.0.1:18761/")
    area = page.locator("#editor")
    def click(nombre):
        page.locator("#"+nombre).click()
    area.press_sequentially("Hoy voy a probar el bloc azul.\nUna nota azul con acentos y números: 2026.",delay=47)
    page.locator("#fontFamily").select_option("Georgia")
    page.locator("#fontSize").select_option("22")
    expect(area).to_have_css("font-size","22px")
    expect(area).to_have_css("font-family","Georgia")
    click("lineAdjustmentSwitch")
    expect(area).to_have_attribute("wrap","off")
    click("lineAdjustmentSwitch")
    page.keyboard.press("Control+f")
    page.locator("#searchText").fill("azul")
    page.locator("#replacement").fill("celeste")
    click("next")
    assert area.evaluate("e=>e.value.slice(e.selectionStart,e.selectionEnd)")=="azul"
    click("replaceText")
    assert area.input_value().count("celeste")==2
    click("closeFind")
    expect(page.locator("#statsDisplay")).to_contain_text("Rust")
    print("OK · tipografía, tamaño, ajuste de línea, búsqueda y reemplazo",flush=True)
    with page.expect_download() as evento:
        page.keyboard.press("Control+s")
    archivo=evento.value
    contenido=area.input_value()
    assert archivo.path().read_text(encoding="utf8")==contenido
    click("newNote")
    expect(area).to_have_value("")
    with page.expect_file_chooser() as selector:
        click("openTxt")
    selector.value.set_files({"name":"Ideas.txt","mimeType":"text/plain","buffer":contenido.encode("utf8")})
    expect(area).to_have_value(contenido)
    area.press("Control+End")
    area.press("Enter")
    area.press_sequentially("La fuente y el tamaño también se pueden cambiar.",delay=40)
    click("newNote")
    click("keep")
    contenido=area.input_value()
    assert "tamaño" in contenido
    esperado=f"{len(contenido.split())} palabras  ·  {len(contenido)} caracteres  ·  3 líneas  ·  Rust"
    expect(page.locator("#statsDisplay")).to_have_text(esperado)
    print("OK · abrir, guardar, Ctrl+S, conservar cambios y estadísticas de Rust",flush=True)
    with page.expect_download():
        click("saveTxt")
    for width in (360,1280):
        page.set_viewport_size({"width":width,"height":810})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print("OK · 360 y 1280 px",flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--visible",action="store_true")
    args=parser.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge" if os.name=="nt" else None,
            headless=not args.visible,slow_mo=380 if args.visible else 0)
        page=browser.new_page(accept_downloads=True,viewport={"width":1280,"height":810})
        page.set_default_timeout(5000)
        try:
            recorrido(page)
        finally:
            page.screenshot(path=str(Path(__file__).with_suffix(".png")))
            if args.visible:
                page.wait_for_timeout(8500)
            browser.close()
