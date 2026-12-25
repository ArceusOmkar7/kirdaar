"""Read each chapter: who is there in every paragraph, whose thoughts it tells, who speaks, where scenes change.

Prism answers these small questions one paragraph at a time. In trials 105B, asked for whole tables,
mixed people up, lost paragraphs and copied quotes wrongly. Code turns the answers into scenes.
A call sees only its own stretch of text and the names used up to that chapter.
"""
from dataclasses import asdict, dataclass, field

from ..epub import Segment
from .ask import TEXT, YES, Ask, obj
from .text import numbered, plain

LONGEST = 45, 3000   # paragraphs, words judged in one go
BEFORE, AFTER = 8, 2  # paragraphs shown around them for context
THERE = 0.9           # below this a person is not taken to be present...
BRIDGE = 0.8          # ...unless they are clearly there just before and just after
NEW_SCENE = 0.5
MOST_PEOPLE = 12

HEADING = obj(writer=TEXT, addressee=TEXT, kept_in=TEXT, undelivered=YES)


@dataclass
class Unit:
    """A document or a scene. Its paragraphs are numbered from 1."""
    id: str
    chapter: int
    kind: str  # "document" or "scene"
    title: str
    paragraphs: list[str]
    first: int = 1  # place of its first paragraph in the segment it was cut from
    writer: str = ""
    addressee: str = ""
    kept_in: str = ""  # whose diary a cutting was pasted into
    undelivered: bool = False
    place: str = ""
    time: str = ""
    summary: str = ""
    rows: list[dict] = field(default_factory=list)  # one per paragraph

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)

    def about(self) -> dict:
        """What is stored: everything but the text, which stays in the EPUB."""
        d = asdict(self)
        d["words"] = len(self.text.split())
        d["paragraphs"] = len(d.pop("paragraphs"))
        d.pop("rows")
        return {k: v for k, v in d.items() if v not in ("", False)}


def label(person: dict, chapter: int) -> str:
    """How a person is named in a question: only by names in use up to this chapter."""
    names = [n for n, c in person["names"].items() if c <= chapter]
    main = person["name"] if person["name"] in names else names[0]
    also = [n for n in names if n != main][:5] + [f"“{d}”" for d in person.get("described", [])[:2]]
    return main + (f" (also {', '.join(also)})" if also else "")


def named(cast: dict, text: str, chapter: int) -> list[str]:
    """People named in a text, most often named first."""
    text = f" {plain(text)} "
    hits = {pid: sum(text.count(f" {plain(n)} ") for n, c in p["names"].items() if c <= chapter)
            for pid, p in cast.items()}
    return sorted((p for p, n in hits.items() if n), key=lambda p: -hits[p])


def who_is(cast: dict, name: str) -> str:
    """The person meant by a name the model gave, or "" if it is not exactly one person."""
    hits = {pid for pid, p in cast.items() if plain(name) and plain(name) in {plain(n) for n in p["names"]}}
    if not hits:  # "Dr. Seward of Purfleet" contains "Dr. Seward"; prefer the longest name inside
        inside = {(len(n), pid) for pid, p in cast.items() for n in p["names"] if f" {plain(n)} " in f" {plain(name)} "}
        longest = max((size for size, _ in inside), default=0)
        hits = {pid for size, pid in inside if size == longest}
    return hits.pop() if len(hits) == 1 else ""


def windows(paragraphs: list[str]) -> list[tuple[int, int]]:
    out, first, words = [], 1, 0
    for n, p in enumerate(paragraphs, 1):
        size = len(p.split())
        if n > first and (n - first >= LONGEST[0] or words + size > LONGEST[1]):
            out.append((first, n - 1))
            first, words = n, 0
        words += size
    return [*out, (first, len(paragraphs))]


def heading(ask: Ask, s: Segment, cast: dict) -> dict:
    h = ask.json("heading", s.id, "You index the documents in a novel. Use only the words given.", (
        "writer: the name of who wrote this document. addressee: the name of who it is sent to, or \"\" for a diary, log or "
        "newspaper. kept_in: if the heading says that it was pasted or copied into somebody's diary, that person's name, "
        "else \"\". undelivered: true only if the words say that the addressee did not receive or open it.\n\n"
        f"HEADING: {s.title}\nSTART: {' '.join(s.text.split()[:90])}\nEND: {' '.join(s.text.split()[-30:])}"),
        HEADING, "none", 300)
    # A writer who is not in the cast (a firm, say) keeps the printed name and gets no knowledge.
    return {"writer": who_is(cast, h["writer"]) or h["writer"], "addressee": who_is(cast, h["addressee"]) or h["addressee"],
            "kept_in": who_is(cast, h["kept_in"]), "undelivered": h["undelivered"]}


def observe(ask: Ask, s: Segment, cast: dict, writer: str = "") -> list[dict]:
    """One row for each paragraph: {there: {person: p}, mind: {person|nobody|narrator: p}, speaks: {...}, new: p, unseen: p}"""
    rows, there = [], []
    for first, last in windows(s.paragraphs):
        a, b = max(1, first - BEFORE), min(len(s.paragraphs), last + AFTER)
        shown = s.paragraphs[a - 1:b]
        people = list(dict.fromkeys([*([writer] if writer in cast else []), *there,
                                     *named(cast, " ".join(shown), s.chapter)]))[:MOST_PEOPLE]
        labels = {p: label(cast[p], s.chapter) for p in people}
        kind = (f"A document by {labels.get(writer, writer)}. \"I\" is the writer." if writer
                else "Part of a chapter of a novel.")
        questions: dict = {}
        for n in range(first, last + 1):
            for i, p in enumerate(people):
                questions[f"{n}.{i}"] = (
                    f"At paragraph [{n}], is {labels[p]} bodily there, awake, and able to see or hear what happens? "
                    f"Answer no if only mentioned, remembered, dreamt of, written to, or somewhere else.")
            questions[f"{n}.mind"] = {
                "ask": f"Paragraph [{n}]: does it tell something that only one person can know?",
                "options": {"nobody": "no: anyone there could see or hear everything it tells",
                            **{p: f"private thoughts, feelings, memories or solitary actions of {labels[p]}" for p in people},
                            "narrator": "the narrator tells the reader something that no one there knows"}}
            questions[f"{n}.speaks"] = {
                "ask": f"Who speaks aloud in paragraph [{n}]?",
                "options": {"nobody": "no one speaks aloud, or the quoted words are only thought",
                            **{p: labels[p] for p in people}, "other": "someone else"}}
            questions[f"{n}.new"] = (f"Does a new scene begin at paragraph [{n}], because the place changes or time jumps "
                                     f"compared with paragraph [{n - 1}]?")
            questions[f"{n}.unseen"] = (f"Does paragraph [{n}] say something that the people in it do not know or do not "
                                        f"notice at that moment, told only to the reader?")
        answers = ask.judge("observe", f"{s.id}-{first}", f"{kind} Paragraphs are numbered.\n{numbered(shown, a)}", questions, 240)
        for n in range(first, last + 1):
            rows.append({"there": {p: answers[f"{n}.{i}"] for i, p in enumerate(people)},
                         **{k: answers[f"{n}.{k}"] for k in ("mind", "speaks", "new", "unseen")}})
        there = [p for p in people if rows[-1]["there"][p] >= BRIDGE]
    return rows


def present(rows: list[dict], person: str) -> set[int]:
    """Paragraphs (from 1) where the person is there. A single doubtful line between clear ones counts."""
    p = [r["there"].get(person, 0) for r in rows]
    sure = {n for n, x in enumerate(p, 1) if x >= THERE}
    return sure | {n for n, x in enumerate(p, 1) if x >= BRIDGE and n - 1 in sure and n + 1 in sure}


def cut_scenes(rows: list[dict], words: list[int], least: tuple[int, int] = (3, 120)) -> list[int]:
    """First paragraph of each scene: a new place or time, or a lasting change in who is there."""
    here = {p: present(rows, p) for r in rows for p in r["there"]}
    size = len(rows)
    starts = [1]
    for n in range(2, size + 1):
        before, after = range(max(1, n - 3), n), range(n, min(size, n + 2) + 1)
        changed = any((all(m in at for m in before) and not any(m in at for m in after))
                      or (all(m in at for m in after) and not any(m in at for m in before)) for at in here.values())
        if ((rows[n - 1]["new"] >= NEW_SCENE or changed) and n - starts[-1] >= least[0]
                and sum(words[starts[-1] - 1:n - 1]) >= least[1]):
            starts.append(n)
    if len(starts) > 1 and sum(words[starts[-1] - 1:]) < least[1]:
        starts.pop()
    return starts


def units_of(ask: Ask, s: Segment, cast: dict, documents: bool) -> list[Unit]:
    if documents:
        head = heading(ask, s, cast)
        return [Unit(s.id, s.chapter, "document", s.title, s.paragraphs, **head,
                     rows=observe(ask, s, cast, head["writer"]))]
    rows = observe(ask, s, cast)
    starts = cut_scenes(rows, [len(p.split()) for p in s.paragraphs])
    ends = [*(n - 1 for n in starts[1:]), len(s.paragraphs)]
    return [Unit(f"{s.chapter}.{k}", s.chapter, "scene", "", s.paragraphs[a - 1:b], a, rows=rows[a - 1:b])
            for k, (a, b) in enumerate(zip(starts, ends), 1)]
