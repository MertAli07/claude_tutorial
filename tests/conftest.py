"""Shared fixtures and skip predicates for the test suite.

The product is built around two real services — a persistent Chroma
collection on disk and a local Ollama HTTP server. Tests hit those services
for real and skip with a clear reason when one is missing, so the suite is
runnable on a developer machine without flapping in CI.
"""

from __future__ import annotations

import httpx
import pytest

from src import ingest


# ---------------------------------------------------------------------------
# Marker registration
# ---------------------------------------------------------------------------


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "network: test reaches the public internet (live FastAPI docs fetch).",
    )
    config.addinivalue_line(
        "markers",
        "requires_ollama: test needs a running Ollama server on localhost:11434.",
    )
    config.addinivalue_line(
        "markers",
        "requires_collection: test needs the ingested Chroma collection on disk.",
    )


# ---------------------------------------------------------------------------
# Service-availability predicates
# ---------------------------------------------------------------------------


def _ollama_up() -> bool:
    try:
        r = httpx.get("http://localhost:11434/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


def _collection_exists() -> bool:
    try:
        import chromadb

        client = chromadb.PersistentClient(path=ingest.CHROMA_PATH)
        names = {c.name for c in client.list_collections()}
        return ingest.COLLECTION_NAME in names
    except Exception:
        return False


def _network_up() -> bool:
    try:
        r = httpx.get("https://fastapi.tiangolo.com/", timeout=3.0)
        return r.status_code < 500
    except Exception:
        return False


@pytest.fixture(scope="session")
def ollama_up() -> bool:
    return _ollama_up()


@pytest.fixture(scope="session")
def collection_exists() -> bool:
    return _collection_exists()


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Apply skip markers based on real-service availability.

    Each marker becomes a hard skip with an actionable reason instead of a
    failure, so devs running without (e.g.) Ollama still get useful signal
    from the rest of the suite.
    """
    skip_ollama = pytest.mark.skip(
        reason="Ollama not reachable at localhost:11434 — start it with `ollama serve`."
    )
    skip_collection = pytest.mark.skip(
        reason=(
            f"Chroma collection '{ingest.COLLECTION_NAME}' not found at "
            f"'{ingest.CHROMA_PATH}' — run `python -m src.cli ingest` first."
        )
    )
    skip_network = pytest.mark.skip(
        reason="No network connectivity to fastapi.tiangolo.com."
    )

    ollama_available = _ollama_up()
    collection_available = _collection_exists()
    # Lazy: only probe the network if at least one test asks for it.
    network_probe: dict[str, bool] = {}

    for item in items:
        if "requires_ollama" in item.keywords and not ollama_available:
            item.add_marker(skip_ollama)
        if "requires_collection" in item.keywords and not collection_available:
            item.add_marker(skip_collection)
        if "network" in item.keywords:
            if "up" not in network_probe:
                network_probe["up"] = _network_up()
            if not network_probe["up"]:
                item.add_marker(skip_network)


# ---------------------------------------------------------------------------
# Synthetic HTML fixtures (offline, fast)
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_url() -> str:
    return "https://fastapi.tiangolo.com/tutorial/first-steps/"


@pytest.fixture
def sample_html_minimal() -> str:
    """Smallest valid HTML: one <article>, one <h2>, body > 200 chars."""
    body = (
        "FastAPI is a modern web framework for building APIs with Python. "
        "It is fast to write, fast to run, and based on standard Python type "
        "hints. The framework provides automatic interactive documentation, "
        "data validation, and serialization out of the box for any project."
    )
    return f"""<html><body>
        <article>
            <h1>First Steps</h1>
            <h2>What is FastAPI</h2>
            <p>{body}</p>
        </article>
    </body></html>"""


@pytest.fixture
def sample_html_too_short() -> str:
    """Body is well under MIN_BODY_CHARS (200)."""
    return """<html><body>
        <article>
            <h1>Tiny</h1>
            <p>Hi.</p>
        </article>
    </body></html>"""


@pytest.fixture
def sample_html_no_article() -> str:
    """No <article> or <main> wrapper — parse should reject."""
    body = "x" * 500
    return f"""<html><body>
        <div class="content">
            <h1>No Article</h1>
            <p>{body}</p>
        </div>
    </body></html>"""


@pytest.fixture
def sample_html_noisy() -> str:
    """Contains <script>, <nav>, <footer> alongside real content.

    The parser must strip the noise; assertions check that none of the
    sentinel strings (SECRET_NAV, SECRET_SCRIPT, SECRET_FOOTER) appear in
    any section body.
    """
    body_para = (
        "The body content is the only thing that should survive the strip "
        "pass. It is intentionally long enough to clear the MIN_BODY_CHARS "
        "threshold so the parser does not raise ParseError before we get a "
        "chance to inspect the resulting sections for noise leakage."
    )
    return f"""<html><body>
        <article>
            <h1>Noisy Page</h1>
            <nav>SECRET_NAV navigation menu</nav>
            <script>SECRET_SCRIPT alert(1)</script>
            <h2>Real Heading</h2>
            <p>{body_para}</p>
            <footer>SECRET_FOOTER copyright</footer>
        </article>
    </body></html>"""


@pytest.fixture
def sample_html_two_sections() -> str:
    """Two <h2> blocks → parser should produce two sections."""
    p1 = (
        "Path parameters are declared with curly braces in the path string "
        "and are passed to the path operation function as keyword arguments "
        "with the same name."
    )
    p2 = (
        "Query parameters are function parameters that are not part of the "
        "path string. FastAPI automatically recognizes them and parses them "
        "into the correct Python types using type hints."
    )
    return f"""<html><body>
        <article>
            <h1>Parameters</h1>
            <h2>Path Parameters</h2>
            <p>{p1}</p>
            <h2>Query Parameters</h2>
            <p>{p2}</p>
        </article>
    </body></html>"""


# ---------------------------------------------------------------------------
# Synthetic page / chunk objects
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_normalized_page() -> ingest.NormalizedPage:
    """A NormalizedPage with two sections for chunk tests."""
    return ingest.NormalizedPage(
        url="https://example.test/page",
        title="Example Page",
        sections=[
            (
                "First Heading",
                "First body paragraph with enough content to be a real chunk.",
            ),
            (
                "Second Heading",
                "Second body paragraph also with enough content to chunk on.",
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Live-service session fixtures (skip when prerequisites absent)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def live_retrieved_chunks():
    """One real `retrieve()` call cached for the session.

    Used by answer tests that want to inspect what was retrieved alongside
    what the LLM cited. Returns None when the collection is absent so
    tests can decide their own skip strategy.
    """
    if not _collection_exists():
        return None
    from src import retrieve

    return retrieve.retrieve("What is a path parameter in FastAPI?")
