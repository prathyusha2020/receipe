# Claude Code Tooling (post-submission addition)

This branch was added AFTER the interview submission. `main` is the unmodified
submission as of commit `6db03e2f4cd55df996c09d59a8e60930b2168711` — nothing on
it has been changed; this branch only adds `.claude/` and this file.

## What's here

**Project skills** (`.claude/skills/`) — loaded automatically when the repo is
opened in Claude Code:

- `recipe-scraping` — the project's scraping conventions and known site quirks,
  distilled from `findings.md`: cache discipline (never re-fetch on hit, never
  cache empty bodies, the Bright Data empty-200 retry), the JSON-LD shapes the
  parser must keep handling, the one sanctioned AllRecipes DOM exception, SERP
  URL filtering rules, and a grep-the-cache-first debugging runbook.
- `add-lens` — the recipe every LLM lens follows: models in `models.py` with
  Literal enums, one `lens_<name>.py` module with structured-output calls at
  temperature 0, deterministic gates in Python rather than prompts, a
  cached-URL `__main__` demo, wiring into `main.py` + `smoke.py`, and a
  verify-or-disclaim rule for LLM outputs.

**Agents** (`.claude/agents/`) — run `/agents` in Claude Code to list them:

- `scrape-debugger` — diagnoses fetch/parse failures by hypothesis against the
  cached HTML (poisoned cache entries, missing JSON-LD, `@type` mismatches,
  missing tweaks). Read-only: reports root cause, evidence, and minimal fix,
  but makes no edits.
- `pipeline-verifier` — runs `python smoke.py` (13 checks) after code changes,
  maps failures to culprit modules, separates code regressions from environment
  failures, and flags detail-value drift on passing checks (temperature-0 runs
  against cached pages are deterministic, so drift means an input changed).

## Why

The same discipline as `findings.md` and `decisions.md`, applied to tooling:
the project's hard-won learnings (cache poisoning, JSON-LD shape variance, the
consensus-gate pattern, deterministic baselines) are encoded where future
Claude Code sessions load them automatically, instead of being rediscovered
from scratch each time.
