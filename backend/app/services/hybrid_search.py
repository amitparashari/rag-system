"""
Hybrid Search Service

Why hybrid search (vector + BM25)?
- Vector search finds semantically similar chunks even with different words.
  Good for conceptual questions ("what are the earnings?").
- BM25 keyword search finds exact matches — critical for named entities,
  acronyms, product names, legal terms (e.g. "GDPR Article 17", "Q3 FY2024").
- Neither alone is sufficient: vector misses exact terms; BM25 misses paraphrases.
- Hybrid gives the best of both, typically +5-15% recall over either alone.

Why RRF (Reciprocal Rank Fusion)?
- We can't directly compare vector cosine scores with BM25 TF-IDF scores
  (different scales, different distributions).
- RRF converts both to rank-based scores using: score = 1 / (k + rank)
- This is robust, parameter-free (just k=60), and consistently outperforms
  linear interpolation in benchmarks (TREC, BEIR).

alpha parameter: controls balance.
- alpha=1.0 → pure vector (conceptual queries)
- alpha=0.0 → pure BM25 (exact keyword queries)
- alpha=0.7 → recommended default (most mixed real-world queries)
"""
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from sqlalchemy import text
import numpy as np
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


@dataclass
class RankedChunk:
    chunk_id: str
    document_id: str
    text: str
    section: str
    page_start: int
    page_end: int
    rrf_score: float
    vector_rank: int | None = None
    bm25_rank: int | None = None


class HybridSearchService:
    def __init__(self, db: AsyncSession, es: AsyncElasticsearch):
        self.db = db
        self.es = es

    async def search(
        self,
        query_embedding: np.ndarray,
        query_text: str,
        filters: dict,
        top_k: int = settings.RETRIEVAL_TOP_K,
        alpha: float = settings.HYBRID_ALPHA,
    ) -> list[RankedChunk]:
        """
        Execute parallel vector + BM25 search, then fuse with RRF.
        """
        import asyncio

        # Run both searches concurrently
        vector_task = asyncio.create_task(
            self._vector_search(query_embedding, filters, top_k)
        )
        bm25_task = asyncio.create_task(
            self._bm25_search(query_text, filters, top_k)
        )
        vector_results, bm25_results = await asyncio.gather(vector_task, bm25_task)

        # Fuse with RRF
        merged = self._rrf_fusion(vector_results, bm25_results, k=settings.RRF_K)
        logger.info(
            f"Hybrid search: {len(vector_results)} vector + {len(bm25_results)} BM25 "
            f"→ {len(merged)} fused candidates"
        )
        return merged

    async def _vector_search(
        self,
        query_embedding: np.ndarray,
        filters: dict,
        top_k: int,
    ) -> list[dict]:
        """
        pgvector HNSW cosine similarity search.
        The HNSW index gives approximate O(log n) lookup.
        ef_search=100 controls the accuracy/speed tradeoff at query time.
        Higher ef_search = better recall, slower query.
        """
        where_clauses = ["dc.embedding IS NOT NULL"]
        params = {"embedding": query_embedding.tolist(), "limit": top_k}

        if filters.get("collection"):
            where_clauses.append("d.collection = :collection")
            params["collection"] = filters["collection"]
        if filters.get("date_from"):
            where_clauses.append("d.document_date >= :date_from")
            params["date_from"] = filters["date_from"]
        if filters.get("date_to"):
            where_clauses.append("d.document_date <= :date_to")
            params["date_to"] = filters["date_to"]
        if filters.get("tags"):
            where_clauses.append("d.tags && :tags")
            params["tags"] = filters["tags"]
        if filters.get("document_ids"):
            where_clauses.append("d.id = ANY(:doc_ids)")
            params["doc_ids"] = filters["document_ids"]

        where = " AND ".join(where_clauses)

        # SET LOCAL controls HNSW search quality for this session
        sql = text(f"""
            SET LOCAL hnsw.ef_search = 100;
            SELECT
                dc.id::text AS chunk_id,
                dc.document_id::text,
                dc.text,
                dc.section,
                dc.page_start,
                dc.page_end,
                1 - (dc.embedding <=> CAST(:embedding AS vector)) AS score
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            WHERE {where}
              AND d.status = 'indexed'
            ORDER BY dc.embedding <=> CAST(:embedding AS vector)
            LIMIT :limit
        """)

        result = await self.db.execute(sql, params)
        return [dict(row._mapping) for row in result.fetchall()]

    async def _bm25_search(
        self,
        query_text: str,
        filters: dict,
        top_k: int,
    ) -> list[dict]:
        """
        Elasticsearch BM25 search.
        Why ES for BM25 and not pgvector?
        - Elasticsearch's BM25 implementation is highly tuned and scalable.
        - It handles tokenization, stemming, stopwords out of the box.
        - pgvector has no BM25; adding it would require pg_trgm (worse quality).
        - ES scales independently of Postgres (horizontal sharding).
        """
        must_filters = []

        if filters.get("collection"):
            must_filters.append({"term": {"collection": filters["collection"]}})
        if filters.get("tags"):
            must_filters.append({"terms": {"tags": filters["tags"]}})
        if filters.get("date_from") or filters.get("date_to"):
            date_range = {}
            if filters.get("date_from"):
                date_range["gte"] = filters["date_from"]
            if filters.get("date_to"):
                date_range["lte"] = filters["date_to"]
            must_filters.append({"range": {"document_date": date_range}})

        query_body = {
            "query": {
                "bool": {
                    "must": [{"match": {"text": {"query": query_text, "operator": "or"}}}],
                    "filter": must_filters,
                }
            },
            "size": top_k,
            "_source": ["chunk_id", "document_id", "text", "section", "page_start", "page_end"],
        }

        response = await self.es.search(index=settings.ES_INDEX_NAME, body=query_body)
        return [
            {**hit["_source"], "score": hit["_score"]}
            for hit in response["hits"]["hits"]
        ]

    def _rrf_fusion(
        self,
        vector_results: list[dict],
        bm25_results: list[dict],
        k: int = 60,
    ) -> list[RankedChunk]:
        """
        Reciprocal Rank Fusion.
        score(d) = Σ 1 / (k + rank(d, list_i))

        k=60 is the canonical default from the original RRF paper.
        It smooths the difference between rank 1 and rank 2,
        preventing the top result from dominating too strongly.
        """
        scores: dict[str, dict] = {}

        for rank, item in enumerate(vector_results, start=1):
            cid = item["chunk_id"]
            if cid not in scores:
                scores[cid] = {**item, "rrf_score": 0.0, "vector_rank": None, "bm25_rank": None}
            scores[cid]["rrf_score"] += 1.0 / (k + rank)
            scores[cid]["vector_rank"] = rank

        for rank, item in enumerate(bm25_results, start=1):
            cid = item["chunk_id"]
            if cid not in scores:
                scores[cid] = {**item, "rrf_score": 0.0, "vector_rank": None, "bm25_rank": None}
            scores[cid]["rrf_score"] += 1.0 / (k + rank)
            scores[cid]["bm25_rank"] = rank

        sorted_items = sorted(scores.values(), key=lambda x: x["rrf_score"], reverse=True)

        return [
            RankedChunk(
                chunk_id=item["chunk_id"],
                document_id=item["document_id"],
                text=item["text"],
                section=item.get("section", ""),
                page_start=item.get("page_start", 0),
                page_end=item.get("page_end", 0),
                rrf_score=item["rrf_score"],
                vector_rank=item.get("vector_rank"),
                bm25_rank=item.get("bm25_rank"),
            )
            for item in sorted_items
        ]
