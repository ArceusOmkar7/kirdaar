"""Does search find the right passages? python -m kirdaar.retrievaltest

Costs almost nothing: it uses embeddings only, never the chat model. For each
question it asks how many words must be recalled before the answer is among them.
"""
import argparse
import json
import re
from pathlib import Path

from . import memory
from .book import BOOKS, Book
from .meter import Metered

TESTS = Path(__file__).resolve().parent.parent / "tests"
BUDGETS = (500, 1000, 1500, 2000, 3000)
SETTINGS = {  # word bonus, weight of the earlier turn, weight of a neighbour
    "meaning only": (0, 0, 0),
    "+ neighbours": (0, 0, 0.3),
    "+ earlier turn": (0, 0.35, 0.3),
    "+ words and names": (0.06, 0.35, 0.3),
    "stronger words": (0.12, 0.35, 0.3)}


class Remembered:
    """Keeps query vectors too, so comparing settings again is free."""
    def __init__(self, client):
        self.client, self.store = client, memory.Vectors(BOOKS / ".cache" / "queries.bin")

    def embed(self, texts):
        if any("| query:" not in t for t in texts):
            return self.client.embed(texts)
        return [[x / length for x in v] for v, length in self.store.get(self.client, texts)]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--questions", type=Path, help="a file like the `extra` list in tests/retrieval.json")
    p.add_argument("--words-only", action="store_true", help="offline: no embeddings at all")
    a = p.parse_args()
    book, client = Book("dracula"), None if a.words_only else Remembered(Metered())
    if a.questions:
        asked = json.loads(a.questions.read_text("utf-8"))
    else:
        data = json.loads((TESTS / "retrieval.json").read_text("utf-8"))
        asked = [q | {"passage": data["recall"][q["id"]]}
                 for q in json.loads((TESTS / "recall.json").read_text("utf-8"))] + data["extra"]
    memories = {}
    settings = {"words and names only": (1, 0.35, 0.3)} if a.words_only else SETTINGS
    for label, setting in settings.items():
        memory.WORD_BONUS, memory.EARLIER, memory.NEIGHBOUR = setting
        needed: dict[str, list[float]] = {}
        missed, always = [], 0
        for q in asked:
            point = (q["character"], q["chapter"])
            m = memories.setdefault(point, memory.Memory(book, *point))
            right = {i for i, p in enumerate(m.passages) if re.search(q["passage"], p.text)}
            if not right:
                raise SystemExit(f"No passage answers {q['id']}: fix its pattern")
            for language, question in q["ask"].items():
                before = q.get("before", {}).get(language, "")
                if a.words_only:
                    scores = m.word_scores(question, before)
                else:
                    scores = m.scores(client, question, before)
                always += bool(right & m.latest)
                need = next((b for b in BUDGETS if right & (m.choose(scores, b) | m.latest)), 10**6)
                needed.setdefault(language, []).append(need)
                if need > memory.RECALLED:
                    missed.append(f"{q['id']} {language}")
        every = [n for ns in needed.values() for n in ns]
        print(f"{label}: " + ", ".join(f"{b} words {sum(n <= b for n in every)}/{len(every)}" for b in BUDGETS)
              + f" ({always} of them always in the prompt)")
        print("    by language at the normal length: " + ", ".join(
            f"{l} {sum(n <= memory.RECALLED for n in ns)}/{len(ns)}" for l, ns in needed.items()))
        if label != "meaning only" and (a.words_only or label == "+ words and names"):
            print("    missed: " + ", ".join(missed))


if __name__ == "__main__":
    main()
