"""
Core configuration — loaded from environment variables.
Uses pydantic-settings for type-safe config with validation.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    APP_NAME: str = "RAG System API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    # PostgreSQL + pgvector
    DATABASE_URL: str  # asyncpg DSN
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 40

    # Elasticsearch (BM25 keyword search)
    ELASTICSEARCH_URL: str = "http://localhost:9200"
    ES_INDEX_NAME: str = "rag_chunks"
    ES_TIMEOUT: int = 30

    # Redis (cache + Celery broker)
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CACHE_TTL_SECONDS: int = 3600           # 1h query result cache
    EMBED_CACHE_TTL_SECONDS: int = 86400    # 24h embedding cache

    # Embeddings
    # BGE-large is chosen: best open-source recall on BEIR benchmark,
    # 1024-dim, runs on CPU or GPU. No API cost.
    EMBEDDING_MODEL: str = "BAAI/bge-large-en-v1.5"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_BATCH_SIZE: int = 64

    # Reranker
    # ms-marco-MiniLM cross-encoder: fast (~40ms for 20 pairs),
    # high precision for passage relevance.
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # Retrieval
    RETRIEVAL_TOP_K: int = 100              # Stage 1: ANN candidate pool
    RERANK_TOP_K: int = 20                  # Stage 2: after cross-encoder
    FINAL_TOP_K: int = 5                    # Stage 3: MMR-selected chunks
    HYBRID_ALPHA: float = 0.7               # 1.0=vector only, 0.0=BM25 only
    RRF_K: int = 60                         # RRF constant
    MMR_LAMBDA: float = 0.5                 # diversity vs relevance

    # Anti-hallucination
    CONFIDENCE_THRESHOLD: float = 0.7
    MAX_CONTEXT_TOKENS: int = 8000

    # LLM
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    DEFAULT_LLM: str = "gpt-4o"            # "gpt-4o" | "claude-3-5-sonnet"
    LLM_TEMPERATURE: float = 0.0           # 0 = deterministic, less hallucination

    # Ingestion
    MAX_PDF_SIZE_MB: int = 200
    MAX_BATCH_SIZE_GB: int = 2
    CHUNK_MIN_TOKENS: int = 100
    CHUNK_MAX_TOKENS: int = 512

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
