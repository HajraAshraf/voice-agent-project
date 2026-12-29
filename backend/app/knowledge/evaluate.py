"""Measure how well search finds the right passage: `uv run python -m app.knowledge.evaluate`.

For each question in eval_questions.json it checks whether a passage from the right document
and page comes back first (hit@1), anywhere in the 4 passages the agent sees (hit@4), and how
high on average (MRR, mean reciprocal rank). It compares vector-only, keyword-only and hybrid
search, then checks that off-topic questions find nothing, using the similarity cut-off.
"""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import SessionLocal
from app.knowledge.search import MIN_SIMILARITY, Mode, search

QUESTIONS = json.loads((Path(__file__).parent / "eval_questions.json").read_text())


@dataclass
class Scores:
    hit_at_1: float
    hit_at_4: float
    mrr: float
    answered: float  # answerable questions that cleared the similarity cut-off
    off_topic_refused: float  # off-topic questions that found nothing, as they should


async def evaluate(session: AsyncSession, mode: Mode) -> Scores:
    hits_1 = hits_4 = reciprocal = answered = 0.0
    cases = QUESTIONS["answerable"]
    for case in cases:
        found = await search(session, case["question"], mode=mode, min_similarity=None)
        ranks = [
            rank
            for rank, passage in enumerate(found, start=1)
            if passage.title == case["title"] and passage.page == case["page"]
        ]
        if ranks:
            hits_1 += ranks[0] == 1
            hits_4 += 1
            reciprocal += 1 / ranks[0]
        answered += bool(found) and found[0].similarity >= MIN_SIMILARITY
    refused = 0.0
    for question in QUESTIONS["off_topic"]:
        refused += not await search(session, question, mode=mode)
    n = len(cases)
    return Scores(
        hits_1 / n, hits_4 / n, reciprocal / n, answered / n, refused / len(QUESTIONS["off_topic"])
    )


async def main() -> None:
    print(
        f"{len(QUESTIONS['answerable'])} answerable and {len(QUESTIONS['off_topic'])} off-topic "
        f"questions, similarity cut-off {MIN_SIMILARITY}\n"
    )
    print(f"{'search':<9} {'hit@1':>6} {'hit@4':>6} {'MRR':>6} {'answered':>9} {'refused':>8}")
    async with SessionLocal() as session:
        for mode in ("vector", "keyword", "hybrid"):
            s = await evaluate(session, mode)
            print(
                f"{mode:<9} {s.hit_at_1:>6.0%} {s.hit_at_4:>6.0%} {s.mrr:>6.2f} "
                f"{s.answered:>9.0%} {s.off_topic_refused:>8.0%}"
            )


if __name__ == "__main__":
    asyncio.run(main())
