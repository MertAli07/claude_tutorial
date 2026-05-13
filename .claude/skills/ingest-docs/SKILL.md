---
name: ingest-docs
description: Use when the user wants to (re)build the FastAPI docs index, add new pages, or debug why a chunk isn't being retrieved. Runs the fetch → parse → normalize → chunk → embed → store pipeline.
---

# Skill: ingest-docs

## When to use
- "Rebuild the index"
- "Add page X to the corpus"
- "Why isn't chunk Y showing up?"
- After changing chunk size, embedding model, or parser logic.

## Procedure

1. **Confirm scope.** Ask the user (or read `src/sources.py`) which URLs to
   ingest. Default: the 8 demo URLs in `DEFAULT_URLS`. Never silently expand
   the scope.

2. **Pre-flight check.**
   - Is `data/chroma/` present? If yes and the user did not say "rebuild" —
     ask before wiping it.
   - Is the embedding model already cached? First run downloads ~80MB.

3. **Run the pipeline.** Each stage is a separate function call:
   ```
   urls           = load_sources()
   pages          = [fetch(u) for u in urls]
   parsed         = [parse(html, url) for html, url in pages]
   normalized     = [normalize(p) for p in parsed]
   chunks         = list(chain.from_iterable(chunk(p) for p in normalized))
   embed_and_store(chunks)
   ```
   Log per-stage counts so failures are localized.

4. **Sanity check after ingest.**
   - Collection count > 0.
   - Run one known-good query and confirm a sensible top hit.
   - Run one nonsense query and confirm the score is below the confidence
     gate.

## Failure modes to guard against

- **Mixed embedding dimensions**: changing the model without changing the
  collection name. → Collection name includes the model slug.
- **Silent parse failures**: page structure changes, parser returns empty
  text. → `parse()` raises if the article body is < 200 chars; surfaces at
  ingest time, not query time.
- **Duplicate chunks across runs**: re-running ingest without clearing.
  → We `delete_collection` then `create_collection` on each full rebuild.

## Anti-patterns
- ❌ Catching all exceptions in the pipeline loop. One bad page should
  surface, not be hidden.
- ❌ Chunking by fixed token count without respecting headings — citations
  become useless if a chunk spans two unrelated sections.