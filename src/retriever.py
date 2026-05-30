"""
Retriever — FAISS vector search with embedding cache.

Embedding cache: if a new query embedding has cosine similarity ≥ CACHE_THRESHOLD
with a previously seen query, return the cached chunks without re-searching FAISS.
This handles repeat and near-duplicate queries at zero cost.
"""

import json
import numpy as np
from pathlib import Path
from typing import Optional
from openai import OpenAI

from .config import Config


class EmbeddingCache:
    """LRU-capped similarity cache for query embeddings."""

    def __init__(self, threshold: float = 0.95, max_size: int = 512):
        self.threshold = threshold
        self.max_size = max_size
        self._entries: list[tuple[np.ndarray, list[dict]]] = []

    def get(self, query_embedding: np.ndarray) -> Optional[list[dict]]:
        for cached_emb, result in self._entries:
            # Both embeddings are L2-normalized → inner product = cosine similarity
            similarity = float(np.dot(query_embedding, cached_emb))
            if similarity >= self.threshold:
                return result
        return None

    def put(self, query_embedding: np.ndarray, result: list[dict]) -> None:
        if len(self._entries) >= self.max_size:
            self._entries.pop(0)
        self._entries.append((query_embedding.copy(), result))


class Retriever:
    def __init__(self, config: Config):
        self.config = config
        self._client = OpenAI(api_key=config.openai_api_key)
        self._cache = EmbeddingCache(threshold=config.cache_threshold)
        self._index = None
        self._metadata: list[dict] = []
        self._load_index()

    def _load_index(self) -> None:
        try:
            import faiss
            if self.config.index_path.exists() and self.config.meta_path.exists():
                self._index = faiss.read_index(str(self.config.index_path))
                with open(self.config.meta_path) as f:
                    self._metadata = json.load(f)
        except ImportError:
            pass  # faiss not installed — retriever will return empty results

    def _embed(self, text: str) -> np.ndarray:
        """Embed text and return L2-normalized vector."""
        response = self._client.embeddings.create(
            model=self.config.embed_model,
            input=text,
        )
        vec = np.array(response.data[0].embedding, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec

    def retrieve(
        self,
        query: str,
        repo: Optional[str] = None,
        k: int = 5,
    ) -> list[dict]:
        """Return top-k relevant chunks for query, optionally filtered by repo."""
        if self._index is None or not self._metadata:
            return []

        query_embedding = self._embed(query)

        # Check cache
        cached = self._cache.get(query_embedding)
        if cached is not None:
            results = cached
        else:
            effective_k = min(k * 4, self._index.ntotal)  # over-fetch for repo filtering
            distances, indices = self._index.search(
                query_embedding.reshape(1, -1), effective_k
            )
            results = []
            for dist, idx in zip(distances[0], indices[0]):
                if idx < 0 or idx >= len(self._metadata):
                    continue
                chunk = dict(self._metadata[idx])
                chunk["score"] = float(dist)
                results.append(chunk)
            self._cache.put(query_embedding, results)

        # Filter by repo if specified
        if repo:
            results = [r for r in results if r.get("repo") == repo]

        return results[:k]

    def list_repos(self) -> list[str]:
        """Return sorted list of indexed repo names."""
        return sorted({m["repo"] for m in self._metadata if "repo" in m})

    def reload(self) -> None:
        """Hot-reload index from disk after re-indexing."""
        self._load_index()
        self._cache = EmbeddingCache(
            threshold=self.config.cache_threshold
        )
