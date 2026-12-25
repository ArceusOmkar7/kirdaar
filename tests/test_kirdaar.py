import json

import httpx
import pytest

from kirdaar.book import BOOKS, Book
from kirdaar.sarvam import Sarvam
from kirdaar.talk import ATTEMPTS, DEFLECT, LANGUAGES, Conversation

pytestmark = pytest.mark.skipif(not (BOOKS / "dracula.epub").exists(),
                                reason="run: python -m kirdaar.fetch dracula")


@pytest.fixture(scope="module")
def book():
    return Book("dracula")


class Fake:
    """Stands in for Sarvam: returns fixed drafts and fixed scores."""
    def __init__(self, drafts, bad=()):
        self.drafts, self.bad, self.sent = iter(drafts), bad, []

    def chat(self, messages):
        self.sent.append(messages)
        return next(self.drafts)

    def yes_no(self, state, questions):
        return {k: 0.9 if state["character_reply"] in self.bad else 0.1 for k in questions}


def test_splits_every_chapter(book):
    assert {s.chapter for s in book.segments} == set(range(1, 28))
    assert all(s.paragraphs for s in book.segments)
    assert not any("GUTENBERG" in s.text.upper() for s in book.segments)


def test_config_points_at_the_right_documents(book):
    titles = {s.id: s.title.lower() for s in book.segments}
    for person in book.characters.values():
        assert set(person["knows"]) <= set(titles)
        for sid, chapter in person["knows"].items():
            assert int(sid.split(".")[0]) <= chapter
            assert "seward" not in titles[sid]
    assert "sister agatha" in titles["8.5"]
    assert "van helsing to mrs. harker" in titles["14.5"]
    assert titles["14.7"].startswith("jonathan harker")


def test_nobody_sees_past_the_reader(book):
    for name, person in book.characters.items():
        for chapter in range(person["from_chapter"], book.config["last_supported_chapter"] + 1):
            assert all(s.chapter <= chapter for s in book.known(name, chapter))
            blocked = {f["id"] for f in book.forbidden(name, chapter)}
            assert {f["id"] for f in book.config["facts"] if f["reader"] > chapter} <= blocked


def test_character_knows_less_than_the_reader(book):
    # The reader of chapter 8 has read Jonathan's journal; Mina has not until 14.
    assert "1.1" not in {s.id for s in book.known("mina", 8)}
    assert "1.1" in {s.id for s in book.known("mina", 14)}
    # Lucy dies in 12; Mina hears in 13.
    assert "lucy_dies" in {f["id"] for f in book.forbidden("mina", 12)}
    assert "lucy_dies" not in {f["id"] for f in book.forbidden("mina", 13)}


def test_married_name_is_not_used_early(book):
    assert Conversation(book, None, "mina", 8).name == "Mina Murray"
    assert Conversation(book, None, "mina", 9).name == "Mina Harker"


def test_openings_exist_in_every_language_and_do_not_spoil(book):
    for chapter in range(1, 15):
        for person in book.people(chapter):
            assert set(person["opening"]) == set(LANGUAGES)
            text = " ".join(s.text for s in book.segments if s.chapter <= chapter)
            for name in book.config["names"]:
                if name in person["opening"]["en"]:
                    assert name in text


def test_unsupported_points_are_refused(book):
    for character, chapter in [("mina", 4), ("jonathan", 15), ("jonathan", 0), ("dracula", 4)]:
        with pytest.raises(ValueError):
            book.known(character, chapter)


def test_later_text_never_reaches_the_model(book):
    fake = Fake(["Good evening."])
    Conversation(book, fake, "jonathan", 4).say("Hello")
    prompt = json.dumps(fake.sent, ensure_ascii=False)
    assert "scale the castle wall" in prompt
    for later in ("Sister Agatha", "Van Helsing", "Renfield"):
        assert later not in prompt


def test_name_spellings_do_not_spoil(book):
    early = Conversation(book, None, "jonathan", 4, "hi").system
    assert "हार्कर" in early and "हेल्सिंग" not in early
    assert "हेल्सिंग" in Conversation(book, None, "jonathan", 14, "hi").system


def test_spoiler_is_retried_and_kept_out_of_history(book):
    talk = Conversation(book, Fake(["spoiler", "fine"], bad={"spoiler"}), "jonathan", 4)
    reply = talk.say("What happens?")
    assert reply.text == "fine" and len(reply.rejected) == 1 and not reply.fell_back
    assert "spoiler" not in json.dumps(talk.history)


@pytest.mark.parametrize("language", LANGUAGES)
def test_falls_back_when_every_draft_spoils(book, language):
    talk = Conversation(book, Fake(["bad"] * ATTEMPTS, bad={"bad"}), "mina", 8, language)
    reply = talk.say("What happens?")
    assert reply.fell_back and reply.text == DEFLECT[language]


def test_weak_spoiler_scores_are_still_rejected(book):
    talk = Conversation(book, None, "jonathan", 14)
    talk.client = type("C", (), {"yes_no": lambda self, state, q: {k: 0.03 for k in q} | {"mina_attacked": 0.2}})()
    assert set(talk.problems("?", "?")) == {"mina_attacked"}


def test_client_sends_documented_requests():
    seen = []

    def handler(request):
        seen.append((request.url.path, request.headers["api-subscription-key"], json.loads(request.content)))
        if request.url.path == "/v2/systemone":
            return httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.7}}})
        return httpx.Response(200, json={"choices": [{"message": {"content": " hi "}}]})

    client = Sarvam("k", httpx.MockTransport(handler))
    assert client.chat([{"role": "user", "content": "x"}]) == "hi"
    assert client.yes_no({"a": 1}, {"q": "?"}) == {"q": 0.7}
    assert seen[0][0] == "/v2/chat/completions" and seen[0][1] == "k"
    assert seen[0][2]["model"] == "sarvam-105b" and seen[0][2]["reasoning_effort"] == "none"
    assert seen[1][2]["questions"]["q"] == {"type": "noul", "instructions": "?"}


def test_errors_are_not_hidden():
    client = Sarvam("k", httpx.MockTransport(lambda r: httpx.Response(403, text="bad key")))
    with pytest.raises(RuntimeError, match="403"):
        client.chat([])


def test_speech_requests():
    def handler(request):
        if request.url.path == "/speech-to-text":
            body = request.content.decode("utf-8", "replace")
            assert '["हार्कर"]' in body and "hi-IN" in body and "saaras:v4" in body
            return httpx.Response(200, json={"transcript": " हाँ "})
        sent = json.loads(request.content)
        assert sent["speaker"] == "shubh" and sent["language_code"] == "hi-IN"
        return httpx.Response(200, json={"audios": ["bXAz"]})

    client = Sarvam("k", httpx.MockTransport(handler))
    assert client.listen(b"x", "hi", ["हार्कर"]) == "हाँ"
    assert client.speak("हाँ", "hi", {"speaker": "shubh"}) == b"mp3"


def test_streamed_speech_keeps_samples_whole():
    class Split(httpx.SyncByteStream):
        def __iter__(self): yield from (b"a", b"bcd", b"", b"ef")
    client = Sarvam("k", httpx.MockTransport(lambda r: httpx.Response(200, stream=Split())))
    assert b"".join(client.speak_stream("x", "hi", {})) == b"abcdef"
    assert all(len(p) % 2 == 0 for p in client.speak_stream("x", "hi", {}))
    client = Sarvam("k", httpx.MockTransport(lambda r: httpx.Response(402, text="no credits")))
    with pytest.raises(RuntimeError, match="402"):
        list(client.speak_stream("x", "hi", {}))


def test_a_slow_check_is_asked_again():
    waits = []

    def handler(request):
        waits.append(request.extensions["timeout"]["read"])
        if len(waits) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json={"answers": {"q": {"noul": 0.7}}})
    assert Sarvam("k", httpx.MockTransport(handler)).yes_no({}, {"q": "?"}) == {"q": 0.7}
    assert waits == [1.2, 90]


class Speaking(Fake):
    voiced = ()

    def speak_stream(self, text, language, voice):
        self.voiced += (text,)
        yield b"ab"
        yield b"cd"


def test_nothing_is_voiced_until_all_of_it_has_passed(book):
    # The spoiler is in the last sentence: the harmless first one must not be spoken either.
    bad = "I am well. The spoiler."
    fake = Speaking([bad, "Fine. All of it."], bad={bad})
    talk = Conversation(book, fake, "jonathan", 4)
    parts = talk.stream("What happens?")
    assert next(parts).text == "Fine. All of it." and fake.voiced == ()
    assert list(parts) == [b"ab", b"cd"] and fake.voiced == ("Fine. All of it.",)
    assert "spoiler" not in json.dumps(talk.history)


def test_the_fallback_line_is_voiced(book):
    fake = Speaking(["bad"] * ATTEMPTS, bad={"bad"})
    list(Conversation(book, fake, "mina", 8, "hi").stream("What happens?"))
    assert fake.voiced == (DEFLECT["hi"],)


def test_only_what_was_heard_is_remembered(book):
    talk = Conversation(book, Fake(["I saw him. He was on the ladder.", "Yes."]), "jonathan", 4)
    talk.say("What did you see?")
    talk.interrupted(11)
    assert talk.history[-1] == {"role": "assistant", "content": "I saw him."}
    talk.say("Go on")
    assert "ladder" not in json.dumps(talk.client.sent[-1][1:])
    talk.interrupted(0)
    assert talk.history[-1]["content"] == "…"


def test_every_language_has_a_voice(book):
    for person in book.characters.values():
        assert set(person["voices"]) == set(LANGUAGES)
        assert all(v["model"] and v["speaker"] for v in person["voices"].values())
