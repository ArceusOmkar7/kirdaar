"""Books that readers add. The book and everything worked out about it stay in the reader's browser;
the server is handed what it needs for one step, and keeps nothing afterwards.

Chapters are got ready one at a time, in order, as the reader finishes them:
who is in it, who was there for each paragraph, and what each of them says and feels now.
The rules on who knows what are those of kirdaar.ingest.
"""
import json
import re
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import art
from .epub import Segment, read_blocks
from .identify import from_file
from .ingest import people as P
from .ingest.ask import TEXT, YES, Ask, many, obj
from .ingest.book import IngestedBook
from .ingest.build import passages
from .ingest.cast import COMMON, names_in
from .ingest.know import SURE, grants
from .ingest.read import Unit, label, units_of
from .ingest.text import plain, read_book
from .talk import LANGUAGES, MOODS

LARGEST = 12_000_000           # bytes of EPUB
MOST_WORDS = 600_000
VERSION = 3                    # of what is worked out; browsers offer to redo anything older
GUESSED = .5                   # a listed spoiler is only the model's belief, so it takes a clear hit to block a reply
TALKERS = 4                    # people of a book who can be talked to
SAID, KNOWN = 60, 350          # words a person must have spoken, and known, before anyone can talk to them
VOICES = {  # model and speaker for en, hi, mr, gu; people of one book take turns
    "man": [("rustom_en_suspense", "aditya_hi_conversational", "nilesh_mr_conversation", "bhavik_gu_conversation"),
            ("dev_en_conversational", "kabir_hi_conversational", "mukul_mr_stories", "bhavik_gu_conversation"),
            ("shubh_en_audiobook", "rahul_hi_conversational", "soham_mr_narration", "bhavik_gu_conversation")],
    "woman": [("aditi_en_stories", "kavya_hi_conversational", "ishita_mr_conversational", "pooja_gu_conversational"),
              ("aparna_en_companion", "roopa_hi_conversational", "rupali_mr_stories", "pooja_gu_customer"),
              ("sophia_en_conversational", "simran_hi_conversation", "neha_mr_narration", "pooja_gu_conversational")]}


class Trouble(ValueError):
    """Something the reader should be told, in words meant for them."""


# --- The file ----------------------------------------------------------------

ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
COUNT = r"(?:\d{1,3}|[ivxl]{1,7}|(?:" + "|".join(TENS) + r")(?:[- ](?:" + "|".join(ONES[:9]) + r"))?|" + "|".join(sorted(ONES, key=len, reverse=True)) + ")"
CHAPTER_LINE = re.compile(rf"(?i)^(?:(chapter|letter|stave)\s+)?({COUNT})\W*$")
PART_LINE = re.compile(rf"(?i)^(part|book|volume)\s+({COUNT})\W*$")
EXTRA_LINE = re.compile(r"(?i)^(prologue|epilogue|interlude|prelude|afterword)\W*$")
PAPERS_LINE = re.compile(r"(?i)^[^.!?“”]{2,40}[’']s\s+(?:\w+\s+)?(?:diary|journal|letters?|notebook)$")
AFTER_LINE = re.compile(r"(?i)^(acknowledge?ments?|about the authors?|also by .*|copyright.*|discussion questions|a note (?:on|from) .*)\W*$")


def _by_lines(blocks: list) -> list[Segment]:
    """For files that set "CHAPTER ONE" as an ordinary line. A diary set between chapters gets a chapter of its own,
    since someone else is telling it."""
    bare = sum(1 for b in blocks if (m := CHAPTER_LINE.match(b.text)) and not m[1])
    named = sum(1 for b in blocks if (m := CHAPTER_LINE.match(b.text)) and m[1])
    out, part, carry, open_, just = [], "", [], False, False  # `just`: only the heading has been seen
    for b in blocks:
        text = b.text.strip()
        chapter = CHAPTER_LINE.match(text)
        if chapter and not chapter[1] and named >= bare:
            chapter = None  # a stray number, where chapters are called chapters
        if m := PART_LINE.match(text):
            part, carry, open_ = f"{m[1].capitalize()} {m[2].title() if m[2].lower() in ONES + TENS else m[2].upper()}", [], False
        elif chapter:
            out.append(Segment("", 0, f"{part}, chapter {_number(chapter[2])}" if part else f"Chapter {_number(chapter[2])}", carry))
            carry, open_, just = [], True, True
        elif m := EXTRA_LINE.match(text):
            out.append(Segment("", 0, m[1].capitalize()))
            part, open_, just = "" if m[1].lower() == "epilogue" else part, True, True
        elif PAPERS_LINE.match(text):
            title = text.title().replace("’S", "’s").replace("'S", "'s") if text.isupper() else text
            if just:
                out[-1].title += f": {title}"
                just = False
            else:
                out.append(Segment("", 0, title))
                open_ = True
        elif out and AFTER_LINE.match(text) and len(out) > 2:
            break
        elif open_:
            out[-1].paragraphs.append(b.text)
            just = False
        elif part:
            carry.append(b.text)
    return [s for s in out if len(s.text.split()) > 40]


def _cut(path: Path) -> list[Segment]:
    """Chapters, by their headings; failing that, by the commonest heading level; failing that, in even parts."""
    blocks = read_blocks(path)
    total = sum(len(b.text.split()) for b in blocks if b.tag == "p")
    if not total:
        raise Trouble("No readable text was found in this file. It may be locked, or made of pictures.")
    if total > MOST_WORDS:
        raise Trouble("This book is too long for now.")
    size = lambda ss: sum(len(s.text.split()) for s in ss)
    whole = {}
    for s in read_book(path):  # one chapter each, even in books of letters
        c = whole.setdefault(s.chapter, Segment(f"{s.chapter}.1", s.chapter, s.title))
        c.paragraphs += ([s.title] if c.paragraphs else []) + s.paragraphs
    found = [s for s in whole.values() if s.paragraphs]
    # Some editions run a picture's caption into the heading: "He rode a black horse. CHAPTER III."
    inside, marked = re.compile(r"(?i)\bchapter\s+([ivxl]+|\d+)\b"), []
    for b in blocks:
        if b.tag != "p" and inside.search(b.text):
            marked.append(Segment("", 0, inside.search(b.text)[0]))
        elif b.tag == "p" and marked:
            marked[-1].paragraphs.append(b.text)
    marked = [s for s in marked if s.paragraphs]
    if len(marked) > len(found) and size(marked) > .7 * total:
        return marked
    if len(found) >= 2 and size(found) > .7 * total:
        return found
    lines = _by_lines(blocks)
    if len(lines) >= 3 and size(lines) > .7 * total:
        return [Segment("lines", 0, s.title, s.paragraphs) for s in lines]
    for level in [t for t, _ in Counter(b.tag for b in blocks if b.tag != "p").most_common()]:
        parts = [Segment("", 0, "")]
        for b in blocks:
            if b.tag == level:
                parts.append(Segment("", 0, b.text[:120]))
            elif b.tag == "p":
                parts[-1].paragraphs.append(b.text)
        parts = [s for s in parts if len(s.text.split()) > 150]  # leaves out title pages, dedications and the like
        if len(parts) >= 3 and size(parts) > .7 * total:
            return parts
    parts, words = [Segment("", 0, "")], 0
    for b in blocks:
        if b.tag == "p":
            if words > 3500:
                parts, words = [*parts, Segment("", 0, "")], 0
            parts[-1].paragraphs.append(b.text)
            words += len(b.text.split())
    return parts


def read(data: bytes, name: str) -> dict:
    """Title, author and chapters of an EPUB, as sent."""
    if not data.startswith(b"PK"):
        raise Trouble("This isn't an EPUB file. PDFs and Kindle files don't work yet.")
    with tempfile.NamedTemporaryFile(suffix=".epub") as f:
        f.write(data)
        f.flush()
        import zipfile
        try:
            with zipfile.ZipFile(f.name) as z:
                if "META-INF/encryption.xml" in z.namelist() and b"idpf.org/2008/embedding" not in z.read("META-INF/encryption.xml"):
                    raise Trouble("This book is locked by the shop it came from, so it can't be opened here.")
                if sum(i.file_size for i in z.infolist()) > 150_000_000:
                    raise Trouble("This file is too large.")
            about, chapters = from_file(Path(f.name), name), _cut(Path(f.name))
        except Trouble:
            raise
        except Exception as e:
            raise Trouble("This file couldn't be read. It may be damaged.") from e
    text = " ".join(p for c in chapters[:6] for p in c.paragraphs)[:20000]
    english = len(re.findall(r"\b(?:the|and|of|to|was|that|he|she)\b", text)) / max(1, len(text.split()))
    out = []
    for n, c in enumerate(chapters, 1):
        if c.id == "lines":  # already named
            name, _, papers = c.title.partition(": ")
            out.append({"label": name[:80], "title": papers[:120], "paragraphs": c.paragraphs})
            continue
        title = " ".join(c.title.split())
        part = re.match(r"(?i)((?:part|book|volume)\s+\w+)\W+(?:chapter|letter)\s+([ivxl]+|\d+)\b", title)
        plain_number = not title or re.fullmatch(r"(?i)(chapter|letter|stave)?\s*([ivxl]+|\d+)\W*", title)
        out.append({"label": f"{part[1][:4].capitalize()} {part[1].split()[-1].upper()}, chapter {_number(part[2])}" if part else f"Chapter {n}",
                    "title": "" if part or plain_number else title[:120], "paragraphs": c.paragraphs})
    return about | {"english": english > .08, "chapters": out}


def _number(text: str) -> int:
    text = text.lower()
    if text.isdigit():
        return int(text)
    if words := [w for w in re.split(r"[- ]", text) if w in ONES + TENS]:
        return sum(ONES.index(w) + 1 if w in ONES else (TENS.index(w) + 2) * 10 for w in words)
    worth = [{"i": 1, "v": 5, "x": 10, "l": 50}[c] for c in text.lower()]
    return sum(-a if a < b else a for a, b in zip(worth, [*worth[1:], 0]))


# --- Asking, without keeping anything ------------------------------------------

class Asking(Ask):
    def __init__(self, client):
        super().__init__(client, Path())

    def _cached(self, stage, name, body, path, pick):
        return pick(self.client._post(path, body))

    def json(self, stage, name, system, user, schema, effort="none", max_tokens=900):
        """Now and then 105B runs on in blank lines and never closes its answer. A warmer try usually ends well."""
        for temperature in (.2, .6, .9):
            data = self.client._post("/v2/chat/completions", {
                "model": "sarvam-105b", "max_tokens": max_tokens, "reasoning_effort": effort, "temperature": temperature,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_schema", "json_schema": {"name": stage, "strict": True, "schema": schema}}})
            text = data["choices"][0]["message"]["content"] or ""
            try:
                got = json.loads(text)
                if set(schema["properties"]) <= set(got):
                    return got
            except (json.JSONDecodeError, TypeError):
                pass
        raise ValueError(f"{stage} {name}: no usable answer in three tries")


RULE = "Use only the words given. If you recognise the book, ignore everything you remember of it."


def choose_scene(client, title: str, author: str, sample: str) -> dict:
    """A picture, a colour world and one line about the book, from its first pages."""
    ask = Asking(client)
    listed = "\n".join(f"{k}: {', '.join(v)}" for k, v in art.SCENE.items())
    try:
        got = ask.json("scene", "book", "You choose the parts of a book cover.", (
            f"Book: {title} by {author or 'an unknown author'}.\nIt begins:\n{sample[:6000]}\n\n"
            f"Choose one word from each list for a cover that suits where and when the story is set, and its mood.\n{listed}\n"
            "about: one plain sentence, 10 to 22 words, on how the story begins. Only what the passage above tells. No praise, no title."),
            obj(**dict.fromkeys(art.SCENE, TEXT), about=TEXT), "none", 400)
    except Exception as e:
        print(f"No scene chosen: {e}", flush=True)
        got = {}
    choice = art.tidy(got, art.SCENE)
    return {"look": choice["look"], "scene": art.scene(choice, title), "about": " ".join(str(got.get("about", "")).split())[:220]}


GROUP = """These capitalised names were found by a program in one chapter of a novel, with how often each occurs and a line where it is used.

People already known from earlier chapters, as id: names
{known}

The chapter begins: {start}

Names:
{names}

Write one line for every name in the list, in the same order: name | person | gender
- name: copied exactly.
- person: the id of the known person it belongs to; or, for someone new, that person's clearest full name, written the same way for all names of that person; or - if it is a place, book, saint, historical person, firm or no name at all.
- gender: man, woman or unknown.
Relatives are different people. If unsure whether two names are one person, treat them as two.
Write only these lines."""


def _says_i(text: str) -> bool:
    """Whether someone in the story tells it: enough "I" and "my" outside the quotation marks."""
    told = re.sub(r"“[^”]*”?|\"[^\"\n]*\"?|(?<!\w)‘[^’]*’(?!\w)", " ", text)
    says = len(re.findall(r"\b(?:I|I['’]\w+|my|me|myself)\b", told))
    return says >= 5 and says > .006 * len(told.split())  # shy narrators reach .0067; Austen, speaking as the author, .005


HE, SHE = re.compile(r"\b(Mr|Sir|Lord|Count|Father|Uncle|Prince)\b"), re.compile(r"\b(Mrs|Miss|Ms|Lady|Madam|Madame|Countess|Mother|Aunt|Sister|Princess)\b")


def _clash(a, b) -> bool:
    """A Mr. and a Mrs. are two people, whatever else they share."""
    a, b = " ".join(a), " ".join(b)
    return bool(HE.search(a) and SHE.search(b) or SHE.search(a) and HE.search(b) or "Mrs" in a and "Miss" in b or "Miss" in a and "Mrs" in b)


def _strangers(a, b) -> bool:
    """Two full names without a word in common: Anne Frank is not Alicia Berenson."""
    full = lambda names: [set(plain(n).split()) for n in names if len(re.sub(HE, "", re.sub(SHE, "", n)).strip(" .").split()) > 1]
    a, b = full(a), full(b)
    return bool(a and b) and not any(x & y for x in a for y in b)


def _join(ask: Ask, chapter: Segment, cast: dict, new: list[str]) -> None:
    """Join entries that turn out to be one person: Lizzy, Elizabeth, Miss Eliza Bennet."""
    text = f" {plain(chapter.text)} "
    here = [i for i in cast if not i.startswith("narrator") and any(f" {plain(n)} " in text for n in cast[i]["names"])][:26]
    who = lambda i: " / ".join(list(cast[i]["names"])[:4])
    pairs = [(a, b) for k, a in enumerate(here) for b in here[k + 1:] if (a in new or b in new) and not _clash(cast[a]["names"], cast[b]["names"]) and not _strangers(cast[a]["names"], cast[b]["names"])
             and cast[a]["gender"] == cast[b]["gender"]][:220]
    if not pairs:
        return
    sure = ask.judge("same", str(chapter.chapter), " ".join(chapter.text.split()[:9000]), {
        str(k): f"In this chapter, are “{who(a)}” and “{who(b)}” names for one and the same person? Answer no for relatives, or if it is not clear." for k, (a, b) in enumerate(pairs)}, 120)
    gone: dict[str, str] = {}
    for k in sorted(range(len(pairs)), key=lambda k: -sure[str(k)]):
        a, b = pairs[k]
        while a in gone:
            a = gone[a]
        while b in gone:
            b = gone[b]
        if sure[str(k)] < .88 or a == b or _clash(cast[a]["names"], cast[b]["names"]) or _strangers(cast[a]["names"], cast[b]["names"]):
            continue
        if a in new and b not in new:
            a, b = b, a
        keep, drop = cast[a], cast.pop(b)
        gone[b] = a
        for n, c in drop["names"].items():
            keep["names"][n] = min(c, keep["names"].get(n, c))
        for f in ("knows", "witnessed", "heard"):
            keep[f] |= {u: v for u, v in drop[f].items() if u not in keep[f]}
        keep["said"], keep["words"] = keep["said"] + drop["said"], max(keep["words"], drop["words"])


def _meet(ask: Ask, chapter: Segment, cast: dict, heading: str = "") -> str:
    """Add the chapter's new names to the cast. Returns the id of the narrator, if someone in the story is telling it."""
    old = {n for p in cast.values() for n in p["names"]}
    found = {n: d for n, d in names_in([chapter]).items() if n not in old}
    top = dict(sorted(found.items(), key=lambda x: -x[1]["count"])[:70])
    first_person, before = _says_i(chapter.text), set(cast)
    known = "\n".join(f"- {i}: {', '.join(p['names'])} ({p['gender']})" for i, p in list(cast.items())[:60]) or "(nobody yet)"
    answer = ask.client.chat([{"role": "system", "content": "You are a careful indexer of novels. " + RULE}, {"role": "user", "content": GROUP.format(
        known=known, start=f"{heading} / " + " ".join(chapter.text.split()[:450]),
        names="\n".join(f"- {n} ({d['count']}): {d['lines'][0]}" for n, d in top.items()) or "(none)")}], max_tokens=1800)
    rows = [[c.strip(" -*") for c in line.split("|")] for line in answer.splitlines() if line.count("|") >= 1]
    groups: dict[str, dict] = {}
    for r in rows:
        if len(r) >= 3 and r[0] in top and r[1]:
            key = r[1] if r[1] in cast else plain(r[1])
            # Only names that share a word are grouped on the model's word alone; the rest wait for _join.
            with_ = groups[key]["names"] if key in groups else list(cast[key]["names"]) if key in cast else []
            same = {w for n in with_ for w in plain(n).split()} & set(plain(r[0]).split())
            sexes = {groups[key]["gender"] if key in groups else cast[key]["gender"] if key in cast else r[2].lower(), r[2].lower()}
            if with_ and (not same or _clash(with_, [r[0]]) or sexes == {"man", "woman"}):
                key = plain(r[0])
            g = groups.setdefault(key, {"names": [], "gender": r[2].lower()})
            if r[0] not in g["names"]:
                g["names"].append(r[0])
    for key, g in groups.items():
        pid = key if key in cast else next((i for i, p in cast.items() if key in {plain(n) for n in p["names"]}), "")
        first = max(g["names"], key=lambda n: top[n]["count"])
        if pid and (_clash(cast[pid]["names"], g["names"]) or {cast[pid]["gender"], g["gender"]} == {"man", "woman"}):
            pid = ""
        pid = pid or plain(first).replace(" ", "_")
        if pid in cast and {cast[pid]["gender"], g["gender"]} == {"man", "woman"}:
            pid += "_2"
        person = cast.setdefault(pid, {"name": first, "gender": g["gender"], "names": {}, "described": [], "changed": [],
                                       "said": 0, "words": 0, "knows": {}, "witnessed": {}, "heard": {}})
        person["names"] |= {n: chapter.chapter for n in g["names"]}
        if person["gender"] not in ("man", "woman"):
            person["gender"] = g["gender"]
    unsure = [i for i, p in cast.items() if p["gender"] not in ("man", "woman") and i not in before and not i.startswith("narrator")][:40]
    if unsure:  # places and things that slipped through, or people the model could not place
        text = " ".join(chapter.text.split()[:9000])
        kind = ask.judge("kind", str(chapter.chapter), text, {i: {"ask": f"In this chapter, what is “{cast[i]['name']}”?", "options": {
            "man": "a man or boy in the story", "woman": "a woman or girl in the story", "person": "a person in the story, but nothing shows which", "other": "a place, thing, group, book, or someone famous who is only mentioned"}} for i in unsure})
        for i in unsure:
            best = max(kind[i], key=kind[i].get)
            if best in ("man", "woman"):
                cast[i]["gender"] = best
            elif best == "other":
                cast.pop(i)
    _join(ask, chapter, cast, [i for i in cast if i not in before])
    if not first_person:
        return ""
    # A diary or a bundle of letters says whose it is.
    if m := re.search(r"([^.:!?]{2,40}?)[’']s\s+(?:\w+\s+)?(?:diary|journal|letters?|notebook)\b", heading, re.I):
        name = " ".join(m[1].split())
        same = [i for i, p in cast.items() if plain(name) in {plain(n) for n in p["names"]} or set(plain(name).split()) & {w for n in p["names"] for w in plain(n).split()} and not _strangers([name], p["names"])]
        owner = same[0] if same else plain(name).replace(" ", "_")
        cast.setdefault(owner, _nobody(name, chapter.chapter))["tells"] = True
        cast[owner]["names"].setdefault(name, chapter.chapter)
        _sex(ask, chapter, cast[owner])
        return owner
    # Told by "I". Who that is may only be plain chapters later. By a novel's own custom, an unnamed "I" goes on being the
    # same person until a heading says otherwise. (Comparing the two passages was tried: Prism took one man for three.)
    unnamed = next((i for i, p in cast.items() if p["name"] == "The narrator"), "")
    maybe = {f"new{k}": n for k, n in enumerate(_called(chapter.text, cast))}
    pick = ask.judge("teller", str(chapter.chapter), f"{heading}\n\n" + " ".join(chapter.text.split()[:9000]), {"q": {
        "ask": "Who in the story is the “I” that tells this chapter, outside the quotation marks? A heading such as “Anna's diary” means it is Anna.",
        "options": {"nobody_named": "someone whose name is not given here", **{i: f"{label(p, chapter.chapter)}{', who told an earlier chapter' if p.get('tells') else ''}"
                                                                              for i, p in list(cast.items())[:24] if p["name"] != "The narrator"},
                    **{k: f"{n}, as somebody calls them" for k, n in maybe.items()}}}})["q"]
    best = max(pick, key=pick.get)
    if best in maybe and pick[best] >= .5:
        cast[name := plain(maybe[best]).replace(" ", "_")] = _nobody(maybe[best], chapter.chapter)
        best, pick = name, {name: 1}
    if best != "nobody_named" and pick[best] >= .6:
        if unnamed and not cast[best].get("tells"):  # so that is who it was all along
            before_, now = cast.pop(unnamed), cast[best]
            for k in ("knows", "witnessed", "heard"):
                now[k] |= {u: v for u, v in before_[k].items() if u not in now[k]}
            now["said"], now["words"] = now["said"] + before_["said"], max(now["words"], before_["words"])
            now["was"] = unnamed
    else:
        best = unnamed or f"narrator_{chapter.chapter}"
        if best not in cast:
            cast[best] = _nobody("The narrator", chapter.chapter)
    cast[best]["tells"] = True
    _sex(ask, chapter, cast[best])
    return best


def _called(text: str, cast: dict) -> list[str]:
    """Names, not yet known, that somebody gives themselves or is spoken to by. Many books open a chapter in capitals."""
    says = [m.title() if m.isupper() else m for m in re.findall(r"(?:(?i:my name is|call me)|I[’']m) ([A-Z][A-Za-z]{2,}(?: [A-Z][A-Za-z]{2,})?)(?=[,.?!;”]| and\b)", text)]
    hears = re.findall(r"(?:[,“]\s*)([A-Z][a-z]{2,}(?: [A-Z][a-z]{2,})?)(?=[,.?!”])", text)
    words = {w for p in cast.values() for n in p["names"] for w in plain(n).split()}
    found = Counter(n for n in [*says, *says, *hears] if n.split()[0] not in COMMON and not set(plain(n).split()) & words)
    return [n for n, _ in found.most_common(14)]


def _nobody(name: str, chapter: int) -> dict:
    return {"name": name, "gender": "unknown", "names": {name: chapter}, "described": [], "changed": [], "said": 0, "words": 0, "knows": {}, "witnessed": {}, "heard": {}}


def _sex(ask: Ask, chapter: Segment, p: dict) -> None:
    """A narrator is seldom called he or she, so it is asked for."""
    if p["gender"] in ("man", "woman"):
        return
    got = ask.judge("sex", str(chapter.chapter), " ".join(chapter.text.split()[:6000]), {"q": {
        "ask": f"Is the “I” who tells this{'' if p['name'] == 'The narrator' else ', ' + p['name'] + ','} more likely a man or a woman? Go by the name, how others speak to them, and their husband or wife.",
        "options": {"man": "a man or boy", "woman": "a woman or girl", "unknown": "no way to guess"}}})["q"]
    best = max(got, key=got.get)
    if best != "unknown" and got[best] >= .6:
        p["gender"] = best


def _foresee(ask: Ask, title: str, author: str) -> list[dict]:
    """What the model already knows of a famous book is what it may let slip. Never shown to anyone."""
    got = ask.json("foresee", "book", "You know many novels.", (
        f"The novel {title} by {author or 'an unknown author'}. If you truly know this book, list its 10 to 14 greatest spoilers from beginning to end: deaths, "
        "marriages, crimes, secrets, betrayals, identities, how it ends. Leave out how things stand at the start: anything the back cover or the first chapters tell, and people's jobs. "
        "text: one short sentence with names, one event only. If you do not know it, return an empty list; never invent."),
        obj(facts=many(obj(text=TEXT))), "none", 1500)["facts"]
    return [{"id": f"f{i}", "text": f["text"].strip().rstrip(".")[:240], "reader": 9999, "knows": {}, "limit": GUESSED} for i, f in enumerate(got[:14])]


# Asked to choose, the model puts spectacles and a hat on everyone. These need a word for it in the text.
WORN = {"head": {"top hat": r"\bhats?\b", "cap": r"\bcaps?\b", "turban": r"\bturban", "scarf": r"\b(?:scarf|shawl|kerchief|headscarf)", "bonnet": r"\bbonnet",
                 "crown": r"\b(?:crown|king|queen)\b", "topi": r"\b(?:topi|cap)\b"},
        "thing": {"glasses": r"\b(?:spectacles|glasses|pince-nez)\b", "flower": r"\b(?:flower|rose|jasmine)", "pencil": r"\bpencil", "cross": r"\b(?:cross|crucifix|rosary)\b",
                  "necklace": r"\b(?:necklace|beads|pearls)\b", "earrings": r"\bear-?rings?\b"}}


def _dressed(got: dict, known: list[str]) -> dict:
    look, text = art.tidy(got, art.PERSON), " ".join(known)
    for part, words in WORN.items():
        if look[part] in words and not re.search(words[look[part]], text, re.I):
            look[part] = "none"
    return look


PROFILE = obj(voice=TEXT, life=many(TEXT), spelling=obj(hi=TEXT, mr=TEXT, gu=TEXT), **dict.fromkeys(art.PERSON, TEXT))
NOW = obj(situation=TEXT, opening=TEXT)
SAME = obj(hi=TEXT, mr=TEXT, gu=TEXT)
HELLO = {"en": "I didn't hear you come in. Who are you?", "hi": "आप कब आए, पता ही नहीं चला। कौन हैं आप?",
         "mr": "तुम्ही कधी आलात, कळलंच नाही. कोण तुम्ही?", "gu": "તમે ક્યારે આવ્યા, ખબર જ ન પડી. કોણ છો તમે?"}


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\b(Mr|Mrs|Ms|Dr|St|Rev|Capt|Col)\. ", "\\1.\u00a0", text)
    return [s.replace("\u00a0", " ") for s in re.split(r"(?<=[.!?])[ \n]+", text) if s]


def _note(p: dict) -> str:
    """For passages told by the person themselves."""
    if not p.get("tells"):
        return ""
    who = "that person, whose name is not known yet: do not give one" if p["name"] == "The narrator" else p["name"]
    return f"Outside quotation marks, “I” in these passages is {who}. Everyone else in them is somebody else.\n"


def _unheard(sentence: str, text: str, own_names: list[str]) -> bool:
    """Whether it uses a name the passages never do: something the model remembers from elsewhere."""
    allowed = f" {plain(text)} {' '.join(plain(n) for n in own_names)} "
    return any(f" {plain(w)} " not in allowed for w in re.findall(r"(?<=[a-z,;] )[A-Z][a-z]{2,}", sentence) if w not in COMMON)


def _tail(texts: list[str], most: int) -> str:
    out, size = [], 0
    for t in reversed(texts):
        out.insert(0, t)
        size += len(t.split())
        if size > most:
            break
    return "\n\n".join(out)


def _profile(ask: Ask, pid: str, p: dict, known: list[str], said: list[str], chapter: int, taken: int) -> dict:
    """Voice, looks and lasting facts of someone who can now be talked to."""
    listed = "\n".join(f"{k}: {', '.join(v)}" for k, v in art.PERSON.items())
    name = label(p, chapter)
    got = ask.json("profile", pid, "You prepare a character for an actor and an illustrator. " + RULE, (
        f"Character: {name}.\n{_note(p)}\nWHAT THEY SAID\n{_tail(said, 900)}\n\nWHAT THEY LIVED THROUGH\n{_tail(known, 2500)}\n\n"
        f"voice: 25 to 45 words on {p['name']}'s work or place in life, temper and way of speaking, in the present tense. No events, nothing quoted.\n"
        "life: up to 3 short sentences to them, starting \"You\", with things that stay true for years and that the passages state: their work, family, home. No events, no feelings. Fewer if unsure.\n"
        f"spelling: the name {p['name']} in Hindi, Marathi and Gujarati script.\nThen choose one word from each list for their portrait, of {p['name']} and not of anyone they describe, fitting the place and time:\n{listed}"),
        PROFILE, "none", 900)
    facts = [s for s in got["life"][:3] if s.startswith("You") and not _unheard(s, " ".join(known), list(p["names"]))]
    sure = ask.judge("life", pid, _tail(known, 3500), {str(i): f"Do these passages, about {name}, plainly support this statement made to {name}: {s}" for i, s in enumerate(facts)}) if facts else {}
    look = _dressed(got, known)
    # The passages describe other people too, and those looks must not land on this one.
    seen = ask.judge("looks", pid, _tail(known, 3500), {
        "hair": f"Do these passages say that {name}, and not someone else, has {look['hair']} hair?", "hair_colour": f"Do these passages say that {name}, and not someone else, has {look['hair_colour']} hair?",
        "beard": f"Do these passages say that {name}, and not someone else, has a beard or moustache?", "age": f"Do these passages show that {name} is a child?"})
    pick = sum(map(ord, p["name"]))  # the same person always gets the same guess
    if seen["hair"] < .6:
        look["hair"] = (("long", "bun", "curly", "braid") if p["gender"] == "woman" else ("short", "curly", "short"))[pick % (4 if p["gender"] == "woman" else 3)]
    if seen["hair_colour"] < .6:
        look["hair_colour"] = ("black", "brown", "brown", "fair")[pick % 4]
    if p["gender"] == "woman" or look["beard"] != "none" and seen["beard"] < .6:
        look["beard"] = "none"
    if look["age"] == "child" and seen["age"] < .6:
        look["age"] = "young"
    if p["gender"] == "man" and look["clothes"] in ("dress", "sari"):
        look["clothes"] = "coat"
    sets = VOICES.get(p["gender"], VOICES["man"])
    return {"voice": got["voice"], "life": [[chapter, s] for i, s in enumerate(facts) if sure[str(i)] >= .7],
            "gender": {"man": "a man", "woman": "a woman"}.get(p["gender"], "a person"), "set": taken % len(sets),
            "portrait": art.person(look), "from_chapter": chapter, "situations": {}, "openings": {}, "opening_moods": {},
            "spelling": got["spelling"]}


def _moment(ask: Ask, p: dict, fresh: list[str], chapter: int, again: bool = True) -> dict:
    """Where they are now, and the first thing they say."""
    name, text = label(p, chapter), _tail(fresh, 2500)
    got = ask.json("moment", f"{chapter}", RULE, (
        f"{_note(p)}These are the latest things {name} has lived through or been told. situation: 25 to 50 words to {name}, starting \"You are\": where they are now, what has just "
        "happened to them and what weighs on them. Use names, not \"he\" or \"she\". Nothing that is not in the passages.\n"
        "opening: what they say aloud, in English, when a friendly stranger sits down beside them at this moment. One or two short complete sentences, 8 to 22 words, in the first person, "
        "about what is on their mind; it must make sense to someone who has heard nothing before. Not copied from the passages, not a greeting.\n"
        "Openings from other books, for the manner: \"Every door here is locked. Tell me, am I a guest or a prisoner?\" \"I gave away my last coins to save a girl I shall never see "
        "again. And then I was ashamed of it.\" \"He's eating soup at last! And his landlady blushes when I talk to her.\"\n\n" + text), NOW, "none", 700)
    parts, line = _sentences(got["situation"]), " ".join(got["opening"].split()).strip('"“”')
    parts = [s for s in parts if not _unheard(s, text, list(p["names"]))]
    if _unheard(line, text, list(p["names"])):
        line = ""
    sure = ask.judge("moment-check", f"{chapter}", _note(p) + text, {
        **{str(i): f"Do these passages, about {name}, support this: {s}" for i, s in enumerate(parts)},
        "opening": f"Do these passages, about {name}, give good grounds for their saying: {line}",
        "mood": {"ask": f"How does {name} feel at the end of these passages?", "options": {m: meaning for m, (meaning, _) in MOODS.items()}}})
    kept = " ".join(s for i, s in enumerate(parts) if sure[str(i)] >= .5)
    opening = None
    if again and not (sure["opening"] >= .4 and 4 <= len(line.split()) <= 34):  # one more try at a first line
        return _moment(ask, p, fresh, chapter, False)
    if sure["opening"] >= .4 and 4 <= len(line.split()) <= 34:
        same = ask.json("same", f"{chapter}", "You translate spoken lines from novels.", (
            f"Translate this line, spoken by a {p['gender'] if p['gender'] != 'unknown' else 'person'}, into Hindi, Marathi and Gujarati, each in its own script. Keep the exact meaning, "
            f"as natural everyday speech, with the right gender for the speaker and polite forms for the listener.\n\n{line}"), SAME, "none", 500)
        opening = {"en": line, **{k: " ".join(v.split()) for k, v in same.items()}}
    return {"situation": kept or f"You are {p['name']}.", "opening": opening, "mood": max(sure["mood"], key=sure["mood"].get)}


def prepare(client, title: str, author: str, number: int, paragraphs: list[str], state: dict, say=lambda step: None, heading: str = "") -> dict:
    """Work out one chapter and return the new state. `number` must follow the last chapter prepared."""
    state = json.loads(json.dumps(state)) if state else {"prepared": 0, "version": VERSION, "cast": {}, "people": {}, "units": [], "facts": None, "names": {}}
    if number != state["prepared"] + 1:
        raise Trouble("Chapters have to be got ready in order.")
    ask, cast = Asking(client), state["cast"]
    chapter = Segment(f"{number}.1", number, f"Chapter {number}", paragraphs)
    with ThreadPoolExecutor(4) as pool:
        early = pool.submit(_foresee, ask, title, author) if state["facts"] is None else None
        say("Finding out who's in it")
        teller = _meet(ask, chapter, cast, heading)
        for i, p in cast.items():  # someone met before their name was known
            if (old := p.pop("was", "")) in state["people"]:
                state["people"].setdefault(i, state["people"][old])
                del state["people"][old]
        if early:
            try:
                state["facts"] = early.result()
            except Exception as e:
                print(f"No spoilers listed: {e}", flush=True)
                state["facts"] = []
        say("Working out who saw what")
        units = _units(ask, chapter, cast, teller)
        given = [g for group in pool.map(lambda u: grants(ask, u, cast, []), units) for g in group]
        state["units"] += [{"id": u.id, "chapter": number, "first": u.first, "paragraphs": len(u.paragraphs), "title": u.title or f"Chapter {number}"} for u in units]
        memories = {}
        for pid, p in cast.items():
            memories[pid] = memory = P.Memory(units, given, pid)
            for k, v in passages(units, given, pid).items():
                p[k] |= v
            p["words"] += memory.words(number)
            p["said"] += sum(len(t.split()) for *_, t in P.own_words(units, pid, number))
        ready = sorted((i for i, p in cast.items() if p["said"] >= SAID and p["words"] >= KNOWN and (p["gender"] in ("man", "woman") or i.startswith("narrator"))), key=lambda i: -(cast[i]["said"] + cast[i]["words"] / 4))
        new = [i for i in ready if i not in state["people"]][:max(0, TALKERS - len(state["people"]))]
        say("Hearing how they talk")
        fresh = {i: memories[i].passages(number, new=True) for i in [*state["people"], *new]}
        said = {i: [t for *_, t in P.own_words(units, i, number)] for i in new}
        made = {i: pool.submit(_profile, ask, i, cast[i], fresh[i], said[i], number, len(state["people"]) + k) for k, i in enumerate(new) if fresh[i]}
        # Drawn before their name or sex was known: do it again, now that it is.
        redo = [i for i, person in state["people"].items() if person["made_for"] != [cast[i]["name"], cast[i]["gender"]] and fresh.get(i)]
        made |= {i: pool.submit(_profile, ask, i, cast[i], fresh[i], [t for *_, t in P.own_words(units, i, number)], number, state["people"][i]["set"]) for i in redo}
        for i, job in made.items():
            try:
                person = job.result()
            except (ValueError, KeyError) as e:  # they can be met a chapter later
                print(f"{i} left out of chapter {number}: {e}", flush=True)
                continue
            state["names"][cast[i]["name"]] = person.pop("spelling")
            person["made_for"] = [cast[i]["name"], cast[i]["gender"]]
            if old := state["people"].get(i):
                person |= {k: old[k] for k in ("from_chapter", "situations", "openings", "opening_moods")}
            state["people"][i] = person
        now = {i: pool.submit(_moment, ask, cast[i], fresh[i], number) for i in state["people"] if sum(len(t.split()) for t in fresh[i]) > 60}
        for i, job in now.items():
            person = state["people"][i]
            try:
                m = job.result()
            except (ValueError, KeyError) as e:
                print(f"No new moment for {i} in chapter {number}: {e}", flush=True)
                m = {"situation": f"You are {cast[i]['name']}.", "opening": None, "mood": "calm"}
                if person["situations"]:
                    continue
            person["situations"][str(number)] = m["situation"]
            if m["opening"] or not person["openings"]:
                person["openings"][str(number)] = m["opening"] or HELLO
                person["opening_moods"][str(number)] = m["mood"]
        say("Checking for spoilers")
        for i in [i for i, person in state["people"].items() if not person["situations"]]:  # too little happened to them yet
            person = state["people"][i]
            person["situations"][str(number)] = f"You are {cast[i]['name']}."
            person["openings"][str(number)], person["opening_moods"][str(number)] = HELLO, "calm"
        _reveal(ask, pool, state, cast, paragraphs, fresh, number)
    state["prepared"], state["version"] = number, VERSION
    return state


def _units(ask: Ask, chapter: Segment, cast: dict, teller: str) -> list[Unit]:
    from .ingest import read
    if not teller:
        return units_of(ask, chapter, cast, False)
    rows = read.observe(ask, chapter, cast, teller)
    starts = read.cut_scenes(rows, [len(p.split()) for p in chapter.paragraphs])
    ends = [*(n - 1 for n in starts[1:]), len(chapter.paragraphs)]
    return [Unit(f"{chapter.chapter}.{k}", chapter.chapter, "scene", f"Told by {cast[teller]['name']}", chapter.paragraphs[a - 1:b], a, writer=teller, rows=rows[a - 1:b])
            for k, (a, b) in enumerate(zip(starts, ends), 1)]


def _reveal(ask, pool, state, cast, paragraphs, fresh, number):
    """Which of the foreseen spoilers this chapter has now told the reader, and which of its people."""
    def told(text, facts, who=""):
        out: dict = {}
        for a, b in P.windows(text) if text and facts else []:
            asked = f"{who} saw, heard or read exactly these passages. " if who else ""
            got = ask.judge("told", str(number), "\n\n".join(text[a - 1:b]), {f["id"]: f"{asked}Do these passages already tell this, or the main event in it, even if some details differ: {f['text']}?" for f in facts})
            out = {k: max(v, out.get(k, 0)) for k, v in got.items()}
        return {k for k, v in out.items() if v >= .5}  # what is already told is no spoiler, and must not silence anyone
    open_ = [f for f in state["facts"] if f["reader"] == 9999]
    for i in told(paragraphs, open_):
        next(f for f in open_ if f["id"] == i)["reader"] = number
    shown = [f for f in state["facts"] if f["reader"] <= number]
    jobs = {i: pool.submit(told, fresh.get(i, []), [f for f in shown if i not in f["knows"]], label(cast[i], number)) for i in state["people"]}
    for i, job in jobs.items():
        for k in job.result():
            next(f for f in shown if f["id"] == k)["knows"][i] = number


# --- Talking -----------------------------------------------------------------

class OwnBook(IngestedBook):
    """A reader's book, put together from what their browser sends for one conversation."""
    private = True

    def __init__(self, title: str, chapters: list[list[str]], state: dict):
        last = min(int(state["prepared"]), len(chapters))
        self.segments = [Segment(u["id"], u["chapter"], u["title"], chapters[u["chapter"] - 1][u["first"] - 1:u["first"] - 1 + u["paragraphs"]])
                         for u in state["units"] if u["chapter"] <= last]
        self.characters = {}
        for pid, person in state["people"].items():
            p = state["cast"][pid]
            names = list(p["names"])
            voices = VOICES.get(p["gender"], VOICES["man"])[int(person["set"]) % 3]
            self.characters[pid] = {
                **{k: person[k] for k in ("voice", "life", "gender", "from_chapter", "situations", "openings", "opening_moods")},
                **{k: p[k] for k in ("knows", "witnessed", "heard")}, "name": p["name"], "signs": names,
                "called": ", ".join(names[:5]) + " (or simply \"he\" or \"she\")",
                "voices": {l: {"model": "bulbul:v4-flash", "speaker": v} for l, v in zip(("en", "hi", "mr", "gu"), voices)}}
        names = {p["name"]: {l: p["name"] for l in ("hi", "mr", "gu")} for p in state["cast"].values()} | state["names"]
        self.config = {"title": title, "epub": "own.epub", "last_supported_chapter": last, "names": names, "facts": state["facts"] or []}
