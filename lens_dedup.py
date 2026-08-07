import re

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI

from models import DuplicateVerdict, Recipe

load_dotenv()

client = OpenAI()
MODEL = "gpt-4o-mini"
EMBED_MODEL = "text-embedding-3-small"
SIMILARITY_THRESHOLD = 0.85

UNITS_RE = re.compile(
    r"\b(cups?|tablespoons?|tbsps?|teaspoons?|tsps?|grams?|g|kgs?|mls?|l|liters?"
    r"|ounces?|oz|pounds?|lbs?|pinch|dash|large|medium|small|sticks?|cans?|packages?)\b"
)
QUANTITY_RE = re.compile(r"[\d/.,()¼½¾⅓⅔⅛⅜⅝⅞-]+")

JUDGE_SYSTEM = """\
You judge whether two recipes for the same dish share lineage.

Same-dish recipes naturally share ingredients — that alone means nothing.
Judge shared lineage BEYOND what the dish requires:
- unusual ingredients both include
- identical odd ratios or quantities
- distinctive step order
- idiosyncratic phrasing repeated in both

Verdicts:
- independent: only the overlap the dish itself demands
- derivative: one clearly adapted from the other (or a common ancestor), with changes
- near_duplicate: essentially the same recipe republished

If both publication dates are present, set earlier_source to the source that
published first; otherwise null.\
"""


def fingerprint(recipe: Recipe) -> str:
    names = []
    for ingredient in recipe.ingredients:
        name = QUANTITY_RE.sub(" ", ingredient.lower())
        name = UNITS_RE.sub(" ", name)
        name = re.sub(r"\s+", " ", name).strip()
        if name:
            names.append(name)
    return "; ".join(sorted(names))


def candidate_pairs(recipes: list[Recipe]) -> list[tuple[int, int, float]]:
    """Embed fingerprints, return index pairs with cosine similarity > threshold."""
    response = client.embeddings.create(
        model=EMBED_MODEL, input=[fingerprint(r) for r in recipes]
    )
    vectors = np.array([item.embedding for item in response.data])
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    similarity = vectors @ vectors.T

    pairs = []
    for i in range(len(recipes)):
        for j in range(i + 1, len(recipes)):
            if similarity[i, j] > SIMILARITY_THRESHOLD:
                pairs.append((i, j, float(similarity[i, j])))
    return sorted(pairs, key=lambda p: -p[2])


def judge_pair(a: Recipe, b: Recipe) -> DuplicateVerdict:
    completion = client.beta.chat.completions.parse(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": JUDGE_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Recipe A ({a.source}, published {a.date_published or 'unknown'}):\n"
                    f"{a.model_dump_json(indent=2)}\n\n"
                    f"Recipe B ({b.source}, published {b.date_published or 'unknown'}):\n"
                    f"{b.model_dump_json(indent=2)}"
                ),
            },
        ],
        response_format=DuplicateVerdict,
    )
    return completion.choices[0].message.parsed


def audit(recipes: list[Recipe]) -> list[tuple[Recipe, Recipe, DuplicateVerdict]]:
    return [
        (recipes[i], recipes[j], judge_pair(recipes[i], recipes[j]))
        for i, j, _ in candidate_pairs(recipes)
    ]


def audit_report(verdicts: list[tuple[Recipe, Recipe, DuplicateVerdict]]) -> None:
    print(f"pairs checked: {len(verdicts)}")

    counts = {}
    for _, _, v in verdicts:
        counts[v.verdict] = counts.get(v.verdict, 0) + 1
    for kind, count in sorted(counts.items()):
        print(f"  {kind}: {count}")

    for a, b, v in verdicts:
        print(f"\n{a.source} vs {b.source}: {v.verdict}")
        print(f"  {v.reasoning}")
        if v.shared_signals:
            print(f"  signals: {', '.join(v.shared_signals)}")
        if v.verdict == "near_duplicate":
            if v.earlier_source:
                print(f"  published first: {v.earlier_source}")
            else:
                print("  published first: unknown (missing dates)")


if __name__ == "__main__":
    from fetch import fetch
    from parse import parse_jsonld, to_recipe

    urls = {
        "allrecipes": "https://www.allrecipes.com/recipe/20144/banana-banana-bread/",
        "sallys": "https://sallysbakingaddiction.com/best-banana-bread-recipe/",
        "simplyrecipes": "https://www.simplyrecipes.com/recipes/banana_bread/",
    }
    recipes = [
        to_recipe(parse_jsonld(fetch(url)), url, source)
        for source, url in urls.items()
    ]
    for r in recipes:
        print(r, "\n")

    audit_report(audit(recipes))
