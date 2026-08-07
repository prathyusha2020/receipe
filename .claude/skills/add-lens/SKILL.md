---
name: add-lens
description: Use when adding a new LLM lens or any new LLM call to this pipeline.
---

# Adding a lens (or any LLM call)

Every lens follows the same recipe. Do not deviate without stating why.

## 1. Models first, in models.py

- Pydantic I/O models go in `models.py`, never in the lens module.
- Every categorical field is a `Literal[...]` enum so the model cannot invent
  categories (see `Modification.kind`, `Difference.significance`,
  `DuplicateVerdict.verdict`).
- Optional fields are explicit `X | None`; list defaults use
  `Field(default_factory=list)`.

## 2. One module: lens_<name>.py

- Module-level `client = OpenAI()` after `load_dotenv()`, and `MODEL = "gpt-4o-mini"`.
- System prompts are module-level constants, not inline strings.
- EVERY call is `client.beta.chat.completions.parse(..., temperature=0,
  response_format=<PydanticModel>)`. No free-form JSON, no other entry point,
  no other temperature.
- The lens imports `Recipe` and works on it — it never touches HTTP or HTML.

## 3. Deterministic gates live in Python, not prompts

Any threshold, filter, or consensus rule is code between LLM calls, so it
cannot drift. The pattern is `lens_enhance.apply_modifications`: the model
proposes `Modification`s, then Python filters to
`confidence >= 0.6 and len(source_indices) >= 2` before the second call.
If nothing survives a gate, return early WITHOUT the follow-up LLM call.

## 4. A __main__ demo on cached URLs only

Every lens module ends with an `if __name__ == "__main__":` demo that runs
against already-cached URLs (the banana bread / chocolate chip cookie pages),
so running it costs LLM tokens but zero scrape or SERP credits.

## 5. Wire it in

- Add a subcommand to `main.py` (reuse `load_recipe()`; follow the existing
  `cmd_<name>` + `set_defaults(func=...)` pattern).
- Add at least one check to `smoke.py` that asserts a real invariant of the
  output — not just "didn't crash" (e.g. enhance asserts changelog non-empty
  when mods survive the gate; dedup asserts the planted clone is judged
  near_duplicate with the correct earlier_source).

## 6. Verify or disclaim

Every LLM output gets one of:
- a programmatic verification step (like `lens_enhance.verify`: index bounds,
  empty sources, low confidence, duplicate pairs — print problems, don't raise), or
- a stated limitation in findings.md (like compare labeling borderline diffs
  `cosmetic` instead of omitting them — consumers filter on significance).

An unverified, undisclaimed LLM output is not done.
