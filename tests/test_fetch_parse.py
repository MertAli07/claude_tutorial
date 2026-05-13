"""Smoke + edge-case tests for the fetch, parse, and normalize stages."""

from __future__ import annotations

import pytest

from src.ingest import (
    FetchError,
    NormalizedPage,
    ParseError,
    ParsedPage,
    fetch,
    normalize,
    parse,
)
from src.sources import DEFAULT_URLS


# ---------------------------------------------------------------------------
# fetch()
# ---------------------------------------------------------------------------


@pytest.mark.network
def test_fetch_returns_html_for_real_url() -> None:
    html = fetch(DEFAULT_URLS[0])
    assert isinstance(html, str)
    assert "<html" in html.lower()
    assert len(html) > 1000  # FastAPI pages are substantial


def test_fetch_invalid_host_raises_fetch_error() -> None:
    # `.invalid` is reserved by RFC 2606 — guaranteed not to resolve.
    with pytest.raises(FetchError):
        fetch("http://nonexistent-host.invalid/")


# ---------------------------------------------------------------------------
# parse()
# ---------------------------------------------------------------------------


def test_parse_minimal_html_extracts_sections(
    sample_html_minimal: str, sample_url: str
) -> None:
    page = parse(sample_html_minimal, sample_url)
    assert isinstance(page, ParsedPage)
    assert page.url == sample_url
    assert page.title == "First Steps"
    assert len(page.sections) >= 1
    headings = [h for h, _ in page.sections]
    assert "What is FastAPI" in headings


def test_parse_too_short_body_raises_parse_error(
    sample_html_too_short: str, sample_url: str
) -> None:
    with pytest.raises(ParseError) as excinfo:
        parse(sample_html_too_short, sample_url)
    assert "too short" in str(excinfo.value).lower()


def test_parse_no_article_raises_parse_error(
    sample_html_no_article: str, sample_url: str
) -> None:
    with pytest.raises(ParseError) as excinfo:
        parse(sample_html_no_article, sample_url)
    assert "article" in str(excinfo.value).lower() or "main" in str(excinfo.value).lower()


def test_parse_strips_noise(sample_html_noisy: str, sample_url: str) -> None:
    page = parse(sample_html_noisy, sample_url)
    blob = " ".join(body for _, body in page.sections)
    for sentinel in ("SECRET_NAV", "SECRET_SCRIPT", "SECRET_FOOTER"):
        assert sentinel not in blob, f"noise leaked into output: {sentinel!r}"


def test_parse_splits_on_h2_boundaries(
    sample_html_two_sections: str, sample_url: str
) -> None:
    page = parse(sample_html_two_sections, sample_url)
    headings = [h for h, _ in page.sections]
    assert "Path Parameters" in headings
    assert "Query Parameters" in headings
    # The two h2 bodies must be in separate sections.
    by_heading = dict(page.sections)
    assert "curly braces" in by_heading["Path Parameters"]
    assert "Query parameters" in by_heading["Query Parameters"]
    assert "Query parameters" not in by_heading["Path Parameters"]


@pytest.mark.network
def test_parse_live_url() -> None:
    """End-to-end: real fetch -> parse against a real FastAPI docs page."""
    url = DEFAULT_URLS[0]
    page = parse(fetch(url), url)
    assert page.url == url
    assert page.title  # FastAPI pages have an h1
    assert len(page.sections) >= 1
    first_heading, first_body = page.sections[0]
    assert first_heading.strip()
    assert first_body.strip()


# ---------------------------------------------------------------------------
# normalize()
# ---------------------------------------------------------------------------


def test_normalize_collapses_whitespace() -> None:
    page = ParsedPage(
        url="https://example.test/x",
        title="Title    With   Spaces",
        sections=[
            ("Heading\n\nWith\tWhitespace", "Body  with\n\nmultiple\twhitespace runs."),
        ],
    )
    out = normalize(page)
    assert isinstance(out, NormalizedPage)
    heading, body = out.sections[0]
    assert "  " not in heading
    assert "\n" not in heading
    assert "\t" not in heading
    assert "  " not in body
    assert "\n" not in body


def test_normalize_drops_empty_sections() -> None:
    page = ParsedPage(
        url="https://example.test/x",
        title="T",
        sections=[
            ("Real Heading", "Real body text."),
            ("Empty Section", "   \n\t  "),
            ("Whitespace Only", ""),
        ],
    )
    out = normalize(page)
    headings = [h for h, _ in out.sections]
    assert "Real Heading" in headings
    assert "Empty Section" not in headings
    assert "Whitespace Only" not in headings
    assert len(out.sections) == 1


def test_normalize_preserves_url_and_title() -> None:
    page = ParsedPage(
        url="https://example.test/x",
        title="Some Title",
        sections=[("H", "Body content.")],
    )
    out = normalize(page)
    assert out.url == page.url
    assert out.title == "Some Title"
