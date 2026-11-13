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


def qss(t):
    """QSS central para widgets base. El gloss/brillos se añaden con QPainter."""
    r = t["radio"]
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
        background: {t['superficie']}; color: {t['texto']};
        border: 1px solid {t['borde']}; border-radius: {max(6, r - 4)}px;
        padding: 4px 8px; selection-background-color: {t['acento']};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{ border-color: {t['acento']}; }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox QAbstractItemView {{
        background: {t['superficie']}; color: {t['texto']};
        selection-background-color: {t['acento']};
    }}
    QSlider::groove:horizontal {{
        height: 5px; background: {t['borde']}; border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {t['acento']}; width: 14px; height: 14px;
        margin: -5px 0; border-radius: 7px;
    }}
    QSlider::sub-page:horizontal {{ background: {t['acento']}; border-radius: 2px; }}
    QProgressBar {{
        background: {t['borde']}; border: none; border-radius: 4px;
        height: 8px; text-align: center; color: transparent;
    }}
    QProgressBar::chunk {{ background: {t['acento']}; border-radius: 4px; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; }}
    QScrollBar::handle:vertical {{ background: {t['borde']}; border-radius: 4px; min-height: 24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; }}
    QScrollBar::handle:horizontal {{ background: {t['borde']}; border-radius: 4px; min-width: 24px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QCheckBox, QRadioButton {{ color: {t['texto']}; background: transparent; }}
    QToolTip {{ background: {t['superficie']}; color: {t['texto']}; border: 1px solid {t['borde']}; }}
    """