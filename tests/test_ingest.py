"""Offline tests of the ingest pipeline. No model is called."""
import json
import zipfile

import pytest

from kirdaar.book import BOOKS, Book
from kirdaar.ingest import people
from kirdaar.ingest.ask import TEXT, Ask, obj
from kirdaar.ingest.book import IngestedBook
from kirdaar.ingest.build import correct, ingest, passages, reader_only
from kirdaar.ingest.cast import names_in
from kirdaar.ingest.dry import Dry
from kirdaar.ingest.know import evidence, grants, lived
from kirdaar.ingest.read import Unit, cut_scenes, label, present, who_is
from kirdaar.ingest.score import compare
from kirdaar.ingest.text import find_quote, is_documents, nearest_quote, ranges, read_book, spoken

CAST = {"ann": {"name": "Ann Reed", "names": {"Ann Reed": 1, "Ann": 1, "Ann Cole": 3}, "described": [], "changed": ["Ann Cole"]},
        "bob": {"name": "Bob", "names": {"Bob": 1}, "described": ["the clerk"], "changed": []}}


def row(there, mind="nobody", speaks="nobody", new=0.0, unseen=0.0):
    minds = {"nobody": 0.0, "narrator": 0.0, "ann": 0.0, "bob": 0.0} | {mind: 0.9}
    return {"there": there, "mind": minds, "speaks": {speaks: 0.9}, "new": new, "unseen": unseen}


@pytest.fixture
def scene():
    text = ["Ann came in and sat by Bob.", "“Good day,” said Bob.", "Ann hated him. She had stolen his ring.",
            "“I am tired,” said Ann, who was not tired at all.", "“He knows,” thought Ann.", "Bob went out. Ann hid the ring."]
    both = {"ann": 0.97, "bob": 0.97}
    return Unit("1.1", 1, "scene", "A visit", text, rows=[
        row(both), row(both, speaks="bob"), row(both, "ann"), row(both, "ann", "ann"), row(both, "ann"),
        row({"ann": 0.97, "bob": 0.6}, "ann")])


# Chapters and documents

@pytest.mark.skipif(not (BOOKS / "dracula.epub").exists(), reason="needs dracula.epub")
def test_dracula_splits_like_the_hand_written_settings():
    ours, theirs = read_book(BOOKS / "dracula.epub"), Book("dracula").segments
    assert is_documents(ours)
    # The hand-written settings have since learned a few more headings, from chapter 13 on.
    assert [(s.id, s.paragraphs) for s in ours if s.chapter < 13] == [(s.id, s.paragraphs) for s in theirs if s.chapter < 13]


@pytest.mark.skipif(not (BOOKS / "crime.epub").exists(), reason="needs crime.epub")
def test_chapters_are_numbered_through_the_parts():
    segments = read_book(BOOKS / "crime.epub")
    assert not is_documents(segments)
    assert [s.chapter for s in segments] == list(range(1, 42))
    assert segments[0].text.startswith("On an exceptionally hot evening")
    assert segments[7].title == "PART II, CHAPTER I" and segments[40].title == "Epilogue, II"
    assert "GUTENBERG" not in segments[-1].text.upper()


def test_names_leave_out_sentence_openings_and_contractions():
    from kirdaar.epub import Segment
    found = names_in([Segment("1.1", 1, "PART I, CHAPTER I", [
        "Meanwhile Bob met Dr. Ann Reed. I’ll ask Bob.", "Suddenly it rained. Then Bob left with Ann Reed."])])
    assert set(found) == {"Bob", "Dr. Ann Reed", "Ann Reed"} and found["Bob"]["count"] == 3


# Quotes

def test_quotes_must_be_in_the_text():
    text = ["He said, “I’ve seen the Count—twice!” and left.", "Nothing here."]
    assert find_quote("I've seen the count, twice", text) == 1
    assert find_quote("He said … and left", text) == 1
    assert find_quote("and left … He said", text) is None  # pieces must be in order
    assert find_quote("I have seen the Count", text) is None
    assert find_quote("he", text) is None and find_quote("", text) is None


def test_a_miscopied_quote_is_replaced_by_the_real_words_or_dropped():
    text = ["The young man had a sick, frightened feeling, which made him scowl."]
    assert nearest_quote("the young man had a sick, frightned feeling", text) == (1, "The young man had a sick, frightened feeling,")
    assert nearest_quote("the young man had killed his own landlady", text) is None


def test_only_speech_is_heard_and_never_thought():
    assert spoken("“Come in,” said Bob, hating him. “Sit.”") == "“Come in,” “Sit.”"
    assert spoken("“He knows,” thought Ann. “Hello,” she said.") == ""
    assert spoken("Ann hated him.") == ""


# Presence and scenes

def test_presence_needs_certainty():
    rows = [row({"bob": p}) for p in (0.95, 0.85, 0.95, 0.85, 0.85, 0.95, 0.5)]
    assert present(rows, "bob") == {1, 2, 3, 6}


def test_scenes_change_with_place_and_people():
    a, b = {"ann": 0.97, "bob": 0.02}, {"ann": 0.97, "bob": 0.97}
    rows = [row(a) for _ in range(5)] + [row(b) for _ in range(5)] + [row(b, new=0.9)] + [row(b) for _ in range(4)]
    assert cut_scenes(rows, [100] * 15) == [1, 6, 11]
    assert cut_scenes(rows, [1] * 15) == [1]  # too short to be scenes


# Who knows what

def test_a_thought_belongs_to_one_person(scene):
    assert lived(scene, "ann", []) == ([1, 2, 3, 4, 5, 6], [], [])
    assert lived(scene, "bob", []) == ([1, 2], [4], [3, 5])  # hears the words of 4, not that she lied


def test_grants_have_evidence_and_leave_private_things_out(scene):
    given = grants(None, scene, CAST, [])
    assert people.check_quotes([scene], given) == []
    bob = passages([scene], given, "bob")
    assert bob == {"knows": {}, "witnessed": {"1.1": [[1, 2, 1]]}, "heard": {"1.1": [[4, 4, 1]]}}
    assert passages([scene], given, "ann")["knows"] == {"1.1": 1}
    assert "ring" not in " ".join(people.Memory([scene], given, "bob").passages(1))
    bob_only = [g for g in given if g["who"] == "bob"]
    assert reader_only([scene], bob_only) == {"1.1": [[3, 3], [5, 6]]}


def test_a_printed_letter_is_known_to_its_writer_and_readers_only(scene):
    letter = {"what": "Ann's note", "paragraphs": [2], "writer": "ann", "readers": [], "quote": "Good day", "at": 2}

    class FirstOption:  # stands in for Prism when it has to pick a sentence
        def judge(self, stage, name, state, questions):
            return {k: {o: 1.0 - i / 100 for i, o in enumerate(q["options"])} for k, q in questions.items()}
    given = grants(FirstOption(), scene, CAST, [letter])
    assert {"who": "ann", "how": "wrote Ann's note"}.items() <= given[0].items()
    assert 2 not in {n for g in given if g["who"] == "bob" for a, b in g["paragraphs"] for n in range(a, b + 1)}


def test_one_doubtful_paragraph_is_not_enough(scene):
    # Neither named nor speaking, in a stretch of one paragraph.
    assert evidence(None, scene, "bob", CAST, 3, 3) is None


def test_an_unopened_letter_gives_nothing():
    unit = Unit("1.1", 1, "document", "Letter, Ann to Bob. (Unopened)", ["Dear Bob."], writer="ann", addressee="bob",
                undelivered=True, rows=[row({"ann": 0.9, "bob": 0.0})])
    assert [g["who"] for g in grants(None, unit, CAST, [])] == ["ann"]
    unit.undelivered = False
    assert {g["who"] for g in grants(None, unit, CAST, [])} == {"ann", "bob"}


def test_later_reading_gives_the_whole_from_that_chapter(scene):
    given = grants(None, scene, CAST, []) + [
        {"who": "bob", "unit": "1.1", "chapter": 4, "how": "read it later", "form": "whole", "paragraphs": [[1, 6]], "quote": "", "at": 0}]
    bob = passages([scene], given, "bob")
    assert bob["knows"] == {"1.1": 4} and bob["witnessed"] == {"1.1": [[1, 2, 1]]}
    memory = people.Memory([scene], given, "bob")
    assert "ring" not in " ".join(memory.passages(3)) and "ring" in " ".join(memory.passages(4))


def test_later_names_are_not_used_early():
    assert "Cole" not in label(CAST["ann"], 2) and "Cole" in label(CAST["ann"], 3)
    assert who_is(CAST, "Miss Ann Reed of London") == "ann" and who_is(CAST, "Carol") == ""


def test_corrections_are_marked(scene):
    given = grants(None, scene, CAST, [])
    fixed = correct(given, {"remove": [{"who": "bob", "unit": "1.1", "paragraphs": [[1, 1]]}],
                            "add": [{"who": "bob", "unit": "1.1", "chapter": 2, "paragraphs": [[6, 6]], "quote": "Bob went out", "at": 6}]})
    assert passages([scene], fixed, "bob")["witnessed"] == {"1.1": [[2, 2, 1], [6, 6, 2]]}
    assert [g for g in fixed if g.get("by_hand")] and people.check_quotes([scene], fixed) == []


# Scoring

def test_score_keeps_spoilers_apart_from_gaps():
    ours = {"knows": {"1.1": 1, "2.1": 2}, "witnessed": {"3.1": [[1, 1, 3]]}}
    hand = {"knows": {"1.1": 1, "2.1": 4, "3.1": 3}}
    sizes = {"1.1": 1, "2.1": 1, "3.1": 2}
    words = {(u, n): 10 for u, size in sizes.items() for n in range(1, size + 1)}
    r = compare(ours, hand, sizes, words, 5)
    assert (r["right"]["paragraphs"], r["missed"]["paragraphs"], r["too_early"]["paragraphs"], r["wrongly_granted"]["paragraphs"]) == (2, 1, 1, 0)
    assert r["missed"]["where"] == [{"unit": "3.1", "paragraphs": [[2, 2]], "ours": None, "map": 3}]


# The whole run

def make_epub(folder):
    lines = "".join(f"<p>Ann Reed walked with Bob Hill on day {n} and it was a long and quiet walk by the sea.</p>"
                    f"<p>“We have known this road for years, Bob Hill,” said Ann Reed on day {n}, and she laughed.</p>" for n in range(12))
    body = "".join(f"<h2>PART {p}</h2>" + "".join(f"<h2>CHAPTER {c}</h2>{lines}" for c in ("I", "II")) for p in ("I", "II"))
    with zipfile.ZipFile(folder / "walk.epub", "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="c"><rootfiles><rootfile full-path="b.opf"/></rootfiles></container>')
        z.writestr("b.opf", '<package xmlns="o"><manifest><item id="a" href="a.html"/></manifest><spine><itemref idref="a"/></spine></package>')
        z.writestr("a.html", f"<html><body>{body}</body></html>")


def test_a_run_is_resumed_for_free_and_can_be_read_by_the_app(tmp_path):
    make_epub(tmp_path)
    first = ingest("walk", tmp_path, Dry(), 3, say=lambda _: None)
    # Without a client any question that is not cached fails, so this pays for nothing.
    again = ingest("walk", tmp_path, None, 3, say=lambda _: None)
    assert again["config"] == first["config"] and again["cost"]["total"] == first["cost"]["total"]
    for name in ("cast", "units", "knowledge", "facts", "rejected", "told", "reader_only", "cost"):
        assert (tmp_path / "walk.ingest" / f"{name}.json").exists()
    book = IngestedBook("walk", tmp_path)
    assert {s.chapter for s in book.segments} == {1, 2, 3}
    assert "".join(s.text.replace("\n", "") for s in book.segments if s.chapter == 1).startswith("Ann Reed walked with Bob Hill on day 0")
    assert book.characters
    for who, person in book.characters.items():
        for chapter in range(person["from_chapter"], 4):
            assert book.known(who, chapter) and all(s.chapter <= chapter for s in book.known(who, chapter))
            assert book.situation(who, chapter) and book.opening(who, chapter) is not None


def test_partly_known_units_have_their_own_id(tmp_path):
    make_epub(tmp_path)
    ingest("walk", tmp_path, Dry(), 2, say=lambda _: None)
    file = tmp_path / "walk.auto.json"
    config = json.loads(file.read_text("utf-8"))
    who = next(iter(config["characters"]))
    config["characters"][who] |= {"knows": {}, "witnessed": {"1.1": [[1, 1, 1]]}, "heard": {"1.1": [[2, 2, 1], [4, 4, 2]]}}
    file.write_text(json.dumps(config), "utf-8")
    book = IngestedBook("walk", tmp_path)
    book.characters[who]["from_chapter"] = 1
    [s] = book.known(who, 1)
    assert s.id == "1.1:1-1,h2-2"
    assert s.paragraphs[1] == "“We have known this road for years, Bob Hill,”"


def test_a_failed_answer_is_not_cached(tmp_path):
    class Broken(Dry):
        def _post(self, path, body):
            super()._post(path, body)
            return {"choices": [{"message": {"content": '{"cut off'}}]}
    Broken.local = None
    client = Broken()
    # `details` is a stage the stand-in knows how to price.
    with pytest.raises(ValueError, match="no usable JSON"):
        Ask(client, tmp_path).json("details", "x", "s", "u", obj(a=TEXT))
    assert not list(tmp_path.rglob("*.json"))
