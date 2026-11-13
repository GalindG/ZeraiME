"""Verificación Fase 4 (Qt offscreen + servicios deterministas).

No abre ventanas visibles. Restaura la configuración al terminar y escribe
docs/capturas_qt/fase4_check.json. Los recorridos que necesitan audio real,
proveedor o hardware se registran aparte (ver docs/recuperacion-funcional-pyside6.md).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication([])

from model.config_manager import cargar_configuracion, guardar_configuracion

_snapshot = dict(cargar_configuracion())
_cfg = cargar_configuracion()
_cfg["escucha_continua_activa"] = False
guardar_configuracion(_cfg)

RESULTADOS = []
RESUMEN = {}


def check(q, nombre, cond, nota=""):
    RESULTADOS.append({"q": q, "nombre": nombre, "ok": bool(cond), "nota": str(nota)})


def pump(segundos):
    import time
    fin = time.time() + segundos
    while time.time() < fin:
        app.processEvents()
        time.sleep(0.02)


def medir_ram():
    import psutil
    m = psutil.Process().memory_info()
    return {"rss_mb": round(m.rss / 1e6, 1),
            "private_mb": round(getattr(m, "private", 0) / 1e6, 1)}


def main():
    from view_qt import acrilico_qt
    acrilico_qt.instalar_filtro(app)
    from view_qt.app_window_qt import ZeraiApp
    from view_qt import motor_aero as M

    z = ZeraiApp()
    pump(0.6)
    ram_reposo = medir_ram()

    import main_qt
    check("Q01", "lanzador Qt", callable(getattr(main_qt, "main", None)))

    z.quick_show()
    z.quick_entrada.setPlainText("a\nb\nc\nd\ne\nf\ng")
    alto = z.quick_entrada.height()
    z.quick.hide()
    z.quick_show()
    check("Q02", "borrador multilinea", alto > 60 and z.quick_entrada.toPlainText().count("\n") == 6,
          f"alto={alto}")

    p1 = z._lado_libre(z.quick)
    z.quick.move(100, 100)
    z.quick_show(anclado=True)
    x0 = z.quick.x()
    z.avatar.move(z.avatar.x() + 120, z.avatar.y())
    pump(0.5)
    p2 = z._lado_libre(z.quick)
    check("Q03", "anclaje junto al avatar", p1 != p2 and z.quick.x() != x0, f"{p1} {p2}")

    lim = z.avatar._limites()
    dentro_neg = z.avatar._ubicar(-5000, -5000)
    dentro_pos = z.avatar._ubicar(50000, 50000)
    check("Q04", "limites de avatar",
          all(lim.x() <= p[0] <= lim.x() + lim.width() for p in (dentro_neg, dentro_pos))
          and all(lim.y() <= p[1] <= lim.y() + lim.height() for p in (dentro_neg, dentro_pos)),
          f"limites={lim.x()},{lim.y()},{lim.width()},{lim.height()}")

    z._cambiar_vista(1)
    v1 = z.tab_general.isVisible()
    z._cambiar_vista(1)
    v2 = z.tab_general.isVisible()
    check("Q05", "vistas del maestro", v1 != v2, f"{v1}->{v2}")

    rol = z._rol_ui()
    antes = bool(z.config.get("modo_api_" + rol))
    z._quick_toggle_api()
    cambio = bool(z.config.get("modo_api_" + rol)) != antes
    z._quick_toggle_api()
    check("Q06", "Local/API por rol", cambio and bool(z.config.get("modo_api_" + rol)) == antes)

    from view_qt.api_settings_qt import DialogoApiQt
    dlg = DialogoApiQt(z.nombre_tema)
    check("Q07", "dialogo API con prueba", hasattr(dlg, "_probar"))
    dlg.close()

    z.quick_modo.setCurrentText("Código")
    z.quick_submodo.setCurrentText("Constructor")
    check("Q08", "Constructor desde cuadro", z.quick_proyecto.isVisible() and z.quick_submodo.isVisible())

    from view_qt.tabs_qt import PanelChat
    md = PanelChat._md("texto\n```python\nx=1\n```\n```parcial")
    check("Q09", "cercas completas y parciales", "<pre" in md and "parcial" in md)

    z._agregar_adjuntos_quick([str(ROOT / "docs" / "capturas_qt" / "fase4_muestra.png")])
    n_adj = len(z._quick_adjuntos)
    z._quick_adjuntos.pop()
    z._quick_chips()
    from model import runtime_settings
    vision_local = runtime_settings.obtener_ajustes().get("vision_local")
    check("Q10", "adjuntos y vision local off", n_adj == 1 and not z._quick_adjuntos and not vision_local,
          f"vision_local={vision_local}")

    sid = z.cajones["chat"][1].combo_sesiones.currentData()
    z.cajones["chat"][1]._refrescar_sesiones()
    z._detener()
    check("Q11", "sesion activa y detener", bool(sid), f"sesion={sid}")

    z._autorizar_todo = True
    z._revocar_permisos()
    check("Q12", "revocar autorizacion total", z._autorizar_todo is False)

    g = z.cajones["general"][1]
    g.ed_ia.setText("ZeraiFase4")
    g._guardar_identidad()
    check("Q13", "general guarda identidad", cargar_configuracion().get("nombre_ia") == "ZeraiFase4")

    p = z.cajones["programas"][1]
    p.ed_alias.setText("fase4_tmp_prog")
    p.ed_ruta.setText(r"C:\no_existe_fase4.exe")
    p._agregar()
    err = p.lbl_error.text()
    p.ed_alias.setText("fase4_tmp_prog")
    p.ed_ruta.setText(sys.executable)
    p._agregar()
    agregado = "fase4_tmp_prog" in (cargar_configuracion().get("programas") or {})
    p._eliminar("fase4_tmp_prog")
    check("Q14", "programas valida y agrega", bool(err) and agregado)

    tmp = Path(tempfile.mkdtemp(prefix="fase4_"))
    try:
        archivos = tmp / "archivos"
        archivos.mkdir()
        (archivos / "nota.txt").write_text("original", encoding="utf-8")
        from services import orden_carpetas as orden
        base, foto = orden.inventario(archivos)
        movs, _ = orden.previsualizar(base, foto, [{"destino": "Texto"}])
        diarios = tmp / "diarios"
        ruta_diario, _datos = orden.aplicar(base, foto, movs, diarios)
        movido = (archivos / "Texto" / "nota.txt").exists()
        estado = orden.resolver_diario(ruta_diario, True)["estado"]
        restaurado = (archivos / "nota.txt").read_text(encoding="utf-8") == "original"
        check("Q15", "orden reversible", movido and estado == "revertido" and restaurado, estado)

        from services.run_context import RunContext, usar
        from services import session_checkpoint as scp
        run = RunContext.crear("fase4_check", str(tmp), {})
        with usar(run):
            scp.actualizar(estado="generando", objetivo_proyecto="proyecto de prueba fase 4")
            scp.antes_tool("crear", {"nombre": "a.py", "contenido": "x"})
            bloqueo = False
            try:
                scp.antes_tool("crear", {"nombre": "a.py", "contenido": "x"})
            except ValueError:
                bloqueo = True
            run.cancel()
            scp.actualizar(estado="interrumpido")
            datos = scp.cargar()
            recuperacion = scp.contexto_recuperacion()
            objetivo = scp.objetivo_proyecto("pedido nuevo")
        check("Q11b", "checkpoint no repite escritura",
              bloqueo and datos.get("estado") == "interrumpido" and bool(recuperacion)
              and objetivo == "proyecto de prueba fase 4")
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    z.aplicar_tema("Aero Dark")
    t1 = z.nombre_tema
    z.aplicar_tema("Aero Violet")
    t2 = z.nombre_tema
    z.aplicar_tema("Frutiger Aero")
    check("Q16", "temas con ventanas abiertas", (t1, t2) == ("Aero Dark", "Aero Violet"))

    for nombre in ("general", "programas", "chat"):
        if not z.cajones[nombre][0].isVisible():
            z.toggle(nombre)
    pump(0.5)
    ram_paneles = medir_ram()

    resultado = {
        "resultados": RESULTADOS,
        "ram_reposo": ram_reposo,
        "ram_paneles_offscreen": ram_paneles,
        "dpr": app.primaryScreen().devicePixelRatio(),
        "monitores": len(app.screens()),
    }
    RESUMEN.update(resultado)
    salida = ROOT / "docs" / "capturas_qt" / "fase4_check.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")


try:
    main()
except Exception as exc:
    import traceback
    traceback.print_exc()
    RESULTADOS.append({"q": "ERROR", "nombre": type(exc).__name__, "ok": False,
                       "nota": str(exc)[:300]})
finally:
    guardar_configuracion(_snapshot)
    app.quit()

for r in RESULTADOS:
    print(f"{r['q']} {'PASS' if r['ok'] else 'FAIL'} {r['nombre']} {r['nota']}")
print(json.dumps({"ram_reposo": RESUMEN.get("ram_reposo"),
                  "ram_paneles": RESUMEN.get("ram_paneles_offscreen"),
                  "monitores": RESUMEN.get("monitores"),
                  "dpr": RESUMEN.get("dpr")}, ensure_ascii=False))
