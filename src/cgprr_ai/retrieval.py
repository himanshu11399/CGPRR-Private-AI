"""Hybrid retrieval: hand-written BM25 + dense embeddings, fused with RRF.

Pipeline for one query:
    1. parse hard filters (session / state / college)       -> query.py
    2. drop every document that fails a filter or is not citable
    3. rank survivors by BM25 (lexical: exact fee figures, college names)
    4. rank survivors by dense cosine (semantic: paraphrase, mixed language)
    5. fuse the two rank lists with Reciprocal Rank Fusion (k = 60)

Why RRF rather than a weighted score sum: BM25 scores and cosine similarities
live on different scales; RRF uses only ranks, needs no tuning on a 300-question
pilot, and is robust when one retriever returns nothing useful.

Run:  uv run python -m cgprr_ai.retrieval "Aravali bond kitna hai?"
"""

from __future__ import annotations

import hashlib
import math
import os
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np

from cgprr_ai.corpus import Document, citable, load_corpus
from cgprr_ai.normalize import tokenize
from cgprr_ai.query import QueryFilters, parse_filters

DEFAULT_DENSE_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Quiet Hugging Face noise (Windows symlink warning, weight-loading bars).
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")


# --------------------------------------------------------------------------- BM25
class BM25:
    """Okapi BM25 with the usual k1 / b parameters and a non-negative IDF."""

    def __init__(self, corpus_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.tf = [Counter(toks) for toks in corpus_tokens]
        self.doc_len = np.array([len(toks) for toks in corpus_tokens], dtype=float)
        self.avgdl = float(self.doc_len.mean()) if len(corpus_tokens) else 0.0
        n = len(corpus_tokens)
        df: Counter[str] = Counter(t for toks in corpus_tokens for t in set(toks))
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query_tokens: list[str]) -> np.ndarray:
        out = np.zeros(len(self.tf))
        norm = self.k1 * (1 - self.b + self.b * self.doc_len / self.avgdl)
        for term in set(query_tokens):
            idf = self.idf.get(term)
            if idf is None:
                continue
            tf = np.array([c[term] for c in self.tf], dtype=float)
            out += idf * tf * (self.k1 + 1) / (tf + norm)
        return out


# ------------------------------------------------------------------- embedders
class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalised row vectors, one per text."""
        ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = DEFAULT_DENSE_MODEL) -> None:
        from sentence_transformers import SentenceTransformer  # heavy import, keep lazy

        self.name = model_name
        self._model = SentenceTransformer(model_name, device="cpu")

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


class HashingEmbedder:
    """Offline fallback: hashed character 3-5-grams. No download, deterministic.

    Not semantic, but tolerant of spelling variation in Roman-script queries.
    Used by unit tests and whenever the neural model cannot be loaded.
    """

    def __init__(self, dim: int = 4096) -> None:
        self.name = f"hashing-char-ngrams-{dim}"
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        padded = f" {text.lower()} "
        for n in (3, 4, 5):
            for i in range(len(padded) - n + 1):
                h = hashlib.blake2b(padded[i : i + n].encode(), digest_size=8).digest()
                v[int.from_bytes(h, "little") % self.dim] += 1.0
        norm = np.linalg.norm(v)
        return v / norm if norm else v

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim))


def default_embedder() -> Embedder:
    """CGPRR_EMBEDDER=hash forces the offline fallback (used in tests / CI)."""
    if os.environ.get("CGPRR_EMBEDDER", "").lower() == "hash":
        return HashingEmbedder()
    try:
        return SentenceTransformerEmbedder()
    except Exception as exc:  # no network on first run, missing torch, ...
        print(f"[retrieval] dense model unavailable ({exc!r}); using hashing fallback",
              file=sys.stderr)
        return HashingEmbedder()


# ------------------------------------------------------------------- retriever
@dataclass(frozen=True, slots=True)
class Hit:
    doc: Document
    rrf: float
    bm25: float
    dense: float
    bm25_rank: int | None  # 1-based, None if BM25 score was 0
    dense_rank: int


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    query: str
    normalized_query: str
    filters: QueryFilters
    hits: list[Hit]
    n_candidates: int


def _doc_text(d: Document) -> str:
    return f"{d.title}. {d.text}"


def passes_filters(doc: Document, f: QueryFilters) -> bool:
    if not doc.is_citable:
        return False
    if f.session and doc.session not in (f.session, None):
        return False
    if f.states and doc.state is not None and doc.state not in f.states:
        return False
    if f.colleges and doc.college is not None and doc.college not in f.colleges:
        return False
    return True


class HybridRetriever:
    def __init__(
        self,
        docs: list[Document],
        embedder: Embedder | None = None,
        *,
        rrf_k: int = 60,
        use_glossary: bool = True,
        use_filters: bool = True,
        mode: Literal["hybrid", "bm25", "dense"] = "hybrid",
    ) -> None:
        # Retired / unofficial documents are never indexed (and filtered again below).
        self.docs = citable(docs)
        self.embedder = embedder or default_embedder()
        self.rrf_k = rrf_k
        self.mode = mode  # single-retriever modes exist for ablation in evaluate.py
        self.use_glossary = use_glossary
        self.use_filters = use_filters
        texts = [_doc_text(d) for d in self.docs]
        self.bm25 = BM25([tokenize(t, use_glossary=use_glossary) for t in texts])
        self.doc_vecs = self.embedder.encode(texts)

    def search(self, query: str, k: int = 5) -> RetrievalResult:
        filters = parse_filters(query)
        q_tokens = tokenize(query, use_glossary=self.use_glossary)
        if self.use_filters:
            cand = [i for i, d in enumerate(self.docs) if passes_filters(d, filters)]
            # Entity names are enforced by the filter; rank on what is being asked.
            q_tokens = [t for t in q_tokens if t not in filters.entity_terms] or q_tokens
        else:
            cand = list(range(len(self.docs)))
        nq = " ".join(q_tokens)
        if not cand:
            return RetrievalResult(query, nq, filters, [], 0)

        bm = self.bm25.scores(q_tokens)
        qv = self.embedder.encode([nq or query])[0]
        dn = self.doc_vecs @ qv

        # Ranks among candidates only; ties broken by doc_id for determinism.
        bm_order = sorted((i for i in cand if bm[i] > 0), key=lambda i: (-bm[i], self.docs[i].doc_id))
        dn_order = sorted(cand, key=lambda i: (-dn[i], self.docs[i].doc_id))
        bm_rank = {i: r for r, i in enumerate(bm_order, 1)}
        dn_rank = {i: r for r, i in enumerate(dn_order, 1)}

        def rrf(i: int) -> float:
            s = 0.0
            if self.mode != "bm25":
                s += 1.0 / (self.rrf_k + dn_rank[i])
            if self.mode != "dense" and i in bm_rank:
                s += 1.0 / (self.rrf_k + bm_rank[i])
            return s

        ranked = [i for i in cand if rrf(i) > 0]
        fused = sorted(ranked, key=lambda i: (-rrf(i), self.docs[i].doc_id))[:k]
        hits = [
            Hit(self.docs[i], rrf(i), float(bm[i]), float(dn[i]), bm_rank.get(i), dn_rank[i])
            for i in fused
        ]
        return RetrievalResult(query, nq, filters, hits, len(cand))


def _main(argv: list[str]) -> None:
    query = " ".join(argv) or "What is the bond at Aravali?"
    retriever = HybridRetriever(load_corpus())
    res = retriever.search(query)
    print(f"query      : {res.query}")
    print(f"normalised : {res.normalized_query}")
    print(f"filters    : {res.filters.describe()}  ({res.n_candidates} candidates)")
    print(f"embedder   : {retriever.embedder.name}")
    for r, h in enumerate(res.hits, 1):
        print(f"{r}. {h.doc.doc_id:<20} rrf={h.rrf:.4f} bm25={h.bm25:5.2f} "
              f"(#{h.bm25_rank}) dense={h.dense:.3f} (#{h.dense_rank})")


if __name__ == "__main__":
    _main(sys.argv[1:])
