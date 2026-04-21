"""
Embedding Service

Why sentence-transformers / BGE-large?
- BAAI/bge-large-en-v1.5 ranks #1-3 on BEIR benchmark (retrieval recall).
- 1024 dimensions — richer semantic space than 384/768-dim models.
- Open source — no per-call API cost at million-document scale.
- Runs on CPU (acceptable for batch ingestion) or GPU (fast).

Why Redis caching?
- Embedding a query takes ~20ms. Same query asked twice is wasteful.
- Redis stores query → embedding mapping with 24h TTL.
- For a system with 1000 QPS, this saves ~$200/day in GPU compute
  or removes the bottleneck entirely for repeated queries.
"""
import hashlib
import json
import numpy as np
import redis.asyncio as aioredis
from sentence_transformers import SentenceTransformer
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, redis_client: aioredis.Redis):
        # SentenceTransformer loads the model once and keeps it in memory.
        # BGE-large uses a special instruction prefix for better retrieval.
        self.model = SentenceTransformer(settings.EMBEDDING_MODEL)
        self.redis = redis_client
        self.cache_ttl = settings.EMBED_CACHE_TTL_SECONDS

        # BGE-large query prefix improves retrieval recall by ~3-5%
        # vs. embedding the raw query. Documents don't need the prefix.
        self.query_prefix = "Represent this sentence for searching relevant passages: "

    async def embed_query(self, query: str) -> np.ndarray:
        """
        Embed a search query with cache lookup.
        Returns 1024-dim float32 numpy array.
        """
        cache_key = self._cache_key("query", query)
        cached = await self._get_cached_embedding(cache_key)
        if cached is not None:
            logger.debug("Embedding cache hit for query")
            return cached

        prefixed = self.query_prefix + query
        embedding = self.model.encode(prefixed, normalize_embeddings=True)
        await self._cache_embedding(cache_key, embedding)
        return embedding

    async def embed_chunks(self, texts: list[str]) -> list[np.ndarray]:
        """
        Batch embed document chunks.
        Uses SentenceTransformer's built-in batching for efficiency.
        No query prefix for documents — they're the "passage" side.
        """
        embeddings = self.model.encode(
            texts,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [emb for emb in embeddings]

    def _cache_key(self, prefix: str, text: str) -> str:
        h = hashlib.sha256(f"{settings.EMBEDDING_MODEL}:{text}".encode()).hexdigest()[:32]
        return f"embed:{prefix}:{h}"

    async def _get_cached_embedding(self, key: str) -> np.ndarray | None:
        try:
            raw = await self.redis.get(key)
            if raw:
                data = json.loads(raw)
                return np.array(data, dtype=np.float32)
        except Exception as e:
            logger.warning(f"Cache read error: {e}")
        return None

    async def _cache_embedding(self, key: str, embedding: np.ndarray):
        try:
            await self.redis.setex(
                key,
                self.cache_ttl,
                json.dumps(embedding.tolist()),
            )
        except Exception as e:
            logger.warning(f"Cache write error: {e}")
