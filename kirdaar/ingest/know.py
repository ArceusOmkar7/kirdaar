"""Who knows which paragraphs, and from which chapter. When unsure, a character does not know."""
import re

from .ask import NUMBER, TEXT, Ask, many, obj
from .read import Unit, label, named, present, who_is, windows
from .text import clip, find_quote, nearest_quote, numbered, plain, ranges, sentences, spoken

MINE = 0.5   # share of "anyone could see it" plus "it is my own thought" needed to know a whole paragraph
SURE = 0.85  # needed for anything read or told
READING = re.compile(r"(?i)\b(read|reading|journal|diary|diaries|letters?|papers?|typewrit\w*|cop(?:y|ied|ies)|"
                     r"telegram|note\w*|manuscript|wrote|written|cutting)\b")

DETAILS = obj(
    title=TEXT, place=TEXT, time=TEXT, summary=TEXT,
    papers=many(obj(what=TEXT, first=NUMBER, last=NUMBER, writer=TEXT, readers=many(TEXT), quote=TEXT)),
    told=many(obj(who=TEXT, by=TEXT, what=TEXT, quote=TEXT)))
ASK_DETAILS = """Index this part of a novel from its own words alone. If you recognise the book, ignore what you remember of it.
title: what happens, at most 8 plain words. place, time: as the text gives them, else "". summary: at most 30 words.
papers: letters, notes or newspaper pieces whose own words are printed here, with the numbers of the first and last paragraph
that print them, who wrote them, and who reads them here. Usually there are none.
told: each time a person here is told of something important that happened elsewhere or earlier: who, by whom, what (at most 20 words).
Copy every quote exactly from one paragraph, 4 to 12 words. Use the names in this list where they fit: {names}

{text}"""


def details(ask: Ask, unit: Unit, cast: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """Fill in title, place and summary. Returns printed papers, things told, and rejected claims."""
    names = [label(cast[p], unit.chapter) for p in named(cast, unit.text, unit.chapter)[:15]]
    papers, told, rejected, summaries = [], [], [], []

    def reject(kind, why, claim):
        rejected.append({"unit": unit.id, "kind": kind, "why": why, "claim": claim})

    for a, b in windows(unit.paragraphs):
        found = ask.json("details", f"{unit.id}-{a}", "You are a careful indexer of novels.", ASK_DETAILS.format(
            names="; ".join(names), text=numbered(unit.paragraphs[a - 1:b], a)), DETAILS, "none", 2500)
        if a == 1:
            unit.title, unit.place, unit.time = unit.title or found["title"], found["place"], found["time"]
        summaries.append(found["summary"])
        for kind, claims in (("paper", found["papers"]), ("told", found["told"])):
            for c in claims:
                if not (hit := nearest_quote(c["quote"], unit.paragraphs)):
                    reject(kind, "quote not in the text", c)
                    continue
                c["at"], c["quote"] = hit
                if kind == "told":
                    c["who"] = who_is(cast, c["who"]) or c["who"]
                    told.append(c)
                    continue
                c["first"], c["last"] = max(a, c["first"]), min(b, c["last"])
                if c["first"] <= c["at"] <= c["last"]:
                    papers.append(c)
                else:
                    reject(kind, "quote is outside the paper", c)
    unit.summary = " ".join(summaries)
    kept_papers = []
    for c in papers:
        if confirm_paper(ask, unit, c, cast):
            kept_papers.append(c)
        else:
            reject("paper", "no paragraph confirmed", c)
    kept = []
    if told:
        near = sorted({n for c in told for n in range(c["at"] - 2, c["at"] + 3) if 1 <= n <= len(unit.paragraphs)})
        scores = ask.judge("told", unit.id, "\n\n".join(unit.paragraphs[n - 1] for n in near), {
            str(i): f"Is {c['who']} told here that: {c['what']}? Answer no if it is only thought or said by {c['who']}."
            for i, c in enumerate(told)})
        for i, c in enumerate(told):
            c = {**c, "unit": unit.id, "chapter": unit.chapter, "sure": scores[str(i)]}
            if c["sure"] >= SURE and c["who"] in cast:
                kept.append(c)
            else:
                reject("told", "not confirmed", c)
    return kept_papers, kept, rejected


def confirm_paper(ask: Ask, unit: Unit, c: dict, cast: dict) -> bool:
    """Check each paragraph and each reader of a printed letter, and keep only those that hold up."""
    c["writer"] = who_is(cast, c["writer"]) or c["writer"]
    readers = [r for r in (who_is(cast, n) for n in c["readers"]) if r]
    a, b = max(1, c["first"] - 3), min(len(unit.paragraphs), c["last"] + 3)
    scores = ask.judge("paper", f"{unit.id}-{c['first']}", numbered(unit.paragraphs[a - 1:b], a), {
        **{f"p{n}": f"Is paragraph [{n}] part of the words of {c['what']} itself, as written by {c['writer']}?"
           for n in range(a, b + 1)},
        **{f"r{i}": f"Does {label(cast[r], unit.chapter)} read {c['what']} for themselves here?" for i, r in enumerate(readers)}})
    c["paragraphs"] = [n for n in range(a, b + 1) if scores[f"p{n}"] >= 0.6]
    c["readers"] = [r for i, r in enumerate(readers) if scores[f"r{i}"] >= SURE]
    return bool(c["paragraphs"])


def teller_of(unit: Unit) -> str:
    """The person whose mind a scene is told from, or "" if there is no clear one."""
    share: dict[str, float] = {}
    for r in unit.rows:
        for p, x in r["mind"].items():
            if p not in ("nobody", "narrator"):
                share[p] = share.get(p, 0) + x
    best = max(share, key=share.get, default="")
    return best if best and share[best] >= max(1.0, 0.5 * sum(share.values())) else ""


def lived(unit: Unit, person: str, papers: list[dict]) -> tuple[list[int], list[int], list[int]]:
    """Paragraphs this person knows whole, those of which they only heard the speech, and those they were
    there for but which tell what they cannot know."""
    teller = unit.writer or teller_of(unit)
    printed = {n for c in papers for n in c["paragraphs"]}  # known only to the writer and the readers
    whole, heard, hidden = [], [], []
    for n in sorted(present(unit.rows, person) - printed):
        row = unit.rows[n - 1]
        mine = row["mind"]["nobody"] + row["mind"].get(person, 0)
        if person == teller:  # told from their side, so most of what "the narrator" says is theirs too
            mine += row["mind"]["narrator"]
        if mine >= MINE and row["unseen"] < SURE:
            whole.append(n)
        elif spoken(unit.paragraphs[n - 1]):
            heard.append(n)
        else:
            hidden.append(n)
    return whole, heard, hidden


def evidence(ask: Ask, unit: Unit, person: str, cast: dict, first: int, last: int) -> tuple[int, str] | None:
    """A sentence from the stretch that shows the person there: one that names them, else one they speak,
    else the one Prism picks. Always copied by code, so it is always in the text. None if the stretch is a
    single paragraph that neither names them nor has them speak: both false sightings in the trial were like that."""
    names = [plain(n) for n, c in cast[person]["names"].items() if c <= unit.chapter]
    lines = [(n, s) for n in range(first, last + 1) for s in sentences(unit.paragraphs[n - 1])]
    for n, s in lines:
        outside = s if unit.writer else re.sub(r"“[^”]*(”|$)", " ", s)
        if any(f" {x} " in f" {plain(outside)} " for x in names):
            return n, clip(s, names)
    for n, s in lines:
        if unit.rows[n - 1]["speaks"].get(person, 0) >= 0.8 and len(s.split()) > 2:
            return n, clip(s)
    if first == last:
        return None
    lines = [(n, s) for n, s in lines if len(s.split()) > 2][:40] or lines[:2]
    best = 0
    if len(lines) > 1:
        pick = ask.judge("evidence", f"{unit.id}-{person}-{first}", " ".join(s for _, s in lines), {"q": {
            "ask": f"Which sentence best shows that {label(cast[person], unit.chapter)} is there?",
            "options": {str(i): s for i, (_, s) in enumerate(lines)}}})["q"]
        best = int(max(pick, key=pick.get))
    return lines[best][0], clip(lines[best][1])


def grants(ask: Ask, unit: Unit, cast: dict, papers: list[dict]) -> list[dict]:
    """What people learn from living through, writing or being sent this unit."""
    out = []

    def give(person, how, numbers, quote, at, form="whole"):
        if numbers and person in cast:
            source = unit.title if at == 0 else unit.paragraphs[at - 1]
            if not find_quote(quote, [source], 1):
                raise AssertionError(f"{unit.id}: evidence is not in the text: {quote}")
            out.append({"who": person, "unit": unit.id, "chapter": unit.chapter, "how": how, "form": form,
                        "paragraphs": ranges(numbers), "quote": quote, "at": at})

    everything = range(1, len(unit.paragraphs) + 1)
    give(unit.writer, "wrote it", everything, unit.title, 0)
    if unit.kept_in != unit.writer:
        give(unit.kept_in, "kept it in their diary", everything, unit.title, 0)
    if not unit.undelivered:
        give(unit.addressee, "it was sent to them", everything, unit.title, 0)
    for c in papers:
        give(c["writer"], f"wrote {c['what']}", c["paragraphs"], c["quote"], c["at"])
        for r in c["readers"]:
            give(r, f"read {c['what']}", c["paragraphs"], c["quote"], c["at"])
    for person in sorted({p for r in unit.rows for p in r["there"]} - {unit.writer}):
        whole, heard, hidden = lived(unit, person, papers)
        for a, b in ranges([*whole, *heard, *hidden]):
            shown = any(a <= n <= b for n in (*whole, *heard)) and evidence(ask, unit, person, cast, a, b)
            if shown:
                at, quote = shown
                give(person, "was there", [n for n in whole if a <= n <= b], quote, at)
                give(person, "heard it said", [n for n in heard if a <= n <= b], quote, at, "speech")
    return out


def later_readers(ask: Ask, units: list[Unit], cast: dict, given: list[dict]) -> tuple[list[dict], list[dict]]:
    """Documents that someone reads in a later one, such as Mina opening Jonathan's journal."""
    out, rejected = [], []
    has = {(g["who"], g["unit"]) for g in given if g["at"] == 0}  # wrote it, was sent it, or kept it
    for k, unit in enumerate(units):
        earlier = [u for u in units[:k] if u.kind == "document"]
        if unit.kind != "document" or not earlier or not READING.search(unit.text):
            continue
        readers = [p for p in cast if p == unit.writer or present(unit.rows, p)]
        for a, b in windows(unit.paragraphs):
            pairs = [(p, u) for p in readers for u in earlier if (p, u.id) not in has]
            if not pairs:
                continue
            body = "\n\n".join(unit.paragraphs[a - 1:b])
            writer = label(cast[unit.writer], unit.chapter) if unit.writer in cast else unit.writer
            scores = ask.judge("read", f"{unit.id}-{a}", f"{unit.title}\n(\"I\" is {writer}.)\n{body}", {
                str(i): f"By the end of this passage, has {label(cast[p], unit.chapter)} read for themselves the whole of this "
                        f"earlier document: “{u.title}” (chapter {u.chapter}), in which: {u.summary} Answer no if they only hear "
                        f"about it, mean to read it, or if the passage does not say."
                for i, (p, u) in enumerate(pairs)}, 100)
            for i, (p, u) in enumerate(pairs):
                score = scores[str(i)]
                if score < 0.5:
                    continue
                lines = [(n, s) for n in range(a, b + 1) for s in sentences(unit.paragraphs[n - 1]) if READING.search(s)][:60]
                at, quote = lines[0] if lines else (0, "")
                if len(lines) > 1:
                    pick = ask.judge("read-quote", f"{unit.id}-{a}-{p}-{u.id}", body, {"q": {
                        "ask": f"Which sentence best shows that {label(cast[p], unit.chapter)} has read “{u.title}” (chapter {u.chapter})?",
                        "options": {str(j): s for j, (_, s) in enumerate(lines)}}})["q"]
                    at, quote = lines[int(max(pick, key=pick.get))]
                claim = {"who": p, "unit": u.id, "chapter": unit.chapter, "how": "read it later", "form": "whole",
                         "paragraphs": [[1, len(u.paragraphs)]], "quote": clip(quote), "at": at, "in": unit.id, "sure": score}
                if score >= SURE and quote:
                    has.add((p, u.id))
                    out.append(claim)
                else:
                    rejected.append({"unit": unit.id, "kind": "read", "why": "not sure enough", "claim": claim})
    return out, rejected
