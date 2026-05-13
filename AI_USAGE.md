# AI_USAGE.md — Project AI-assisted work log

## How this file is maintained

- **Append-only.** New entries go under `## Session log`. Prior entries are
  not edited; corrections are recorded as new entries that reference the
  original.
- **Skill-driven.** Entries are appended by Claude Code via
  `.claude/skills/log-ai-usage/SKILL.md`. The skill defines the entry
  format and the threshold for what counts as loggable.
- **Honest.** "AI did / I did" splits the work as it actually happened.
  Rules and skills cited must have actually fired — no decorative
  attributions.

## Entry format

```markdown
### YYYY-MM-DD — <short task title>

- **Step**: <1–2 sentence summary>
- **AI did / I did**:
  - AI: <generated/scaffolded>
  - User: <wrote/edited/decided>
- **Rules/skills that fired**: <specific citation or "none">
- **Verification**: <test, manual check, or "not yet verified">
```

## Session log

<!-- Newest entries at the bottom. Appended by skill:log-ai-usage. -->

### 2026-05-13 — Ingestion pipeline (fetch → parse → normalize → chunk → embed → store)

- **Step**: Populated empty stubs `src/sources.py` and `src/ingest.py` with the full ingestion pipeline: DEFAULT_URLS (8 FastAPI doc pages), pure-function stages, frozen dataclasses (`ParsedPage`/`NormalizedPage`/`Chunk`/`IngestStats`), specific exceptions (`FetchError`/`ParseError`), and a `run_ingest` orchestrator. Persistent Chroma collection named `fastapi-docs-all-MiniLM-L6-v2` (model slug encoded) at `data/chroma/`.
- **AI did / I did**:
  - AI: Drafted the plan, wrote all code in `src/sources.py` and `src/ingest.py`, ran the verification commands, fixed two bugs caught by verification (parse() word-dedupe was over-aggressive → rewrote to block-walk skipping nested blocks; chunk IDs collided on pages with repeated heading text → added section index to ID).
  - User: Approved the plan after answering three clarifying questions (populate sources.py too; separate `embed`/`store` functions; defer tests to a follow-up).
- **Rules/skills that fired**:
  - `skill:ingest-docs` — pipeline shape, the 200-char short-body rule, collection-name-encodes-model rule, "fail loud, do not swallow".
  - `CLAUDE.md: Plan before editing` — wrote a plan to the plan file and confirmed before editing.
  - `CLAUDE.md: Never invent` — verified APIs against installed package versions (chromadb 1.5.9, sentence-transformers 5.5.0) instead of pattern-matching.
  - `CLAUDE.md: Small, pure, testable` — every stage is a separate function with explicit I/O; model load is lazy via `_get_model()` so the module imports without side effects.
  - `CLAUDE.md: raise specific exceptions, do not swallow` — `FetchError`/`ParseError` subclasses; `run_ingest` aborts on first failure rather than producing a partial index.
  - `CLAUDE.md: No print() in library code` — uses `logging` only.
- **Verification**: Five-step plan verification all passed — (1) imports clean, model not loaded at import time; (2) one-page parse on `tutorial/first-steps/` yields 15 sections / 24 chunks; (3) full pipeline ingested 8 pages → 149 chunks in Chroma; (4) re-run with `rebuild=True` returns identical 149 count, no errors; (5) `parse()` raises `ParseError` on a body shorter than 200 chars. Bonus sanity query "how do I declare a path parameter" → top hit on `/tutorial/path-params/` with cosine distance 0.21 vs nonsense query at 0.91 (clean separation for a future confidence gate). `tests/` still empty — explicit follow-up task.

### 2026-05-13 — Retrieval + answer generation (Ollama / gemma3:270m)

- **Step**: Populated `src/retrieve.py` (Chroma query + 0.6 cosine-distance gate, k=4) and `src/answer.py` (Ollama `/api/chat` call via httpx, `validate_citations` guardrail, `Answer{answer, sources[], confidence}` matching SPEC #5). Switched stack from Anthropic Claude to local Ollama `gemma3:270m` per user direction — updated SPEC.md line 32, the README quickstart, and removed `anthropic>=0.39` from requirements.txt.
- **AI did / I did**:
  - AI: Drafted the plan, wrote both modules and the three doc edits, ran the six verification steps, surfaced gemma3:270m's instruction-following limitation honestly rather than silently relaxing the validator.
  - User: Mid-plan, redirected from Anthropic to local Ollama (gemma3:270m). Specified the threshold (0.6 cosine distance) and top-k (4) earlier.
- **Rules/skills that fired**:
  - `CLAUDE.md: Citations are a hard requirement` — enforced via `validate_citations` in code (parses `[N]` markers, rejects empty or out-of-range), not via the prompt. The LLM never writes URLs, so URL hallucination is structurally impossible.
  - `CLAUDE.md: raise specific exceptions, do not swallow` — `CitationError` and `LLMCallError` raise cleanly; the validator fired on real LLM output and was honored.
  - `CLAUDE.md: Plan before editing` — plan written and approved (with one mid-plan correction switching LLM provider).
  - `CLAUDE.md: Small, pure, testable` — `validate_citations` is pure (no I/O), tested directly with synthetic chunks during verification.
  - `skill:log-ai-usage` — this entry.
- **Verification**: Steps 1-4 and 6 of the plan passed cleanly — imports clean, threshold gate routes "path parameter" query as confident (top_dist 0.34) and nonsense as not-confident (0.91), pure-function citation validator handles valid/empty/out-of-range as expected, below-threshold short-circuit returns "Not found in indexed docs" without calling Ollama (~6.6s, all embedding warmup), no anthropic references remain in repo. **Step 5 (end-to-end): `CitationError` raised across 3 real queries — gemma3:270m did not emit `[N]` citations in any of them (raw output was either heavily hallucinated code or terse uncited sentences).** The guardrail is working correctly; the model is too small to follow the citation format. Recommended switching to `ministral-3:3b` (already installed locally) — surfaced to user, no auto-swap.

### 2026-05-13 — Model swap to ministral-3:3b + CLI wiring

- **Step**: User accepted the ministral-3:3b recommendation. Swapped `MODEL` constant in `src/answer.py`, plus the matching strings in `SPEC.md` and `README.md` (pull command). Then populated `src/cli.py` with an argparse-based entry point exposing two subcommands: `ingest` (calls `ingest.run_ingest(rebuild=True)`) and `ask <question>` (calls `answer.answer()`, prints pretty human-readable by default or SPEC-shaped JSON with `--json`; `--k` flag overrides top-k; `-v` enables INFO logging).
- **AI did / I did**:
  - AI: Three single-line edits for the model swap, then wrote `src/cli.py` from scratch (`build_parser`, `cmd_ingest`, `cmd_ask`, `main`). Mapped known exceptions to non-zero exit codes (CollectionMissingError → 2, LLMCallError → 3, CitationError → 4) with actionable stderr messages.
  - User: Approved the ministral-3:3b swap. Specified CLI scope ("wire it via cli.py so I can use the bot in the terminal"). Declined to expand the citation regex to handle `[1, 2]` comma-list forms ("leave it. not important.").
- **Rules/skills that fired**:
  - `CLAUDE.md: print allowed in cli.py only` — used `print` here, kept the rest of `src/` print-free.
  - `CLAUDE.md: raise specific exceptions, do not swallow` — the CLI catches each known exception type explicitly with distinct exit codes; unknown errors are still allowed to propagate.
  - `skill:log-ai-usage` — this entry.
- **Verification**: `python -m src.cli --help` and `python -m src.cli ask --help` print expected usage. `python -m src.cli ask "What is a query parameter in FastAPI?"` returns a 2-paragraph cited answer with 3 sources from `tutorial/query-params/`, confidence 0.75. `python -m src.cli ask "How do I use response_model in FastAPI?" --json` returns valid SPEC-shaped JSON (`{answer, sources, confidence}`). One observed flake: the "how do I declare a path parameter" query returned "Not found in indexed docs." on 2 of 3 attempts because the retrieved chunks (`Predefined values`, `OpenAPI support` subsections) don't directly answer the basic-declaration question — ministral-3:3b's escape hatch fires inconsistently here. The CLI surfaces this honestly (no false-positive citations).