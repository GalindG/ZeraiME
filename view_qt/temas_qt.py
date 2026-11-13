"""Bloque único de colores y QSS para la capa PySide6.

Cambiar un tema = editar este archivo. Los tokens replican view/temas.py para
conservar la identidad visual (Frutiger Aero / Aero Dark / Aero Violet).
"""

TEMAS = {
    "Frutiger Aero": dict(fondo="#DFF1FB", superficie="#F2FAFF", texto="#0E3A5C",
                          tenue="#33607F", acento="#1E6FD9", sobre_acento="#FFFFFF",
                          borde="#9CC8E8", radio=14, claro=True),
    "Aero Dark": dict(fondo="#0D1210", superficie="#16211C", texto="#E8F6EC",
                      tenue="#9FBFA8", acento="#2E9E44", sobre_acento="#FFFFFF",
                      borde="#2E4438", radio=12, claro=False),
    "Aero Violet": dict(fondo="#171224", superficie="#241C35", texto="#F4ECFF",
                        tenue="#C5B7DC", acento="#8050BE", sobre_acento="#FFFFFF",
                        borde="#4F3A69", radio=12, claro=False),
    "Morado": dict(fondo="#171224", superficie="#241C35", texto="#F4ECFF",
                   tenue="#C5B7DC", acento="#8050BE", sobre_acento="#FFFFFF",
                   borde="#4F3A69", radio=12, claro=False),
}


def obtener_tema(config):
    return TEMAS.get((config or {}).get("tema_interfaz"), TEMAS["Frutiger Aero"])


def mezclar(a, b, t):
    a = a.lstrip("#"); b = b.lstrip("#")
    ca = tuple(int(a[i:i + 2], 16) for i in (0, 2, 4))
    cb = tuple(int(b[i:i + 2], 16) for i in (0, 2, 4))
    return "#" + "".join(f"{round(ca[i] + (cb[i] - ca[i]) * t):02x}" for i in range(3))


def aero(t):
    """Tokens del cristal/gel Frutiger Aero (ajustables aquí)."""
    claro = t.get("claro", False)
    if claro:
        return dict(
            gel_top="#7fd0ff", gel_bot="#1b86e0", gel_borde="#0d5a9e",
            vidrio_top=(255, 255, 255, 89), vidrio_bot=(135, 206, 250, 20),
            reflejo=(255, 255, 255, 71),
            borde_ext=(255, 255, 255, 178), borde_int=(13, 58, 92, 64),
            tarjeta_fondo=(255, 255, 255, 64), tarjeta_borde=(255, 255, 255, 153),
            entrada_fondo=(255, 255, 255, 178), entrada_borde="#9CC8E8",
            glow="#1b86e0", titulo_glow=(255, 255, 255, 200),
            burbuja=(255, 255, 255, 40), relleno_top="#8fe0ae", relleno_bot="#2E9E44",
            carril=(13, 58, 92, 40),
        )
    return dict(
        gel_top=mezclar(t["acento"], "#FFFFFF", 0.45), gel_bot=t["acento"],
        gel_borde=mezclar(t["acento"], "#000000", 0.4),
        vidrio_top=(255, 255, 255, 30), vidrio_bot=(255, 255, 255, 6),
        reflejo=(255, 255, 255, 36),
        borde_ext=(255, 255, 255, 90), borde_int=(0, 0, 0, 70),
        tarjeta_fondo=(255, 255, 255, 20), tarjeta_borde=(255, 255, 255, 60),
        entrada_fondo=(255, 255, 255, 26), entrada_borde=t["borde"],
        glow=t["acento"], titulo_glow=(255, 255, 255, 120),
        burbuja=(255, 255, 255, 22), relleno_top=mezclar(t["acento"], "#FFFFFF", 0.5),
        relleno_bot=t["acento"], carril=(0, 0, 0, 60),
    )


def qss(t):
    """QSS central para widgets base. El gloss/brillos se añaden con QPainter."""
    r = t["radio"]
    a = aero(t)

    def rgba(c):
        return f"rgba({c[0]},{c[1]},{c[2]},{round(c[3] / 255 * 100)}%)"

    ef = rgba(a["entrada_fondo"])
    return f"""
    QWidget {{ color: {t['texto']}; font-family: 'Segoe UI'; font-size: 12px; background: transparent; }}
    QDialog, QMessageBox, QMenu {{ background: {t['superficie']}; color: {t['texto']}; }}
    QLabel {{ background: transparent; color: {t['texto']}; }}
    QLabel[rol="tenue"] {{ color: {t['tenue']}; }}
    QLabel[rol="titulo"] {{ font-size: 14px; font-weight: bold; }}
    QPushButton {{
        background: {t['acento']}; color: {t['sobre_acento']};
        border: 1px solid {mezclar(t['acento'], '#000000', 0.35)};
        border-radius: {r}px; padding: 5px 14px; font-weight: bold;
    }}
    QPushButton:hover {{ background: {mezclar(t['acento'], '#FFFFFF', 0.15)}; }}
    QPushButton:pressed {{ background: {mezclar(t['acento'], '#000000', 0.2)}; }}
    QPushButton[rol="peligro"] {{ background: #B94A48; border-color: #7a2d2c; }}
    QPushButton[rol="peligro"]:hover {{ background: #933b3a; }}
    QPushButton[rol="fantasma"] {{
        background: transparent; color: {t['tenue']}; border: 1px solid {t['borde']};
    }}
    QPushButton[rol="fantasma"]:hover {{ background: {t['superficie']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
        background: {ef}; color: {t['texto']};
        border: 1px solid {a['entrada_borde']}; border-radius: {max(6, r - 4)}px;
        padding: 4px 8px; selection-background-color: {t['acento']};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border: 2px solid {a['glow']};
    }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox QAbstractItemView {{
        background: {t['superficie']}; color: {t['texto']};
        selection-background-color: {t['acento']};
    }}
    QSlider::groove:horizontal {{
        height: 6px; background: {rgba(a['carril'])};
        border: 1px solid {a['borde_int']}; border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
            stop:0 {a['gel_top']}, stop:1 {a['gel_bot']});
        width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
        border: 1px solid {a['gel_borde']};
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
            stop:0 {a['relleno_top']}, stop:0.5 {a['relleno_bot']}, stop:1 {a['relleno_bot']});
        border-radius: 3px;
    }}
    QProgressBar {{
        background: {rgba(a['carril'])}; border: 1px solid {a['borde_int']};
        border-radius: 4px; height: 8px; text-align: center; color: transparent;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
            stop:0 {a['relleno_top']}, stop:0.45 {a['relleno_bot']}, stop:1 {a['relleno_bot']});
        border-radius: 4px;
    }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 6px; }}
    QScrollBar::handle:vertical {{
        background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
            stop:0 {rgba(a['borde_ext'])}, stop:1 {rgba(a['tarjeta_borde'])});
        border-radius: 3px; min-height: 24px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 6px; }}
    QScrollBar::handle:horizontal {{
        background: {rgba(a['tarjeta_borde'])}; border-radius: 3px; min-width: 24px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QCheckBox, QRadioButton {{ color: {t['texto']}; background: transparent; }}
    QToolTip {{ background: {t['superficie']}; color: {t['texto']}; border: 1px solid {t['borde']}; }}
    """