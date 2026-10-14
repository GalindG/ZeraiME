"""Capa de búsqueda web de ZeraiME.

Módulos:
- ``cache``: caché persistente con clave exacta normalizada + TTL por intención.
- ``fetcher`` (F2): descarga de páginas (httpx + trafilatura + Playwright opcional).
- ``rank`` (F3): rerank híbrido BM25 + embeddings.
- ``pipeline`` (F5): orquestación consulta -> motores -> descarga -> rank -> contexto.

El archivo ``services/web_search.py`` se mantiene como fachada delgada que expone
la API pública histórica.
"""
