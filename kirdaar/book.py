"""What each character knows at each chapter.

Two limits apply together: the reader's chapter, and the chapter at which this
character learned of a document. `knows` stores the second, and a document is
visible only once the reader has reached it. The same rule covers plot facts.

`witnessed` covers a document the character has not read, but whose events they
partly lived through or were told of: [first paragraph, last paragraph, chapter].
Dr. Seward alone records the night Mina is attacked, for example. The evidence
for every entry is in docs/<book>-knowledge.md.
"""
import json
from dataclasses import replace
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
        """Documents this character knows, in story order.

        A partly known document has its own id, such as "21.1:43-54,56-64", so that
        nothing prepared from the whole document can be mistaken for it."""
        self.check(character, chapter)
        knows = self.characters[character]["knows"]
        witnessed = self.characters[character].get("witnessed", {})
        found = []
        for s in self.segments:
            if s.chapter > chapter:
                continue
            if knows.get(s.id, 10**6) <= chapter:
                found.append(s)
            elif parts := [(a, b) for a, b, when in witnessed.get(s.id, []) if when <= chapter]:
                found.append(replace(
                    s, id=f"{s.id}:" + ",".join(f"{a}-{b}" for a, b in parts),
                    title=f"{s.title} (only what you saw, heard or were told yourself)",
                    paragraphs=[p for a, b in parts for p in s.paragraphs[a - 1:b]]))
        return found

    def name(self, character: str, chapter: int) -> str:
        """The name in use at this point; a later one could itself be a spoiler."""
        self.check(character, chapter)
        person = self.characters[character]
        later = {int(k): v for k, v in person.get("renamed", {}).items() if int(k) <= chapter}
        return later[max(later)] if later else person["name"]

    def situation(self, character: str, chapter: int) -> str:
        return self._latest(character, "situations", chapter)

    def opening(self, character: str, chapter: int) -> dict[str, str]:
        """The character's first line at this point, in every language."""
        return self._latest(character, "openings", chapter)

    def life(self, character: str, chapter: int) -> list[str]:
        """What nobody forgets about themselves, so it is never left to searching."""
        self.check(character, chapter)
        return [text for since, text in self.characters[character]["life"] if since <= chapter]

    def secrets(self, character: str, chapter: int) -> list[tuple[str, str]]:
        """What they are hiding just now, and how they behave when someone comes near it."""
        self.check(character, chapter)
        return [(what, manner) for first, last, what, manner in self.characters[character].get("secrets", [])
                if first <= chapter <= last]

    def opening_mood(self, character: str, chapter: int) -> str:
        return self._latest(character, "opening_moods", chapter)

    def _latest(self, character: str, field: str, chapter: int):
        self.check(character, chapter)
        moments = {int(k): v for k, v in self.characters[character][field].items()}
        return moments[max(k for k in moments if k <= chapter)]

    def people(self, chapter: int) -> list[dict]:
        """Who can be talked to at the end of this chapter."""
        if chapter > self.config["last_supported_chapter"]:
            return []
        return [{"id": c, "name": self.name(c, chapter), "opening": self.opening(c, chapter)}
                for c, person in self.characters.items() if person["from_chapter"] <= chapter]

    def reading(self, chapter: int) -> list[dict]:
        """The chapter as the reader sees it."""
        return [{"title": s.title, "paragraphs": s.paragraphs} for s in self.segments if s.chapter == chapter]

    def forbidden(self, character: str, chapter: int) -> list[dict]:
        """Plot facts this character must not reveal at this point."""
        self.check(character, chapter)
        return [f for f in self.config["facts"]
                if f["reader"] > chapter or f["knows"].get(character, 10**6) > chapter]
