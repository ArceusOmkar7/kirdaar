import json

import httpx
import pytest

from kirdaar.book import BOOKS, Book
from kirdaar.sarvam import Sarvam
from kirdaar.languages import FIRST, voice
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

    def yes_no(self, state, questions, choose=None):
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
            assert "seward" not in titles[sid] or chapter >= 17  # his diary is shared then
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
    for chapter in range(1, 28):
        for person in book.people(chapter):
            assert set(person["opening"]) >= set(FIRST)
            text = " ".join(s.text for s in book.segments if s.chapter <= chapter)
            for name in book.config["names"]:
                if name in person["opening"]["en"]:
                    assert name in text


def test_unsupported_points_are_refused(book):
    for character, chapter in [("mina", 4), ("jonathan", 28), ("jonathan", 0), ("dracula", 4)]:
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
    talk = Conversation(book, Fake(["bad"] * (ATTEMPTS + 1), bad={"bad"}), "mina", 8, language)
    reply = talk.say("What happens?")
    assert reply.fell_back and reply.text == DEFLECT[language]


def test_weak_spoiler_scores_are_still_rejected(book):
    talk = Conversation(book, None, "jonathan", 14)
    talk.client = type("C", (), {"yes_no": lambda self, state, q, choose=None: {k: 0.03 for k in q} | {"mina_attacked": 0.2}})()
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
    fake = Speaking(["bad"] * (ATTEMPTS + 1), bad={"bad"})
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
        assert set(person["voices"]) == set(FIRST)
        assert all(voice(person, l)["model"] and voice(person, l)["speaker"] for l in LANGUAGES)


# Chapters 15 to 27. The evidence for each is in docs/dracula-knowledge.md.

def memory(book, character, chapter):
    return "\n\n".join(s.text for s in book.known(character, chapter))


def blocked(book, character, chapter):
    return {f["id"] for f in book.forbidden(character, chapter)}


def test_one_writer_per_document(book):
    titles = {s.id: s.title for s in book.segments}
    text = {s.id: s.text for s in book.segments}
    assert titles["15.2"].startswith("Note left by Van Helsing") and "Jack Straw" not in text["15.2"]
    assert titles["27.5"] == "Dr. Van Helsing’s Memorandum." and "Madam Mina" not in text["27.4"]
    assert "Westminster" in titles["13.4"] and text["13.3"].endswith("“FINIS.”")
    assert "Dardanelles" in text["25.3"] and "Galatz" in text["25.5"]


def test_witnessed_parts_are_real_and_come_before_the_whole(book):
    segments = {s.id: s for s in book.segments}
    for person in book.characters.values():
        for sid, parts in person["witnessed"].items():
            end = 0
            for first, last, chapter in parts:
                assert end < first <= last <= len(segments[sid].paragraphs)
                assert segments[sid].chapter <= chapter < person["knows"].get(sid, 28)
                end = last


def test_part_of_a_document_is_not_mistaken_for_the_whole(book):
    whole = {s.id for s in book.segments}
    part = next(s for s in book.known("mina", 21) if s.id.startswith("21.1"))
    assert part.id == "21.1:43-54,56-64" and part.id not in whole
    assert "only what you saw" in part.title


def test_papers_are_shared_in_17_not_before(book):
    for who in book.characters:
        assert "drive a stake" not in memory(book, who, 16) and {"lucy_vampire", "lucy_staked"} <= blocked(book, who, 16)
        assert "He looked like a figure of Thor" in memory(book, who, 17)
        assert not {"lucy_vampire", "lucy_staked", "the_hunt"} & blocked(book, who, 17)


# phrase, then the chapter from which each character has it (None: never)
LEARNED = [
    ("after to-night she must not have to do with this", 24, 24),  # said to Seward alone
    ("you no more must question", 18, 18),
    ("There were only twenty-nine left out of the fifty", 19, 22),  # Mina kept in the dark
    ("the house in Piccadilly", 20, 22),
    ("No. 347, Piccadilly", 22, 22),
    ("I must hide it from Jonathan", 24, 19),  # Mina's crying and her dream
    ("a livid white face bending over me", 24, 19),
    ("I thought that, somehow, Mrs. Harker had come into the room", 24, 24),  # Renfield, dying
    ("my bountiful wine-press", 21, 21),
    ("Art was keeping back something", 24, 24),
    ("it had seared it", 22, 22),
    ("showing her teeth in somewhat of prominence", 22, 26),  # Jonathan hides this
    ("then she shall not go into that unknown", 22, 26),
    ("You think to baffle me", 23, 23),  # told aloud that evening
    ("The lapping of water", 23, 23),  # her trance, repeated to her
    ("our poor, dear Madam Mina is changing", None, 26),  # the doctors alone
    ("Winchesters it shall be", 24, 26),
    ("a door had been shut between us", 24, 26),
    ("my will is made", 24, 26),
    ("you will kill me", 25, 25),
    ("reported this morning from Dardanelles", 25, 26),
    ("reported entering Galatz", 25, 25),
    ("It would break poor Harker’s heart", None, 26),
    ("not a word to her of her trance", 25, 26),
    ("imagination is beginning to work", None, 26),
    ("the river most suitable", 26, 26),
    ("We are truly in the hands of God. He alone knows", None, 26),
    ("butcher work", None, None),  # Van Helsing to Seward
    ("The curse has passed away", 27, 27),
    ("Seven years ago", None, None),
]


@pytest.mark.parametrize("phrase, jonathan, mina", LEARNED)
def test_each_character_learns_things_in_the_right_chapter(book, phrase, jonathan, mina):
    for who, learned in (("jonathan", jonathan), ("mina", mina)):
        has = [c for c in range(book.characters[who]["from_chapter"], 28) if phrase in memory(book, who, c)]
        assert has == (list(range(learned, 28)) if learned else []), who


def test_facts_one_character_keeps_from_the_other(book):
    assert "carfax_search" in blocked(book, "mina", 21) and "carfax_search" not in blocked(book, "jonathan", 19)
    assert "mina_dream" in blocked(book, "jonathan", 20) and "mina_dream" not in blocked(book, "mina", 19)
    assert "mina_changing" in blocked(book, "mina", 25) and "mina_changing" not in blocked(book, "jonathan", 22)
    assert "dardanelles" in blocked(book, "mina", 25) and "dardanelles" not in blocked(book, "jonathan", 25)
    assert "doctors_secret" in blocked(book, "jonathan", 27)
    assert "harkers_son" in blocked(book, "mina", 27)


def test_situations_and_openings_move_with_the_story(book):
    for who in book.characters:
        for c in range(17, 28):
            if (who, c) != ("mina", 20):  # the same night as the end of 19 for her
                assert book.situation(who, c) != book.situation(who, c - 1)
                assert book.opening(who, c) != book.opening(who, c - 1)
    assert "Carfax" not in book.situation("mina", 20) and "Piccadilly" not in book.situation("mina", 20)
    assert "Dardanelles" not in book.situation("mina", 25)


def test_knowledge_document_matches_the_config(book):
    path = BOOKS.parent / "docs" / "dracula-knowledge.md"
    rows = [[c.strip() for c in l.strip("|\n").split("|")] for l in path.open(encoding="utf-8")]
    table = {r[0]: r for r in rows if len(r) == 6 and r[0][0].isdigit()}
    assert set(table) == {s.id for s in book.segments}
    for column, who in ((2, "jonathan"), (3, "mina")):
        person = book.characters[who]
        for sid, row in table.items():
            parts = sorted({p[2] for p in person["witnessed"].get(sid, [])})
            whole = [str(person["knows"][sid])] if sid in person["knows"] else []
            assert row[column] == (", ".join([f"{c} (part)" for c in parts] + whole) or "never"), sid


def test_endings_vary_and_seldom_ask(book):
    from kirdaar.talk import ENDINGS
    fake = Fake(["Yes."] * 10)
    talk = Conversation(book, fake, "jonathan", 4)
    for _ in range(10):
        talk.say("Hello")
    asked = [m[-1]["content"] for m in fake.sent]
    assert sum("Do not end with a question" not in a for a in asked) == 2
    assert all(sum(e in a for a in asked) == 2 for e in ENDINGS)
    assert "stranger" not in str(talk.history)


def test_the_voice_follows_the_mood(book):
    from kirdaar.talk import MOODS

    class Feeling(Speaking):
        def yes_no(self, state, questions, choose=None):
            assert set(choose["mood"][1]) == set(MOODS)
            return dict.fromkeys(questions, 0.0) | {"mood": "afraid"}
    talk = Conversation(book, Feeling(["दरवाज़े... वे बंद हैं!"]), "jonathan", 4, "hi")
    reply = talk.say("What is wrong?")
    assert reply.mood == "afraid"
    assert talk.voice_for(reply.text)["pitch"] == 0.1 and "moods" not in talk.voice_for(reply.text)
    assert "pitch" not in talk.voice_for("something never felt")
    for person in book.characters.values():
        assert set(person["opening_moods"].values()) <= set(MOODS)
        assert set(person["opening_moods"]) == set(person["openings"])


def test_choices_are_asked_in_the_same_request():
    def handler(request):
        sent = json.loads(request.content)["questions"]
        assert sent["mood"] == {"type": "choice", "instructions": "How?", "criteria": {"calm": "x", "afraid": "y"}}
        return httpx.Response(200, json={"answers": {"q": {"noul": 0.1}, "mood": {"choice": "afraid"}}})
    client = Sarvam("k", httpx.MockTransport(handler))
    assert client.yes_no({}, {"q": "?"}, {"mood": ("How?", {"calm": "x", "afraid": "y"})}) == {"q": 0.1, "mood": "afraid"}


def test_life_facts_wait_for_their_chapter(book):
    assert not any("Buda-Pesth" in l or "married" in l for c in ("jonathan", "mina") for l in book.life(c, 8))
    assert any("Buda-Pesth" in l for l in book.life("mina", 9))
    assert "Buda-Pesth" in Conversation(book, None, "mina", 14).system


def test_the_fallback_line_is_not_repeated(book):
    from kirdaar.talk import DEFLECT_MORE
    fake = Fake(["bad"] * (ATTEMPTS + 1) * 3, bad={"bad"})
    talk = Conversation(book, fake, "mina", 8, "hi")
    said = [talk.say("?") for _ in range(3)]
    assert [r.text for r in said] == [DEFLECT["hi"], *DEFLECT_MORE["hi"]] and all(r.fell_back for r in said)


def test_a_blocked_question_is_dodged_in_character(book):
    class Prism(Fake):
        def yes_no(self, state, questions, choose=None):
            return super().yes_no(state, questions, choose) | {"own_life": 0.1}
    fake = Prism(["bad"] * ATTEMPTS + ["Why do you ask? The door is locked."], bad={"bad"})
    reply = Conversation(book, fake, "jonathan", 4).say("What is your wife's name?")
    assert reply.text.startswith("Why do you ask?") and not reply.fell_back and len(reply.rejected) == ATTEMPTS
    last = fake.sent[-1][-1]["content"]
    assert "do not answer this" in last.lower() and Conversation(book, None, "jonathan", 4).situation in last


def test_an_untold_private_life_goes_straight_to_a_dodge(book):
    class Prism(Fake):
        def yes_no(self, state, questions, choose=None):
            return super().yes_no(state, questions, choose) | {"private": 0.9 if "wife" in state["reader_said"] else 0.03, "own_life": 0.9 if "no wife" in state["character_reply"] else 0.03}
    reply = Conversation(book, Prism(["I have no wife.", "Why do you ask that here?"]), "jonathan", 4).say("What is your wife's name?")
    assert reply.text == "Why do you ask that here?" and len(reply.rejected) == 1 and not reply.fell_back


def test_private_life_is_checked_only_when_asked_about(book):
    class Prism(Fake):
        def yes_no(self, state, questions, choose=None):
            return super().yes_no(state, questions, choose) | {"private": 0.04, "own_life": 0.76}
    reply = Conversation(book, Prism(["Every door is locked."]), "jonathan", 2).say("Why don't you just leave?")
    assert reply.text == "Every door is locked." and not reply.rejected


def test_english_letters_in_another_script_are_tried_again(book):
    talk = Conversation(book, Fake(["ज़मीनlady ने कहा।", "मकान मालकिन ने कहा।"]), "jonathan", 2, "hi")
    assert talk.say("?").text == "मकान मालकिन ने कहा।"
    talk = Conversation(book, Fake(["ज़मीनlady ने कहा।"] * ATTEMPTS), "jonathan", 2, "hi")
    assert talk.say("?").text == "ज़मीनlady ने कहा।"  # better than no answer


def test_not_a_question_every_time(book):
    talk = Conversation(book, Fake(["I fear him. He is cold. Do you know him?"]), "jonathan", 4)
    talk.history[-1]["content"] = "Who are you?"
    assert talk.say("Hello").text == "I fear him. He is cold."
