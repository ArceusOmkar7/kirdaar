"""What makes a character worth talking to: rank, voice, plot facts they know, and where they are now."""
import re

from .ask import NUMBER, TEXT, Ask, many, obj
from .know import SURE
from .read import Unit, label, windows
from .text import QUOTED, find_quote, nearest_quote, numbered, spoken

OWN_WORDS, KNOWN_WORDS = 150, 600  # enough of a voice, and enough to talk about
LANGUAGES = "en", "hi", "mr", "gu"
SPEAKERS = {"man": {"en": "ratan", "hi": "shubh", "mr": "ratan", "gu": "ratan"},
            "woman": {"en": "ishita", "hi": "priya", "mr": "priya", "gu": "priya"}}


class Memory:
    """The paragraphs a person knows, from grants."""
    def __init__(self, units: list[Unit], given: list[dict], person: str):
        self.units = {u.id: u for u in units}
        self.when: dict[tuple[str, int], int] = {}   # (unit, paragraph) -> chapter, whole
        self.heard: dict[tuple[str, int], int] = {}  # the same, speech only
        for g in given:
            if g["who"] == person:
                into = self.when if g["form"] == "whole" else self.heard
                for a, b in g["paragraphs"]:
                    for n in range(a, b + 1):
                        into[g["unit"], n] = min(g["chapter"], into.get((g["unit"], n), 10**6))

    def passages(self, chapter: int, new: bool = False) -> list[str]:
        """What they know at a chapter, in story order; or only what they learn in it."""
        fits = (lambda c: c == chapter) if new else (lambda c: c <= chapter)
        out = []
        for u in self.units.values():
            for n, p in enumerate(u.paragraphs, 1):
                if fits(self.when.get((u.id, n), 10**6)):
                    out.append(p)
                elif fits(self.heard.get((u.id, n), 10**6)) and not self.when.get((u.id, n), 10**6) <= chapter:
                    out.append(spoken(p))
        return out

    def words(self, chapter: int) -> int:
        return sum(len(p.split()) for p in self.passages(chapter))


def own_words(units: list[Unit], person: str, chapter: int) -> list[tuple[str, int, str]]:
    """Lines the person speaks or writes, up to a chapter."""
    out = []
    for u in units:
        if u.chapter > chapter:
            break
        for n, (p, row) in enumerate(zip(u.paragraphs, u.rows), 1):
            if u.writer == person:
                out.append((u.id, n, p))
            elif row["speaks"].get(person, 0) >= 0.8:
                out.append((u.id, n, " ".join(QUOTED.findall(p)) or p))
    return out


def rank(units: list[Unit], cast: dict, given: list[dict], last: int) -> None:
    """Add presence, speech and a first chapter for talking. Order the cast by how much there is of each person."""
    for pid, p in cast.items():
        memory = Memory(units, given, pid)
        own = own_words(units, pid, last)
        p["own_words"] = sum(len(t.split()) for *_, t in own)
        p["known_words"] = memory.words(last)
        p["units_present"] = len({g["unit"] for g in given if g["who"] == pid and g["how"] != "read it later"})
        p["score"] = round(p["own_words"] + 0.25 * p["known_words"])
        p["from_chapter"] = next((c for c in range(p["first_chapter"], last + 1)
                                  if sum(len(t.split()) for *_, t in own_words(units, pid, c)) >= OWN_WORDS
                                  and memory.words(c) >= KNOWN_WORDS), None)
    order = sorted(cast, key=lambda i: -cast[i]["score"])
    for i in order:
        cast[i] = cast.pop(i)


def deaths(ask: Ask, units: list[Unit], cast: dict, people: list[str]) -> None:
    """The chapter after which nobody can talk to a person, because they die in it."""
    for u in units:
        near = [p for p in people if any(p in r["there"] for r in u.rows) and "dies_in" not in cast[p]]
        for a, b in windows(u.paragraphs):
            if near:
                scores = ask.judge("dies", f"{u.id}-{a}", "\n\n".join(u.paragraphs[a - 1:b]), {
                    p: f"Does {label(cast[p], u.chapter)} die in this passage, or is their dead body seen in it?" for p in near})
                for p in near:
                    if scores[p] >= SURE:
                        cast[p].setdefault("dies_in", u.chapter)


FACTS = obj(facts=many(obj(id=TEXT, text=TEXT, paragraph=NUMBER, quote=TEXT)))


def facts(ask: Ask, units: list[Unit], cast: dict, given: list[dict], people: list[str], last: int) -> tuple[list, list]:
    """Turning points with the chapter the reader learns them, and the chapter each main character does."""
    out, rejected = [], []
    memories = {p: Memory(units, given, p) for p in people}
    for chapter in range(units[0].chapter, last + 1):
        here = [u for u in units if u.chapter == chapter]
        lines = [(u, n, p) for u in here for n, p in enumerate(u.paragraphs, 1)]
        text = [p for *_, p in lines]
        found = ask.json("facts", str(chapter), "You are a careful indexer of novels. Use only the words given.", (
            "List the 2 to 5 events of this chapter that would most spoil it for someone who has not read it: deaths, crimes, "
            "secrets, betrayals, marriages, escapes, arrivals. Use names. id: a short name in snake_case. text: one plain sentence, only what this "
            "chapter itself says happened. paragraph: its number. quote: 4 to 12 words copied exactly from it. "
            f"Do not repeat: {'; '.join(f['text'] for f in out[-12:]) or '(none yet)'}\n\n{numbered(text)}"), FACTS, "none", 1500)["facts"]
        for f in found:
            hit = nearest_quote(f["quote"], text)
            if not hit:
                rejected.append({"unit": str(chapter), "kind": "fact", "why": "quote not in the text", "claim": f})
                continue
            unit, n, _ = lines[hit[0] - 1]
            around = "\n\n".join(text[max(0, hit[0] - 4):hit[0] + 3])
            sure = ask.judge("fact", f"{chapter}-{f['id'][:30]}", around, {"q": f"Does this passage show that: {f['text']}"})["q"]
            if sure < 0.7 or f["id"] in {x["id"] for x in out}:
                rejected.append({"unit": unit.id, "kind": "fact", "why": f"not confirmed ({sure}) or repeated", "claim": f})
                continue
            out.append({"id": f["id"], "text": f["text"], "reader": chapter, "unit": unit.id, "at": n, "quote": hit[1],
                        "knows": {}, "names": [p for p in cast if label(cast[p], chapter).split(" (")[0] in f["text"]]})
        # Each person's newly known text is what tells them; being there and seeing it is not assumed to be enough.
        for p in people:
            open_facts = [f for f in out if p not in f["knows"]]
            passages = memories[p].passages(chapter, new=True)
            for a, b in windows(passages) if passages and open_facts else []:
                scores = ask.judge("fact-known", f"{chapter}-{p}-{a}", "\n\n".join(passages[a - 1:b]), {
                    f["id"]: f"{label(cast[p], chapter)} saw, heard or read exactly these passages. Do the passages themselves make "
                             f"plain that: {f['text']} Answer no if a reader would need anything else to know it." for f in open_facts})
                for f in open_facts:
                    if scores[f["id"]] >= SURE:
                        f["knows"].setdefault(p, chapter)
    return out, rejected


VOICE = obj(voice=TEXT, traits=many(obj(trait=TEXT, quote=TEXT)))


def voice(ask: Ask, units: list[Unit], cast: dict, person: str) -> dict:
    """How they speak, from their own words up to the first chapter where one can talk to them."""
    p = cast[person]
    said, size = [], 0
    for _, _, t in own_words(units, person, p["from_chapter"]):
        said.append(t)
        size += len(t.split())
        if size > 3500:
            break
    found = ask.json("voice", person, "You describe how people talk. Use only the lines given. If you recognise the book, ignore what you remember of it.", (
        f"These are the words of {label(p, p['from_chapter'])}. voice: 25 to 45 words for an actor: rank or work if the lines show it, temper, "
        "and way of speaking. No events, no plot, no names of others. traits: 3 to 5 habits of speech, each with 4 to 12 words copied exactly from the lines.\n\n"
        + "\n".join(said)), VOICE, "none", 900)
    traits = [{"trait": t["trait"], "quote": hit[1]} for t in found["traits"] if (hit := nearest_quote(t["quote"], said))]
    return {"voice": found["voice"], "traits": traits}


NOW = obj(situation=TEXT, opening=obj(**{l: TEXT for l in LANGUAGES}))


def moments(ask: Ask, units: list[Unit], cast: dict, given: list[dict], person: str, last: int) -> tuple[dict, dict]:
    """Where they are and what is on their mind, for each chapter in which they learn something."""
    p, memory = cast[person], Memory(units, given, person)
    situations, openings = {}, {}
    for chapter in range(p["from_chapter"], last + 1):
        fresh = memory.passages(chapter, new=True)
        if not fresh and situations:
            continue
        text, size = [], 0
        for passage in reversed(fresh or memory.passages(chapter)):
            text.insert(0, passage)
            size += len(passage.split())
            if size > 2500:
                break
        name = label(p, chapter)
        found = ask.json("moment", f"{person}-{chapter}", "Use only the passages given. If you recognise the book, ignore what you remember of it.", (
            f"These are the latest things {name} has lived through or been told. situation: 20 to 45 words to {name}, starting \"You are\": where they are now, "
            "what has just happened to them and what weighs on them. Nothing that is not in the passages. opening: the first thing they say aloud to a stranger who "
            "appears now, one or two short spoken sentences in English, Hindi, Marathi and Gujarati, each in its own script, true to their mood.\n\n"
            + "\n\n".join(text)), NOW, "none", 900)
        parts = [s for s in re.split(r"(?<=[.!?])\s+", found["situation"]) if s]
        scores = ask.judge("moment-check", f"{person}-{chapter}", "\n\n".join(text), {
            **{str(i): f"Do these passages, about {name}, support this: {s}" for i, s in enumerate(parts)},
            "opening": f"Do these passages, about {name}, support everything claimed in: {found['opening']['en']}"})
        kept = " ".join(s for i, s in enumerate(parts) if scores[str(i)] >= 0.5)
        situations[str(chapter)] = kept or f"You are {name.split(' (')[0]}."
        if scores["opening"] >= 0.5 or not openings:
            openings[str(chapter)] = found["opening"]
    return situations, openings


def spellings(ask: Ask, cast: dict, people: list[str]) -> dict:
    """Names in the scripts of the Indian languages, for speech and prompts."""
    parts = sorted({w for p in people for n in cast[p]["names"] for w in [n] if " " not in n})[:60]
    if not parts:
        return {}
    one = obj(name=TEXT, hi=TEXT, mr=TEXT, gu=TEXT)
    found = ask.json("spellings", "all", "You write foreign names as Indian newspapers would.", (
        "Write each name in Hindi (Devanagari), Marathi (Devanagari) and Gujarati script.\n" + "\n".join(parts)),
        obj(names=many(one)), "none", 5000)["names"]
    return {n["name"]: {l: n[l] for l in ("hi", "mr", "gu")} for n in found if n["name"] in parts}


def check_quotes(units: list[Unit], given: list[dict]) -> list[dict]:
    """Every grant whose evidence is not in the text. Must be empty; run again after overrides."""
    by_id = {u.id: u for u in units}
    bad = []
    for g in given:
        u = by_id[g.get("in", g["unit"])]
        if not find_quote(g["quote"], [u.title] if g["at"] == 0 else [u.paragraphs[g["at"] - 1]], 1):
            bad.append(g)
    return bad
