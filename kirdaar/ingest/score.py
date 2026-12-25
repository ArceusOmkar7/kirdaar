"""Compare ingested knowledge with a hand-written map: python -m kirdaar.ingest.score dracula

The two kinds of error are reported apart. Something wrongly granted, or granted too early, can spoil
the book. Something missed only makes the character forget. The map is read here and nowhere else in the pipeline.
"""
import json
import sys

from ..book import BOOKS
from ..epub import read_segments
from .book import IngestedBook
from .text import ranges

NEVER = 10**6


def known(person: dict, sizes: dict[str, int], heard: bool = False) -> dict[tuple[str, int], int]:
    """(document, paragraph) -> chapter learned, from `knows` and `witnessed`, and `heard` if asked."""
    out = {(u, n): c for u, c in person["knows"].items() for n in range(1, sizes.get(u, 0) + 1)}
    for table in ("witnessed", "heard") if heard else ("witnessed",):
        for u, parts in person.get(table, {}).items():
            for a, b, c in parts:
                for n in range(a, b + 1):
                    out[u, n] = min(c, out.get((u, n), NEVER))
    return out


def compare(ours: dict, theirs: dict, sizes: dict[str, int], words: dict, last: int) -> dict:
    """Paragraph by paragraph, each error with its unit, paragraphs, and both chapters."""
    mine, right = known(ours, sizes, heard=True), known(theirs, sizes)
    bins: dict[str, dict] = {"right": {}, "missed": {}, "late": {}, "wrongly_granted": {}, "too_early": {}}
    for key in {**mine, **right}:
        a, b = mine.get(key, NEVER), right.get(key, NEVER)
        if min(a, b) > last or int(key[0].split(".")[0]) > last:
            continue
        kind = ("right" if a == b else "missed" if a > last else "wrongly_granted" if b > last
                else "too_early" if a < b else "late")
        bins[kind].setdefault((key[0], a, b), []).append(key[1])
    show = lambda c: None if c == NEVER else c
    return {kind: {"documents": len({u for u, *_ in found}),
                   "paragraphs": sum(map(len, found.values())),
                   "words": sum(words[u, n] for (u, *_), ns in found.items() for n in ns),
                   **({} if kind == "right" else {"where": [
                       {"unit": u, "paragraphs": ranges(ns), "ours": show(a), "map": show(b)}
                       for (u, a, b), ns in sorted(found.items(), key=lambda x: [int(i) for i in x[0][0].split(".")])]})}
            for kind, found in bins.items()}


def main():
    slug = sys.argv[1] if len(sys.argv) > 1 else "dracula"
    hand = json.loads((BOOKS / (sys.argv[2] if len(sys.argv) > 2 else f"{slug}.json")).read_text("utf-8"))
    book = IngestedBook(slug)
    segments = read_segments(BOOKS / hand["epub"], **hand["headings"])
    last = min(hand["last_supported_chapter"], book.config["last_supported_chapter"])
    sizes = {s.id: len(s.paragraphs) for s in segments}
    words = {(s.id, n): len(p.split()) for s in segments for n, p in enumerate(s.paragraphs, 1)}
    result = {}
    for name, theirs in hand["characters"].items():
        # Match people by a name both files use, not by id.
        match = [p for p in book.characters.values() if {p["name"], *p.get("renamed", {}).values()}
                 & {theirs["name"], *theirs.get("renamed", {}).values()}]
        result[name] = compare(match[0], theirs, sizes, words, last) if match else "not found among the characters"
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
