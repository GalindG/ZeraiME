"""Prueba visible del chat Qt con el proveedor configurado y adjuntos reales.

Pasa un archivo UTF-8 con la petición y los archivos que se adjuntarán. La
carpeta de salida es el Escritorio. El perfil activo se lee sin modificarlo.
"""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("peticion", type=Path)
    parser.add_argument("adjuntos", nargs="*", type=Path)
    parser.add_argument("--editar", type=Path)
    parser.add_argument("--detener", action="store_true")
    parser.add_argument("--ventana", type=int)
    parser.add_argument("--sesion", help="Retoma este trabajo pendiente sin volver a adjuntar los archivos.")
    parser.add_argument("--solo-editar", action="store_true")
    parser.add_argument("--arrastrar", action="store_true")
    parser.add_argument("--referencia", type=Path)
    parser.add_argument("--formato-libre", type=Path)
    parser.add_argument("--pdf-registrado", type=Path)
    args = parser.parse_args()

    from PySide6.QtCore import QMimeData, QPoint, QPointF, QTimer, QUrl, Qt
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    from model.provider_config import api_disponible, obtener_config_api
    from services.tareas_documentos import carpeta_escritorio
    from services.sessions import manager
    from services.tools.cache_proyecto import sesion_activa_id
    from view_qt import acrilico_qt
    from view_qt.app_window_qt import ZeraiApp

    if not api_disponible(obtener_config_api("chat")):
        parser.error("Configura el perfil API de chat.")
    manager.iniciar()
    interfaz = QApplication([])
    interfaz.setQuitOnLastWindowClosed(False)
    interfaz.setApplicationName("ZeraiME")
    acrilico_qt.instalar_filtro(interfaz)
    zerai = ZeraiApp()
    zerai.config.update(ruta_archivos=str(carpeta_escritorio()), modo_api_chat=True)
    if args.ventana:
        perfiles = {rol: obtener_config_api(rol) for rol in ("chat", "codigo", "vision")}
        perfiles["chat"] = dict(perfiles["chat"], context_window=args.ventana)
        zerai.config["_proveedores"] = perfiles
    ventana, chat = zerai.cajones["chat"]
    if args.sesion:
        chat._cargar_sesion(args.sesion)
    else:
        zerai._nuevo_chat()
    ventana.show()
    chat.set_proyecto(str(carpeta_escritorio()))
    sid = chat.combo_sesiones.currentData() or sesion_activa_id()
    if args.pdf_registrado:
        manager.actualizar(sid, ultimo_documento={"pdf": str(args.pdf_registrado.resolve(strict=True))})
    print(f"SESION {sid}", flush=True)
    fase = "creacion"

    def enviar(texto):
        chat.entrada.setText(texto.strip())
        chat._enviar()

    def soltar(superficie, archivos):
        mime = QMimeData()
        rutas = [str(p.resolve(strict=True)) for p in archivos]
        mime.setUrls([QUrl.fromLocalFile(p) for p in rutas])
        entrada = QDragEnterEvent(QPoint(10, 10), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        suelta = QDropEvent(QPointF(10, 10), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(superficie, entrada)
        QApplication.sendEvent(superficie, suelta)
        assert entrada.isAccepted() and suelta.isAccepted() and set(rutas) <= set(chat.adjuntos_actuales())
        print("ARRASTRE VERIFICADO", len(rutas), type(superficie).__name__, flush=True)

    def traza(evento):
        nonlocal fase
        tipo = evento.get("tipo")
        if tipo in {"plan", "pensamiento", "tool_inicio", "tool_fin", "evidencia_documental", "verificacion", "aviso"}:
            print("TRAZA", tipo, evento.get("nombre") or evento.get("texto") or
                  evento.get("hoja") or sum(p.get("hecho", False) for p in evento.get("items", [])),
                  flush=True)
        if (args.detener and fase == "creacion" and tipo == "tool_inicio"
                and evento.get("nombre") == "compilar_documento"):
            fase = "detencion"
            QTimer.singleShot(120, chat.btn_detener.click)

    def respuesta(texto):
        nonlocal fase
        print("RESPUESTA", texto, flush=True)
        if fase == "detencion" and "borrador" in texto and "reanuda" in texto:
            fase = "reanudacion"
            QTimer.singleShot(650, lambda: enviar("Reanuda el documento pendiente."))
        elif fase in {"creacion", "reanudacion"} and texto.startswith("Listo.") and args.editar:
            fase = "edicion"
            if args.referencia:
                import shutil
                publicado = Path(next(l.split("PDF: ", 1)[1] for l in texto.splitlines()
                                      if l.startswith("Listo. PDF: ")))
                shutil.copyfile(publicado, args.peticion.parent / "prueba-portada-creacion.pdf")
            QTimer.singleShot(650, lambda: enviar(args.editar.read_text(encoding="utf-8-sig")))
        elif fase == "edicion" and texto.startswith("Listo.") and args.referencia:
            fase = "referencia"
            import shutil
            publicado = Path(next(l.split("PDF: ", 1)[1] for l in texto.splitlines()
                                  if l.startswith("Listo. PDF: ")))
            shutil.copyfile(publicado, args.peticion.parent / "prueba-portada-moderna.pdf")

            def copiar_estilo():
                soltar(zerai.avatar, [args.referencia])
                enviar("Edita la portada del último PDF con el mismo estilo del PDF de referencia "
                       "que acabo de adjuntar. Conserva el contenido y guárdalo en el Escritorio.")
            QTimer.singleShot(650, copiar_estilo)
        else:
            print("PRUEBA TERMINADA", fase, flush=True)

    zerai.puente.traza.connect(traza)
    zerai.puente.respuesta.connect(respuesta)
    zerai.puente.resultado_pdf.connect(lambda sesion, _: print("AVISO PDF", sesion, flush=True))

    def comenzar():
        if args.formato_libre:
            soltar(zerai.avatar, [args.formato_libre])
            chat.quitar_adjunto_ruta(str(args.formato_libre.resolve()))
        if args.adjuntos:
            if args.arrastrar:
                soltar(chat.historial.viewport(), args.adjuntos)
            else:
                chat.agregar_adjuntos([str(p.resolve(strict=True)) for p in args.adjuntos])
        if args.sesion:
            enviar(args.peticion.read_text(encoding="utf-8-sig") if args.solo_editar
                   else "Reanuda el documento pendiente.")
        else:
            enviar(args.peticion.read_text(encoding="utf-8-sig"))

    QTimer.singleShot(500, comenzar)
    return interfaz.exec()


if __name__ == "__main__":
    sys.exit(main())
