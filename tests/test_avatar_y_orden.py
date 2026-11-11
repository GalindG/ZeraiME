import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from model.avatar_assets import INCLUIDO, cargar_cuadros, importar_avatar, manifest
from services import orden_carpetas as orden


class AvatarTests(TestCase):
    def test_atlases_have_four_transparent_frames_for_each_gesture(self):
        datos = manifest(INCLUIDO)
        for accion in datos["acciones"]:
            with self.subTest(accion=accion):
                frames = cargar_cuadros(INCLUIDO, datos, accion, 160)
                self.assertEqual(len(frames), 4)
                for frame in frames:
                    self.assertEqual(frame.size, (160, 160))
                    self.assertEqual(frame.getchannel("A").getextrema(), (0, 255))

    def test_import_preserves_original_gif_and_copies_frames(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            original = base / "dos cuadros.gif"
            Image.new("RGB", (20, 20), "red").save(original, save_all=True,
                append_images=[Image.new("RGB", (20, 20), "blue")], duration=200)
            nombre = importar_avatar(original, base / "avatares")
            destino = base / "avatares" / nombre
            self.assertEqual((destino / "avatar.gif").read_bytes(), original.read_bytes())
            self.assertEqual(len(cargar_cuadros(destino, manifest(destino), "reposo", 60)), 2)


class OrdenTests(TestCase):
    def test_rollback_after_a_crash_between_rename_and_confirmation(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "archivos"
            base.mkdir()
            diarios = Path(td) / "diarios"
            (base / "nota.txt").write_text("original", encoding="utf-8")
            base, foto = orden.inventario(base)
            movimientos, conflictos = orden.previsualizar(base, foto, [{"destino": "Texto"}])
            self.assertFalse(conflictos)
            mover = orden._mover
            def interrumpir(origen, destino):
                mover(origen, destino)
                raise SystemExit()
            with patch.object(orden, "_mover", side_effect=interrumpir):
                with self.assertRaises(SystemExit):
                    orden.aplicar(base, foto, movimientos, diarios)
            ruta, datos = next(orden.recuperables(diarios))
            self.assertEqual(json.loads(ruta.read_text(encoding="utf-8"))["antes"], foto)
            self.assertEqual(datos["pendiente"]["indice"], 0)
            self.assertEqual(orden.resolver_diario(ruta, True)["estado"], "revertido")
            self.assertEqual((base / "nota.txt").read_text(encoding="utf-8"), "original")
            self.assertFalse((base / "Texto").exists())

    def test_undo_leaves_an_external_edit_and_reports_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "archivos"
            base.mkdir()
            (base / "a.txt").write_text("a", encoding="utf-8")
            base, foto = orden.inventario(base)
            with self.assertRaises(ValueError):
                orden.previsualizar(base, foto, [{"destino": "../fuera"}])
            plan, _ = orden.previsualizar(base, foto, [{"destino": "{tipo}"}])
            ruta, datos = orden.aplicar(base, foto, plan, Path(td) / "diarios")
            self.assertEqual(datos["estado"], "aplicado")
            cambiado = base / "txt" / "a.txt"
            cambiado.write_text("cambio externo", encoding="utf-8")
            self.assertEqual(orden.resolver_diario(ruta, True)["estado"], "conflicto")
            self.assertEqual(cambiado.read_text(encoding="utf-8"), "cambio externo")
            self.assertFalse((base / "a.txt").exists())
