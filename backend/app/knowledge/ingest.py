"""Turn a PDF into searchable passages: read the text page by page, cut it into overlapping
passages of about 60 words, embed each one and store it.

Passages never cross a page, so every answer can say which page it came from.
"""

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.knowledge.embeddings import embed_passages
from app.models import Document, DocumentChunk, DocumentSource

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 40
CHUNK_WORDS = 60
OVERLAP_WORDS = 15


class IngestError(Exception):
    """The file can't be used. The message is safe to show to the person who uploaded it."""


@dataclass
class Passage:
    page: int  # counted from 1, as people read them
    text: str


def read_pdf(data: bytes) -> tuple[str | None, list[str]]:
    """The PDF's own title, if it has one, and the text of each page."""
    if len(data) > MAX_BYTES:
        raise IngestError(f"The file is over {MAX_BYTES // (1024 * 1024)} MB.")
    if not data.startswith(b"%PDF"):
        raise IngestError("That file isn't a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > MAX_PAGES:
            raise IngestError(f"The PDF has more than {MAX_PAGES} pages.")
        pages = [page.extract_text() or "" for page in reader.pages]
        title = reader.metadata.title if reader.metadata else None
    except PdfReadError as error:
        raise IngestError("The PDF couldn't be read. It may be damaged.") from error
    if not any(page.strip() for page in pages):
        raise IngestError(
            "The PDF has no text the assistant can read. Scanned pages need OCR first."
        )
    return (title.strip() if title and title.strip() else None), pages


def split_pages(pages: list[str]) -> list[Passage]:
    """Overlapping passages of about CHUNK_WORDS words. The overlap keeps a sentence that
    falls on a boundary whole in at least one passage."""
    passages = []
    step = CHUNK_WORDS - OVERLAP_WORDS
    for number, text in enumerate(pages, start=1):
        words = re.sub(r"\s+", " ", text).split()
        start = 0
        while start < len(words):
            passages.append(Passage(number, " ".join(words[start : start + CHUNK_WORDS])))
            if start + CHUNK_WORDS >= len(words):
                break
            start += step
    return passages


def title_from_filename(filename: str) -> str:
    stem = Path(filename).stem.replace("-", " ").replace("_", " ").strip()
    return stem[:1].upper() + stem[1:] if stem else "Untitled document"


async def ingest(
    session: AsyncSession,
    data: bytes,
    filename: str,
    source: DocumentSource,
) -> tuple[Document, bool]:
    """Store a PDF and its passages. Returns the document and whether it is new: the same
    file a second time returns the copy already stored."""
    sha256 = hashlib.sha256(data).hexdigest()
    existing = await session.scalar(select(Document).where(Document.sha256 == sha256))
    if existing is not None:
        return existing, False

    pdf_title, pages = read_pdf(data)
    title = (pdf_title or title_from_filename(filename))[:200]
    passages = split_pages(pages)
    # The title goes in front of each passage for the embedding only, so a passage about
    # "the window" still knows it belongs to the returns policy.
    vectors = await embed_passages([f"{title}. {passage.text}" for passage in passages])

    document = Document(
        title=title, filename=filename[:255], sha256=sha256, pages=len(pages), source=source
    )
    document.chunks = [
        DocumentChunk(position=index, page=passage.page, text=passage.text, embedding=vector)
        for index, (passage, vector) in enumerate(zip(passages, vectors, strict=True))
    ]
    session.add(document)
    await session.flush()
    return document, True
