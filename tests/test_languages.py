"""Seven languages came later than the first four: what they need, and what happens without it."""
import json

import pytest

from kirdaar import languages
from kirdaar.book import BOOKS
from kirdaar.languages import DEFLECT, DEFLECT_MORE, FIRST, HELLO, LANGUAGES, VOICES, as_devanagari, translated, voice, written_in
from kirdaar.memory import INDIC_WORD, _indic, _latin

if not (BOOKS / "dracula.epub").exists():
    pytest.skip("run: python -m kirdaar.fetch dracula", allow_module_level=True)

from kirdaar.shelf import SHELF, open_book
from kirdaar.talk import Conversation


def test_every_language_has_its_fixed_lines_and_voices():
    for lines in (HELLO, DEFLECT, *({l: more[i] for l, more in DEFLECT_MORE.items()} for i in (0, 1))):
        assert set(lines) == set(LANGUAGES) and all(written_in(said, l) for l, said in lines.items())
    assert set(VOICES) == set(LANGUAGES) - set(FIRST) and all(v["man"] and v["woman"] for v in VOICES.values())


@pytest.mark.parametrize("slug", SHELF)
def test_first_lines_and_names_are_all_translated(slug):
    book = open_book(slug)
    for person in book.characters.values():
        for lines in person["openings"].values():
            assert set(lines) == set(LANGUAGES)
            assert all(written_in(said, l) for l, said in lines.items())
    for spelt in book.config["names"].values():
        assert set(spelt) >= set(LANGUAGES) - {"en"}


def test_scripts_are_not_mixed():
    assert written_in("আমি এখানে।", "bn") and not written_in("আমি यहाँ এখানে আছি, একদম একা।", "bn") and not written_in("I am here", "bn")


def test_a_voice_for_each_person():
    book = open_book("crime")
    his, theirs = book.characters["rodion_romanovitch_raskolnikov"], book.characters["razumihin"]
    assert voice(his, "ta")["speaker"] != voice(theirs, "ta")["speaker"] and voice(theirs, "ta")["pace"] == 1.08
    assert voice(book.characters["nastasya"], "od")["speaker"] in VOICES["od"]["woman"]


def test_names_are_recognised_in_every_script():
    for said in ("জোনাথন", "ஜோனதன்", "జోనాథన్", "ಜೋನಾಥನ್", "ജോനാഥൻ", "ਜੋਨਾਥਨ", "ଜୋନାଥନ"):
        assert INDIC_WORD.findall(f"{said}?") == [said] and _indic(said) == _latin("Jonathan"), said
    assert as_devanagari("মিনা") == "मिना"


def test_a_missing_first_line_is_translated_on_the_spot(monkeypatch):
    class Fake:
        said = "আপনি কি এখানে থাকবেন?"
        def chat(self, messages): return self.said
    book = open_book("dracula")
    lines = book.characters["mina"]["openings"]["8"]
    monkeypatch.delitem(lines, "bn", raising=False)
    monkeypatch.setitem(lines, "en", "Will you stay here a while?")
    assert Conversation(book, Fake(), "mina", 8, "bn").opening == Fake.said
    monkeypatch.setattr(Fake, "said", "I cannot do that.")
    assert Conversation(book, Fake(), "mina", 8, "bn").opening == HELLO["bn"]
