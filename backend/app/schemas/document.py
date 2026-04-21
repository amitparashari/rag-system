"""Pydantic schemas for document requests and responses."""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class DocumentResponse(BaseModel):
    id: str
    filename: str
    title: Optional[str] = None
    author: Optional[str] = None
    page_count: Optional[int] = None
    chunk_count: Optional[int] = None
    collection: Optional[str] = None
    tags: list[str] = []
    status: str
    created_at: datetime
    indexed_at: Optional[datetime] = None
    error_message: Optional[str] = None

class DocumentsListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
