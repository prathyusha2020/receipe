# Findings

Empirical learnings from building and live-testing the pipeline (2026-08-07).
Everything below was observed against real sites and real API responses, not assumed.

## Scraping / APIs

- **Bright Data SERP intermittently returns an empty 200 response.** On the first
  4-domain sweep, 3 of 4 queries came back with a `200` and a zero-byte body.
  Naively caching responses poisons the cache forever. Fix: retry up to 3× on an
  empty body and only cache non-empty responses (`discover.serp_markdown`).
- **scrape.do worked first-try on every page we threw at it** (AllRecipes, Sally's
  Baking Addiction, Simply Recipes, httpbin) — ~540KB pages, no blocks. The proxy
  exits vary by country (we observed a Romanian Cloudflare exit).
- **SERP markdown contains junk links that mention the target domain.** A Google
  account-login URL leaked through a naive `site in url` substring filter because
  the domain appeared URL-encoded in its `continue=` query param. Filtering must
  parse the URL and match the actual host (exact or subdomain). Google also emits
  `#:~:text=` deep-link duplicates of the same result — strip fragments before
  deduping.
- **httpx `params=` handles all URL encoding.** The scrape.do sample code
  pre-encodes with `urllib.parse.quote` because it hand-builds the query string;
  passing the target URL through `params=` is equivalent and safer (no
  double-encoding).

## Recipe pages / JSON-LD

- **schema.org JSON-LD alone covers every site we tested** — zero per-site CSS
  selectors needed for the recipe itself. But shapes vary: AllRecipes serves a
  top-level *list* of nodes; Sally's nests the recipe inside `@graph`; `@type`
  can be a list (`["Recipe", "NewsArticle"]`). The parser must walk all of these.
- **`recipeInstructions` has at least 4 shapes in the wild**: plain string, list
  of strings, list of `HowToStep` dicts, and `HowToSection` groups containing
  `itemListElement`. `recipeYield` can be a string, number, or list — AllRecipes
  sends `["1", "1 (9x5-inch) loaf"]` (last element is the descriptive one).
- **`totalTime` is ISO-8601 duration** (`PT1H15M`). `M` *before* the `T` means
  months, so only parse hours/minutes after the `T`.
- **AllRecipes' "Featured Tweaks" heading is injected client-side**, but the
  featured review *texts* are server-rendered in `<div class="... ugc-review__text ...">`
  blocks (9 on the banana bread page) — that's the DOM hook for tweaks. All sites
  tested also embed reviews in JSON-LD (`review[].reviewBody`: 20 on AllRecipes,
  3 on Sally's), which works as a universal fallback.
- **AllRecipes data can be oddly precise**: `2.3333332538605 cups mashed
  overripe bananas` — float artifacts from their internal scaling. Display code
  should expect this.

## Embeddings / dedup

- **The 0.85 cosine threshold on ingredient fingerprints separates cleanly.**
  Three independent banana breads from different sites scored 0.79–0.84 pairwise
  (below threshold, correct), while a reworded copy of the same recipe scored
  ~1.0. The gap between "same dish" and "same recipe" is real but only ~0.05-0.15
  wide — the threshold matters.
- **gpt-4o-mini judges lineage well when told what NOT to count**: prompted that
  same-dish ingredient overlap means nothing, it correctly called the three
  independents nothing (no candidate pairs reached it) and nailed the planted
  copy as `near_duplicate` with the right `earlier_source` from the dates.

## LLM behavior (gpt-4o-mini, temperature 0, structured outputs)

- **Structured outputs via `client.beta.chat.completions.parse` + Pydantic never
  produced a malformed object** across every call in testing — models with
  `Literal` enums, optional fields, and nested lists all round-tripped cleanly.
- **The model splits multi-change tweaks into separate modifications** (one tweak
  mentioning brown sugar + cinnamon + walnuts became three mods). Merging across
  tweaks works: the walnut mod correctly accumulated 3 source indices from 3
  different tweaks.
- **The consensus gate (confidence ≥ 0.6 AND ≥ 2 sources) is what keeps enhance
  honest** — single-source mods pass extraction but die at the gate, so one loud
  reviewer can't rewrite the recipe.
- **In compare, the model reports borderline differences but labels them
  `cosmetic`** rather than omitting them (e.g. "unsalted" butter). The
  significance enum ends up doing the filtering — consumers should filter on
  `significance != "cosmetic"` rather than expect omission.

## Environment

- The machine's `python` is **3.10**, not the 3.11 in CLAUDE.md. All code written
  is 3.10-compatible (`X | None` works from 3.10), but the doc/interpreter should
  be reconciled.
