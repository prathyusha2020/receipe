# Decisions

Design decisions made while building, and why. Companion to `findings.md`
(which records what we *observed*; this records what we *chose*).

## Architecture

- **One shared scraper core (`fetch` → `parse` → `Recipe`), three thin lenses on
  top.** Each lens imports the same `Recipe` and adds only its own LLM models and
  prompts. No lens talks to HTTP or HTML directly.
- **All Pydantic models live in `models.py`**, including lens-specific LLM I/O
  shapes (`Modification`, `Difference`, `DuplicateVerdict`, …). CLAUDE.md
  designates `models.py` for Pydantic models; keeping them together beats
  file-local convenience.
- **`main.py` holds a `load_recipe(url)` helper** (fetch → JSON-LD → `Recipe` →
  tweaks) shared by all subcommands, with source inferred from the URL host when
  not given. It returns `None` for pages without a Recipe node — SERP results
  include roundup/category pages, and skipping them loudly is the right default.

## Scraping

- **SERP responses are cached under the same `cache/{sha16(url)}.html` scheme as
  pages**, keyed by the Google search URL. One convention, and re-runs cost zero
  SERP credits. The `.html` extension is a lie for markdown content — accepted
  for uniformity.
- **Empty SERP bodies: retry 3×, then raise; never cache empty** (see findings).
  Page fetches via scrape.do got no such guard — never observed failing, and
  adding speculative retries everywhere violates the no-abstractions rule.
- **Domain filtering parses the URL host** (exact match or subdomain) instead of
  substring matching, and strips `#fragments` before deduping.
- **Tweak extraction runs on every site, not just AllRecipes.** The DOM path
  (`ugc-review__text`) is the sanctioned AllRecipes exception; everywhere else it
  falls through to JSON-LD `review[].reviewBody`. Filter: strip → drop < 20 chars
  → dedupe, applied identically to both paths.

## LLM usage

- **Every call is `client.beta.chat.completions.parse` with a Pydantic
  `response_format` and `temperature=0`.** No free-form JSON anywhere, per
  CLAUDE.md. `Literal` enums constrain every categorical field so the model
  cannot invent categories.
- **Enhance is a two-call design with a deterministic gate between the calls:**
  extraction clusters tweaks into `Modification`s, then Python (not the model)
  filters to `confidence >= 0.6 AND len(source_indices) >= 2` before the apply
  call. The consensus threshold is code, not prompt, so it cannot drift.
- **`verify()` prints and returns problems, never raises** — it's an audit trail
  for a human, not a circuit breaker. Out-of-range indices, empty sources, low
  confidence, and duplicate `(kind, target)` pairs are reported.
- **If no modifications survive the gate, enhance returns the base recipe with an
  empty changelog and skips the second LLM call entirely** — no call, no cost,
  no chance of hallucinated edits.
- **Dedup is two-stage by cost design**: cheap embeddings (one batched
  `text-embedding-3-small` call for all fingerprints) prune to candidate pairs;
  the per-pair gpt-4o-mini judge only runs on pairs > 0.85. O(n²) LLM calls
  avoided.
- **Fingerprints are ingredient names only** — quantities, units, and sizes
  regex-stripped, lowercased, sorted. Quantities differ across near-duplicates
  (unit style, scaling), so they'd only add noise to stage 1; stage 2 sees the
  full recipes and judges ratios there.

## Data

- **SQLite schema is deliberately thin**: queryable columns (`url` PK, `source`,
  `title`, `date_published`, `fetched_at`) plus the full `Recipe` as a JSON
  `payload`. The model is the source of truth; columns exist only for lookups.
  `INSERT OR REPLACE` keyed on URL makes re-scrapes idempotent.
- **`out/` artifacts**: seeds as `seeds_{dish_slug}.json`, scraped recipes as one
  JSON per recipe keyed `{sha16(url)}.json` — matching the cache key so a
  recipe's HTML and JSON are trivially correlatable.
- **`date_published` is truncated to the ISO date** (first 10 chars) at parse
  time — the dedup lens compares publication order, and time-of-day is noise.

## Testing

- **`smoke.py` is the regression harness**: 13 pass/fail checks covering the full
  chain against one AllRecipes URL, asserting real invariants (changelog
  non-empty when mods survive the gate; planted clone judged
  `near_duplicate`/`derivative` with correct `earlier_source`). Non-zero exit on
  failure, so it can gate CI.
- **Verification style throughout: run against live data immediately after
  writing each module** — every module was proven on real pages/APIs before
  moving on, which is how the empty-SERP-response and login-URL-leak bugs were
  caught the day they were written.
