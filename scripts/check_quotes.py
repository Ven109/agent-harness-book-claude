"""Check that every quote in the book stands word for word in its source.

    python scripts/check_quotes.py      needs network access
"""
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SOURCES = json.loads((Path(__file__).parents[1] / "frontend/sources.json").read_text())


def plain(text: str) -> str:
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("\\%", "%"))


def check(item):
    key, source = item
    request = urllib.request.Request(source["url"], headers={"User-Agent": "quote-checker"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        page = plain(reply.read().decode("utf-8", "replace"))
    return [f"{key}#{name}" for name, quote in source["quotes"].items() if plain(quote) not in page]


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        missing = [m for found in pool.map(check, SOURCES.items()) for m in found]
    total = sum(len(s["quotes"]) for s in SOURCES.values())
    print(f"{total - len(missing)} of {total} quotes found in {len(SOURCES)} sources")
    if missing:
        sys.exit("not found: " + ", ".join(missing))
