---
name: recipe-scraping
description: Use when fetching, parsing, or debugging recipe pages, JSON-LD extraction, SERP discovery, or the cache — this project's scraping conventions and known site quirks.
---

# Recipe scraping conventions

## Cache discipline

- Every fetched page and SERP response lives at `cache/{sha16(url)}.html`
  (`sha16` = first 16 hex chars of SHA-256, from `fetch.py`). On a cache hit,
  NEVER re-fetch. To force a refresh, delete the specific cache file.
- NEVER cache an empty body. Bright Data SERP intermittently returns an empty
  200 — retry up to 3x, then raise. A cached empty body poisons every later
  run silently (observed in production; the fix lives in `discover.serp_markdown`).
- Page fetches go through scrape.do via `fetch.fetch()`; pass the target URL
  with httpx `params=` — never hand-encode with `urllib.parse.quote`.

## JSON-LD parsing (parse.py)

Recipe pages are parsed via schema.org JSON-LD ONLY — no CSS selectors, with
one exception below. Any parser change must keep handling all of these
observed shapes:

- Top-level node, top-level LIST of nodes (AllRecipes), and `@graph` nesting
  at any depth (Sally's Baking Addiction).
- `@type` as a string OR a list (`["Recipe", "NewsArticle"]`).
- `recipeInstructions` in 4 shapes: plain string, list of strings, list of
  `HowToStep` dicts, `HowToSection` groups with `itemListElement`.
- `recipeYield` as string, number, or list — the LAST list element is the
  descriptive one (`["1", "1 (9x5-inch) loaf"]`).
- `totalTime` is ISO-8601 duration: parse H/M only AFTER the `T` — an `M`
  before it means months, not minutes.
- Expect float artifacts in quantities (`2.3333332538605 cups`).

## The one sanctioned DOM exception

- AllRecipes tweaks: server-rendered `<div class="... ugc-review__text ...">`
  blocks. The "Featured Tweaks" heading is client-side JS — do not look for it.
- Everywhere else (and as AllRecipes fallback): JSON-LD `review[].reviewBody`.
- Both paths share the same filter: strip tags → drop < 20 chars → dedupe.
- Do not add DOM/CSS parsing for any other site or field.

## SERP discovery (discover.py)

- Filter result URLs by PARSED host: exact domain or subdomain match only.
  Substring matching leaks Google login URLs that carry the domain in a
  query param (observed).
- Strip `#fragments` before deduping — Google emits `#:~:text=` duplicates.
- Search queries are `"{dish} recipe site:{domain}"` against google.com/search.

## Debugging a failed parse

1. Compute the cache path: `python -c "from fetch import sha16; print(sha16('<url>'))"`.
2. Grep the cached HTML in `cache/` BEFORE touching parser code — check
   whether the data is absent from the page or mishandled by the parser.
3. Zero-byte cache file → poisoned empty response: delete it and re-run.
4. `parse_jsonld` returning None on a real page usually means a roundup or
   category page, not a bug — callers must skip those, not crash.
