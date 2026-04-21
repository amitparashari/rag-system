"""Unit tests for each agent in isolation."""
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.agents.orchestrator import AgentContext, FilterParams
from app.agents.agents import GroundingAgent, GroundedChunk

@pytest.mark.asyncio
async def test_grounding_agent_attaches_source():
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.fetchone.return_value = MagicMock(title="Test Doc", filename="test.pdf")
    mock_db.execute.return_value = mock_result

    from app.services.hybrid_search import RankedChunk
    chunk = RankedChunk(
        chunk_id="c1", document_id="d1",
        text="Revenue was $4.2B", section="Financials",
        page_start=12, page_end=12, rrf_score=0.9
    )
    ctx = AgentContext(
        query_id="q1", original_query="What is revenue?",
        expanded_query="What is revenue?", filters=FilterParams(),
        raw_candidates=[chunk]
    )
    agent = GroundingAgent(mock_db)
    result = await agent.run(ctx)
    assert len(result.grounded_chunks) == 1
    assert result.grounded_chunks[0].document_title == "Test Doc"
