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
│   ├── rag-answer/SKILL.md        # how to generate cited answers
│   └── ingest-docs/SKILL.md       # how to run the ingest pipeline
├── src/
│   ├── sources.py                 # corpus URLs
│   ├── ingest.py                  # fetch → parse → normalize → chunk → embed → store
│   ├── retrieve.py                # vector search
│   ├── answer.py                  # LLM call + citation validation
│   └── cli.py                     # entry point
└── tests/
    └── test_chunk.py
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