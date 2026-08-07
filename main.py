import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

import db
from discover import find_candidates
from fetch import fetch, sha16
from lens_compare import compare
from lens_dedup import audit, audit_report
from lens_enhance import apply_modifications, extract_modifications, verify
from models import Recipe
from parse import extract_tweaks, parse_jsonld, to_recipe

OUT_DIR = Path("out")


def source_of(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def load_recipe(url: str, source: str | None = None) -> Recipe | None:
    html = fetch(url)
    node = parse_jsonld(html)
    if node is None:
        return None
    recipe = to_recipe(node, url, source or source_of(url))
    recipe.tweaks = extract_tweaks(html)
    return recipe


def seed_urls(seeds_path: str) -> list[tuple[str, str]]:
    data = json.loads(Path(seeds_path).read_text(encoding="utf-8"))
    return [(domain, url) for domain, urls in data["seeds"].items() for url in urls]


def cmd_discover(args):
    find_candidates(args.dish)


def cmd_scrape(args):
    conn = db.connect()
    OUT_DIR.mkdir(exist_ok=True)
    saved = 0
    for domain, url in seed_urls(args.seeds):
        recipe = load_recipe(url, domain)
        if recipe is None:
            print(f"skip (no recipe JSON-LD): {url}")
            continue
        (OUT_DIR / f"{sha16(url)}.json").write_text(
            recipe.model_dump_json(indent=2), encoding="utf-8"
        )
        db.save_recipe(conn, recipe)
        saved += 1
        print(f"saved: {recipe.title} [{domain}]")
    print(f"\n{saved} recipes -> out/*.json + {db.DB_PATH}")


def cmd_enhance(args):
    recipe = load_recipe(args.url)
    if recipe is None:
        raise SystemExit(f"no recipe JSON-LD at {args.url}")
    print(recipe, "\n")

    analysis = extract_modifications(recipe.tweaks)
    for mod in analysis.modifications:
        print(f"- {mod.kind}: {mod.target} -> {mod.change}"
              f" (conf {mod.confidence:.2f}, sources {mod.source_indices})")
    print()
    if not verify(analysis, recipe.tweaks):
        print("verify: no problems")

    enhanced = apply_modifications(recipe, analysis.modifications)
    print(f"\n{enhanced.title}")
    print("ingredients:")
    for ingredient in enhanced.ingredients:
        print(f"  - {ingredient}")
    print("changelog:")
    for entry in enhanced.changelog:
        print(f"  * {entry}")


def cmd_compare(args):
    a, b = load_recipe(args.a), load_recipe(args.b)
    if a is None or b is None:
        raise SystemExit("no recipe JSON-LD at one of the URLs")
    result = compare(a, b)
    for d in result.differences:
        print(f"[{d.significance:10}] {d.dimension}: {d.a_value}  vs  {d.b_value}")
        print(f"             {d.why_it_matters}")
    print(f"\nsummary: {result.summary}")


def cmd_audit(args):
    recipes = []
    for domain, url in seed_urls(args.seeds):
        recipe = load_recipe(url, domain)
        if recipe is None:
            print(f"skip (no recipe JSON-LD): {url}")
            continue
        recipes.append(recipe)
    print(f"auditing {len(recipes)} recipes\n")
    audit_report(audit(recipes))


def main():
    parser = argparse.ArgumentParser(prog="recipe", description="Recipe scraping + LLM lenses")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("discover", help="SERP search -> seeds json")
    p.add_argument("--dish", required=True)
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("scrape", help="fetch+parse seeds -> out/*.json + sqlite")
    p.add_argument("--seeds", required=True)
    p.set_defaults(func=cmd_scrape)

    p = sub.add_parser("enhance", help="lens 1: apply community tweaks")
    p.add_argument("--url", required=True)
    p.set_defaults(func=cmd_enhance)

    p = sub.add_parser("compare", help="lens 2: cross-site diff")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("audit", help="lens 3: near-duplicate audit")
    p.add_argument("--seeds", required=True)
    p.set_defaults(func=cmd_audit)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
