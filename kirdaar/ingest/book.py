"""Use ingested data in place of a hand-written book file: IngestedBook("crime") works like Book("dracula")."""
import json
from dataclasses import replace
from pathlib import Path

from ..book import BOOKS, Book
from ..epub import Segment
from .text import read_book, spoken


def overlay(base, top):
    """`top` wins; dictionaries are joined, and a value of null takes the entry out."""
    if not (isinstance(base, dict) and isinstance(top, dict)):
        return top
    joined = base | {k: overlay(base.get(k), v) for k, v in top.items()}
    return {k: v for k, v in joined.items() if v is not None}


class IngestedBook(Book):
    def __init__(self, slug: str, folder: Path = BOOKS):
        self.config = json.loads((folder / f"{slug}.auto.json").read_text("utf-8"))
        reviewed = folder / f"{slug}.json"  # corrections and choices made by a person, laid over the machine's
        if reviewed.exists():
            self.config = overlay(self.config, json.loads(reviewed.read_text("utf-8")))
        whole: dict[int, list[Segment]] = {}
        for s in read_book(folder / self.config["epub"]):
            whole.setdefault(s.chapter, []).append(s)
        self.whole = whole
        self.segments = []
        for u in self.config["units"]:
            sources = whole[u["chapter"]]
            source = next(s for s in sources if s.id == u["id"]) if u["kind"] == "document" else sources[0]
            start = u.get("first", 1) - 1
            self.segments.append(Segment(u["id"], u["chapter"], u["title"], source.paragraphs[start:start + u["paragraphs"]]))
        self.characters = self.config["characters"]

    def reading(self, chapter: int) -> list[dict]:
        """The whole chapter as printed, not cut into scenes, and also past the last one ingested."""
        return [{"title": s.title if self.config.get("documents") else "", "paragraphs": s.paragraphs}
                for s in self.whole[chapter]]

    def check(self, character: str, chapter: int) -> None:
        super().check(character, chapter)
        if chapter > self.characters[character].get("to_chapter", chapter):
            raise ValueError(f"{character} cannot be talked to after chapter {self.characters[character]['to_chapter']}")

    def people(self, chapter: int) -> list[dict]:
        """Who can be talked to at the end of this chapter: the dead cannot."""
        last = self.config["last_supported_chapter"]
        return [{"id": c, "name": self.name(c, chapter), "opening": self.opening(c, chapter)}
                for c, p in self.characters.items() if p["from_chapter"] <= chapter <= p.get("to_chapter", last)]

    def known(self, character: str, chapter: int) -> list[Segment]:
        """What the character knows, in story order. A partly known unit has its own id, "13.4:5-9,h12":
        paragraphs 5 to 9 whole, and of 12 only the words spoken aloud."""
        self.check(character, chapter)
        person, found = self.characters[character], []
        for s in self.segments:
            if s.chapter > chapter:
                continue
            if person["knows"].get(s.id, 10**6) <= chapter:
                found.append(s)
                continue
            parts = sorted([(a, b, "") for a, b, when in person.get("witnessed", {}).get(s.id, []) if when <= chapter]
                           + [(a, b, "h") for a, b, when in person.get("heard", {}).get(s.id, []) if when <= chapter])
            if parts:
                found.append(replace(
                    s, id=f"{s.id}:" + ",".join(f"{h}{a}-{b}" for a, b, h in parts),
                    title=f"{s.title} (only what you saw, heard or were told yourself)",
                    paragraphs=[spoken(p) if h else p for a, b, h in parts for p in s.paragraphs[a - 1:b]]))
        return found
