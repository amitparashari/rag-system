"""
Database setup.
- SQLAlchemy async engine for PostgreSQL
- pgvector extension registration for HNSW vector search
- Why pgvector: keeps metadata + vectors in one DB (no Pinecone dependency),
  supports HNSW O(log n) ANN search, native Postgres ACID guarantees.
"""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    echo=settings.DEBUG,
    pool_pre_ping=True,          # detect stale connections
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def init_db():
    """
    Initialize database: create pgvector extension, create tables,
    and create HNSW index on the embeddings column.

    HNSW vs IVF:
    - HNSW: better recall, no training phase needed, best for < 100M vectors
    - IVF: needs training, better for > 100M vectors with GPU
    We default to HNSW; swap to IVFFlat for very large deployments.
    """
    async with engine.begin() as conn:
        # Enable pgvector
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

        # Create all tables
        await conn.run_sync(Base.metadata.create_all)

        # Create HNSW index on chunk embeddings
        # m=16, ef_construction=64 are standard starting values.
        # Higher m = better recall, more memory. Tune for your hardware.
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
            ON document_chunks
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
        """))

        # Regular index on documents status column
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_documents_status
            ON documents(status)
        """))

        logger.info("Database initialized with HNSW index")


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
