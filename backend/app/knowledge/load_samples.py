"""Load the store policy PDFs in samples/ into the database: `uv run python -m
app.knowledge.load_samples`. The server runs this on every start.

Safe to run again: a PDF that is already stored is skipped, so with nothing new it finishes in
about a second. A sample that was edited replaces its old version.
"""

import asyncio
import hashlib
from pathlib import Path

from sqlalchemy import delete, select

from app.database import SessionLocal
from app.knowledge.ingest import ingest
from app.models import Document, DocumentSource

SAMPLES = Path(__file__).parent / "samples"


async def load_samples() -> list[str]:
    """Returns the titles of the samples it stored, which is empty when all were there."""
    files = {
        hashlib.sha256(path.read_bytes()).hexdigest(): path
        for path in sorted(SAMPLES.glob("*.pdf"))
    }
    added = []
    async with SessionLocal() as session:
        # Old versions of edited samples go; uploaded documents are never touched here.
        await session.execute(
            delete(Document).where(
                Document.source == DocumentSource.SAMPLE, Document.sha256.not_in(files)
            )
        )
        stored = set(await session.scalars(select(Document.sha256)))
        for sha256, path in files.items():
            if sha256 not in stored:
                document, _ = await ingest(
                    session, path.read_bytes(), path.name, DocumentSource.SAMPLE
                )
                added.append(document.title)
        await session.commit()
    return added


if __name__ == "__main__":
    added = asyncio.run(load_samples())
    print(f"Loaded {len(added)} sample documents" + (f": {', '.join(added)}" if added else ""))
