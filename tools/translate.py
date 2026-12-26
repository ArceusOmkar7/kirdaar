"""Write books/lines.json: first lines in every language, as people talk, and names in those that came after the first four.

    python tools/translate.py            # only what is missing; spends credits, see kirdaar/meter.py
"""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kirdaar.book import BOOKS
from kirdaar.languages import FIRST, LANGUAGES, how_to_talk, written_in
from kirdaar.meter import Metered
from kirdaar.shelf import SHELF, open_book

OUT = BOOKS / "lines.json"
TASK = """These are first lines from an app where readers talk to people from an old novel. Say each one the way that person would say it today to a new friend, in {language}, in {language} script only.
{spoken}
The speaker is {who}, {gender}: use the matching verb forms. Keep what is said and the feeling, not the wording: no word-for-word translation. Add nothing new. One or two short sentences. Never assume whether the friend is a man or a woman.
Spell names like this: {names}

{lines}

Answer with the same numbers, one line each: number | line"""
NAMES = "Write how each of these names is spelled in {language} script, as in a {language} newspaper. Keep their order, one line each: number | spelling. Nothing else.\n\n{names}"
TURN = {"crime": {"razumihin": 1, "nastasya": 1}}  # a second voice, where two of a gender share a book


def rows(text: str) -> dict[str, str]:
    plain = lambda k: "".join(str(int(c)) if c.isdigit() else c for c in k)  # some number the lines in their own digits
    return {plain(k.strip(" .*`")): " ".join(v.split()).strip("\"“” ") for k, v in re.findall(r"(?m)^([^|\n]+)\|([^|\n]+)\|?\s*$", text)}


def ask(client, task: str, wanted: list[str], language: str) -> dict[str, str]:
    """Ask until every line is there and in the right script; three times at most."""
    done: dict[str, str] = {}
    for _ in range(3):
        got = rows(client.chat([{"role": "user", "content": task}], max_tokens=6000))
        done |= {k: got[k] for k in wanted if k not in done and k in got and written_in(got[k], language)}
        if len(done) == len(wanted):
            break
    return done


def main() -> None:
    client, out = Metered(), json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    more = list(LANGUAGES)  # the first four too: what stands in the books was written before we knew how they should sound
    for slug in SHELF:
        book, kept = open_book(slug), out.setdefault(slug, {"names": {}, "openings": {}, "set": TURN.get(slug, {})})

        original = {who: {c: l["en"] for c, l in person["openings"].items()} for who, person in open_book(slug, lines=False).characters.items()}

        def one(language: str) -> str:
            missing = [n for n in book.config["names"] if language not in FIRST and language not in kept["names"].get(n, {})]
            if missing:
                for n, spelt in ask(client, NAMES.format(language=LANGUAGES[language], names="\n".join(f"{i} | {n}" for i, n in enumerate(missing))), [str(i) for i in range(len(missing))], language).items():
                    kept["names"].setdefault(missing[int(n)], {})[language] = spelt
            names = ", ".join(f"{n}: {v[language]}" for n, v in book.config["names"].items() if language in v) or "as they are"
            for who, person in book.characters.items():
                lines = {c: l for c, l in person["openings"].items() if language not in kept["openings"].get(who, {}).get(c, {})}
                for part in [list(lines)[i:i + 10] for i in range(0, len(lines), 10)]:
                    task = TASK.format(language=LANGUAGES[language], spoken=how_to_talk(language), who=book.name(who, book.config["last_supported_chapter"]), gender=person["gender"], names=names,
                                       lines="\n".join(f"{c} | {original[who][c]}" for c in part))
                    for c, said in ask(client, task, part, language).items():
                        kept["openings"].setdefault(who, {}).setdefault(c, {})[language] = said
            return language

        with ThreadPoolExecutor(7) as pool:
            for language in pool.map(one, more):
                have = sum(language in l for who in kept["openings"].values() for l in who.values())
                print(slug, LANGUAGES[language], f"{have} first lines, {sum(language in n for n in kept['names'].values())} names", flush=True)
                OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"spent {client.spent():.2f}")


if __name__ == "__main__":
    main()
