# CLAUDE.md

## Project

Recipe scraping + LLM pipeline. One shared scraper core, three "lenses" built on top of it:

1. **Enhance** — apply community tweaks to a recipe (`lens_enhance.py`)
2. **Compare** — cross-site diff of the same recipe (`lens_compare.py`)
3. **Dedup audit** — find near-duplicates across sources (`lens_dedup.py`)

## Stack

- Python 3.11
- `httpx` for HTTP
- scrape.do for proxied scraping
- Pydantic v2
- OpenAI `gpt-4o-mini` — structured outputs via `client.beta.chat.completions.parse`, `temperature=0` everywhere
- `python-dotenv`
- `numpy`
- `sqlite3` (stdlib)

## Module layout

Keep modules small:

| Module | Responsibility |
|---|---|
| `fetch.py` | HTTP fetching + cache |
| `parse.py` | Recipe extraction from HTML |
| `discover.py` | Finding recipe URLs |
| `lens_enhance.py` | Enhance lens |
| `lens_compare.py` | Compare lens |
| `lens_dedup.py` | Dedup-audit lens |
| `models.py` | Pydantic models |
| `db.py` | SQLite persistence |
| `main.py` | Entry point / CLI |

## Conventions

1. **Caching**: all scraped pages are cached to `cache/{sha16(url)}.html`; never re-fetch on a cache hit.
2. **LLM calls**: always strict structured outputs with Pydantic models; never free-form JSON.
3. **Parsing**: recipe sites are parsed via schema.org JSON-LD only; no per-site CSS selectors — the only exception is AllRecipes "featured tweaks".
4. **Env vars** (loaded from `.env`): `OPENAI_API_KEY`, `SCRAPEDO_TOKEN`, `BRIGHTDATA_SERP_KEY`.
5. **Simplicity**: working > clever. No abstractions until the second or third use.
