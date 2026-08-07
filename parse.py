import json
import re
from html import unescape
from typing import Iterable, Iterator

from models import Recipe

JSONLD_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _iter_nodes(data) -> Iterator[dict]:
    if isinstance(data, list):
        for item in data:
            yield from _iter_nodes(item)
    elif isinstance(data, dict):
        yield data
        yield from _iter_nodes(data.get("@graph", []))


def _is_recipe(node: dict) -> bool:
    node_type = node.get("@type")
    if isinstance(node_type, list):
        return "Recipe" in node_type
    return node_type == "Recipe"


def parse_jsonld(html: str) -> dict | None:
    """Return the first schema.org Recipe node found in ld+json scripts, or None."""
    for raw in JSONLD_RE.findall(html):
        try:
            data = json.loads(raw.strip())
        except json.JSONDecodeError:
            continue
        for node in _iter_nodes(data):
            if _is_recipe(node):
                return node
    return None


def _steps(instructions) -> list[str]:
    if instructions is None:
        return []
    if isinstance(instructions, str):
        return [_clean(instructions)]
    out = []
    for item in instructions:
        if isinstance(item, str):
            out.append(_clean(item))
        elif isinstance(item, dict):
            if "itemListElement" in item:  # HowToSection
                out.extend(_steps(item["itemListElement"]))
            elif item.get("text"):
                out.append(_clean(item["text"]))
    return [s for s in out if s]


def _minutes(iso_duration) -> int | None:
    # "PT1H30M" -> 90; M before the T means months, so only look after it
    if not isinstance(iso_duration, str) or "T" not in iso_duration:
        return None
    time_part = iso_duration.split("T", 1)[1]
    hours = re.search(r"(\d+)H", time_part)
    minutes = re.search(r"(\d+)M", time_part)
    if not hours and not minutes:
        return None
    return int(hours.group(1) if hours else 0) * 60 + int(minutes.group(1) if minutes else 0)


def _servings(recipe_yield) -> str | None:
    if isinstance(recipe_yield, list):
        recipe_yield = recipe_yield[-1] if recipe_yield else None
    if recipe_yield is None:
        return None
    return _clean(str(recipe_yield)) or None


def to_recipe(jd: dict, url: str, source: str) -> Recipe:
    """Map a schema.org Recipe node to our Recipe model."""
    rating = jd.get("aggregateRating") or {}
    if not isinstance(rating, dict):
        rating = {}
    rating_count = rating.get("ratingCount") or rating.get("reviewCount")
    date_published = jd.get("datePublished")

    return Recipe(
        source=source,
        url=url,
        title=_clean(str(jd.get("name", ""))),
        ingredients=[_clean(i) for i in jd.get("recipeIngredient", []) if _clean(i)],
        steps=_steps(jd.get("recipeInstructions")),
        servings=_servings(jd.get("recipeYield")),
        total_time_min=_minutes(jd.get("totalTime")),
        rating=float(rating["ratingValue"]) if rating.get("ratingValue") else None,
        rating_count=int(rating_count) if rating_count else None,
        date_published=str(date_published)[:10] if date_published else None,
    )


TWEAK_DOM_RE = re.compile(
    r'<div[^>]*class="[^"]*ugc-review__text[^"]*"[^>]*>(.*?)</div>', re.DOTALL
)
TAG_RE = re.compile(r"<[^>]+>")


def _filter_tweaks(texts: Iterable[str]) -> list[str]:
    out = []
    for text in texts:
        if len(text) >= 20 and text not in out:
            out.append(text)
    return out


def extract_tweaks(html: str) -> list[str]:
    """AllRecipes featured tweaks: DOM review blocks, falling back to JSON-LD reviews."""
    tweaks = _filter_tweaks(
        _clean(TAG_RE.sub(" ", body)) for body in TWEAK_DOM_RE.findall(html)
    )
    if tweaks:
        return tweaks

    node = parse_jsonld(html) or {}
    reviews = node.get("review", [])
    if not isinstance(reviews, list):
        reviews = [reviews]
    return _filter_tweaks(
        _clean(str(r.get("reviewBody", ""))) for r in reviews if isinstance(r, dict)
    )


if __name__ == "__main__":
    from fetch import fetch

    url = "https://www.allrecipes.com/recipe/20144/banana-banana-bread/"
    node = parse_jsonld(fetch(url))
    print(to_recipe(node, url, "allrecipes"))
