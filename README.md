# FastAPI Docs Copilot

Local RAG copilot over the official FastAPI documentation, with mandatory
source citations.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Prereqs: Ollama daemon running and the answer model pulled.
ollama serve &           # if not already running
ollama pull ministral-3:3b  # ~3.0 GB; only needed once

python -m src.cli ingest
python -m src.cli ask "How do I declare a path parameter with a Pydantic type?"
```

## Project layout

```
fastapi-copilot/
├── SPEC.md                        # what we're building, acceptance criteria
├── CLAUDE.md                      # rules for Claude Code working in this repo
├── AI_USAGE.md                    # log of AI-assisted steps + verifications
├── .claude/skills/
│   ├── log-ai-usage/SKILL.md        # logs ai usage
│   └── ingest-docs/SKILL.md       # how to run the ingest pipeline
├── src/
│   ├── sources.py                 # corpus URLs
│   ├── ingest.py                  # fetch → parse → normalize → chunk → embed → store
│   ├── retrieve.py                # vector search
│   ├── answer.py                  # LLM call + citation validation
│   └── cli.py                     # entry point
└── tests/
    ├── conftest.py                # shared fixtures + service skip predicates
    ├── test_fetch_parse.py        # fetch, parse, normalize stages
    ├── test_chunk.py              # chunk stage
    ├── test_embed_store.py        # embed + store stages
    ├── test_retrieve.py           # retrieve + confidence gate
    ├── test_answer.py             # validate_citations + answer (SPEC invariants)
    └── test_cli.py                # CLI exit codes + JSON output shape
```

## Design notes

- **Each pipeline stage is a separate function.** Replaceable without touching
  the rest. See `src/ingest.py`.
- **Citations are validated in code, not in the prompt.** See
  `src/answer.py::ask` — any `[chunk_N]` the LLM emits that wasn't in the
  retrieval set causes the answer to be rejected.
- **The confidence gate is the out-of-scope guardrail.** If top retrieval
  score exceeds the gate, we return "not found" without calling the LLM.
- **Collection name encodes embedding model.** Prevents the classic "I
  swapped the embedder and now distances are nonsense" failure.

## Verifying the guardrails

```bash
# In-scope: should return cited answer with high confidence.
python -m src.cli ask "How do I declare query parameters?"

# Out-of-scope: should return "Not found in indexed docs" with no LLM call.
python -m src.cli ask "What's the best way to deploy a Django app?"
```

## Running tests

```bash
pytest -q                    # full suite (~50s on first run, model + LLM hits)
pytest -q -m "not network"   # skip the live FastAPI docs fetch tests
```

Integration tests hit the real Chroma collection and a real Ollama server.
Tests are marked with `requires_collection`, `requires_ollama`, and
`network` and skip with an actionable reason when those prerequisites are
absent — so `pytest -q` is safe to run anywhere, but is most informative on
a dev machine with the stack set up.

Coverage by stage:

| Stage                        | File                       |
| ---------------------------- | -------------------------- |
| `fetch` / `parse` / `normalize` | `tests/test_fetch_parse.py` |
| `chunk`                      | `tests/test_chunk.py`      |
| `embed` / `store`            | `tests/test_embed_store.py` |
| `retrieve` + confidence gate | `tests/test_retrieve.py`   |
| `validate_citations` + `answer` (SPEC AC #1, #2, #3, #5) | `tests/test_answer.py` |
| CLI exit codes + JSON shape  | `tests/test_cli.py`        |