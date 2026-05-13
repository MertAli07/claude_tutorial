"""FastAPI Docs Copilot — answer generation.

Calls a local Ollama server running `gemma3:270m`. Citations are enforced
in code by `validate_citations` — the LLM cites chunks by bracket index
(`[1]`, `[2]`, ...) and we map indices back to URLs ourselves, so URL
hallucination is structurally impossible.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx

from src import retrieve
from src.retrieve import RetrievedChunk

logger = logging.getLogger(__name__)


MODEL: str = "ministral-3:3b"
OLLAMA_URL: str = "http://localhost:11434/api/chat"
OLLAMA_TIMEOUT_S: float = 60.0
NUM_PREDICT: int = 512
TEMPERATURE: float = 0.2
NOT_FOUND_MESSAGE: str = "Not found in indexed docs."
CITATION_RE: re.Pattern[str] = re.compile(r"\[(\d+)\]")


SYSTEM_PROMPT = """\
You are a FastAPI documentation assistant. Answer the user's question using
ONLY the provided context excerpts. Each excerpt is numbered like [1], [2].

Rules:
- Cite every claim with a bracketed reference like [1] or [2]. You MUST cite
  at least one excerpt.
- Do not write URLs. Use only the bracketed numbers — the system maps them
  back to sources.
- If the context does not contain the answer, respond with exactly:
  "Not found in indexed docs."
- Be concise. 1-3 sentences for simple questions; one short paragraph at most.

Example:
Question: How do I define a path parameter?
Answer: Use curly braces in the path string, like /items/{item_id} [1].
"""


class AnswerError(Exception):
    """Base class for answer-generation failures."""


class CitationError(AnswerError):
    """LLM output failed the citation validator (SPEC criteria #1 / #2)."""


class LLMCallError(AnswerError):
    """The Ollama HTTP call failed."""


@dataclass(frozen=True)
class Source:
    url: str
    title: str
    heading: str

    def to_dict(self) -> dict:
        return {"url": self.url, "title": self.title, "heading": self.heading}


@dataclass(frozen=True)
class Answer:
    answer: str
    sources: list[Source]
    confidence: float

    def to_json(self) -> dict:
        return {
            "answer": self.answer,
            "sources": [s.to_dict() for s in self.sources],
            "confidence": self.confidence,
        }


def _build_user_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    parts = ["Context excerpts:", ""]
    for i, c in enumerate(chunks, start=1):
        parts.append(f"[{i}] {c.title} — {c.heading}")
        parts.append(c.text)
        parts.append("")
    parts.append(f"Question: {question}")
    return "\n".join(parts)


def _call_llm(system: str, user: str) -> str:
    """POST to local Ollama /api/chat, return the assistant message text."""
    try:
        response = httpx.post(
            OLLAMA_URL,
            timeout=OLLAMA_TIMEOUT_S,
            json={
                "model": MODEL,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "options": {
                    "num_predict": NUM_PREDICT,
                    "temperature": TEMPERATURE,
                },
            },
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMCallError(f"Ollama call failed: {exc}") from exc

    data = response.json()
    return data["message"]["content"]


def validate_citations(
    answer_text: str, chunks: list[RetrievedChunk]
) -> list[Source]:
    """Extract [N] citations and map to Sources from the retrieved set.

    Raises CitationError if zero citations are present (SPEC #1) or any
    cited index is outside 1..len(chunks) (SPEC #2). Deduplicates by
    (url, heading) preserving first-citation order.
    """
    matches = CITATION_RE.findall(answer_text)
    if not matches:
        raise CitationError(
            "answer contained no [N] citations; SPEC #1 requires at least one"
        )

    sources: list[Source] = []
    seen: set[tuple[str, str]] = set()
    for raw in matches:
        n = int(raw)
        if not (1 <= n <= len(chunks)):
            raise CitationError(
                f"answer cited [{n}] but only {len(chunks)} chunks were retrieved"
            )
        c = chunks[n - 1]
        key = (c.url, c.heading)
        if key in seen:
            continue
        seen.add(key)
        sources.append(Source(url=c.url, title=c.title, heading=c.heading))
    return sources


def _confidence_from_distance(distance: float | None) -> float:
    if distance is None:
        return 0.0
    return max(0.0, min(1.0, 1.0 - distance))


def answer(question: str, k: int = retrieve.DEFAULT_K) -> Answer:
    """Retrieve, gate, optionally call the LLM, validate citations."""
    result = retrieve.retrieve(question, k=k)

    if not result.confident:
        logger.info(
            "below threshold (top_distance=%s); skipping LLM call",
            f"{result.top_distance:.3f}" if result.top_distance is not None else "n/a",
        )
        return Answer(
            answer=NOT_FOUND_MESSAGE,
            sources=[],
            confidence=_confidence_from_distance(result.top_distance),
        )

    user_prompt = _build_user_prompt(question, result.chunks)
    response_text = _call_llm(SYSTEM_PROMPT, user_prompt).strip()

    if response_text.startswith(NOT_FOUND_MESSAGE):
        logger.info("LLM declined to answer from given context")
        return Answer(
            answer=NOT_FOUND_MESSAGE,
            sources=[],
            confidence=_confidence_from_distance(result.top_distance),
        )

    sources = validate_citations(response_text, result.chunks)
    return Answer(
        answer=response_text,
        sources=sources,
        confidence=_confidence_from_distance(result.top_distance),
    )
