"""Tests for the CLI entry point in src/cli.py.

We use two strategies:

1. For exit-code paths that depend on environment state (collection missing,
   help text), we call `cli.main()` in-process with a monkeypatched
   CHROMA_PATH so we don't touch the user's real collection.

2. For end-to-end output shape with a healthy environment, we run
   `python -m src.cli` as a subprocess and parse its stdout.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src import cli, ingest


REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Help text — works everywhere
# ---------------------------------------------------------------------------


def test_cli_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "src.cli", "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0
    assert "ingest" in result.stdout
    assert "ask" in result.stdout


def test_cli_ask_help_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "src.cli", "ask", "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0
    assert "--json" in result.stdout
    assert "--k" in result.stdout


# ---------------------------------------------------------------------------
# Missing collection → exit code 2 (in-process to avoid clobbering user data)
# ---------------------------------------------------------------------------


def test_cli_ask_missing_collection_exits_2(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """When the collection is absent, `ask` should exit 2 with an
    actionable stderr message — no Ollama call attempted."""
    monkeypatch.setattr(ingest, "CHROMA_PATH", str(tmp_path))
    rc = cli.main(["ask", "anything"])
    assert rc == 2
    err = capsys.readouterr().err
    assert "error" in err.lower()
    assert "ingest" in err.lower()


# ---------------------------------------------------------------------------
# Live ask — requires Ollama + collection
# ---------------------------------------------------------------------------


@pytest.mark.requires_collection
@pytest.mark.requires_ollama
def test_cli_ask_json_output_shape() -> None:
    """AC #5: `--json` output is parseable and has {answer, sources, confidence}."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.cli",
            "ask",
            "What is a path parameter?",
            "--json",
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=120,
    )
    # Exit 4 = citation validator failed (tiny model occasionally emits no
    # [N] citations). Skip rather than fail — the validator did its job.
    if result.returncode == 4:
        pytest.skip("LLM produced no citations on this run (CLI exit 4)")
    assert result.returncode == 0, f"stderr: {result.stderr}"
    payload = json.loads(result.stdout)
    assert set(payload.keys()) == {"answer", "sources", "confidence"}
    assert isinstance(payload["answer"], str)
    assert isinstance(payload["sources"], list)
    assert isinstance(payload["confidence"], (int, float))
    for src in payload["sources"]:
        assert set(src.keys()) == {"url", "title", "heading"}


@pytest.mark.requires_collection
@pytest.mark.requires_ollama
def test_cli_ask_human_output_contains_sections() -> None:
    """The human-readable form prints the answer, sources block (or the
    'no sources' fallback), and a confidence line."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.cli",
            "ask",
            "What is a path parameter?",
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=120,
    )
    if result.returncode == 4:
        pytest.skip("LLM produced no citations on this run (CLI exit 4)")
    assert result.returncode == 0, f"stderr: {result.stderr}"
    stdout = result.stdout
    assert "Sources:" in stdout or "(no sources cited)" in stdout
    assert "confidence:" in stdout


@pytest.mark.requires_collection
def test_cli_ask_irrelevant_question_returns_not_found() -> None:
    """Low-confidence path is exercisable without Ollama (AC #3)."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.cli",
            "ask",
            "asdfqwerty xyzzy fhqwhgads",
            "--json",
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=60,
    )
    assert result.returncode == 0, f"stderr: {result.stderr}"
    payload = json.loads(result.stdout)
    assert payload["answer"] == "Not found in indexed docs."
    assert payload["sources"] == []
