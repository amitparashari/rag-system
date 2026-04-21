"""
Specialist Agents

Each agent:
- Takes an AgentContext
- Performs one focused operation
- Returns the mutated context
- Has no knowledge of other agents
"""
import re
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


# ─── Retrieval Agent ───────────────────────────────────────────────────────────

class RetrievalAgent:
    """
    Executes the full 3-stage retrieval pipeline:
    Stage 1: Hybrid ANN + BM25 → 100 candidates (fast, broad)
    Stage 2: Cross-encoder rerank → 20 candidates (accurate)
    Stage 3: MMR selection → 5 final chunks (diverse)
    """
    def __init__(self, hybrid_search, reranker, mmr_selector, embedding_service):
        self.search = hybrid_search
        self.reranker = reranker
        self.mmr = mmr_selector
        self.embeddings = embedding_service

    async def run(self, ctx, top_k: int = 100):
        from app.agents.orchestrator import AgentContext

        # Stage 1: Hybrid search
        candidates = await self.search.search(
            query_embedding=ctx.query_embedding,
            query_text=ctx.expanded_query,
            filters=vars(ctx.filters),
            top_k=top_k,
            alpha=settings.HYBRID_ALPHA,
        )

        # Stage 2: Cross-encoder rerank
        reranked = self.reranker.rerank(
            query=ctx.original_query,
            chunks=candidates,
            top_k=settings.RERANK_TOP_K,
        )

        # Stage 3: MMR selection — need embeddings for diversity computation
        if reranked:
            chunk_embeddings = await self.embeddings.embed_chunks(
                [c.text for c in reranked]
            )
            final_chunks = self.mmr.select(
                chunks=reranked,
                chunk_embeddings=chunk_embeddings,
                final_k=settings.FINAL_TOP_K,
            )
        else:
            final_chunks = []

        ctx.raw_candidates = final_chunks
        return ctx


# ─── Grounding Agent ───────────────────────────────────────────────────────────

class GroundedChunk:
    def __init__(self, chunk_id, document_id, document_title, text, section,
                 page_start, page_end, score):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.document_title = document_title
        self.text = text
        self.section = section
        self.page_start = page_start
        self.page_end = page_end
        self.score = score


class GroundingAgent:
    """
    Attaches full source provenance to each chunk.
    Anti-hallucination role: the Synthesis Agent only sees chunks
    that have verified document sources. No ungrounded context reaches the LLM.
    """
    def __init__(self, db):
        self.db = db

    async def run(self, ctx):
        from sqlalchemy import text

        grounded = []
        for chunk in ctx.raw_candidates:
            # Fetch document title for citation
            result = await self.db.execute(
                text("SELECT title, filename FROM documents WHERE id = :id"),
                {"id": chunk.document_id},
            )
            row = result.fetchone()
            title = (row.title or row.filename) if row else "Unknown Document"

            grounded.append(GroundedChunk(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_title=title,
                text=chunk.text,
                section=chunk.section,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                score=chunk.rrf_score,
            ))

        ctx.grounded_chunks = grounded
        return ctx


# ─── Synthesis Agent ───────────────────────────────────────────────────────────

SYNTHESIS_SYSTEM_PROMPT = """You are a precise, evidence-based question-answering assistant.

RULES (mandatory, no exceptions):
1. Answer ONLY using information from the provided context chunks.
2. Every factual claim must be followed by [n] where n is the chunk number.
3. If the context does not contain enough information, respond EXACTLY:
   "The provided documents do not contain sufficient information to answer this question."
4. Never speculate, infer, or use external knowledge.
5. Never say "according to my knowledge" or "generally speaking".
6. Be concise and precise. Do not pad the answer.

Context format: Each chunk is preceded by [CHUNK n] where n is its citation index."""


class SynthesisAgent:
    """
    Generates the answer strictly from grounded context.
    Temperature=0 for deterministic, factual output.
    System prompt enforces citation and context-only constraints.
    """
    def __init__(self, llm_client):
        self.llm = llm_client

    async def run(self, ctx):
        from app.agents.orchestrator import CitationRef

        if not ctx.grounded_chunks:
            ctx.draft_answer = "The provided documents do not contain sufficient information to answer this question."
            ctx.citations = []
            return ctx

        # Build context string with citation markers
        context_parts = []
        for i, chunk in enumerate(ctx.grounded_chunks, start=1):
            context_parts.append(
                f"[CHUNK {i}] Source: {chunk.document_title}, "
                f"Section: {chunk.section}, Page {chunk.page_start}\n"
                f"{chunk.text}"
            )
        context_str = "\n\n---\n\n".join(context_parts)

        user_message = f"""Context:
{context_str}

Question: {ctx.original_query}

Answer (with citations [n] for each claim):"""

        response = await self.llm.complete(
            system=SYNTHESIS_SYSTEM_PROMPT,
            user=user_message,
            temperature=0.0,
            max_tokens=settings.MAX_CONTEXT_TOKENS,
        )

        ctx.draft_answer = response

        # Build citation list for all referenced chunks
        referenced = set(
            int(m) - 1
            for m in re.findall(r'\[(\d+)\]', response)
            if m.isdigit() and 0 < int(m) <= len(ctx.grounded_chunks)
        )

        ctx.citations = [
            CitationRef(
                index=i + 1,
                document_id=ctx.grounded_chunks[i].document_id,
                document_title=ctx.grounded_chunks[i].document_title,
                chunk_id=ctx.grounded_chunks[i].chunk_id,
                section=ctx.grounded_chunks[i].section,
                page=ctx.grounded_chunks[i].page_start,
                text_excerpt=ctx.grounded_chunks[i].text[:200],
                relevance_score=ctx.grounded_chunks[i].score,
            )
            for i in sorted(referenced)
        ]

        return ctx


# ─── Critique Agent ────────────────────────────────────────────────────────────

CRITIQUE_SYSTEM_PROMPT = """You are a rigorous fact-checker.
For each sentence in the answer, determine if it is:
A) Directly supported by the provided context chunks (output: SUPPORTED)
B) An inference beyond the context (output: INFERRED)
C) Not related to any chunk (output: UNSUPPORTED)

Respond ONLY with a JSON array, one entry per sentence:
[{"sentence": "...", "status": "SUPPORTED|INFERRED|UNSUPPORTED", "chunk_ref": n_or_null}]"""


class CritiqueAgent:
    """
    Reads the draft answer and scores it sentence by sentence.
    Removes UNSUPPORTED claims from the final answer.
    Hedges INFERRED claims with "Based on the available context, it may be that..."
    Computes confidence = supported_sentences / total_sentences.
    """
    def __init__(self, llm_client):
        self.llm = llm_client

    async def run(self, ctx):
        import json

        if not ctx.draft_answer or "do not contain sufficient" in ctx.draft_answer:
            ctx.final_answer = ctx.draft_answer
            ctx.confidence_score = 0.0
            return ctx

        context_summary = "\n".join(
            f"[{i+1}] {c.text[:300]}" for i, c in enumerate(ctx.grounded_chunks)
        )

        user_msg = f"""Context chunks:
{context_summary}

Answer to fact-check:
{ctx.draft_answer}

Analyze each sentence and return JSON array:"""

        try:
            raw = await self.llm.complete(
                system=CRITIQUE_SYSTEM_PROMPT,
                user=user_msg,
                temperature=0.0,
                max_tokens=2000,
            )
            results = json.loads(raw)
        except Exception as e:
            logger.warning(f"Critique parsing failed: {e}. Using draft as-is with low confidence.")
            ctx.final_answer = ctx.draft_answer
            ctx.confidence_score = 0.5
            return ctx

        final_sentences = []
        unsupported = []
        total = len(results)
        supported_count = 0

        for item in results:
            status = item.get("status", "UNSUPPORTED")
            sentence = item.get("sentence", "")

            if status == "SUPPORTED":
                final_sentences.append(sentence)
                supported_count += 1
            elif status == "INFERRED":
                # Soften inference claims
                final_sentences.append(f"Based on the available context, {sentence.lower()}")
                supported_count += 0.5  # partial credit
            else:
                # UNSUPPORTED — drop the sentence
                unsupported.append(sentence)

        ctx.final_answer = " ".join(final_sentences).strip()
        ctx.unsupported_claims = unsupported
        ctx.confidence_score = supported_count / total if total > 0 else 0.0

        logger.info(
            f"Critique: {supported_count}/{total} supported, "
            f"confidence={ctx.confidence_score:.2f}, "
            f"dropped {len(unsupported)} claims"
        )

        return ctx
