"""Download a book: python -m kirdaar.fetch dracula"""
import json
import sys

import httpx

from .book import BOOKS


def main(slug: str) -> None:
    config = json.loads((BOOKS / f"{slug}.json").read_text("utf-8"))
    r = httpx.get(config["url"], follow_redirects=True, timeout=90)
    r.raise_for_status()
    (BOOKS / config["epub"]).write_bytes(r.content)
    print(f"Saved {config['title']} ({len(r.content) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dracula")
