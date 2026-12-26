"""The books in the app."""
import json

from .book import BOOKS, Book

SHELF = ("dracula", "crime")


def open_book(slug: str, lines: bool = True) -> Book:
    """`lines=False` leaves out books/lines.json."""
    if slug == "dracula":  # mapped by hand; the rest by kirdaar.ingest
        book = Book(slug)
    else:
        from .ingest.book import IngestedBook
        book = IngestedBook(slug)
    return with_more_languages(book, slug) if lines else book


def with_more_languages(book: Book, slug: str) -> Book:
    """Add names in the languages that came later, and first lines in all of them, as people talk. tools/translate.py writes them."""
    path = BOOKS / "lines.json"
    more = json.loads(path.read_text("utf-8")).get(slug, {}) if path.exists() else {}
    for name, spelt in more.get("names", {}).items():
        book.config["names"][name] |= spelt
    for who, lines in more.get("openings", {}).items():
        for chapter, said in lines.items():
            book.characters[who]["openings"][chapter] |= said
    for who, turn in more.get("set", {}).items():
        book.characters[who]["set"] = turn
    return book


def labels(book: Book) -> list[str]:
    """What each chapter is called. `parts` lists [name, number of chapters] for books that start
    counting again in every part."""
    parts = book.config.get("parts")
    if not parts:
        return [f"Chapter {n}" for n in range(1, book.segments[-1].chapter + 1)]
    return [f"{part}, chapter {n}" for part, count in parts for n in range(1, count + 1)]
