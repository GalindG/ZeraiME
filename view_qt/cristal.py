"""Óptica vectorial en coordenadas lógicas. El compositor aporta el fondo."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPen, QRadialGradient


def borde(p, rect, radio, acento, intensidad=1.0):
    """Luz rasante blanca y dispersión de color limitada al perímetro."""
    p.save()
    p.setBrush(Qt.NoBrush)
    vertical = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for pos, alfa in ((0, 221), (.16, 82), (.52, 25), (.83, 68), (1, 173)):
        vertical.setColorAt(pos, QColor(255, 255, 255, int(alfa * intensidad)))
    p.setPen(QPen(vertical, 1.0))
    p.drawRoundedRect(rect, radio, radio)
    luz = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for pos, color in ((0, "#e8ffff"), (.16, "#7dcaff"), (.34, acento),
                       (.55, "#b595ff"), (.8, "#72f4df"), (1, "#fcffff")):
        c = QColor(color)
        c.setAlpha(int(127 * intensidad))
        luz.setColorAt(pos, c)
    p.setPen(QPen(luz, 1.35))
    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radio - 1, radio - 1)
    p.restore()


def lente(p, rect, acento, claro, estado):
    """Superficie cóncava, labio iluminado, sombra de contacto y halo de foco."""
    p.save()
    rect = QRectF(rect).adjusted(.6, .6, -.6, -.9)
    r = min(rect.height(), rect.width()) / 2
    if estado == "pressed":
        rect.translate(0, 1)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 7, 19, 27 if claro else 38))
    p.drawRoundedRect(rect.translated(0, 1.6), r, r)
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for pos, a in ((0, 138), (.09, 54), (.29, 12), (.6, 5), (.85, 28), (1, 103)):
        g.setColorAt(pos, QColor(240, 248, 255, a + (40 if claro else 0)))
    p.setBrush(g)
    p.drawRoundedRect(rect, r, r)
    color = QColor(acento)
    color.setAlpha(125 if estado == "hover" or acento.lower() == "#b94a48" else 62)
    halo = QRadialGradient(rect.center().x() + rect.width() * .22,
                           rect.bottom() + r * .5, r * 2.6)
    halo.setColorAt(0, color)
    color.setAlpha(0)
    halo.setColorAt(1, color)
    p.setBrush(halo)
    p.drawRoundedRect(rect, r, r)
    borde(p, rect, r, acento)
    destello = QRadialGradient(rect.left() + r * .62, rect.top() + r * .33, r * .45)
    destello.setColorAt(0, QColor(255, 255, 255, 185))
    destello.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(destello)
    p.drawRoundedRect(rect, r, r)
    p.restore()
