"""Chunking, local embeddings, FAISS / BM25 / fused search. In memory only: nothing here writes to disk."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ENCODERS = {"bge": "bge-small-en-v1.5"}
_QUERY_PREFIX = {"bge": "Represent this sentence for searching relevant passages: "}
CHUNK_WORDS, OVERLAP_WORDS = 90, 20


def chunk(text: str, words: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    toks = [m.span() for m in re.finditer(r"\S+", text)]
    out, i = [], 0
    while i < len(toks):
        j = min(len(toks), i + words)
        out.append(text[toks[i][0]:toks[j - 1][1]])
        if j == len(toks):
            break
        i = j - overlap
    return out


@lru_cache(maxsize=2)
def _model(name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(str(ROOT / "models" / ENCODERS[name]), device="cpu", local_files_only=True)


def embed(texts: list[str], encoder: str = "bge", query: bool = False) -> np.ndarray:
    pre = _QUERY_PREFIX.get(encoder, "") if query else ""
    return _model(encoder).encode([pre + t for t in texts], normalize_embeddings=True, batch_size=64,
                                  show_progress_bar=False, convert_to_numpy=True).astype("float32")


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.2, b: float = 0.75):
        docs = [Counter(tokens(t)) for t in texts]
        self.n, lens = len(docs), np.array([sum(d.values()) for d in docs], dtype=float)
        norm = k1 * (1 - b + b * lens / max(1e-9, lens.mean() if len(lens) else 1))
        post = defaultdict(list)
        for i, d in enumerate(docs):
            for w, f in d.items():
                post[w].append((i, f * (k1 + 1) / (f + norm[i])))
        self.post = {w: (np.array([i for i, _ in p]), np.array([s for _, s in p]) *
                         math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5))) for w, p in post.items()}

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(self.n)
        for w in tokens(query):
            if w in self.post:
                i, s = self.post[w]
                out[i] += s
        return out


class Index:
    """Search over already-sanitised chunks. Documents are ranked by their best chunk."""

    def __init__(self, encoder: str = "bge"):
        import faiss
        self.encoder, self.faiss_index = encoder, None
        self._faiss = faiss
        self.chunks: list[str] = []
        self.doc_ids: list[str] = []
        self._bm25: BM25 | None = None

    def add(self, doc_id: str, text: str) -> int:
        return self.add_many([(doc_id, text)])

    def add_many(self, docs: list[tuple[str, str]]) -> int:
        new = [(d, c) for d, t in docs for c in chunk(t)]
        if not new:
            return 0
        vec = embed([c for _, c in new], self.encoder)
        if self.faiss_index is None:
            self.faiss_index = self._faiss.IndexFlatIP(vec.shape[1])  # exact cosine on unit vectors
        self.faiss_index.add(vec)
        self.chunks += [c for _, c in new]
        self.doc_ids += [d for d, _ in new]
        self._bm25 = None
        return len(new)

    def _dense(self, qv: np.ndarray) -> np.ndarray:
        s, i = self.faiss_index.search(qv.reshape(1, -1), len(self.chunks))
        out = np.empty(len(self.chunks))
        out[i[0]] = s[0]
        return out

    def _rank_docs(self, scores: np.ndarray, drop_zero: bool = False) -> list[tuple[str, float, int]]:
        best: dict[str, tuple[float, int]] = {}
        for i, s in enumerate(scores):
            if drop_zero and s <= 0:
                continue
            if self.doc_ids[i] not in best or s > best[self.doc_ids[i]][0]:
                best[self.doc_ids[i]] = (float(s), i)
        # Ties are broken by id, which carries no relevance signal.
        return sorted(((d, s, i) for d, (s, i) in best.items()), key=lambda t: (-t[1], t[0]))

    def search(self, query: str, k: int = 10, mode: str = "dense", qvec: np.ndarray | None = None):
        """Return [(doc_id, score, chunk_text)]."""
        if not self.chunks:
            return []
        dense = sparse = None
        if mode in ("dense", "hybrid"):
            dense = self._rank_docs(self._dense(embed([query], self.encoder, query=True)[0] if qvec is None else qvec))
        if mode in ("bm25", "hybrid"):
            self._bm25 = self._bm25 or BM25(self.chunks)
            sparse = self._rank_docs(self._bm25.scores(query), drop_zero=True)
        if mode == "hybrid":  # reciprocal rank fusion
            fused, where = defaultdict(float), {}
            for ranking in (dense, sparse):
                for r, (d, _, i) in enumerate(ranking, 1):
                    fused[d] += 1 / (60 + r)
                    where.setdefault(d, i)
            ranked = sorted(((d, s, where[d]) for d, s in fused.items()), key=lambda t: (-t[1], t[0]))
        else:
            ranked = dense if dense is not None else sparse
        return [(d, s, self.chunks[i]) for d, s, i in ranked[:k]]

    def clear(self) -> None:
        if self.faiss_index is not None:
            self.faiss_index.reset()
        self.faiss_index, self._bm25 = None, None
        self.chunks.clear()
        self.doc_ids.clear()
