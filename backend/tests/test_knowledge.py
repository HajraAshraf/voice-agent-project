from sqlalchemy import func, select

from app.database import SessionLocal
from app.knowledge.ingest import (
    CHUNK_WORDS,
    MAX_BYTES,
    MAX_PAGES,
    IngestError,
    ingest,
    read_pdf,
    split_pages,
    title_from_filename,
)
from app.knowledge.load_samples import load_samples
from app.knowledge.search import search
from app.models import Document, DocumentChunk, DocumentSource
from tests.pdfs import make_pdf


def words(count: int, start: int = 0) -> str:
    return " ".join(f"w{number}" for number in range(start, start + count))


def test_passages_overlap_and_keep_their_page():
    passages = split_pages([words(130), words(10, start=500)])

    assert [passage.page for passage in passages] == [1, 1, 1, 2]
    assert all(len(passage.text.split()) <= CHUNK_WORDS for passage in passages)
    # Each passage starts inside the one before it, so no sentence is cut off from both.
    first, second = passages[0].text.split(), passages[1].text.split()
    assert second[0] in first
    assert passages[-1].text == words(10, start=500)


def test_a_blank_page_makes_no_passages():
    assert [passage.page for passage in split_pages(["", "  ", "hello there"])] == [3]


def test_titles_come_from_the_pdf_or_else_the_filename():
    assert read_pdf(make_pdf("Some text", title="Gift card terms"))[0] == "Gift card terms"
    assert read_pdf(make_pdf("Some text"))[0] is None
    assert title_from_filename("gift-card_terms.pdf") == "Gift card terms"


async def test_files_that_cannot_be_used_are_refused():
    cases = {
        "isn't a PDF": b"just some text",
        "over 5 MB": b"%PDF" + b"0" * MAX_BYTES,
        "no text": make_pdf("", ""),
        f"more than {MAX_PAGES} pages": make_pdf(*["page"] * (MAX_PAGES + 1)),
    }
    for reason, data in cases.items():
        try:
            read_pdf(data)
        except IngestError as error:
            assert reason in str(error)
        else:
            raise AssertionError(f"accepted a file that {reason}")


async def test_the_same_file_twice_is_stored_once():
    data = make_pdf("Gift cards never expire and can be used on any order.", title="Gift cards")
    async with SessionLocal() as session:
        first, new_first = await ingest(session, data, "gift.pdf", DocumentSource.UPLOAD)
        second, new_second = await ingest(session, data, "copy.pdf", DocumentSource.UPLOAD)
        count = await session.scalar(
            select(func.count()).select_from(Document).where(Document.sha256 == first.sha256)
        )
        await session.rollback()

    assert (new_first, new_second) == (True, False)
    assert first.id == second.id
    assert count == 1


async def test_samples_load_once(policies):
    assert await load_samples() == []
    async with SessionLocal() as session:
        titles = set(
            await session.scalars(
                select(Document.title).where(Document.source == DocumentSource.SAMPLE)
            )
        )
        chunks = await session.scalar(select(func.count()).select_from(DocumentChunk))
    assert titles == {
        "Returns and refunds policy",
        "Shipping and delivery policy",
        "Warranty and repairs policy",
        "Payments and cancellations policy",
    }
    assert chunks and chunks > 10


async def test_search_names_the_page(policies):
    async with SessionLocal() as session:
        found = await search(session, "How many days do I have to return a laptop?")

    assert found[0].source == "Returns and refunds policy, page 1"
    assert "10 days" in found[0].text


async def test_unrelated_questions_find_nothing(policies):
    async with SessionLocal() as session:
        assert await search(session, "Who won the cricket match yesterday?") == []
