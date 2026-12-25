"""The books in the app."""
from .book import Book

SHELF = ("dracula", "crime")


def open_book(slug: str) -> Book:
    if slug == "dracula":  # mapped by hand; the rest by kirdaar.ingest
        return Book(slug)
    from .ingest.book import IngestedBook
    return IngestedBook(slug)


def labels(book: Book) -> list[str]:
    """What each chapter is called. `parts` lists [name, number of chapters] for books that start
    counting again in every part."""
    parts = book.config.get("parts")
    if not parts:
        return [f"Chapter {n}" for n in range(1, book.segments[-1].chapter + 1)]
    return [f"{part}, chapter {n}" for part, count in parts for n in range(1, count + 1)]
