---
name: log-ai-usage
description: Use after completing a substantive change to the repo (new feature, refactor, bug fix, doc update, rule/skill change, skill usage). Appends a structured entry to AI_USAGE.md so the project's record of AI-assisted work stays current without manual upkeep.
---

# Skill: log-ai-usage

## When to use
- Just finished a coding task that touched ≥ 1 file in `src/` or `tests/`.
- Just added or modified a rule (CLAUDE.md), skill (`.claude/skills/`), or
  spec (SPEC.md).
- A guardrail fired and rejected an output — worth recording even if no
  code changed.
- The user explicitly says "log this" or "update AI_USAGE.md".

Do NOT use for:
- One-line typo fixes or whitespace changes.
- Read-only operations (viewing files, grepping, running tests without
  changes).
- Conversational exchanges that didn't touch the repo.

## Procedure

1. **Read `AI_USAGE.md`** to see existing structure and the last entry's
   date. Do not edit prior entries.

2. **Append a new entry** under the `## Session log` section using this
   exact format:

   ```markdown
   ### YYYY-MM-DD — <short task title>

   - **Step**: <1–2 sentence summary of what was done>
   - **AI did / I did**:
     - AI: <what Claude Code generated or scaffolded>
     - User: <what the user wrote, edited, or decided by hand>
   - **Rules/skills that fired**: <cite by name, e.g. "CLAUDE.md: never
     invent paths" or "skill:ingest-docs step 3". If none applied, write
     "none" — do not invent attribution>
   - **Verification**: <test name, manual check, guardrail trigger, or
     "not yet verified">
   ```

3. **Keep entries terse.** 3–6 bullets total. If the entry is growing past
   that, the task probably should have been split.

4. **Append-only.** Never modify or delete prior entries. If something
   recorded earlier turned out to be wrong, add a correcting entry rather
   than rewriting history.

## Failure modes to guard against

- **Fabricated attributions**: claiming a rule fired when it didn't, to
  make the log look thorough. The log is evidence; falsifying it defeats
  the purpose.
- **Credit drift**: attributing user-written code to AI or vice versa. If
  unsure who wrote a section, ask before logging.
- **Vague entries**: "wrote some code, ran tests" is useless. Be specific
  about which function, which test, which rule — or skip the entry.
- **Over-logging**: every grep does not need an entry. The threshold is
  "substantive change to the repo".

## Anti-patterns

- ❌ Logging at the start of a task before the work is verified.
- ❌ Combining multiple unrelated tasks into one entry — split them.
- ❌ Citing rules in the abstract ("followed CLAUDE.md") instead of the
  specific rule that mattered.
- ❌ Editing AI_USAGE.md by hand outside this skill's procedure during
  active development — defeats the structured-evidence goal.