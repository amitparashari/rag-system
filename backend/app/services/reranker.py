"""
Reranker & MMR Selection Service

Why reranking?
- ANN retrieval optimizes for speed, not precision. HNSW retrieves
  approximate neighbours — some will be off-topic.
- A cross-encoder re-reads the (query, chunk) pair jointly, giving
  much more accurate relevance scores than bi-encoder cosine similarity.
- Typical improvement: +15-20% NDCG@10 vs. bi-encoder-only retrieval.

Why cross-encoder/ms-marco-MiniLM-L-6-v2?
- Trained on MS MARCO passage ranking (industry standard).
- MiniLM-L6 is small (22M params) → fast (~40ms for 20 pairs on CPU).
- Good accuracy/speed tradeoff for production; swap to L-12 for better quality.

Why MMR (Maximal Marginal Relevance)?
- After reranking, the top-5 chunks are often near-duplicates (same section,
  slightly different wording). This wastes context window and hurts answers.
- MMR selects chunks that are both relevant AND diverse.
- At each step: pick the chunk with max(lambda * relevance - (1-lambda) * max_sim_to_selected)
- lambda=0.5 balances relevance and diversity equally.
"""
import numpy as np
from sentence_transformers import CrossEncoder
from app.services.hybrid_search import RankedChunk
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class RerankerService:
    def __init__(self):
        # CrossEncoder loads a BERT-like model that takes [query, passage]
        # concatenated and outputs a single relevance logit.
        self.model = CrossEncoder(settings.RERANKER_MODEL)

    def rerank(self, query: str, chunks: list[RankedChunk], top_k: int = settings.RERANK_TOP_K) -> list[RankedChunk]:
        """
        Score all (query, chunk) pairs with the cross-encoder.
        Returns top_k chunks sorted by cross-encoder score.
        """
        if not chunks:
            return []

        pairs = [(query, chunk.text) for chunk in chunks]
        scores = self.model.predict(pairs, show_progress_bar=False)

        for chunk, score in zip(chunks, scores):
            chunk.rrf_score = float(score)  # overwrite with reranker score

        reranked = sorted(chunks, key=lambda c: c.rrf_score, reverse=True)
        logger.info(f"Reranker: {len(chunks)} → top-{top_k} candidates")
        return reranked[:top_k]


class MMRSelector:
    """
    Maximal Marginal Relevance diversity selection.

    Selects final_k chunks from reranked candidates to maximize:
    - Relevance to query (via chunk score)
    - Diversity from already-selected chunks (via embedding cosine similarity)

    This prevents the context window from being filled with near-duplicate
    paragraphs that add no new information to the answer.
    """

    def select(
        self,
        chunks: list[RankedChunk],
        chunk_embeddings: list[np.ndarray],
        final_k: int = settings.FINAL_TOP_K,
        lambda_param: float = settings.MMR_LAMBDA,
    ) -> list[RankedChunk]:
        """
        lambda_param=0.5: equal weight to relevance and diversity.
        lambda_param=1.0: pure relevance (no diversity, top-k by score).
        lambda_param=0.0: pure diversity (maximally spread, ignores relevance).
        """
        if len(chunks) <= final_k:
            return chunks

        # Normalize embeddings
        norms = [e / (np.linalg.norm(e) + 1e-8) for e in chunk_embeddings]
        scores = [c.rrf_score for c in chunks]

        # Normalize scores to [0, 1]
        max_s, min_s = max(scores), min(scores)
        if max_s == min_s:
            norm_scores = [1.0] * len(scores)
        else:
            norm_scores = [(s - min_s) / (max_s - min_s) for s in scores]

        selected_indices = []
        remaining = list(range(len(chunks)))

        for _ in range(final_k):
            if not remaining:
                break

            if not selected_indices:
                # First selection: pick the highest-relevance chunk
                best = max(remaining, key=lambda i: norm_scores[i])
            else:
                # MMR selection
                best = max(
                    remaining,
                    key=lambda i: lambda_param * norm_scores[i]
                    - (1 - lambda_param) * max(
                        np.dot(norms[i], norms[j]) for j in selected_indices
                    ),
                )

            selected_indices.append(best)
            remaining.remove(best)

        logger.info(f"MMR selection: {len(chunks)} → {len(selected_indices)} diverse chunks")
        return [chunks[i] for i in selected_indices]
