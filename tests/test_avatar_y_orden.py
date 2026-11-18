import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from model.avatar_assets import INCLUIDO, cargar_cuadros, importar_avatar, manifest
from services import orden_carpetas as orden


class AvatarTests(TestCase):
    def test_zerai_mini_has_independent_frames_and_gestures_match_idle_height(self):
        datos = manifest(INCLUIDO)
        self.assertEqual(datos["tipo"], "sprites")
        nombres = {
            nombre
            for accion in datos["acciones"].values()
            for cuadros in accion.values()
            for nombre in cuadros
        }
        self.assertEqual(len(nombres), 92)
        for nombre in nombres:
            with Image.open(INCLUIDO / nombre) as img:
                self.assertEqual(img.size, (768, 768))
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.getchannel("A").getextrema(), (0, 255))
        for lado in ("derecha", "izquierda"):
            for accion in ("reposo", "girar", "abrir", "hablar", "saludar", "volumen", "ordenar", "pensando"):
                for frame in cargar_cuadros(INCLUIDO, datos, accion, 160, lado, alfa_suave=True):
                    alfa = frame.getchannel("A")
                    _, y0, _, y1 = alfa.point(lambda p: 255 if p >= 128 else 0).getbbox()
                    self.assertGreaterEqual(y1 - y0, 150)
                    self.assertIn(y1, (157, 158, 159))
                    self.assertTrue(any(alfa.histogram()[1:255]))

    def test_right_gaze_keeps_the_footing_aligned_across_the_intermediate_frames(self):
        datos = manifest(INCLUIDO)
        for tamano in (160, 315):
            reposo = cargar_cuadros(INCLUIDO, datos, "reposo", tamano, "derecha", alfa_suave=True)
            giros = cargar_cuadros(INCLUIDO, datos, "girar", tamano, "derecha", alfa_suave=True)
            centros = []
            for frame in (reposo[1], *giros, reposo[3]):
                y0, y1 = (round(y * tamano / 768) for y in (728, 755))
                suela = frame.getchannel("A").crop((0, y0, tamano, y1))
                xs = [i % tamano for i, v in enumerate(suela.tobytes()) if v >= 128]
                centros.append(sum(xs) / len(xs))
            self.assertLessEqual(
                max(abs(b - a) for a, b in zip(centros, centros[1:])), 2.0, centros
            )

    def test_import_large_still_loose_frames_layers_and_declared_atlas(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            destino = base / "avatares"
            sueltos = base / "sueltos"
            sueltos.mkdir()
            png = sueltos / "foto.png"
            Image.new("RGBA", (4096, 4096), "green").save(png)
            for origen in (png, sueltos):
                ruta = destino / importar_avatar(origen, destino)
                frame, = cargar_cuadros(ruta, manifest(ruta), "reposo", 60)
                self.assertEqual(frame.getpixel((30, 30)), (0, 128, 0, 255))

            capas = base / "capas"
            capas.mkdir()
            Image.new("RGBA", (100, 100), "green").save(capas / "cuerpo.png")
            ojos = Image.new("RGBA", (100, 100))
            ojos.paste("red", (20, 20, 45, 40))
            ojos.save(capas / "pupilas.png")
            ojos.paste("blue", (40, 55, 60, 75))
            ojos.save(capas / "boca_abierta.png")
            ruta = destino / importar_avatar(capas, destino)
            cerrado, abierto = cargar_cuadros(ruta, manifest(ruta), "hablar", 100)
            self.assertEqual(cerrado.getpixel((25, 25)), (255, 0, 0, 255))
            self.assertEqual(abierto.getpixel((50, 65)), (0, 0, 255, 255))

            atlas = base / "atlas"
            atlas.mkdir()
            sheet = Image.new("RGBA", (180, 80), "red")
            sheet.paste("blue", (0, 40, 180, 80))
            sheet.save(atlas / "hoja.png")
            (atlas / "avatar.json").write_text(json.dumps({
                "version": 1, "tipo": "atlas", "acciones": {
                    "reposo": {"archivo": "hoja.png", "columnas": 3,
                               "filas": 2, "fila": 0, "fila_izquierda": 1},
                },
            }), encoding="utf-8")
            ruta = destino / importar_avatar(atlas, destino)
            datos = manifest(ruta)
            for lado, color in (("derecha", (255, 0, 0, 255)), ("izquierda", (0, 0, 255, 255))):
                frames = cargar_cuadros(ruta, datos, "reposo", 64, lado)
                self.assertEqual(len(frames), 3)
                self.assertEqual(frames[0].getpixel((31, 31)), color)

    def test_import_keeps_independent_frames_for_each_direction(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            origen = base / "origen"
            data = {"version": 1, "tipo": "sprites", "acciones": {
                "reposo": {"derecha": ["derecha/01.png"], "izquierda": ["izquierda/01.png"]},
            }}
            for lado, color in (("derecha", "red"), ("izquierda", "blue")):
                folder = origen / lado
                folder.mkdir(parents=True)
                Image.new("RGBA", (40, 40), color).save(folder / "01.png")
            (origen / "avatar.json").write_text(json.dumps(data), encoding="utf-8")
            destino = base / "avatares"
            ruta = destino / importar_avatar(origen, destino)
            izquierda, = cargar_cuadros(ruta, manifest(ruta), "reposo", 40, "izquierda")
            self.assertEqual(izquierda.getpixel((20, 20)), (0, 0, 255, 255))

    def test_gestures_and_intermediate_turns_have_transparent_frames(self):
        datos = manifest(INCLUIDO)
        for accion in datos["acciones"]:
            with self.subTest(accion=accion):
                frames = cargar_cuadros(INCLUIDO, datos, accion, 160)
                self.assertEqual(len(frames), 2 if accion == "girar" else 4)
                for frame in frames:
                    self.assertEqual(frame.size, (160, 160))
                    self.assertEqual(frame.getchannel("A").getextrema(), (0, 255))
                    self.assertFalse(any(frame.getchannel("A").histogram()[1:255]))

    def test_manifest_without_threshold_still_removes_partial_alpha(self):
        datos = dict(manifest(INCLUIDO))
        datos.pop("umbral_alfa", None)
        for accion in datos["acciones"]:
            with self.subTest(accion=accion):
                frames = cargar_cuadros(INCLUIDO, datos, accion, 160)
                for frame in frames:
                    self.assertFalse(any(frame.getchannel("A").histogram()[1:255]))

    def test_left_atlases_have_binary_alpha(self):
        datos = manifest(INCLUIDO)
        for accion in ("reposo", "caminar", "saludar"):
            with self.subTest(accion=accion):
                frames = cargar_cuadros(INCLUIDO, datos, accion, 160,
                                        lado="izquierda")
                self.assertEqual(len(frames), 4)
                for frame in frames:
                    self.assertEqual(frame.size, (160, 160))
                    self.assertFalse(any(frame.getchannel("A").histogram()[1:255]))

    def test_left_side_uses_its_own_atlas(self):
        datos = manifest(INCLUIDO)
        derecho = cargar_cuadros(INCLUIDO, datos, "caminar", 160)
        izquierdo = cargar_cuadros(INCLUIDO, datos, "caminar", 160,
                                   lado="izquierda")
        self.assertNotEqual([frame.tobytes() for frame in derecho],
                            [frame.tobytes() for frame in izquierdo])

    def test_gaze_uses_distinct_poses_for_neutral_left_and_right(self):
        from unittest.mock import Mock
        from view.sprite_avatar import SpriteAvatar
        canvas = Mock()
        with patch("view.sprite_avatar.ImageTk.PhotoImage", side_effect=lambda f, **_: f), \
                patch("view.sprite_avatar.time.monotonic", return_value=0.0) as reloj:
            avatar = SpriteAvatar(INCLUIDO, manifest(INCLUIDO), canvas, 1, 160)
            avatar.actualizar(0)
            neutro = avatar.ultimo
            avatar.actualizar(1)
            derecha = avatar.ultimo
            self.assertIs(derecha, avatar.cache[("reposo", "derecha")][3])
            self.assertNotEqual(derecha.tobytes(), neutro.tobytes())
            avatar.actualizar(-1)
            self.assertEqual(avatar.lado, "izquierda")
            izquierda = avatar.ultimo
            self.assertIs(izquierda, avatar.cache[("reposo", "izquierda")][3])
            avatar.actualizar(1)
            self.assertEqual(avatar.lado, "derecha")
            self.assertIs(avatar.ultimo, derecha)
            reloj.return_value = 4.2
            avatar.actualizar(1)
            self.assertIs(avatar.ultimo, derecha)
            avatar.actualizar(-1)
            self.assertIs(avatar.ultimo, izquierda)
            avatar.actualizar(1)
            avatar.actualizar(0)
            self.assertIs(avatar.ultimo, avatar.cache[("reposo", "derecha")][2])
            reloj.return_value = 4.4
            avatar.actualizar(0)
            self.assertIs(avatar.ultimo, neutro)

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
