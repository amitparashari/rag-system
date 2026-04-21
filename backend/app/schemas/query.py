"""Pydantic schemas for query requests and responses."""
from pydantic import BaseModel, Field
from typing import Optional

class QueryFilters(BaseModel):
    collection: Optional[str] = None
    tags: Optional[list[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    document_ids: Optional[list[str]] = None

class QueryOptions(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    hybrid_alpha: float = Field(default=0.7, ge=0.0, le=1.0)
    rerank: bool = True
    use_cache: bool = True

class QueryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    filters: QueryFilters = Field(default_factory=QueryFilters)
    options: QueryOptions = Field(default_factory=QueryOptions)

class CitationRef(BaseModel):
    index: int
    document_id: str
    document_title: str
    chunk_id: str
    section: str
    page: int
    text_excerpt: str
    relevance_score: float

class QueryResponse(BaseModel):
    query_id: str
    answer: str
    confidence: float
    citations: list[CitationRef]
    latency_ms: int
    cached: bool
