"""Smoke test: run the full chain against one AllRecipes URL, print pass/fail per check."""
import sys

import db
from discover import discover
from fetch import CACHE_DIR, fetch, sha16
from lens_compare import compare
from lens_dedup import candidate_pairs, judge_pair
from lens_enhance import apply_modifications, extract_modifications, verify
from models import Comparison, EnhancedRecipe
from parse import extract_tweaks, parse_jsonld, to_recipe

URL = "https://www.allrecipes.com/recipe/10813/best-chocolate-chip-cookies/"

S = {}  # shared state between checks
failed = []


def check(name, fn):
    try:
        detail = fn()
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))
    except Exception as e:
        failed.append(name)
        print(f"FAIL  {name}  ({type(e).__name__}: {e})")


def c_discover():
    urls = discover("chocolate chip cookies recipe", "allrecipes.com")
    assert urls, "no allrecipes.com URLs from SERP"
    return f"{len(urls)} urls"


def c_fetch():
    S["html"] = fetch(URL)
    assert len(S["html"]) > 10_000, f"suspiciously small page: {len(S['html'])} chars"
    return f"{len(S['html'])} chars"


def c_cache():
    path = CACHE_DIR / f"{sha16(URL)}.html"
    assert path.exists(), "cache file missing after fetch"
    assert fetch(URL) == S["html"], "cache hit returned different content"
    return path.name


def c_parse():
    S["node"] = parse_jsonld(S["html"])
    assert S["node"] is not None, "no Recipe node in JSON-LD"
    return None


def c_recipe():
    r = to_recipe(S["node"], URL, "allrecipes")
    assert r.title, "empty title"
    assert len(r.ingredients) >= 5, f"only {len(r.ingredients)} ingredients"
    assert r.steps, "no steps"
    assert r.date_published, "no date_published"
    S["recipe"] = r
    return f"{r.title!r}, {len(r.ingredients)} ingredients, published {r.date_published}"


def c_tweaks():
    S["recipe"].tweaks = extract_tweaks(S["html"])
    assert S["recipe"].tweaks, "no tweaks extracted"
    return f"{len(S['recipe'].tweaks)} tweaks"


def c_db():
    conn = db.connect()
    db.save_recipe(conn, S["recipe"])
    loaded = [r for r in db.load_recipes(conn) if r.url == URL]
    assert loaded and loaded[0] == S["recipe"], "db round-trip mismatch"
    return None


def c_extract_mods():
    S["analysis"] = extract_modifications(S["recipe"].tweaks)
    assert S["analysis"].modifications, "no modifications extracted"
    return f"{len(S['analysis'].modifications)} modifications"


def c_verify():
    problems = verify(S["analysis"], S["recipe"].tweaks)
    return f"{len(problems)} problems reported"


def c_apply():
    enhanced = apply_modifications(S["recipe"], S["analysis"].modifications)
    assert isinstance(enhanced, EnhancedRecipe)
    kept = [m for m in S["analysis"].modifications
            if m.confidence >= 0.6 and len(m.source_indices) >= 2]
    if kept:
        assert enhanced.changelog, "mods survived the filter but changelog is empty"
    S["enhanced"] = enhanced
    return f"{len(kept)} mods applied, {len(enhanced.changelog)} changelog entries"


def c_compare():
    variant = S["recipe"].model_copy(update={
        "source": "enhanced",
        "ingredients": S["enhanced"].ingredients,
        "steps": S["enhanced"].steps,
    })
    result = compare(S["recipe"], variant)
    assert isinstance(result, Comparison) and result.summary, "no summary"
    return f"{len(result.differences)} differences"


def c_dedup_stage1():
    S["clone"] = S["recipe"].model_copy(update={
        "source": "copycat", "url": "https://copycat.example/cookies",
        "date_published": "2020-01-01",
    })
    pairs = candidate_pairs([S["recipe"], S["clone"]])
    assert len(pairs) == 1, f"expected 1 candidate pair, got {len(pairs)}"
    return f"similarity {pairs[0][2]:.3f}"


def c_dedup_stage2():
    v = judge_pair(S["recipe"], S["clone"])
    assert v.verdict in ("near_duplicate", "derivative"), f"clone judged {v.verdict}"
    assert v.earlier_source == "allrecipes", f"earlier_source={v.earlier_source}"
    return f"{v.verdict}, first: {v.earlier_source}"


if __name__ == "__main__":
    check("discover (SERP)", c_discover)
    check("fetch", c_fetch)
    check("cache hit", c_cache)
    check("parse_jsonld", c_parse)
    check("to_recipe", c_recipe)
    check("extract_tweaks", c_tweaks)
    check("db round-trip", c_db)
    check("enhance: extract_modifications", c_extract_mods)
    check("enhance: verify", c_verify)
    check("enhance: apply_modifications", c_apply)
    check("compare", c_compare)
    check("dedup: candidate_pairs", c_dedup_stage1)
    check("dedup: judge_pair", c_dedup_stage2)

    total = 13
    print(f"\n{total - len(failed)}/{total} passed")
    sys.exit(1 if failed else 0)
