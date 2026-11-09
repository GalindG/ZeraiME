"""Suite de tests de ZeraiME.

Los tests deben ser deterministas y no depender de descargas: desactivan los
embeddings (fastembed) por defecto. El rerank con embeddings se prueba aparte
con un embedder falso.
"""

import os
import atexit
import tempfile

os.environ.setdefault("ZERAI_EMBEDDINGS", "0")

# Importar configuración crea archivos: nunca usar el perfil personal en tests.
_datos_prueba = tempfile.TemporaryDirectory(prefix="zeraime_tests_")
os.environ["APPDATA"] = _datos_prueba.name
atexit.register(_datos_prueba.cleanup)
