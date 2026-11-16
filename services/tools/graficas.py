"""Gráficas simples para documentos, sin dependencias nuevas."""
from __future__ import annotations

import math
import tempfile
import textwrap
from pathlib import Path


def _fuente(tamano):
    from PIL import ImageFont
    for nombre in ("arial.ttf", "segoeui.ttf", "calibri.ttf"):
        try:
            return ImageFont.truetype(nombre, tamano)
        except OSError:
            continue
    try:
        return ImageFont.truetype("DejaVuSans.ttf", tamano)
    except OSError:
        return ImageFont.load_default()


def _texto(draw, posicion, texto, fuente, relleno="black", ancla=None):
    draw.text(posicion, texto, font=fuente, fill=relleno, anchor=ancla)


def crear_grafica_png(grafica, carpeta):
    if not isinstance(grafica, dict):
        return None
    etiquetas = [str(e) for e in grafica.get("etiquetas") or []]
    valores = grafica.get("valores") or []
    if len(etiquetas) < 2 or len(etiquetas) != len(valores):
        return None
    try:
        valores = [float(v) for v in valores]
    except (TypeError, ValueError):
        return None
    if any(not math.isfinite(v) for v in valores):
        return None
    from PIL import Image, ImageDraw
    ancho, alto = 1200, 720
    margen_izq, margen_der, margen_sup, margen_inf = 110, 70, 150, 210
    imagen = Image.new("RGB", (ancho, alto), "white")
    dibujo = ImageDraw.Draw(imagen)
    f_titulo, f_etiqueta, f_valor, f_fuente = (
        _fuente(34), _fuente(20), _fuente(19), _fuente(18))
    titulo = str(grafica.get("titulo") or "Gráfica").strip()
    for i, linea in enumerate(textwrap.wrap(titulo, width=55)[:2]):
        _texto(dibujo, (ancho // 2, 30 + i * 42), linea, f_titulo,
               ancla="ma")
    minimo = min(0.0, min(valores))
    maximo = max(0.0, max(valores))
    if math.isclose(maximo, minimo):
        maximo = minimo + 1.0
    rango = maximo - minimo
    zona_izq, zona_der = margen_izq, ancho - margen_der
    zona_sup, zona_inf = margen_sup, alto - margen_inf
    base = zona_inf - (0 - minimo) / rango * (zona_inf - zona_sup)
    for i in range(5):
        y = zona_sup + (zona_inf - zona_sup) * i / 4
        dibujo.line((zona_izq, y, zona_der, y), fill="#d9e2ea", width=1)
        valor = maximo - rango * i / 4
        _texto(dibujo, (zona_izq - 12, y), f"{valor:g}", _fuente(16),
               relleno="#43515d", ancla="rm")
    dibujo.line((zona_izq, base, zona_der, base), fill="#51606b", width=2)
    paso = (zona_der - zona_izq) / max(1, len(valores))
    ancho_barra = min(90, paso * 0.62)
    colores = ("#1f8efa", "#20b486", "#f0a11a", "#8b5cf6",
               "#ef476f", "#00a6a6", "#d97706", "#2563eb")
    for i, (etiqueta, valor) in enumerate(zip(etiquetas, valores)):
        centro = zona_izq + paso * (i + 0.5)
        x0 = centro - ancho_barra / 2
        x1 = centro + ancho_barra / 2
        y_valor = zona_inf - (valor - minimo) / rango * (zona_inf - zona_sup)
        y0, y1 = min(base, y_valor), max(base, y_valor)
        dibujo.rounded_rectangle(
            (x0, y0, x1, y1), radius=6, fill=colores[i % len(colores)])
        _texto(dibujo, (centro, y0 - 8), f"{valor:g}", f_valor,
               relleno="#20313d", ancla="ms")
        lineas = textwrap.wrap(etiqueta, width=14)[:3]
        for j, linea in enumerate(lineas):
            _texto(dibujo, (centro, zona_inf + 18 + j * 25), linea,
                   f_etiqueta, relleno="#263945", ancla="ma")
    unidad = str(grafica.get("unidad") or "").strip()
    fuente = str(grafica.get("fuente") or "").strip()
    nota = " · ".join(
        p for p in (unidad, f"Fuente: {fuente}" if fuente else "") if p)
    if nota:
        for i, linea in enumerate(textwrap.wrap(nota, width=100)[:2]):
            _texto(dibujo, (margen_izq, alto - 55 + i * 22), linea, f_fuente,
                   relleno="#53636e")
    try:
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        fd, ruta = tempfile.mkstemp(prefix="grafica_", suffix=".png",
                                   dir=str(carpeta))
        import os
        os.close(fd)
        imagen.save(ruta, "PNG")
        return Path(ruta)
    except Exception:
        return None


def expandir_graficas(secciones, carpeta):
    """Genera imágenes para las gráficas declaradas y las adjunta a su sección."""
    generadas = []
    for seccion in secciones or []:
        if not isinstance(seccion, dict):
            continue
        _expandir_en(seccion, carpeta, generadas)
    return generadas


def _expandir_en(seccion, carpeta, generadas):
    if seccion.get("imagenes"):
        seccion["imagenes"] = [
            imagen for imagen in seccion["imagenes"]
            if not (isinstance(imagen, dict) and imagen.get("_grafica"))]
    grafica = seccion.get("grafica")
    if isinstance(grafica, dict):
        ruta = crear_grafica_png(grafica, carpeta)
        if ruta:
            seccion.setdefault("imagenes", []).append({
                "ruta": str(ruta), "leyenda": "", "_grafica": True})
            generadas.append(ruta)
    for subseccion in seccion.get("subsecciones") or []:
        if isinstance(subseccion, dict):
            _expandir_en(subseccion, carpeta, generadas)
