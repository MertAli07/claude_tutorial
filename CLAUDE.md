# CLAUDE.md — Project Rules for Claude Code

This file is read by Claude Code at session start. It defines how the agent
should behave when working on this repository.

## Project context
FastAPI Docs Copilot — a local RAG system over the official FastAPI docs.
See `SPEC.md` for what we're building and why.

## Working agreement

### Plan before editing
- Before any non-trivial change, output a short plan: files touched, functions
  added, what stays untouched. Wait for confirmation on plans that span
  > 2 files.
- For one-line fixes, plan is optional.

### Never invent
- Never invent file paths, function names, URLs, or library APIs.
- If unsure about a path → run `rg` / `find` / `ls`.
- If unsure about an API → check `requirements.txt` versions and read docs;
  do not pattern-match from memory.

### Citations are a hard requirement
- The product's answer generator must NEVER output a URL that didn't appear in
  the retrieval result for that question. This is enforced in code
  (`src/answer.py::validate_citations`), not by prompt.
- If you change retrieval or answer generation, the citation validator must
  still pass on the test queries in `tests/`.

### Small, pure, testable
- Pipeline stages (`fetch`, `parse`, `chunk`, `embed`, `store`) are separate
  functions with explicit inputs and outputs. No hidden globals.
- I/O is isolated at the boundaries; pure functions in the middle are unit
  tested.

### Tests are not optional for pipeline stages
- Every pipeline stage has at least a smoke test in `tests/`.
- Run `pytest -q` before declaring a task complete.

## Skills
This project ships with skills in `.claude/skills/`. Skills are procedural
guidance for *development-time* tasks Claude Code performs on this repo.
They are NOT runtime instructions for the product's LLM — the product's
answer behavior lives in `src/answer.py` and is enforced by code, not by
skill files.

- `ingest-docs`: procedure for running or debugging the ingestion pipeline.
- `log-ai-usage`: procedure for appending entries to AI_USAGE.md after
  substantive changes. Use this after meaningful work; do not edit
  AI_USAGE.md by hand during active development.

Use them. If a user request matches a skill's "when to use", load the skill
before acting.

## Stack and conventions
- Python 3.11+, type hints required on public functions.
- Module structure: `src/` for app code, `tests/` for tests. No code at repo root
  except `cli.py` entry.
- Errors: raise specific exceptions, do not swallow. Log to stderr.
- No `print()` in library code — use `logging`. `print` allowed in `cli.py` only.

## Commands
- Install: `pip install -r requirements.txt`
- Ingest: `python -m src.cli ingest`
- Ask:    `python -m src.cli ask "your question"`
- Test:   `pytest -q`

## What NOT to do
- Do not add LangChain, LlamaIndex, or other RAG frameworks. We want each stage
  visible and replaceable.
- Do not add a web UI in this iteration. CLI only.
- Do not bump the embedding model without updating the collection name —
  Chroma will mix dimensions otherwise.