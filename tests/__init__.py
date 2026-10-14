"""Suite de tests de ZeraiME.

Los tests deben ser deterministas y no depender de descargas: desactivan los
embeddings (fastembed) por defecto. El rerank con embeddings se prueba aparte
con un embedder falso.
"""

import os

os.environ.setdefault("ZERAI_EMBEDDINGS", "0")
