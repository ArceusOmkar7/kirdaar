"""What each character knows at each chapter.

Two limits apply together: the reader's chapter, and the chapter at which this
character learned of a document. `knows` stores the second, and a document is
visible only once the reader has reached it. The same rule covers plot facts.
"""
import json
from pathlib import Path

from .epub import Segment, read_segments

BOOKS = Path(__file__).resolve().parent.parent / "books"


class Book:
    def __init__(self, slug: str, folder: Path = BOOKS):
        self.config = json.loads((folder / f"{slug}.json").read_text("utf-8"))
        epub = folder / self.config["epub"]
        if not epub.exists():
            raise FileNotFoundError(f"{epub} is missing. Run: python -m kirdaar.fetch {slug}")
        self.segments: list[Segment] = read_segments(epub, **self.config["headings"])
        self.characters = self.config["characters"]

    def check(self, character: str, chapter: int) -> None:
        if character not in self.characters:
            raise ValueError(f"Unknown character: {character}")
        first, last = self.characters[character]["from_chapter"], self.config["last_supported_chapter"]
        if not first <= chapter <= last:
            raise ValueError(f"{character} can be talked to from chapter {first} to {last}")

    def known(self, character: str, chapter: int) -> list[Segment]:
        """Documents this character knows, in story order."""
        self.check(character, chapter)
        knows = self.characters[character]["knows"]
        return [s for s in self.segments if s.id in knows and max(knows[s.id], s.chapter) <= chapter]

    def name(self, character: str, chapter: int) -> str:
        """The name in use at this point; a later one could itself be a spoiler."""
        self.check(character, chapter)
        person = self.characters[character]
        later = {int(k): v for k, v in person.get("renamed", {}).items() if int(k) <= chapter}
        return later[max(later)] if later else person["name"]

    def situation(self, character: str, chapter: int) -> str:
        self.check(character, chapter)
        moments = {int(k): v for k, v in self.characters[character]["situations"].items()}
        return moments[max(k for k in moments if k <= chapter)]

    def forbidden(self, character: str, chapter: int) -> list[dict]:
        """Plot facts this character must not reveal at this point."""
        self.check(character, chapter)
        return [f for f in self.config["facts"]
                if f["reader"] > chapter or f["knows"].get(character, 10**6) > chapter]
