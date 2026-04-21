"""
Orchestrator Agent — central coordinator for all query processing.

Design principles:
1. Single entry point: all queries go through the orchestrator.
2. Shared AgentContext: agents mutate a single context object; no direct agent-to-agent calls.
3. Retry logic: if confidence < threshold, retry with broader retrieval.
4. Full observability: every agent step is logged in agent_trace.
5. Fail safely: if confidence still low after retry, return "insufficient_evidence"
   rather than generating a potentially hallucinated answer.
"""
from dataclasses import dataclass, field
from typing import Optional
import time
import uuid
import numpy as np
import logging

from app.services.hybrid_search import HybridSearchService, RankedChunk
from app.services.reranker import RerankerService, MMRSelector
from app.services.embeddings import EmbeddingService
from app.agents.agents import RetrievalAgent, GroundingAgent, SynthesisAgent, CritiqueAgent
from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class FilterParams:
    collection: Optional[str] = None
    tags: Optional[list[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    document_ids: Optional[list[str]] = None


@dataclass
class TraceStep:
    agent: str
    action: str
    duration_ms: float
    metadata: dict = field(default_factory=dict)


@dataclass
class CitationRef:
    index: int
    document_id: str
    document_title: str
    chunk_id: str
    section: str
    page: int
    text_excerpt: str
    relevance_score: float


@dataclass
class AgentContext:
    query_id: str
    original_query: str
    expanded_query: str
    filters: FilterParams
    query_embedding: Optional[np.ndarray] = None

    # Retrieval state
    raw_candidates: list[RankedChunk] = field(default_factory=list)
    grounded_chunks: list = field(default_factory=list)

    # Generation state
    draft_answer: str = ""
    final_answer: str = ""
    citations: list[CitationRef] = field(default_factory=list)
    confidence_score: float = 0.0
    unsupported_claims: list[str] = field(default_factory=list)

    # Observability
    agent_trace: list[TraceStep] = field(default_factory=list)
    latency_breakdown: dict = field(default_factory=dict)
    retry_count: int = 0


class OrchestratorAgent:
    def __init__(
        self,
        retrieval_agent: "RetrievalAgent",
        grounding_agent: "GroundingAgent",
        synthesis_agent: "SynthesisAgent",
        critique_agent: "CritiqueAgent",
        embedding_service: EmbeddingService,
    ):
        self.retrieval = retrieval_agent
        self.grounding = grounding_agent
        self.synthesis = synthesis_agent
        self.critique = critique_agent
        self.embeddings = embedding_service
        self.max_retries = 2

    async def process_query(
        self,
        query: str,
        filters: FilterParams,
        options: dict,
    ) -> AgentContext:
        """
        Main orchestration flow:
        1. Embed query + expand
        2. Retrieve candidates
        3. Ground chunks
        4. Synthesize answer
        5. Critique answer
        6. Retry if confidence too low
        7. Return final context
        """
        start = time.time()
        ctx = AgentContext(
            query_id=str(uuid.uuid4()),
            original_query=query,
            expanded_query=await self._expand_query(query),
            filters=filters,
        )

        # Embed query (with cache)
        t0 = time.time()
        ctx.query_embedding = await self.embeddings.embed_query(ctx.expanded_query)
        ctx.agent_trace.append(TraceStep(
            agent="orchestrator",
            action="embed_query",
            duration_ms=(time.time() - t0) * 1000,
            metadata={"model": settings.EMBEDDING_MODEL},
        ))

        # Core pipeline with retry
        for attempt in range(self.max_retries + 1):
            ctx.retry_count = attempt

            # Widen top_k on retry to find more candidates
            top_k = settings.RETRIEVAL_TOP_K * (attempt + 1)

            # Stage: Retrieve
            t0 = time.time()
            ctx = await self.retrieval.run(ctx, top_k=top_k)
            ctx.agent_trace.append(TraceStep(
                agent="retrieval",
                action="hybrid_search",
                duration_ms=(time.time() - t0) * 1000,
                metadata={"candidates": len(ctx.raw_candidates), "top_k": top_k},
            ))

            # Stage: Ground
            t0 = time.time()
            ctx = await self.grounding.run(ctx)
            ctx.agent_trace.append(TraceStep(
                agent="grounding",
                action="attach_sources",
                duration_ms=(time.time() - t0) * 1000,
                metadata={"grounded": len(ctx.grounded_chunks)},
            ))

            # Stage: Synthesize
            t0 = time.time()
            ctx = await self.synthesis.run(ctx)
            ctx.agent_trace.append(TraceStep(
                agent="synthesis",
                action="generate_answer",
                duration_ms=(time.time() - t0) * 1000,
            ))

            # Stage: Critique
            t0 = time.time()
            ctx = await self.critique.run(ctx)
            ctx.agent_trace.append(TraceStep(
                agent="critique",
                action="fact_check",
                duration_ms=(time.time() - t0) * 1000,
                metadata={
                    "confidence": ctx.confidence_score,
                    "unsupported_claims": len(ctx.unsupported_claims),
                },
            ))

            # Accept if confidence is high enough
            if ctx.confidence_score >= settings.CONFIDENCE_THRESHOLD:
                logger.info(
                    f"Query {ctx.query_id}: confidence {ctx.confidence_score:.2f} "
                    f"on attempt {attempt + 1}"
                )
                break

            if attempt < self.max_retries:
                logger.warning(
                    f"Query {ctx.query_id}: low confidence {ctx.confidence_score:.2f}, "
                    f"retrying with broader retrieval (attempt {attempt + 2})"
                )
            else:
                logger.warning(
                    f"Query {ctx.query_id}: confidence {ctx.confidence_score:.2f} below "
                    f"threshold {settings.CONFIDENCE_THRESHOLD} after {self.max_retries + 1} attempts. "
                    "Returning insufficient_evidence."
                )
                ctx.final_answer = ""  # Signal caller to return 503

        ctx.latency_breakdown["total_ms"] = (time.time() - start) * 1000
        return ctx

    async def _expand_query(self, query: str) -> str:
        """
        HyDE (Hypothetical Document Embeddings):
        Generate a hypothetical answer, then embed THAT to search for similar real chunks.
        This improves recall especially for questions phrased differently from document text.
        For speed, we use a simple rule-based expansion here; replace with LLM call in prod.
        """
        # TODO: Replace with LLM-based HyDE for production
        return query
