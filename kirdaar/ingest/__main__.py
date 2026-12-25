"""python -m kirdaar.ingest crime --to 14             ingest, resuming from the cache
python -m kirdaar.ingest crime --to 14 --estimate   no API calls: check the run and guess its price
python -m kirdaar.ingest crime --split              no API calls: list the chapters and documents found"""
import argparse
import json
import tempfile
from pathlib import Path

from ..book import BOOKS
from .build import ingest
from .text import is_documents, read_book


def main():
    a = argparse.ArgumentParser(prog="kirdaar.ingest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("slug")
    a.add_argument("--to", type=int, help="last chapter to process, counted through the whole book")
    a.add_argument("--workers", type=int, default=3)
    a.add_argument("--talkers", type=int, default=6, help="how many characters get a voice and openings")
    a.add_argument("--map-only", action="store_true", help="only who is there and who knows what")
    a.add_argument("--estimate", action="store_true")
    a.add_argument("--split", action="store_true")
    o = a.parse_args()
    segments = read_book(BOOKS / f"{o.slug}.epub")
    last = o.to or segments[-1].chapter
    if o.split:
        print("documents" if is_documents(segments) else "narrated")
        for s in segments:
            print(f"{s.id:6} {len(s.paragraphs):4} paragraphs {len(s.text.split()):6} words  {s.title[:80]}")
    elif o.estimate:
        from .dry import Dry
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / f"{o.slug}.epub").symlink_to((BOOKS / f"{o.slug}.epub").resolve())
            cost = ingest(o.slug, t, Dry(), last, o.workers, o.talkers, o.map_only)["cost"]
        for stage, c in cost.items():
            print(f"{stage:13} {c['calls']:5} calls {c['tokens']:9.0f} in {c['out']:7.0f} out  Rs {c['rupees']:.2f}")
    else:
        from ..meter import Metered
        client = Metered()
        client.http.timeout = 300
        result = ingest(o.slug, BOOKS, client, last, o.workers, o.talkers, o.map_only)
        print(json.dumps(result["cost"]["total"]))


if __name__ == "__main__":
    main()
