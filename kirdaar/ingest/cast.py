"""Who is in the book. Code finds every name; the model only sorts names into people."""
import re
from collections import Counter, defaultdict

from ..epub import Segment
from .ask import NUMBER, TEXT, YES, Ask, many, obj
from .text import plain

TITLES = (r"(?:(?:Mr|Mrs|Ms|Dr|Prof|St)\.|Mr|Mrs|Ms|Dr|Miss|Sir|Lord|Lady|Madam|Madame|Count|Countess|Professor|"
          r"Captain|Sister|Mother|Father|Prince|Princess|Uncle|Aunt)")
WORD = r"[A-Z][a-zà-ÿ]*(?:[’'][A-Z])?[a-zà-ÿ]+(?:-[A-Z]?[a-z]+)*(?![’'](?:ll|ve|m|d|t|re)\b)"
NAME = re.compile(rf"\b(?:{TITLES}\s+)?{WORD}(?:\s+(?:[A-Z]\.\s+)?(?:(?:von|van|de|der)\s+)?{WORD}){{0,3}}")
START = re.compile(r"(?:^|[.!?:…]['”’)]*\s+|[“‘(—]\s*)$")
COMMON = set("""I The A An And But Or So If In On At To Of It He She We They You His Her My Your Our Their This That These Those There
Then When Where What Who Why How Which Well Oh Ah Yes No Not Now Here Come Do Did Don Is Was Are Were Be Have Has Had Can Could Will Would
Shall Should May Might Must Let For From With As By All Some Any One Two Only Even Just God Lord Good Listen Look Stay Damn Hang Tell Excuse
Allow Nonsense Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August September October
November December English German French Russian Christian Christmas Easter""".split())


def names_in(segments: list[Segment], least: int = 2) -> dict[str, dict]:
    """Capitalised names with how often and where they occur, and lines that show them in use."""
    seen = []
    for s in segments:
        title = "" if re.match(r"(?i)(part|chapter|book)\b", s.title) else s.title
        for p in [title.title() if title.isupper() else title, *s.paragraphs]:
            for m in NAME.finditer(p):
                words = m.group(0).split()
                while len(words) > 1 and words[0] in COMMON:
                    words = words[1:]
                seen.append((words, s.chapter, p, m, bool(START.search(p[:m.start()]))))
    alone = Counter(" ".join(w) for w, _, _, _, opens in seen if not opens)
    count, inside, chapter, lines = Counter(), Counter(), {}, defaultdict(list)
    for words, number, p, m, opens in seen:
        # The first word of a sentence is capitalised whatever it is: "Meanwhile Raskolnikov".
        if opens and len(words) > 1 and alone[" ".join(words[1:])] > alone[" ".join(words)] and not re.fullmatch(TITLES, words[0]):
            words, opens = words[1:], False
        name = " ".join(words)
        if name in COMMON or len(name) < 3:
            continue
        count[name] += 1
        inside[name] += len(words) > 1 or not opens
        chapter.setdefault(name, number)
        if len(lines[name]) < 2 or (len(lines[name]) < 3 and number > chapter[name]):
            lines[name].append(p[max(0, m.start() - 70):m.end() + 60].strip())
    return {n: {"count": count[n], "chapter": chapter[n], "lines": lines[n]}
            for n in count if inside[n] and (count[n] >= least or " " in n)}


GROUP = """Below are the capitalised names found by a program in a novel, each with how often it occurs, the first
chapter it occurs in, and lines where it is used. Sort them into the people of the story.

- One entry for each person. Put every form of that person's name into `names`: full name, Christian name, surname,
  pet name, name with a title, married name, misspelling. Copy each form exactly from the list.
- In Russian novels one person has a Christian name with patronymic, a surname, and pet names: all belong together.
- A name that two people share (a family surname, a bare patronymic) goes to the person it nearly always means here; if it means several, leave it out.
- Relatives are different people. If you are not sure that two names are one person, make two entries.
- Leave out places, peoples, books, saints, historical people, firms, ships and words that are not names.
- `full`: the clearest name from `names`. `described`: up to 3 phrases the narrator uses for them instead of a name, such as "the old woman".
- `gender`: man, woman, or unknown.
- `changed`: names in `names` that the person only gets later in the story, by marriage, inheritance or a revealed identity.

{names}"""

PEOPLE = obj(people=many(obj(full=TEXT, names=many(TEXT), described=many(TEXT), gender=TEXT, changed=many(TEXT))))


def find_cast(ask: Ask, segments: list[Segment]) -> tuple[dict[str, dict], dict[str, int]]:
    found = names_in(segments)
    listing = "\n".join(f"- {n} ({d['count']}, ch. {d['chapter']}): " + " | ".join(d["lines"])
                        for n, d in sorted(found.items(), key=lambda x: -x[1]["count"]))
    people = ask.json("cast", "all", "You are a careful indexer of novels.", GROUP.format(names=listing), PEOPLE, "none", 12000)["people"]
    out, taken = {}, {}
    for p in people:
        names = [n for n in dict.fromkeys([p["full"], *p["names"]]) if n in found and n not in taken]
        if not names:
            continue
        pid = plain(max(names, key=lambda n: (n == p["full"], found[n]["count"]))).replace(" ", "_")
        taken |= {n: pid for n in names}
        out[pid] = {
            "name": p["full"] if p["full"] in names else names[0], "gender": p["gender"],
            "names": {n: found[n]["chapter"] for n in sorted(names, key=lambda n: found[n]["chapter"])},
            "described": p["described"], "changed": [n for n in p["changed"] if n in names],
            "mentions": sum(found[n]["count"] for n in names),
            "first_chapter": min(found[n]["chapter"] for n in names)}
    # A phrase given to two people ("the young man") would make each look present in the other's scenes.
    phrases = Counter(d.lower() for p in out.values() for d in set(p["described"]))
    for p in out.values():
        p["described"] = [d for d in p["described"] if phrases[d.lower()] == 1]
    out = dict(sorted(out.items(), key=lambda x: -x[1]["mentions"]))
    left = {n: d["count"] for n, d in found.items() if n not in taken}
    return out, left
