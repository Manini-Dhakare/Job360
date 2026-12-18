"""
PyTorch Bi-Encoder Dense Vector Embeddings Engine (BAAI/bge-large-en-v1.5)
100% Free & Open-Source local inference with in-memory vector caching and lexical fallback.
"""
import hashlib
import math
import re
import threading
from collections import Counter, OrderedDict
from typing import Dict, List, Optional, Tuple

from app.core.config import settings
from app.core.logging import logger


class BiEncoderEmbeddingEngine:
    """PyTorch SentenceTransformer embeddings with lazy loading and LRU-style vector cache."""

    def __init__(self, model_name: Optional[str] = None, max_cache_size: int = 2048):
        self.model_name = model_name or settings.EMBEDDING_MODEL_NAME
        self._model = None
        self._torch_available: Optional[bool] = None
        self._max_cache_size = max_cache_size
        self._vec_cache: "OrderedDict[str, List[float]]" = OrderedDict()
        self._lock = threading.Lock()

    def _load_model(self) -> bool:
        with self._lock:
            if self._torch_available is not None:
                return self._torch_available
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name, device=settings.TORCH_DEVICE)
                self._torch_available = True
                logger.info(f"Loaded PyTorch embedding model: {self.model_name}")
            except Exception as exc:
                self._torch_available = False
                logger.warning(f"PyTorch/SentenceTransformer unavailable, using lexical cosine fallback: {exc}")
            return self._torch_available

    @property
    def is_neural(self) -> bool:
        return self._load_model()

    _CHUNK_CHARS = 1500
    _MAX_CHUNKS = 64

    @staticmethod
    def _mean_pool_normalized(vectors: List[List[float]]) -> List[float]:
        """Average chunk embeddings and L2-normalize to unit length."""
        if len(vectors) == 1:
            return vectors[0]
        dim = len(vectors[0])
        if dim == 0:
            return []
        inv_n = 1.0 / len(vectors)
        pooled = [sum(vec[idx] for vec in vectors) * inv_n for idx in range(dim)]
        norm = math.sqrt(sum(v * v for v in pooled))
        if norm > 0.0:
            pooled = [v / norm for v in pooled]
        return pooled

    def _cache_put(self, key: str, vec: List[float]) -> None:
        with self._lock:
            self._vec_cache[key] = vec
            self._vec_cache.move_to_end(key)
            while len(self._vec_cache) > self._max_cache_size:
                self._vec_cache.popitem(last=False)

    def _get_cached_or_encode(self, text: str) -> Optional[List[float]]:
        clean = (text or "").strip()
        if not clean:
            return None
        key = "chunked:" + hashlib.md5(clean.encode("utf-8", errors="replace")).hexdigest()
        with self._lock:
            if key in self._vec_cache:
                self._vec_cache.move_to_end(key)
                return self._vec_cache[key]
        if self._load_model() and self._model is not None:
            limit = self._CHUNK_CHARS * self._MAX_CHUNKS
            capped = clean[:limit]
            chunks = [
                capped[i:i + self._CHUNK_CHARS]
                for i in range(0, len(capped), self._CHUNK_CHARS)
            ]
            encoded = self._model.encode(chunks, normalize_embeddings=True)
            chunk_vecs = [v.tolist() if hasattr(v, "tolist") else list(v) for v in encoded]
            vec = self._mean_pool_normalized(chunk_vecs)
            self._cache_put(key, vec)
            return vec
        return None

    def encode(self, texts: List[str]) -> List[List[float]]:
        """Generate normalized dense vector embeddings using PyTorch with batch caching."""
        if not texts:
            return []
        if not (self._load_model() and self._model is not None):
            return []

        results: List[Optional[List[float]]] = [None] * len(texts)
        missing_indices: List[int] = []
        missing_snippets: List[str] = []
        missing_keys: List[str] = []

        with self._lock:
            for idx, text in enumerate(texts):
                snippet = (text or "")[:1500]
                key = "snip:" + hashlib.md5(snippet.encode("utf-8", errors="replace")).hexdigest()
                cached = self._vec_cache.get(key)
                if cached is not None:
                    self._vec_cache.move_to_end(key)
                    results[idx] = cached
                else:
                    missing_indices.append(idx)
                    missing_snippets.append(snippet)
                    missing_keys.append(key)

        if missing_snippets:
            vectors = self._model.encode(missing_snippets, normalize_embeddings=True)
            for idx, key, vec_np in zip(missing_indices, missing_keys, vectors):
                vec = vec_np.tolist()
                self._cache_put(key, vec)
                results[idx] = vec

        return [r if r is not None else [] for r in results]

    @staticmethod
    def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
        if not vec_a or not vec_b or len(vec_a) != len(vec_b):
            return 0.0
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return max(0.0, min(1.0, dot / (norm_a * norm_b)))

    @staticmethod
    def tokenize_lexical(text: str) -> Tuple[Counter, float]:
        """Tokenize text into term-frequency counts and L2 norm for cosine similarity."""
        tokens = Counter(re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower()))
        if not tokens:
            return tokens, 0.0
        norm = math.sqrt(sum(v * v for v in tokens.values()))
        return tokens, norm

    @staticmethod
    def lexical_cosine_tokens(
        tokens_a: Counter,
        norm_a: float,
        tokens_b: Counter,
        norm_b: float,
    ) -> float:
        """Compute TF cosine similarity from two precomputed token-frequency vectors."""
        if not tokens_a or norm_a == 0.0 or not tokens_b or norm_b == 0.0:
            return 0.0
        common = set(tokens_a.keys()) & set(tokens_b.keys())
        dot = sum(tokens_a[t] * tokens_b[t] for t in common)
        return max(0.0, min(1.0, dot / (norm_a * norm_b)))

    @classmethod
    def lexical_cosine_precomputed(
        cls,
        tokens_a: Counter,
        norm_a: float,
        text_b: str,
    ) -> float:
        """Compute TF cosine similarity using precomputed candidate tokens and norm."""
        if not tokens_a or norm_a == 0.0 or not text_b:
            return 0.0
        tokens_b, norm_b = cls.tokenize_lexical(text_b)
        return cls.lexical_cosine_tokens(tokens_a, norm_a, tokens_b, norm_b)

    @classmethod
    def lexical_cosine(cls, text_a: str, text_b: str) -> float:
        """Zero-dependency TF cosine similarity fallback when torch is not installed."""
        tokens_a, norm_a = cls.tokenize_lexical(text_a)
        return cls.lexical_cosine_precomputed(tokens_a, norm_a, text_b)

    def semantic_similarity(self, text_a: str, text_b: str) -> float:
        """Compute semantic similarity [0.0, 1.0] using cached PyTorch embeddings or fallback."""
        if not text_a.strip() or not text_b.strip():
            return 0.0
        if self._load_model():
            vec_a = self._get_cached_or_encode(text_a)
            vec_b = self._get_cached_or_encode(text_b)
            if vec_a and vec_b:
                return self.cosine_similarity(vec_a, vec_b)
        return self.lexical_cosine(text_a, text_b)


embedding_engine = BiEncoderEmbeddingEngine()
