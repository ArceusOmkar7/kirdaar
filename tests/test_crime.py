"""Crime and Punishment, Parts I and II: mapped by kirdaar.ingest, then reviewed in books/crime.json."""
import pytest

from kirdaar.book import BOOKS
from kirdaar.languages import FIRST
from kirdaar.shelf import labels, open_book
from kirdaar.talk import LANGUAGES, MOODS

if not (BOOKS / "crime.epub").exists():
    pytest.skip("books/crime.epub is missing", allow_module_level=True)
R = "rodion_romanovitch_raskolnikov"


@pytest.fixture(scope="module")
def book():
    return open_book("crime")


def text(book, who, chapter):
    return "\n".join(p for s in book.known(who, chapter) for p in s.paragraphs)


def test_who_can_be_talked_to(book):
    assert [p["name"] for p in book.people(1)] == ["Raskolnikov"]
    assert [p["name"] for p in book.people(8)] == ["Raskolnikov", "Nastasya"]
    assert [p["name"] for p in book.people(14)] == ["Raskolnikov", "Razumihin", "Nastasya"]
    assert book.people(15) == []


def test_only_he_knows_what_he_did(book):
    mine = text(book, R, 7)
    assert "He pulled the axe quite out, swung it with both arms" in mine
    for other in ("razumihin", "nastasya"):
        for chapter in range(9, 15):
            theirs = text(book, other, chapter)
            for secret in ("swung it with both arms", "All’s discovered", "emptied his pocket into it",
                           "What if it was I who murdered"):
                assert secret not in theirs
            assert "did_it" in {f["id"] for f in book.forbidden(other, chapter)}


def test_he_misses_what_is_said_behind_his_back(book):
    his = text(book, R, 14)
    assert "My dear Rodya" in his and "Father! Why did they" in his  # the letter, and the dream
    assert "that’s the murder?" not in his and "that’s the murder?" in text(book, "razumihin", 14)
    assert "Ilya Petrovitch is a blockhead" not in his


def test_nobody_reads_ahead(book):
    for who, person in book.characters.items():
        for chapter in range(person["from_chapter"], 15):
            assert all(s.chapter <= chapter for s in book.known(who, chapter))
            blocked = {f["id"] for f in book.forbidden(who, chapter)}
            assert {f["id"] for f in book.config["facts"] if f["reader"] > chapter} <= blocked


def test_reviewed_parts_are_complete(book):
    ids = {f["id"] for f in book.config["facts"]}
    assert len(ids) == len(book.config["facts"])
    for who, person in book.characters.items():
        chapters = {str(n) for n in range(person["from_chapter"], 15)}
        assert set(person["openings"]) == set(person["opening_moods"]) == set(person["situations"]) == chapters
        assert all(set(o) == set(LANGUAGES) for o in person["openings"].values())
        assert set(person["opening_moods"].values()) <= set(MOODS) and set(person["voices"]) == set(FIRST)


def test_the_reader_sees_whole_chapters_with_the_books_own_numbers(book):
    names = labels(book)
    assert len(names) == 41 and names[7] == "Part II, chapter 1" and names[-1] == "Epilogue, chapter 2"
    assert len(book.reading(7)) == 1 and len(book.reading(41)[0]["paragraphs"]) > 20


def test_he_keeps_his_secret_and_others_do_not_know_strangers(book):
    from kirdaar.talk import Conversation

    class Fake:
        def __init__(self): self.sent, self.asked = [], {}
        def embed(self, texts): return [[1.0] * 768 for _ in texts]
        def chat(self, messages):
            self.sent.append(messages[-1]["content"])
            return "And what if I had?"
        def yes_no(self, state, questions, choose=None):
            self.asked = questions
            return dict.fromkeys(questions, 0.0)
    fake = Fake()
    Conversation(book, fake, R, 9).say("Who killed her?")
    assert "You are hiding that you killed" in fake.sent[-1] and "they killed the old pawnbroker" in fake.asked["secret_0"]
    Conversation(book, fake, "razumihin", 11, "hi").say("सोन्या कौन है?")
    assert "never heard of Sonia" in fake.sent[-1] and "hiding" not in fake.sent[-1]
    Conversation(book, fake, R, 9).say("Who is Sonia?")
    assert "never heard" not in fake.sent[-1]
