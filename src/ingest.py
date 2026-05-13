"""FastAPI Docs Copilot — ingestion pipeline.

Stages:
    fetch  -> parse  -> normalize  -> chunk  -> embed  -> store

Each stage is a pure function with explicit inputs and outputs. The
orchestrator `run_ingest` ties them together. The collection name encodes
the embedding model slug so that swapping models forces a fresh collection
rather than mixing vector dimensions.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import chromadb
import httpx
from bs4 import BeautifulSoup, Tag

from src.sources import DEFAULT_URLS

logger = logging.getLogger(__name__)


EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION_NAME: str = "fastapi-docs-all-MiniLM-L6-v2"
CHROMA_PATH: str = "data/chroma"
MIN_BODY_CHARS: int = 200
MAX_CHUNK_CHARS: int = 800
HTTP_TIMEOUT_S: float = 30.0
USER_AGENT: str = "fastapi-docs-copilot/0.1 (+local-dev)"


class IngestError(Exception):
    """Base class for ingestion-stage failures."""


class FetchError(IngestError):
    """HTTP fetch failed for a URL."""


class ParseError(IngestError):
    """Parsed page did not meet structural requirements."""


@dataclass(frozen=True)
class ParsedPage:
    url: str
    title: str
    sections: list[tuple[str, str]]


@dataclass(frozen=True)
class NormalizedPage:
    url: str
    title: str
    sections: list[tuple[str, str]]


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    url: str
    title: str
    heading: str


@dataclass(frozen=True)
class IngestStats:
    pages: int
    chunks: int
    count_in_collection: int


_model = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        logger.info("loading embedding model: %s", EMBEDDING_MODEL)
        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def fetch(url: str) -> str:
    """GET `url` and return the HTML body. Raises FetchError on failure."""
    try:
        response = httpx.get(
            url,
            timeout=HTTP_TIMEOUT_S,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise FetchError(f"fetch failed for {url}: {exc}") from exc
    return response.text


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def _extract_article(soup: BeautifulSoup) -> Tag:
    article = soup.find("article")
    if isinstance(article, Tag):
        return article
    main = soup.find("main")
    if isinstance(main, Tag):
        return main
    raise ParseError("no <article> or <main> element found")


def _strip_noise(article: Tag) -> None:
    for selector in ("nav", "script", "style", "form", "footer"):
        for node in article.find_all(selector):
            node.decompose()
    for node in article.select("a.headerlink, .md-source-file, .md-content__button"):
        node.decompose()


_HEADING_TAGS = {"h2", "h3"}
_BLOCK_TAGS = {"p", "ul", "ol", "pre", "blockquote", "table", "dl"}


def parse(html: str, url: str) -> ParsedPage:
    """Extract title + (heading, body) sections from a docs HTML page.

    Walks block-level elements in document order, splitting on h2/h3
    boundaries. Nested blocks (e.g. <p> inside <blockquote>) are skipped
    so their text isn't counted twice.

    Raises ParseError if the combined body text is shorter than
    MIN_BODY_CHARS — short pages indicate a parser mismatch and would
    pollute retrieval, so we fail loudly per SKILL.md.
    """
    soup = BeautifulSoup(html, "html.parser")
    article = _extract_article(soup)
    _strip_noise(article)

    h1 = article.find("h1")
    title = h1.get_text(" ", strip=True) if isinstance(h1, Tag) else url

    sections: list[tuple[str, str]] = []
    current_heading = title
    buffer: list[str] = []
    collected: list[Tag] = []

    for elem in article.find_all(list(_HEADING_TAGS | _BLOCK_TAGS)):
        # Skip if this element is inside an already-collected block — e.g.
        # a <p> that lives inside a <blockquote> we already consumed.
        if any(ancestor in collected for ancestor in elem.parents):
            continue
        collected.append(elem)

        if elem.name in _HEADING_TAGS:
            body = " ".join(buffer).strip()
            if body:
                sections.append((current_heading, body))
            current_heading = elem.get_text(" ", strip=True) or current_heading
            buffer = []
        else:
            text = elem.get_text(" ", strip=True)
            if text:
                buffer.append(text)

    body = " ".join(buffer).strip()
    if body:
        sections.append((current_heading, body))

    total_chars = sum(len(text) for _, text in sections)
    if total_chars < MIN_BODY_CHARS:
        raise ParseError(
            f"body too short: {url} ({total_chars} chars, need >= {MIN_BODY_CHARS})"
        )

    return ParsedPage(url=url, title=title, sections=sections)


_WS_RE = re.compile(r"\s+")


def normalize(page: ParsedPage) -> NormalizedPage:
    """Collapse whitespace per section and drop empty sections."""
    cleaned: list[tuple[str, str]] = []
    for heading, body in page.sections:
        h = _WS_RE.sub(" ", heading).strip()
        b = _WS_RE.sub(" ", body).strip()
        if b:
            cleaned.append((h, b))
    return NormalizedPage(url=page.url, title=page.title, sections=cleaned)


def _split_to_cap(body: str, cap: int) -> list[str]:
    if len(body) <= cap:
        return [body]
    pieces: list[str] = []
    sentences = re.split(r"(?<=[.!?])\s+", body)
    current = ""
    for s in sentences:
        if not current:
            current = s
            continue
        if len(current) + 1 + len(s) <= cap:
            current = f"{current} {s}"
        else:
            pieces.append(current)
            current = s
    if current:
        pieces.append(current)
    # Final safety: hard-split any piece still over the cap.
    out: list[str] = []
    for p in pieces:
        if len(p) <= cap:
            out.append(p)
        else:
            for i in range(0, len(p), cap):
                out.append(p[i : i + cap])
    return out


def chunk(page: NormalizedPage) -> list[Chunk]:
    """Split a normalized page into Chunks, capped at MAX_CHUNK_CHARS.

    Each chunk is prefixed with `"{title} — {heading}\\n\\n"` so the
    embedding carries breadcrumb context and the LLM can cite the heading.
    Chunk IDs are deterministic so re-ingest with the same URLs produces
    the same IDs.
    """
    chunks: list[Chunk] = []
    for section_idx, (heading, body) in enumerate(page.sections):
        slug = _slugify(heading)
        prefix = f"{page.title} — {heading}\n\n"
        body_cap = MAX_CHUNK_CHARS - len(prefix)
        if body_cap < 100:
            body_cap = max(100, MAX_CHUNK_CHARS // 2)
        for i, piece in enumerate(_split_to_cap(body, body_cap)):
            chunks.append(
                Chunk(
                    # section_idx is in the ID so two sections with the
                    # same heading text don't collide.
                    id=f"{page.url}#s{section_idx}-{slug}#{i}",
                    text=f"{prefix}{piece}",
                    url=page.url,
                    title=page.title,
                    heading=heading,
                )
            )
    return chunks


def embed(texts: list[str]) -> list[list[float]]:
    """Encode texts to unit-norm embeddings using the locked model."""
    if not texts:
        return []
    model = _get_model()
    vectors = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [list(map(float, v)) for v in vectors]


def store(
    chunks: list[Chunk],
    embeddings: list[list[float]],
    *,
    rebuild: bool,
) -> int:
    """Write chunks + embeddings to the persistent Chroma collection.

    When `rebuild` is True, the existing collection is dropped first so
    re-ingest produces a clean index with no stale documents.
    """
    if len(chunks) != len(embeddings):
        raise IngestError(
            f"chunk/embedding length mismatch: {len(chunks)} vs {len(embeddings)}"
        )

    client = chromadb.PersistentClient(path=CHROMA_PATH)

    if rebuild:
        existing = {c.name for c in client.list_collections()}
        if COLLECTION_NAME in existing:
            client.delete_collection(COLLECTION_NAME)
            logger.info("dropped existing collection: %s", COLLECTION_NAME)

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "embedding_model": EMBEDDING_MODEL},
    )

    collection.add(
        ids=[c.id for c in chunks],
        documents=[c.text for c in chunks],
        embeddings=embeddings,
        metadatas=[
            {"url": c.url, "title": c.title, "heading": c.heading} for c in chunks
        ],
    )

    return collection.count()


def run_ingest(
    urls: list[str] | None = None,
    *,
    rebuild: bool = True,
) -> IngestStats:
    """Drive the full pipeline end-to-end. Returns counts for verification.

    Any URL that fails fetch/parse aborts the whole run — partial indexes
    are worse than no index because they fool retrieval into looking
    confident.
    """
    target_urls = urls if urls is not None else DEFAULT_URLS

    all_chunks: list[Chunk] = []
    for url in target_urls:
        logger.info("fetching %s", url)
        html = fetch(url)
        parsed = parse(html, url)
        normalized = normalize(parsed)
        page_chunks = chunk(normalized)
        logger.info(
            "  parsed: %d sections, %d chunks", len(normalized.sections), len(page_chunks)
        )
        all_chunks.extend(page_chunks)

    logger.info("embedding %d chunks", len(all_chunks))
    vectors = embed([c.text for c in all_chunks])

    logger.info("storing into collection %s (rebuild=%s)", COLLECTION_NAME, rebuild)
    count = store(all_chunks, vectors, rebuild=rebuild)

    return IngestStats(
        pages=len(target_urls),
        chunks=len(all_chunks),
        count_in_collection=count,
    )
