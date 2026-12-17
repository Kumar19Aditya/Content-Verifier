"""Local embeddings with FastEmbed on CPU: a dense vector (bge-small, 384 dims) and a
sparse BM25 vector per text. `FakeEmbedder` is a deterministic stand-in for tests, so tests
never download or run models."""

from __future__ import annotations

import hashlib
import math
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.config import Settings


@dataclass(frozen=True)
class SparseVec:
    indices: list[int]
    values: list[float]


class Embedder(Protocol):
    name: str

    def embed_dense(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_sparse(self, texts: Sequence[str]) -> list[SparseVec]: ...

    def query_dense(self, text: str) -> list[float]: ...

    def query_sparse(self, text: str) -> SparseVec: ...

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]: ...


class FastEmbedder:
    """Loads the models on first use. Thread-safe loading; inference is CPU-bound, so call
    it from a worker thread (asyncio.to_thread)."""

    def __init__(
        self, dense_model: str, sparse_model: str, cache_dir: Path, reranker_model: str = ""
    ) -> None:
        self.name = f"fastembed:{dense_model}+{sparse_model}"
        self._dense_name = dense_model
        self._sparse_name = sparse_model
        self._reranker_name = reranker_model
        self._cache_dir = str(cache_dir)
        self._lock = threading.Lock()
        self._dense: Any = None
        self._sparse: Any = None
        self._reranker: Any = None

    def _load(self) -> None:
        with self._lock:
            if self._dense is None:
                from fastembed import SparseTextEmbedding, TextEmbedding

                self._dense = TextEmbedding(self._dense_name, cache_dir=self._cache_dir)
                self._sparse = SparseTextEmbedding(self._sparse_name, cache_dir=self._cache_dir)

    def embed_dense(self, texts: Sequence[str]) -> list[list[float]]:
        self._load()
        return [vec.tolist() for vec in self._dense.embed(list(texts), batch_size=32)]

    def embed_sparse(self, texts: Sequence[str]) -> list[SparseVec]:
        self._load()
        return [
            SparseVec(indices=e.indices.tolist(), values=e.values.tolist())
            for e in self._sparse.embed(list(texts), batch_size=32)
        ]

    def query_dense(self, text: str) -> list[float]:
        self._load()
        return [float(x) for x in next(iter(self._dense.query_embed(text)))]

    def query_sparse(self, text: str) -> SparseVec:
        self._load()
        e = next(iter(self._sparse.query_embed(text)))
        return SparseVec(indices=e.indices.tolist(), values=e.values.tolist())

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        with self._lock:
            if self._reranker is None:
                from fastembed.rerank.cross_encoder import TextCrossEncoder

                self._reranker = TextCrossEncoder(self._reranker_name, cache_dir=self._cache_dir)
        return [float(s) for s in self._reranker.rerank(query, list(texts), batch_size=32)]


_TOKEN = re.compile(r"[a-z0-9]+")


class FakeEmbedder:
    """Deterministic, model-free vectors for tests: a hashed bag of words."""

    def __init__(self, dim: int = 384) -> None:
        self.name = "fake"
        self.dim = dim

    @staticmethod
    def _bucket(token: str, size: int) -> int:
        return int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % size

    def _dense(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _TOKEN.findall(text.lower()):
            vec[self._bucket(token, self.dim)] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def _sparse(self, text: str) -> SparseVec:
        counts: dict[int, float] = {}
        for token in _TOKEN.findall(text.lower()):
            idx = self._bucket(token, 2**31 - 1)
            counts[idx] = counts.get(idx, 0.0) + 1.0
        items = sorted(counts.items())
        return SparseVec(indices=[i for i, _ in items], values=[v for _, v in items])

    def embed_dense(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._dense(t) for t in texts]

    def embed_sparse(self, texts: Sequence[str]) -> list[SparseVec]:
        return [self._sparse(t) for t in texts]

    def query_dense(self, text: str) -> list[float]:
        return self._dense(text)

    def query_sparse(self, text: str) -> SparseVec:
        return self._sparse(text)

    def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        """Share of query words found in the text (a stand-in for a cross-encoder)."""
        words = set(_TOKEN.findall(query.lower()))
        return [len(words & set(_TOKEN.findall(t.lower()))) / max(len(words), 1) for t in texts]


@lru_cache(maxsize=4)
def _fastembedder(dense: str, sparse: str, cache_dir: str, reranker: str) -> FastEmbedder:
    return FastEmbedder(dense, sparse, Path(cache_dir), reranker)


def get_embedder(settings: Settings) -> Embedder:
    if settings.embedder == "fake":
        return FakeEmbedder(settings.dense_dim)
    if settings.embedder != "fastembed":
        raise ValueError(f"Unknown EMBEDDER setting: {settings.embedder!r}")
    return _fastembedder(
        settings.dense_model,
        settings.sparse_model,
        str(settings.model_cache_dir),
        settings.reranker_model,
    )
