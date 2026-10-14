"""Rerank de fragmentos: BM25 + embeddings multilingües, fusión RRF.

- ``trocear`` parte un texto largo en fragmentos solapados.
- ``rankear`` puntúa fragmentos con BM25 y, si ``fastembed`` está disponible,
  con similitud semántica; combina ambos órdenes con Reciprocal Rank Fusion.
- Si falta ``rank_bm25`` o ``fastembed``, degrada al orden disponible sin
  lanzar excepciones.
"""

from __future__ import annotations

import os
import re
import threading

_PALABRAS_FRAGMENTO = 140
_SOLAPE_FRAGMENTO = 30
_RRF_K = 60
_MIN_FRAGMENTOS_EMBEDDINGS = 5
# Los embeddings solo se calculan sobre los mejores por BM25: calcularlos sobre
# TODOS los fragmentos era lo que tardaba 40-80 s.
_MAX_EMBEDDINGS = 20

# Los embeddings mejoran el orden, pero cuestan CPU. Actívalos por defecto; si
# tu equipo es lento, pon ZERAI_EMBEDDINGS=0.
USAR_EMBEDDINGS = os.environ.get("ZERAI_EMBEDDINGS", "1") == "1"

_emb = None
_emb_lock = threading.Lock()


def _tok(texto: str) -> list:
    return re.findall(r"\w+", (texto or "").lower())


def trocear(texto: str, palabras: int = _PALABRAS_FRAGMENTO,
            solape: int = _SOLAPE_FRAGMENTO) -> list:
    """Divide ``texto`` en fragmentos solapados de ``palabras`` tokens."""
    w = (texto or "").split()
    if not w:
        return []
    paso = max(1, palabras - solape)
    fragmentos = []
    for i in range(0, len(w), paso):
        trozo = w[i:i + palabras]
        if trozo:
            fragmentos.append(" ".join(trozo))
        if i + palabras >= len(w):
            break
    return fragmentos


def _embedder():
    global _emb
    if _emb is None:
        with _emb_lock:
            if _emb is None:
                try:
                    from fastembed import TextEmbedding
                    _emb = TextEmbedding(
                        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
                    )
                except Exception:
                    _emb = False
    return _emb


def precalentar() -> None:
    """Carga el modelo de embeddings en segundo plano.

    Evita el retraso de ~3 s que supone cargarlo en la primera búsqueda.
    """
    if not USAR_EMBEDDINGS:
        return
    threading.Thread(target=_embedder, daemon=True).start()


def _orden_bm25(consulta: str, textos: list):
    try:
        from rank_bm25 import BM25L, BM25Okapi, BM25Plus
    except Exception:
        return None
    corpus = [_tok(t) for t in textos]
    if not corpus or not any(corpus):
        return None
    scores = None
    # BM25Plus no cae a IDF 0 en corpus diminutos (a diferencia de BM25Okapi).
    for cls in (BM25Plus, BM25L, BM25Okapi):
        try:
            scores = cls(corpus).get_scores(_tok(consulta))
            break
        except Exception:
            scores = None
    if scores is None:
        return None
    return sorted(range(len(textos)), key=lambda i: scores[i], reverse=True)


def _orden_embeddings(consulta: str, textos: list):
    emb = _embedder()
    if not emb:
        return None
    try:
        import numpy as np
        qv = np.array(list(emb.embed([consulta]))[0])
        dv = np.array(list(emb.embed(textos)))
        normas = np.linalg.norm(dv, axis=1) * np.linalg.norm(qv) + 1e-9
        sim = (dv @ qv) / normas
        return [int(i) for i in np.argsort(-sim)]
    except Exception:
        return None


def rankear(consulta: str, fragmentos: list, k: int = 6) -> list:
    """Top-k fragmentos por RRF de BM25 + embeddings.

    ``fragmentos``: ``[{"texto", "url", "titulo", ...}]``.
    Devuelve copias con clave ``score`` añadida.
    """
    if not fragmentos:
        return []
    n = len(fragmentos)
    puntaje = [0.0] * n

    orden = _orden_bm25(consulta, [f.get("texto", "") for f in fragmentos])
    if orden is not None:
        for r, i in enumerate(orden):
            puntaje[i] += 1.0 / (_RRF_K + r)

    # Dos pasos: embeddings solo sobre los mejores por BM25 (no sobre todos).
    if (USAR_EMBEDDINGS and orden is not None
            and n >= _MIN_FRAGMENTOS_EMBEDDINGS):
        top_idx = [i for i in orden[:_MAX_EMBEDDINGS]
                   if (fragmentos[i].get("texto") or "").strip()]
        if len(top_idx) >= 2:
            sub_textos = [fragmentos[i]["texto"] for i in top_idx]
            orden_sub = _orden_embeddings(consulta, sub_textos)
            if orden_sub is not None:
                for r, j in enumerate(orden_sub):
                    puntaje[top_idx[j]] += 1.0 / (_RRF_K + r)

    if all(p == 0.0 for p in puntaje):
        mejores = list(range(min(k, n)))
    else:
        mejores = sorted(range(n), key=lambda i: puntaje[i], reverse=True)[:k]

    return [{**fragmentos[i], "score": round(puntaje[i], 6)} for i in mejores]
