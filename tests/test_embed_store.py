"""Tests for the embed and store stages.

`embed` is exercised against the real sentence-transformers model. The
model is lazy-loaded on first use and cached in `ingest._model`, so the
cost is paid once per process.

`store` is tested for input-validation (the length-mismatch guard) only —
we deliberately do NOT call `store(rebuild=True)` against the real
collection because that would wipe the user's index. The "collection holds
documents" test reads the existing collection but does not mutate it.
"""

from __future__ import annotations

import math

import pytest

from src import ingest
from src.ingest import Chunk, IngestError, embed, store


# ---------------------------------------------------------------------------
# embed()
# ---------------------------------------------------------------------------


def test_embed_returns_unit_normalized_vectors() -> None:
    vectors = embed(["alpha", "beta", "gamma"])
    assert len(vectors) == 3
    for v in vectors:
        norm = math.sqrt(sum(x * x for x in v))
        assert abs(norm - 1.0) < 1e-3, f"vector not unit-normalized: ||v||={norm}"


def test_embed_consistent_dimensions() -> None:
    vectors = embed(["short", "a somewhat longer string used as input"])
    dims = {len(v) for v in vectors}
    assert len(dims) == 1, f"inconsistent vector dimensions: {dims}"
    # all-MiniLM-L6-v2 produces 384-dim embeddings.
    assert dims.pop() == 384


def test_embed_empty_input_returns_empty_list() -> None:
    assert embed([]) == []


def test_embed_is_deterministic_same_session() -> None:
    """Same input on the same model should yield identical vectors."""
    first = embed(["FastAPI is great"])
    second = embed(["FastAPI is great"])
    assert len(first) == len(second) == 1
    # Floating-point equality is fine here — the model is deterministic
    # within a single process.
    for a, b in zip(first[0], second[0]):
        assert abs(a - b) < 1e-6


def test_embed_returns_floats() -> None:
    vectors = embed(["a"])
    for x in vectors[0]:
        assert isinstance(x, float)


# ---------------------------------------------------------------------------
# store() — input validation only (no real Chroma writes)
# ---------------------------------------------------------------------------


def test_store_count_mismatch_raises() -> None:
    """If chunk/embedding counts diverge, store must fail loudly before
    touching Chroma — otherwise the index would be inconsistent."""
    one_chunk = [
        Chunk(
            id="x#0",
            text="text",
            url="https://example.test/x",
            title="X",
            heading="H",
        )
    ]
    two_vectors = [[0.0] * 384, [0.0] * 384]
    with pytest.raises(IngestError) as excinfo:
        store(one_chunk, two_vectors, rebuild=False)
    assert "mismatch" in str(excinfo.value).lower()


# ---------------------------------------------------------------------------
# Collection presence (AC #4 reproducibility check)
# ---------------------------------------------------------------------------


@pytest.mark.requires_collection
def test_collection_holds_documents() -> None:
    """After `python -m src.cli ingest`, the collection should be populated."""
    import chromadb

    client = chromadb.PersistentClient(path=ingest.CHROMA_PATH)
    collection = client.get_collection(ingest.COLLECTION_NAME)
    assert collection.count() > 0, (
        "ingested collection is empty — try `python -m src.cli ingest`"
    )


@pytest.mark.requires_collection
def test_collection_metadata_records_embedding_model() -> None:
    """The collection metadata must record which embedding model produced
    its vectors so a future model change is detectable."""
    import chromadb

    client = chromadb.PersistentClient(path=ingest.CHROMA_PATH)
    collection = client.get_collection(ingest.COLLECTION_NAME)
    metadata = collection.metadata or {}
    assert metadata.get("embedding_model") == ingest.EMBEDDING_MODEL
