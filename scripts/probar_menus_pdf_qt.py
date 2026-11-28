"""Prueba visible de los diálogos PDF de ZeraiME con documentos desechables."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    base = parser.parse_args().carpeta.resolve()
    base.mkdir(parents=True, exist_ok=True)

    import pymupdf
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from services.tools import cache_proyecto
    from services.sessions import manager
    from view_qt import acrilico_qt
    from view_qt.acciones_qt import DialogoConvertir, DialogoPDF
    from view_qt.app_window_qt import ZeraiApp

    def crear(nombre, textos):
        with pymupdf.open() as pdf:
            for texto in textos:
                pdf.new_page().insert_text((72, 80), texto, fontsize=17)
            pdf.save(base / nombre)

    crear("original.pdf", ["Texto original", "Segunda hoja"])
    crear("portada.pdf", ["Portada"])
    with pymupdf.open(base / "original.pdf") as original, pymupdf.open() as escaneo:
        pagina = escaneo.new_page()
        pagina.insert_image(pagina.rect, pixmap=original[0].get_pixmap(dpi=180))
        escaneo.save(base / "escaneo.pdf")
    (base / "conversion.txt").write_text("Contenido para convertir.", encoding="utf-8")

    manager.iniciar()
    app = QApplication([])
    app.setApplicationName("ZeraiME")
    acrilico_qt.instalar_filtro(app)
    zerai = ZeraiApp()
    zerai.config["ruta_archivos"] = str(base)
    zerai._nuevo_chat()
    ventana, chat = zerai.cajones["chat"]
    ventana.show()
    sid = cache_proyecto.sesion_activa_id()
    avisos = []
    zerai.puente.resultado_pdf.connect(lambda s, t: avisos.append(t) if s == sid else None)

    def dialogo(cls, abrir, llenar):
        resultado = []

        def ejecutar():
            abierto = next(w for w in app.topLevelWidgets() if isinstance(w, cls) and w.isVisible())
            llenar(abierto)

            def terminar(texto):
                if texto not in {"Convirtiendo…", "Procesando PDF…"}:
                    resultado.append(texto)
                    abierto.accept()

            abierto.resultado.connect(terminar)
            abierto.btn.click()

        QTimer.singleShot(150, ejecutar)
        abrir()
        assert len(resultado) == 1 and not resultado[0].startswith("ERROR"), resultado

    def pdf(accion, nombre, entradas, *, portada=False, reemplazo=False):
        def llenar(d):
            d.accion.setCurrentText(accion)
            d.origenes = [str(base / r) for r in entradas]
            d.destino.setText(str(base / nombre))
            if portada:
                d.portada.setText(str(base / "portada.pdf"))
            if reemplazo:
                d.dato_edicion.setText("Texto original")
                d.valor_edicion.setText("Texto final")
        dialogo(DialogoPDF, zerai._abrir_dialogo_pdf, llenar)

    def comprobar(nombre, esperado):
        with pymupdf.open(base / nombre) as actual:
            assert [p.get_text().strip() for p in actual] == esperado, nombre
        print("VERIFICADO", nombre, flush=True)

    def probar():
        try:
            def llenar_conversion(d):
                d.origenes = [str(base / "conversion.txt")]
                d.formato.setCurrentText("pdf")
                d.salida_dir.setText(str(base))

            dialogo(DialogoConvertir, zerai._abrir_dialogo_convertir, llenar_conversion)
            with pymupdf.open(base / "conversion.pdf") as convertido:
                assert "Contenido para convertir" in convertido[0].get_text()
            print("VERIFICADO conversion.pdf", flush=True)
            pdf("Unir PDFs", "union.pdf", ["original.pdf", "conversion.pdf"], portada=True)
            with pymupdf.open(base / "union.pdf") as unido:
                assert len(unido) >= 4 and unido[0].get_text().strip() == "Portada"
            print("VERIFICADO union.pdf", flush=True)
            pdf("Dividir PDF", "division.pdf", ["original.pdf"], portada=True)
            comprobar("division_01.pdf", ["Portada", "Texto original"])
            comprobar("division_02.pdf", ["Portada", "Segunda hoja"])
            pdf("Editar PDF", "editado.pdf", ["original.pdf"], reemplazo=True)
            comprobar("editado.pdf", ["Texto final", "Segunda hoja"])
            comprobar("original.pdf", ["Texto original", "Segunda hoja"])
            pdf("Aplicar OCR", "ocr.pdf", ["escaneo.pdf"])
            with pymupdf.open(base / "ocr.pdf") as ocr, pymupdf.open(base / "escaneo.pdf") as escaneo:
                assert " ".join(ocr[0].get_text().split()) == "Texto original"
                assert ocr[0].get_pixmap().samples == escaneo[0].get_pixmap().samples
            print("VERIFICADO ocr.pdf", flush=True)
            app.processEvents()
            assert len(avisos) == 5, avisos
            zerai._nuevo_chat()
            chat._cargar_sesion(sid)
            reabierto = chat.historial.toPlainText()
            assert all(a.splitlines()[0] in reabierto for a in avisos)
            assert len([m for m in cache_proyecto.cargar_mensajes_sesion(sid)
                        if m["tipo"] == "resultado_pdf"]) == 5
            print("VERIFICADO historial tras reabrir la sesión", flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            app.exit(1)
        else:
            app.quit()

    QTimer.singleShot(300, probar)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
