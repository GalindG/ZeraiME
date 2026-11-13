"""Avatar animado ZeraiME en PySide6 (porta view/sprite_avatar + avatar_widget).

Sprite por atlas (model.avatar_assets), mirada que sigue al mouse, parpadeo,
gesto al hablar y globo de texto. QTimer detenido si está oculto (RAM/CPU).
"""

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QPoint
from PySide6.QtGui import QPixmap, QImage, QCursor, QRegion
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout

from model.avatar_assets import manifest, cargar_cuadros
from model.config_manager import cargar_configuracion

RAIZ_AVATARES = Path(__file__).resolve().parents[1] / "resources" / "avatars"
UMBRAL_LADO = 0.4
UMBRAL_GIRO = 0.5


def _pixmap(img):
    q = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
               QImage.Format_RGBA8888)
    return QPixmap.fromImage(q)


class Globo(QWidget):
    def __init__(self, tema_nombre, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet(
            "background:rgba(30,60,90,200);color:#fff;border-radius:10px;"
            "padding:8px;font-size:12px;")
        lay.addWidget(self.lbl)
        self.resize(240, 90)
        self.hide()

    def mostrar(self, texto, pos):
        self.lbl.setText(texto)
        self.move(pos)
        self.show()
        self.raise_()


class AvatarQt(QWidget):
    clic = Signal()
    doble_clic = Signal()
    clic_derecho = Signal()
    geometria = Signal()
    hover = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setAttribute(Qt.WA_TranslucentBackground, True)
        lay.addWidget(self.label)
        self.globo = Globo("Frutiger Aero")
        self._tam = 200
        self._cache = {}
        self._lado = "derecha"
        self._hablando = False
        self._inicio = time.monotonic()
        self._indice = -1
        self._drag = None
        self._destino = None
        self._walk = QTimer(self)
        self._walk.setInterval(40)
        self._walk.timeout.connect(self._paso_caminar)
        self.cargar()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(160)
        self._restaurar_pos()

    def _limites(self):
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def _ubicar(self, x, y):
        a = self._limites()
        x = max(a.x(), min(int(x), a.x() + a.width() - self.width()))
        y = max(a.y(), min(int(y), a.y() + a.height() - self.height()))
        return x, y

    def _restaurar_pos(self):
        try:
            cfg = cargar_configuracion()
            pos = cfg.get("avatar_pos") or cfg.get("avatar_posicion")
            if pos:
                self.move(*self._ubicar(*pos))
        except Exception:
            pass

    def guardar_pos(self):
        try:
            cfg = cargar_configuracion()
            cfg["avatar_pos"] = [self.x(), self.y()]
            cfg["avatar_posicion"] = [self.x(), self.y()]
            guardar_configuracion(cfg)
        except Exception:
            pass

    def caminar_hasta(self, x, y):
        self._destino = self._ubicar(x, y)
        self._walk.start()

    def _paso_caminar(self):
        if not self._destino:
            self._walk.stop()
            return
        cx, cy = self.x(), self.y()
        tx, ty = self._destino
        dx, dy = tx - cx, ty - cy
        if abs(dx) + abs(dy) < 6:
            self._walk.stop()
            return
        step = 14
        nx = cx + (step if dx > 0 else -step) if abs(dx) > step else tx
        ny = cy + (step if dy > 0 else -step) if abs(dy) > step else ty
        self.move(nx, ny)

    def moveEvent(self, e):
        super().moveEvent(e)
        self.geometria.emit()

    def _carpeta_datos(self):
        cfg = cargar_configuracion()
        nombre = cfg.get("avatar_activo") or "Zerai_Mini"
        for base in (Path(cfg.get("avatar_dir", "")) if cfg.get("avatar_dir") else None,
                     RAIZ_AVATARES / nombre,
                     Path.home() / "AppData" / "Roaming" / "ZeraiME" / "avatares" / nombre):
            if base and (Path(base) / "avatar.json").is_file():
                datos = manifest(base)
                if datos:
                    return Path(base), datos
        return None, None

    def cargar(self):
        carpeta, datos = self._carpeta_datos()
        self._carpeta, self._datos = carpeta, datos
        self._cache.clear()
        if not datos:
            self.label.setText("Zerai")
            return
        try:
            v = float(cargar_configuracion().get("avatar_escala", 1.0))
            if v > 2.5:
                v = v / 100.0
            coef = min(2.0, max(0.5, v))
        except Exception:
            coef = 1.0
        self._tam = max(80, int(200 * coef))
        self._fps_interval = 1 / max(1, min(5, int(datos.get("fps", 5))))
        self.resize(self._tam, self._tam)
        self.setMask(QRegion(0, 0, self._tam, self._tam))
        self._tick()

    def _cuadros(self, accion, lado):
        key = (accion, lado)
        if key not in self._cache:
            frames = cargar_cuadros(self._carpeta, self._datos, accion,
                                    self._tam, lado=lado)
            self._cache[key] = [_pixmap(f) for f in frames]
            while len(self._cache) > 6:
                self._cache.pop(next(iter(self._cache)))
        return self._cache[key]

    def escala(self, pct):
        self._tam = max(80, int(200 * pct / 100))
        self.cargar()

    def hablar_iniciar(self, texto=""):
        self._hablando = True
        self._inicio = time.monotonic()
        if texto:
            self.globo.mostrar(texto, self.mapToGlobal(QPoint(self.width() + 6, 0)))

    def hablar_detener(self):
        self._hablando = False
        self.globo.hide()

    def _tick(self):
        if not self.isVisible() or not self._datos:
            return
        centro = self.mapToGlobal(QPoint(self.width() // 2, self.height() // 2))
        cur = QCursor.pos()
        dx = (cur.x() - centro.x()) / max(1, self.width() * 2)
        if dx < -UMBRAL_LADO:
            self._lado = "izquierda"
        elif dx > UMBRAL_LADO:
            self._lado = "derecha"
        if self._hablando:
            accion = "hablar"
            try:
                cuadros = self._cuadros(accion, self._lado)
            except Exception:
                cuadros = self._cuadros("reposo", self._lado)
            t = time.monotonic() - self._inicio
            idx = int(t / self._fps_interval) % max(1, len(cuadros))
        else:
            accion = "reposo"
            cuadros = self._cuadros("reposo", self._lado)
            t = time.monotonic() - self._inicio
            if self._datos.get("mirada") and len(cuadros) >= 4:
                if dx < -UMBRAL_GIRO:
                    idx = self._datos.get("cuadro_mirada_izquierda", 0)
                elif dx > UMBRAL_GIRO:
                    idx = self._datos.get("cuadro_mirada_derecha", 3)
                else:
                    idx = 2 if (t % 4.3 > 4.1) else 1
            else:
                idx = min(1, len(cuadros) - 1)
        idx = idx % max(1, len(cuadros))
        if idx != self._indice or not self.label.pixmap():
            self._indice = idx
            self.label.setPixmap(cuadros[idx])

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        elif e.button() == Qt.RightButton:
            self.clic_derecho.emit()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            nx, ny = e.globalPosition().toPoint() - self._drag
            self.move(*self._ubicar(nx, ny))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.guardar_pos()
            self.clic.emit()
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.doble_clic.emit()
        super().mouseDoubleClickEvent(e)

    def enterEvent(self, e):
        self.hover.emit(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover.emit(False)
        super().leaveEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        self.globo.hide()
        super().hideEvent(e)

    def _aplicar_region(self):
        try:
            import ctypes
            from PySide6.QtGui import QGuiApplication
            dpr = QGuiApplication.primaryScreen().devicePixelRatioF() or 1.0
            geo = self.geometry()
            rgn = ctypes.windll.gdi32.CreateRectRgn(
                0, 0, int(geo.width() * dpr) + 1, int(geo.height() * dpr) + 1)
            ctypes.windll.user32.SetWindowRgn(int(self.winId()), rgn, True)
        except Exception:
            pass

    def showEvent(self, e):
        if not self._timer.isActive():
            self._timer.start(160)
        super().showEvent(e)
        self._aplicar_region()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._aplicar_region()