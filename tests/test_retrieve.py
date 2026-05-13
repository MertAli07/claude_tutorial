"""Tests for the retrieval stage and the confidence-distance gate."""

from __future__ import annotations

import pytest

from src import ingest, retrieve
from src.retrieve import (
    CONFIDENCE_DISTANCE_THRESHOLD,
    CollectionMissingError,
    RetrievalResult,
    RetrievedChunk,
    get_collection,
)


# ---------------------------------------------------------------------------
# get_collection() error path — no live collection needed
# ---------------------------------------------------------------------------


def test_get_collection_missing_raises_actionable_error(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the collection doesn't exist, the error message should tell the
    user how to fix it (run ingest)."""
    monkeypatch.setattr(ingest, "CHROMA_PATH", str(tmp_path))
    with pytest.raises(CollectionMissingError) as excinfo:
        get_collection()
    msg = str(excinfo.value).lower()
    assert "ingest" in msg
    assert ingest.COLLECTION_NAME in str(excinfo.value)


# ---------------------------------------------------------------------------
# Live retrieval (requires the ingested collection)
# ---------------------------------------------------------------------------


@pytest.mark.requires_collection
def test_get_collection_returns_named_collection() -> None:
    collection = get_collection()
    assert collection.name == ingest.COLLECTION_NAME


@pytest.mark.requires_collection
def test_retrieve_returns_chunks_for_relevant_question() -> None:
    result = retrieve.retrieve("What is a path parameter in FastAPI?")
    assert isinstance(result, RetrievalResult)
    assert result.chunks, "expected non-empty chunk list for a relevant question"
    assert isinstance(result.top_distance, float)


@pytest.mark.requires_collection
def test_retrieve_confidence_gate_passes_on_relevant_query() -> None:
    """A FastAPI-shaped question against the FastAPI corpus should clear
    the confidence gate."""
    result = retrieve.retrieve("How do I declare a path parameter in FastAPI?")
    assert result.top_distance is not None
    assert result.top_distance < CONFIDENCE_DISTANCE_THRESHOLD
    assert result.confident is True


@pytest.mark.requires_collection
def test_retrieve_confidence_gate_blocks_on_irrelevant_query() -> None:
    """A nonsense query should produce a top-distance above the threshold,
    flipping `confident` to False so the LLM is never called."""
    result = retrieve.retrieve("asdfqwerty xyzzy fhqwhgads quux blorp")
    assert result.top_distance is not None
    assert result.top_distance >= CONFIDENCE_DISTANCE_THRESHOLD
    assert result.confident is False


@pytest.mark.requires_collection
def test_retrieve_respects_k_parameter() -> None:
    result = retrieve.retrieve("path parameter", k=2)
    assert len(result.chunks) <= 2


@pytest.mark.requires_collection
def test_retrieve_chunk_has_required_fields() -> None:
    result = retrieve.retrieve("query parameter")
    for c in result.chunks:
        assert isinstance(c, RetrievedChunk)
        assert c.id
        assert c.text
        assert c.url.startswith("https://fastapi.tiangolo.com/")
        assert c.title
        assert c.heading
        assert isinstance(c.distance, float)


@pytest.mark.requires_collection
def test_retrieve_orders_by_ascending_distance() -> None:
    """Cosine distance should be non-decreasing across the returned list."""
    result = retrieve.retrieve("dependency injection", k=4)
    distances = [c.distance for c in result.chunks]
    assert distances == sorted(distances), (
        f"expected ascending distances, got {distances}"
    )
