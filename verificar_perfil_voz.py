"""
Script de un solo uso: verifica que el perfil de voz se haya guardado
correctamente y muestra un resumen básico. Córrelo desde la raíz del
proyecto (donde están controller/ y model/).
"""

import os
import numpy as np

RUTA = os.path.join(os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME", "perfil_voz_usuario.npy")

if not os.path.isfile(RUTA):
    print(f"No existe {RUTA} -- el enrolamiento no se guardó.")
else:
    huella = np.load(RUTA)
    print(f"Archivo encontrado: {RUTA}")
    print(f"Forma del vector: {huella.shape}  (debería ser (13,) -- 13 coeficientes MFCC)")
    print(f"Valores: {huella}")
    if huella.shape == (13,) and not np.all(huella == 0) and not np.any(np.isnan(huella)):
        print("Se ve correcto: hay 13 números distintos de cero y sin NaN.")
    else:
        print("Algo no cuadra -- si ves puros ceros o NaN, la grabación pudo haber salido en silencio.")