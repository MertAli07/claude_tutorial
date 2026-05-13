# FastAPI Docs Copilot — SPEC

## What
A local Q&A assistant that answers FastAPI questions using only the official
FastAPI documentation, with mandatory source citations.

## For whom
Backend developers who want quick, source-anchored answers to FastAPI questions
without leaving the terminal and without trusting un-cited LLM output.

## Acceptance criteria
1. Every answer cites ≥ 1 source URL with section heading.
2. Citations must come from chunks actually retrieved for that question — no
   inventing URLs.
3. If top retrieval score < threshold, the system returns
   "Not found in indexed docs" instead of guessing.
4. Pipeline is reproducible: `python -m src.cli ingest` rebuilds the index from
   scratch with no manual steps.
5. Output format is structured (JSON-shaped): `{answer, sources[], confidence}`.

## Non-goals
- General FastAPI chat or code generation.
- Reasoning beyond what's in the indexed corpus.
- Web UI (CLI is sufficient for the demo).
- Multi-language support (English docs only).

## Stack (locked)
- Python 3.11+
- `httpx` + `beautifulsoup4` for fetch/parse
- `sentence-transformers/all-MiniLM-L6-v2` for embeddings (local, CPU)
- `chromadb` persistent client for vector store
- Ollama (local) running `ministral-3:3b` for answer generation, called via the HTTP API at `http://localhost:11434/api/chat`