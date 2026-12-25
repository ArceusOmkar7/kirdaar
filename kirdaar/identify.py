"""Which book is this? First what the file says, then a search the reader chooses from.

Many EPUBs carry a title and author. Others say "Unknown", or only have a file name, so
what is found there is searched for in Open Library (free, no key), and the reader picks.
"""
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import httpx

SEARCH = "https://openlibrary.org/search.json"
COVER = "https://covers.openlibrary.org/b/id/{}-M.jpg"
FIELDS = "key,title,author_name,first_publish_year,cover_i,language"
EMPTY = re.compile(r"(?i)^(unknown|untitled|no title|title|author|book|none|n/?a|converted|document\d*|\W*)$")


def _good(text: str | None) -> str:
    text = " ".join((text or "").split())
    return "" if EMPTY.match(text) else text


def from_file(path: Path, name: str = "") -> dict:
    """Title, author, ISBN and language as far as the file gives them. `sure` if it names both title and author."""
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    found: dict[str, list] = {"title": [], "creator": [], "identifier": [], "language": []}
    with zipfile.ZipFile(path) as z:
        box = ET.fromstring(z.read("META-INF/container.xml"))
        opf = next(e.get("full-path") for e in box.iter() if tag(e) == "rootfile")
        for e in ET.fromstring(z.read(posixpath.normpath(opf))).iter():
            if tag(e) in found and _good(e.text):
                found[tag(e)].append(_good(e.text))
    isbn = next((d for i in found["identifier"] if re.fullmatch(r"97[89]\d{10}|\d{9}[\dX]", d := re.sub(r"(?i)^(urn:)?isbn:?|[\s-]", "", i))), "")
    title, author = next(iter(found["title"]), ""), next(iter(found["creator"]), "")
    guessed = not title
    if guessed:  # "the_guide-rk_narayan (1).epub"
        stem = re.sub(r"\(.*?\)|\[.*?\]|\b(z-?lib\S*|epub|ebook)\b", " ", Path(name or path.name).stem, flags=re.I)
        title = _good(re.sub(r"[_\-.+]+", " ", stem))
    return {"title": title, "author": author, "isbn": isbn, "language": next(iter(found["language"]), ""),
            "sure": bool(title and author and not guessed)}


def search(title: str, author: str = "", isbn: str = "", most: int = 6, http: httpx.Client | None = None) -> list[dict]:
    """Books to choose from. Tries the ISBN, then title with author, then all the words together."""
    http = http or httpx.Client(timeout=7, headers={"User-Agent": "Kirdaar reading app"})
    words = f"{title} {author}".strip()
    tries = [{"isbn": isbn}] if isbn else []
    tries += [{"title": title, "author": author}] if title and author else []
    tries += [{"q": words}] if words else []
    for query in tries:
        for last in (False, True):  # one quiet second try: connections are sometimes dropped
            try:
                r = http.get(SEARCH, params=query | {"fields": FIELDS, "limit": most})
                break
            except httpx.TransportError:
                if last:
                    raise
        r.raise_for_status()
        if books := [{"id": b["key"], "title": b["title"], "author": ", ".join(b.get("author_name", [])[:2]),
                      "year": b.get("first_publish_year"), "cover": COVER.format(b["cover_i"]) if b.get("cover_i") else ""}
                     for b in r.json().get("docs", []) if b.get("title")]:
            return books
    return []
