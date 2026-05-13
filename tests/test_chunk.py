"""Smoke + edge-case tests for the chunk stage.

`chunk()` takes a NormalizedPage and produces a list of Chunks whose text
is prefixed with title/heading breadcrumbs and capped at MAX_CHUNK_CHARS.
Chunk IDs are deterministic so re-ingest produces the same identifiers.
"""

from __future__ import annotations

from src.ingest import MAX_CHUNK_CHARS, Chunk, NormalizedPage, chunk


def test_chunk_produces_chunks_with_required_metadata(
    sample_normalized_page: NormalizedPage,
) -> None:
    chunks = chunk(sample_normalized_page)
    assert chunks, "expected non-empty chunk list"
    for c in chunks:
        assert isinstance(c, Chunk)
        assert c.id, "chunk id must be non-empty"
        assert c.url == sample_normalized_page.url
        assert c.title == sample_normalized_page.title
        assert c.heading, "chunk heading must be non-empty"
        assert isinstance(c.text, str) and c.text


def test_chunk_respects_max_chars(sample_normalized_page: NormalizedPage) -> None:
    chunks = chunk(sample_normalized_page)
    for c in chunks:
        assert len(c.text) <= MAX_CHUNK_CHARS, (
            f"chunk {c.id!r} is {len(c.text)} chars, exceeds cap of {MAX_CHUNK_CHARS}"
        )


def test_chunk_text_prefixed_with_title_heading(
    sample_normalized_page: NormalizedPage,
) -> None:
    chunks = chunk(sample_normalized_page)
    for c in chunks:
        expected_prefix = f"{c.title} — {c.heading}\n\n"
        assert c.text.startswith(expected_prefix), (
            f"chunk text must start with breadcrumb prefix; got {c.text[:80]!r}"
        )


def test_chunk_ids_are_deterministic(
    sample_normalized_page: NormalizedPage,
) -> None:
    first = chunk(sample_normalized_page)
    second = chunk(sample_normalized_page)
    assert [c.id for c in first] == [c.id for c in second]


def test_chunk_ids_are_unique(sample_normalized_page: NormalizedPage) -> None:
    chunks = chunk(sample_normalized_page)
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids)), "chunk IDs must be distinct within a page"


def test_chunk_ids_disambiguate_same_heading() -> None:
    """Two sections with identical heading text must produce distinct IDs."""
    page = NormalizedPage(
        url="https://example.test/dup",
        title="Dup",
        sections=[
            ("Same Heading", "First body."),
            ("Same Heading", "Second body."),
        ],
    )
    chunks = chunk(page)
    assert len(chunks) == 2
    assert chunks[0].id != chunks[1].id


def test_chunk_empty_page_returns_empty_list() -> None:
    page = NormalizedPage(
        url="https://example.test/empty",
        title="Empty",
        sections=[],
    )
    assert chunk(page) == []


def test_chunk_splits_long_sections() -> None:
    """A section much longer than MAX_CHUNK_CHARS produces multiple chunks."""
    # Generate ~3000 chars of sentence-shaped text so the sentence splitter
    # has natural boundaries to use.
    sentence = "FastAPI is a modern, fast web framework for building APIs. "
    body = sentence * 60  # ~3540 chars
    page = NormalizedPage(
        url="https://example.test/long",
        title="Long",
        sections=[("Long Section", body)],
    )
    chunks = chunk(page)
    assert len(chunks) >= 4
    for c in chunks:
        assert len(c.text) <= MAX_CHUNK_CHARS
    # Reassembled chunk bodies (minus prefix) should cover most of the input.
    prefix = f"Long — Long Section\n\n"
    rejoined = " ".join(c.text[len(prefix):] for c in chunks)
    assert "FastAPI is a modern" in rejoined


def test_chunk_id_contains_url_and_section_index(
    sample_normalized_page: NormalizedPage,
) -> None:
    """ID scheme is `{url}#s{section_idx}-{slug}#{piece_idx}`."""
    chunks = chunk(sample_normalized_page)
    for c in chunks:
        assert c.id.startswith(sample_normalized_page.url + "#s")
        assert "#" in c.id[len(sample_normalized_page.url) + 1:]
