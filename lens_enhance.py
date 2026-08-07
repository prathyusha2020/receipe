from dotenv import load_dotenv
from openai import OpenAI

from models import EnhancedRecipe, Modification, Recipe, TweakAnalysis

load_dotenv()

client = OpenAI()
MODEL = "gpt-4o-mini"

EXTRACT_SYSTEM = """\
You analyze community tweaks on a recipe. Cluster them into distinct modifications.

Rules:
- Merge duplicate suggestions into one modification listing ALL supporting tweak indices in source_indices.
- source_indices refer to the [n] numbers in the input; only use indices that exist.
- Ignore pure praise or complaints with no actionable change.
- Never invent a change that is not explicitly stated in a tweak.
- confidence is 0..1: how clearly and consistently the tweaks support the modification.\
"""

APPLY_SYSTEM = """\
You apply a list of vetted modifications to a base recipe.

Rules:
- Apply every modification; every change you make must appear as one entry in changelog.
- Do not add any ingredient, step, or detail that is not in the base recipe or the modifications.
- Keep everything from the base recipe that no modification touches, unchanged and in order.\
"""


def extract_modifications(tweaks: list[str]) -> TweakAnalysis:
    numbered = "\n".join(f"[{i}] {t}" for i, t in enumerate(tweaks))
    completion = client.beta.chat.completions.parse(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": EXTRACT_SYSTEM},
            {"role": "user", "content": numbered},
        ],
        response_format=TweakAnalysis,
    )
    return completion.choices[0].message.parsed


def verify(analysis: TweakAnalysis, tweaks: list[str]) -> list[str]:
    problems = []
    seen_pairs = set()
    for i, mod in enumerate(analysis.modifications):
        label = f"mod[{i}] ({mod.kind}: {mod.target})"
        bad = [n for n in mod.source_indices if not 0 <= n < len(tweaks)]
        if bad:
            problems.append(f"{label}: out-of-range source_indices {bad}")
        if not mod.source_indices:
            problems.append(f"{label}: empty source_indices")
        if mod.confidence < 0.5:
            problems.append(f"{label}: low confidence {mod.confidence:.2f}")
        pair = (mod.kind, mod.target.lower())
        if pair in seen_pairs:
            problems.append(f"{label}: duplicate (kind, target) pair")
        seen_pairs.add(pair)
    for problem in problems:
        print(f"verify: {problem}")
    return problems


def apply_modifications(recipe: Recipe, mods: list[Modification]) -> EnhancedRecipe:
    kept = [m for m in mods if m.confidence >= 0.6 and len(m.source_indices) >= 2]
    if not kept:
        return EnhancedRecipe(
            title=recipe.title,
            ingredients=recipe.ingredients,
            steps=recipe.steps,
            changelog=[],
        )

    completion = client.beta.chat.completions.parse(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": APPLY_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Base recipe:\n{recipe.model_dump_json(indent=2)}\n\n"
                    f"Modifications:\n"
                    + "\n".join(m.model_dump_json() for m in kept)
                ),
            },
        ],
        response_format=EnhancedRecipe,
    )
    return completion.choices[0].message.parsed


if __name__ == "__main__":
    from fetch import fetch
    from parse import extract_tweaks, parse_jsonld, to_recipe

    url = "https://www.allrecipes.com/recipe/20144/banana-banana-bread/"
    html = fetch(url)
    recipe = to_recipe(parse_jsonld(html), url, "allrecipes")
    recipe.tweaks = extract_tweaks(html)
    print(recipe, "\n")

    analysis = extract_modifications(recipe.tweaks)
    for mod in analysis.modifications:
        print(f"- {mod.kind}: {mod.target} -> {mod.change}"
              f" (conf {mod.confidence:.2f}, sources {mod.source_indices})")
    print()
    verify(analysis, recipe.tweaks)

    enhanced = apply_modifications(recipe, analysis.modifications)
    print(f"\n{enhanced.title}")
    print("changelog:")
    for entry in enhanced.changelog:
        print(f"  * {entry}")
