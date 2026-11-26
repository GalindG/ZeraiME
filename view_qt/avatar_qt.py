"""Avatar animado ZeraiME en PySide6 (porta view/sprite_avatar + avatar_widget).

Sprite por atlas (model.avatar_assets), mirada que sigue al mouse, parpadeo,
gesto al hablar y globo de texto. QTimer detenido si estÃ¡ oculto (RAM/CPU).
"""

import time
from math import ceil, floor, hypot
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QPoint, QRect, QEvent
from PySide6.QtGui import QGuiApplication, QPixmap, QImage, QCursor, QRegion
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QPushButton

from model.avatar_assets import INCLUIDO, MAX_CUADROS, cargar_cuadros, datos_avatar, es_copia_anterior
from model.config_manager import cargar_configuracion
from utils.paths_utils import carpeta_datos

RAIZ_AVATARES = INCLUIDO.parent
ZONA_MIRADA = 0.22
PRESUPUESTO_CACHE = 32 * 1024 * 1024
PAUSA_APOYO = 0.15
GIRO = 0.14
INTERVALO_GIRO_MS = 60


def directorios_avatares():
    return Path(carpeta_datos("avatares")), RAIZ_AVATARES


def _pixmap(img, dpr):
    q = QImage(img.tobytes("raw", "RGBA"), img.width, img.height,
               QImage.Format_RGBA8888)
    pix = QPixmap.fromImage(q)
    pix.setDevicePixelRatio(dpr)
    return pix


class Globo(QWidget):
    cerrada = Signal()

    def __init__(self, tema_nombre, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        self.lbl.setMaximumWidth(300)
        self.lbl.setStyleSheet(
            "background:rgba(30,60,90,210);color:#fff;border-radius:10px;"
            "padding:5px 24px 5px 7px;font-size:11px;")
        self.cerrar = QPushButton("\u00d7", self)
        self.cerrar.setFixedSize(18, 18)
        self.cerrar.setCursor(Qt.PointingHandCursor)
        self.cerrar.setToolTip("Cerrar mensaje")
        self.cerrar.setAccessibleName("Cerrar mensaje")
        self.cerrar.setStyleSheet(
            "QPushButton{background:rgba(0,0,0,70);color:#fff;border:none;"
            "border-radius:9px;font-size:13px;font-weight:bold;padding:0;}"
            "QPushButton:hover{background:rgba(0,0,0,120);}")
        self.cerrar.clicked.connect(self._cerrar)
        lay.addWidget(self.lbl)
        self.hide()

    def _cerrar(self):
        self.hide()
        self.cerrada.emit()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.cerrar.move(self.width() - 22, 4)
        self.cerrar.raise_()

    def mostrar(self, texto, pos):
        self.lbl.setText(texto)
        self.adjustSize()
        self.cerrar.move(self.width() - 22, 4)
        self.move(pos)
        self.show()
        self.raise_()
        self.cerrar.raise_()


_EXTENSIONES_IMAGEN = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")


class AvatarQt(QWidget):
    clic = Signal()
    doble_clic = Signal()
    clic_derecho = Signal()
    geometria = Signal()
    hover = Signal(bool)
    archivos_soltados = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setAttribute(Qt.WA_TranslucentBackground, True)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.label.setAcceptDrops(True)
        self.label.installEventFilter(self)
        self.label.setAlignment(Qt.AlignCenter)
        self.setMouseTracking(True)
        self._sobre_sprite = False
        self.limites_sprite = None
        lay.addWidget(self.label)
        self.globo = Globo("Frutiger Aero")
        self._globo_timer = QTimer(self)
        self._globo_timer.setSingleShot(True)
        self._globo_timer.timeout.connect(self.globo.hide)
        self.globo.cerrada.connect(self._globo_timer.stop)
        self._tam = 200
        self._cache = {}
        self._lado = "derecha"
        self._hablando = False
        self._inicio = time.monotonic()
        self._gesto = None
        self._mirada = None
        self._inicio_mirada = 0
        self._apoyo = None
        self._dpr = 0
        self._reducido = False
        self._indice = -1
        self._drag = None
        self._destino = None
        self._llegada = None
        self._walk = QTimer(self)
        self._walk.setInterval(40)
        self._walk.timeout.connect(self._paso_caminar)
        self.cargar()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(160)
        self._restaurar_pos()

    def _limites(self):
        return self.screen().availableGeometry()

    def _ubicar(self, x, y, *, pantalla=None):
        a = pantalla.availableGeometry() if pantalla else self._limites()
        x = max(a.x(), min(int(x), a.x() + a.width() - self.width()))
        y = max(a.y(), min(int(y), a.y() + a.height() - self.height()))
        return x, y

    def _restaurar_pos(self):
        try:
            cfg = cargar_configuracion()
            pos = cfg.get("avatar_pos") or cfg.get("avatar_posicion")
            if pos:
                pantalla = QGuiApplication.screenAt(QPoint(*pos))
                self.move(*self._ubicar(*pos, pantalla=pantalla))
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

    def gesto(self, nombre):
        if not self._reducido and nombre in (self._datos or {}).get("acciones", {}):
            if nombre == self._gesto and nombre != "reposo":
                return
            self._apoyo = None
            self._gesto = nombre
            self._inicio = time.monotonic()
            self._tick()

    def detener_caminata(self):
        if self._walk.isActive():
            self._plantar_pie()
        self._walk.stop()
        self._destino = None
        self._llegada = None
        self._tick()

    def _plantar_pie(self):
        if (self._datos or {}).get("transiciones") and "caminar" in self._datos.get("acciones", {}):
            # Cada par de cuadros empieza con el apoyo de un pie distinto.
            indice = self._indice[2] if isinstance(self._indice, tuple) and self._indice[0] == "caminar" else 0
            self._apoyo = (indice // 2 * 2, time.monotonic() + PAUSA_APOYO)

    def caminar_hasta(self, x, y, *, al_llegar=None, pantalla=None):
        destino = self._ubicar(x, y, pantalla=pantalla)
        if self._walk.isActive() and destino == self._destino:
            return
        if al_llegar or not self._walk.isActive():
            self._llegada = al_llegar
        if self._reducido or not self.isVisible() or destino == (self.x(), self.y()):
            self._walk.stop()
            self._destino = None
            self._llegada = None
            self._apoyo = None
            self.move(*destino)
            if al_llegar:
                self.gesto(al_llegar)
            return
        dx = destino[0] - self.x()
        if dx:
            self._lado = "izquierda" if dx < 0 else "derecha"
        self._destino = destino
        acciones = (self._datos or {}).get("acciones", {})
        if "caminar" in acciones:
            # Cargar la secuencia antes de empezar a desplazar la ventana.
            self._cuadros("caminar", self._lado)
        if not self._walk.isActive():
            self._apoyo = None
            self._gesto = None
            self._inicio = time.monotonic()
            self._walk.start()
        self._tick()

    def _paso_caminar(self):
        if not self._destino:
            self._walk.stop()
            return
        cx, cy = self.x(), self.y()
        tx, ty = self._destino
        dx, dy = tx - cx, ty - cy
        distancia = hypot(dx, dy)
        paso = max(4, round(self._tam * 0.048))
        if distancia <= paso:
            self.move(tx, ty)
            self._plantar_pie()
            self._walk.stop()
            self._destino = None
            if self._llegada and not self._apoyo:
                self.gesto(self._llegada)
                self._llegada = None
            self._tick()
            return
        self.move(round(cx + dx * paso / distancia), round(cy + dy * paso / distancia))

    def moveEvent(self, e):
        super().moveEvent(e)
        if self.globo.isVisible():
            self.globo.move(self._pos_globo())
        self.geometria.emit()

    def rect_sprite(self):
        if self.limites_sprite:
            pos = self.label.mapToGlobal(QPoint(
                (self.label.width() - self._tam) // 2,
                (self.label.height() - self._tam) // 2))
            return self.limites_sprite.translated(pos)
        return self.frameGeometry()

    def _actualizar_hover(self, sobre):
        if sobre != self._sobre_sprite:
            self._sobre_sprite = sobre
            self.hover.emit(sobre)

    def _carpeta_datos(self):
        cfg = cargar_configuracion()
        nombre = cfg.get("avatar_activo") or "Zerai_Mini"
        locales, incluidos = directorios_avatares()
        explicito = cfg.get("avatar_dir")
        candidatos = ([Path(explicito)] if explicito else []) + [locales / nombre, incluidos / nombre]
        for base in candidatos:
            try:
                datos = datos_avatar(base)
                if datos and base.name == INCLUIDO.name and base != INCLUIDO and es_copia_anterior(base, datos):
                    return INCLUIDO, datos_avatar(INCLUIDO)
                if datos:
                    return base, datos
            except (OSError, ValueError):
                continue
        return None, None

    def cargar(self):
        carpeta, datos = self._carpeta_datos()
        self._carpeta, self._datos = carpeta, datos
        self._cache.clear()
        self._indice = -1
        self.limites_sprite = None
        self._gesto = None
        self._mirada = None
        self._apoyo = None
        self._paso_mirada = 0
        self._intermedios_mirada = 0
        if not datos:
            self.label.setText("Zerai")
            return
        config = cargar_configuracion()
        self._reducido = bool(config.get("movimiento_reducido"))
        try:
            v = float(config.get("avatar_escala", 1.0))
            if v > 2.5:
                v = v / 100.0
            coef = min(2.0, max(0.5, v))
        except Exception:
            coef = 1.0
        self._tam = max(80, int(200 * coef))
        self._fps_interval = 1 / max(1, min(5, int(datos.get("fps", 5))))
        giros = datos.get("acciones", {}).get("girar")
        if isinstance(giros, dict):
            izquierda, derecha = giros.get("izquierda"), giros.get("derecha")
            if isinstance(izquierda, list) and isinstance(derecha, list):
                self._intermedios_mirada = min(MAX_CUADROS, len(izquierda), len(derecha))
        self.resize(self._tam, self._tam)
        self.move(*self._ubicar(self.x(), self.y()))
        self.setMask(QRegion(0, 0, self._tam, self._tam))
        self._tick()

    def _cuadros(self, accion, lado):
        tipo = self._datos["tipo"]
        if tipo in ("gif", "imagen"):
            accion, lado = "reposo", "derecha"
        elif tipo == "capas":
            accion, lado = ("hablar" if accion == "hablar" else "reposo"), "derecha"
        dpr = self.devicePixelRatioF() or 1.0
        if dpr != self._dpr:
            self._dpr = dpr
            self._cache.clear()
            self._indice = -1
        key = (accion, lado)
        if key in self._cache:
            cuadros = self._cache.pop(key)
            self._cache[key] = cuadros
            return cuadros
        tam = max(1, round(self._tam * dpr))
        bytes_cuadro = tam * tam * 4
        try:
            frames = cargar_cuadros(
                self._carpeta, self._datos, accion, tam, lado=lado,
                alfa_suave=self._datos.get("alfa_suave", tipo in ("imagen", "capas")),
                max_cuadros=max(1, PRESUPUESTO_CACHE // bytes_cuadro))
        except (KeyError, OSError, TypeError, ValueError):
            if key == ("reposo", "derecha"):
                self._cache[key] = []
                return []
            return self._cuadros("reposo", "derecha")
        while self._cache and (
            len(self._cache) >= 6
            or (sum(len(seq) for seq in self._cache.values()) + len(frames)) * bytes_cuadro > PRESUPUESTO_CACHE
        ):
            self._cache.pop(next(iter(self._cache)))
        cuadros = []
        for frame in frames:
            caja = frame.getchannel("A").getbbox()
            limites = None
            if caja:
                x0, y0, x1, y1 = caja
                limites = QRect(floor(x0 / dpr), floor(y0 / dpr),
                               ceil(x1 / dpr) - floor(x0 / dpr), ceil(y1 / dpr) - floor(y0 / dpr))
            cuadros.append((_pixmap(frame, dpr), limites))
        self._cache[key] = cuadros
        return cuadros

    def escala(self, pct):
        self._tam = max(80, int(200 * pct / 100))
        self.cargar()

    def _pos_globo(self):
        zona = self._limites()
        figura = self.rect_sprite()
        ancho, alto = self.globo.width(), self.globo.height()
        x = figura.right() + 6
        if x + ancho > zona.right() + 1:
            x = figura.left() - ancho - 6
        max_x = zona.right() + 1 - ancho
        max_y = zona.bottom() + 1 - alto
        return QPoint(max(zona.x(), min(x, max_x)), max(zona.y(), min(figura.y(), max_y)))

    def decir(self, texto):
        if texto and self.isVisible():
            texto = str(texto)
            self.globo.mostrar(texto, self.pos())
            self.globo.move(self._pos_globo())
            self._globo_timer.stop()
            # El texto largo se queda hasta que el usuario pulse la X.
            if len(texto) <= 260:
                duracion = max(12000, min(30000, 10000 + len(texto) * 60))
                self._globo_timer.start(duracion)

    def hablar_iniciar(self):
        empezando = not self._hablando
        if self._gesto == "pensando":
            self._gesto = None
        self._hablando = True
        if empezando and not self._walk.isActive() and not self._gesto:
            self._inicio = time.monotonic()
        self._tick()

    def hablar_detener(self):
        self._hablando = False
        self._tick()

    def _cuadro_mirada(self, ahora):
        """Recorre una secuencia reversible con la pose frontal en el centro."""
        extremo = self._intermedios_mirada + 1
        meta = {"izquierda": -extremo, "derecha": extremo}.get(self._mirada, 0)
        paso = self._paso_mirada
        # El temporizador grueso de Qt puede adelantar unos ms. Nunca saltamos
        # un cuadro tras una pausa de la interfaz ni al cambiar de dirección.
        if paso != meta and ahora - self._inicio_mirada >= (INTERVALO_GIRO_MS - 5) / 1000:
            paso += 1 if meta > paso else -1
            self._paso_mirada = paso
            self._inicio_mirada = ahora
        girando = paso != meta
        if not paso:
            parpadeo = not girando and ahora % 4.3 > 4.0
            return "reposo", self._lado, 2 if parpadeo else 1, girando
        lado = "izquierda" if paso < 0 else "derecha"
        if abs(paso) == extremo:
            return "reposo", lado, self._datos.get(f"cuadro_mirada_{lado}", 3), girando
        return "girar", lado, abs(paso) - 1, girando

    def _tick(self):
        if not self.isVisible() or not self._datos:
            return
        ahora = time.monotonic()
        idx = int(max(0, ahora - self._inicio) / self._fps_interval)
        transiciones = self._datos.get("transiciones")
        mirada_activa = False
        if self._apoyo and ahora >= self._apoyo[1]:
            self._apoyo = None
            llegada, self._llegada = self._llegada, None
            if llegada:
                self.gesto(llegada)
                return
        if self._walk.isActive() and not self._reducido:
            accion = "caminar"
        elif self._apoyo:
            accion, idx = "caminar", self._apoyo[0]
        elif self._gesto and not self._reducido:
            accion = self._gesto
        elif self._hablando and not self._reducido:
            accion = "hablar"
        else:
            accion = "reposo"
            if self._datos.get("mirada") and not self._reducido:
                mirada_activa = True
                centro = self.mapToGlobal(QPoint(self.width() // 2, self.height() // 2))
                dx = QCursor.pos().x() - centro.x()
                umbral = self.width() * ZONA_MIRADA
                anterior = self._mirada
                if dx < -umbral:
                    self._lado = self._mirada = "izquierda"
                elif dx > umbral:
                    self._lado = self._mirada = "derecha"
                elif abs(dx) < umbral * 0.65:
                    self._mirada = None
                if self._mirada != anterior:
                    self._inicio_mirada = ahora
        lado = self._lado
        secuencia_mirada = mirada_activa and self._intermedios_mirada
        girando = transiciones and 0 <= ahora - self._inicio_mirada < GIRO
        if secuencia_mirada:
            accion, lado, idx, girando = self._cuadro_mirada(ahora)
        elif self._intermedios_mirada:
            self._paso_mirada = 0
            self._mirada = None
        intervalo = INTERVALO_GIRO_MS if accion != "reposo" or girando else 160
        if self._timer.interval() != intervalo:
            self._timer.setInterval(intervalo)
        cuadros = self._cuadros(accion, lado)
        if not cuadros:
            if self.label.text() != "Zerai":
                self._indice = -1
                self.limites_sprite = None
                self.label.setText("Zerai")
            return
        if self._gesto == accion and idx >= len(cuadros):
            if accion == "pensando":
                idx = len(cuadros) - 1
            elif transiciones and accion != "reposo" and idx < 2 * len(cuadros) - 1:
                # Regresa por las poses intermedias sin repetir el extremo.
                idx = 2 * len(cuadros) - 2 - idx
            else:
                self._gesto = None
                if accion != "reposo":
                    self._inicio = ahora
                    self._tick()
                    return
        if self._reducido:
            idx = min(1, len(cuadros) - 1)
        elif not secuencia_mirada and accion == "reposo" and self._datos.get("mirada") and len(cuadros) >= 4:
            if girando:
                idx = 0
            elif self._mirada:
                idx = self._datos.get(f"cuadro_mirada_{self._mirada}", 3)
            else:
                idx = 2 if ahora % 4.3 > 4.0 else 1
        elif not secuencia_mirada and accion == "reposo" and self._datos["tipo"] == "atlas":
            idx = min(1, len(cuadros) - 1)
        idx %= len(cuadros)
        clave = (accion, lado, idx)
        if clave != self._indice:
            self._indice = clave
            pixmap, self.limites_sprite = cuadros[idx]
            self.label.setPixmap(pixmap)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.detener_caminata()
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        elif e.button() == Qt.RightButton:
            self.clic_derecho.emit()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            punto = e.globalPosition().toPoint() - self._drag
            nx, ny = punto.x(), punto.y()
            pantalla = QGuiApplication.screenAt(e.globalPosition().toPoint())
            self.move(*self._ubicar(nx, ny, pantalla=pantalla))
        self._actualizar_hover(self.rect_sprite().contains(e.globalPosition().toPoint()))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.guardar_pos()
            self.clic.emit()
        super().mouseReleaseEvent(e)

    def _rutas_imagenes(self, mime):
        if not mime.hasUrls():
            return []
        return [u.toLocalFile() for u in mime.urls()
                if u.isLocalFile()
                and Path(u.toLocalFile()).suffix.lower() in _EXTENSIONES_IMAGEN]

    def _aceptar_arrastre(self, e):
        if self._rutas_imagenes(e.mimeData()):
            e.acceptProposedAction()
            return True
        e.ignore()
        return False

    def _soltar(self, e):
        rutas = self._rutas_imagenes(e.mimeData())
        if not rutas:
            e.ignore()
            return False
        e.acceptProposedAction()
        self.gesto("exito")
        self.archivos_soltados.emit(rutas)
        return True

    def dragEnterEvent(self, e):
        if self._aceptar_arrastre(e):
            self.decir("Suelta las imágenes aquí")

    def dragMoveEvent(self, e):
        self._aceptar_arrastre(e)

    def dropEvent(self, e):
        self._soltar(e)

    def eventFilter(self, obj, e):
        if obj is self.label:
            if e.type() == QEvent.DragEnter:
                if self._aceptar_arrastre(e):
                    self.decir("Suelta las imágenes aquí")
                return True
            if e.type() == QEvent.DragMove:
                self._aceptar_arrastre(e)
                return True
            if e.type() == QEvent.Drop:
                self._soltar(e)
                return True
        return super().eventFilter(obj, e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.doble_clic.emit()
        elif e.button() == Qt.RightButton:
            self.clic_derecho.emit()
        super().mouseDoubleClickEvent(e)

    def enterEvent(self, e):
        self._actualizar_hover(self.rect_sprite().contains(e.globalPosition().toPoint()))
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._actualizar_hover(False)
        super().leaveEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        self._walk.stop()
        self._destino = None
        self._llegada = None
        self._apoyo = None
        self._gesto = None
        self._globo_timer.stop()
        self.globo.hide()
        self._actualizar_hover(False)
        super().hideEvent(e)

    def _aplicar_region(self):
        try:
            import ctypes
            dpr = self.devicePixelRatioF() or 1.0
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
        self._tick()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._aplicar_region()
        self.geometria.emit()

