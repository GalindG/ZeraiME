"""Insumos visuales reproducibles para la prueba manual de documentos adjuntos."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def simular(muestras, bits=6):
    reloj = salida = 0
    resultado = []
    for nuevo, borrado, entrada in muestras:
        if not borrado:
            salida = 0
        elif nuevo and not reloj:
            salida = entrada & ((1 << bits) - 1)
        resultado.append((nuevo, borrado, entrada, salida))
        reloj = nuevo
    return resultado


def ilustrar(ruta, titulo, muestras):
    imagen = Image.new("RGB", (1200, 560), "#f0f5fa")
    trazo = ImageDraw.Draw(imagen)
    titulo_fuente = ImageFont.truetype("arial.ttf", 37)
    fuente = ImageFont.truetype("arial.ttf", 25)
    trazo.text((56, 32), titulo, font=titulo_fuente, fill="#162b40")
    trazo.text((56, 88), "Simulación lógica ideal · Registro de seis bits", font=fuente, fill="#3f586b")
    inicio, ancho = 204, 166
    for n in range(len(muestras)):
        x = inicio + n * ancho
        trazo.line((x, 150, x, 478), fill="#b9cad8", width=2)
        trazo.text((x + 14, 480), f"t{n}", font=fuente, fill="#314c60")
    for fila, nombre in enumerate(("CLK", "CLR activo bajo", "D[5:0]", "Q[5:0]")):
        y = 163 + fila * 82
        trazo.text((35, y + 12), nombre, font=fuente, fill="#162b40")
        for n, muestra in enumerate(muestras):
            x = inicio + n * ancho
            valor = muestra[fila]
            if fila < 2:
                nivel = y + (7 if valor else 43)
                if n and valor != muestras[n - 1][fila]:
                    trazo.line((x, y + 7, x, y + 43), fill="#05767a", width=4)
                trazo.line((x, nivel, x + ancho, nivel), fill="#05767a", width=4)
            else:
                trazo.rounded_rectangle((x + 6, y + 5, x + ancho - 6, y + 49), 7,
                                        fill="#dce8f3" if fila == 2 else "#cfe8e4")
                trazo.text((x + 32, y + 12), f"{valor:06b}", font=fuente, fill="#162b40")
    imagen.save(ruta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carpeta", type=Path)
    carpeta = parser.parse_args().carpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    casos = [
        ("carga-flanco", "Carga en el flanco ascendente",
         [(0, 0, 0), (0, 1, 42), (1, 1, 42), (1, 1, 21), (0, 1, 21)]),
        ("retencion", "Retención al cambiar las entradas",
         [(0, 0, 0), (1, 1, 21), (1, 1, 63), (0, 1, 0), (0, 1, 42)]),
        ("borrado", "Borrado asíncrono con el reloj alto",
         [(0, 0, 0), (1, 1, 63), (1, 0, 63), (1, 1, 63), (0, 1, 63)]),
    ]
    for nombre, titulo, muestras in casos:
        ilustrar(carpeta / f"{nombre}.png", titulo, simular(muestras))


if __name__ == "__main__":
    main()
