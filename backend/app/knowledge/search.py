"""Find the passages that answer a customer's question.

Hybrid search: one list of passages ranked by meaning (vector similarity) and one ranked by
the words themselves (Postgres full-text search), merged with reciprocal rank fusion. Meaning
finds "send back my headphones" for a passage about returns; words find exact terms like
"Meridian Protect" or "EMI" that a small embedding model can blur.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.knowledge.embeddings import embed_query

Mode = Literal["hybrid", "vector", "keyword"]

CANDIDATES = 20  # how many each method puts forward before they are merged
RRF_K = 60  # the usual constant for reciprocal rank fusion
# Passages less similar than this to the question are dropped, even if they are the best
# there is, so the agent can say it doesn't know instead of answering from something unrelated.
# Set from the eval questions and a few off-topic ones (python -m app.knowledge.evaluate).
MIN_SIMILARITY = 0.6


@dataclass
class Found:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    page: int
    text: str
    similarity: float
    score: float

    @property
    def source(self) -> str:
        return f"{self.title}, page {self.page}"


# The question's words are joined with OR, because a spoken question rarely contains every
# word of the passage that answers it. ts_rank_cd still ranks passages with more of them first.
SEARCH_SQL = """
WITH query AS (
    SELECT CAST(:vector AS vector) AS vector,
           to_tsquery('english', replace(plainto_tsquery('english', :question)::text, '&', '|'))
               AS words
),
semantic AS (
    SELECT c.id, row_number() OVER (ORDER BY c.embedding <=> q.vector) AS rank
    FROM document_chunks c, query q
    WHERE :use_vector
    ORDER BY c.embedding <=> q.vector
    LIMIT :candidates
),
keyword AS (
    SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.search, q.words) DESC) AS rank
    FROM document_chunks c, query q
    WHERE :use_keyword AND c.search @@ q.words
    ORDER BY ts_rank_cd(c.search, q.words) DESC
    LIMIT :candidates
),
fused AS (
    SELECT coalesce(s.id, k.id) AS id,
           coalesce(1.0 / (:rrf_k + s.rank), 0) + coalesce(1.0 / (:rrf_k + k.rank), 0) AS score
    FROM semantic s FULL OUTER JOIN keyword k ON s.id = k.id
)
SELECT c.id AS chunk_id, d.id AS document_id, d.title, c.page, c.text,
       1 - (c.embedding <=> q.vector) AS similarity, f.score
FROM fused f
JOIN document_chunks c ON c.id = f.id
JOIN documents d ON d.id = c.document_id
CROSS JOIN query q
ORDER BY f.score DESC, similarity DESC
LIMIT :limit
"""


async def search(
    session: AsyncSession,
    question: str,
    limit: int = 4,
    mode: Mode = "hybrid",
    min_similarity: float | None = MIN_SIMILARITY,
) -> list[Found]:
    """The best passages for the question, best first. Empty when nothing is relevant enough."""
    vector = await embed_query(question)
    rows = await session.execute(
        text(SEARCH_SQL),
        {
            "vector": str(vector),
            "question": question,
            "use_vector": mode in ("hybrid", "vector"),
            "use_keyword": mode in ("hybrid", "keyword"),
            "candidates": CANDIDATES,
            "rrf_k": RRF_K,
            "limit": limit,
        },
    )
    found = [Found(**row._mapping) for row in rows]
    if min_similarity is not None:
        found = [passage for passage in found if passage.similarity >= min_similarity]
    return found
