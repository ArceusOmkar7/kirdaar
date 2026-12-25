"""Run every step and write the results as readable files.

books/<slug>.ingest/   cast, units, knowledge with evidence, facts, rejected claims, cost, and the cache
books/<slug>.auto.json what the app reads, through kirdaar.ingest.book.IngestedBook
"""
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import people as P
from .ask import Ask
from .cast import find_cast
from .know import details, grants, later_readers
from .read import Unit, units_of
from .text import is_documents, ranges, read_book

TALKERS = 6


def save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_text(text + "\n", "utf-8")


def overrides(folder: Path) -> dict:
    """Corrections made by a person. The pipeline never writes this file."""
    file = folder / "overrides.json"
    return {"merge": [], "remove": [], "add": [], **(json.loads(file.read_text("utf-8")) if file.exists() else {})}


def merge_people(cast: dict, merges: list[dict]) -> None:
    for m in merges:
        gone, into = cast.pop(m["from"]), cast[m["into"]]
        for n, c in gone["names"].items():
            into["names"][n] = min(c, into["names"].get(n, c))
        into["mentions"] += gone["mentions"]
        into["first_chapter"] = min(into["first_chapter"], gone["first_chapter"])


def correct(given: list[dict], fixes: dict) -> list[dict]:
    """Remove or add paragraphs, marking what a person added."""
    out = []
    for g in given:
        numbers = {n for a, b in g["paragraphs"] for n in range(a, b + 1)}
        for r in fixes["remove"]:
            if (r["who"], r["unit"]) == (g["who"], g["unit"]):
                numbers -= {n for a, b in r.get("paragraphs", [[1, 10**4]]) for n in range(a, b + 1)}
        if numbers:
            out.append({**g, "paragraphs": ranges(numbers)})
    return out + [{"form": "whole", "how": "added by hand", **a, "by_hand": True} for a in fixes["add"]]


def passages(units: list[Unit], given: list[dict], person: str) -> dict:
    """Grants as `knows` (whole units), `witnessed` ([first, last, chapter]) and `heard` (speech only)."""
    sizes = {u.id: len(u.paragraphs) for u in units}
    memory = P.Memory(units, given, person)
    out = {"knows": {}, "witnessed": {}, "heard": {}}

    def parts(table, unit, skip):
        by_chapter = defaultdict(list)
        for (u, n), c in table.items():
            if u == unit and skip.get((u, n), 10**6) > c:
                by_chapter[c].append(n)
        return sorted([a, b, c] for c, numbers in by_chapter.items() for a, b in ranges(numbers))

    for unit, size in sizes.items():
        chapters = [memory.when.get((unit, n), 10**6) for n in range(1, size + 1)]
        whole = max(chapters)
        if whole < 10**6:
            out["knows"][unit] = whole
        if min(chapters) < whole and (some := [r for r in parts(memory.when, unit, {}) if r[2] < whole]):
            out["witnessed"][unit] = some
        if some := [r for r in parts(memory.heard, unit, memory.when) if r[2] < whole]:
            out["heard"][unit] = some
    return {k: v for k, v in out.items() if v or k == "knows"}


def early_name(p: dict) -> tuple[str, dict]:
    """The name to use at first, and later names by chapter: a married name is itself a spoiler."""
    start = p["from_chapter"]
    early = [n for n, c in p["names"].items() if c <= start and n not in p["changed"]]
    early = early or [n for n, c in p["names"].items() if c <= start] or list(p["names"])
    main = p["name"] if p["name"] in early else max(early, key=lambda n: (" " in n, len(n)))
    later: dict = {}
    for n in p["changed"]:
        if n != main and p["names"][n] >= start and len(n) > len(later.get(str(p["names"][n]), "")):
            later[str(p["names"][n])] = n
    return main, later


def ingest(slug: str, books: Path, client, last: int, workers: int = 3, talkers: int = TALKERS, map_only: bool = False, cache: Path | None = None,
           say=print) -> dict:
    """With `map_only`, stop at who is there and who knows what. Facts, voices, situations and opening
    lines are then written by a person in books/<slug>.json, which is laid over the result."""
    folder = books / f"{slug}.ingest"
    ask = Ask(client, cache or folder / "cache")
    fixes = overrides(folder)
    everything = read_book(books / f"{slug}.epub")
    documents = is_documents(everything)
    segments = [s for s in everything if s.chapter <= last]
    cast, unsorted = find_cast(ask, segments)
    merge_people(cast, fixes["merge"])
    say(f"{len(segments)} segments, told in {'documents' if documents else 'scenes'}; {len(cast)} people")

    with ThreadPoolExecutor(workers) as pool:
        units = [u for group in pool.map(lambda s: units_of(ask, s, cast, documents), segments) for u in group]
        say(f"{len(units)} units")
        found = [([], [], [])] * len(units) if map_only else list(pool.map(lambda u: details(ask, u, cast), units))
        given = [g for group in pool.map(lambda x: grants(ask, x[0], cast, x[1][0]), zip(units, found)) for g in group]
    told = [t for _, ts, _ in found for t in ts]
    rejected = [r for *_, rs in found for r in rs]
    if documents:
        later, not_sure = later_readers(ask, units, cast, given)
        given, rejected = given + later, rejected + not_sure
    given = correct(given, fixes)
    if bad := P.check_quotes(units, given):
        raise AssertionError(f"{len(bad)} grants have no evidence in the text, first: {bad[0]}")
    say(f"{len(given)} grants, {len(rejected)} claims rejected")

    P.rank(units, cast, given, last)
    main = [p for p in cast if cast[p]["from_chapter"]][:talkers]
    if map_only:
        plot, more = [], []
    else:
        P.deaths(ask, units, cast, main)
        plot, more = P.facts(ask, units, cast, given, main, last)
    rejected += more
    characters = {}
    for pid in main:
        p = cast[pid]
        name, renamed = early_name(p)
        if map_only:
            characters[pid] = {"name": name, **({"renamed": renamed} if renamed else {}),
                               "from_chapter": p["from_chapter"], **passages(units, given, pid)}
            continue
        manner = P.voice(ask, units, cast, pid)
        end = min(last, p.get("dies_in", last + 1) - 1)
        if end < p["from_chapter"]:
            say(f"{pid} dies before anyone could talk to them")
            continue
        situations, openings = P.moments(ask, units, cast, given, pid, end)
        characters[pid] = {
            "name": name, **({"renamed": renamed} if renamed else {}),
            "gender": {"man": "a man", "woman": "a woman"}.get(p["gender"], "a person"),
            "speakers": P.SPEAKERS.get(p["gender"], P.SPEAKERS["man"]), "voice": manner["voice"], "traits": manner["traits"],
            "from_chapter": p["from_chapter"], **({"to_chapter": end} if end < last else {}),
            "situations": situations, "openings": openings, **passages(units, given, pid)}
    config = {"title": slug.title(), "epub": f"{slug}.epub", "last_supported_chapter": last, "ingested": True,
              # The model's own scene titles stay in units.json: the speaking model must not see them, since a title
              # can tell someone who knows only part of the scene what happened in the rest.
              "units": [{"id": u.id, "chapter": u.chapter, "kind": u.kind, "first": u.first, "paragraphs": len(u.paragraphs),
                         "title": u.title if u.kind == "document" else f"Chapter {u.chapter}, scene {u.id.split('.')[1]}"}
                        for u in units],
              "names": {} if map_only else P.spellings(ask, cast, main), "characters": characters,
              "facts": [{k: f[k] for k in ("id", "text", "reader", "knows")} for f in plot]}

    cost: dict = defaultdict(lambda: {"calls": 0, "rupees": 0.0, "seconds": 0.0, "tokens": 0, "out": 0})
    for c in ask.used:
        for total in (cost[c["stage"]], cost["total"]):
            total["calls"] += 1
            for k in ("rupees", "seconds", "tokens", "out"):
                total[k] = round(total[k] + c.get(k, 0), 4)
    save(folder / "cast.json", {"people": cast, "names_not_placed": unsorted})
    save(folder / "units.json", [u.about() for u in units])
    save(folder / "knowledge.json", {p: [{k: v for k, v in g.items() if k != "who"} for g in given if g["who"] == p]
                                     for p in cast if any(g["who"] == p for g in given)})
    save(folder / "told.json", told)
    save(folder / "facts.json", plot)
    save(folder / "rejected.json", rejected)
    save(folder / "reader_only.json", reader_only(units, given))
    save(folder / "cost.json", cost)
    save(books / f"{slug}.auto.json", config)
    return {"cast": cast, "units": units, "given": given, "config": config, "cost": cost}


def reader_only(units: list[Unit], given: list[dict]) -> dict:
    """Paragraphs that no character is known to know: only the narrator and the reader do."""
    out = {}
    for u in units:
        known = {n for g in given if g["unit"] == u.id for a, b in g["paragraphs"] for n in range(a, b + 1)}
        if left := set(range(1, len(u.paragraphs) + 1)) - known:
            out[u.id] = ranges(left)
    return out
