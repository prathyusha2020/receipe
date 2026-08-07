import json
import os
import re
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
from dotenv import load_dotenv

from fetch import CACHE_DIR, sha16

load_dotenv()

BRIGHTDATA_API = "https://api.brightdata.com/request"
OUT_DIR = Path("out")

DOMAINS = [
    "seriouseats.com",
    "foodnetwork.com",
    "bbcgoodfood.com",
    "simplyrecipes.com",
]


def serp_markdown(search_url: str) -> str:
    cache_path = CACHE_DIR / f"{sha16(search_url)}.html"
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8")

    key = os.environ.get("BRIGHTDATA_SERP_KEY")
    if not key:
        raise RuntimeError("BRIGHTDATA_SERP_KEY is not set in .env")

    for _ in range(3):
        response = httpx.post(
            BRIGHTDATA_API,
            headers={"Authorization": f"Bearer {key}"},
            json={
                "zone": "serp_api1",
                "url": search_url,
                "format": "raw",
                "data_format": "markdown",
            },
            timeout=60,
        )
        response.raise_for_status()
        if response.text.strip():  # Bright Data sometimes returns an empty 200
            break
    else:
        raise RuntimeError(f"empty SERP response after 3 attempts: {search_url}")

    CACHE_DIR.mkdir(exist_ok=True)
    cache_path.write_text(response.text, encoding="utf-8")
    return response.text


def discover(query: str, site: str, limit: int = 10) -> list[str]:
    """Google-search `query` restricted to `site`, return result URLs."""
    search_url = f"https://www.google.com/search?q={quote(f'{query} site:{site}')}"
    markdown = serp_markdown(search_url)

    urls = re.findall(r"\((https?://[^)\s]+)\)", markdown)
    seen = []
    for url in urls:
        url = url.split("#")[0]
        host = urlparse(url).netloc
        if (host == site or host.endswith(f".{site}")) and url not in seen:
            seen.append(url)
    return seen[:limit]


def find_candidates(
    dish_query: str, domains: list[str] = DOMAINS, per_site: int = 5
) -> dict[str, list[str]]:
    """Search each domain for the dish, save the seed URLs to out/, return them."""
    seeds = {
        domain: discover(f"{dish_query} recipe", domain, limit=per_site)
        for domain in domains
    }

    OUT_DIR.mkdir(exist_ok=True)
    slug = re.sub(r"\W+", "_", dish_query.strip().lower())
    seeds_path = OUT_DIR / f"seeds_{slug}.json"
    seeds_path.write_text(
        json.dumps({"dish_query": dish_query, "seeds": seeds}, indent=2),
        encoding="utf-8",
    )
    print(f"saved {sum(len(u) for u in seeds.values())} seeds -> {seeds_path}")
    return seeds


if __name__ == "__main__":
    for domain, urls in find_candidates("banana bread").items():
        print(f"\n{domain}:")
        for url in urls:
            print(f"  {url}")
