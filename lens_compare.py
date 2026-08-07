from dotenv import load_dotenv
from openai import OpenAI

from models import Comparison, Recipe

load_dotenv()

client = OpenAI()
MODEL = "gpt-4o-mini"

COMPARE_SYSTEM = """\
You compare two versions of the same dish from different sites.

Rules:
- Report substantive differences only.
- Unit conversions and wording differences are cosmetic; skip them unless they change the dish.
- For each difference, explain its effect on the finished dish (texture, flavor, structure, timing).
- a_value describes recipe A, b_value describes recipe B.
- The summary is 2-3 sentences: which version differs in character and how.\
"""


def compare(a: Recipe, b: Recipe) -> Comparison:
    completion = client.beta.chat.completions.parse(
        model=MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": COMPARE_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Recipe A ({a.source}):\n{a.model_dump_json(indent=2)}\n\n"
                    f"Recipe B ({b.source}):\n{b.model_dump_json(indent=2)}"
                ),
            },
        ],
        response_format=Comparison,
    )
    return completion.choices[0].message.parsed


if __name__ == "__main__":
    from fetch import fetch
    from parse import parse_jsonld, to_recipe

    url_a = "https://www.allrecipes.com/recipe/20144/banana-banana-bread/"
    url_b = "https://sallysbakingaddiction.com/best-banana-bread-recipe/"
    a = to_recipe(parse_jsonld(fetch(url_a)), url_a, "allrecipes")
    b = to_recipe(parse_jsonld(fetch(url_b)), url_b, "sallys")

    result = compare(a, b)
    for d in result.differences:
        print(f"[{d.significance:10}] {d.dimension}: {d.a_value}  vs  {d.b_value}")
        print(f"             {d.why_it_matters}")
    print(f"\nsummary: {result.summary}")
