# Agent Design Specification

**Version:** 1.0.0

---

## Agent Overview

The system uses five specialized agents orchestrated by a central Orchestrator. Each agent has a single responsibility and communicates via a shared `AgentContext` object.

```
User Query
    │
    ▼
Orchestrator Agent
    ├──► Retrieval Agent  ──► Grounding Agent
    │                               │
    │                               ▼
    └──► ────────────────► Synthesis Agent ──► Critique Agent
                                                      │
                                                      ▼
                                              Final Answer
```

---

## Agent 1: Orchestrator

**File:** `backend/app/agents/orchestrator.py`

**Responsibility:** Entry point for all queries. Classifies query type, builds a routing plan, coordinates other agents, and manages shared state.

**Inputs:**
- `query: str`
- `filters: FilterParams`
- `options: QueryOptions`

**Outputs:**
- `AgentContext` — populated with answer, citations, confidence

**Logic:**
1. Classify query: `factual | analytical | comparative | conversational`
2. Expand query using HyDE (Hypothetical Document Embeddings)
3. Extract metadata filters from query text
4. Call Retrieval Agent
5. Call Grounding Agent on retrieved chunks
6. Call Synthesis Agent with grounded context
7. Call Critique Agent on draft answer
8. If critique score < 0.7: retry with broader retrieval or return `insufficient_evidence`
9. Return final `AgentContext`

**Why this agent exists:** Separates routing/coordination from execution. Allows each agent to be tested independently. Enables retry logic without contaminating other agents.

---

## Agent 2: Retrieval Agent

**File:** `backend/app/agents/retrieval_agent.py`

**Responsibility:** Executes the full multi-stage retrieval pipeline.

**Inputs:**
- `expanded_query: str`
- `query_embedding: np.ndarray`
- `filters: FilterParams`
- `top_k: int = 100`
- `hybrid_alpha: float = 0.7`  # 0=BM25 only, 1=vector only

**Outputs:**
- `List[RankedChunk]` — top-5 diverse, reranked chunks

**Pipeline:**
```
Stage 1 — Retrieve (parallel):
    ├── pgvector HNSW ANN → top-100 by cosine similarity
    └── Elasticsearch BM25 → top-100 by keyword score
    ↓
    RRF Fusion → merged ranked list of 100-200 candidates
    ↓
Stage 2 — Rerank:
    cross-encoder scores all candidates → top-20
    ↓
Stage 3 — Select:
    MMR (Maximal Marginal Relevance) → top-5 diverse chunks
```

**Why this agent exists:** Isolates the search complexity. Retrieval can be upgraded (e.g., swap BM25 for sparse vector) without touching other agents.

**Key parameters:**
| Param | Default | Effect |
|-------|---------|--------|
| `hybrid_alpha` | 0.7 | Weight toward dense vs. sparse |
| `rrf_k` | 60 | RRF constant (higher = less rank-based) |
| `mmr_lambda` | 0.5 | Diversity vs. relevance tradeoff |

---

## Agent 3: Grounding Agent

**File:** `backend/app/agents/grounding_agent.py`

**Responsibility:** Verifies that each retrieved chunk can be traced to source. Tags chunks with their document, page, and section. Flags any chunk with low confidence metadata.

**Inputs:**
- `chunks: List[RankedChunk]`

**Outputs:**
- `List[GroundedChunk]` — chunks enriched with source references
- `grounding_warnings: List[str]` — flagged gaps

**Logic:**
1. For each chunk, fetch source metadata from PostgreSQL
2. Attach: `document_id`, `document_title`, `page_start`, `page_end`, `section`
3. Flag if metadata is incomplete or chunk score < 0.5
4. Return grounded chunks with full provenance

**Why this agent exists:** Prevents the Synthesis Agent from using context it can't cite. Core anti-hallucination layer.

---

## Agent 4: Synthesis Agent

**File:** `backend/app/agents/synthesis_agent.py`

**Responsibility:** Calls the LLM to generate an answer strictly from grounded context.

**Inputs:**
- `query: str`
- `grounded_chunks: List[GroundedChunk]`

**Outputs:**
- `draft_answer: str` — answer with inline citation markers `[1]`, `[2]`
- `citations_used: List[CitationRef]`

**System Prompt (enforced):**
```
You are a precise question-answering assistant. 
Answer ONLY from the provided context chunks.
Every factual claim MUST be followed by [n] where n is the chunk number.
If the context does not contain the answer, say: "The provided documents do not contain this information."
Never speculate, infer, or use outside knowledge.
```

**Why this agent exists:** Keeps LLM generation separate from retrieval. The strict system prompt is the primary hallucination guard. Makes the LLM call easy to mock in tests.

---

## Agent 5: Critique Agent

**File:** `backend/app/agents/critique_agent.py`

**Responsibility:** Reads the draft answer and scores it for factual accuracy against the source chunks.

**Inputs:**
- `query: str`
- `draft_answer: str`
- `grounded_chunks: List[GroundedChunk]`

**Outputs:**
- `confidence_score: float` (0.0–1.0)
- `unsupported_claims: List[str]` — claims that couldn't be grounded
- `final_answer: str` — answer with unsupported sentences removed or hedged

**Logic:**
1. Parse draft answer into sentences
2. For each sentence, check if it's supported by at least one cited chunk
3. Remove or hedge (`"It may be the case that..."`) unsupported sentences
4. Score = supported_sentences / total_sentences
5. If score < 0.7, escalate to orchestrator for retry

**Why this agent exists:** Final quality gate. Catches cases where the Synthesis Agent inferred beyond the context. The two-pass approach (synthesize → critique) dramatically reduces hallucinations.

---

## AgentContext — Shared State

```python
@dataclass
class AgentContext:
    query_id: str
    original_query: str
    expanded_query: str
    filters: FilterParams
    query_embedding: Optional[np.ndarray]
    
    # Retrieval
    raw_candidates: List[RankedChunk] = field(default_factory=list)
    grounded_chunks: List[GroundedChunk] = field(default_factory=list)
    
    # Generation
    draft_answer: str = ""
    final_answer: str = ""
    citations: List[CitationRef] = field(default_factory=list)
    confidence_score: float = 0.0
    unsupported_claims: List[str] = field(default_factory=list)
    
    # Observability
    agent_trace: List[TraceStep] = field(default_factory=list)
    latency_breakdown: Dict[str, float] = field(default_factory=dict)
    retry_count: int = 0
```

---

## Agent Communication Protocol

Agents communicate only through `AgentContext`. No agent calls another agent directly — only the Orchestrator calls agents. This enforces:

1. **Testability** — each agent tested with a fixed context snapshot
2. **Observability** — every mutation is logged in `agent_trace`
3. **Retry safety** — Orchestrator can reset context and retry any stage

---

## Testing Each Agent

```python
# Example: test synthesis agent in isolation
async def test_synthesis_agent():
    ctx = AgentContext(
        query_id="test_001",
        original_query="What was revenue in 2024?",
        expanded_query="...",
        filters=FilterParams(),
        grounded_chunks=[
            GroundedChunk(text="Revenue was $4.2B", document_title="Report", page=12)
        ]
    )
    agent = SynthesisAgent(llm_client=MockLLMClient())
    result = await agent.run(ctx)
    assert "[1]" in result.draft_answer
    assert result.citations[0].page == 12
```
