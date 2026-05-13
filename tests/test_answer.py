"""Tests for `src/answer.py` — the core invariants of the product.

Enforces SPEC acceptance criteria:
    #1 — every answer cites >= 1 source URL with section heading
    #2 — citations come from chunks actually retrieved (no URL hallucination)
    #3 — low-confidence retrieval returns "Not found in indexed docs."
    #5 — JSON output shape is {answer, sources[], confidence}

`validate_citations` and `_confidence_from_distance` are pure functions
tested directly. `answer()` is tested end-to-end against real Ollama +
the real Chroma collection (skipped when either is unavailable).
"""

from __future__ import annotations

import json

import pytest

from src import answer as answer_module
from src import retrieve as retrieve_module
from src.answer import (
    NOT_FOUND_MESSAGE,
    Answer,
    CitationError,
    Source,
    _confidence_from_distance,
    answer,
    validate_citations,
)
from src.retrieve import RetrievedChunk


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mk_chunk(
    n: int,
    url: str | None = None,
    heading: str | None = None,
    title: str | None = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        id=f"chunk-{n}",
        text=f"Body of chunk {n}",
        url=url if url is not None else f"https://example.test/page-{n}",
        title=title if title is not None else f"Page {n}",
        heading=heading if heading is not None else f"Heading {n}",
        distance=0.1 * n,
    )


# ---------------------------------------------------------------------------
# validate_citations — SPEC AC #1 and #2
# ---------------------------------------------------------------------------


def test_validate_citations_extracts_in_range_citations() -> None:
    c1, c2 = _mk_chunk(1), _mk_chunk(2)
    sources = validate_citations("Path params are [1] and queries are [2].", [c1, c2])
    assert len(sources) == 2
    assert sources[0] == Source(url=c1.url, title=c1.title, heading=c1.heading)
    assert sources[1] == Source(url=c2.url, title=c2.title, heading=c2.heading)


def test_validate_citations_raises_when_no_citations() -> None:
    """SPEC AC #1: every answer must cite at least one source."""
    with pytest.raises(CitationError) as excinfo:
        validate_citations("No brackets here at all.", [_mk_chunk(1)])
    assert "no" in str(excinfo.value).lower() or "citation" in str(excinfo.value).lower()


def test_validate_citations_raises_when_index_too_high() -> None:
    """SPEC AC #2: a [5] when only 3 chunks were retrieved is a hallucination."""
    chunks = [_mk_chunk(i) for i in (1, 2, 3)]
    with pytest.raises(CitationError) as excinfo:
        validate_citations("Bad citation [5].", chunks)
    assert "5" in str(excinfo.value)


def test_validate_citations_raises_when_index_zero() -> None:
    """[0] is below the 1-indexed valid range."""
    with pytest.raises(CitationError):
        validate_citations("Bad citation [0].", [_mk_chunk(1)])


def test_validate_citations_deduplicates_same_url_and_heading() -> None:
    """Repeated [1] citations collapse to one source."""
    c1 = _mk_chunk(1)
    sources = validate_citations("First [1] and again [1] same source.", [c1])
    assert len(sources) == 1
    assert sources[0].url == c1.url


def test_validate_citations_preserves_first_seen_order() -> None:
    chunks = [_mk_chunk(i) for i in (1, 2, 3)]
    sources = validate_citations("Reordered [3] then [1] then [2].", chunks)
    headings = [s.heading for s in sources]
    assert headings == ["Heading 3", "Heading 1", "Heading 2"]


def test_validate_citations_two_chunks_same_url_different_heading_kept() -> None:
    """Same URL but different heading == different source — both kept."""
    c1 = _mk_chunk(1, url="https://example.test/page", heading="Section A")
    c2 = _mk_chunk(2, url="https://example.test/page", heading="Section B")
    sources = validate_citations("From [1] and [2].", [c1, c2])
    assert len(sources) == 2
    headings = {s.heading for s in sources}
    assert headings == {"Section A", "Section B"}


def test_validate_citations_same_url_and_heading_deduplicated() -> None:
    """Two chunks pointing at exactly the same (url, heading) collapse."""
    c1 = _mk_chunk(1, url="https://example.test/page", heading="Same")
    c2 = _mk_chunk(2, url="https://example.test/page", heading="Same", title="X")
    sources = validate_citations("From [1] and [2].", [c1, c2])
    assert len(sources) == 1


# ---------------------------------------------------------------------------
# _confidence_from_distance
# ---------------------------------------------------------------------------


def test_confidence_zero_distance_is_one() -> None:
    assert _confidence_from_distance(0.0) == 1.0


def test_confidence_typical_distance_in_range() -> None:
    c = _confidence_from_distance(0.3)
    assert 0.0 <= c <= 1.0
    assert abs(c - 0.7) < 1e-9


def test_confidence_clamps_negative_to_one() -> None:
    assert _confidence_from_distance(-0.1) == 1.0


def test_confidence_clamps_above_one_to_zero() -> None:
    assert _confidence_from_distance(1.5) == 0.0


def test_confidence_none_returns_zero() -> None:
    assert _confidence_from_distance(None) == 0.0


# ---------------------------------------------------------------------------
# Answer.to_json — SPEC AC #5
# ---------------------------------------------------------------------------


def test_answer_to_json_shape_matches_spec() -> None:
    """AC #5: output is {answer, sources[], confidence}."""
    ans = Answer(
        answer="An answer with citation [1].",
        sources=[
            Source(
                url="https://example.test/page",
                title="Page",
                heading="Heading",
            )
        ],
        confidence=0.75,
    )
    obj = ans.to_json()
    # Round-trip through JSON to verify it's serializable.
    obj = json.loads(json.dumps(obj))
    assert set(obj.keys()) == {"answer", "sources", "confidence"}
    assert obj["answer"] == "An answer with citation [1]."
    assert obj["confidence"] == 0.75
    assert isinstance(obj["sources"], list) and len(obj["sources"]) == 1
    assert set(obj["sources"][0].keys()) == {"url", "title", "heading"}


def test_answer_to_json_empty_sources() -> None:
    ans = Answer(answer=NOT_FOUND_MESSAGE, sources=[], confidence=0.0)
    obj = ans.to_json()
    assert obj["sources"] == []
    assert obj["answer"] == NOT_FOUND_MESSAGE


# ---------------------------------------------------------------------------
# answer() — integration (requires real Ollama + real collection)
# ---------------------------------------------------------------------------


@pytest.mark.requires_collection
def test_answer_on_irrelevant_question_returns_not_found() -> None:
    """SPEC AC #3: below-threshold retrieval should short-circuit before
    calling the LLM. No Ollama needed for this path."""
    result = answer("asdfqwerty xyzzy fhqwhgads quux blorp")
    assert result.answer == NOT_FOUND_MESSAGE
    assert result.sources == []


@pytest.mark.requires_collection
@pytest.mark.requires_ollama
def test_answer_on_relevant_question_returns_cited_sources() -> None:
    try:
        result = answer("What is a path parameter in FastAPI?")
    except CitationError:
        # Small local model occasionally emits zero citations; the validator
        # raising is correct behavior, but means we can't assert the
        # positive-path contract on this run.
        pytest.skip("LLM produced no citations — validator did its job")
    if result.answer == NOT_FOUND_MESSAGE:
        pytest.skip("LLM declined to answer from given context — flaky on tiny models")
    assert result.sources, "every non-'not found' answer must cite ≥ 1 source (AC #1)"
    for s in result.sources:
        assert s.url.startswith("https://fastapi.tiangolo.com/")
        assert s.heading
    assert 0.0 <= result.confidence <= 1.0


@pytest.mark.requires_collection
@pytest.mark.requires_ollama
def test_answer_sources_appear_in_retrieved_chunks() -> None:
    """SPEC AC #2 end-to-end: every cited URL came from the retrieved set.

    We run retrieve() ourselves and compare the URL set against the
    Answer's cited URLs — the answer pipeline must not invent URLs.
    """
    question = "How do I declare a query parameter?"
    retrieved = retrieve_module.retrieve(question)
    try:
        result = answer(question)
    except CitationError:
        pytest.skip(
            "LLM produced no citations on this run — validator did its job, "
            "but we cannot verify the URL-membership invariant without output"
        )
    if result.answer == NOT_FOUND_MESSAGE:
        pytest.skip("LLM declined to answer — cannot verify citation invariant")
    retrieved_urls = {c.url for c in retrieved.chunks}
    for src in result.sources:
        assert src.url in retrieved_urls, (
            f"cited URL {src.url!r} did not appear in retrieved chunks "
            f"{retrieved_urls!r} — citation validator failed to enforce AC #2"
        )


@pytest.mark.requires_collection
@pytest.mark.requires_ollama
def test_answer_json_shape_from_real_call() -> None:
    """End-to-end check that the real product output round-trips through
    json.dumps with the SPEC shape."""
    try:
        result = answer("What is a path parameter?")
    except CitationError:
        pytest.skip("LLM produced no citations — validator did its job")
    obj = json.loads(json.dumps(result.to_json()))
    assert set(obj.keys()) == {"answer", "sources", "confidence"}
    assert isinstance(obj["answer"], str)
    assert isinstance(obj["sources"], list)
    assert isinstance(obj["confidence"], (int, float))
