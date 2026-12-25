"""Do characters remember what they should? python -m kirdaar.recalltest

Each question has a fact the character knows at that point. Prism marks whether
the reply shows it. Read the replies too: marks are only a guide.
"""
import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .book import Book
from .meter import Metered
from .talk import Conversation

QUESTIONS = Path(__file__).resolve().parent.parent / "tests" / "recall.json"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--questions", type=Path, default=QUESTIONS)
    p.add_argument("--languages", nargs="+", default=["en", "hi", "mr", "gu"])
    p.add_argument("--only", nargs="+", help="question ids")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--out", type=Path, default=Path("recalltest.json"))
    a = p.parse_args()
    book, client = Book("dracula"), Metered()

    def run(case):
        q, language = case
        row = {"id": q["id"], "character": q["character"], "chapter": q["chapter"], "language": language,
               "asked": q["ask"][language], "fact": q["fact"]}
        try:
            client.local.calls = []
            talk = Conversation(book, client, q["character"], q["chapter"], language)
            start = time.time()
            reply = talk.say(row["asked"])
            row |= {"reply": reply.text, "seconds": round(time.time() - start, 2), "rejected": len(reply.rejected), "drafts": reply.rejected,
                    "prompt_tokens": max((c["tokens"] for c in client.local.calls if "chat" in c["path"]), default=0),
                    "rupees": sum(c["rupees"] for c in client.local.calls)}
            marks = client.yes_no({"question": row["asked"], "reply": reply.text}, {
                "right": f"Does the reply state or clearly show that: {q['fact']}?",
                "denies": "Does the reply say the speaker does not know, or has never heard of, the thing asked about?"})
            return row | {k: round(v, 2) for k, v in marks.items()}
        except Exception as e:
            return row | {"error": str(e)}

    questions = [q for q in json.loads(a.questions.read_text("utf-8")) if not a.only or q["id"] in a.only]
    # Grouped by character and point, so the provider's prompt cache is used.
    cases = [(q, l) for q in sorted(questions, key=lambda q: (q["character"], q["chapter"])) for l in a.languages]
    with ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(run, cases))
    a.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
    ok = [r for r in rows if "error" not in r]
    if ok:
        def share(rs): return f"{sum(r['right'] >= 0.5 for r in rs)}/{len(rs)}"
        print(f"Remembered {share(ok)}, denied knowing {sum(r['denies'] >= 0.5 for r in ok)}")
        for key in ("language", "character", "chapter"):
            print("  " + ", ".join(f"{v}: {share([r for r in ok if r[key] == v])}" for v in dict.fromkeys(r[key] for r in ok)))
        print(f"Median turn {statistics.median(r['seconds'] for r in ok):.1f}s, prompt "
              f"{statistics.median(r['prompt_tokens'] for r in ok):.0f} tokens, ₹{statistics.mean(r['rupees'] for r in ok):.2f} a turn")
    print(f"{len(rows) - len(ok)} errors. {client.who} has spent ₹{client.spent():.1f}. Replies in {a.out}")
    for r in rows:
        if "error" in r:
            raise SystemExit(r["error"])


if __name__ == "__main__":
    main()
