import zipfile

import httpx
import pytest

from kirdaar.book import BOOKS
from kirdaar.identify import from_file, search


def epub(path, meta):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:x"><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>')
        z.writestr("OEBPS/c.opf", f'<package xmlns="p" xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata>{meta}</metadata></package>')
    return path


def test_the_files_own_details(tmp_path):
    full = epub(tmp_path / "a.epub", "<dc:title>The  Guide</dc:title><dc:creator>R. K. Narayan</dc:creator>"
                "<dc:identifier>uuid-1</dc:identifier><dc:identifier>urn:isbn:978-0-14-303964-5</dc:identifier><dc:language>en</dc:language>")
    assert from_file(full) == {"title": "The Guide", "author": "R. K. Narayan", "isbn": "9780143039645", "language": "en", "sure": True}


def test_a_file_that_says_nothing_falls_back_to_its_name(tmp_path):
    bare = epub(tmp_path / "x.epub", "<dc:title>Unknown</dc:title><dc:creator>Unknown</dc:creator>")
    d = from_file(bare, "the_guide-rk_narayan (1).epub")
    assert d["title"] == "the guide rk narayan" and not d["author"] and not d["sure"]


@pytest.mark.skipif(not (BOOKS / "crime.epub").exists(), reason="needs the books")
def test_our_own_books():
    assert from_file(BOOKS / "crime.epub")["author"] == "Fyodor Dostoyevsky" and from_file(BOOKS / "dracula.epub")["sure"]


def test_search_widens_until_something_is_found():
    asked = []

    def handler(request):
        asked.append(dict(request.url.params))
        docs = [{"key": "/works/OL1W", "title": "The Guide", "author_name": ["R. K. Narayan"], "first_publish_year": 1958, "cover_i": 7}, {"key": "x"}]
        return httpx.Response(200, json={"docs": docs if "q" in request.url.params else []})
    found = search("The Guide", "Narayan", "9780143039645", http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert [next(k for k in ("isbn", "title", "q") if k in a) for a in asked] == ["isbn", "title", "q"]
    assert found == [{"id": "/works/OL1W", "title": "The Guide", "author": "R. K. Narayan", "year": 1958,
                      "cover": "https://covers.openlibrary.org/b/id/7-M.jpg"}]
