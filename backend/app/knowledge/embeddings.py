"""Turns text into vectors with a small open model that runs inside the backend.

BGE-small makes 384-number vectors and needs no API key, so nothing a customer says leaves our
servers. Questions and passages are embedded slightly differently (BGE adds an instruction in
front of questions), which is why there are two functions.
"""

import os
from functools import lru_cache

import numpy as np
from fastapi.concurrency import run_in_threadpool

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384


@lru_cache(maxsize=1)
def model():
    """Load the model once per process. The Docker image has it on disk already; elsewhere the
    first call downloads it (about 70 MB)."""
    from fastembed import TextEmbedding

    # One thread keeps memory low on small servers; questions are short, so it's still fast.
    return TextEmbedding(MODEL_NAME, cache_dir=os.environ.get("FASTEMBED_CACHE_PATH"), threads=1)


def _passages(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in model().passage_embed(texts, batch_size=8)]


def _query(text: str) -> list[float]:
    vector: np.ndarray = next(iter(model().query_embed([text])))
    return vector.tolist()


async def embed_passages(texts: list[str]) -> list[list[float]]:
    """Vectors for document chunks. Runs in a worker thread, so the server keeps answering."""
    return await run_in_threadpool(_passages, texts)


async def embed_query(text: str) -> list[float]:
    """The vector for a customer's question."""
    return await run_in_threadpool(_query, text)


if __name__ == "__main__":
    # `python -m app.knowledge.embeddings` downloads the model; the Dockerfile runs this.
    print(f"{MODEL_NAME}: {len(_query('warm up'))} dimensions")
