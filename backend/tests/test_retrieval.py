"""Search quality on the eval questions, so a change that makes answers worse fails the build.
The same numbers, with vector and keyword search for comparison: python -m app.knowledge.evaluate
"""

from app.database import SessionLocal
from app.knowledge.evaluate import evaluate


async def test_hybrid_search_finds_the_right_page(policies):
    async with SessionLocal() as session:
        scores = await evaluate(session, "hybrid")

    assert scores.hit_at_4 >= 0.9
    assert scores.hit_at_1 >= 0.8
    assert scores.off_topic_refused == 1.0
