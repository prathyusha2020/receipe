import hashlib
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

CACHE_DIR = Path("cache")
SCRAPEDO_API = "https://api.scrape.do/"


def sha16(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def fetch(url: str) -> str:
    cache_path = CACHE_DIR / f"{sha16(url)}.html"
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8")

    response = httpx.get(
        SCRAPEDO_API,
        params={"url": url, "token": os.environ["SCRAPEDO_TOKEN"]},
        timeout=60,
    )
    response.raise_for_status()

    CACHE_DIR.mkdir(exist_ok=True)
    cache_path.write_text(response.text, encoding="utf-8")
    return response.text


if __name__ == "__main__":
    html = fetch("https://httpbin.co/anything")
    print(f"{len(html)} chars")
    print(html[:500])
