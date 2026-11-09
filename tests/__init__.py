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

# También aislar la carpeta de trabajo de las llamadas directas al agente.
from pathlib import Path
from model import config_manager as _config
_workspace_prueba = Path(_datos_prueba.name) / 'workspace'
_workspace_prueba.mkdir(exist_ok=True)
_config.DEFAULT_CONFIG['ruta_archivos'] = str(_workspace_prueba)
